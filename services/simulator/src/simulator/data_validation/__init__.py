"""Deterministic, fail-safe validation for terrain-raster inputs."""

from simulator.data_validation.compatibility import (
    MultiscaleOverlapDiagnostics,
    MultiscaleOverlapStatus,
    compare_aligned_values,
    validate_aligned_layers,
    validate_multiscale,
    validate_multiscale_overlap,
)
from simulator.data_validation.inspector import inspect_raster
from simulator.data_validation.integrity import (
    inspect_file_signature,
    sha256_file,
    validate_integrity,
)
from simulator.data_validation.manifests import (
    AccessControlTier,
    OriginClass,
    RedistributionTier,
    TerrainDatasetManifest,
    validate_manifest,
)
from simulator.data_validation.models import BandRole, CoverageState, Severity, ValidationStatus
from simulator.data_validation.normalization import (
    NormalizationError,
    NormalizedRasterResult,
    normalize_raster_to_cog,
)
from simulator.data_validation.pipeline import PipelineReport, TerrainDataPipeline
from simulator.data_validation.registry import TerrainDatasetRegistry
from simulator.data_validation.validators import validate_raster

__all__ = [
    "AccessControlTier",
    "BandRole",
    "compare_aligned_values",
    "CoverageState",
    "inspect_file_signature",
    "inspect_raster",
    "MultiscaleOverlapDiagnostics",
    "MultiscaleOverlapStatus",
    "NormalizationError",
    "NormalizedRasterResult",
    "normalize_raster_to_cog",
    "OriginClass",
    "PipelineReport",
    "RedistributionTier",
    "sha256_file",
    "Severity",
    "TerrainDataPipeline",
    "TerrainDatasetManifest",
    "TerrainDatasetRegistry",
    "validate_aligned_layers",
    "validate_integrity",
    "validate_multiscale",
    "validate_multiscale_overlap",
    "validate_raster",
    "validate_manifest",
    "ValidationStatus",
]
