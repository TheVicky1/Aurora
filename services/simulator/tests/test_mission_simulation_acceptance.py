"""Acceptance test suite for Project Aurora Gate M5: Mission Simulation & Scenario Evaluation."""

from __future__ import annotations

import pytest

from simulator.mission_simulation import (
    ConstraintStatus,
    LunarSurfaceCoordinate,
    MissionEventType,
    MissionFeasibilityStatus,
    MissionScenario,
    MissionSimulationService,
    ResourceConstraintConfiguration,
    ScenarioCategory,
    ScenarioProvenance,
    ScenarioValidationError,
    ScenarioValidator,
    ScienceObjective,
    SelectedCandidateReference,
    SolarGenerationConfig,
    SolarGenerationModelType,
    TimelineConfiguration,
)
from simulator.mobility.contracts.models import (
    PathfindingAlgorithm,
    RouteFeasibilityStatus,
    RouteWaypoint,
    TraverseRoute,
)


@pytest.fixture
def sample_landing_site() -> SelectedCandidateReference:
    return SelectedCandidateReference(
        candidate_id="CANDIDATE_SHACKLETON_PEAK_A",
        candidate_name="Shackleton Connecting Ridge - Peak A",
        coordinates=LunarSurfaceCoordinate(
            latitude_deg=-89.7523,
            longitude_deg=120.4567,
            elevation_m=1250.0,
        ),
        g6_assessment_fingerprint="G6_ASSESSMENT_FINGERPRINT_123456",
    )


@pytest.fixture
def sample_science_objectives() -> tuple[ScienceObjective, ...]:
    return (
        ScienceObjective(
            objective_id="OBJ_01_VOLATILES",
            name="PSR Rim Volatiles Trench Sampling",
            target_location=LunarSurfaceCoordinate(
                latitude_deg=-89.7600,
                longitude_deg=120.5000,
                elevation_m=1210.0,
            ),
            required_dwell_duration_sec=3600.0,  # 1 hour
            priority=1,
            require_illumination=True,
            require_communication=False,
            payload_power_w=35.0,
        ),
        ScienceObjective(
            objective_id="OBJ_02_REGOLITH",
            name="High-Albedo Regolith Spectrometry",
            target_location=LunarSurfaceCoordinate(
                latitude_deg=-89.7650,
                longitude_deg=120.5500,
                elevation_m=1230.0,
            ),
            required_dwell_duration_sec=1800.0,  # 30 mins
            priority=2,
            require_illumination=True,
            require_communication=True,
            payload_power_w=20.0,
        ),
    )


@pytest.fixture
def baseline_scenario(
    sample_landing_site: SelectedCandidateReference,
    sample_science_objectives: tuple[ScienceObjective, ...],
) -> MissionScenario:
    return MissionScenario(
        scenario_id="SCENARIO_SHACKLETON_BASELINE",
        scenario_name="Shackleton Ridge Multi-Target Exploration - Baseline",
        scenario_category=ScenarioCategory.BASELINE,
        description="Reference mission evaluating volatiles trenching and spectrometry.",
        landing_site=sample_landing_site,
        approach_context_id="M4_MISSION_CONFIG_001",
        rover_profile_id="ROVER_VIPER_CLASS_V1",
        science_objectives=sample_science_objectives,
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T12:00:00Z",
            max_duration_hours=72.0,
            deployment_duration_sec=1800.0,
            return_dwell_duration_sec=600.0,
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=2500.0,
            min_safe_battery_soc=0.20,
            max_travel_distance_m=5000.0,
            require_return_contingency=True,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            created_at_utc="2026-11-13T12:00:00Z",
            configuration_digest="CONFIG_DIGEST_BASELINE",
        ),
    )


@pytest.fixture
def verified_baseline_routes() -> list[TraverseRoute]:
    """Sample verified empirical G7 routes for baseline scenario."""
    wp0 = RouteWaypoint(
        waypoint_id="WP_ORIGIN_LANDER",
        label="Touchdown Site",
        row=0,
        col=0,
        x_m=0.0,
        y_m=-6000.0,
        elevation_m=1250.0,
        dwell_time_sec=1800.0,
        scientific_value=1.0,
        is_mandatory=True,
    )
    wp1 = RouteWaypoint(
        waypoint_id="WP_01_OBJ_01_VOLATILES",
        label="Volatiles Site",
        row=0,
        col=0,
        x_m=200.0,
        y_m=-5800.0,
        elevation_m=1210.0,
        dwell_time_sec=3600.0,
        scientific_value=1.0,
        is_mandatory=True,
    )
    wp2 = RouteWaypoint(
        waypoint_id="WP_02_OBJ_02_REGOLITH",
        label="Regolith Site",
        row=0,
        col=0,
        x_m=400.0,
        y_m=-5600.0,
        elevation_m=1230.0,
        dwell_time_sec=1800.0,
        scientific_value=1.0,
        is_mandatory=True,
    )
    r1 = TraverseRoute(
        route_id="ROUTE_01",
        algorithm_used=PathfindingAlgorithm.ASTAR_8CONNECTED,
        waypoints=(wp0, wp1),
        segments=(),
        path_coords=((0, 0), (1, 1)),
        total_distance_m=282.8,
        total_duration_sec=2828.0,
        total_energy_consumed_wh=150.0,
        total_solar_generated_wh=0.0,
        net_energy_wh=-150.0,
        max_slope_deg=4.5,
        avg_slope_deg=3.2,
        feasibility_status=RouteFeasibilityStatus.FEASIBLE,
        feasibility_reasons=("Empirical A* path verified.",),
        execution_time_sec=0.05,
    )
    r2 = TraverseRoute(
        route_id="ROUTE_02",
        algorithm_used=PathfindingAlgorithm.ASTAR_8CONNECTED,
        waypoints=(wp1, wp2),
        segments=(),
        path_coords=((1, 1), (2, 2)),
        total_distance_m=282.8,
        total_duration_sec=2828.0,
        total_energy_consumed_wh=150.0,
        total_solar_generated_wh=0.0,
        net_energy_wh=-150.0,
        max_slope_deg=4.5,
        avg_slope_deg=3.2,
        feasibility_status=RouteFeasibilityStatus.FEASIBLE,
        feasibility_reasons=("Empirical A* path verified.",),
        execution_time_sec=0.05,
    )
    r3 = TraverseRoute(
        route_id="ROUTE_03",
        algorithm_used=PathfindingAlgorithm.ASTAR_8CONNECTED,
        waypoints=(wp2, wp0),
        segments=(),
        path_coords=((2, 2), (0, 0)),
        total_distance_m=565.7,
        total_duration_sec=5657.0,
        total_energy_consumed_wh=280.0,
        total_solar_generated_wh=0.0,
        net_energy_wh=-280.0,
        max_slope_deg=4.5,
        avg_slope_deg=3.2,
        feasibility_status=RouteFeasibilityStatus.FEASIBLE,
        feasibility_reasons=("Empirical A* return path verified.",),
        execution_time_sec=0.05,
    )
    return [r1, r2, r3]


class MockInterval:
    def __init__(self, start_utc: str, end_utc: str, interval_type: str = "DAYLIGHT"):
        self.start_utc = start_utc
        self.end_utc = end_utc
        self.interval_type = interval_type


class MockIlluminationResult:
    def __init__(self, sunlit_intervals: list[MockInterval]):
        self.continuous_sunlit_intervals = tuple(sunlit_intervals)
        self.continuous_shadow_intervals = ()


class MockCommInterval:
    def __init__(self, start_epoch_utc: str, end_epoch_utc: str, status: str = "CLEAR"):
        self.start_epoch_utc = start_epoch_utc
        self.end_epoch_utc = end_epoch_utc
        self.status = status


class MockCommunicationResult:
    def __init__(self, intervals: list[MockCommInterval]):
        self.intervals = tuple(intervals)


@pytest.fixture
def broad_illumination() -> MockIlluminationResult:
    return MockIlluminationResult(
        [MockInterval("2026-11-13T00:00:00Z", "2026-11-16T00:00:00Z", "DAYLIGHT")]
    )


@pytest.fixture
def broad_communication() -> MockCommunicationResult:
    return MockCommunicationResult(
        [MockCommInterval("2026-11-13T00:00:00Z", "2026-11-16T00:00:00Z", "CLEAR")]
    )


def test_scenario_validation_rules(baseline_scenario: MissionScenario):
    """Verify strict fail-closed validation of scenario parameters."""
    ScenarioValidator.validate_and_raise(baseline_scenario)

    # Invalid latitude
    bad_lat = baseline_scenario.landing_site.coordinates.model_copy(update={"latitude_deg": -95.0})
    bad_site = baseline_scenario.landing_site.model_copy(update={"coordinates": bad_lat})
    bad_scenario = baseline_scenario.model_copy(update={"landing_site": bad_site})
    with pytest.raises(ScenarioValidationError) as exc:
        ScenarioValidator.validate_and_raise(bad_scenario)
    assert "latitude_deg" in str(exc.value)

    # Invalid UTC epoch
    bad_timeline = baseline_scenario.timeline_config.model_copy(
        update={"start_epoch_utc": "invalid-time"}
    )
    bad_scenario = baseline_scenario.model_copy(update={"timeline_config": bad_timeline})
    with pytest.raises(ScenarioValidationError) as exc:
        ScenarioValidator.validate_and_raise(bad_scenario)
    assert "Invalid ISO-8601" in str(exc.value)

    # Invalid battery capacity
    bad_res = baseline_scenario.resource_constraints.model_copy(
        update={"initial_battery_wh": -50.0}
    )
    bad_scenario = baseline_scenario.model_copy(update={"resource_constraints": bad_res})
    with pytest.raises(ScenarioValidationError) as exc:
        ScenarioValidator.validate_and_raise(bad_scenario)
    assert "initial_battery_wh must be positive" in str(exc.value)


def test_mission_continuity_preserves_landing_coordinates(baseline_scenario: MissionScenario):
    """Verify landing candidate coordinates serve as immutable origin (WP0)."""
    service = MissionSimulationService()
    report = service.simulate_scenario(baseline_scenario)

    first_event = report.timeline[0]
    assert first_event.event_type == MissionEventType.MISSION_START
    assert first_event.location is not None
    assert (
        first_event.location.latitude_deg == baseline_scenario.landing_site.coordinates.latitude_deg
    )
    assert (
        first_event.location.longitude_deg
        == baseline_scenario.landing_site.coordinates.longitude_deg
    )


def test_baseline_mission_simulation_execution(
    baseline_scenario: MissionScenario,
    verified_baseline_routes: list[TraverseRoute],
    broad_illumination: MockIlluminationResult,
    broad_communication: MockCommunicationResult,
):
    """Verify end-to-end timeline simulation, energy accounting, and constraint compliance."""
    service = MissionSimulationService()
    report = service.simulate_scenario(
        baseline_scenario,
        mobility_routes=verified_baseline_routes,
        illumination_data=broad_illumination,
        communication_data=broad_communication,
    )

    assert report.simulation_id.startswith("SIM_")
    assert report.feasibility_status == MissionFeasibilityStatus.FEASIBLE
    assert len(report.timeline) >= 6

    # Verify event types sequence
    event_types = [e.event_type for e in report.timeline]
    assert event_types[0] == MissionEventType.MISSION_START
    assert event_types[1] == MissionEventType.SURFACE_DEPLOYMENT
    assert event_types[2] == MissionEventType.OUTBOUND_TRAVERSAL
    assert event_types[3] == MissionEventType.SCIENCE_ACTIVITY
    assert event_types[4] == MissionEventType.INTER_TARGET_TRAVERSAL
    assert event_types[5] == MissionEventType.SCIENCE_ACTIVITY
    assert event_types[6] == MissionEventType.RETURN_TRAVERSAL
    assert event_types[7] == MissionEventType.MISSION_END

    # Verify energy accounting
    rb = report.resource_budget
    assert rb.initial_battery_wh == 2500.0
    assert rb.locomotion_energy_wh > 0.0
    assert rb.hotel_energy_wh > 0.0
    assert rb.science_energy_wh > 0.0
    assert rb.final_battery_wh < rb.initial_battery_wh
    assert rb.final_soc > rb.min_safe_soc_threshold
    assert rb.is_battery_reserve_compliant is True
    assert rb.return_contingency_viable is True

    # Provenance
    assert len(report.provenance.sha256_digest) == 64
    assert report.provenance.algorithm_version == "AURORA-M5-ENGINE-V1.0.0"


def test_battery_reserve_violation_triggers_infeasible(
    baseline_scenario: MissionScenario,
    verified_baseline_routes: list[TraverseRoute],
    broad_illumination: MockIlluminationResult,
    broad_communication: MockCommunicationResult,
):
    """Verify tight battery floor triggers INFEASIBLE status and violation detail."""
    starved_res = baseline_scenario.resource_constraints.model_copy(
        update={"initial_battery_wh": 100.0, "min_safe_battery_soc": 0.40}
    )
    starved_scenario = baseline_scenario.model_copy(
        update={"scenario_id": "SCENARIO_STARVED", "resource_constraints": starved_res}
    )

    service = MissionSimulationService()
    report = service.simulate_scenario(
        starved_scenario,
        mobility_routes=verified_baseline_routes,
        illumination_data=broad_illumination,
        communication_data=broad_communication,
    )

    assert report.feasibility_status == MissionFeasibilityStatus.INFEASIBLE
    reserve_constraint = next(
        c for c in report.constraints if c.constraint_id == "MIN_SAFE_BATTERY_RESERVE"
    )
    assert reserve_constraint.status == ConstraintStatus.VIOLATED
    assert report.resource_budget.is_battery_reserve_compliant is False


def test_multi_scenario_comparison(
    baseline_scenario: MissionScenario,
    verified_baseline_routes: list[TraverseRoute],
    broad_illumination: MockIlluminationResult,
    broad_communication: MockCommunicationResult,
):
    """Verify side-by-side comparison across scenario categories without arbitrary scores."""
    service = MissionSimulationService()

    # Create Alternative Rover alternative
    sc_alt_rover = baseline_scenario.model_copy(
        update={
            "scenario_id": "SCENARIO_ALT_ROVER_LIGHT",
            "scenario_name": "Lightweight Fast Surface Scout Alternative",
            "scenario_category": ScenarioCategory.ALTERNATIVE_ROVER,
            "rover_profile_id": "ROVER_LIGHT_SCOUT_V1",
            "resource_constraints": baseline_scenario.resource_constraints.model_copy(
                update={"initial_battery_wh": 600.0, "min_safe_battery_soc": 0.15}
            ),
        }
    )

    # Create Constrained Mission alternative
    sc_constrained = baseline_scenario.model_copy(
        update={
            "scenario_id": "SCENARIO_CONSTRAINED",
            "scenario_name": "High-Reserve Constrained Mission",
            "scenario_category": ScenarioCategory.CONSTRAINED_MISSION,
            "resource_constraints": baseline_scenario.resource_constraints.model_copy(
                update={"min_safe_battery_soc": 0.35}
            ),
        }
    )

    result = service.compare_scenarios(
        baseline_scenario,
        [sc_alt_rover, sc_constrained],
        baseline_routes=verified_baseline_routes,
        alternative_routes=[verified_baseline_routes, verified_baseline_routes],
        illumination_data=broad_illumination,
        communication_data=broad_communication,
    )

    assert result.baseline_scenario_id == baseline_scenario.scenario_id
    assert len(result.scenarios) == 3
    assert "SCENARIO_ALT_ROVER_LIGHT" in result.comparison_matrix["comparisons"]
    assert "SCENARIO_CONSTRAINED" in result.comparison_matrix["comparisons"]

    # Verify deltas are computed
    diff_rover = result.comparison_matrix["comparisons"]["SCENARIO_ALT_ROVER_LIGHT"]
    assert "delta_energy_wh" in diff_rover
    assert "delta_duration_hours" in diff_rover
    assert diff_rover["category"] == "ALTERNATIVE_ROVER"


def test_sensitivity_analysis_parameter_boundaries(
    baseline_scenario: MissionScenario,
    verified_baseline_routes: list[TraverseRoute],
    broad_illumination: MockIlluminationResult,
    broad_communication: MockCommunicationResult,
):
    """Verify sensitivity engine identifies feasibility boundaries across reserve floors."""
    service = MissionSimulationService()
    result = service.run_sensitivity_analysis(
        baseline_scenario,
        mobility_routes=verified_baseline_routes,
        illumination_data=broad_illumination,
        communication_data=broad_communication,
    )

    assert result.scenario_id == baseline_scenario.scenario_id
    assert len(result.tested_parameters) == 2

    p_soc = next(p for p in result.tested_parameters if p.parameter_name == "min_safe_battery_soc")
    assert p_soc.baseline_value == 0.20
    assert p_soc.feasible_range is not None

    p_dwell = next(
        p for p in result.tested_parameters if p.parameter_name == "science_dwell_duration_scale"
    )
    assert p_dwell.baseline_value == 1.0
    assert p_dwell.feasible_range is not None


def test_deterministic_provenance_digest(
    baseline_scenario: MissionScenario,
    verified_baseline_routes: list[TraverseRoute],
    broad_illumination: MockIlluminationResult,
    broad_communication: MockCommunicationResult,
):
    """Verify identical scenarios yield identical cryptographic digests."""
    service = MissionSimulationService()
    report1 = service.simulate_scenario(
        baseline_scenario,
        mobility_routes=verified_baseline_routes,
        illumination_data=broad_illumination,
        communication_data=broad_communication,
    )
    report2 = service.simulate_scenario(
        baseline_scenario,
        mobility_routes=verified_baseline_routes,
        illumination_data=broad_illumination,
        communication_data=broad_communication,
    )

    assert report1.resource_budget.total_consumed_wh == report2.resource_budget.total_consumed_wh
    assert report1.provenance.algorithm_version == report2.provenance.algorithm_version
    assert report1.provenance.sha256_digest == report2.provenance.sha256_digest
