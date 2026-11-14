"""Project Aurora Gate M5: Mission Simulation & Scenario Evaluation Contracts.

Defines strict domain models, enums, scenario configurations, timeline events,
resource accounting, multi-scenario comparisons, sensitivity models, and
traceable provenance for complete lunar surface mission scenario simulations.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictSimulationModel(BaseModel):
    """Base model enforcing immutability, extra-field forbidding, and type validation."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class ScenarioCategory(StrEnum):
    """Approved scenario comparison categories for lunar surface missions."""

    BASELINE = "BASELINE"
    ALTERNATIVE_LANDING_SITE = "ALTERNATIVE_LANDING_SITE"
    ALTERNATIVE_ROVER = "ALTERNATIVE_ROVER"
    EXTENDED_DURATION = "EXTENDED_DURATION"
    CONSTRAINED_MISSION = "CONSTRAINED_MISSION"


class MissionEventType(StrEnum):
    """Ordered event types in a time-dependent mission simulation timeline."""

    MISSION_START = "MISSION_START"
    SURFACE_DEPLOYMENT = "SURFACE_DEPLOYMENT"
    OUTBOUND_TRAVERSAL = "OUTBOUND_TRAVERSAL"
    SCIENCE_ACTIVITY = "SCIENCE_ACTIVITY"
    INTER_TARGET_TRAVERSAL = "INTER_TARGET_TRAVERSAL"
    RETURN_TRAVERSAL = "RETURN_TRAVERSAL"
    MISSION_END = "MISSION_END"


class EventStatus(StrEnum):
    """Status outcome of an individual timeline event."""

    COMPLETED = "COMPLETED"
    MARGINAL = "MARGINAL"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class MissionFeasibilityStatus(StrEnum):
    """Overall feasibility outcome for a simulated lunar mission scenario."""

    FEASIBLE = "FEASIBLE"
    MARGINAL = "MARGINAL"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"


class ConstraintStatus(StrEnum):
    """Explicit 4-state evaluation status for mission constraints."""

    SATISFIED = "SATISFIED"
    VIOLATED = "VIOLATED"
    UNKNOWN = "UNKNOWN"
    NOT_EVALUATED = "NOT_EVALUATED"


class SolarGenerationModelType(StrEnum):
    """Model used for solar array power harvesting estimation."""

    UNMODELLED = "UNMODELLED"
    SIMPLIFIED_ZENITH_COSINE = "SIMPLIFIED_ZENITH_COSINE"
    EXPLICIT_TIME_SERIES = "EXPLICIT_TIME_SERIES"


# ---------------------------------------------------------------------------
# Coordinate and Spatial Models
# ---------------------------------------------------------------------------
class LunarSurfaceCoordinate(StrictSimulationModel):
    """Lunar spherical surface coordinate with optional elevation."""

    latitude_deg: float = Field(ge=-90.0, le=90.0, description="Latitude in degrees.")
    longitude_deg: float = Field(ge=-180.0, le=360.0, description="Longitude in degrees.")
    elevation_m: float | None = Field(
        default=None, description="Elevation in meters relative to datum."
    )


# ---------------------------------------------------------------------------
# Science Objective Models
# ---------------------------------------------------------------------------
class ScienceObjective(StrictSimulationModel):
    """Scientific objective at a designated target coordinate."""

    objective_id: str = Field(description="Unique identifier for the science objective.")
    name: str = Field(description="Human-readable objective description.")
    target_location: LunarSurfaceCoordinate = Field(description="Target surface coordinate.")
    required_dwell_duration_sec: float = Field(
        ge=0.0, description="Required stationary observation/sampling duration in seconds."
    )
    priority: int = Field(
        ge=1, le=5, default=1, description="Priority ranking (1=Highest/Mandatory)."
    )
    require_illumination: bool = Field(
        default=True, description="Whether direct solar illumination is required during dwell."
    )
    require_communication: bool = Field(
        default=False, description="Whether direct communication contact is required during dwell."
    )
    payload_power_w: float = Field(
        default=0.0, ge=0.0, description="Power consumed by active science instruments in Watts."
    )


# ---------------------------------------------------------------------------
# Configuration Models
# ---------------------------------------------------------------------------
class TimelineConfiguration(StrictSimulationModel):
    """Temporal parameters defining the mission simulation horizon."""

    start_epoch_utc: str = Field(description="Mission start epoch in ISO-8601 UTC format.")
    max_duration_hours: float = Field(
        gt=0.0, default=72.0, description="Maximum permitted mission duration in hours."
    )
    activity_time_step_sec: float = Field(
        gt=0.0, default=60.0, description="Simulation step interval in seconds."
    )
    deployment_duration_sec: float = Field(
        default=1800.0, ge=0.0, description="Duration of initial surface deployment in seconds."
    )
    return_dwell_duration_sec: float = Field(
        default=600.0, ge=0.0, description="Duration of mission wrap-up dwell at lander in seconds."
    )


class ResourceConstraintConfiguration(StrictSimulationModel):
    """Configured resource limits and reserve margins."""

    initial_battery_wh: float = Field(
        gt=0.0, default=1000.0, description="Starting battery capacity in Watt-hours."
    )
    min_safe_battery_soc: float = Field(
        ge=0.05,
        le=0.50,
        default=0.20,
        description="Minimum safe battery state-of-charge (SoC) reserve floor.",
    )
    max_travel_distance_m: float | None = Field(
        default=None, gt=0.0, description="Maximum permitted cumulative travel distance in meters."
    )
    max_mission_duration_hours: float | None = Field(
        default=None, gt=0.0, description="Maximum permitted mission duration in hours."
    )
    require_return_contingency: bool = Field(
        default=True, description="Whether mission must reserve energy to return to lander."
    )


class SolarGenerationConfig(StrictSimulationModel):
    """Configuration for solar energy harvesting during daylight intervals."""

    model_type: SolarGenerationModelType = Field(
        default=SolarGenerationModelType.UNMODELLED,
        description="Method used to calculate solar power generation.",
    )
    panel_area_m2: float = Field(
        ge=0.0, default=1.2, description="Effective solar array area in m²."
    )
    panel_efficiency: float = Field(
        gt=0.0, le=1.0, default=0.28, description="Solar cell conversion efficiency."
    )
    dust_degradation_factor: float = Field(
        gt=0.0, le=1.0, default=0.90, description="Dust obscuration degradation factor."
    )


class SelectedCandidateReference(StrictSimulationModel):
    """Immutable reference to the selected landing site candidate (WP0)."""

    candidate_id: str = Field(description="Unique candidate identifier from G6.")
    candidate_name: str = Field(description="Human-readable candidate site name.")
    coordinates: LunarSurfaceCoordinate = Field(
        description="Exact touchdown surface coordinates serving as WP0."
    )
    g6_assessment_fingerprint: str | None = Field(
        default=None, description="Fingerprint of G6 landing site suitability assessment."
    )


class ScenarioProvenance(StrictSimulationModel):
    """Traceable provenance attached to a scenario configuration."""

    author: str = Field(default="Project Aurora Mission Architect")
    created_at_utc: str = Field(description="ISO-8601 UTC creation timestamp.")
    algorithm_version: str = Field(default="AURORA-M5-ENGINE-V1.0.0")
    configuration_digest: str = Field(default="", description="Deterministic SHA-256 fingerprint.")


class MissionScenario(StrictSimulationModel):
    """Complete, self-contained configuration for a lunar mission scenario."""

    scenario_id: str = Field(description="Unique scenario identifier.")
    scenario_name: str = Field(description="Human-readable scenario name.")
    scenario_category: ScenarioCategory = Field(
        default=ScenarioCategory.BASELINE, description="Comparison category."
    )
    description: str = Field(default="", description="Operational narrative / objectives.")
    landing_site: SelectedCandidateReference = Field(
        description="Landing site serving as mission origin."
    )
    approach_context_id: str | None = Field(
        default=None, description="Optional M4 approach corridor context ID."
    )
    rover_profile_id: str = Field(
        default="ROVER_VIPER_CLASS", description="G7 rover mechanical and kinematic profile ID."
    )
    science_objectives: tuple[ScienceObjective, ...] = Field(
        description="Ordered sequence of surface science targets."
    )
    timeline_config: TimelineConfiguration = Field(description="Temporal configuration.")
    resource_constraints: ResourceConstraintConfiguration = Field(
        description="Configured resource limits."
    )
    solar_config: SolarGenerationConfig = Field(
        default_factory=SolarGenerationConfig, description="Solar power modeling configuration."
    )
    provenance: ScenarioProvenance = Field(description="Scenario provenance metadata.")

    @model_validator(mode="after")
    def validate_scenario(self) -> MissionScenario:
        if len(self.science_objectives) < 1:
            raise ValueError("MissionScenario must contain at least one ScienceObjective.")
        return self


# ---------------------------------------------------------------------------
# Timeline and Event Models
# ---------------------------------------------------------------------------
class ConstraintEvaluationDetail(StrictSimulationModel):
    """Detailed evaluation result for an individual operational constraint."""

    constraint_id: str = Field(description="Unique constraint identifier.")
    name: str = Field(description="Human-readable constraint name.")
    status: ConstraintStatus = Field(
        description="Outcome status (SATISFIED, VIOLATED, UNKNOWN, NOT_EVALUATED)."
    )
    threshold_value: float = Field(description="Configured numerical threshold.")
    observed_value: float | None = Field(default=None, description="Evaluated numerical value.")
    unit: str = Field(description="Unit of measurement.")
    margin: float | None = Field(default=None, description="Margin above/below threshold.")
    is_mandatory: bool = Field(
        default=True, description="Whether violation causes overall mission failure."
    )
    explanation: str = Field(description="Scientific rationale and explanation.")


class TimelineEvent(StrictSimulationModel):
    """Discrete, ordered activity in the simulated mission timeline."""

    event_id: str = Field(description="Unique event identifier (e.g. 'EVT_001').")
    event_type: MissionEventType = Field(description="Categorical event type.")
    name: str = Field(description="Human-readable activity title.")
    start_epoch_utc: str = Field(description="Activity start timestamp in ISO-8601 UTC.")
    end_epoch_utc: str = Field(description="Activity end timestamp in ISO-8601 UTC.")
    elapsed_start_sec: float = Field(
        ge=0.0, description="Mission elapsed time at start in seconds."
    )
    elapsed_end_sec: float = Field(ge=0.0, description="Mission elapsed time at end in seconds.")
    duration_seconds: float = Field(ge=0.0, description="Duration of activity in seconds.")
    location: LunarSurfaceCoordinate | None = Field(
        default=None, description="Surface location of activity if stationary."
    )
    start_soc: float = Field(
        ge=0.0, le=1.0, description="Battery state-of-charge at activity start."
    )
    end_soc: float = Field(description="Battery state-of-charge at activity end.")
    energy_consumed_wh: float = Field(ge=0.0, description="Total energy consumed during event.")
    solar_harvested_wh: float = Field(
        ge=0.0, description="Total solar energy harvested during event."
    )
    illumination_status: str = Field(
        default="UNKNOWN",
        description="Illumination condition during activity.",
    )
    communication_status: str = Field(
        default="UNKNOWN",
        description="Communication link status during activity (CLEAR, OBSTRUCTED, UNKNOWN).",
    )
    constraints_evaluated: tuple[ConstraintEvaluationDetail, ...] = Field(
        default=(), description="Constraints checked during this activity."
    )
    status: EventStatus = Field(description="Execution outcome of event.")
    notes: str = Field(default="", description="Operational notes or telemetry observations.")


# ---------------------------------------------------------------------------
# Resource Budget Summary Model
# ---------------------------------------------------------------------------
class ResourceBudgetSummary(StrictSimulationModel):
    """Comprehensive resource and energy accounting across the entire mission."""

    initial_battery_wh: float = Field(gt=0.0, description="Starting usable battery energy in Wh.")
    initial_soc: float = Field(ge=0.0, le=1.0, description="Starting battery state-of-charge.")
    locomotion_energy_wh: float = Field(
        ge=0.0, description="Total locomotion energy consumed across all legs."
    )
    hotel_energy_wh: float = Field(
        ge=0.0, description="Total hotel/avionics standby energy consumed."
    )
    science_energy_wh: float = Field(
        ge=0.0, description="Total energy consumed by active science payloads."
    )
    total_consumed_wh: float = Field(
        ge=0.0, description="Total energy consumed (locomotion + hotel + science)."
    )
    total_solar_generated_wh: float = Field(ge=0.0, description="Total solar energy harvested.")
    net_energy_wh: float = Field(description="Net energy delta: solar_generated - total_consumed.")
    final_battery_wh: float = Field(description="Ending battery energy in Wh.")
    final_soc: float = Field(description="Ending battery state-of-charge.")
    min_soc_reached: float = Field(description="Lowest battery state-of-charge encountered.")
    min_safe_soc_threshold: float = Field(description="Configured safe battery floor.")
    is_battery_reserve_compliant: bool = Field(
        description="True if battery stayed above safe SoC floor."
    )
    return_contingency_viable: bool = Field(
        description="True if rover has sufficient battery to complete return traverse to lander."
    )
    energy_deficit_wh: float = Field(
        ge=0.0, description="Deficit below safe SoC floor in Wh (0.0 if compliant)."
    )


# ---------------------------------------------------------------------------
# Multi-Scenario Comparison Models
# ---------------------------------------------------------------------------
class ScenarioComparisonRow(StrictSimulationModel):
    """Tabular summary row comparing one scenario alternative."""

    scenario_id: str
    scenario_name: str
    category: ScenarioCategory
    landing_site_name: str
    rover_name: str
    total_distance_m: float
    total_duration_hours: float
    total_energy_consumed_wh: float
    solar_energy_generated_wh: float
    net_energy_wh: float
    final_soc: float
    min_soc_reached: float
    satisfied_constraints_count: int
    violated_constraints_count: int
    unknown_conditions_count: int
    feasibility_status: MissionFeasibilityStatus
    key_trade_off_notes: str


class ScenarioComparisonResult(StrictSimulationModel):
    """Multi-scenario comparative analysis across alternative mission configurations."""

    baseline_scenario_id: str
    scenarios: tuple[ScenarioComparisonRow, ...]
    comparison_matrix: dict[str, Any]
    disclaimer: str = (
        "Transparent multi-metric trade-off evaluation. Project Aurora does not synthesize "
        "arbitrary black-box universal scores."
    )
    redistribution_tier: str = "PUBLIC_ALLOWED"
    public_export_allowed: bool = True
    origin_class: str = "NASA_SOLE"


# ---------------------------------------------------------------------------
# Sensitivity Models
# ---------------------------------------------------------------------------
class SensitivityParameter(StrictSimulationModel):
    """Observation of how one varying parameter affects mission outcomes."""

    parameter_name: str
    baseline_value: float
    tested_values: tuple[float, ...]
    feasible_range: tuple[float, float] | None = None
    impacted_metrics: tuple[str, ...] = ()
    notes: str = ""


class SensitivityAnalysisResult(StrictSimulationModel):
    """Evaluated sensitivity and threshold boundaries for configurable parameters."""

    scenario_id: str
    tested_parameters: tuple[SensitivityParameter, ...]
    feasibility_boundary_summary: str
    redistribution_tier: str = "PUBLIC_ALLOWED"
    public_export_allowed: bool = True
    origin_class: str = "NASA_SOLE"


# ---------------------------------------------------------------------------
# Simulation Provenance & Master Report
# ---------------------------------------------------------------------------
class SimulationExecutionProvenance(StrictSimulationModel):
    """Cryptographic provenance record binding all inputs, datasets, and engine versions."""

    simulation_id: str
    scenario_id: str
    scenario_fingerprint: str
    g6_candidate_id: str
    g7_rover_profile_id: str
    terrain_dataset_id: str
    ephemeris_model_used: str
    illumination_model_used: str
    computation_timestamp_utc: str
    algorithm_version: str = "AURORA-M5-ENGINE-V1.0.0"
    sha256_digest: str
    uncertainties_and_limitations: tuple[str, ...]
    redistribution_tier: str = "PUBLIC_ALLOWED"
    public_export_allowed: bool = True
    origin_class: str = "NASA_SOLE"


class MissionSimulationReport(StrictSimulationModel):
    """Consolidated master report of an executed mission simulation."""

    simulation_id: str
    scenario: MissionScenario
    timeline: tuple[TimelineEvent, ...]
    resource_budget: ResourceBudgetSummary
    constraints: tuple[ConstraintEvaluationDetail, ...]
    feasibility_status: MissionFeasibilityStatus
    feasibility_reasons: tuple[str, ...]
    uncertainties_and_limitations: tuple[str, ...]
    provenance: SimulationExecutionProvenance
