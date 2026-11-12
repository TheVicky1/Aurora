"""Deterministic terrain-horizon geometry over validated terrain-ray providers."""

from simulator.horizon.engine import (
    LUNAR_REFERENCE_RADIUS_M,
    HorizonEngine,
    HorizonRequestError,
    apparent_elevation_deg,
)
from simulator.horizon.models import (
    DistanceInterval,
    HorizonContractError,
    HorizonDirectionResult,
    HorizonProfileResult,
    HorizonRequest,
    HorizonSerializationError,
    ObservationSupportClass,
    RaySupportInterval,
    TerrainRayProvider,
    TerrainRaySample,
    TerrainRaySupport,
    UncertaintyState,
    classify_observation_support,
)

__all__ = [
    "LUNAR_REFERENCE_RADIUS_M",
    "DistanceInterval",
    "HorizonDirectionResult",
    "HorizonContractError",
    "HorizonEngine",
    "HorizonProfileResult",
    "HorizonRequest",
    "HorizonRequestError",
    "HorizonSerializationError",
    "ObservationSupportClass",
    "RaySupportInterval",
    "TerrainRayProvider",
    "TerrainRaySample",
    "TerrainRaySupport",
    "UncertaintyState",
    "apparent_elevation_deg",
    "classify_observation_support",
]
