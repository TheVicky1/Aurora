"""Unified surface mobility service orchestrating traversability, pathfinding, and scheduling."""

from __future__ import annotations

import datetime
import hashlib
import json
from collections.abc import Sequence

import numpy as np

from simulator.assessment.contracts import G7HandoffBundle
from simulator.mobility.contracts.models import (
    MobilityPlanResult,
    MobilityProvenance,
    ObstacleMaskResult,
    PathfindingAlgorithm,
    RouteFeasibilityStatus,
    RouteWaypoint,
    RoverProfile,
    TraversabilityGridResult,
    TraverseRoute,
    UnknownTerrainPolicy,
)
from simulator.mobility.models.rover_profile import (
    STANDARD_POLAR_ROVER,
    compute_rover_profile_hash,
)
from simulator.mobility.obstacles.obstacle_detector import ObstacleDetector
from simulator.mobility.pathfinding.astar import AStarPlanner
from simulator.mobility.scheduling.mission_scheduler import MissionScheduler
from simulator.mobility.terrain.traversability_engine import TraversabilityEngine


class SurfaceMobilityService:
    """High-level facade providing end-to-end lunar surface mobility and mission planning."""

    def __init__(
        self,
        traversability_engine: TraversabilityEngine | None = None,
        obstacle_detector: ObstacleDetector | None = None,
        planner: AStarPlanner | None = None,
        scheduler: MissionScheduler | None = None,
    ) -> None:
        self._traversability_engine = traversability_engine or TraversabilityEngine()
        self._obstacle_detector = obstacle_detector or ObstacleDetector()
        self._planner = planner or AStarPlanner()
        self._scheduler = scheduler or MissionScheduler(planner=self._planner)

    def assess_traversability(
        self,
        elevation_grid: np.ndarray,
        resolution_m: float,
        rover: RoverProfile = STANDARD_POLAR_ROVER,
        unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
    ) -> TraversabilityGridResult:
        """Evaluate full-grid slope, roughness, and cost multiplier raster."""
        return self._traversability_engine.evaluate(
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            rover=rover,
            unknown_policy=unknown_policy,
        )

    def detect_obstacles(
        self,
        elevation_grid: np.ndarray,
        resolution_m: float,
        rover: RoverProfile = STANDARD_POLAR_ROVER,
        unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
        apply_dilation: bool = False,
        psr_mask: np.ndarray | None = None,
    ) -> ObstacleMaskResult:
        """Detect and classify obstacle hazards across elevation raster."""
        return self._obstacle_detector.detect(
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            rover=rover,
            unknown_policy=unknown_policy,
            apply_dilation=apply_dilation,
            psr_mask=psr_mask,
        )

    def plan_traverse(
        self,
        start_wp: RouteWaypoint,
        goal_wp: RouteWaypoint,
        traversability: TraversabilityGridResult,
        obstacle_mask: ObstacleMaskResult,
        rover: RoverProfile = STANDARD_POLAR_ROVER,
        elevation_grid: np.ndarray | None = None,
        algorithm: PathfindingAlgorithm = PathfindingAlgorithm.ASTAR_8CONNECTED,
        max_search_seconds: float = 5.0,
        solar_flux_w_m2: float = 0.0,
    ) -> TraverseRoute:
        """Plan optimal surface route between two waypoints."""
        return self._planner.plan_route(
            start_wp=start_wp,
            goal_wp=goal_wp,
            traversability=traversability,
            obstacle_mask=obstacle_mask,
            rover=rover,
            elevation_grid=elevation_grid,
            algorithm=algorithm,
            max_search_seconds=max_search_seconds,
            solar_flux_w_m2=solar_flux_w_m2,
        )

    def plan_mission(
        self,
        mission_id: str,
        waypoints: Sequence[RouteWaypoint],
        elevation_grid: np.ndarray,
        resolution_m: float,
        rover: RoverProfile = STANDARD_POLAR_ROVER,
        terrain_dataset_id: str = "DEM_LOLA_SOUTH_POLE_20M",
        terrain_crs: str = "IAU_LUNAR_SOUTH_POLE_STEREO",
        unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
        apply_dilation: bool = False,
        psr_mask: np.ndarray | None = None,
        solar_flux_w_m2: float = 0.0,
        initial_soc: float = 1.0,
        candidate_id: str | None = None,
        g6_handoff_fingerprint: str | None = None,
        max_leg_search_sec: float = 5.0,
    ) -> MobilityPlanResult:
        """Synthesize complete multi-waypoint mission plan with primary and alternative routes."""
        # 1. Traversability and obstacles
        traversability = self.assess_traversability(
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            rover=rover,
            unknown_policy=unknown_policy,
        )
        obstacle_mask = self.detect_obstacles(
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            rover=rover,
            unknown_policy=unknown_policy,
            apply_dilation=apply_dilation,
            psr_mask=psr_mask,
        )

        # 2. Schedule primary mission
        mission_schedule = self._scheduler.schedule_mission(
            mission_id=mission_id,
            waypoints=list(waypoints),
            traversability=traversability,
            obstacle_mask=obstacle_mask,
            rover=rover,
            elevation_grid=elevation_grid,
            initial_soc=initial_soc,
            solar_flux_w_m2=solar_flux_w_m2,
            algorithm=PathfindingAlgorithm.ASTAR_8CONNECTED,
            max_leg_search_sec=max_leg_search_sec,
        )

        # Primary route is the direct path from departure to final destination
        start_wp = waypoints[0]
        final_wp = waypoints[-1]

        primary_route = self._planner.plan_route(
            start_wp=start_wp,
            goal_wp=final_wp,
            traversability=traversability,
            obstacle_mask=obstacle_mask,
            rover=rover,
            elevation_grid=elevation_grid,
            algorithm=PathfindingAlgorithm.ASTAR_8CONNECTED,
            max_search_seconds=max_leg_search_sec,
            route_id=f"{mission_id}_PRIMARY",
            solar_flux_w_m2=solar_flux_w_m2,
        )

        # 3. Generate alternative route (Slope-Minimized)
        alt_slope_route = self._planner.plan_route(
            start_wp=start_wp,
            goal_wp=final_wp,
            traversability=traversability,
            obstacle_mask=obstacle_mask,
            rover=rover,
            elevation_grid=elevation_grid,
            algorithm=PathfindingAlgorithm.ASTAR_SLOPE_MINIMIZED,
            max_search_seconds=max_leg_search_sec,
            route_id=f"{mission_id}_ALT_SLOPE_MINIMIZED",
            solar_flux_w_m2=solar_flux_w_m2,
        )

        alternative_routes: list[TraverseRoute] = []
        if alt_slope_route.feasibility_status == RouteFeasibilityStatus.FEASIBLE:
            alternative_routes.append(alt_slope_route)

        # 4. Deterministic Provenance
        rover_hash = compute_rover_profile_hash(rover)
        timestamp_utc = datetime.datetime.now(datetime.UTC).isoformat()

        digest_payload = {
            "mission_id": mission_id,
            "candidate_id": candidate_id,
            "terrain_dataset_id": terrain_dataset_id,
            "terrain_crs": terrain_crs,
            "rover_profile_hash": rover_hash,
            "g6_handoff_fingerprint": g6_handoff_fingerprint,
            "primary_distance_m": primary_route.total_distance_m,
            "primary_duration_s": primary_route.total_duration_sec,
            "primary_energy_wh": primary_route.total_energy_consumed_wh,
            "mission_schedule_feasible": mission_schedule.schedule_feasible,
        }
        digest_bytes = json.dumps(digest_payload, sort_keys=True).encode("utf-8")
        sha256_digest = hashlib.sha256(digest_bytes).hexdigest()

        provenance = MobilityProvenance(
            terrain_dataset_id=terrain_dataset_id,
            terrain_crs=terrain_crs,
            rover_profile_id=rover.profile_id,
            rover_profile_hash=rover_hash,
            g6_handoff_fingerprint=g6_handoff_fingerprint,
            algorithm_version="1.0.0",
            computation_timestamp_utc=timestamp_utc,
            sha256_digest=sha256_digest,
        )

        return MobilityPlanResult(
            plan_id=f"PLAN_{mission_id}",
            candidate_id=candidate_id,
            rover_profile=rover,
            traversability_grid=traversability,
            obstacle_mask=obstacle_mask,
            primary_route=primary_route,
            alternative_routes=tuple(alternative_routes),
            mission_schedule=mission_schedule,
            provenance=provenance,
        )

    def plan_from_g6_handoff(
        self,
        g6_handoff: G7HandoffBundle,
        candidate_id: str,
        science_targets: Sequence[RouteWaypoint],
        elevation_grid: np.ndarray,
        resolution_m: float,
        rover: RoverProfile = STANDARD_POLAR_ROVER,
        terrain_dataset_id: str = "DEM_LOLA_SOUTH_POLE_20M",
        terrain_crs: str = "IAU_LUNAR_SOUTH_POLE_STEREO",
        solar_flux_w_m2: float = 0.0,
        initial_soc: float = 1.0,
    ) -> MobilityPlanResult:
        """Create mobility exploration plan originating at a G6 selected landing candidate."""
        # Locate candidate in handoff bundle
        matching_assessment = next(
            (c for c in g6_handoff.candidate_assessments if c.candidate_id == candidate_id),
            None,
        )
        if matching_assessment is None:
            raise ValueError(
                f"Candidate '{candidate_id}' not found in G7 handoff bundle assessments."
            )

        if not matching_assessment.is_evaluable or not matching_assessment.hard_constraints_passed:
            raise ValueError(
                f"Candidate '{candidate_id}' was rejected or failed constraints in G6 assessment."
            )

        # Center of elevation grid is the landing site
        height, width = elevation_grid.shape
        landing_r = height // 2
        landing_c = width // 2

        lander_wp = RouteWaypoint(
            waypoint_id=f"WP_LANDER_{candidate_id}",
            label=f"Landing Site {candidate_id}",
            row=landing_r,
            col=landing_c,
            x_m=float(landing_c) * resolution_m,
            y_m=float(landing_r) * resolution_m,
            elevation_m=float(elevation_grid[landing_r, landing_c]),
            dwell_time_sec=3600.0,  # 1 hour initial checkout dwell
            scientific_value=1.0,
            is_mandatory=True,
        )

        # Sequence: Lander -> Target 1 -> Target 2 -> ... -> Target N -> Return to Lander
        full_waypoints: list[RouteWaypoint] = [lander_wp]
        full_waypoints.extend(science_targets)

        # Add return to lander leg
        return_wp = RouteWaypoint(
            waypoint_id=f"WP_RETURN_{candidate_id}",
            label=f"Return to Landing Site {candidate_id}",
            row=landing_r,
            col=landing_c,
            x_m=float(landing_c) * resolution_m,
            y_m=float(landing_r) * resolution_m,
            elevation_m=float(elevation_grid[landing_r, landing_c]),
            dwell_time_sec=0.0,
            scientific_value=0.2,
            is_mandatory=True,
        )
        full_waypoints.append(return_wp)

        candidate_fingerprint = g6_handoff.candidate_fingerprints.get(candidate_id)

        return self.plan_mission(
            mission_id=f"MISSION_G6_{candidate_id}",
            waypoints=full_waypoints,
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            rover=rover,
            terrain_dataset_id=terrain_dataset_id,
            terrain_crs=terrain_crs,
            solar_flux_w_m2=solar_flux_w_m2,
            initial_soc=initial_soc,
            candidate_id=candidate_id,
            g6_handoff_fingerprint=candidate_fingerprint,
        )
