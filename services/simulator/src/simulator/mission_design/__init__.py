"""Project Aurora Gate M4: Mission Design & Approach Analysis Engine."""

from simulator.mission_design.communication import CommunicationVisibilityEngine
from simulator.mission_design.contracts import (
    ApproachCorridorResult,
    CommunicationEndpointConfig,
    CommunicationEndpointType,
    CommunicationVisibilityInterval,
    CommunicationVisibilityResult,
    ConstraintEvaluationDetail,
    ConstraintStatus,
    CoordinateFrame,
    CorridorSegmentAnalysis,
    MissionConfiguration,
    MissionConstraintConfig,
    MissionConstraintType,
    MissionDesignAnalysisResult,
    MissionDesignProvenance,
    MissionGeometryResult,
    OperationalWindow,
    OperationalWindowsResult,
    RelativeGeometrySample,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    TargetVisibilityResult,
    TimeSystem,
    VisibilityInterval,
    VisibilityState,
)
from simulator.mission_design.corridor import ApproachCorridorEngine
from simulator.mission_design.geometry import MissionGeometryEngine, TrajectoryCoverageError
from simulator.mission_design.operational_windows import OperationalWindowsEngine
from simulator.mission_design.service import M4_ALGORITHM_VERSION, MissionDesignService
from simulator.mission_design.visibility import TargetVisibilityEngine

__all__ = [
    "ApproachCorridorEngine",
    "ApproachCorridorResult",
    "CommunicationEndpointConfig",
    "CommunicationEndpointType",
    "CommunicationVisibilityEngine",
    "CommunicationVisibilityInterval",
    "CommunicationVisibilityResult",
    "ConstraintEvaluationDetail",
    "ConstraintStatus",
    "CoordinateFrame",
    "CorridorSegmentAnalysis",
    "M4_ALGORITHM_VERSION",
    "MissionConfiguration",
    "MissionConstraintConfig",
    "MissionConstraintType",
    "MissionDesignAnalysisResult",
    "MissionDesignProvenance",
    "MissionDesignService",
    "MissionGeometryEngine",
    "MissionGeometryResult",
    "OperationalWindow",
    "OperationalWindowsEngine",
    "OperationalWindowsResult",
    "RelativeGeometrySample",
    "SpacecraftStateVector",
    "SpacecraftTrajectory",
    "TargetVisibilityEngine",
    "TargetVisibilityResult",
    "TimeSystem",
    "TrajectoryCoverageError",
    "VisibilityInterval",
    "VisibilityState",
]
