"""Project Aurora G5: Complete Scientific Simulation Engine.

Provides terrain horizon profiling, direct solar visibility evaluation, 2D spatial shadow maps,
temporal illumination histories, continuous daylight/darkness analysis, and evidence-based
Permanently Shadowed Region (PSR) candidate classifications.
"""

from simulator.simulation.contracts import (
    ContinuousInterval,
    ContinuousIntervalType,
    G6HandoffBundle,
    HorizonSample,
    PsrAnalysisResult,
    PsrClassification,
    ShadowComputationMethod,
    SimulationConfigurationError,
    SimulationError,
    SimulationGeometryError,
    SimulationInsufficientCoverageError,
    SimulationProvenance,
    SimulationTerrainError,
    SpatialShadowMapResult,
    SunVisibilityStatus,
    TemporalIlluminationResult,
    TemporalIlluminationSample,
    TerrainHorizonProfile,
    TerrainVisibilityResult,
)
from simulator.simulation.horizon import (
    HorizonProfileCache,
    HorizonProfileCalculator,
    calculate_apparent_elevation_deg,
)
from simulator.simulation.psr import PsrCandidateAnalyzer
from simulator.simulation.service import ScientificSimulationService
from simulator.simulation.shadow import SpatialShadowEngine, compute_raycast_shadow_mask
from simulator.simulation.temporal import TemporalIlluminationEngine
from simulator.simulation.visibility import SunVisibilityEvaluator

__all__ = [
    "ContinuousInterval",
    "ContinuousIntervalType",
    "G6HandoffBundle",
    "HorizonProfileCache",
    "HorizonProfileCalculator",
    "HorizonSample",
    "PsrAnalysisResult",
    "PsrCandidateAnalyzer",
    "PsrClassification",
    "ScientificSimulationService",
    "ShadowComputationMethod",
    "SimulationConfigurationError",
    "SimulationError",
    "SimulationGeometryError",
    "SimulationInsufficientCoverageError",
    "SimulationProvenance",
    "SimulationTerrainError",
    "SpatialShadowEngine",
    "SpatialShadowMapResult",
    "SunVisibilityEvaluator",
    "SunVisibilityStatus",
    "TemporalIlluminationEngine",
    "TemporalIlluminationResult",
    "TemporalIlluminationSample",
    "TerrainHorizonProfile",
    "TerrainVisibilityResult",
    "calculate_apparent_elevation_deg",
    "compute_raycast_shadow_mask",
]
