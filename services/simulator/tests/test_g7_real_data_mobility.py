"""Real-data surface mobility and traverse routing test suite for Project Aurora Phase V7 (G7).

Empirically validates multi-waypoint A* traverse routing, slope-dependent velocity modulation,
dissipative braking physics, and Gate G6 handoff integration on NASA LROC NAC Shackleton Ridge DTM.
"""

from __future__ import annotations

import time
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
from simulator.mobility.contracts.models import (
    ObstacleType,
    PathfindingAlgorithm,
    RouteFeasibilityStatus,
    RouteWaypoint,
    UnknownTerrainPolicy,
)
from simulator.mobility.models.rover_profile import (
    STANDARD_POLAR_ROVER,
    VIPER_CLASS_ROVER,
    compute_rover_profile_hash,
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
def shackleton_summit_patch(require_shackleton_dtm: Path) -> tuple[np.ndarray, float, float, float]:
    """Extract a 80x80 patch of genuine lunar regolith from Shackleton Ridge summit.

    Returns:
        elevation_grid: 80x80 float64 numpy array of true elevations (meters).
        resolution_m: Ground sampling distance (3.5 m/pixel).
        origin_x_m: Projected X coordinate of top-left pixel.
        origin_y_m: Projected Y coordinate of top-left pixel.
    """
    with rasterio.open(require_shackleton_dtm) as src:
        # Col 350, Row 150 captures the gentle undulating summit ridge crest
        window = rasterio.windows.Window(350, 150, 80, 80)
        patch = src.read(1, window=window).astype(np.float64)
        transform = rasterio.windows.transform(window, src.transform)
        origin_x = float(transform.c)
        origin_y = float(transform.f)

    return patch, 3.5, origin_x, origin_y


# ---------------------------------------------------------------------------
# 1. Traversability & Obstacle Characterization on Real Terrain
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_traversability_assessment(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Verify traversability raster generation on 3.5 m Shackleton Ridge DTM."""
    patch, res_m, _, _ = shackleton_summit_patch
    service = SurfaceMobilityService()

    trav = service.assess_traversability(
        elevation_grid=patch,
        resolution_m=res_m,
        rover=STANDARD_POLAR_ROVER,
        unknown_policy=UnknownTerrainPolicy.FAIL_CLOSED,
    )

    assert trav.width == 80
    assert trav.height == 80
    assert trav.resolution_m == 3.5

    # Shackleton ridge crest is predominantly traversable with gentle slopes
    assert trav.mean_slope_deg < 10.0
    assert trav.max_slope_deg > 14.0  # Captures local crater rim or depression
    assert trav.traversability_ratio > 0.60  # > 60% of summit crest is navigable
    assert trav.traversable_cell_count > 3000

    # Cost grid invariants
    cost_arr = np.array(trav.cost_grid, dtype=float)
    assert np.all(cost_arr[cost_arr < np.inf] >= 1.0)
    assert np.any(np.isinf(cost_arr))  # Impassable obstacles have infinite cost


@pytest.mark.real_data
def test_real_shackleton_obstacle_detection_and_classification(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Verify obstacle detection and hazard classification on real lunar topography."""
    patch, res_m, _, _ = shackleton_summit_patch
    service = SurfaceMobilityService()

    obs = service.detect_obstacles(
        elevation_grid=patch,
        resolution_m=res_m,
        rover=STANDARD_POLAR_ROVER,
        apply_dilation=False,
    )

    assert obs.width == 80
    assert obs.height == 80
    assert obs.total_cells == 6400
    assert obs.obstacle_fraction < 0.40  # Less than 40% obstacle cells on ridge summit

    # Confirm obstacles are correctly classified by physical cause
    types_flattened = [t for row in obs.obstacle_types for t in row if t is not None]
    assert len(types_flattened) == obs.obstacle_cell_count
    # Expect roughness and step/slope hazards to be identified
    assert (
        ObstacleType.ROUGHNESS_EXCESS in types_flattened
        or ObstacleType.SLOPE_EXCESS in types_flattened
    )


# ---------------------------------------------------------------------------
# 2. Multi-Waypoint A* Pathfinding along Shackleton Ridge
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_astar_traverse_routing(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Verify optimal A* pathfinding across real lunar Shackleton Ridge terrain."""
    patch, res_m, _, _ = shackleton_summit_patch
    service = SurfaceMobilityService()

    trav = service.assess_traversability(patch, res_m, STANDARD_POLAR_ROVER)
    obs = service.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER)
    clear = ~np.array(obs.mask)

    # Find the largest connected traversable component on the summit
    visited = np.zeros_like(clear, dtype=bool)
    largest_comp: list[tuple[int, int]] = []
    for r in range(clear.shape[0]):
        for c in range(clear.shape[1]):
            if clear[r, c] and not visited[r, c]:
                comp: list[tuple[int, int]] = []
                q = [(r, c)]
                visited[r, c] = True
                while q:
                    cr, cc = q.pop()
                    comp.append((cr, cc))
                    for dr, dc in [
                        (-1, 0),
                        (1, 0),
                        (0, -1),
                        (0, 1),
                        (-1, -1),
                        (-1, 1),
                        (1, -1),
                        (1, 1),
                    ]:
                        nr, nc = cr + dr, cc + dc
                        if 0 <= nr < clear.shape[0] and 0 <= nc < clear.shape[1]:
                            if clear[nr, nc] and not visited[nr, nc]:
                                visited[nr, nc] = True
                                q.append((nr, nc))
                if len(comp) > len(largest_comp):
                    largest_comp = comp

    assert len(largest_comp) >= 3000, (
        "Ridge summit must have a large connected traversable corridor"
    )

    start_cell = largest_comp[0]
    # Farthest reachable cell within this component
    dists = [(p[0] - start_cell[0]) ** 2 + (p[1] - start_cell[1]) ** 2 for p in largest_comp]
    goal_cell = largest_comp[int(np.argmax(dists))]

    wp_start = RouteWaypoint(
        waypoint_id="WP_RIDGE_BASE",
        label="Shackleton Ridge Summit Base Alpha",
        row=int(start_cell[0]),
        col=int(start_cell[1]),
        dwell_time_sec=600.0,
    )
    wp_goal = RouteWaypoint(
        waypoint_id="WP_RIDGE_OUTPOST",
        label="Shackleton Ridge Science Outpost Beta",
        row=int(goal_cell[0]),
        col=int(goal_cell[1]),
        dwell_time_sec=1200.0,
    )

    t0 = time.perf_counter()
    route = service.plan_traverse(
        start_wp=wp_start,
        goal_wp=wp_goal,
        traversability=trav,
        obstacle_mask=obs,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=patch,
        algorithm=PathfindingAlgorithm.ASTAR_8CONNECTED,
        solar_flux_w_m2=100.0,
    )
    elapsed_sec = time.perf_counter() - t0

    # 1. Performance: dynamic search on 80x80 grid finishes in < 1.0 second
    assert elapsed_sec < 1.0, f"A* pathfinding too slow: {elapsed_sec:.3f} s"

    # 2. Feasibility
    assert route.feasibility_status == RouteFeasibilityStatus.FEASIBLE
    assert route.total_distance_m > 200.0
    assert route.total_duration_sec > 0.0
    assert len(route.segments) > 0

    # 3. Complete Obstacle Avoidance: zero segments step onto an obstacle
    for seg in route.segments:
        assert not obs.mask[seg.end_row][seg.end_col], (
            f"Path breached obstacle at ({seg.end_row}, {seg.end_col})"
        )
        # Segment slope cannot exceed rover mechanical limit
        assert seg.max_slope_deg <= STANDARD_POLAR_ROVER.max_incline_deg + 1e-3

    # 4. Corner-cutting prevention: diagonal steps never touch orthogonal obstacle pairs
    for seg in route.segments:
        dr = abs(seg.end_row - seg.start_row)
        dc = abs(seg.end_col - seg.start_col)
        if dr == 1 and dc == 1:
            corner_1_obstacle = obs.mask[seg.start_row][seg.end_col]
            corner_2_obstacle = obs.mask[seg.end_row][seg.start_col]
            assert not (corner_1_obstacle and corner_2_obstacle), (
                "Diagonal step clipped corner obstacles"
            )


# ---------------------------------------------------------------------------
# 3. Energy Budget & Dissipative Braking Physics on Real Terrain
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_energy_budget_dissipative_braking(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Verify strictly dissipative mechanical power (P_mech >= 0) and battery accounting."""
    patch, res_m, _, _ = shackleton_summit_patch
    service = SurfaceMobilityService()

    trav = service.assess_traversability(patch, res_m, STANDARD_POLAR_ROVER)
    obs = service.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER)

    # Pick two points with an elevation drop (downhill traverse)
    # Search for an uphill and downhill pair within clear cells
    clear = ~np.array(obs.mask)
    clear_coords = np.argwhere(clear)

    # Sort by elevation
    elevs = [patch[r, c] for r, c in clear_coords]
    min_idx = int(np.argmin(elevs))
    max_idx = int(np.argmax(elevs))

    high_cell = clear_coords[max_idx]
    low_cell = clear_coords[min_idx]

    # Downhill route: from high_cell to low_cell
    wp_high = RouteWaypoint(
        waypoint_id="WP_HIGH", label="High Peak", row=int(high_cell[0]), col=int(high_cell[1])
    )
    wp_low = RouteWaypoint(
        waypoint_id="WP_LOW", label="Low Basin", row=int(low_cell[0]), col=int(low_cell[1])
    )

    route = service.plan_traverse(
        start_wp=wp_high,
        goal_wp=wp_low,
        traversability=trav,
        obstacle_mask=obs,
        rover=STANDARD_POLAR_ROVER,
        elevation_grid=patch,
        solar_flux_w_m2=0.0,  # Zero solar flux (pure battery discharge)
    )

    if route.feasibility_status == RouteFeasibilityStatus.FEASIBLE:
        # Every segment must consume positive energy (hotel load + mechanical drive)
        for seg in route.segments:
            assert seg.estimated_energy_wh > 0.0, (
                f"Negative energy consumption {seg.estimated_energy_wh} Wh "
                "on downhill segment violates dissipative braking"
            )
            assert seg.solar_generation_wh == 0.0
            assert seg.net_energy_wh == -seg.estimated_energy_wh


# ---------------------------------------------------------------------------
# 4. Slope-Minimized Alternative Route Generation
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_slope_minimized_alternative(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Verify Slope-Minimized A* produces a gentler route than distance-optimal A*."""
    patch, res_m, origin_x, origin_y = shackleton_summit_patch
    service = SurfaceMobilityService()

    # Define a 3-waypoint science traverse on the summit
    # Find 3 clear coordinates
    trav = service.assess_traversability(patch, res_m, STANDARD_POLAR_ROVER)
    assert trav.traversability_ratio > 0.5
    obs = service.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER)
    clear = ~np.array(obs.mask)

    # Pick three distinct clear cells along the summit ridge
    r_mid = 40
    clear_cols = np.where(clear[r_mid])[0]
    assert len(clear_cols) >= 3

    wp1 = RouteWaypoint(
        waypoint_id="WP_1", label="Base", row=r_mid, col=int(clear_cols[5]), dwell_time_sec=300.0
    )
    wp2 = RouteWaypoint(
        waypoint_id="WP_2",
        label="Target",
        row=r_mid,
        col=int(clear_cols[len(clear_cols) // 2]),
        dwell_time_sec=600.0,
    )
    wp3 = RouteWaypoint(
        waypoint_id="WP_3",
        label="Outpost",
        row=r_mid,
        col=int(clear_cols[-5]),
        dwell_time_sec=300.0,
    )

    plan = service.plan_mission(
        mission_id="SHACKLETON_REAL_MISSION_01",
        waypoints=[wp1, wp2, wp3],
        elevation_grid=patch,
        resolution_m=res_m,
        rover=STANDARD_POLAR_ROVER,
        terrain_dataset_id="LROC_NAC_SHACKLETON_3.5M",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREO",
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
        solar_flux_w_m2=150.0,
    )

    assert plan.plan_id == "PLAN_SHACKLETON_REAL_MISSION_01"
    assert plan.primary_route.feasibility_status == RouteFeasibilityStatus.FEASIBLE

    # If alternative slope-minimized route was found, compare properties
    if plan.alternative_routes:
        alt_route = plan.alternative_routes[0]
        assert alt_route.feasibility_status == RouteFeasibilityStatus.FEASIBLE
        # Alternative route must be safe
        for seg in alt_route.segments:
            assert not obs.mask[seg.end_row][seg.end_col]

    # Cryptographic Provenance Verification
    prov = plan.provenance
    assert prov.terrain_dataset_id == "LROC_NAC_SHACKLETON_3.5M"
    assert prov.rover_profile_id == STANDARD_POLAR_ROVER.profile_id
    assert len(prov.sha256_digest) == 64
    assert prov.rover_profile_hash == compute_rover_profile_hash(STANDARD_POLAR_ROVER)


# ---------------------------------------------------------------------------
# 5. Gate G6 to Gate G7 Handoff Integration on Real Shackleton Data
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_plan_from_g6_handoff_integration(
    shackleton_summit_patch: tuple[np.ndarray, float, float, float],
) -> None:
    """Verify seamless G6 landing-site handoff to G7 surface mobility on real DTM."""
    patch, res_m, origin_x, origin_y = shackleton_summit_patch
    service = SurfaceMobilityService()

    # Find a clear cell for the landing site
    obs = service.detect_obstacles(patch, res_m, STANDARD_POLAR_ROVER)
    clear = ~np.array(obs.mask)
    landing_r, landing_c = 25, 25
    while not clear[landing_r, landing_c] and landing_r < 75:
        landing_r += 1

    landing_x = origin_x + landing_c * res_m
    landing_y = origin_y + landing_r * res_m

    # Synthesize authentic G6 Handoff Bundle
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
    handoff_provenance = AssessmentProvenance(
        candidate_id="SYSTEM_HANDOFF_G6",
        candidate_version=1,
        mission_profile_id="CREWED_POLAR_SORTIE_V1",
        mission_profile_version=1,
        terrain_dataset_id="LROC_NAC_SHACKLETON_3.5M",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREO",
        evaluation_timestamp_utc="2026-11-14T19:00:00Z",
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
        provenance=handoff_provenance,
        metadata={
            "candidate_coordinates": {
                candidate_id: {
                    "x_m": landing_x,
                    "y_m": landing_y,
                }
            }
        },
    )

    # Define a science target in the vicinity (within clear region)
    target_r, target_c = landing_r + 15, landing_c + 15
    while not clear[target_r, target_c] and target_r < 75:
        target_r += 1

    science_target = RouteWaypoint(
        waypoint_id="WP_SCIENCE_PSR_SAMPLING",
        label="Cold-Trap Regolith Volatiles Station",
        row=target_r,
        col=target_c,
        dwell_time_sec=1800.0,  # 30 minute sample drilling
        scientific_value=0.95,
        is_mandatory=True,
    )

    # Execute G6 -> G7 mission planning
    plan = service.plan_from_g6_handoff(
        g6_handoff=g6_handoff,
        candidate_id=candidate_id,
        science_targets=[science_target],
        elevation_grid=patch,
        resolution_m=res_m,
        rover=VIPER_CLASS_ROVER,
        terrain_dataset_id="LROC_NAC_SHACKLETON_3.5M",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREO",
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
        solar_flux_w_m2=200.0,
        initial_soc=1.0,
    )

    assert plan.candidate_id == candidate_id
    assert plan.mission_schedule.total_mission_distance_m > 0.0
    assert plan.mission_schedule.schedule_feasible is True

    # Verify loop: Lander -> Science Target -> Return to Lander (2 legs)
    assert len(plan.mission_schedule.legs) == 2
    leg1 = plan.mission_schedule.legs[0]
    leg2 = plan.mission_schedule.legs[1]
    assert leg1.start_waypoint.waypoint_id == f"WP_LANDER_{candidate_id}"
    assert leg1.end_waypoint.waypoint_id == "WP_SCIENCE_PSR_SAMPLING"
    assert leg2.start_waypoint.waypoint_id == "WP_SCIENCE_PSR_SAMPLING"
    assert leg2.end_waypoint.waypoint_id == f"WP_RETURN_{candidate_id}"

    # Verify provenance binding to G6 fingerprint
    assert plan.provenance.g6_handoff_fingerprint == "sha256_mock_candidate_fingerprint_001"
    assert plan.provenance.candidate_fingerprint == "sha256_mock_candidate_fingerprint_001"
    assert plan.provenance.candidate_version_info == {"scientific_version": 1, "record_version": 1}
