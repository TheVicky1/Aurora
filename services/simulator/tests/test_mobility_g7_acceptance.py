"""Acceptance test suite for Project Aurora Gate G7: Surface Mobility & Traverse Planning.

Verifies terrain traversability, slope/roughness calculations, obstacle exclusion,
strict diagonal corner-cutting prevention, replaceable energy budgeting, multi-waypoint
scheduling, G6 handoff ingestion, cryptographic provenance, and sub-second performance.
"""

from __future__ import annotations

import math
import time

import numpy as np
import pytest

from simulator.assessment.contracts import (
    AssessmentOutcome,
    AssessmentProvenance,
    CandidateAssessmentResult,
    FootprintIlluminationStatistics,
    FootprintTerrainStatistics,
    G7HandoffBundle,
)
from simulator.mobility.contracts.models import (
    ObstacleMaskResult,
    ObstacleType,
    PathfindingAlgorithm,
    RouteFeasibilityStatus,
    RoverProfile,
    TraversabilityStatus,
    UnknownTerrainPolicy,
)
from simulator.mobility.energy.simplified_energy_model import SimplifiedEnergyModel
from simulator.mobility.models.rover_profile import (
    LIGHT_SCOUT_ROVER,
    STANDARD_POLAR_ROVER,
    VIPER_CLASS_ROVER,
    compute_rover_profile_hash,
)
from simulator.mobility.models.waypoint import (
    create_waypoint,
)
from simulator.mobility.obstacles.obstacle_detector import ObstacleDetector
from simulator.mobility.pathfinding.astar import AStarPlanner
from simulator.mobility.scheduling.mission_scheduler import MissionScheduler
from simulator.mobility.scheduling.waypoint_planner import (
    order_waypoints_nearest_neighbor,
    validate_waypoints,
)
from simulator.mobility.service import SurfaceMobilityService
from simulator.mobility.terrain.coverage_analyzer import analyze_coverage
from simulator.mobility.terrain.roughness_analyzer import calculate_roughness_grid
from simulator.mobility.terrain.slope_analyzer import (
    calculate_directional_slope_deg,
    calculate_slope_grid,
)
from simulator.mobility.terrain.traversability_engine import TraversabilityEngine


# ---------------------------------------------------------------------------
# 1. Rover Profile Contracts & Presets
# ---------------------------------------------------------------------------
def test_rover_profile_validation_and_presets() -> None:
    """Verify standard rover presets and strict parameter validation."""
    assert STANDARD_POLAR_ROVER.max_incline_deg == 15.0
    assert STANDARD_POLAR_ROVER.mass_kg == 250.0
    assert VIPER_CLASS_ROVER.mass_kg == 450.0
    assert LIGHT_SCOUT_ROVER.nominal_speed_mps == 0.10

    # Deterministic hash is repeatable
    hash1 = compute_rover_profile_hash(STANDARD_POLAR_ROVER)
    hash2 = compute_rover_profile_hash(STANDARD_POLAR_ROVER)
    assert hash1 == hash2
    assert len(hash1) == 64

    # Validation: caution_incline_deg cannot exceed max_incline_deg
    with pytest.raises(ValueError, match="caution_incline_deg"):
        RoverProfile(
            profile_id="INVALID_ROVER",
            name="Invalid",
            max_incline_deg=10.0,
            caution_incline_deg=12.0,
        )

    # Validation: min_speed_mps cannot exceed nominal_speed_mps
    with pytest.raises(ValueError, match="min_speed_mps"):
        RoverProfile(
            profile_id="INVALID_SPEED",
            name="Invalid Speed",
            nominal_speed_mps=0.05,
            min_speed_mps=0.10,
        )


# ---------------------------------------------------------------------------
# 2. Slope and Roughness Analyzer Accuracy
# ---------------------------------------------------------------------------
def test_slope_analyzer_mathematical_ramp() -> None:
    """Verify slope calculation on a planar tilted ramp with known mathematical slope."""
    # Create 20x20 grid tilted by exactly 10.0 degrees along X
    res = 20.0  # meters per pixel
    target_slope_deg = 10.0
    dz_per_meter = math.tan(math.radians(target_slope_deg))

    x_coords = np.arange(20) * res
    elev = np.tile(x_coords * dz_per_meter, (20, 1))

    slope_grid = calculate_slope_grid(elev, resolution_m=res)
    # Interior cells (away from boundary gradient edges)
    interior_slopes = slope_grid[2:-2, 2:-2]
    np.testing.assert_allclose(interior_slopes, target_slope_deg, atol=0.05)

    # Test directional slope
    uphill = calculate_directional_slope_deg(z1=0.0, z2=10.0, horizontal_distance_m=100.0)
    assert uphill > 0.0
    downhill = calculate_directional_slope_deg(z1=10.0, z2=0.0, horizontal_distance_m=100.0)
    assert downhill < 0.0
    assert abs(uphill - (-downhill)) < 1e-6


def test_roughness_analyzer_flat_vs_bumpy() -> None:
    """Verify local RMS roughness calculation for flat and undulating terrain."""
    flat = np.ones((10, 10), dtype=float) * 100.0
    flat_rough = calculate_roughness_grid(flat, window_size=3)
    np.testing.assert_allclose(flat_rough, 0.0, atol=1e-5)

    # Add single bump
    bumpy = np.copy(flat)
    bumpy[5, 5] = 105.0  # 5 meter boulder
    bumpy_rough = calculate_roughness_grid(bumpy, window_size=3)
    assert bumpy_rough[5, 5] > 1.0


def test_coverage_and_nodata_detection() -> None:
    """Verify NoData and missing terrain cell accounting."""
    grid = np.ones((10, 10), dtype=float) * 50.0
    grid[0, 0] = np.nan
    grid[0, 1] = -99999.0

    valid_mask, valid_count, missing_count, ratio = analyze_coverage(grid)
    assert valid_count == 98
    assert missing_count == 2
    assert ratio == 0.98
    assert not valid_mask[0, 0]
    assert not valid_mask[0, 1]


# ---------------------------------------------------------------------------
# 3. Traversability Engine & Cost Multipliers
# ---------------------------------------------------------------------------
def test_traversability_engine_flat_terrain() -> None:
    """Verify traversability evaluation on clear flat terrain."""
    engine = TraversabilityEngine()
    elev = np.zeros((15, 15), dtype=float)
    result = engine.evaluate(elev, resolution_m=20.0, rover=STANDARD_POLAR_ROVER)

    assert result.width == 15
    assert result.height == 15
    assert result.traversable_cell_count == 225
    assert result.impassable_cell_count == 0
    assert result.traversability_ratio == 1.0
    assert result.max_slope_deg == 0.0
    assert result.mean_slope_deg == 0.0


def test_traversability_engine_slope_and_caution_zones() -> None:
    """Verify classification of slope caution and impassable zones."""
    engine = TraversabilityEngine()
    res = 10.0
    # Ramp from 0 to 20 rows with varying steepness
    elev = np.zeros((20, 20), dtype=float)
    # Make rows 10-15 very steep (> 20 deg)
    for r in range(10, 20):
        elev[r, :] = (r - 10) * 10.0

    result = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)
    assert result.impassable_cell_count > 0

    # Check status raster
    statuses = result.status_grid
    assert any(
        s in (TraversabilityStatus.IMPASSABLE_SLOPE, TraversabilityStatus.CAUTION)
        for row in statuses
        for s in row
    )


def test_traversability_engine_fail_closed_on_nodata() -> None:
    """Verify missing terrain cells are classified as UNKNOWN with high traversal cost."""
    engine = TraversabilityEngine()
    elev = np.zeros((10, 10), dtype=float)
    elev[5, 5] = np.nan
    elev[5, 6] = -10000.0

    result = engine.evaluate(
        elev,
        resolution_m=10.0,
        rover=STANDARD_POLAR_ROVER,
        unknown_policy=UnknownTerrainPolicy.FAIL_CLOSED,
    )
    assert result.unknown_cell_count >= 2
    assert result.status_grid[5][5] == TraversabilityStatus.UNKNOWN
    assert result.cost_grid[5][5] >= 1e6


# ---------------------------------------------------------------------------
# 4. Obstacle Detection & Exclusion Masks
# ---------------------------------------------------------------------------
def test_obstacle_mask_generation() -> None:
    """Verify obstacle detection including step discontinuities and cliff edges."""
    detector = ObstacleDetector()
    elev = np.zeros((15, 15), dtype=float)

    # Create 1-meter step cliff between col 7 and 8 (rover clearance is 0.25m)
    elev[:, 8:] = 2.0

    mask_res = detector.detect(elev, resolution_m=1.0, rover=STANDARD_POLAR_ROVER)
    assert mask_res.obstacle_cell_count > 0
    # Boundary between cols 7 and 8 should be flagged as STEP_DISCONTINUITY
    cliff_types = [mask_res.obstacle_types[r][7] for r in range(15)]
    assert any(t == ObstacleType.STEP_DISCONTINUITY for t in cliff_types)


def test_obstacle_mask_psr_and_dilation() -> None:
    """Verify PSR exclusion zones and morphological safety dilation."""
    detector = ObstacleDetector()
    elev = np.zeros((10, 10), dtype=float)
    psr = np.zeros((10, 10), dtype=bool)
    psr[3:7, 3:7] = True  # Permanently shadowed crater floor

    mask_res = detector.detect(
        elev,
        resolution_m=10.0,
        rover=STANDARD_POLAR_ROVER,
        psr_mask=psr,
        apply_dilation=False,
    )
    assert mask_res.obstacle_cell_count == 16
    assert mask_res.obstacle_types[4][4] == ObstacleType.PSR_RESTRICTED


# ---------------------------------------------------------------------------
# 5. Pathfinding & Strict Diagonal Corner-Cutting Prohibition
# ---------------------------------------------------------------------------
def test_astar_pathfinding_clear_terrain() -> None:
    """Verify A* finds the direct straight-line path on open flat regolith."""
    planner = AStarPlanner()
    engine = TraversabilityEngine()
    detector = ObstacleDetector()

    elev = np.zeros((20, 20), dtype=float)
    res = 10.0
    trav = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)
    mask = detector.detect(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)

    wp_start = create_waypoint("WP_START", row=2, col=2, resolution_m=res)
    wp_goal = create_waypoint("WP_GOAL", row=15, col=15, resolution_m=res)

    route = planner.plan_route(
        start_wp=wp_start,
        goal_wp=wp_goal,
        traversability=trav,
        obstacle_mask=mask,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=elev,
    )

    assert route.feasibility_status == RouteFeasibilityStatus.FEASIBLE
    assert len(route.segments) > 0
    assert route.path_coords[0] == (2, 2)
    assert route.path_coords[-1] == (15, 15)
    assert route.total_distance_m > 0.0


def test_astar_obstacle_avoidance() -> None:
    """Verify A* successfully circumnavigates an impassable wall barrier."""
    planner = AStarPlanner()
    engine = TraversabilityEngine()
    detector = ObstacleDetector()

    elev = np.zeros((25, 25), dtype=float)
    res = 5.0
    # Impassable ridge across row 12, leaving a corridor at col 20
    elev[12, :20] = 50.0  # steep cliff

    trav = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)
    mask = detector.detect(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)

    wp_start = create_waypoint("WP_START", row=5, col=10, resolution_m=res)
    wp_goal = create_waypoint("WP_GOAL", row=20, col=10, resolution_m=res)

    route = planner.plan_route(
        start_wp=wp_start,
        goal_wp=wp_goal,
        traversability=trav,
        obstacle_mask=mask,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=elev,
    )

    assert route.feasibility_status == RouteFeasibilityStatus.FEASIBLE
    # Path must detour through the open corridor (col >= 20)
    max_c = max(c for r, c in route.path_coords)
    assert max_c >= 19


def test_astar_diagonal_corner_cutting_strictly_forbidden() -> None:
    """CRITICAL TEST: Diagonal motion across obstacle corner vertices must be strictly forbidden."""
    planner = AStarPlanner()
    engine = TraversabilityEngine()

    elev = np.zeros((6, 6), dtype=float)
    res = 1.0
    trav = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)

    # Construct obstacle mask with cell (1, 2) as an obstacle
    mask_matrix = [[False] * 6 for _ in range(6)]
    mask_matrix[1][2] = True
    type_matrix = [[None] * 6 for _ in range(6)]
    type_matrix[1][2] = ObstacleType.MANUAL_EXCLUSION

    obstacle_mask = ObstacleMaskResult(
        width=6,
        height=6,
        obstacle_cell_count=1,
        total_cells=36,
        obstacle_fraction=round(1.0 / 36.0, 4),
        mask=tuple(tuple(r) for r in mask_matrix),
        obstacle_types=tuple(tuple(r) for r in type_matrix),
    )

    wp_start = create_waypoint("WP_START", row=1, col=1, resolution_m=res)
    wp_goal = create_waypoint("WP_GOAL", row=2, col=2, resolution_m=res)

    route = planner.plan_route(
        start_wp=wp_start,
        goal_wp=wp_goal,
        traversability=trav,
        obstacle_mask=obstacle_mask,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=elev,
    )

    assert route.feasibility_status == RouteFeasibilityStatus.FEASIBLE
    # Path CANNOT move directly (1, 1) -> (2, 2) because (1, 2) is blocked!
    # Instead, it must step through orthogonal open neighbor (2, 1) -> (2, 2)
    assert (1, 1) in route.path_coords
    assert (2, 2) in route.path_coords
    transitions = [
        (route.path_coords[i], route.path_coords[i + 1]) for i in range(len(route.path_coords) - 1)
    ]
    # Verify the forbidden corner-cutting transition did NOT happen
    assert ((1, 1), (2, 2)) not in transitions
    assert (2, 1) in route.path_coords


def test_astar_diagonal_touching_corners_blocks_passage() -> None:
    """CRITICAL TEST: Diagonally touching obstacle corners form an impassable barrier."""
    planner = AStarPlanner()
    engine = TraversabilityEngine()

    elev = np.zeros((4, 4), dtype=float)
    res = 1.0
    trav = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)

    # Diagonally touching obstacles at (1, 2) and (2, 1)
    # Surrounding perimeter is blocked so rover cannot go around
    mask_matrix = [
        [True, True, True, True],
        [True, False, True, True],
        [True, True, False, True],
        [True, True, True, True],
    ]
    type_matrix = [
        [ObstacleType.MANUAL_EXCLUSION if val else None for val in row] for row in mask_matrix
    ]

    obstacle_mask = ObstacleMaskResult(
        width=4,
        height=4,
        obstacle_cell_count=14,
        total_cells=16,
        obstacle_fraction=round(14.0 / 16.0, 4),
        mask=tuple(tuple(r) for r in mask_matrix),
        obstacle_types=tuple(tuple(r) for r in type_matrix),
    )

    wp_start = create_waypoint("WP_START", row=1, col=1, resolution_m=res)
    wp_goal = create_waypoint("WP_GOAL", row=2, col=2, resolution_m=res)

    route = planner.plan_route(
        start_wp=wp_start,
        goal_wp=wp_goal,
        traversability=trav,
        obstacle_mask=obstacle_mask,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=elev,
    )

    # Must be recognized as completely impassable!
    assert route.feasibility_status == RouteFeasibilityStatus.INFEASIBLE_NO_PATH


def test_astar_watchdog_timeout() -> None:
    """Verify watchdog halts pathfinding if search duration exceeds budget."""
    planner = AStarPlanner()
    engine = TraversabilityEngine()
    detector = ObstacleDetector()

    elev = np.zeros((50, 50), dtype=float)
    res = 1.0
    trav = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)
    mask = detector.detect(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)

    wp_start = create_waypoint("WP_START", row=0, col=0, resolution_m=res)
    wp_goal = create_waypoint("WP_GOAL", row=49, col=49, resolution_m=res)

    # Set watchdog to virtually zero to force timeout
    route = planner.plan_route(
        start_wp=wp_start,
        goal_wp=wp_goal,
        traversability=trav,
        obstacle_mask=mask,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=elev,
        max_search_seconds=1e-9,
    )
    assert route.feasibility_status == RouteFeasibilityStatus.INFEASIBLE_TIMEOUT


# ---------------------------------------------------------------------------
# 6. Energy Budgeting & State-of-Charge Mechanics
# ---------------------------------------------------------------------------
def test_simplified_energy_model_recharge_and_depletion() -> None:
    """Verify rover battery state of charge tracking with solar generation and discharge."""
    planner = AStarPlanner()
    engine = TraversabilityEngine()
    detector = ObstacleDetector()
    energy_model = SimplifiedEnergyModel()

    elev = np.zeros((20, 20), dtype=float)
    res = 10.0
    trav = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)
    mask = detector.detect(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)

    wp_start = create_waypoint("WP_START", row=2, col=2, resolution_m=res)
    wp_goal = create_waypoint("WP_GOAL", row=15, col=15, resolution_m=res, dwell_time_sec=1800.0)

    route = planner.plan_route(
        start_wp=wp_start,
        goal_wp=wp_goal,
        traversability=trav,
        obstacle_mask=mask,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=elev,
        solar_flux_w_m2=400.0,
    )

    # Case A: High solar flux in daylight -> viable budget
    budget_solar = energy_model.evaluate_route_energy(
        route=route,
        rover=STANDARD_POLAR_ROVER,
        initial_soc=0.80,
        solar_flux_w_m2=400.0,
        dwell_time_sec=1800.0,
    )
    assert budget_solar.is_budget_viable
    assert budget_solar.solar_energy_generated_wh > 0.0

    # Case B: Shadowed traverse with depleted battery -> battery drops below min safe SoC (20%)
    budget_dark = energy_model.evaluate_route_energy(
        route=route,
        rover=STANDARD_POLAR_ROVER,
        initial_soc=0.22,  # barely above 20%
        solar_flux_w_m2=0.0,  # in complete darkness
        dwell_time_sec=7200.0,  # 2 hour dark dwell
    )
    assert not budget_dark.is_budget_viable
    assert budget_dark.deficit_wh > 0.0
    assert budget_dark.min_soc_reached < STANDARD_POLAR_ROVER.min_safe_battery_soc


# ---------------------------------------------------------------------------
# 7. Multi-Waypoint Mission Scheduling
# ---------------------------------------------------------------------------
def test_waypoint_ordering_and_validation() -> None:
    """Verify waypoint ordering heuristic and collision validation."""
    detector = ObstacleDetector()
    elev = np.zeros((20, 20), dtype=float)
    elev[5, 5] = 50.0  # obstacle at (5, 5)
    mask = detector.detect(elev, resolution_m=1.0, rover=STANDARD_POLAR_ROVER)

    wp1 = create_waypoint("WP1", row=2, col=2)
    wp2 = create_waypoint("WP2", row=5, col=5)  # on obstacle!
    wp3 = create_waypoint("WP3", row=10, col=10)

    is_valid, errors = validate_waypoints([wp1, wp2, wp3], obstacle_mask=mask)
    assert not is_valid
    assert any("obstacle" in err.lower() for err in errors)

    # Nearest neighbor ordering
    wp_start = create_waypoint("LANDER", row=0, col=0)
    wp_far = create_waypoint("FAR", row=15, col=15)
    wp_near = create_waypoint("NEAR", row=2, col=2)
    ordered = order_waypoints_nearest_neighbor([wp_start, wp_far, wp_near], resolution_m=1.0)
    assert ordered[0].waypoint_id == "LANDER"
    assert ordered[1].waypoint_id == "NEAR"
    assert ordered[2].waypoint_id == "FAR"


def test_multi_waypoint_mission_scheduling() -> None:
    """Verify multi-leg mission schedule timeline synthesis and energy continuity."""
    scheduler = MissionScheduler()
    engine = TraversabilityEngine()
    detector = ObstacleDetector()

    elev = np.zeros((30, 30), dtype=float)
    res = 10.0
    trav = engine.evaluate(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)
    mask = detector.detect(elev, resolution_m=res, rover=STANDARD_POLAR_ROVER)

    wp0 = create_waypoint("WP_LANDER", row=2, col=2, dwell_time_sec=600.0, resolution_m=res)
    wp1 = create_waypoint("WP_SCIENCE_A", row=10, col=5, dwell_time_sec=1200.0, resolution_m=res)
    wp2 = create_waypoint("WP_SCIENCE_B", row=15, col=15, dwell_time_sec=1800.0, resolution_m=res)

    schedule = scheduler.schedule_mission(
        mission_id="MISSION_POLAR_EXPLORE_01",
        waypoints=[wp0, wp1, wp2],
        traversability=trav,
        obstacle_mask=mask,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=elev,
        initial_soc=0.90,
        solar_flux_w_m2=200.0,
    )

    assert schedule.schedule_feasible
    assert len(schedule.legs) == 2
    assert schedule.total_mission_distance_m > 0.0
    assert schedule.total_dwell_duration_sec == 3000.0  # 1200 + 1800
    assert schedule.total_mission_duration_sec > schedule.total_travel_duration_sec

    # Leg timing continuity
    leg0, leg1 = schedule.legs
    assert leg0.scheduled_departure_sec == leg1.scheduled_start_sec


# ---------------------------------------------------------------------------
# 8. Surface Mobility Service & G6 Handoff Integration
# ---------------------------------------------------------------------------
def test_surface_mobility_service_e2e() -> None:
    """Verify SurfaceMobilityService end-to-end plan generation and alternative routes."""
    service = SurfaceMobilityService()
    elev = np.zeros((30, 30), dtype=float)
    res = 10.0

    wp0 = create_waypoint("WP_DEP", row=3, col=3, resolution_m=res)
    wp1 = create_waypoint("WP_SCI", row=12, col=12, dwell_time_sec=900.0, resolution_m=res)
    wp2 = create_waypoint("WP_ARR", row=25, col=25, resolution_m=res)

    plan = service.plan_mission(
        mission_id="MISSION_E2E_001",
        waypoints=[wp0, wp1, wp2],
        elevation_grid=elev,
        resolution_m=res,
        rover=STANDARD_POLAR_ROVER,
        solar_flux_w_m2=300.0,
    )

    assert plan.primary_route.feasibility_status == RouteFeasibilityStatus.FEASIBLE
    assert plan.mission_schedule.schedule_feasible
    assert len(plan.alternative_routes) >= 1
    assert plan.alternative_routes[0].algorithm_used == PathfindingAlgorithm.ASTAR_SLOPE_MINIMIZED
    assert len(plan.provenance.sha256_digest) == 64


def test_plan_from_g6_handoff() -> None:
    """Verify seamless handoff consumption from Gate G6 candidate assessment bundle."""
    service = SurfaceMobilityService()
    res = 20.0
    elev = np.zeros((40, 40), dtype=float)

    # Construct mock G6 assessment
    terrain_stats = FootprintTerrainStatistics(
        mean_slope_deg=5.2,
        max_slope_deg=9.8,
        p95_slope_deg=8.1,
        p50_slope_deg=4.9,
        fraction_below_slope_threshold=1.0,
        mean_roughness_m=0.12,
        max_roughness_m=0.22,
        total_footprint_cells=100,
        valid_terrain_cells=100,
        missing_terrain_cells=0,
        terrain_coverage_fraction=1.0,
    )

    illum_stats = FootprintIlluminationStatistics(
        mean_illumination_fraction=0.88,
        min_illumination_fraction=0.75,
        max_continuous_darkness_seconds=3600.0,
        fraction_meeting_illum_threshold=0.90,
        persistent_shadow_cell_fraction=0.05,
        intermittent_cell_fraction=0.10,
        total_temporal_samples=100,
        valid_temporal_samples=100,
        temporal_coverage_fraction=1.0,
    )

    prov = AssessmentProvenance(
        candidate_id="SHACKLETON_RIDGE_01",
        candidate_version=1,
        mission_profile_id="CREWED_OUTPOST_PROFILE",
        mission_profile_version=1,
        terrain_dataset_id="DEM_LOLA_20M",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREO",
        evaluation_timestamp_utc="2026-11-13T00:00:00Z",
    )

    assessment = CandidateAssessmentResult(
        candidate_id="SHACKLETON_RIDGE_01",
        candidate_name="Shackleton Ridge Site A",
        profile_id="CREWED_OUTPOST_PROFILE",
        profile_name="Crewed Polar Outpost",
        outcome=AssessmentOutcome.SUITABLE,
        suitability_score=87.5,
        is_evaluable=True,
        hard_constraints_passed=True,
        terrain_statistics=terrain_stats,
        illumination_statistics=illum_stats,
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Nominal crewed site with excellent illumination.",
        provenance=prov,
    )

    handoff = G7HandoffBundle(
        mission_profile_id="CREWED_OUTPOST_PROFILE",
        mission_profile_name="Crewed Polar Outpost",
        profile_version="1.0.0",
        candidate_assessments=(assessment,),
        ranked_candidate_ids=("SHACKLETON_RIDGE_01",),
        candidate_fingerprints={"SHACKLETON_RIDGE_01": "a1b2c3d4e5f600001111222233334444"},
        candidate_versions={"SHACKLETON_RIDGE_01": {"scientific_version": 1, "record_version": 1}},
        total_evaluated=1,
        evaluable_count=1,
        ineligible_count=0,
        handoff_timestamp_utc="2026-11-13T00:00:00Z",
        provenance=prov,
    )

    science_targets = [
        create_waypoint("WP_RIDGE_CREST", row=10, col=10, dwell_time_sec=1800.0, resolution_m=res),
        create_waypoint(
            "WP_VOLATILE_TRENCH", row=30, col=30, dwell_time_sec=3600.0, resolution_m=res
        ),
    ]

    plan = service.plan_from_g6_handoff(
        g6_handoff=handoff,
        candidate_id="SHACKLETON_RIDGE_01",
        science_targets=science_targets,
        elevation_grid=elev,
        resolution_m=res,
        rover=STANDARD_POLAR_ROVER,
        solar_flux_w_m2=250.0,
    )

    assert plan.candidate_id == "SHACKLETON_RIDGE_01"
    assert plan.provenance.g6_handoff_fingerprint == "a1b2c3d4e5f600001111222233334444"
    # Should contain 3 legs: Lander -> Ridge Crest -> Volatile Trench -> Return to Lander
    assert len(plan.mission_schedule.legs) == 3


# ---------------------------------------------------------------------------
# 9. Performance Benchmark & Sub-Second Guarantee
# ---------------------------------------------------------------------------
def test_subsecond_performance_benchmark() -> None:
    """Verify Gate G7 executes traversability, obstacle mask, routing, and scheduling < 0.50s."""
    service = SurfaceMobilityService()
    # 50x50 terrain grid (2,500 cells) with crater depression and ridge
    grid_size = 50
    elev = np.zeros((grid_size, grid_size), dtype=float)

    # Synthesize central crater
    y, x = np.ogrid[:grid_size, :grid_size]
    dist_from_center = np.sqrt((x - 25) ** 2 + (y - 25) ** 2)
    elev -= np.clip(20.0 - dist_from_center * 1.5, 0.0, 20.0)

    # Synthesize ridge with a navigable pass
    elev[:30, 40:] += 15.0

    waypoints = [
        create_waypoint("WP0", row=5, col=5, dwell_time_sec=600.0),
        create_waypoint("WP1", row=15, col=15, dwell_time_sec=1200.0),
        create_waypoint("WP2", row=35, col=15, dwell_time_sec=1800.0),
        create_waypoint("WP3", row=45, col=45, dwell_time_sec=600.0),
    ]

    t_start = time.perf_counter()
    plan = service.plan_mission(
        mission_id="BENCHMARK_G7",
        waypoints=waypoints,
        elevation_grid=elev,
        resolution_m=10.0,
        rover=STANDARD_POLAR_ROVER,
        solar_flux_w_m2=350.0,
    )
    t_elapsed = time.perf_counter() - t_start

    assert plan.mission_schedule.schedule_feasible
    # Strictly enforce sub-second execution requirement
    assert t_elapsed < 0.50, f"G7 planning took {t_elapsed:.4f}s, exceeding 0.50s limit"
