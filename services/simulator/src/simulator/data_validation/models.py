"""Typed contracts for terrain-data validation; separate from acquisition permission."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class ValidationStatus(str, Enum):
    PASS = "PASS"
    WARNING = "WARNING"
    FAIL = "FAIL"
    NOT_EVALUATED = "NOT_EVALUATED"


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class CoverageState(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"
    INVALID = "INVALID"


class PixelRegistration(str, Enum):
    AREA = "AREA"
    POINT = "POINT"
    UNKNOWN = "UNKNOWN"


class BandRole(str, Enum):
    """Explicit scientific semantics of Band 1 so non-DEM rasters are never misread as radii."""

    ELEVATION = "ELEVATION"
    SLOPE = "SLOPE"
    LDEC = "LDEC"
    UNCERTAINTY = "UNCERTAINTY"
    EFFRES = "EFFRES"
    MASK = "MASK"
    UNSPECIFIED = "UNSPECIFIED"


@dataclass(frozen=True)
class RasterMetadata:
    path: Path
    driver: str
    width: int
    height: int
    band_count: int
    dtypes: tuple[str, ...]
    crs_wkt: str | None
    transform: tuple[float, float, float, float, float, float]
    bounds: tuple[float, float, float, float]
    resolution: tuple[float, float]
    nodata: float | int | None
    pixel_registration: PixelRegistration
    tags: dict[str, str]
    tiled: bool = False
    block_shapes: tuple[tuple[int, int], ...] = ()
    compression: str | None = None
    overview_count: int = 0
    valid_data_fraction: float | None = None
    nan_fraction: float | None = None
    positive_infinity_count: int | None = None
    negative_infinity_count: int | None = None
    min_elevation_m: float | None = None
    max_elevation_m: float | None = None
    min_physical_radius_m: float | None = None
    is_cog_compatible: bool = False
    base_ifd_selected: bool = True
    file_signature: str = "TIFF"
    band_role: BandRole = BandRole.ELEVATION
    geotiff_key_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RasterExpectations:
    width: int | None = None
    height: int | None = None
    band_count: int | None = None
    dtypes: tuple[str, ...] | None = None
    require_crs: bool = True
    require_nodata: bool = True
    expected_pixel_registration: PixelRegistration | None = None
    max_nodata_fraction: float | None = None
    required_tags: dict[str, str] = field(default_factory=dict)
    require_lunar_polar_stereographic: bool = False
    require_moon_me: bool = False
    require_tiled: bool = False
    require_base_ifd: bool = True
    allow_legacy_variant_b_crs: bool = True
    band_role: BandRole = BandRole.ELEVATION


@dataclass(frozen=True)
class DatasetManifest:
    dataset_id: str
    version: str
    source_url: str
    expected_size_bytes: int | None = None
    sha256: str | None = None
    vertical_reference: str | None = None
    synthetic: bool = False


@dataclass(frozen=True)
class ValidationFinding:
    validation_id: str
    dataset_id: str
    check_name: str
    status: ValidationStatus
    severity: Severity
    message: str
    observed: dict[str, Any] = field(default_factory=dict)
    expected: dict[str, Any] = field(default_factory=dict)
    source_reference: str | None = None


@dataclass
class ValidationReport:
    dataset_id: str
    findings: list[ValidationFinding] = field(default_factory=list)

    def add(self, finding: ValidationFinding) -> None:
        self.findings.append(finding)

    @property
    def has_errors(self) -> bool:
        """Return True if any finding failed with ERROR or CRITICAL severity."""
        return any(
            finding.status == ValidationStatus.FAIL
            and finding.severity in {Severity.ERROR, Severity.CRITICAL}
            for finding in self.findings
        )

    def coverage_state(self, required_support_available: bool | None) -> CoverageState:
        """Map validation and declared support availability to a fail-safe coverage state."""
        if self.has_errors:
            return CoverageState.INVALID
        if required_support_available is None:
            return CoverageState.UNKNOWN
        if not required_support_available:
            return CoverageState.PARTIAL
        return CoverageState.COMPLETE

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready report without relying on framework serialization."""
        return {
            "dataset_id": self.dataset_id,
            "findings": [
                {
                    "validation_id": item.validation_id,
                    "dataset_id": item.dataset_id,
                    "check_name": item.check_name,
                    "status": item.status.value,
                    "severity": item.severity.value,
                    "message": item.message,
                    "observed": item.observed,
                    "expected": item.expected,
                    "source_reference": item.source_reference,
                }
                for item in self.findings
            ],
        }


def finding(
    validation_id: str,
    dataset_id: str,
    check_name: str,
    status: ValidationStatus,
    severity: Severity,
    message: str,
    observed: dict[str, Any] | None = None,
    expected: dict[str, Any] | None = None,
) -> ValidationFinding:
    """Create a consistently structured validation finding."""
    return ValidationFinding(
        validation_id=validation_id,
        dataset_id=dataset_id,
        check_name=check_name,
        status=status,
        severity=severity,
        message=message,
        observed=observed or {},
        expected=expected or {},
    )
