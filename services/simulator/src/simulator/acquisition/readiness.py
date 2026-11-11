"""Non-downloading local NASA staging readiness & fail-closed preflight verification helpers."""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from simulator.acquisition.guards import AcquisitionGovernanceError, ensure_safe_contained_target
from simulator.data_validation.integrity import inspect_file_signature, sha256_file
from simulator.data_validation.manifests import RedistributionTier


class StageFileStatus(StrEnum):
    """Verification outcome for a staged local NASA file relative to documented expectations."""

    MISSING = "MISSING"
    READY_UNPINNED = "READY_UNPINNED"
    READY_VERIFIED = "READY_VERIFIED"
    CORRUPT_OR_INVALID = "CORRUPT_OR_INVALID"


@dataclass(frozen=True)
class StageFileExpectation:
    """Authoritative non-downloading size/checksum expectation for a candidate NASA file."""

    relative_path: str
    product_identifier: str
    expected_bytes: int
    expected_sha256: str | None = None
    expect_raster_tiff: bool = True
    redistribution_tier: RedistributionTier = RedistributionTier.PRIVATE_RESEARCH_ONLY


@dataclass(frozen=True)
class StagedFileReport:
    """Path-free inspection summary for a single candidate NASA asset in `data/raw`."""

    relative_path: str
    product_identifier: str
    status: StageFileStatus
    observed_bytes: int | None
    observed_sha256: str | None
    signature: str | None
    detail: str


@dataclass(frozen=True)
class StageReadinessSummary:
    """Aggregated staging status for an ordered local NASA verification bundle."""

    stage_name: str
    reports: tuple[StagedFileReport, ...]

    @property
    def missing_paths(self) -> tuple[str, ...]:
        return tuple(
            item.relative_path for item in self.reports if item.status is StageFileStatus.MISSING
        )

    @property
    def corrupt_paths(self) -> tuple[str, ...]:
        return tuple(
            item.relative_path
            for item in self.reports
            if item.status is StageFileStatus.CORRUPT_OR_INVALID
        )

    @property
    def has_corrupt_files(self) -> bool:
        return bool(self.corrupt_paths)

    @property
    def ready_to_execute(self) -> bool:
        return bool(self.reports) and all(
            item.status in {StageFileStatus.READY_UNPINNED, StageFileStatus.READY_VERIFIED}
            for item in self.reports
        )


# Stage 1: Site01 / Connecting Ridge (PGDA 78, 204,906,884 B total; no upstream SHA-256).
STAGE_1_SITE01_EXPECTATIONS: tuple[StageFileExpectation, ...] = (
    StageFileExpectation("lola/site01/Site01_final_adj_5mpp_surf.tif", "PGDA-78-5M", 40_980_810),
    StageFileExpectation("lola/site01/Site01_final_adj_5mpp_ldec.tif", "PGDA-78-5M", 40_980_744),
    StageFileExpectation("lola/site01/Site01_final_adj_5mpp_toterr.tif", "PGDA-78-5M", 40_980_810),
    StageFileExpectation("lola/site01/Site01_final_adj_5mpp_slp.tif", "PGDA-78-5M", 40_980_776),
    StageFileExpectation("lola/site01/Site01_final_adj_5mpp_slperr.tif", "PGDA-78-5M", 40_980_810),
    StageFileExpectation(
        "lola/site01/Site01_ROIs.tgz",
        "PGDA-78-ROI-ANCILLARY",
        2_934,
        expect_raster_tiff=False,
        redistribution_tier=RedistributionTier.CONDITIONAL,
    ),
)

# Stage 2: PGDA Product 90 80 m/px south polar regional bundle (809,853,466 B total).
STAGE_2_PGDA90_80M_EXPECTATIONS: tuple[StageFileExpectation, ...] = (
    StageFileExpectation("lola/pgda90/LDEM_80S_80MPP_ADJ.TIF", "PGDA-90-80M", 189_158_392),
    StageFileExpectation("lola/pgda90/LDEC_80S_80MPP_ADJ.TIF", "PGDA-90-80M", 115_657_642),
    StageFileExpectation("lola/pgda90/LDEM_80S_80MPP_ADJ_EFFRES.TIF", "PGDA-90-80M", 250_228_467),
    StageFileExpectation("lola/pgda90/LDEM_80S_80MPP_ADJ_ERR.TIF", "PGDA-90-80M", 254_808_965),
)

# Stage 3: PGDA Product 90 240 m/px far-field south polar bundle (745,797,917 B total).
STAGE_3_PGDA90_240M_EXPECTATIONS: tuple[StageFileExpectation, ...] = (
    StageFileExpectation("lola/pgda90/LDEM_60S_240MPP_ADJ.TIF", "PGDA-90-240M", 218_961_039),
    StageFileExpectation("lola/pgda90/LDEM_60S_240MPP_ADJ_EFFRES.TIF", "PGDA-90-240M", 259_831_703),
    StageFileExpectation("lola/pgda90/LDEM_60S_240MPP_ADJ_ERR.TIF", "PGDA-90-240M", 267_005_175),
)

# Documented G0 scratch-verified NASA sample digests from DATA_DOWNLOAD_AND_EXTRACTION_REPORT.md.
BASELINE_CONTROL_SAMPLE_EXPECTATIONS: tuple[StageFileExpectation, ...] = (
    StageFileExpectation(
        "lroc/nac_dtm/NAC_DTM_SHACKRDGE02.LBL",
        "NAC_DTM",
        3_590,
        expected_sha256="cd901f773d194e04bdeca2f9b3b33aaae7e5b88d05be16d32d2fd45a97546e72",
        expect_raster_tiff=False,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
    ),
    StageFileExpectation(
        "lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF",
        "NAC_DTM",
        10_073_090,
        expected_sha256="89d19c6ba6b0c987b503cedc3324606d9fd61d522f83db9788d3314c45f80c8a",
        expect_raster_tiff=True,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
    ),
    StageFileExpectation(
        "lola/pgda69/LPSR_85S_060M_201608.TIF",
        "PGDA-69-PSR",
        656_183,
        expected_sha256="e9544c081dd4e36f079e92bc3a376d0913857a61a4a53c209175c081762de43c",
        expect_raster_tiff=True,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
    ),
)

_DECEPTIVE_SIGNATURES = frozenset({"EMPTY", "GIT_LFS_POINTER", "HTML_OR_XML_ERROR_PAGE"})


def _is_truthy(raw_value: str | None) -> bool:
    return (raw_value or "").strip().lower() in {"1", "true", "yes", "on"}


def real_data_tests_enabled(env: Mapping[str, str] | None = None) -> tuple[bool, str]:
    """Enforce dual opt-in + fail-closed CI guard before running local real-data verification."""
    source = os.environ if env is None else env
    if _is_truthy(source.get("CI")) or _is_truthy(source.get("GITHUB_ACTIONS")):
        return (False, "Blocked under CI environment (CI builds must remain synthetic-only).")
    if source.get("AURORA_RUN_REAL_DATA", "").strip() != "1":
        return (
            False,
            "Local NASA real-data tests are disabled by default (set AURORA_RUN_REAL_DATA=1).",
        )
    return (True, "Local real-data verification explicitly enabled outside CI.")


def default_data_root(repo_root: Path | None = None, env: Mapping[str, str] | None = None) -> Path:
    """Resolve `AURORA_DATA_ROOT` or `<repo_root>/data` without traversing above repo root."""
    source = os.environ if env is None else env
    override = source.get("AURORA_DATA_ROOT", "").strip()
    if override:
        return Path(override).resolve()
    root = Path(__file__).resolve().parents[4] if repo_root is None else repo_root.resolve()
    return root / "data"


def resolve_contained_path(raw_root: Path, relative_path: str) -> Path:
    try:
        return ensure_safe_contained_target(raw_root, relative_path)
    except AcquisitionGovernanceError as error:
        raise ValueError(str(error)) from error


_resolve_contained_path = resolve_contained_path


def evaluate_staged_file(expectation: StageFileExpectation, raw_root: Path) -> StagedFileReport:
    """Inspect a local staged NASA asset fail-closed without downloading or dereferencing links."""
    base = raw_root.resolve()
    try:
        resolved = _resolve_contained_path(raw_root, expectation.relative_path)
    except ValueError as error:
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.CORRUPT_OR_INVALID,
            observed_bytes=None,
            observed_sha256=None,
            signature=None,
            detail=str(error),
        )
    raw_candidate = base / expectation.relative_path

    try:
        lstat_res = os.lstat(raw_candidate)
    except FileNotFoundError:
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.MISSING,
            observed_bytes=None,
            observed_sha256=None,
            signature=None,
            detail="Staged file not present locally.",
        )

    if stat.S_ISLNK(lstat_res.st_mode) or raw_candidate.is_symlink():
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.CORRUPT_OR_INVALID,
            observed_bytes=lstat_res.st_size,
            observed_sha256=None,
            signature=None,
            detail="Symlinked raster/support assets are rejected under staging security rules.",
        )
    if not stat.S_ISREG(lstat_res.st_mode):
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.CORRUPT_OR_INVALID,
            observed_bytes=None,
            observed_sha256=None,
            signature=None,
            detail="Staged path is not a regular file.",
        )

    observed_bytes = lstat_res.st_size
    sig = inspect_file_signature(resolved)
    if sig in _DECEPTIVE_SIGNATURES:
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.CORRUPT_OR_INVALID,
            observed_bytes=observed_bytes,
            observed_sha256=None,
            signature=sig,
            detail=f"Deceptive or empty payload signature '{sig}' detected.",
        )
    if expectation.expect_raster_tiff and sig not in {"TIFF", "BIGTIFF"}:
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.CORRUPT_OR_INVALID,
            observed_bytes=observed_bytes,
            observed_sha256=None,
            signature=sig,
            detail=f"Expected TIFF/BIGTIFF header for raster asset, got '{sig}'.",
        )
    if observed_bytes != expectation.expected_bytes:
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.CORRUPT_OR_INVALID,
            observed_bytes=observed_bytes,
            observed_sha256=None,
            signature=sig,
            detail=f"Size mismatch: expected {expectation.expected_bytes}, got {observed_bytes}.",
        )

    digest = sha256_file(resolved).lower()
    if expectation.expected_sha256 is not None:
        pinned = expectation.expected_sha256.lower()
        if digest != pinned:
            return StagedFileReport(
                relative_path=expectation.relative_path,
                product_identifier=expectation.product_identifier,
                status=StageFileStatus.CORRUPT_OR_INVALID,
                observed_bytes=observed_bytes,
                observed_sha256=digest,
                signature=sig,
                detail=f"SHA-256 mismatch against pinned digest {pinned}.",
            )
        return StagedFileReport(
            relative_path=expectation.relative_path,
            product_identifier=expectation.product_identifier,
            status=StageFileStatus.READY_VERIFIED,
            observed_bytes=observed_bytes,
            observed_sha256=digest,
            signature=sig,
            detail="Staged asset matches expected bytes and pinned SHA-256.",
        )

    return StagedFileReport(
        relative_path=expectation.relative_path,
        product_identifier=expectation.product_identifier,
        status=StageFileStatus.READY_UNPINNED,
        observed_bytes=observed_bytes,
        observed_sha256=digest,
        signature=sig,
        detail=(
            "Byte length and file header match manifest; "
            "SHA-256 computed awaiting Step 9/15 manifest pin."
        ),
    )


def evaluate_stage_readiness(
    stage_name: str,
    expectations: Sequence[StageFileExpectation],
    raw_root: Path,
) -> StageReadinessSummary:
    """Evaluate all expected files for a staged verification bundle without network I/O."""
    reports = tuple(evaluate_staged_file(item, raw_root) for item in expectations)
    return StageReadinessSummary(stage_name=stage_name, reports=reports)
