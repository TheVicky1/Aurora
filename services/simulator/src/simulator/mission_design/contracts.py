"""Project Aurora Gate M4: Mission Design & Approach Analysis Contracts.

Defines domain models, enums, state vectors, trajectory specifications,
corridor geometry, line-of-sight visibility, communication endpoints,
operational constraints, and traceable provenance for lunar mission design.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from simulator.simulation.contracts import TemporalIlluminationResult


class StrictMissionModel(BaseModel):
    """Base model enforcing immutability, validation, and forbidding extra fields."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class CoordinateFrame(StrEnum):
    """Supported 3D celestial and body-fixed reference frames for spacecraft states."""

    MOON_ME = "MOON_ME"  # Moon Mean Earth / Polar Axis (Body-fixed)
    MOON_PA = "MOON_PA"  # Moon Principal Axes
    J2000 = "J2000"  # Celestial inertial frame


class SurfaceProjectedCrs(StrEnum):
    """Supported 2D projected surface coordinate reference systems (not 3D frames)."""

    IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC = "IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC"


class EphemerisModelType(StrEnum):
    """Source ephemeris model utilized for planetary and lunar positions."""

    SPICE_DE421 = "SPICE_DE421"
    APPROXIMATE_ANALYTICAL_MODEL = "APPROXIMATE_ANALYTICAL_MODEL"


class TimeSystem(StrEnum):
    """Supported time systems for mission epoch specifications."""

    UTC = "UTC"
    ET_TDB = "ET_TDB"  # Ephemeris Time / TDB seconds past J2000


class VisibilityState(StrEnum):
    """Geometric line-of-sight visibility status."""

    CLEAR = "CLEAR"  # Geometric line-of-sight unobstructed
    OBSTRUCTED = "OBSTRUCTED"  # Blocked by lunar body or terrain
    UNKNOWN = "UNKNOWN"  # Missing terrain coverage or out of bounds


class CommunicationEndpointType(StrEnum):
    """Type of communication link target."""

    EARTH = "EARTH"
    RELAY_SATELLITE = "RELAY_SATELLITE"
    GROUND_STATION = "GROUND_STATION"


class ConstraintStatus(StrEnum):
    """Evaluation state of a mission constraint."""

    SATISFIED = "SATISFIED"
    NOT_SATISFIED = "NOT_SATISFIED"
    UNKNOWN = "UNKNOWN"
    NOT_EVALUATED = "NOT_EVALUATED"


class MissionConstraintType(StrEnum):
    """Recognized categories of mission operational constraints."""

    MIN_ILLUMINATION_DURATION = "MIN_ILLUMINATION_DURATION"
    MIN_COMMUNICATION_DURATION = "MIN_COMMUNICATION_DURATION"
    REQUIRE_TARGET_VISIBILITY = "REQUIRE_TARGET_VISIBILITY"
    MIN_APPROACH_TERRAIN_COVERAGE = "MIN_APPROACH_TERRAIN_COVERAGE"
    MAX_APPROACH_SLOPE = "MAX_APPROACH_SLOPE"


# ---------------------------------------------------------------------------
# Spacecraft State & Trajectory Models
# ---------------------------------------------------------------------------
class SpacecraftStateVector(StrictMissionModel):
    """Instantaneous spacecraft Cartesian position and velocity state vector."""

    epoch_utc: str = Field(description="ISO-8601 UTC timestamp of the state vector.")
    epoch_et: float = Field(description="Ephemeris time (TDB seconds past J2000).")
    position_m: tuple[float, float, float] = Field(
        description="3D position vector [x, y, z] in meters relative to Moon center."
    )
    velocity_mps: tuple[float, float, float] = Field(
        description="3D velocity vector [vx, vy, vz] in meters per second."
    )
    frame: CoordinateFrame = Field(
        default=CoordinateFrame.MOON_ME,
        description="Reference frame of position and velocity coordinates.",
    )


class SpacecraftTrajectory(StrictMissionModel):
    """Validated sequence of spacecraft state vectors defining a reference approach path."""

    trajectory_id: str = Field(description="Unique identifier for the trajectory product.")
    source_description: str = Field(description="Provenance or generator of state data.")
    frame: CoordinateFrame = Field(
        default=CoordinateFrame.MOON_ME,
        description="Canonical frame for all state vectors in trajectory.",
    )
    states: tuple[SpacecraftStateVector, ...] = Field(
        description="Chronologically sorted sequence of spacecraft states."
    )
    interpolation_method: str = Field(
        default="LINEAR",
        description="State interpolation method (LINEAR or HERMITE).",
    )
    start_epoch_utc: str = Field(description="Earliest available UTC epoch.")
    end_epoch_utc: str = Field(description="Latest available UTC epoch.")
    start_epoch_et: float = Field(description="Earliest available ET.")
    end_epoch_et: float = Field(description="Latest available ET.")

    @model_validator(mode="before")
    @classmethod
    def _validate_states(cls, data: Any) -> Any:
        if isinstance(data, dict):
            states = data.get("states", [])
            if len(states) < 2:
                raise ValueError("SpacecraftTrajectory requires at least 2 state vectors.")
            sorted_states = sorted(
                states, key=lambda s: s["epoch_et"] if isinstance(s, dict) else s.epoch_et
            )
            data["states"] = tuple(sorted_states)
            data["start_epoch_utc"] = (
                sorted_states[0]["epoch_utc"]
                if isinstance(sorted_states[0], dict)
                else sorted_states[0].epoch_utc
            )
            data["end_epoch_utc"] = (
                sorted_states[-1]["epoch_utc"]
                if isinstance(sorted_states[-1], dict)
                else sorted_states[-1].epoch_utc
            )
            data["start_epoch_et"] = (
                sorted_states[0]["epoch_et"]
                if isinstance(sorted_states[0], dict)
                else sorted_states[0].epoch_et
            )
            data["end_epoch_et"] = (
                sorted_states[-1]["epoch_et"]
                if isinstance(sorted_states[-1], dict)
                else sorted_states[-1].epoch_et
            )
        return data


# ---------------------------------------------------------------------------
# Communication Endpoint Configuration
# ---------------------------------------------------------------------------
class CommunicationEndpointConfig(StrictMissionModel):
    """Configuration for an Earth, relay satellite, or ground communication target."""

    endpoint_id: str
    endpoint_type: CommunicationEndpointType
    name: str
    fixed_position_m: tuple[float, float, float] | None = Field(
        default=None,
        description="Fixed Cartesian [X, Y, Z] in declared reference frame.",
    )
    fixed_position_frame: CoordinateFrame | SurfaceProjectedCrs = Field(
        default=CoordinateFrame.MOON_ME,
        description="Declared reference frame for fixed_position_m (MOON_ME, MOON_PA, J2000).",
    )
    relay_trajectory: SpacecraftTrajectory | None = Field(
        default=None,
        description="Time-varying trajectory for an orbital relay satellite.",
    )


# ---------------------------------------------------------------------------
# Mission Constraint Configuration
# ---------------------------------------------------------------------------
class MissionConstraintConfig(StrictMissionModel):
    """Specification of an operational constraint to evaluate."""

    constraint_id: str
    constraint_type: MissionConstraintType
    threshold_value: float = Field(
        description="Numeric threshold value (e.g. hours, fraction, degrees)."
    )
    unit: str = Field(description="Unit of threshold value (e.g. hours, fraction, deg).")
    is_mandatory: bool = Field(
        default=True,
        description="Whether failure of this constraint invalidates an operational window.",
    )


# ---------------------------------------------------------------------------
# Mission Configuration
# ---------------------------------------------------------------------------
class MissionConfiguration(StrictMissionModel):
    """Complete specification of a lunar mission design analysis scenario."""

    mission_id: str
    mission_name: str
    target_candidate_id: str
    target_latitude_deg: float = Field(ge=-90.0, le=90.0)
    target_longitude_deg: float = Field(ge=-180.0, le=360.0)
    target_elevation_m: float = Field(default=0.0)
    target_polar_stereo_x_m: float
    target_polar_stereo_y_m: float
    reference_epoch_utc: str
    analysis_start_utc: str
    analysis_end_utc: str
    analysis_step_sec: float = Field(default=60.0, gt=0.0)
    spacecraft_trajectory: SpacecraftTrajectory
    communication_endpoints: tuple[CommunicationEndpointConfig, ...] = Field(default=())
    constraints: tuple[MissionConstraintConfig, ...] = Field(default=())
    corridor_width_m: float = Field(default=1000.0, gt=0.0)
    corridor_sampling_step_m: float = Field(default=100.0, gt=0.0)


# ---------------------------------------------------------------------------
# M4.1 Geometry Results
# ---------------------------------------------------------------------------
class RelativeGeometrySample(StrictMissionModel):
    """Time-stamped relative geometric relationship between spacecraft and target site."""

    epoch_utc: str
    epoch_et: float
    spacecraft_position_m: tuple[float, float, float]
    spacecraft_velocity_mps: tuple[float, float, float]
    distance_to_target_m: float = Field(ge=0.0)
    range_rate_mps: float
    relative_position_vector_m: tuple[float, float, float]
    elevation_angle_deg: float = Field(
        description="Viewing elevation angle above target site horizon [-90, +90]."
    )
    azimuth_deg: float = Field(
        description="Clockwise bearing from true North at target site [0, 360)."
    )
    altitude_above_reference_sphere_m: float


class MissionGeometryResult(StrictMissionModel):
    """Output of M4.1 Mission Geometry evaluation across analysis interval."""

    mission_id: str
    reference_frame: CoordinateFrame
    time_system: TimeSystem
    samples: tuple[RelativeGeometrySample, ...]
    min_distance_m: float
    max_distance_m: float
    closest_approach_epoch_utc: str
    closest_approach_distance_m: float


# ---------------------------------------------------------------------------
# M4.2 Approach Corridor Analysis Results
# ---------------------------------------------------------------------------
class CorridorSegmentAnalysis(StrictMissionModel):
    """Terrain and spatial evidence for a discrete segment along the approach path."""

    segment_index: int
    start_lat_deg: float
    start_lon_deg: float
    end_lat_deg: float
    end_lon_deg: float
    distance_along_path_m: float
    distance_to_target_m: float
    altitude_agl_m: float
    mean_elevation_m: float | None = None
    max_slope_deg: float | None = None
    rms_roughness_m: float | None = None
    valid_data_fraction: float = Field(ge=0.0, le=1.0)
    has_unknown_terrain: bool
    findings: tuple[str, ...]


class ApproachCorridorResult(StrictMissionModel):
    """Output of M4.2 Approach Corridor Terrain Analysis."""

    mission_id: str
    corridor_length_m: float
    corridor_width_m: float
    spatial_coverage_fraction: float = Field(
        ge=0.0,
        le=1.0,
        description="Empirical fraction of corridor area covered by valid terrain data.",
    )
    mean_slope_deg: float | None = None
    max_slope_deg: float | None = None
    max_roughness_m: float | None = None
    unknown_terrain_encountered: bool
    segments: tuple[CorridorSegmentAnalysis, ...]
    disclaimer: str = (
        "Analytical approach corridor observation. Not a flight control, "
        "descent guidance, or certified landing safety clearance."
    )


# ---------------------------------------------------------------------------
# M4.3 Spacecraft-to-Site Visibility Results
# ---------------------------------------------------------------------------
class VisibilityInterval(StrictMissionModel):
    """Temporal interval of continuous geometric visibility status."""

    status: VisibilityState
    start_epoch_utc: str
    end_epoch_utc: str
    duration_seconds: float = Field(ge=0.0)
    start_epoch_et: float
    end_epoch_et: float
    min_elevation_deg: float
    max_elevation_deg: float
    reason: str


class TargetVisibilityResult(StrictMissionModel):
    """Output of M4.3 Spacecraft-to-Site Geometry & Visibility evaluation."""

    mission_id: str
    target_candidate_id: str
    intervals: tuple[VisibilityInterval, ...]
    total_clear_duration_sec: float
    total_obstructed_duration_sec: float
    total_unknown_duration_sec: float
    fraction_clear: float = Field(ge=0.0, le=1.0)


# ---------------------------------------------------------------------------
# M4.4 Communication Visibility Results
# ---------------------------------------------------------------------------
class CommunicationVisibilityInterval(StrictMissionModel):
    """Temporal interval of geometric communication visibility to an endpoint."""

    endpoint_id: str
    status: VisibilityState
    start_epoch_utc: str
    end_epoch_utc: str
    duration_seconds: float = Field(ge=0.0)
    start_epoch_et: float
    end_epoch_et: float
    min_elevation_deg: float | None = None
    max_elevation_deg: float | None = None
    reason: str


class CommunicationVisibilityResult(StrictMissionModel):
    """Output of M4.4 Communication Visibility & Line of Sight analysis."""

    mission_id: str
    endpoint_id: str
    endpoint_name: str
    intervals: tuple[CommunicationVisibilityInterval, ...]
    total_visible_duration_sec: float
    total_occulted_duration_sec: float
    total_unknown_duration_sec: float = 0.0
    visibility_percentage: float = Field(ge=0.0, le=100.0)
    unknown_percentage: float = Field(default=0.0, ge=0.0, le=100.0)
    longest_continuous_window_sec: float
    ephemeris_model_used: str = Field(
        default="APPROXIMATE_ANALYTICAL_MODEL",
        description="Exact ephemeris source model utilized.",
    )
    ephemeris_accuracy_warning: str | None = Field(
        default=None,
        description="Explicit accuracy caveat when non-SPICE ephemeris is used.",
    )
    disclaimer: str = (
        "Geometric line-of-sight analysis only. Radio frequency link budget, "
        "antenna gain, receiver sensitivity, and station availability are not evaluated."
    )


# ---------------------------------------------------------------------------
# M4.5 Operational Windows Results
# ---------------------------------------------------------------------------
class ConstraintEvaluationDetail(StrictMissionModel):
    """Evaluation breakdown for a single constraint within a window."""

    constraint_id: str
    constraint_type: MissionConstraintType
    status: ConstraintStatus
    observed_value: float
    threshold_value: float
    unit: str
    is_mandatory: bool
    explanation: str


class OperationalWindow(StrictMissionModel):
    """Synthesized candidate time window meeting configured mission requirements."""

    window_id: str
    start_epoch_utc: str
    end_epoch_utc: str
    duration_hours: float = Field(ge=0.0)
    is_fully_compliant: bool
    evaluated_constraints: tuple[ConstraintEvaluationDetail, ...]
    trade_off_notes: str


class OperationalWindowsResult(StrictMissionModel):
    """Output of M4.5 Operational Windows evaluation."""

    mission_id: str
    candidate_windows: tuple[OperationalWindow, ...]
    rejected_intervals: tuple[OperationalWindow, ...]
    total_compliant_duration_hours: float
    analysis_interval_hours: float


# ---------------------------------------------------------------------------
# M4.6 Provenance & Master Analysis Result
# ---------------------------------------------------------------------------
class MissionDesignProvenance(StrictMissionModel):
    """Traceable scientific provenance and cryptographic digest for M4 outputs."""

    mission_id: str
    target_candidate_id: str
    trajectory_id: str
    terrain_dataset_id: str
    coordinate_frame: CoordinateFrame
    ephemeris_model_used: str = Field(default="APPROXIMATE_ANALYTICAL_MODEL")
    terrain_source_used: str = Field(default="DEM_LOLA_SOUTH_POLE_20M")
    illumination_source_used: str = Field(default="UNPROVIDED_UNKNOWN")
    analysis_start_utc: str
    analysis_end_utc: str
    algorithm_version: str = "AURORA-M4-ENGINE-V1.0.0"
    configuration_hash: str
    sha256_digest: str
    computation_timestamp_utc: str
    uncertainties_and_limitations: tuple[str, ...]


class MissionDesignAnalysisResult(StrictMissionModel):
    """Unified master result containing all six M4 capability outputs."""

    mission_id: str
    mission_name: str
    geometry: MissionGeometryResult
    approach_corridor: ApproachCorridorResult
    target_visibility: TargetVisibilityResult
    communication: tuple[CommunicationVisibilityResult, ...]
    operational_windows: OperationalWindowsResult
    illumination: TemporalIlluminationResult | None = None
    provenance: MissionDesignProvenance
