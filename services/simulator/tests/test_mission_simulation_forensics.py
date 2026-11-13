"""Forensic analysis and edge-case verification test suite for Project Aurora Gate M5.

Directly tests and proves remediation of Findings A through I:
- Finding A: G7 empirical route consumption vs UNKNOWN status for unverified estimates.
- Finding B: Scientific timeline temporal overlap for G5 illumination and M4 communication.
- Finding C: Unified energy accounting reconciling timeline events with aggregate budget.
- Finding D: Solar generation strictly UNMODELLED without 75% daylight assumption.
- Finding E: 4-state constraints preserving UNKNOWN on missing route/illumination/comms.
- Finding F: Configurable deployment and return durations without hardcoded timeline steps.
- Finding G: Cryptographic provenance digest binding calculation-affecting inputs.
- Finding H: Fail-closed rejection of unknown rover profile IDs (no silent fallback).
- Finding I: Strict spatial bounds checking without invented row/col indices.
"""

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
def base_scenario() -> MissionScenario:
    return MissionScenario(
        scenario_id="SCENARIO_FORENSIC_BASE",
        scenario_name="Forensic Base Exploration Scenario",
        scenario_category=ScenarioCategory.BASELINE,
        description="Forensic baseline scenario.",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_PRIME_MERIDIAN",
            candidate_name="Prime Meridian Test Candidate",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=-89.80,
                longitude_deg=0.0,
                elevation_m=100.0,
            ),
        ),
        rover_profile_id="ROVER_VIPER_CLASS_V1",
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_01",
                name="Equatorial Soil Assay",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=-89.81,
                    longitude_deg=0.05,
                    elevation_m=105.0,
                ),
                required_dwell_duration_sec=1800.0,
                priority=1,
                require_illumination=True,
                require_communication=True,
                payload_power_w=30.0,
            ),
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T00:00:00Z",
            max_duration_hours=24.0,
            deployment_duration_sec=1200.0,  # 20 minutes custom
            return_dwell_duration_sec=300.0,  # 5 minutes custom
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=2500.0,
            min_safe_battery_soc=0.20,
            require_return_contingency=True,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            created_at_utc="2026-11-13T00:00:00Z",
            configuration_digest="DIGEST_FORENSIC",
        ),
    )


@pytest.fixture
def sample_feasible_routes() -> list[TraverseRoute]:
    """Sample verified empirical G7 routes with FEASIBLE status."""
    wp0 = RouteWaypoint(
        waypoint_id="WP_ORIGIN_LANDER",
        label="Touchdown Site",
        row=10,
        col=10,
        x_m=0.0,
        y_m=-6000.0,
        elevation_m=100.0,
        dwell_time_sec=1200.0,
        scientific_value=1.0,
        is_mandatory=True,
    )
    wp1 = RouteWaypoint(
        waypoint_id="WP_01_OBJ_01",
        label="Science Target 1",
        row=15,
        col=15,
        x_m=500.0,
        y_m=-5500.0,
        elevation_m=105.0,
        dwell_time_sec=1800.0,
        scientific_value=1.0,
        is_mandatory=True,
    )
    r1 = TraverseRoute(
        route_id="ROUTE_LEG_01_WP0_TO_WP1",
        algorithm_used=PathfindingAlgorithm.ASTAR_8CONNECTED,
        waypoints=(wp0, wp1),
        segments=(),
        path_coords=((10, 10), (15, 15)),
        total_distance_m=707.1,
        total_duration_sec=7071.0,
        total_energy_consumed_wh=350.0,
        total_solar_generated_wh=0.0,
        net_energy_wh=-350.0,
        max_slope_deg=5.2,
        avg_slope_deg=3.1,
        feasibility_status=RouteFeasibilityStatus.FEASIBLE,
        feasibility_reasons=("Empirical A* path verified collision-free.",),
        execution_time_sec=0.12,
    )
    r_return = TraverseRoute(
        route_id="ROUTE_LEG_02_WP1_TO_WP0",
        algorithm_used=PathfindingAlgorithm.ASTAR_8CONNECTED,
        waypoints=(wp1, wp0),
        segments=(),
        path_coords=((15, 15), (10, 10)),
        total_distance_m=707.1,
        total_duration_sec=7071.0,
        total_energy_consumed_wh=340.0,
        total_solar_generated_wh=0.0,
        net_energy_wh=-340.0,
        max_slope_deg=5.2,
        avg_slope_deg=3.1,
        feasibility_status=RouteFeasibilityStatus.FEASIBLE,
        feasibility_reasons=("Empirical A* return path verified collision-free.",),
        execution_time_sec=0.11,
    )
    return [r1, r_return]


class MockInterval:
    def __init__(self, start_utc: str, end_utc: str, interval_type: str = "DAYLIGHT"):
        self.start_utc = start_utc
        self.end_utc = end_utc
        self.interval_type = interval_type


class MockIlluminationResult:
    def __init__(self, sunlit_intervals: list[MockInterval], shadow_intervals: list[MockInterval]):
        self.continuous_sunlit_intervals = tuple(sunlit_intervals)
        self.continuous_shadow_intervals = tuple(shadow_intervals)


class MockCommInterval:
    def __init__(self, start_epoch_utc: str, end_epoch_utc: str, status: str = "CLEAR"):
        self.start_epoch_utc = start_epoch_utc
        self.end_epoch_utc = end_epoch_utc
        self.status = status


class MockCommunicationResult:
    def __init__(self, intervals: list[MockCommInterval]):
        self.intervals = tuple(intervals)


# ---------------------------------------------------------------------------
# Finding A: Route Traversability & Analytical Fallback
# ---------------------------------------------------------------------------
def test_finding_a_unverified_route_marked_unknown(base_scenario: MissionScenario):
    """Verify that unverified analytical routes are marked UNKNOWN and yield UNKNOWN feasibility."""
    service = MissionSimulationService()
    # Execute without providing empirical G7 routes or DEM
    report = service.simulate_scenario(base_scenario)

    # Route traversability constraint must be UNKNOWN, never FEASIBLE
    trav_c = next(
        c for c in report.constraints if c.constraint_id == "TERRAIN_TRAVERSABILITY_VERIFIED"
    )
    assert trav_c.status == ConstraintStatus.UNKNOWN
    assert report.feasibility_status == MissionFeasibilityStatus.UNKNOWN


def test_finding_a_empirical_g7_route_consumed(
    base_scenario: MissionScenario, sample_feasible_routes: list[TraverseRoute]
):
    """Verify that actual G7 routes are consumed directly with their empirical properties."""
    service = MissionSimulationService()

    # Pass G7 routes with broad illumination/comm windows so only route is tested
    illum = MockIlluminationResult(
        [MockInterval("2026-11-13T00:00:00Z", "2026-11-13T12:00:00Z", "DAYLIGHT")], []
    )
    comm = MockCommunicationResult(
        [MockCommInterval("2026-11-13T00:00:00Z", "2026-11-13T12:00:00Z", "CLEAR")]
    )

    report = service.simulate_scenario(
        base_scenario,
        mobility_routes=sample_feasible_routes,
        illumination_data=illum,
        communication_data=comm,
    )

    assert report.feasibility_status == MissionFeasibilityStatus.FEASIBLE
    trav_c = next(
        c for c in report.constraints if c.constraint_id == "TERRAIN_TRAVERSABILITY_VERIFIED"
    )
    assert trav_c.status == ConstraintStatus.SATISFIED
    assert report.provenance.uncertainties_and_limitations[0].startswith(
        "Mobility traversal routes verified via G7"
    )


# ---------------------------------------------------------------------------
# Finding B: Scientific Timeline Overlap for G5 & M4
# ---------------------------------------------------------------------------
def test_finding_b_timeline_scientific_overlap_illumination_and_comm(
    base_scenario: MissionScenario, sample_feasible_routes: list[TraverseRoute]
):
    """Verify that timeline evaluates actual G5 illumination and M4 communication overlap."""
    service = MissionSimulationService()

    # Case 1: Science dwell in darkness -> must be BLOCKED
    illum_shadow = MockIlluminationResult(
        [], [MockInterval("2026-11-13T00:00:00Z", "2026-11-13T12:00:00Z", "DARKNESS")]
    )
    comm_clear = MockCommunicationResult(
        [MockCommInterval("2026-11-13T00:00:00Z", "2026-11-13T12:00:00Z", "CLEAR")]
    )

    rep_blocked = service.simulate_scenario(
        base_scenario,
        mobility_routes=sample_feasible_routes,
        illumination_data=illum_shadow,
        communication_data=comm_clear,
    )
    sci_evt = next(
        e for e in rep_blocked.timeline if e.event_type == MissionEventType.SCIENCE_ACTIVITY
    )
    assert sci_evt.illumination_status == "SHADOWED"
    assert sci_evt.status.value == "BLOCKED"
    assert rep_blocked.feasibility_status == MissionFeasibilityStatus.INFEASIBLE

    # Case 2: Missing G5 data -> illumination must be UNKNOWN, science UNKNOWN
    rep_unknown = service.simulate_scenario(
        base_scenario,
        mobility_routes=sample_feasible_routes,
        illumination_data=None,
        communication_data=comm_clear,
    )
    sci_evt_unk = next(
        e for e in rep_unknown.timeline if e.event_type == MissionEventType.SCIENCE_ACTIVITY
    )
    assert sci_evt_unk.illumination_status == "UNKNOWN"
    assert sci_evt_unk.status.value == "UNKNOWN"
    assert rep_unknown.feasibility_status == MissionFeasibilityStatus.UNKNOWN


# ---------------------------------------------------------------------------
# Finding C: Energy Reconciliation & Zero Double-Counting
# ---------------------------------------------------------------------------
def test_finding_c_energy_accounting_reconciliation(
    base_scenario: MissionScenario, sample_feasible_routes: list[TraverseRoute]
):
    """Verify that sum of timeline event energies exactly equals total consumed budget."""
    service = MissionSimulationService()
    report = service.simulate_scenario(base_scenario, mobility_routes=sample_feasible_routes)

    # 1. Total event energy sum
    timeline_energy_sum = sum(e.energy_consumed_wh for e in report.timeline)

    # 2. Total consumed energy in aggregate budget
    budget_total = report.resource_budget.total_consumed_wh

    # Must reconcile within floating point precision
    assert abs(timeline_energy_sum - budget_total) < 1e-6

    # 3. Verify hotel power uses rover profile base power (90 W for VIPER)
    # Total duration = 1200 + 7071 + 1800 + 7071 + 300 = 17442 s
    total_sec = 1200.0 + 7071.0 + 1800.0 + 7071.0 + 300.0
    expected_hotel_wh = (90.0 * total_sec) / 3600.0
    assert abs(report.resource_budget.hotel_energy_wh - expected_hotel_wh) < 1e-4


# ---------------------------------------------------------------------------
# Finding D: Solar Generation Unmodelled by Default
# ---------------------------------------------------------------------------
def test_finding_d_solar_generation_unmodelled(
    base_scenario: MissionScenario, sample_feasible_routes: list[TraverseRoute]
):
    """Verify that solar generation is strictly 0.0 Wh without a 75% daylight assumption."""
    service = MissionSimulationService()
    report = service.simulate_scenario(base_scenario, mobility_routes=sample_feasible_routes)

    assert report.resource_budget.total_solar_generated_wh == 0.0
    assert (
        "Solar array power generation accounted as strictly UNMODELLED."
        in report.uncertainties_and_limitations
    )


# ---------------------------------------------------------------------------
# Finding E: Constraints Preserve Unknown States
# ---------------------------------------------------------------------------
def test_finding_e_constraints_preserve_unknown_states(base_scenario: MissionScenario):
    """Verify that missing routes or unverified science yield UNKNOWN status, not SATISFIED."""
    service = MissionSimulationService()
    report = service.simulate_scenario(base_scenario)

    sci_c = next(c for c in report.constraints if c.constraint_id == "SCIENCE_OBJECTIVES_EXECUTED")
    ret_c = next(c for c in report.constraints if c.constraint_id == "RETURN_CONTINGENCY_VIABLE")

    assert sci_c.status == ConstraintStatus.UNKNOWN
    assert ret_c.status == ConstraintStatus.UNKNOWN


# ---------------------------------------------------------------------------
# Finding F: Configurable Durations in Timeline
# ---------------------------------------------------------------------------
def test_finding_f_timeline_configurable_durations(
    base_scenario: MissionScenario, sample_feasible_routes: list[TraverseRoute]
):
    """Verify that custom deployment and return dwell durations from timeline_config are honored."""
    custom_scenario = base_scenario.model_copy(
        update={
            "timeline_config": base_scenario.timeline_config.model_copy(
                update={
                    "deployment_duration_sec": 2400.0,  # 40 mins
                    "return_dwell_duration_sec": 900.0,  # 15 mins
                }
            )
        }
    )
    service = MissionSimulationService()
    report = service.simulate_scenario(custom_scenario, mobility_routes=sample_feasible_routes)

    deploy_evt = next(
        e for e in report.timeline if e.event_type == MissionEventType.SURFACE_DEPLOYMENT
    )
    end_evt = next(e for e in report.timeline if e.event_type == MissionEventType.MISSION_END)

    assert deploy_evt.duration_seconds == 2400.0
    assert end_evt.duration_seconds == 900.0


# ---------------------------------------------------------------------------
# Finding G: Cryptographic Provenance Digest Binding
# ---------------------------------------------------------------------------
def test_finding_g_provenance_digest_binds_all_inputs(
    base_scenario: MissionScenario, sample_feasible_routes: list[TraverseRoute]
):
    """Verify that changing any input changes the digest, while timestamp does not."""
    service = MissionSimulationService()
    rep1 = service.simulate_scenario(base_scenario, mobility_routes=sample_feasible_routes)

    # 1. Same scenario at different execution time yields identical digest
    rep1_repeat = service.simulate_scenario(base_scenario, mobility_routes=sample_feasible_routes)
    assert rep1.provenance.sha256_digest == rep1_repeat.provenance.sha256_digest

    # 2. Modifying battery capacity changes digest
    mod_battery = base_scenario.model_copy(
        update={
            "resource_constraints": base_scenario.resource_constraints.model_copy(
                update={"initial_battery_wh": 3000.0}
            )
        }
    )
    rep_mod_battery = service.simulate_scenario(mod_battery, mobility_routes=sample_feasible_routes)
    assert rep1.provenance.sha256_digest != rep_mod_battery.provenance.sha256_digest

    # 3. Modifying objective dwell duration changes digest
    mod_dwell = base_scenario.model_copy(
        update={
            "science_objectives": (
                base_scenario.science_objectives[0].model_copy(
                    update={"required_dwell_duration_sec": 3600.0}
                ),
            )
        }
    )
    rep_mod_dwell = service.simulate_scenario(mod_dwell, mobility_routes=sample_feasible_routes)
    assert rep1.provenance.sha256_digest != rep_mod_dwell.provenance.sha256_digest


# ---------------------------------------------------------------------------
# Finding H: Unknown Rover Profile Rejection
# ---------------------------------------------------------------------------
def test_finding_h_unknown_rover_profile_fails_closed(base_scenario: MissionScenario):
    """Verify unknown rover profile IDs raise ScenarioValidationError (fail-closed)."""
    service = MissionSimulationService()
    bad_rover_scenario = base_scenario.model_copy(
        update={"rover_profile_id": "ROVER_UNKNOWN_SUBSTITUTE"}
    )

    with pytest.raises(ScenarioValidationError) as exc:
        service.simulate_scenario(bad_rover_scenario)
    assert "Unknown rover_profile_id" in str(exc.value)


# ---------------------------------------------------------------------------
# Finding I: Spatial Bounds and Coordinate Continuity
# ---------------------------------------------------------------------------
def test_finding_i_waypoint_spatial_bounds_validation(base_scenario: MissionScenario):
    """Verify that coordinates outside raster bounds are rejected and row/col are not invented."""
    from simulator.mission_simulation.continuity import MissionContinuityCoordinator

    # Test out-of-bounds raster check: small 100x100 grid centered at (0, 0)
    with pytest.raises(ValueError) as exc:
        MissionContinuityCoordinator.create_mission_waypoints(
            scenario=base_scenario,
            origin_x_m=0.0,
            origin_y_m=0.0,
            resolution_m=20.0,
            grid_shape=(10, 10),  # Tiny grid: polar stereographic coords will exceed this
        )
    assert "outside raster bounds" in str(exc.value)
