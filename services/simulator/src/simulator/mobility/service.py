"""Unified surface mobility service orchestrating traversability, pathfinding, and scheduling."""

from __future__ import annotations

import datetime
import hashlib
import json
from collections.abc import Sequence

import numpy as np

from simulator.assessment.contracts import G7HandoffBundle
from simulator.geodesy.polar_stereographic import forward_polar_stereographic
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
from simulator.mobility.terrain.roughness_analyzer import calculate_roughness_grid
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
        grid_origin_x_m: float = 0.0,
        grid_origin_y_m: float = 0.0,
        unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
        apply_dilation: bool = False,
        psr_mask: np.ndarray | None = None,
        solar_flux_w_m2: float = 0.0,
        initial_soc: float = 1.0,
        candidate_id: str | None = None,
        candidate_fingerprint: str | None = None,
        candidate_version_info: dict[str, int] | None = None,
        g6_handoff_fingerprint: str | None = None,
        max_leg_search_sec: float = 5.0,
        computation_timestamp_utc: str | None = None,
    ) -> MobilityPlanResult:
        """Synthesize complete multi-waypoint mission plan with primary and alternative routes."""
        if resolution_m <= 0.0:
            raise ValueError(f"resolution_m must be strictly positive, got {resolution_m}")
        if len(waypoints) < 2:
            raise ValueError(f"Mission requires at least 2 waypoints, got {len(waypoints)}")

        height, width = elevation_grid.shape
        for wp in waypoints:
            if wp.row < 0 or wp.row >= height or wp.col < 0 or wp.col >= width:
                raise ValueError(
                    f"Waypoint '{wp.waypoint_id}' ({wp.row}, {wp.col}) outside "
                    f"raster bounds ({height}, {width})"
                )

        # 1. Traversability, obstacles, and roughness raster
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
        roughness_grid = calculate_roughness_grid(
            elevation_grid=elevation_grid,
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
            roughness_grid=roughness_grid,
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
            roughness_grid=roughness_grid,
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
            roughness_grid=roughness_grid,
        )

        alternative_routes: list[TraverseRoute] = []
        if alt_slope_route.feasibility_status == RouteFeasibilityStatus.FEASIBLE:
            alternative_routes.append(alt_slope_route)

        # 4. Deterministic Provenance (independent of execution wall-clock time)
        rover_hash = compute_rover_profile_hash(rover)
        timestamp_utc = computation_timestamp_utc or datetime.datetime.now(datetime.UTC).isoformat()

        serialized_waypoints = [
            (
                w.waypoint_id,
                w.row,
                w.col,
                round(w.dwell_time_sec, 3),
                round(w.scientific_value, 3),
            )
            for w in waypoints
        ]

        # Compute content hash of physical input rasters
        elevation_hasher = hashlib.sha256()
        elevation_hasher.update(elevation_grid.dtype.str.encode("ascii"))
        elevation_hasher.update(np.ascontiguousarray(elevation_grid).tobytes())
        elevation_data_hash = elevation_hasher.hexdigest()
        psr_data_hash = (
            hashlib.sha256(
                psr_mask.dtype.str.encode("ascii") + np.ascontiguousarray(psr_mask).tobytes()
            ).hexdigest()
            if psr_mask is not None
            else None
        )

        digest_payload = {
            "mission_id": mission_id,
            "candidate_id": candidate_id,
            "candidate_fingerprint": candidate_fingerprint,
            "candidate_version_info": candidate_version_info,
            "terrain_dataset_id": terrain_dataset_id,
            "terrain_crs": terrain_crs,
            "elevation_data_hash": elevation_data_hash,
            "grid_shape": list(elevation_grid.shape),
            "grid_origin": [round(grid_origin_x_m, 3), round(grid_origin_y_m, 3)],
            "resolution_m": round(resolution_m, 6),
            "rover_profile_hash": rover_hash,
            "g6_handoff_fingerprint": g6_handoff_fingerprint,
            "unknown_policy": unknown_policy.value,
            "apply_dilation": apply_dilation,
            "has_psr_mask": psr_mask is not None,
            "psr_data_hash": psr_data_hash,
            "solar_flux_w_m2": round(solar_flux_w_m2, 3),
            "initial_soc": round(initial_soc, 4),
            "max_leg_search_sec": round(max_leg_search_sec, 2),
            "waypoints": serialized_waypoints,
            "primary_status": primary_route.feasibility_status.value,
            "primary_distance_m": round(primary_route.total_distance_m, 3),
            "primary_duration_s": round(primary_route.total_duration_sec, 3),
            "primary_energy_wh": round(primary_route.total_energy_consumed_wh, 3),
            "mission_schedule_feasible": mission_schedule.schedule_feasible,
            "algorithm_version": "AURORA-G7-MOBILITY-V1.0.0",
            "energy_model_version": "SIMPLIFIED_MECHANISTIC_V1.0",
        }
        digest_bytes = json.dumps(digest_payload, sort_keys=True).encode("utf-8")
        sha256_digest = hashlib.sha256(digest_bytes).hexdigest()

        provenance = MobilityProvenance(
            terrain_dataset_id=terrain_dataset_id,
            terrain_crs=terrain_crs,
            rover_profile_id=rover.profile_id,
            rover_profile_hash=rover_hash,
            g6_handoff_fingerprint=g6_handoff_fingerprint,
            candidate_fingerprint=candidate_fingerprint,
            candidate_version_info=candidate_version_info,
            unknown_policy=unknown_policy.value,
            resolution_m=resolution_m,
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
        grid_origin_x_m: float = 0.0,
        grid_origin_y_m: float = 0.0,
        candidate_x_m: float | None = None,
        candidate_y_m: float | None = None,
        candidate_lat_deg: float | None = None,
        candidate_lon_deg: float | None = None,
        solar_flux_w_m2: float = 0.0,
        initial_soc: float = 1.0,
        unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
        apply_dilation: bool = False,
        psr_mask: np.ndarray | None = None,
        max_leg_search_sec: float = 5.0,
        computation_timestamp_utc: str | None = None,
    ) -> MobilityPlanResult:
        """Create mobility exploration plan originating at a G6 selected landing candidate."""
        if resolution_m <= 0.0:
            raise ValueError(f"resolution_m must be strictly positive, got {resolution_m}")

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

        # Validate CRS compatibility
        if g6_handoff.provenance.terrain_crs != terrain_crs:
            raise ValueError(
                f"CRS mismatch: G6 handoff CRS '{g6_handoff.provenance.terrain_crs}' "
                f"does not match mobility terrain CRS '{terrain_crs}'."
            )

        height, width = elevation_grid.shape

        # Resolve candidate landing coordinates in projected space
        calc_x_m: float | None = candidate_x_m
        calc_y_m: float | None = candidate_y_m

        if calc_x_m is None or calc_y_m is None:
            lat = candidate_lat_deg
            lon = candidate_lon_deg
            if lat is None or lon is None:
                coord_meta = g6_handoff.metadata.get("candidate_coordinates", {}).get(
                    candidate_id, {}
                )
                if coord_meta:
                    calc_x_m = coord_meta.get("x_m")
                    calc_y_m = coord_meta.get("y_m")
                    if calc_x_m is None or calc_y_m is None:
                        lat_val = coord_meta.get("latitude_deg")
                        lat = (
                            lat_val
                            if lat_val is not None
                            else coord_meta.get("center_latitude_deg")
                        )
                        lon_val = coord_meta.get("longitude_deg")
                        lon = (
                            lon_val
                            if lon_val is not None
                            else coord_meta.get("center_longitude_deg")
                        )

            if (calc_x_m is None or calc_y_m is None) and lat is not None and lon is not None:
                calc_x_m, calc_y_m = forward_polar_stereographic(
                    latitude_deg=float(lat),
                    longitude_deg=float(lon),
                )

        if calc_x_m is None or calc_y_m is None:
            raise ValueError(
                f"Candidate '{candidate_id}' spatial coordinates are missing from G6 handoff "
                "bundle and parameters. "
                "Deriving landing cell by assuming raster center is prohibited."
            )

        landing_c = int(round((calc_x_m - grid_origin_x_m) / resolution_m))
        landing_r = int(round((calc_y_m - grid_origin_y_m) / resolution_m))

        # Validate landing cell within raster bounds
        if not (0 <= landing_r < height and 0 <= landing_c < width):
            raise ValueError(
                f"Landing coordinates ({calc_x_m:.1f}, {calc_y_m:.1f}) mapped to cell "
                f"({landing_r}, {landing_c}) which is outside raster bounds ({height}, {width})."
            )

        lander_wp = RouteWaypoint(
            waypoint_id=f"WP_LANDER_{candidate_id}",
            label=f"Landing Site {candidate_id}",
            row=landing_r,
            col=landing_c,
            x_m=float(calc_x_m),
            y_m=float(calc_y_m),
            elevation_m=float(elevation_grid[landing_r, landing_c]),
            dwell_time_sec=3600.0,  # 1 hour initial checkout dwell
            scientific_value=1.0,
            is_mandatory=True,
        )

        # Sequence: Lander -> Science Targets -> Return to Lander
        full_waypoints: list[RouteWaypoint] = [lander_wp]
        full_waypoints.extend(science_targets)

        return_wp = RouteWaypoint(
            waypoint_id=f"WP_RETURN_{candidate_id}",
            label=f"Return to Landing Site {candidate_id}",
            row=landing_r,
            col=landing_c,
            x_m=float(calc_x_m),
            y_m=float(calc_y_m),
            elevation_m=float(elevation_grid[landing_r, landing_c]),
            dwell_time_sec=0.0,
            scientific_value=0.2,
            is_mandatory=True,
        )
        full_waypoints.append(return_wp)

        candidate_fingerprint = g6_handoff.candidate_fingerprints.get(candidate_id)
        candidate_versions = g6_handoff.candidate_versions.get(candidate_id)
        handoff_fingerprint = candidate_fingerprint or g6_handoff.provenance.sha256_digest

        return self.plan_mission(
            mission_id=f"MISSION_G6_{candidate_id}",
            waypoints=full_waypoints,
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            rover=rover,
            terrain_dataset_id=terrain_dataset_id,
            terrain_crs=terrain_crs,
            grid_origin_x_m=grid_origin_x_m,
            grid_origin_y_m=grid_origin_y_m,
            unknown_policy=unknown_policy,
            apply_dilation=apply_dilation,
            psr_mask=psr_mask,
            solar_flux_w_m2=solar_flux_w_m2,
            initial_soc=initial_soc,
            candidate_id=candidate_id,
            candidate_fingerprint=candidate_fingerprint,
            candidate_version_info=candidate_versions,
            g6_handoff_fingerprint=handoff_fingerprint,
            max_leg_search_sec=max_leg_search_sec,
            computation_timestamp_utc=computation_timestamp_utc,
        )
