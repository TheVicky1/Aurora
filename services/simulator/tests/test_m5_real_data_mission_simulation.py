"""Real-data full-mission simulation test suite for Project Aurora Phase V8 (Gate M5).

Empirically validates end-to-end mission timeline synthesis, multi-leg mobility routing,
unified energy budgeting (hotel loads, dissipative mechanical drive, science payloads),
strict 4-state constraint checking, multi-scenario comparisons, and sensitivity analysis
on NASA LROC NAC Shackleton Ridge DTM (3.5 m/px).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio

from simulator.acquisition import real_data_tests_enabled
from simulator.assessment.contracts import (
    AssessmentOutcome,
    AssessmentProvenance,
    AssessmentUncertaintyState,
    CandidateAssessmentResult,
    G7HandoffBundle,
)
from simulator.geodesy import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
    inverse_polar_stereographic,
)
from simulator.mission_simulation import (
    ConstraintStatus,
    LunarSurfaceCoordinate,
    MissionFeasibilityStatus,
    MissionScenario,
    MissionSimulationService,
    ResourceConstraintConfiguration,
    ScenarioCategory,
    ScenarioProvenance,
    ScienceObjective,
    SelectedCandidateReference,
    SolarGenerationConfig,
    SolarGenerationModelType,
    TimelineConfiguration,
)
from simulator.mobility.contracts.models import RouteWaypoint
from simulator.mobility.models.rover_profile import (
    STANDARD_POLAR_ROVER,
    VIPER_CLASS_ROVER,
)
from simulator.mobility.service import SurfaceMobilityService

_SHACKLETON_TIF = (
    Path(__file__).resolve().parents[3] / "data/raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF"
)


@pytest.fixture(scope="module")
def require_shackleton_dtm() -> Path:
    """Ensure real-data tests are enabled and Shackleton Ridge DTM is staged."""
    enabled, reason = real_data_tests_enabled()
    if not enabled:
        pytest.skip(f"Real-data tests disabled: {reason}")
    if not _SHACKLETON_TIF.exists() or _SHACKLETON_TIF.stat().st_size == 0:
        pytest.skip(f"Staged NASA DTM not found at {_SHACKLETON_TIF}.")
    return _SHACKLETON_TIF


@pytest.fixture(scope="module")
def shackleton_summit_patch(
    require_shackleton_dtm: Path,
) -> tuple[np.ndarray, float, float, float]:
    """Extract an 80x80 patch of genuine lunar regolith from Shackleton Ridge summit.

    Returns:
        patch: 80x80 float64 numpy array of true elevations (meters).
        res_m: Ground sampling distance (3.5 m/pixel).
        origin_x: Projected X coordinate of top-left pixel.
        origin_y: Projected Y coordinate of top-left pixel.
    """
    with rasterio.open(require_shackleton_dtm) as src:
        window = rasterio.windows.Window(350, 150, 80, 80)
        patch = np.array(src.read(1, window=window), dtype=np.float64)
        transform = rasterio.windows.transform(window, src.transform)
        origin_x = float(transform.c)
        origin_y = float(transform.f)

    return patch, 3.5, origin_x, origin_y


# ---------------------------------------------------------------------------
# 1. Baseline Full-Mission Simulation on Real Terrain
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_dtm_mission_simulation_baseline(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Simulate complete 72-hour lunar surface sortie across genuine Shackleton topography."""
    patch, res_m, origin_x, origin_y = shackleton_summit_patch
    mobility_svc = SurfaceMobilityService()
    obs = mobility_svc.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER, apply_dilation=False)
    clear = ~np.array(obs.mask, dtype=bool)

    # Locate two clear points in the summit corridor
    landing_r, landing_c = 25, 25
    while not clear[landing_r, landing_c] and landing_r < 75:
        landing_r += 1

    target_r, target_c = landing_r + 10, landing_c + 10
    while not clear[target_r, target_c] and target_r < 75:
        target_r += 1

    landing_x = origin_x + landing_c * res_m
    landing_y = origin_y - landing_r * res_m
    lat_land, lon_land = inverse_polar_stereographic(
        landing_x, landing_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    target_x = origin_x + target_c * res_m
    target_y = origin_y - target_r * res_m
    lat_sci, lon_sci = inverse_polar_stereographic(
        target_x, target_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    scenario = MissionScenario(
        scenario_id="SCENARIO_SHACKLETON_BASE_01",
        scenario_name="Shackleton Ridge Autonomous Traverse Baseline",
        scenario_category=ScenarioCategory.BASELINE,
        rover_profile_id="ROVER_POLAR_STD_V1",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_SHACKLETON_RIDGE_A",
            candidate_name="Shackleton Summit Peak A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=lat_land,
                longitude_deg=lon_land,
                elevation_m=float(patch[landing_r, landing_c]),
            ),
            g6_assessment_fingerprint="FINGERPRINT_G6_SHACKLETON_PEAK_A_REAL",
        ),
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_01_VOLATILES_PROSPECTING",
                name="Cold-Trap Volatiles Trench Station",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=lat_sci,
                    longitude_deg=lon_sci,
                    elevation_m=float(patch[target_r, target_c]),
                ),
                required_dwell_duration_sec=1800.0,  # 30 mins
                priority=1,
                require_illumination=False,
                require_communication=False,
                payload_power_w=30.0,
            ),
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=1600.0,
            min_safe_battery_soc=0.20,
            max_travel_distance_m=10000.0,
            max_mission_duration_hours=72.0,
            require_return_contingency=True,
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T00:00:00Z",
            max_duration_hours=72.0,
            activity_time_step_sec=60.0,
            deployment_duration_sec=1800.0,
            return_dwell_duration_sec=900.0,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            author="Aurora Mission Architect",
            created_at_utc="2026-11-13T00:00:00Z",
        ),
    )

    m5_svc = MissionSimulationService()
    report = m5_svc.simulate_scenario(
        scenario=scenario,
        elevation_grid=patch,
        resolution_m=res_m,
        origin_x_m=origin_x,
        origin_y_m=origin_y,
        terrain_dataset_id="NAC_DTM_SHACKRDGE02",
    )

    # 1. Feasibility & Timeline Verification
    assert report.feasibility_status == MissionFeasibilityStatus.FEASIBLE
    assert any("All 6 mission constraints satisfied" in r for r in report.feasibility_reasons)
    assert len(report.timeline) >= 6

    # 2. Mechanistic Energy Budgeting Verification
    budget = report.resource_budget
    assert budget.initial_battery_wh == 1600.0
    assert budget.final_battery_wh < 1600.0
    assert budget.final_soc > 0.85
    assert budget.is_battery_reserve_compliant is True
    assert budget.return_contingency_viable is True
    assert budget.hotel_energy_wh > 50.0  # Continuous hotel draw
    assert budget.science_energy_wh == pytest.approx(15.0, abs=1e-2)  # 30W * 0.5h = 15 Wh
    assert budget.locomotion_energy_wh > 0.0

    # 3. Strict 4-State Constraint Checking
    assert len(report.constraints) == 6
    for c in report.constraints:
        assert c.status == ConstraintStatus.SATISFIED

    # 4. Provenance
    assert report.provenance.terrain_dataset_id == "NAC_DTM_SHACKRDGE02"
    assert report.provenance.g6_candidate_id == "CANDIDATE_SHACKLETON_RIDGE_A"
    assert report.provenance.g7_rover_profile_id == "ROVER_POLAR_STD_V1"
    assert len(report.provenance.sha256_digest) == 64


# ---------------------------------------------------------------------------
# 2. Energy Deficit & Constraint Violation Detection
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_dtm_energy_deficit_and_violation(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Verify that inadequate battery capacity strictly triggers INFEASIBLE and violations."""
    patch, res_m, origin_x, origin_y = shackleton_summit_patch
    mobility_svc = SurfaceMobilityService()
    obs = mobility_svc.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER, apply_dilation=False)
    clear = ~np.array(obs.mask, dtype=bool)

    landing_r, landing_c = 25, 25
    while not clear[landing_r, landing_c] and landing_r < 75:
        landing_r += 1

    target_r, target_c = landing_r + 10, landing_c + 10
    while not clear[target_r, target_c] and target_r < 75:
        target_r += 1

    landing_x = origin_x + landing_c * res_m
    landing_y = origin_y - landing_r * res_m
    lat_land, lon_land = inverse_polar_stereographic(
        landing_x, landing_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    target_x = origin_x + target_c * res_m
    target_y = origin_y - target_r * res_m
    lat_sci, lon_sci = inverse_polar_stereographic(
        target_x, target_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    # Inadequate battery: 80 Wh, but hotel + science alone require > 100 Wh
    scenario_constrained = MissionScenario(
        scenario_id="SCENARIO_BATTERY_DEFICIT",
        scenario_name="Shackleton Inadequate Battery Mission",
        scenario_category=ScenarioCategory.CONSTRAINED_MISSION,
        rover_profile_id="ROVER_POLAR_STD_V1",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_SHACKLETON_RIDGE_A",
            candidate_name="Shackleton Summit Peak A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=lat_land,
                longitude_deg=lon_land,
                elevation_m=float(patch[landing_r, landing_c]),
            ),
            g6_assessment_fingerprint="FINGERPRINT_G6_REAL",
        ),
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_01_DEFICIT",
                name="Deep Core Drill Station",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=lat_sci,
                    longitude_deg=lon_sci,
                    elevation_m=float(patch[target_r, target_c]),
                ),
                required_dwell_duration_sec=3600.0,
                priority=1,
                require_illumination=False,
                require_communication=False,
                payload_power_w=60.0,
            ),
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=80.0,  # Insufficient
            min_safe_battery_soc=0.25,
            max_travel_distance_m=10000.0,
            max_mission_duration_hours=72.0,
            require_return_contingency=True,
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T00:00:00Z",
            max_duration_hours=72.0,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            author="Aurora Safety Officer",
            created_at_utc="2026-11-13T00:00:00Z",
        ),
    )

    m5_svc = MissionSimulationService()
    report = m5_svc.simulate_scenario(
        scenario=scenario_constrained,
        elevation_grid=patch,
        resolution_m=res_m,
        origin_x_m=origin_x,
        origin_y_m=origin_y,
        terrain_dataset_id="NAC_DTM_SHACKRDGE02",
    )

    # Strictly fail closed on violated energy constraints
    assert report.feasibility_status == MissionFeasibilityStatus.INFEASIBLE
    assert any("VIOLATION: Minimum Safe Battery Reserve" in r for r in report.feasibility_reasons)

    batt_constraint = next(
        c for c in report.constraints if c.name == "Minimum Safe Battery Reserve"
    )
    assert batt_constraint.status == ConstraintStatus.VIOLATED


# ---------------------------------------------------------------------------
# 3. Multi-Scenario Comparison Matrix
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_dtm_multi_scenario_comparison(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Compare baseline against alternative rover and alternative duration on real terrain."""
    patch, res_m, origin_x, origin_y = shackleton_summit_patch
    mobility_svc = SurfaceMobilityService()
    obs = mobility_svc.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER, apply_dilation=False)
    clear = ~np.array(obs.mask, dtype=bool)

    landing_r, landing_c = 25, 25
    while not clear[landing_r, landing_c] and landing_r < 75:
        landing_r += 1

    target_r, target_c = landing_r + 10, landing_c + 10
    while not clear[target_r, target_c] and target_r < 75:
        target_r += 1

    landing_x = origin_x + landing_c * res_m
    landing_y = origin_y - landing_r * res_m
    lat_land, lon_land = inverse_polar_stereographic(
        landing_x, landing_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    target_x = origin_x + target_c * res_m
    target_y = origin_y - target_r * res_m
    lat_sci, lon_sci = inverse_polar_stereographic(
        target_x, target_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    wp_start = RouteWaypoint(waypoint_id="WP_START", label="Start", row=landing_r, col=landing_c)
    wp_goal = RouteWaypoint(waypoint_id="WP_GOAL", label="Goal", row=target_r, col=target_c)
    trav = mobility_svc.assess_traversability(patch, res_m, STANDARD_POLAR_ROVER)
    r1 = mobility_svc.plan_traverse(wp_start, wp_goal, trav, obs, STANDARD_POLAR_ROVER, patch)
    r2 = mobility_svc.plan_traverse(wp_goal, wp_start, trav, obs, STANDARD_POLAR_ROVER, patch)

    base_scenario = MissionScenario(
        scenario_id="SCENARIO_BASE",
        scenario_name="Standard Rover Baseline",
        scenario_category=ScenarioCategory.BASELINE,
        rover_profile_id="ROVER_POLAR_STD_V1",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_SHACKLETON_RIDGE_A",
            candidate_name="Shackleton Summit Peak A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=lat_land,
                longitude_deg=lon_land,
                elevation_m=float(patch[landing_r, landing_c]),
            ),
            g6_assessment_fingerprint="FINGERPRINT_G6_REAL",
        ),
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_01_BASE",
                name="Surface Exploration Station",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=lat_sci,
                    longitude_deg=lon_sci,
                    elevation_m=float(patch[target_r, target_c]),
                ),
                required_dwell_duration_sec=1800.0,
                priority=1,
                require_illumination=False,
                require_communication=False,
                payload_power_w=30.0,
            ),
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=1600.0,
            min_safe_battery_soc=0.20,
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T00:00:00Z",
            max_duration_hours=72.0,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            author="Aurora Ops",
            created_at_utc="2026-11-13T00:00:00Z",
        ),
    )

    alt_rover = base_scenario.model_copy(
        update={
            "scenario_id": "SCENARIO_ALT_VIPER",
            "scenario_name": "VIPER-Class Heavy Rover Alternative",
            "scenario_category": ScenarioCategory.ALTERNATIVE_ROVER,
            "rover_profile_id": "ROVER_VIPER_CLASS_V1",
        }
    )

    alt_extended = base_scenario.model_copy(
        update={
            "scenario_id": "SCENARIO_ALT_EXTENDED",
            "scenario_name": "Extended Dwell Alternative",
            "scenario_category": ScenarioCategory.EXTENDED_DURATION,
            "science_objectives": (
                ScienceObjective(
                    objective_id="OBJ_01_EXT",
                    name="Extended 4-Hour Science Dwell",
                    target_location=LunarSurfaceCoordinate(
                        latitude_deg=lat_sci,
                        longitude_deg=lon_sci,
                        elevation_m=float(patch[target_r, target_c]),
                    ),
                    required_dwell_duration_sec=14400.0,  # 4 hours
                    priority=1,
                    require_illumination=False,
                    require_communication=False,
                    payload_power_w=30.0,
                ),
            ),
        }
    )

    m5_svc = MissionSimulationService()
    comparison = m5_svc.compare_scenarios(
        baseline_scenario=base_scenario,
        alternative_scenarios=[alt_rover, alt_extended],
        baseline_routes=[r1, r2],
        alternative_routes=[[r1, r2], [r1, r2]],
    )

    assert comparison.baseline_scenario_id == "SCENARIO_BASE"
    assert len(comparison.scenarios) == 3
    assert comparison.comparison_matrix["baseline_scenario_id"] == "SCENARIO_BASE"
    assert "SCENARIO_ALT_VIPER" in comparison.comparison_matrix["comparisons"]


# ---------------------------------------------------------------------------
# 4. Parameter Sensitivity & Operational Boundary Analysis
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_dtm_sensitivity_analysis(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Analyze operational parameter sensitivity across battery floors and science dwells."""
    patch, res_m, origin_x, origin_y = shackleton_summit_patch
    mobility_svc = SurfaceMobilityService()
    obs = mobility_svc.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER, apply_dilation=False)
    clear = ~np.array(obs.mask, dtype=bool)

    landing_r, landing_c = 25, 25
    while not clear[landing_r, landing_c] and landing_r < 75:
        landing_r += 1

    target_r, target_c = landing_r + 10, landing_c + 10
    while not clear[target_r, target_c] and target_r < 75:
        target_r += 1

    landing_x = origin_x + landing_c * res_m
    landing_y = origin_y - landing_r * res_m
    lat_land, lon_land = inverse_polar_stereographic(
        landing_x, landing_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    target_x = origin_x + target_c * res_m
    target_y = origin_y - target_r * res_m
    lat_sci, lon_sci = inverse_polar_stereographic(
        target_x, target_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    wp_land = RouteWaypoint(
        waypoint_id="WP_LANDING",
        label="Landing Site",
        row=int(landing_r),
        col=int(landing_c),
        dwell_time_sec=0.0,
        is_mandatory=True,
    )
    wp_sci = RouteWaypoint(
        waypoint_id="WP_SCI_SENS",
        label="Science Target",
        row=int(target_r),
        col=int(target_c),
        dwell_time_sec=1800.0,
        is_mandatory=True,
    )
    wp_return = RouteWaypoint(
        waypoint_id="WP_RETURN",
        label="Return to Lander",
        row=int(landing_r),
        col=int(landing_c),
        dwell_time_sec=0.0,
        is_mandatory=True,
    )
    plan = mobility_svc.plan_mission(
        mission_id="PLAN_SENSITIVITY",
        waypoints=[wp_land, wp_sci, wp_return],
        elevation_grid=patch,
        resolution_m=res_m,
        rover=STANDARD_POLAR_ROVER,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )
    routes = [leg.route for leg in plan.mission_schedule.legs if leg.route is not None]

    scenario = MissionScenario(
        scenario_id="SCENARIO_SENSITIVITY",
        scenario_name="Shackleton Sensitivity Test",
        scenario_category=ScenarioCategory.BASELINE,
        rover_profile_id="ROVER_POLAR_STD_V1",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_SHACKLETON_RIDGE_A",
            candidate_name="Shackleton Summit Peak A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=lat_land,
                longitude_deg=lon_land,
                elevation_m=float(patch[landing_r, landing_c]),
            ),
            g6_assessment_fingerprint="FINGERPRINT_G6_REAL",
        ),
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_01_SENS",
                name="Sensitivity Sampling Station",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=lat_sci,
                    longitude_deg=lon_sci,
                    elevation_m=float(patch[target_r, target_c]),
                ),
                required_dwell_duration_sec=1800.0,
                priority=1,
                require_illumination=False,
                require_communication=False,
                payload_power_w=30.0,
            ),
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=1600.0,
            min_safe_battery_soc=0.20,
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T00:00:00Z",
            max_duration_hours=72.0,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            author="Aurora Scientist",
            created_at_utc="2026-11-13T00:00:00Z",
        ),
    )

    m5_svc = MissionSimulationService()
    sens = m5_svc.run_sensitivity_analysis(scenario, mobility_routes=routes)

    assert sens.scenario_id == "SCENARIO_SENSITIVITY"
    assert len(sens.tested_parameters) == 2
    soc_param = next(
        p for p in sens.tested_parameters if p.parameter_name == "min_safe_battery_soc"
    )
    dwell_param = next(
        p for p in sens.tested_parameters if p.parameter_name == "science_dwell_duration_scale"
    )

    assert soc_param.feasible_range is not None
    assert dwell_param.feasible_range is not None
    assert "Sensitivity analysis completed" in sens.feasibility_boundary_summary


# ---------------------------------------------------------------------------
# 5. G6 Handoff -> G7 Mobility -> M5 Mission Simulation Traceability
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_g6_to_g7_to_m5_traceability(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Validate full chain from G6 candidate qualification to G7 mobility to M5 simulation."""
    patch, res_m, origin_x, origin_y = shackleton_summit_patch
    mobility_svc = SurfaceMobilityService()
    obs = mobility_svc.detect_obstacles(patch, res_m, VIPER_CLASS_ROVER, apply_dilation=False)
    clear = ~np.array(obs.mask, dtype=bool)

    landing_r, landing_c = 25, 25
    while not clear[landing_r, landing_c] and landing_r < 75:
        landing_r += 1

    target_r, target_c = landing_r + 15, landing_c + 15
    while not clear[target_r, target_c] and target_r < 75:
        target_r += 1

    landing_x = origin_x + landing_c * res_m
    landing_y = origin_y + landing_r * res_m  # G6 metadata convention
    lat_land, lon_land = inverse_polar_stereographic(
        landing_x, origin_y - landing_r * res_m, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    target_x = origin_x + target_c * res_m
    target_y = origin_y - target_r * res_m
    lat_sci, lon_sci = inverse_polar_stereographic(
        target_x, target_y, CANONICAL_SOUTH_POLE_STERE_SPEC
    )

    candidate_id = "CANDIDATE_SHACKLETON_RIDGE_SUMMIT_A"
    candidate_provenance = AssessmentProvenance(
        candidate_id=candidate_id,
        candidate_version=1,
        mission_profile_id="CREWED_POLAR_SORTIE_V1",
        mission_profile_version=1,
        terrain_dataset_id="LROC_NAC_SHACKLETON_3.5M",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREO",
        evaluation_timestamp_utc="2026-11-14T19:00:00Z",
    )
    assessment = CandidateAssessmentResult(
        candidate_id=candidate_id,
        candidate_name="Shackleton Ridge Summit A",
        profile_id="PROFILE_A",
        profile_name="Polar Crest Profile",
        outcome=AssessmentOutcome.SUITABLE,
        suitability_score=88.5,
        is_evaluable=True,
        hard_constraints_passed=True,
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        uncertainty_state=AssessmentUncertaintyState.UNMODELLED,
        explanation_summary="High-confidence summit landing location on Shackleton Ridge.",
        provenance=candidate_provenance,
    )
    g6_handoff = G7HandoffBundle(
        mission_profile_id="CREWED_POLAR_SORTIE_V1",
        mission_profile_name="Crewed Polar Exploration Sortie",
        profile_version="1.0.0",
        candidate_assessments=(assessment,),
        ranked_candidate_ids=(candidate_id,),
        candidate_fingerprints={candidate_id: "sha256_mock_candidate_fingerprint_001"},
        candidate_versions={candidate_id: {"scientific_version": 1, "record_version": 1}},
        total_evaluated=1,
        evaluable_count=1,
        ineligible_count=0,
        handoff_timestamp_utc="2026-11-14T19:00:00Z",
        provenance=candidate_provenance,
        metadata={
            "candidate_coordinates": {
                candidate_id: {
                    "x_m": landing_x,
                    "y_m": landing_y,
                }
            }
        },
    )

    sci_wp = RouteWaypoint(
        waypoint_id="WP_SCI_VOLATILES",
        label="Volatiles Trench",
        row=int(target_r),
        col=int(target_c),
        dwell_time_sec=1800.0,
        is_mandatory=True,
    )

    plan = mobility_svc.plan_from_g6_handoff(
        g6_handoff=g6_handoff,
        candidate_id=candidate_id,
        science_targets=[sci_wp],
        elevation_grid=patch,
        resolution_m=res_m,
        rover=VIPER_CLASS_ROVER,
        terrain_dataset_id="NAC_DTM_SHACKRDGE02",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREO",
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
        solar_flux_w_m2=200.0,
        initial_soc=1.0,
    )

    routes = [leg.route for leg in plan.mission_schedule.legs if leg.route is not None]
    assert len(routes) == 2
    assert plan.provenance.candidate_fingerprint == "sha256_mock_candidate_fingerprint_001"

    scenario = MissionScenario(
        scenario_id="SCENARIO_TRACEABILITY",
        scenario_name="Full Traceability G6->G7->M5",
        scenario_category=ScenarioCategory.BASELINE,
        rover_profile_id="ROVER_VIPER_CLASS_V1",
        landing_site=SelectedCandidateReference(
            candidate_id=candidate_id,
            candidate_name="Shackleton Summit Peak A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=lat_land,
                longitude_deg=lon_land,
                elevation_m=float(patch[landing_r, landing_c]),
            ),
            g6_assessment_fingerprint=plan.provenance.candidate_fingerprint,
        ),
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_01_TRACE",
                name="Volatiles Station",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=lat_sci,
                    longitude_deg=lon_sci,
                    elevation_m=float(patch[target_r, target_c]),
                ),
                required_dwell_duration_sec=1800.0,
                priority=1,
                require_illumination=False,
                require_communication=False,
                payload_power_w=30.0,
            ),
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=1600.0,
            min_safe_battery_soc=0.20,
            max_travel_distance_m=10000.0,
            max_mission_duration_hours=72.0,
            require_return_contingency=True,
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T00:00:00Z",
            max_duration_hours=72.0,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            author="Aurora Ops",
            created_at_utc="2026-11-13T00:00:00Z",
        ),
    )

    m5_svc = MissionSimulationService()
    report = m5_svc.simulate_scenario(
        scenario=scenario,
        mobility_routes=routes,
        elevation_grid=patch,
        resolution_m=res_m,
        origin_x_m=origin_x,
        origin_y_m=origin_y,
        terrain_dataset_id="NAC_DTM_SHACKRDGE02",
    )

    assert report.feasibility_status == MissionFeasibilityStatus.FEASIBLE
    assert (
        report.scenario.landing_site.g6_assessment_fingerprint
        == "sha256_mock_candidate_fingerprint_001"
    )
    assert report.provenance.g6_candidate_id == candidate_id
    assert report.provenance.g7_rover_profile_id == "ROVER_VIPER_CLASS_V1"
