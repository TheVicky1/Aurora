"""Deterministic, fail-safe validation for terrain-raster inputs."""

from simulator.data_validation.compatibility import (
    compare_aligned_values,
    validate_aligned_layers,
    validate_multiscale,
)
from simulator.data_validation.inspector import inspect_raster
from simulator.data_validation.integrity import sha256_file, validate_integrity
from simulator.data_validation.manifests import TerrainDatasetManifest, validate_manifest
from simulator.data_validation.models import CoverageState, Severity, ValidationStatus
from simulator.data_validation.pipeline import PipelineReport, TerrainDataPipeline
from simulator.data_validation.registry import TerrainDatasetRegistry
from simulator.data_validation.validators import validate_raster

__all__ = [
    "compare_aligned_values",
    "CoverageState",
    "inspect_raster",
    "sha256_file",
    "Severity",
    "PipelineReport",
    "TerrainDataPipeline",
    "TerrainDatasetManifest",
    "TerrainDatasetRegistry",
    "validate_aligned_layers",
    "validate_integrity",
    "validate_multiscale",
    "validate_raster",
    "validate_manifest",
    "ValidationStatus",
]
