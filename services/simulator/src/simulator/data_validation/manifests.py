"""Versioned, storage-independent terrain dataset manifests."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from simulator.data_validation.models import (
    PixelRegistration,
    Severity,
    ValidationReport,
    ValidationStatus,
    finding,
)


class DatasetCategory(str, Enum):
    ELEVATION = "ELEVATION"
    UNCERTAINTY = "UNCERTAINTY"
    EFFECTIVE_RESOLUTION = "EFFECTIVE_RESOLUTION"
    COVERAGE = "COVERAGE"


class UsageStatus(str, Enum):
    CANDIDATE = "CANDIDATE"
    APPROVED = "APPROVED"
    BLOCKED = "BLOCKED"


class RedistributionStatus(str, Enum):
    UNKNOWN = "UNKNOWN"
    PRIVATE_ONLY = "PRIVATE_ONLY"
    APPROVED = "APPROVED"
    BLOCKED = "BLOCKED"


class AcquisitionStatus(str, Enum):
    DISCOVERED = "DISCOVERED"
    AVAILABLE_LOCALLY = "AVAILABLE_LOCALLY"
    BLOCKED = "BLOCKED"


class VerificationStatus(str, Enum):
    UNVERIFIED = "UNVERIFIED"
    STRUCTURALLY_VALIDATED = "STRUCTURALLY_VALIDATED"
    SCIENTIFICALLY_REVIEWED = "SCIENTIFICALLY_REVIEWED"


@dataclass(frozen=True)
class SpatialMetadata:
    crs: str | None
    coordinate_reference_frame: str | None
    horizontal_datum: str | None
    vertical_datum: str | None
    coordinate_units: str | None
    bounds: tuple[float, float, float, float] | None
    pixel_registration: PixelRegistration
    resolution: tuple[float, float] | None
    width: int | None
    height: int | None
    band_names: tuple[str, ...] = ()
    axis_order: str | None = None


@dataclass(frozen=True)
class FileInformation:
    storage_reference: str
    file_format: str
    size_bytes: int | None
    sha256: str | None
    nodata: str | None
    data_type: str | None


@dataclass(frozen=True)
class ScientificMetadata:
    elevation_units: str | None
    uncertainty_dataset_id: str | None = None
    effective_resolution_dataset_id: str | None = None
    effective_resolution_description: str | None = None
    interpolation_limitations: str | None = None
    coverage_limitations: str | None = None


@dataclass(frozen=True)
class Provenance:
    source_url: str
    documentation_url: str | None
    acquisition_date_utc: str | None
    processing_history: tuple[str, ...]
    software_versions: dict[str, str]
    attribution_requirements: str | None
    source_citation: str | None


@dataclass(frozen=True)
class Governance:
    usage_status: UsageStatus
    redistribution_status: RedistributionStatus
    acquisition_status: AcquisitionStatus
    verification_status: VerificationStatus


@dataclass(frozen=True)
class TerrainDatasetManifest:
    schema_version: int
    dataset_id: str
    name: str
    version: str
    provider: str
    product_identifier: str
    description: str
    category: DatasetCategory
    spatial: SpatialMetadata
    file: FileInformation
    scientific: ScientificMetadata
    provenance: Provenance
    governance: Governance
    synthetic: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Provide a portable, JSON-ready representation without local file paths."""
        result = asdict(self)
        result["category"] = self.category.value
        result["spatial"]["pixel_registration"] = self.spatial.pixel_registration.value
        for key, value in asdict(self.governance).items():
            result["governance"][key] = value.value
        return result


def validate_manifest(manifest: TerrainDatasetManifest) -> ValidationReport:
    """Validate manifest structure, not scientific correctness or permissions."""
    report = ValidationReport(manifest.dataset_id)
    required = {
        "dataset_id": manifest.dataset_id,
        "name": manifest.name,
        "version": manifest.version,
        "provider": manifest.provider,
        "product_identifier": manifest.product_identifier,
        "description": manifest.description,
        "storage_reference": manifest.file.storage_reference,
        "file_format": manifest.file.file_format,
        "source_url": manifest.provenance.source_url,
    }
    for field_name, value in required.items():
        valid = bool(value and str(value).strip())
        report.add(
            finding(
                f"manifest.required.{field_name}",
                manifest.dataset_id,
                "manifest_required",
                ValidationStatus.PASS if valid else ValidationStatus.FAIL,
                Severity.INFO if valid else Severity.ERROR,
                "Required manifest field is present."
                if valid
                else "Required manifest field is missing.",
                {"field": field_name, "value": value},
            )
        )
    crs_valid = bool(manifest.spatial.crs)
    report.add(
        finding(
            "manifest.spatial.crs",
            manifest.dataset_id,
            "spatial_crs",
            ValidationStatus.PASS if crs_valid else ValidationStatus.FAIL,
            Severity.INFO if crs_valid else Severity.ERROR,
            "Spatial CRS is declared."
            if crs_valid
            else "Spatial CRS is required for registration.",
        )
    )
    schema_ok = manifest.schema_version == 1
    report.add(
        finding(
            "manifest.schema_version",
            manifest.dataset_id,
            "schema_version",
            ValidationStatus.PASS if schema_ok else ValidationStatus.FAIL,
            Severity.INFO if schema_ok else Severity.ERROR,
            "Supported manifest schema version."
            if schema_ok
            else "Unsupported manifest schema version.",
            {"schema_version": manifest.schema_version},
            {"schema_version": 1},
        )
    )
    if manifest.file.size_bytes is None or not manifest.file.sha256:
        report.add(
            finding(
                "manifest.integrity_fields",
                manifest.dataset_id,
                "integrity_fields",
                ValidationStatus.WARNING,
                Severity.WARNING,
                "Size or SHA-256 is not declared; integrity cannot be fully verified.",
            )
        )
    else:
        report.add(
            finding(
                "manifest.integrity_fields",
                manifest.dataset_id,
                "integrity_fields",
                ValidationStatus.PASS,
                Severity.INFO,
                "Size and SHA-256 are declared.",
            )
        )
    return report
