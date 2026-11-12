"""Typed horizon-engine contracts independent of terrain discovery and raster I/O."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, is_dataclass
from enum import Enum
from typing import Protocol

from pydantic import BaseModel

from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState


class UncertaintyState(str, Enum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"


class ObservationSupportClass(str, Enum):
    """Observation support classification derived from return counts and coverage."""

    DIRECTLY_OBSERVED = "DIRECTLY_OBSERVED"  # Direct laser shot return (LDEC == 1)
    MULTI_OBSERVATION = "MULTI_OBSERVATION"  # >= 2 direct laser returns constraining cell elevation
    INTERPOLATED_ONLY = (
        "INTERPOLATED_ONLY"  # 0 direct returns; elevation interpolated from surrounding tracks
    )
    ZERO_SUPPORT = (
        "ZERO_SUPPORT"  # 0 direct returns and unconstrained / outside valid search radius
    )
    FEATHERED_OR_TRANSITIONAL = (
        "FEATHERED_OR_TRANSITIONAL"  # Non-integer count or peripheral track transition
    )


def classify_observation_support(
    ldec: float | None,
    is_valid: bool = True,
    effres_m: float | None = None,
) -> ObservationSupportClass:
    """Classify the observation support of a terrain cell based on LOLA LDEC semantics."""
    if not is_valid:
        return ObservationSupportClass.ZERO_SUPPORT
    if ldec is None:
        return ObservationSupportClass.DIRECTLY_OBSERVED
    if ldec <= 0.0:
        return ObservationSupportClass.INTERPOLATED_ONLY
    if abs(ldec - round(ldec)) > 1e-5:
        return ObservationSupportClass.FEATHERED_OR_TRANSITIONAL
    if round(ldec) == 1:
        return ObservationSupportClass.DIRECTLY_OBSERVED
    return ObservationSupportClass.MULTI_OBSERVATION


class HorizonContractError(ValueError):
    """Raised when terrain-horizon contract data is invalid."""


class HorizonSerializationError(ValueError):
    """Raised when horizon data cannot be represented as strict JSON."""


@dataclass(frozen=True)
class DistanceInterval:
    """A missing or unsupported interval along a requested ray, in metres."""

    start_m: float
    end_m: float


@dataclass(frozen=True)
class RaySupportInterval:
    """A continuously supported interval along a ray, in metres.

    Adjacent intervals may have different source identifiers, but may not
    leave a gap when complete coverage is claimed.
    """

    start_m: float
    end_m: float
    source_id: str | None = None


@dataclass(frozen=True)
class TerrainRaySample:
    """One provider-supplied terrain sample on an already defined directional ray.

    Coordinates are planetocentric/positive-east `MOON_ME` coordinates and
    elevations are metres above the established lunar reference sphere.
    """

    distance_m: float
    coordinate: LunarCoordinate | None
    source_id: str | None = None
    native_resolution_m: float | None = None
    elevation_uncertainty_m: float | None = None
    valid: bool = True
    reason: str | None = None
    effective_resolution_m: float | None = None
    observation_support: ObservationSupportClass | None = None

    def __post_init__(self) -> None:
        if self.native_resolution_m is not None:
            try:
                valid_resolution = (
                    math.isfinite(self.native_resolution_m) and self.native_resolution_m > 0
                )
            except TypeError:
                valid_resolution = False
            if not valid_resolution:
                raise HorizonContractError(
                    "native resolution must be finite and strictly positive when supplied."
                )
        if self.effective_resolution_m is not None:
            try:
                valid_eff = (
                    math.isfinite(self.effective_resolution_m) and self.effective_resolution_m > 0
                )
            except TypeError:
                valid_eff = False
            if not valid_eff:
                raise HorizonContractError(
                    "effective resolution must be finite and strictly positive when supplied."
                )


@dataclass(frozen=True)
class TerrainRaySupport:
    """Terrain support supplied by a D1-04-validated terrain adapter.

    The provider owns raster traversal, native pixel registration, nodata
    detection, and source selection. The horizon engine does not rediscover,
    open, merge, or resample terrain files.
    """

    samples: tuple[TerrainRaySample, ...]
    coverage: CoverageState
    evaluated_distance_m: float
    missing_intervals: tuple[DistanceInterval, ...] = ()
    source_ids: tuple[str, ...] = ()
    support_intervals: tuple[RaySupportInterval, ...] = ()


class TerrainRayProvider(Protocol):
    """Adapter boundary for terrain that has already passed ingestion validation."""

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
    ) -> TerrainRaySupport: ...


@dataclass(frozen=True)
class HorizonRequest:
    observer: LunarCoordinate
    observer_height_m: float
    azimuths_deg: tuple[float, ...]
    maximum_distance_m: float
    sampling_interval_m: float


@dataclass(frozen=True)
class HorizonDirectionResult:
    azimuth_deg: float
    coverage: CoverageState
    horizon_angle_deg: float | None
    controlling_coordinate: LunarCoordinate | None
    controlling_distance_m: float | None
    controlling_elevation_m: float | None
    source_id: str | None
    native_resolution_m: float | None
    angle_uncertainty_deg: float | None
    uncertainty_state: UncertaintyState
    requested_support_m: float
    evaluated_support_m: float
    last_valid_distance_m: float | None
    valid_sample_count: int
    missing_sample_count: int
    missing_intervals: tuple[DistanceInterval, ...]
    diagnostic: str
    effective_resolution_m: float | None = None

    def to_dict(self) -> dict[str, object]:
        """Return JSON-compatible data with unavailable values represented by null."""
        return _json_compatible(asdict(self))


@dataclass(frozen=True)
class HorizonProfileResult:
    observer: LunarCoordinate
    observer_height_m: float
    maximum_distance_m: float
    sampling_interval_m: float
    azimuth_convention: str
    directions: tuple[HorizonDirectionResult, ...]

    def to_dict(self) -> dict[str, object]:
        """Return deterministic JSON-compatible profile data."""
        return _json_compatible(asdict(self))


def _json_compatible(value: object) -> object:
    """Convert supported horizon values to strict JSON-compatible data recursively."""
    if value is None:
        return None
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise HorizonSerializationError(
                "horizon results cannot serialize non-finite float values."
            )
        return value
    if isinstance(value, BaseModel):
        return _json_compatible(value.model_dump(mode="python"))
    if is_dataclass(value):
        return _json_compatible(asdict(value))
    if isinstance(value, tuple):
        return [_json_compatible(item) for item in value]
    if isinstance(value, list):
        return [_json_compatible(item) for item in value]
    if isinstance(value, dict):
        serialized: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise HorizonSerializationError("horizon result dictionaries require string keys.")
            serialized[key] = _json_compatible(item)
        return serialized
    raise HorizonSerializationError(
        f"horizon results cannot serialize unsupported value type {type(value).__name__}."
    )
