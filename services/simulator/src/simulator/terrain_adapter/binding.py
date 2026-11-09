"""Eligibility and request-scoped identity for approved synthetic fixtures."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from simulator.data_validation.manifests import (
    AcquisitionStatus,
    DatasetCategory,
    TerrainDatasetManifest,
    UsageStatus,
    VerificationStatus,
)

SYNTHETIC_COORDINATE_MODEL = "AURORA_SYNTHETIC_LON_LAT_DEG_V1"


class SyntheticBindingError(ValueError):
    """Raised when a synthetic binding cannot be created or consumed safely."""


class BindingState(str, Enum):
    """The one-way usability state of a request-local fixture binding."""

    ACTIVE = "ACTIVE"
    INVALIDATED = "INVALIDATED"


@dataclass(frozen=True)
class SyntheticRasterBinding:
    """Request-scoped synthetic fixture identity; never contains an absolute path."""

    dataset_id: str
    version: str
    manifest_identity: str
    storage_reference: str
    expected_size_bytes: int
    expected_sha256: str
    width: int
    height: int
    coordinate_model: str

    @classmethod
    def from_manifest(cls, manifest: TerrainDatasetManifest) -> SyntheticRasterBinding:
        """Pin the scalar identity of one resolver-authorized M1 fixture.

        The application service, not this value object, establishes resolver
        authority. Copying scalar fields keeps later registry or nested-metadata
        mutation from changing an active request's identity.
        """
        if not manifest.synthetic:
            raise SyntheticBindingError("only synthetic manifests are eligible for M1")
        if manifest.category is not DatasetCategory.ELEVATION:
            raise SyntheticBindingError("M1 requires an elevation fixture")
        if manifest.governance.usage_status is not UsageStatus.APPROVED:
            raise SyntheticBindingError("synthetic fixture is not approved for M1 use")
        if manifest.governance.acquisition_status is not AcquisitionStatus.AVAILABLE_LOCALLY:
            raise SyntheticBindingError("synthetic fixture is not locally available")
        if manifest.governance.verification_status is not VerificationStatus.STRUCTURALLY_VALIDATED:
            raise SyntheticBindingError("synthetic fixture is not structurally validated")
        if manifest.file.size_bytes is None or not manifest.file.sha256:
            raise SyntheticBindingError("synthetic binding requires declared size and SHA-256")
        if type(manifest.file.size_bytes) is not int or manifest.file.size_bytes < 0:
            raise SyntheticBindingError("synthetic binding requires a non-negative declared size")
        if len(manifest.file.sha256) != 64 or any(
            character not in "0123456789abcdefABCDEF" for character in manifest.file.sha256
        ):
            raise SyntheticBindingError("synthetic binding requires a valid SHA-256")
        if manifest.spatial.width is None or manifest.spatial.height is None:
            raise SyntheticBindingError("synthetic binding requires declared raster dimensions")
        if (
            type(manifest.spatial.width) is not int
            or type(manifest.spatial.height) is not int
            or manifest.spatial.width <= 0
            or manifest.spatial.height <= 0
        ):
            raise SyntheticBindingError("synthetic binding requires positive raster dimensions")
        if manifest.spatial.coordinate_reference_frame != SYNTHETIC_COORDINATE_MODEL:
            raise SyntheticBindingError("unsupported synthetic coordinate model")
        raw_reference = manifest.file.storage_reference.replace("\\", "/")
        reference = Path(manifest.file.storage_reference)
        if (
            not manifest.file.storage_reference
            or "\x00" in manifest.file.storage_reference
            or reference.is_absolute()
            or any(part in {"", ".", ".."} for part in raw_reference.split("/"))
        ):
            raise SyntheticBindingError("storage reference must be relative and contained")
        return cls(
            dataset_id=manifest.dataset_id,
            version=manifest.version,
            manifest_identity=f"{manifest.dataset_id}:{manifest.version}:{manifest.schema_version}",
            storage_reference=manifest.file.storage_reference,
            expected_size_bytes=manifest.file.size_bytes,
            expected_sha256=manifest.file.sha256.lower(),
            width=manifest.spatial.width,
            height=manifest.spatial.height,
            coordinate_model=manifest.spatial.coordinate_reference_frame,
        )


class SyntheticRasterLease:
    """One-way runtime usability guard shared by a provider and its service."""

    def __init__(self, binding: SyntheticRasterBinding) -> None:
        self._binding = binding
        self._state = BindingState.ACTIVE

    @property
    def binding(self) -> SyntheticRasterBinding:
        return self._binding

    @property
    def state(self) -> BindingState:
        return self._state

    def require_active(self) -> None:
        if self._state is not BindingState.ACTIVE:
            raise SyntheticBindingError("synthetic raster binding is invalidated")

    def invalidate(self) -> None:
        """Permanently disable this lease; repeated invalidation is safe."""
        self._state = BindingState.INVALIDATED
