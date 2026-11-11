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


class OriginClass(str, Enum):
    NASA_SOLE = "NASA_SOLE"
    MIXED_ORIGIN = "MIXED_ORIGIN"
    NON_NASA = "NON_NASA"
    SYNTHETIC = "SYNTHETIC"
    UNKNOWN = "UNKNOWN"


class RedistributionTier(str, Enum):
    PUBLIC_ALLOWED = "PUBLIC_ALLOWED"
    PRIVATE_RESEARCH_ONLY = "PRIVATE_RESEARCH_ONLY"
    CONDITIONAL = "CONDITIONAL"
    BLOCKED = "BLOCKED"


class AccessControlTier(str, Enum):
    PUBLIC_OPEN = "PUBLIC_OPEN"
    OPEN_ARCHIVE_PRIVATE_USE = "OPEN_ARCHIVE_PRIVATE_USE"
    RESTRICTED = "RESTRICTED"
    BLOCKED = "BLOCKED"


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
    declared_center_tiepoint_override: bool = False
    provisional_flags: tuple[str, ...] = ()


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
    effective_resolution_m: float | None = None
    effective_resolution_kind: str | None = None


@dataclass(frozen=True)
class Provenance:
    source_url: str
    documentation_url: str | None
    acquisition_date_utc: str | None
    processing_history: tuple[str, ...]
    software_versions: dict[str, str]
    attribution_requirements: str | None
    source_citation: str | None
    source_archive: str | None = None
    mission_instrument: str | None = None
    license_or_terms_ref: str | None = None


@dataclass(frozen=True)
class Governance:
    usage_status: UsageStatus
    redistribution_status: RedistributionStatus
    acquisition_status: AcquisitionStatus
    verification_status: VerificationStatus
    origin_class: OriginClass = OriginClass.UNKNOWN
    redistribution_tier: RedistributionTier = RedistributionTier.PRIVATE_RESEARCH_ONLY
    access_control_tier: AccessControlTier = AccessControlTier.OPEN_ARCHIVE_PRIVATE_USE
    blocker_ref: str | None = None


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
        for key, value in result["governance"].items():
            if isinstance(value, Enum):
                result["governance"][key] = value.value
        return result

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> TerrainDatasetManifest:
        """Reconstruct a manifest from serialized JSON dictionaries (schema v1 or v2)."""
        spatial_raw = dict(payload["spatial"])
        spatial_raw["pixel_registration"] = PixelRegistration(spatial_raw["pixel_registration"])
        if "bounds" in spatial_raw and spatial_raw["bounds"] is not None:
            spatial_raw["bounds"] = tuple(float(v) for v in spatial_raw["bounds"])
        if "resolution" in spatial_raw and spatial_raw["resolution"] is not None:
            spatial_raw["resolution"] = tuple(float(v) for v in spatial_raw["resolution"])
        spatial_raw["band_names"] = tuple(spatial_raw.get("band_names", ()))
        spatial_raw["provisional_flags"] = tuple(spatial_raw.get("provisional_flags", ()))

        prov_raw = dict(payload["provenance"])
        prov_raw["processing_history"] = tuple(prov_raw.get("processing_history", ()))

        gov_raw = dict(payload["governance"])
        gov = Governance(
            usage_status=UsageStatus(gov_raw["usage_status"]),
            redistribution_status=RedistributionStatus(gov_raw["redistribution_status"]),
            acquisition_status=AcquisitionStatus(gov_raw["acquisition_status"]),
            verification_status=VerificationStatus(gov_raw["verification_status"]),
            origin_class=OriginClass(gov_raw.get("origin_class", OriginClass.UNKNOWN.value)),
            redistribution_tier=RedistributionTier(
                gov_raw.get("redistribution_tier", RedistributionTier.PRIVATE_RESEARCH_ONLY.value)
            ),
            access_control_tier=AccessControlTier(
                gov_raw.get("access_control_tier", AccessControlTier.OPEN_ARCHIVE_PRIVATE_USE.value)
            ),
            blocker_ref=gov_raw.get("blocker_ref"),
        )
        return cls(
            schema_version=int(payload["schema_version"]),
            dataset_id=str(payload["dataset_id"]),
            name=str(payload["name"]),
            version=str(payload["version"]),
            provider=str(payload["provider"]),
            product_identifier=str(payload["product_identifier"]),
            description=str(payload["description"]),
            category=DatasetCategory(payload["category"]),
            spatial=SpatialMetadata(**spatial_raw),
            file=FileInformation(**payload["file"]),
            scientific=ScientificMetadata(**payload["scientific"]),
            provenance=Provenance(**prov_raw),
            governance=gov,
            synthetic=bool(payload.get("synthetic", False)),
        )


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
    schema_ok = manifest.schema_version in {1, 2}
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
            {"supported_schema_versions": [1, 2]},
        )
    )
    has_size = isinstance(manifest.file.size_bytes, int) and manifest.file.size_bytes > 0
    has_sha = bool(
        manifest.file.sha256
        and len(manifest.file.sha256) == 64
        and all(ch in "0123456789abcdefABCDEF" for ch in manifest.file.sha256)
    )
    if not (has_size and has_sha):
        integrity_status = ValidationStatus.WARNING if manifest.synthetic else ValidationStatus.FAIL
        integrity_severity = Severity.WARNING if manifest.synthetic else Severity.ERROR
        report.add(
            finding(
                "manifest.integrity_fields",
                manifest.dataset_id,
                "integrity_fields",
                integrity_status,
                integrity_severity,
                "Size and SHA-256 are mandatory for non-synthetic manifests."
                if not manifest.synthetic
                else "Size or SHA-256 is not declared; integrity cannot be fully verified.",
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

    if not manifest.synthetic:
        nasa_origin_ok = manifest.governance.origin_class is OriginClass.NASA_SOLE
        report.add(
            finding(
                "manifest.governance.origin_class",
                manifest.dataset_id,
                "origin_class",
                ValidationStatus.PASS if nasa_origin_ok else ValidationStatus.FAIL,
                Severity.INFO if nasa_origin_ok else Severity.ERROR,
                "NASA-sole origin confirmed for real terrain input."
                if nasa_origin_ok
                else "G2-DEC-001 prohibits non-NASA, mixed, or unknown origin for real terrain.",
                {"origin_class": manifest.governance.origin_class.value},
                {"origin_class": OriginClass.NASA_SOLE.value},
            )
        )
        not_blocked = (
            manifest.governance.usage_status is not UsageStatus.BLOCKED
            and manifest.governance.acquisition_status is not AcquisitionStatus.BLOCKED
            and manifest.governance.redistribution_tier is not RedistributionTier.BLOCKED
            and manifest.governance.redistribution_status is not RedistributionStatus.BLOCKED
        )
        report.add(
            finding(
                "manifest.governance.blocked_status",
                manifest.dataset_id,
                "blocked_status",
                ValidationStatus.PASS if not_blocked else ValidationStatus.FAIL,
                Severity.INFO if not_blocked else Severity.CRITICAL,
                "Manifest governance status is not blocked."
                if not_blocked
                else "Dataset is blocked by governance policy.",
                {"blocker_ref": manifest.governance.blocker_ref},
            )
        )
        is_pgda = (
            "pgda" in manifest.product_identifier.lower()
            or "pgda" in manifest.provenance.source_url.lower()
        )
        if is_pgda and manifest.governance.redistribution_tier is RedistributionTier.PUBLIC_ALLOWED:
            report.add(
                finding(
                    "manifest.governance.pgda_redistribution",
                    manifest.dataset_id,
                    "pgda_redistribution",
                    ValidationStatus.FAIL,
                    Severity.ERROR,
                    "PGDA products cannot claim PUBLIC_ALLOWED under G2-DEC-002 Option A.",
                    {"redistribution_tier": manifest.governance.redistribution_tier.value},
                )
            )
        from simulator.terrain_adapter.real_store import validate_product_governance

        try:
            validate_product_governance(
                manifest.product_identifier,
                manifest.governance.origin_class,
                manifest.governance.redistribution_tier,
                source_filename=manifest.file.storage_reference,
            )
            report.add(
                finding(
                    "manifest.governance.catalog_rule",
                    manifest.dataset_id,
                    "catalog_rule",
                    ValidationStatus.PASS,
                    Severity.INFO,
                    "Manifest product identifier and tier match NASA governance catalog.",
                    {"product_identifier": manifest.product_identifier},
                )
            )
        except Exception as error:
            report.add(
                finding(
                    "manifest.governance.catalog_rule",
                    manifest.dataset_id,
                    "catalog_rule",
                    ValidationStatus.FAIL,
                    Severity.CRITICAL,
                    str(error),
                    {"product_identifier": manifest.product_identifier},
                )
            )
    return report
