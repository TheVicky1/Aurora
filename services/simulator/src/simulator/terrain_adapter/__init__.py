"""Synthetic-only raster-to-horizon adapter boundary."""

from simulator.terrain_adapter.binding import (
    BindingState,
    SyntheticRasterBinding,
    SyntheticRasterLease,
)
from simulator.terrain_adapter.provider import RegisteredRasterTerrainProvider
from simulator.terrain_adapter.service import (
    RegistryManifestResolver,
    SyntheticHorizonApplicationService,
    SyntheticHorizonServiceError,
)

__all__ = [
    "BindingState",
    "RegisteredRasterTerrainProvider",
    "RegistryManifestResolver",
    "SyntheticHorizonApplicationService",
    "SyntheticHorizonServiceError",
    "SyntheticRasterBinding",
    "SyntheticRasterLease",
]
