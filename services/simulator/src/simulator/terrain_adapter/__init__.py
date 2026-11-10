"""Synthetic-only raster-to-horizon adapter boundary."""

from simulator.terrain_adapter.binding import (
    BindingState,
    SyntheticRasterBinding,
    SyntheticRasterLease,
)
from simulator.terrain_adapter.provider import (
    RegisteredRasterTerrainProvider,
    SyntheticDatasetIntegrityError,
)
from simulator.terrain_adapter.service import (
    RegistryManifestResolver,
    SyntheticHorizonApplicationService,
    SyntheticHorizonCalculation,
    SyntheticHorizonCalculationError,
    SyntheticHorizonCancellationError,
    SyntheticHorizonFailure,
    SyntheticHorizonFailureCategory,
    SyntheticHorizonFailureScope,
    SyntheticHorizonProvenanceReceipt,
    SyntheticHorizonServiceError,
    SyntheticHorizonTransientError,
)

__all__ = [
    "BindingState",
    "RegisteredRasterTerrainProvider",
    "RegistryManifestResolver",
    "SyntheticHorizonCalculation",
    "SyntheticHorizonCalculationError",
    "SyntheticHorizonApplicationService",
    "SyntheticHorizonCancellationError",
    "SyntheticHorizonFailure",
    "SyntheticHorizonFailureCategory",
    "SyntheticHorizonFailureScope",
    "SyntheticHorizonProvenanceReceipt",
    "SyntheticHorizonServiceError",
    "SyntheticHorizonTransientError",
    "SyntheticDatasetIntegrityError",
    "SyntheticRasterBinding",
    "SyntheticRasterLease",
]
