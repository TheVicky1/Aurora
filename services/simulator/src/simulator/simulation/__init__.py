"""Project Aurora G5: Complete Scientific Simulation Engine.

Provides terrain horizon profiling, direct solar visibility evaluation, 2D spatial shadow maps,
temporal illumination histories, continuous daylight/darkness analysis, and evidence-based
Permanently Shadowed Region (PSR) candidate classifications.
"""

from simulator.simulation.contracts import (
    ContinuousInterval,
    ContinuousIntervalType,
    EarthVisibilityStatus,
    G6HandoffBundle,
    HorizonSample,
    IntervalDurationType,
    PsrAnalysisResult,
    PsrClassification,
    RaycastBoundaryPolicy,
    RaycastNoDataPolicy,
    ShadowComputationMethod,
    SimulationConfigurationError,
    SimulationError,
    SimulationGeometryError,
    SimulationInsufficientCoverageError,
    SimulationProvenance,
    SimulationTerrainError,
    SpatialShadowMapResult,
    SunVisibilityStatus,
    TemporalEarthVisibilityResult,
    TemporalEarthVisibilitySample,
    TemporalIlluminationResult,
    TemporalIlluminationSample,
    TerrainEarthVisibilityResult,
    TerrainHorizonProfile,
    TerrainVisibilityResult,
    UncertaintyEvaluationState,
)
from simulator.simulation.horizon import (
    HorizonProfileCache,
    HorizonProfileCalculator,
    calculate_apparent_elevation_deg,
)
from simulator.simulation.psr import PsrCandidateAnalyzer
from simulator.simulation.service import ScientificSimulationService
from simulator.simulation.shadow import SpatialShadowEngine, compute_raycast_shadow_mask
from simulator.simulation.temporal import TemporalEarthVisibilityEngine, TemporalIlluminationEngine
from simulator.simulation.visibility import EarthVisibilityEvaluator, SunVisibilityEvaluator

__all__ = [
    "ContinuousInterval",
    "ContinuousIntervalType",
    "EarthVisibilityEvaluator",
    "EarthVisibilityStatus",
    "G6HandoffBundle",
    "HorizonProfileCache",
    "HorizonProfileCalculator",
    "HorizonSample",
    "IntervalDurationType",
    "PsrAnalysisResult",
    "PsrCandidateAnalyzer",
    "PsrClassification",
    "RaycastBoundaryPolicy",
    "RaycastNoDataPolicy",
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
    "TemporalEarthVisibilityEngine",
    "TemporalEarthVisibilityResult",
    "TemporalEarthVisibilitySample",
    "TemporalIlluminationEngine",
    "TemporalIlluminationResult",
    "TemporalIlluminationSample",
    "TerrainEarthVisibilityResult",
    "TerrainHorizonProfile",
    "TerrainVisibilityResult",
    "UncertaintyEvaluationState",
    "calculate_apparent_elevation_deg",
    "compute_raycast_shadow_mask",
]
