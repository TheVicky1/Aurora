"""D2-04 contracts for synthetic terrain-scale statistics and provenance."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, is_dataclass
from enum import Enum

from pydantic import BaseModel

from simulator.data_validation.models import CoverageState


class TerrainScope(str, Enum):
    """Non-interchangeable scopes for a terrain-statistics result."""

    FOOTPRINT = "FOOTPRINT"
    LANDING_ELLIPSE = "LANDING_ELLIPSE"
    CONTEXT = "CONTEXT"


class UncertaintyMetadataState(str, Enum):
    """Availability of reported vertical-uncertainty metadata, not confidence."""

    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


class TerrainStatisticsContractError(ValueError):
    """Raised when D2-04 terrain-statistics input violates its contract."""


class TerrainStatisticsSerializationError(ValueError):
    """Raised when a terrain-statistics result cannot be strictly JSON encoded."""


def _nonblank(value: str, name: str) -> None:
    """Validate that `value` is a non-empty string after trimming whitespace."""
    if not isinstance(value, str) or not value.strip():
        raise TerrainStatisticsContractError(f"{name} must be a non-empty string.")


_LUNAR_REFERENCE_RADIUS_M = 1_737_400.0


def _finite_datum_elevation(value: float, name: str) -> None:
    """Validate finite signed elevation keeping radial distance `R_ref + elevation > 0`."""
    try:
        valid = (
            not isinstance(value, bool)
            and math.isfinite(value)
            and (_LUNAR_REFERENCE_RADIUS_M + float(value)) > 0.0
        )
    except TypeError:
        valid = False
    if not valid:
        raise TerrainStatisticsContractError(
            f"{name} must be finite with physical radius R_ref + elevation > 0."
        )


def _finite_nonnegative(value: float, name: str) -> None:
    """Validate that a numeric scalar is finite and non-negative."""
    try:
        valid = not isinstance(value, bool) and math.isfinite(value) and value >= 0.0
    except TypeError:
        valid = False
    if not valid:
        raise TerrainStatisticsContractError(f"{name} must be finite and non-negative.")


def _finite_positive(value: float, name: str) -> None:
    """Validate that a numeric scalar is finite and strictly positive."""
    try:
        valid = not isinstance(value, bool) and math.isfinite(value) and value > 0.0
    except TypeError:
        valid = False
    if not valid:
        raise TerrainStatisticsContractError(f"{name} must be finite and strictly positive.")


@dataclass(frozen=True)
class TerrainSourceProvenance:
    """Identity and scale of one already validated synthetic terrain source.

    One ``TerrainStatisticsRequest`` has exactly one source. This deliberately
    prevents D2-04 from silently merging different datasets or native scales.
    ``metadata`` may retain additional provenance, but is recursively checked
    at the strict-JSON boundary.
    """

    source_id: str
    dataset_version: str
    validation_reference: str
    vertical_reference: str
    interpolation_rule: str
    native_resolution_m: float | None = None
    synthetic: bool = True
    metadata: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate synthetic provenance identifiers, resolution, and metadata keys."""
        _nonblank(self.source_id, "source_id")
        _nonblank(self.dataset_version, "dataset_version")
        _nonblank(self.validation_reference, "validation_reference")
        _nonblank(self.vertical_reference, "vertical_reference")
        _nonblank(self.interpolation_rule, "interpolation_rule")
        if self.synthetic is not True:
            raise TerrainStatisticsContractError("D2-04 accepts synthetic terrain evidence only.")
        if self.native_resolution_m is not None:
            _finite_positive(self.native_resolution_m, "native_resolution_m")
        if not isinstance(self.metadata, dict) or any(
            not isinstance(key, str) for key in self.metadata
        ):
            raise TerrainStatisticsContractError("source metadata must use string keys.")


@dataclass(frozen=True)
class TerrainStatisticSample:
    """One synthetic terrain-elevation observation within a declared scope.

    Heights are metres above the established lunar reference sphere. Invalid
    samples carry a reason and cannot carry numerical measurements; this keeps
    missing evidence distinct from a terrain value of zero.
    """

    sample_id: str
    elevation_m: float | None
    vertical_uncertainty_m: float | None = None
    valid: bool = True
    reason: str | None = None

    def __post_init__(self) -> None:
        """Validate sample identifier, datum elevation, reason mutual exclusion, and uncertainty."""
        _nonblank(self.sample_id, "sample_id")
        if not isinstance(self.valid, bool):
            raise TerrainStatisticsContractError("sample valid flag must be boolean.")
        if self.valid:
            if self.elevation_m is None:
                raise TerrainStatisticsContractError("valid samples require elevation_m.")
            _finite_datum_elevation(self.elevation_m, "elevation_m")
            if self.reason is not None:
                raise TerrainStatisticsContractError("valid samples cannot include a reason.")
        else:
            if self.elevation_m is not None or self.vertical_uncertainty_m is not None:
                raise TerrainStatisticsContractError(
                    "invalid samples cannot include elevation or uncertainty values."
                )
            _nonblank(self.reason or "", "invalid sample reason")
        if self.vertical_uncertainty_m is not None:
            _finite_nonnegative(self.vertical_uncertainty_m, "vertical_uncertainty_m")


@dataclass(frozen=True)
class TerrainStatisticsRequest:
    """Evidence for statistics in exactly one labelled terrain scope."""

    scope: TerrainScope
    source: TerrainSourceProvenance
    samples: tuple[TerrainStatisticSample, ...]
    coverage: CoverageState

    def __post_init__(self) -> None:
        """Validate scope, synthetic provenance type, coverage state, and unique sample ids."""
        if not isinstance(self.scope, TerrainScope):
            raise TerrainStatisticsContractError("scope must be a TerrainScope value.")
        if not isinstance(self.source, TerrainSourceProvenance):
            raise TerrainStatisticsContractError("source must be TerrainSourceProvenance.")
        if not isinstance(self.coverage, CoverageState):
            raise TerrainStatisticsContractError("coverage must be a CoverageState value.")
        if not isinstance(self.samples, tuple) or any(
            not isinstance(sample, TerrainStatisticSample) for sample in self.samples
        ):
            raise TerrainStatisticsContractError(
                "samples must be a tuple of TerrainStatisticSample."
            )
        identifiers = [sample.sample_id for sample in self.samples]
        if len(identifiers) != len(set(identifiers)):
            raise TerrainStatisticsContractError("sample_id values must be unique within a scope.")


@dataclass(frozen=True)
class TerrainStatisticsAssessmentRequest:
    """The three separately-labelled D2-04 scope requests.

    Results are intentionally reported per scope. This assessment is not a
    cross-scope merge, a safety model, or a mission recommendation.
    """

    requests: tuple[TerrainStatisticsRequest, ...]

    def __post_init__(self) -> None:
        """Require exactly one FOOTPRINT, LANDING_ELLIPSE, and CONTEXT scope request."""
        if not isinstance(self.requests, tuple) or any(
            not isinstance(request, TerrainStatisticsRequest) for request in self.requests
        ):
            raise TerrainStatisticsContractError(
                "assessment requests must be TerrainStatisticsRequest values."
            )
        scopes = {request.scope for request in self.requests}
        expected = set(TerrainScope)
        if scopes != expected or len(self.requests) != len(expected):
            raise TerrainStatisticsContractError(
                "assessment requires exactly one FOOTPRINT, LANDING_ELLIPSE, and CONTEXT request."
            )


@dataclass(frozen=True)
class TerrainStatisticsResult:
    """Deterministic summary for one scope, with explicit coverage limitations.

    ``maximum_reported_vertical_uncertainty_m`` is an envelope of available
    per-sample metadata. It is not an uncertainty of the mean, a confidence
    interval, or an independently propagated spatial-error model.
    """

    scope: TerrainScope
    coverage: CoverageState
    source: TerrainSourceProvenance
    evidence_sample_count: int
    valid_sample_count: int
    minimum_elevation_m: float | None
    maximum_elevation_m: float | None
    mean_elevation_m: float | None
    elevation_range_m: float | None
    maximum_reported_vertical_uncertainty_m: float | None
    uncertainty_metadata_state: UncertaintyMetadataState
    diagnostic: str
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """Return deterministic strict-JSON data, preserving unavailable values as null."""
        return _strict_json(asdict(self))  # type: ignore[return-value]


@dataclass(frozen=True)
class TerrainStatisticsAssessmentResult:
    """Separate terrain-statistics results for footprint, ellipse, and context."""

    results: tuple[TerrainStatisticsResult, ...]

    def to_dict(self) -> dict[str, object]:
        """Return deterministic strict-JSON assessment data without cross-scope aggregation."""
        return _strict_json(asdict(self))  # type: ignore[return-value]


def _strict_json(value: object) -> object:
    """Recursively produce strict JSON values and reject non-finite provenance data."""
    if value is None:
        return None
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise TerrainStatisticsSerializationError(
                "terrain statistics cannot serialize non-finite float values."
            )
        return value
    if isinstance(value, BaseModel):
        return _strict_json(value.model_dump(mode="python"))
    if is_dataclass(value):
        return _strict_json(asdict(value))
    if isinstance(value, tuple | list):
        return [_strict_json(item) for item in value]
    if isinstance(value, dict):
        serialized: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TerrainStatisticsSerializationError(
                    "terrain statistics dictionaries require string keys."
                )
            serialized[key] = _strict_json(item)
        return serialized
    raise TerrainStatisticsSerializationError(
        f"terrain statistics cannot serialize unsupported value type {type(value).__name__}."
    )
