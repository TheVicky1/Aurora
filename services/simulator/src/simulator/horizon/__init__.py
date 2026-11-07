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
    RaySupportInterval,
    TerrainRayProvider,
    TerrainRaySample,
    TerrainRaySupport,
    UncertaintyState,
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
    "RaySupportInterval",
    "TerrainRayProvider",
    "TerrainRaySample",
    "TerrainRaySupport",
    "UncertaintyState",
    "apparent_elevation_deg",
]
