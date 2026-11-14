"""Project Aurora Gate G7: Surface Mobility & Traverse Planning Contracts.

Defines strict domain models, enums, rover profiles, traversability grids,
obstacle exclusion masks, route segments, energy budgets, and mission schedules.
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)


class StrictMobilityModel(BaseModel):
    """Base model enforcing immutability, strict type checking, and forbidding extra fields."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
    )


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class TraversabilityStatus(StrEnum):
    """Scientific terrain traversability status classification."""

    TRAVERSABLE = "TRAVERSABLE"
    CAUTION = "CAUTION"
    IMPASSABLE_SLOPE = "IMPASSABLE_SLOPE"
    IMPASSABLE_ROUGHNESS = "IMPASSABLE_ROUGHNESS"
    IMPASSABLE_OBSTACLE = "IMPASSABLE_OBSTACLE"
    IMPASSABLE_STEP = "IMPASSABLE_STEP"
    UNKNOWN = "UNKNOWN"


class ObstacleType(StrEnum):
    """Categorization of terrain obstacles triggering exclusion."""

    SLOPE_EXCESS = "SLOPE_EXCESS"
    ROUGHNESS_EXCESS = "ROUGHNESS_EXCESS"
    STEP_DISCONTINUITY = "STEP_DISCONTINUITY"
    NODATA_OR_UNKNOWN = "NODATA_OR_UNKNOWN"
    PSR_RESTRICTED = "PSR_RESTRICTED"
    DILATION_MARGIN = "DILATION_MARGIN"
    MANUAL_EXCLUSION = "MANUAL_EXCLUSION"


class RouteFeasibilityStatus(StrEnum):
    """Feasibility outcome for planned paths and multi-leg missions."""

    FEASIBLE = "FEASIBLE"
    MARGINAL = "MARGINAL"
    UNKNOWN = "UNKNOWN"
    INFEASIBLE_OBSTACLE = "INFEASIBLE_OBSTACLE"
    INFEASIBLE_ENERGY = "INFEASIBLE_ENERGY"
    INFEASIBLE_TIMEOUT = "INFEASIBLE_TIMEOUT"
    INFEASIBLE_UNKNOWN_TERRAIN = "INFEASIBLE_UNKNOWN_TERRAIN"
    INFEASIBLE_NO_PATH = "INFEASIBLE_NO_PATH"


class PathfindingAlgorithm(StrEnum):
    """Pathfinding algorithms supported for route synthesis."""

    ASTAR_8CONNECTED = "ASTAR_8CONNECTED"
    ASTAR_SLOPE_MINIMIZED = "ASTAR_SLOPE_MINIMIZED"
    ASTAR_CONSERVATIVE = "ASTAR_CONSERVATIVE"
    DIRECT_BASELINE = "DIRECT_BASELINE"


class UnknownTerrainPolicy(StrEnum):
    """Operational policy when encountering unmapped or NoData terrain."""

    FAIL_CLOSED = "FAIL_CLOSED"
    FAIL_OPEN = "FAIL_OPEN"


# ---------------------------------------------------------------------------
# Rover Profile
# ---------------------------------------------------------------------------
class RoverProfile(StrictMobilityModel):
    """Physical, kinematic, and power specifications of a lunar surface rover."""

    profile_id: str = Field(description="Unique identifier for the rover profile.")
    name: str = Field(description="Human-readable name of the rover.")
    mass_kg: float = Field(gt=0.0, default=250.0, description="Rover dry + payload mass in kg.")
    max_incline_deg: float = Field(
        gt=0.0, le=45.0, default=15.0, description="Maximum allowable slope incline in degrees."
    )
    caution_incline_deg: float = Field(
        gt=0.0, le=45.0, default=10.5, description="Slope threshold triggering CAUTION penalty."
    )
    max_roughness_m: float = Field(
        gt=0.0, default=0.35, description="Maximum allowable RMS roughness in meters."
    )
    caution_roughness_m: float = Field(
        gt=0.0, default=0.25, description="Roughness threshold triggering CAUTION penalty."
    )
    clearance_m: float = Field(
        gt=0.0, default=0.25, description="Ground clearance / max step obstacle height in meters."
    )
    wheel_diameter_m: float = Field(gt=0.0, default=0.50, description="Wheel diameter in meters.")
    nominal_speed_mps: float = Field(
        gt=0.0, default=0.05, description="Nominal traverse speed on flat clear regolith in m/s."
    )
    min_speed_mps: float = Field(
        gt=0.0, default=0.01, description="Minimum creep traverse speed on steep terrain in m/s."
    )
    base_power_w: float = Field(
        ge=0.0, default=60.0, description="Hotel/avionics baseline power consumption in Watts."
    )
    drive_efficiency: float = Field(
        gt=0.0,
        le=1.0,
        default=0.75,
        description="Mechanical drivetrain electromechanical efficiency.",
    )
    rolling_resistance_coeff: float = Field(
        gt=0.0, le=1.0, default=0.05, description="Lunar regolith rolling resistance coefficient."
    )
    battery_capacity_wh: float = Field(
        gt=0.0, default=1000.0, description="Usable battery storage capacity in Watt-hours."
    )
    min_safe_battery_soc: float = Field(
        ge=0.0, le=1.0, default=0.20, description="Minimum allowable battery state-of-charge (SoC)."
    )
    solar_panel_area_m2: float = Field(
        ge=0.0, default=1.2, description="Effective solar array collection area in square meters."
    )
    solar_panel_efficiency: float = Field(
        ge=0.0, le=1.0, default=0.28, description="Solar cell conversion efficiency."
    )
    safety_margin_cells: int = Field(
        ge=0, default=1, description="Obstacle dilation safety buffer radius in cells."
    )

    @model_validator(mode="after")
    def validate_incline_thresholds(self) -> RoverProfile:
        """Ensure caution incline does not exceed maximum incline."""
        if self.caution_incline_deg > self.max_incline_deg:
            raise ValueError(
                f"caution_incline_deg ({self.caution_incline_deg}) cannot exceed "
                f"max_incline_deg ({self.max_incline_deg})"
            )
        if self.caution_roughness_m > self.max_roughness_m:
            raise ValueError(
                f"caution_roughness_m ({self.caution_roughness_m}) cannot exceed "
                f"max_roughness_m ({self.max_roughness_m})"
            )
        if self.min_speed_mps > self.nominal_speed_mps:
            raise ValueError(
                f"min_speed_mps ({self.min_speed_mps}) cannot exceed "
                f"nominal_speed_mps ({self.nominal_speed_mps})"
            )
        return self


# ---------------------------------------------------------------------------
# Traversability & Obstacle Models
# ---------------------------------------------------------------------------
class TraversabilityCell(StrictMobilityModel):
    """Properties and traversability rating for a single terrain cell."""

    row: int = Field(ge=0, description="Grid row index.")
    col: int = Field(ge=0, description="Grid column index.")
    slope_deg: float | None = Field(default=None, description="Local slope in degrees.")
    roughness_m: float | None = Field(default=None, description="Local roughness in meters.")
    status: TraversabilityStatus = Field(description="Traversability classification.")
    cost_multiplier: float = Field(ge=1.0, description="A* traversal cost multiplier (>= 1.0).")
    is_valid: bool = Field(description="True if cell has valid elevation data.")

    @field_validator("cost_multiplier", mode="before")
    @classmethod
    def validate_cost_multiplier(cls, v: Any) -> float:
        if v is None or v == "Infinity":
            return float("inf")
        return float(v)

    @field_serializer("cost_multiplier")
    def serialize_cost_multiplier(self, v: float) -> float | None:
        return None if math.isinf(v) else v


class TraversabilityGridResult(StrictMobilityModel):
    """Full-grid traversability evaluation result."""

    width: int = Field(gt=0, description="Raster width in columns.")
    height: int = Field(gt=0, description="Raster height in rows.")
    resolution_m: float = Field(gt=0.0, description="Spatial resolution in meters per cell.")
    traversable_cell_count: int = Field(ge=0, description="Cells rated TRAVERSABLE.")
    caution_cell_count: int = Field(ge=0, description="Cells rated CAUTION.")
    impassable_cell_count: int = Field(ge=0, description="Cells rated IMPASSABLE.")
    unknown_cell_count: int = Field(ge=0, description="Cells with unknown / NoData terrain.")
    traversability_ratio: float = Field(
        ge=0.0, le=1.0, description="Fraction of evaluated cells that are traversable or caution."
    )
    max_slope_deg: float = Field(ge=0.0, description="Maximum valid slope observed across grid.")
    mean_slope_deg: float = Field(ge=0.0, description="Mean valid slope across grid.")
    max_roughness_m: float = Field(ge=0.0, description="Maximum valid roughness observed.")
    mean_roughness_m: float = Field(ge=0.0, description="Mean valid roughness across grid.")
    cost_grid: tuple[tuple[float, ...], ...] = Field(
        description="2D cost multiplier raster matching grid dimensions."
    )
    status_grid: tuple[tuple[TraversabilityStatus, ...], ...] = Field(
        description="2D status raster matching grid dimensions."
    )

    @field_validator("cost_grid", mode="before")
    @classmethod
    def validate_cost_grid(cls, v: Any) -> tuple[tuple[float, ...], ...]:
        if not isinstance(v, (tuple, list)):
            return v
        return tuple(
            tuple(float("inf") if (c is None or c == "Infinity") else float(c) for c in r)
            for r in v
        )

    @field_serializer("cost_grid")
    def serialize_cost_grid(
        self, v: tuple[tuple[float, ...], ...]
    ) -> tuple[tuple[float | None, ...], ...]:
        return tuple(tuple(None if math.isinf(c) else c for c in r) for r in v)


class ObstacleMaskResult(StrictMobilityModel):
    """Boolean obstacle exclusion mask and categorization grid."""

    width: int = Field(gt=0, description="Raster width in columns.")
    height: int = Field(gt=0, description="Raster height in rows.")
    obstacle_cell_count: int = Field(ge=0, description="Total excluded obstacle cells.")
    total_cells: int = Field(gt=0, description="Total grid cells.")
    obstacle_fraction: float = Field(
        ge=0.0, le=1.0, description="Fraction of grid deemed obstacles."
    )
    mask: tuple[tuple[bool, ...], ...] = Field(
        description="True indicates impassable obstacle / excluded cell; False indicates clear."
    )
    obstacle_types: tuple[tuple[ObstacleType | None, ...], ...] = Field(
        description="Specific obstacle cause per cell, or None if clear."
    )


# ---------------------------------------------------------------------------
# Route & Waypoint Models
# ---------------------------------------------------------------------------
class RouteWaypoint(StrictMobilityModel):
    """Designated surface location forming part of an exploration traverse."""

    waypoint_id: str = Field(description="Unique waypoint identifier (e.g. 'WP_001').")
    label: str = Field(description="Human-readable waypoint description.")
    row: int = Field(ge=0, description="Grid row coordinate.")
    col: int = Field(ge=0, description="Grid column coordinate.")
    x_m: float | None = Field(default=None, description="Projected planar X coordinate in meters.")
    y_m: float | None = Field(default=None, description="Projected planar Y coordinate in meters.")
    elevation_m: float | None = Field(default=None, description="Surface elevation in meters.")
    dwell_time_sec: float = Field(
        ge=0.0,
        default=0.0,
        description="Stationary scientific operation time at waypoint in seconds.",
    )
    scientific_value: float = Field(
        ge=0.0, le=1.0, default=0.5, description="Scientific priority weight [0.0, 1.0]."
    )
    is_mandatory: bool = Field(
        default=True, description="Whether visiting this waypoint is mandatory for mission success."
    )


class RouteSegment(StrictMobilityModel):
    """Discrete leg connecting two adjacent grid cells along a path."""

    segment_index: int = Field(ge=0, description="Zero-based index of this segment along route.")
    start_row: int = Field(ge=0, description="Segment origin row.")
    start_col: int = Field(ge=0, description="Segment origin col.")
    end_row: int = Field(ge=0, description="Segment destination row.")
    end_col: int = Field(ge=0, description="Segment destination col.")
    coordinates: tuple[tuple[int, int], ...] = Field(
        description="Cell coordinates comprising this segment ((r0, c0), (r1, c1))."
    )
    length_m: float = Field(ge=0.0, description="Ground travel distance in meters.")
    cumulative_distance_m: float = Field(
        ge=0.0, description="Cumulative traverse distance from route start."
    )
    elevation_change_m: float = Field(description="Net elevation change (end - start) in meters.")
    avg_slope_deg: float = Field(ge=0.0, description="Average terrain slope along segment.")
    max_slope_deg: float = Field(ge=0.0, description="Maximum slope encountered along segment.")
    avg_roughness_m: float = Field(ge=0.0, description="Average roughness along segment.")
    estimated_duration_sec: float = Field(ge=0.0, description="Traverse time in seconds.")
    estimated_energy_wh: float = Field(description="Energy consumed by drive + hotel load in Wh.")
    solar_generation_wh: float = Field(
        ge=0.0, default=0.0, description="Solar energy harvested in Wh."
    )
    net_energy_wh: float = Field(description="Net energy balance (solar - consumed) in Wh.")
    status: RouteFeasibilityStatus = Field(description="Feasibility status of this segment.")

    @field_validator("coordinates", mode="before")
    @classmethod
    def coerce_coordinates(cls, v: Any) -> Any:
        if isinstance(v, list):
            return tuple(tuple(c) if isinstance(c, list) else c for c in v)
        return v


class TraverseRoute(StrictMobilityModel):
    """Synthesized continuous surface traverse route between waypoints."""

    route_id: str = Field(description="Unique route identifier.")
    algorithm_used: PathfindingAlgorithm = Field(description="Algorithm used to generate path.")
    waypoints: tuple[RouteWaypoint, ...] = Field(description="Waypoints connected by this route.")
    segments: tuple[RouteSegment, ...] = Field(description="Discrete path segments.")
    path_coords: tuple[tuple[int, int], ...] = Field(
        description="Complete ordered sequence of (row, col) grid coordinates."
    )
    total_distance_m: float = Field(ge=0.0, description="Total path length in meters.")
    total_duration_sec: float = Field(ge=0.0, description="Total transit duration in seconds.")
    total_energy_consumed_wh: float = Field(
        ge=0.0, description="Total energy consumed during transit."
    )
    total_solar_generated_wh: float = Field(
        ge=0.0, default=0.0, description="Total solar energy harvested during transit."
    )
    net_energy_wh: float = Field(description="Net energy balance (generated - consumed) in Wh.")
    max_slope_deg: float = Field(ge=0.0, description="Peak slope angle encountered.")
    avg_slope_deg: float = Field(ge=0.0, description="Average slope angle along route.")
    feasibility_status: RouteFeasibilityStatus = Field(description="Overall route feasibility.")
    feasibility_reasons: tuple[str, ...] = Field(
        default=(), description="Explanatory notes regarding feasibility or failure."
    )
    execution_time_sec: float = Field(
        ge=0.0, description="Pathfinding compute duration in seconds."
    )

    @field_validator("waypoints", "segments", "feasibility_reasons", mode="before")
    @classmethod
    def coerce_sequences(cls, v: Any) -> Any:
        if isinstance(v, list):
            return tuple(v)
        return v

    @field_validator("path_coords", mode="before")
    @classmethod
    def coerce_path_coords(cls, v: Any) -> Any:
        if isinstance(v, list):
            return tuple(tuple(c) if isinstance(c, list) else c for c in v)
        return v


# ---------------------------------------------------------------------------
# Energy & Scheduling Models
# ---------------------------------------------------------------------------
class EnergyBudgetResult(StrictMobilityModel):
    """Comprehensive energy assessment for a traverse leg or mission."""

    initial_battery_wh: float = Field(gt=0.0, description="Starting battery energy in Wh.")
    initial_soc: float = Field(
        ge=0.0, le=1.0, description="Starting battery state-of-charge [0.0, 1.0]."
    )
    drive_energy_consumed_wh: float = Field(
        ge=0.0, description="Energy consumed by locomotion in Wh."
    )
    hotel_energy_consumed_wh: float = Field(
        ge=0.0, description="Energy consumed by baseline hotel systems."
    )
    total_energy_consumed_wh: float = Field(
        ge=0.0, description="Total energy consumed (drive + hotel)."
    )
    solar_energy_generated_wh: float = Field(ge=0.0, description="Total solar energy harvested.")
    net_energy_delta_wh: float = Field(description="Net energy change: solar - total_consumed.")
    final_battery_wh: float = Field(description="Final battery energy in Wh.")
    final_soc: float = Field(description="Final battery state-of-charge [0.0, 1.0].")
    min_soc_reached: float = Field(description="Lowest battery state-of-charge encountered.")
    is_budget_viable: bool = Field(description="True if battery SoC remained above min_safe_soc.")
    deficit_wh: float = Field(
        ge=0.0, description="Energy deficit below safe SoC floor in Wh (0 if viable)."
    )
    margin_percentage: float = Field(description="Energy margin above safe SoC floor in percent.")


class MissionLeg(StrictMobilityModel):
    """Scheduled traverse between two consecutive mission waypoints."""

    leg_id: str = Field(description="Unique leg identifier (e.g. 'LEG_001').")
    start_waypoint: RouteWaypoint = Field(description="Leg departure waypoint.")
    end_waypoint: RouteWaypoint = Field(description="Leg destination waypoint.")
    route: TraverseRoute = Field(description="Synthesized surface path for this leg.")
    energy_budget: EnergyBudgetResult = Field(
        description="Energy expenditure and generation for leg."
    )
    scheduled_start_sec: float = Field(
        ge=0.0, description="Mission elapsed time of departure in seconds."
    )
    scheduled_arrival_sec: float = Field(
        ge=0.0, description="Mission elapsed time of arrival in seconds."
    )
    scheduled_departure_sec: float = Field(
        ge=0.0, description="Mission elapsed time of departure after dwell in seconds."
    )
    travel_duration_sec: float = Field(ge=0.0, description="Transit duration in seconds.")
    dwell_duration_sec: float = Field(
        ge=0.0, description="Stationary scientific operation duration."
    )


class MissionScheduleResult(StrictMobilityModel):
    """Complete scheduled multi-waypoint mission timeline and feasibility summary."""

    mission_id: str = Field(description="Unique mission plan identifier.")
    rover_profile_id: str = Field(description="Rover profile identifier used.")
    legs: tuple[MissionLeg, ...] = Field(description="Ordered sequence of mission legs.")
    total_mission_distance_m: float = Field(
        ge=0.0, description="Total distance across all legs in meters."
    )
    total_travel_duration_sec: float = Field(
        ge=0.0, description="Total transit duration in seconds."
    )
    total_dwell_duration_sec: float = Field(
        ge=0.0, description="Total stationary scientific dwell duration."
    )
    total_mission_duration_sec: float = Field(
        ge=0.0, description="Total mission duration (travel + dwell)."
    )
    initial_soc: float = Field(ge=0.0, le=1.0, description="Starting battery state-of-charge.")
    final_soc: float = Field(description="Ending battery state-of-charge after all legs.")
    min_soc_encountered: float = Field(description="Lowest battery state-of-charge during mission.")
    schedule_feasible: bool = Field(description="True if all legs are feasible and energy viable.")
    geometric_feasible: bool = Field(
        default=True,
        description="True if all planned legs have continuous collision-free routes.",
    )
    energy_feasible: bool = Field(
        default=True,
        description="True if battery state-of-charge remains above minimum safe reserve.",
    )
    status: RouteFeasibilityStatus = Field(
        description="Overall mission feasibility classification."
    )
    warnings: tuple[str, ...] = Field(default=(), description="Operational warnings or alerts.")


# ---------------------------------------------------------------------------
# Provenance & Final Result
# ---------------------------------------------------------------------------
class MobilityProvenance(StrictMobilityModel):
    """Deterministic cryptographic provenance tracking for Gate G7 surface mobility."""

    terrain_dataset_id: str = Field(description="Elevation raster dataset identifier.")
    terrain_crs: str = Field(description="Coordinate reference system of terrain.")
    rover_profile_id: str = Field(description="Rover profile identifier.")
    rover_profile_hash: str = Field(
        description="SHA-256 fingerprint of rover mechanical parameters."
    )
    g6_handoff_fingerprint: str | None = Field(
        default=None, description="SHA-256 fingerprint of incoming G6 handoff bundle."
    )
    candidate_fingerprint: str | None = Field(
        default=None, description="SHA-256 fingerprint of selected candidate."
    )
    candidate_version_info: dict[str, int] | None = Field(
        default=None, description="Version dictionary (scientific_version, record_version)."
    )
    unknown_policy: str = Field(
        default="FAIL_CLOSED", description="Unknown terrain handling policy."
    )
    resolution_m: float = Field(default=20.0, description="Spatial resolution in meters.")
    algorithm_version: str = Field(
        default="1.0.0", description="Mobility engine algorithm version."
    )
    computation_timestamp_utc: str = Field(description="ISO-8601 UTC timestamp of execution.")
    sha256_digest: str = Field(description="Master deterministic SHA-256 digest of G7 plan.")


class MobilityPlanResult(StrictMobilityModel):
    """Master output of Gate G7 Surface Mobility & Traverse Planning."""

    plan_id: str = Field(description="Unique mobility plan identifier.")
    candidate_id: str | None = Field(
        default=None, description="Associated G6 landing site candidate ID if derived from handoff."
    )
    rover_profile: RoverProfile = Field(description="Rover profile utilized for simulation.")
    traversability_grid: TraversabilityGridResult = Field(
        description="Evaluated traversability raster."
    )
    obstacle_mask: ObstacleMaskResult = Field(description="Excluded obstacle mask.")
    primary_route: TraverseRoute = Field(description="Optimal primary planned route.")
    alternative_routes: tuple[TraverseRoute, ...] = Field(
        default=(), description="Secondary or contingency routes (e.g. slope-minimized)."
    )
    mission_schedule: MissionScheduleResult = Field(
        description="Comprehensive mission timeline and energy budget."
    )
    provenance: MobilityProvenance = Field(description="Cryptographic provenance record.")
