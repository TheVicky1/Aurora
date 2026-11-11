"""Threat-modeled real-terrain raster store and single-lease session verification."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import rasterio
from rasterio.transform import Affine

from simulator.data_validation import validate_manifest
from simulator.data_validation.inspector import (
    RasterInspectionError,
    RasterMetadata,
    inspect_raster,
)
from simulator.data_validation.integrity import sha256_file
from simulator.data_validation.manifests import (
    OriginClass,
    RedistributionTier,
    TerrainDatasetManifest,
)
from simulator.data_validation.models import PixelRegistration, Severity, ValidationStatus
from simulator.geodesy import (
    GeodesyError,
    PixelGridGeometry,
    PolarStereographicParameters,
    parse_lunar_polar_stereographic_crs,
)

_CHUNK_BYTES = 4 * 1024 * 1024
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class RealTerrainIntegrityError(ValueError):
    """Raised when real-terrain admission, verification, or snapshot invariants fail."""


EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS: frozenset[str] = frozenset(
    {
        "PGDA-78-CLONES",
        "SLDEM2015",
        "JAXA-KAGUYA",
        "KAGUYA",
        "DLR-WAC-GLD100",
        "WAC_GLD100",
        "DLR-WAC-CSHADE",
        "WAC_CSHADE",
        "ISRO-M3",
        "ISRO-MINISAR",
        "IKI-LEND",
        "USGS-LGRS",
        "ROBBINS",
        "LROC-CURATED-WEB-MEDIA",
    }
)


class TerrainTier(int, Enum):
    """Canonical multi-scale distance tiers ordered fine -> coarse."""

    TIER_1_NEAR_FIELD = 1
    TIER_2_MID_FIELD = 2
    TIER_3_FAR_FIELD = 3


@dataclass(frozen=True)
class ProductCatalogRule:
    """Authoritative G2/G3 catalog rule for known NASA & excluded products."""

    product_identifier: str
    default_tier: TerrainTier
    nominal_resolution_m: float
    redistribution_tier: RedistributionTier
    min_latitude_deg: float = -90.0
    max_latitude_deg: float = 90.0
    notes: str = ""


NASA_LUNAR_PRODUCT_CATALOG: dict[str, ProductCatalogRule] = {
    "NAC_DTM": ProductCatalogRule(
        product_identifier="NAC_DTM",
        default_tier=TerrainTier.TIER_1_NEAR_FIELD,
        nominal_resolution_m=2.0,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        notes="NASA LROC NAC PDS /data/ DTM (<= 2-5 m/px).",
    ),
    "PGDA-104": ProductCatalogRule(
        product_identifier="PGDA-104",
        default_tier=TerrainTier.TIER_1_NEAR_FIELD,
        nominal_resolution_m=5.0,
        redistribution_tier=RedistributionTier.CONDITIONAL,
        notes="G2-DEC-007: 2022 13 Artemis III candidate sites (Zenodo v1.3 non-military review).",
    ),
    "PGDA-78-5M": ProductCatalogRule(
        product_identifier="PGDA-78-5M",
        default_tier=TerrainTier.TIER_1_NEAR_FIELD,
        nominal_resolution_m=5.0,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        notes="G2-DEC-002 Option A private research only (no Clones/).",
    ),
    "PGDA-81-5M": ProductCatalogRule(
        product_identifier="PGDA-81-5M",
        default_tier=TerrainTier.TIER_1_NEAR_FIELD,
        nominal_resolution_m=5.0,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        min_latitude_deg=-90.0,
        max_latitude_deg=-87.5,
        notes="G2-DEC-002 Option A private research only; coverage strictly 87.5S-90S.",
    ),
    "PGDA-78-20M": ProductCatalogRule(
        product_identifier="PGDA-78-20M",
        default_tier=TerrainTier.TIER_2_MID_FIELD,
        nominal_resolution_m=20.0,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        notes="G2-DEC-002 Option A private research only.",
    ),
    "PGDA-90-40M": ProductCatalogRule(
        product_identifier="PGDA-90-40M",
        default_tier=TerrainTier.TIER_2_MID_FIELD,
        nominal_resolution_m=40.0,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        notes="G2-DEC-002 Option A private research only.",
    ),
    "PGDA-90-80M": ProductCatalogRule(
        product_identifier="PGDA-90-80M",
        default_tier=TerrainTier.TIER_2_MID_FIELD,
        nominal_resolution_m=80.0,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        notes="G2-DEC-002 Option A private research only.",
    ),
    "PGDA-90-120M": ProductCatalogRule(
        product_identifier="PGDA-90-120M",
        default_tier=TerrainTier.TIER_3_FAR_FIELD,
        nominal_resolution_m=120.0,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        notes="G2-DEC-002 Option A private research only.",
    ),
    "PGDA-90-240M": ProductCatalogRule(
        product_identifier="PGDA-90-240M",
        default_tier=TerrainTier.TIER_3_FAR_FIELD,
        nominal_resolution_m=240.0,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        notes="G2-DEC-002 Option A private research only.",
    ),
    "LOLA-4-GDR-PURE": ProductCatalogRule(
        product_identifier="LOLA-4-GDR-PURE",
        default_tier=TerrainTier.TIER_3_FAR_FIELD,
        nominal_resolution_m=240.0,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        notes="Pure NASA PDS LOLA GDR only (never SLDEM2015).",
    ),
}

_NORMALIZED_PRODUCT_CATALOG: dict[str, ProductCatalogRule] = {
    re.sub(r"[_\s/]+", "-", key): rule for key, rule in NASA_LUNAR_PRODUCT_CATALOG.items()
}


def validate_product_governance(
    product_identifier: str,
    origin_class: OriginClass,
    redistribution_tier: RedistributionTier,
) -> ProductCatalogRule | None:
    """Enforce G2-DEC-001..008 catalog rules before admitting a product."""
    upper = product_identifier.strip().upper()
    normalized = re.sub(r"[_\s/]+", "-", upper)
    if origin_class is not OriginClass.NASA_SOLE:
        raise RealTerrainIntegrityError(
            f"G2-DEC-001 rejection: '{product_identifier}' "
            f"has non-NASA origin '{origin_class.value}'."
        )
    if redistribution_tier is RedistributionTier.BLOCKED:
        raise RealTerrainIntegrityError(
            f"G2 governance rejection: '{product_identifier}' has BLOCKED redistribution_tier."
        )
    for blocked in EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS:
        blocked_norm = re.sub(r"[_\s/]+", "-", blocked)
        if blocked in upper or blocked_norm in normalized:
            raise RealTerrainIntegrityError(
                f"Product '{product_identifier}' matches G2-excluded/blocked dataset '{blocked}'."
            )
    if "PGDA" in normalized and redistribution_tier is RedistributionTier.PUBLIC_ALLOWED:
        raise RealTerrainIntegrityError(
            f"G2-DEC-002/003 rejection: '{product_identifier}' cannot claim PUBLIC_ALLOWED."
        )
    rule = NASA_LUNAR_PRODUCT_CATALOG.get(upper) or _NORMALIZED_PRODUCT_CATALOG.get(normalized)
    if rule is not None:
        if (
            rule.redistribution_tier
            in {RedistributionTier.PRIVATE_RESEARCH_ONLY, RedistributionTier.CONDITIONAL}
            and redistribution_tier is RedistributionTier.PUBLIC_ALLOWED
        ):
            raise RealTerrainIntegrityError(
                f"G2-DEC-003 rejection: '{product_identifier}' cannot claim PUBLIC_ALLOWED."
            )
    return rule


def _sha256_fd(fd: int) -> str:
    """Compute SHA-256 over an already-opened read-only descriptor without closing it."""
    hasher = hashlib.sha256()
    dup_fd = os.dup(fd)
    with os.fdopen(dup_fd, "rb") as handle:
        handle.seek(0)
        while True:
            chunk = handle.read(_CHUNK_BYTES)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


class RealRasterSnapshotMode(str, Enum):
    """Supported immutable real-terrain lease strategies.

    Note: Bare writable hardlinks are intentionally excluded because a write
    through either hardlink mutates the shared inode for concurrent readers.
    """

    VERIFIED_READONLY_STORE = "VERIFIED_READONLY_STORE"
    ISOLATED_TEMP_COPY = "ISOLATED_TEMP_COPY"


@dataclass(frozen=True)
class RasterFileIdentity:
    """Captured inode, length, timestamp, and checksum identity for tamper detection."""

    st_dev: int
    st_ino: int
    st_size: int
    st_mtime_ns: int
    sha256_hex: str
    readonly_enforced: bool
    is_symlink: bool


@dataclass(frozen=True)
class RealRasterSourceSpec:
    """Trusted binding describing a validated real NASA lunar terrain raster."""

    source_id: str
    raster_path: Path
    expected_sha256: str | None = None
    manifest: TerrainDatasetManifest | None = None
    native_resolution_m: float | None = None
    elevation_uncertainty_m: float | None = None
    declared_center_tiepoint_override: bool = False
    allow_unspecified_area_or_point: PixelRegistration | None = None
    origin_class: OriginClass = OriginClass.NASA_SOLE
    redistribution_tier: RedistributionTier = RedistributionTier.PRIVATE_RESEARCH_ONLY
    product_identifier: str = "UNSPECIFIED_NASA_PRODUCT"

    def __post_init__(self) -> None:
        """Validate source id, checksum format, NASA-sole origin, product rules, and manifest."""
        if not self.source_id.strip():
            raise RealTerrainIntegrityError("source_id must be non-empty.")
        if self.expected_sha256 is not None and not _SHA256_RE.match(self.expected_sha256.lower()):
            raise RealTerrainIntegrityError("expected_sha256 must be a 64-char hex digest.")
        if self.origin_class is not OriginClass.NASA_SOLE:
            raise RealTerrainIntegrityError(
                "G2-DEC-001 policy violation: origin_class must be NASA_SOLE, "
                f"got {self.origin_class.value}."
            )
        validate_product_governance(
            self.product_identifier,
            self.origin_class,
            self.redistribution_tier,
        )
        if self.manifest is not None:
            report = validate_manifest(self.manifest)
            if report.has_errors:
                error_messages = [
                    item.message
                    for item in report.findings
                    if item.status is ValidationStatus.FAIL
                    and item.severity in {Severity.ERROR, Severity.CRITICAL}
                ]
                raise RealTerrainIntegrityError(
                    f"Real terrain manifest '{self.source_id}' failed governance validation: "
                    + ("; ".join(error_messages) if error_messages else "validation failed.")
                )
            if (
                self.expected_sha256 is not None
                and self.manifest.file.sha256.lower() != self.expected_sha256.lower()
            ):
                raise RealTerrainIntegrityError(
                    "RealRasterSourceSpec expected_sha256 conflicts with manifest file.sha256."
                )


def _check_no_symlinks_under_root(path: Path, root: Path | None) -> None:
    """Reject symlink at target or intermediate path components under trusted root."""
    if path.lstat().st_mode and stat.S_ISLNK(path.lstat().st_mode):
        raise RealTerrainIntegrityError(f"Refusing symlink terrain raster path: {path.name}")
    if root is None:
        return
    resolved_root = root.resolve()
    current = path
    while True:
        st = current.lstat()
        if stat.S_ISLNK(st.st_mode):
            raise RealTerrainIntegrityError(
                f"Refusing symlink component under store root: {current.name}"
            )
        if current == resolved_root or current.resolve() == resolved_root:
            break
        parent = current.parent
        if parent == current:
            raise RealTerrainIntegrityError("Raster path escapes trusted store root.")
        current = parent


def _try_set_readonly(path: Path) -> bool:
    """Set OS read-only permission flags conservatively without breaking Windows/POSIX."""
    try:
        current_mode = path.stat().st_mode
        readonly_mode = current_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
        if readonly_mode == 0:
            readonly_mode = stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH
        os.chmod(path, readonly_mode)
        return (path.stat().st_mode & stat.S_IWUSR) == 0
    except OSError:
        return False


def _restore_user_writable(path: Path) -> None:
    """Restore owner write permission before cleaning up a temporary or admitted file."""
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


class VerifiedRealRasterSession:
    """Single-open-dataset calculation lease with pre/post inode & checksum checks.

    Threat model:
    - Bare writable hardlinks are NEVER used because mutations through a shared
      inode silently invalidate calculations.
    - `VERIFIED_READONLY_STORE` opens a single GDAL `DatasetReader` (base IFD 0
      only) alongside a read-only OS file descriptor guard. It detects
      non-privileged concurrent truncation, in-place modification, or atomic
      path swap via `(st_dev, st_ino, st_size, st_mtime_ns)` comparisons on both
      `os.lstat(path)` and `os.fstat(guard_fd)` before and after computation,
      while computing SHA-256 at most once per session (never per ray). It does
      not defeat an attacker with root/administrator privileges mutating backing
      block devices.
    - `ISOLATED_TEMP_COPY` copies the raster in 4 MiB chunks into a request-local
      temporary directory while hashing once in flight, marks it read-only, opens
      a single `DatasetReader`, verifies identity before commit, and deletes the
      temporary directory cleanly on close or cancellation.
    """

    def __init__(
        self,
        spec: RealRasterSourceSpec,
        *,
        mode: RealRasterSnapshotMode = RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root: Path | None = None,
        temporary_parent: Path | None = None,
        verify_sha256_on_open: bool = True,
    ) -> None:
        self._spec = spec
        self._mode = mode
        self._trusted_root = trusted_root
        self._temporary_parent = temporary_parent
        self._verify_sha256_on_open = verify_sha256_on_open

        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None
        self._active_path: Path | None = None
        self._guard_fd: int | None = None
        self._dataset: rasterio.DatasetReader | None = None
        self._metadata: RasterMetadata | None = None
        self._crs_params: PolarStereographicParameters | None = None
        self._grid: PixelGridGeometry | None = None
        self._identity: RasterFileIdentity | None = None
        self._open_count = 0
        self._sha256_check_count = 0
        self._opened = False
        self._closed = False

    def __enter__(self) -> VerifiedRealRasterSession:
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def spec(self) -> RealRasterSourceSpec:
        return self._spec

    @property
    def mode(self) -> RealRasterSnapshotMode:
        return self._mode

    @property
    def open_count(self) -> int:
        return self._open_count

    @property
    def sha256_check_count(self) -> int:
        return self._sha256_check_count

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def dataset(self) -> rasterio.DatasetReader:
        """Return the active rasterio dataset reader when the lease is open."""
        if not self._opened or self._closed or self._dataset is None:
            raise RealTerrainIntegrityError("VerifiedRealRasterSession is not open.")
        return self._dataset

    @property
    def metadata(self) -> RasterMetadata:
        """Return inspected raster metadata for the active session."""
        if self._metadata is None:
            raise RealTerrainIntegrityError("VerifiedRealRasterSession is not open.")
        return self._metadata

    @property
    def crs_params(self) -> PolarStereographicParameters:
        """Return validated polar stereographic CRS parameters for the active session."""
        if self._crs_params is None:
            raise RealTerrainIntegrityError("VerifiedRealRasterSession is not open.")
        return self._crs_params

    @property
    def grid(self) -> PixelGridGeometry:
        """Return explicit affine pixel grid geometry for the active session."""
        if self._grid is None:
            raise RealTerrainIntegrityError("VerifiedRealRasterSession is not open.")
        return self._grid

    @property
    def identity(self) -> RasterFileIdentity:
        """Return pre-compute file inode, stat, and SHA-256 identity snapshot."""
        if self._identity is None:
            raise RealTerrainIntegrityError("VerifiedRealRasterSession is not open.")
        return self._identity

    @property
    def dataset_checksum_sha256(self) -> str:
        """Return verified lower-case SHA-256 hex digest for the session raster."""
        return self.identity.sha256_hex

    @property
    def active_path(self) -> Path:
        """Return the opened raster path (store object or isolated temporary copy)."""
        if not self._opened or self._closed or self._active_path is None:
            raise RealTerrainIntegrityError("VerifiedRealRasterSession is not open.")
        return self._active_path

    def _prepare_isolated_copy(
        self, source_path: Path, expected_sha: str | None
    ) -> tuple[Path, str]:
        """Copy raster in 4 MiB chunks into a request-local read-only snapshot directory."""
        if self._temporary_parent is not None:
            self._temporary_parent.mkdir(parents=True, exist_ok=True)
        self._temp_dir = tempfile.TemporaryDirectory(
            prefix="aurora_real_snap_",
            dir=str(self._temporary_parent) if self._temporary_parent is not None else None,
        )
        dest_path = Path(self._temp_dir.name) / source_path.name
        hasher = hashlib.sha256()
        with source_path.open("rb") as src, dest_path.open("wb") as dst:
            while True:
                chunk = src.read(_CHUNK_BYTES)
                if not chunk:
                    break
                hasher.update(chunk)
                dst.write(chunk)
        self._sha256_check_count += 1
        digest = hasher.hexdigest().lower()
        if expected_sha is not None and digest != expected_sha:
            raise RealTerrainIntegrityError(
                f"SHA-256 mismatch while isolating '{self._spec.source_id}'."
            )
        _try_set_readonly(dest_path)
        return dest_path, digest

    def open(self) -> None:
        """Validate source file, enforce store/snapshot integrity, and open IFD 0 dataset once."""
        if self._opened or self._closed:
            raise RealTerrainIntegrityError("VerifiedRealRasterSession cannot be reopened.")

        src_path = self._spec.raster_path
        expected_sha = (
            self._spec.expected_sha256.lower()
            if self._spec.expected_sha256 is not None
            else (
                self._spec.manifest.file.sha256.lower() if self._spec.manifest is not None else None
            )
        )
        try:
            if not src_path.exists():
                raise RealTerrainIntegrityError(
                    f"Real terrain raster missing for '{self._spec.source_id}'."
                )
            _check_no_symlinks_under_root(src_path, self._trusted_root)

            try:
                pre_meta = inspect_raster(src_path, inspect_content=False)
            except (RasterInspectionError, OSError, ValueError) as error:
                raise RealTerrainIntegrityError(
                    f"Invalid terrain payload for '{self._spec.source_id}': {error}"
                ) from error
            _ = pre_meta

            open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
            if self._mode is RealRasterSnapshotMode.ISOLATED_TEMP_COPY:
                active_path, digest = self._prepare_isolated_copy(src_path, expected_sha)
                self._guard_fd = os.open(active_path, open_flags)
            else:
                active_path = src_path
                self._guard_fd = os.open(active_path, open_flags)
                fd_stat = os.fstat(self._guard_fd)
                lstat_res = active_path.lstat()
                if not stat.S_ISREG(lstat_res.st_mode) or not stat.S_ISREG(fd_stat.st_mode):
                    raise RealTerrainIntegrityError(
                        "VERIFIED_READONLY_STORE requires regular file for "
                        f"'{self._spec.source_id}'."
                    )
                if int(lstat_res.st_nlink) != 1 or int(fd_stat.st_nlink) != 1:
                    raise RealTerrainIntegrityError(
                        "VERIFIED_READONLY_STORE refuses hardlinked files (st_nlink > 1); "
                        "use store admission or ISOLATED_TEMP_COPY."
                    )
                if self._verify_sha256_on_open or expected_sha is None:
                    digest = _sha256_fd(self._guard_fd).lower()
                    self._sha256_check_count += 1
                    if expected_sha is not None and digest != expected_sha:
                        raise RealTerrainIntegrityError(
                            f"SHA-256 verification failed for '{self._spec.source_id}'."
                        )
                else:
                    digest = expected_sha

            self._active_path = active_path
            fd_stat = os.fstat(self._guard_fd)
            lstat_res = active_path.lstat()
            if (
                int(fd_stat.st_dev) != int(lstat_res.st_dev)
                or int(fd_stat.st_ino) != int(lstat_res.st_ino)
                or int(fd_stat.st_size) != int(lstat_res.st_size)
            ):
                raise RealTerrainIntegrityError(
                    f"Concurrent path modification detected opening '{self._spec.source_id}'."
                )

            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
                dataset = rasterio.open(active_path)
            self._open_count += 1
            if dataset.count < 1 or dataset.crs is None:
                dataset.close()
                raise RealTerrainIntegrityError(
                    f"Raster '{self._spec.source_id}' must contain >= 1 band and explicit CRS."
                )
            self._dataset = dataset

            try:
                crs_params = parse_lunar_polar_stereographic_crs(
                    dataset.crs,
                    require_moon_me_or_spherical_moon=True,
                )
            except GeodesyError as error:
                raise RealTerrainIntegrityError(
                    f"Invalid lunar CRS on '{self._spec.source_id}': {error}"
                ) from error

            meta = inspect_raster(active_path, inspect_content=False)
            registration = meta.pixel_registration
            if registration is PixelRegistration.UNKNOWN:
                if self._spec.allow_unspecified_area_or_point is None:
                    raise RealTerrainIntegrityError(
                        f"Raster '{self._spec.source_id}' lacks explicit "
                        "AREA_OR_POINT registration."
                    )
                registration = self._spec.allow_unspecified_area_or_point

            if not isinstance(dataset.transform, Affine):
                raise RealTerrainIntegrityError("Raster lacks valid affine geotransform.")
            grid = PixelGridGeometry(
                transform=dataset.transform,
                width=dataset.width,
                height=dataset.height,
                pixel_registration=registration,
                declared_center_tiepoint_override=self._spec.declared_center_tiepoint_override,
            )

            self._metadata = meta
            self._crs_params = crs_params
            self._grid = grid
            self._identity = RasterFileIdentity(
                st_dev=int(fd_stat.st_dev),
                st_ino=int(fd_stat.st_ino),
                st_size=int(fd_stat.st_size),
                st_mtime_ns=int(fd_stat.st_mtime_ns),
                sha256_hex=digest,
                readonly_enforced=(lstat_res.st_mode & stat.S_IWUSR) == 0,
                is_symlink=stat.S_ISLNK(lstat_res.st_mode),
            )
            self._opened = True
        except BaseException:
            self.close()
            raise

    def verify_unchanged_before_commit(self) -> None:
        """Verify open descriptor and path metadata match open-time identity."""
        if not self._opened or self._closed or self._guard_fd is None or self._active_path is None:
            raise RealTerrainIntegrityError("Session is not active for pre-commit verification.")
        if self._identity is None:
            raise RealTerrainIntegrityError("Session identity was never recorded.")

        try:
            fd_stat = os.fstat(self._guard_fd)
            path_stat = self._active_path.lstat()
        except OSError as error:
            raise RealTerrainIntegrityError(
                f"Backing file became inaccessible mid-calculation for '{self._spec.source_id}'."
            ) from error

        if stat.S_ISLNK(path_stat.st_mode):
            raise RealTerrainIntegrityError(
                "Backing file was replaced with a symlink mid-calculation."
            )
        if (
            int(fd_stat.st_dev) != self._identity.st_dev
            or int(fd_stat.st_ino) != self._identity.st_ino
            or int(fd_stat.st_size) != self._identity.st_size
            or int(fd_stat.st_mtime_ns) != self._identity.st_mtime_ns
        ):
            raise RealTerrainIntegrityError(
                f"In-place mutation detected mid-calculation for '{self._spec.source_id}'."
            )
        if (
            int(path_stat.st_dev) != self._identity.st_dev
            or int(path_stat.st_ino) != self._identity.st_ino
            or int(path_stat.st_size) != self._identity.st_size
            or int(path_stat.st_mtime_ns) != self._identity.st_mtime_ns
        ):
            raise RealTerrainIntegrityError(
                f"Path swap or modification detected mid-calculation for '{self._spec.source_id}'."
            )
        if self._mode is RealRasterSnapshotMode.VERIFIED_READONLY_STORE and (
            int(fd_stat.st_nlink) != 1 or int(path_stat.st_nlink) != 1
        ):
            raise RealTerrainIntegrityError(
                "Hardlink created against VERIFIED_READONLY_STORE file mid-calculation."
            )

    def close(self) -> None:
        """Close open dataset and descriptor handles before cleaning up temp snapshot."""
        self._closed = True
        errors: list[BaseException] = []
        if self._dataset is not None:
            try:
                self._dataset.close()
            except BaseException as error:
                errors.append(error)
            self._dataset = None
        if self._guard_fd is not None:
            try:
                os.close(self._guard_fd)
            except BaseException as error:
                errors.append(error)
            self._guard_fd = None
        if self._temp_dir is not None:
            if self._active_path is not None and self._active_path.exists():
                _restore_user_writable(self._active_path)
            try:
                self._temp_dir.cleanup()
            except BaseException as error:
                errors.append(error)
            self._temp_dir = None
        self._active_path = None
        if errors:
            raise RealTerrainIntegrityError(
                f"Cleanup failure closing session for '{self._spec.source_id}': {errors[0]}"
            )


class VerifiedRealRasterStore:
    """Content-addressed local read-only admission store for verified NASA DEMs."""

    def __init__(self, store_root: Path) -> None:
        self._store_root = store_root.resolve()
        self._store_root.mkdir(parents=True, exist_ok=True)

    @property
    def store_root(self) -> Path:
        return self._store_root

    def admit_raster(
        self,
        source_path: Path,
        source_id: str,
        *,
        expected_sha256: str | None = None,
        manifest: TerrainDatasetManifest | None = None,
        native_resolution_m: float | None = None,
        elevation_uncertainty_m: float | None = None,
    ) -> RealRasterSourceSpec:
        """Verify and copy a validated GeoTIFF into the read-only content-addressed store."""
        _check_no_symlinks_under_root(source_path, None)
        try:
            inspect_raster(source_path, inspect_content=False)
        except (RasterInspectionError, OSError, ValueError) as error:
            raise RealTerrainIntegrityError(
                f"Cannot admit invalid terrain payload: {error}"
            ) from error

        digest = sha256_file(source_path).lower()
        if expected_sha256 is not None and digest != expected_sha256.lower():
            raise RealTerrainIntegrityError("Admission aborted: source SHA-256 mismatch.")

        safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", source_id).strip("_") or "raster"
        target_dir = self._store_root / safe_id
        target_dir.mkdir(parents=True, exist_ok=True)
        dest_path = target_dir / f"{digest[:16]}.tif"

        needs_existing_verify = True
        if not dest_path.exists():
            fd, raw_tmp = tempfile.mkstemp(
                prefix=f"{digest[:16]}.",
                suffix=".admit.tmp",
                dir=str(target_dir),
            )
            tmp_path = Path(raw_tmp)
            hasher = hashlib.sha256()
            try:
                with os.fdopen(fd, "wb") as dst, source_path.open("rb") as src:
                    while True:
                        chunk = src.read(_CHUNK_BYTES)
                        if not chunk:
                            break
                        hasher.update(chunk)
                        dst.write(chunk)
                if hasher.hexdigest().lower() != digest:
                    raise RealTerrainIntegrityError(
                        "Concurrent modification during admission copy."
                    )
                if sha256_file(tmp_path).lower() != digest:
                    raise RealTerrainIntegrityError(
                        "Admitted staging copy failed post-write SHA-256 verification."
                    )
                _try_set_readonly(tmp_path)
                try:
                    tmp_path.replace(dest_path)
                    needs_existing_verify = False
                except (PermissionError, FileExistsError):
                    if not dest_path.exists():
                        raise
            finally:
                if tmp_path.exists():
                    _restore_user_writable(tmp_path)
                    tmp_path.unlink(missing_ok=True)
        if needs_existing_verify:
            dest_lstat = dest_path.lstat()
            if (
                stat.S_ISLNK(dest_lstat.st_mode)
                or not stat.S_ISREG(dest_lstat.st_mode)
                or int(dest_lstat.st_nlink) != 1
            ):
                raise RealTerrainIntegrityError(
                    "Existing store object violates single-link regular-file immutability."
                )
            if sha256_file(dest_path).lower() != digest:
                raise RealTerrainIntegrityError(
                    "Existing store object failed SHA-256 verification."
                )
            _try_set_readonly(dest_path)

        spec = RealRasterSourceSpec(
            source_id=source_id,
            raster_path=dest_path,
            expected_sha256=digest,
            manifest=manifest,
            native_resolution_m=native_resolution_m,
            elevation_uncertainty_m=elevation_uncertainty_m,
            origin_class=manifest.governance.origin_class
            if manifest is not None
            else OriginClass.NASA_SOLE,
            redistribution_tier=(
                manifest.governance.redistribution_tier
                if manifest is not None
                else RedistributionTier.PRIVATE_RESEARCH_ONLY
            ),
            product_identifier=(
                manifest.product_identifier if manifest is not None else "UNSPECIFIED_NASA_PRODUCT"
            ),
        )
        # Validate CRS and registration eagerly on admission via a temporary read session.
        with VerifiedRealRasterSession(
            spec,
            mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
            trusted_root=self._store_root,
            verify_sha256_on_open=False,
        ):
            pass
        return spec
