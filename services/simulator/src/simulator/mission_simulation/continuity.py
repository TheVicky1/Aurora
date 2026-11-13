"""Landing-site-to-rover mission continuity and dependency orchestration.

Ensures the selected G6 candidate serves as the immutable origin (WP0) for the G7
surface mobility plan, maps science objectives to waypoints, and orchestrates
upstream scientific inputs without duplicating underlying calculation engines.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from simulator.geodesy.polar_stereographic import forward_polar_stereographic
from simulator.mission_simulation.contracts import (
    MissionScenario,
)
from simulator.mobility.contracts.models import (
    PathfindingAlgorithm,
    RouteFeasibilityStatus,
    RouteWaypoint,
    RoverProfile,
    TraverseRoute,
)


def haversine_lunar_distance_m(
    lat1_deg: float, lon1_deg: float, lat2_deg: float, lon2_deg: float, r_moon_m: float = 1737400.0
) -> float:
    """Calculate great-circle spherical distance between two lunar coordinates in meters."""
    phi1 = math.radians(lat1_deg)
    phi2 = math.radians(lat2_deg)
    dphi = math.radians(lat2_deg - lat1_deg)
    dlambda = math.radians(lon2_deg - lon1_deg)

    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r_moon_m * c


class MissionContinuityCoordinator:
    """Connects landing candidate selection to surface mobility and upstream services."""

    @classmethod
    def create_mission_waypoints(
        cls,
        scenario: MissionScenario,
        origin_x_m: float | None = None,
        origin_y_m: float | None = None,
        resolution_m: float | None = None,
        grid_shape: tuple[int, int] | None = None,
    ) -> tuple[RouteWaypoint, ...]:
        """Synthesize sequence of waypoints starting and ending at landing site.

        Maps coordinates to spatial polar stereographic projection. If raster grid
        parameters are provided, verifies that coordinates lie within raster bounds.
        Does not invent arbitrary row/col indices from loop iteration counts.
        """
        waypoints: list[RouteWaypoint] = []

        # WP0: Immutable landing site origin
        origin = scenario.landing_site.coordinates
        x0_m, y0_m = forward_polar_stereographic(origin.latitude_deg, origin.longitude_deg)

        # Derive raster coordinates only if empirical grid parameters are supplied
        row0, col0 = 0, 0
        if origin_x_m is not None and origin_y_m is not None and resolution_m and resolution_m > 0:
            col0 = int(round((x0_m - origin_x_m) / resolution_m))
            row0 = int(round((origin_y_m - y0_m) / resolution_m))
            if grid_shape is not None:
                h, w = grid_shape
                if not (0 <= row0 < h and 0 <= col0 < w):
                    raise ValueError(
                        f"Landing site origin WP0 ({row0}, {col0}) lies outside "
                        f"raster bounds ({h}, {w})."
                    )

        deploy_dur = scenario.timeline_config.deployment_duration_sec
        wp0 = RouteWaypoint(
            waypoint_id="WP_ORIGIN_LANDER",
            label=f"Touchdown Site ({scenario.landing_site.candidate_name})",
            row=row0,
            col=col0,
            x_m=float(x0_m),
            y_m=float(y0_m),
            elevation_m=origin.elevation_m or 0.0,
            dwell_time_sec=deploy_dur,
            scientific_value=1.0,
            is_mandatory=True,
        )
        waypoints.append(wp0)

        # Objective waypoints
        for idx, obj in enumerate(scenario.science_objectives, start=1):
            target = obj.target_location
            x_m, y_m = forward_polar_stereographic(target.latitude_deg, target.longitude_deg)

            row_k, col_k = 0, 0
            if (
                origin_x_m is not None
                and origin_y_m is not None
                and resolution_m
                and resolution_m > 0
            ):
                col_k = int(round((x_m - origin_x_m) / resolution_m))
                row_k = int(round((origin_y_m - y_m) / resolution_m))
                if grid_shape is not None:
                    h, w = grid_shape
                    if not (0 <= row_k < h and 0 <= col_k < w):
                        raise ValueError(
                            f"Science objective '{obj.objective_id}' at ({row_k}, {col_k}) "
                            f"lies outside raster bounds ({h}, {w})."
                        )

            wp = RouteWaypoint(
                waypoint_id=f"WP_{idx:02d}_{obj.objective_id}",
                label=obj.name,
                row=row_k,
                col=col_k,
                x_m=float(x_m),
                y_m=float(y_m),
                elevation_m=target.elevation_m or 0.0,
                dwell_time_sec=obj.required_dwell_duration_sec,
                scientific_value=1.0 if obj.priority == 1 else 0.7,
                is_mandatory=obj.priority == 1,
            )
            waypoints.append(wp)

        # Return waypoint (if return contingency required)
        if scenario.resource_constraints.require_return_contingency:
            return_dwell = scenario.timeline_config.return_dwell_duration_sec
            wp_return = RouteWaypoint(
                waypoint_id="WP_RETURN_LANDER",
                label="Return to Lander Base Station",
                row=row0,
                col=col0,
                x_m=float(x0_m),
                y_m=float(y0_m),
                elevation_m=origin.elevation_m or 0.0,
                dwell_time_sec=return_dwell,
                scientific_value=0.5,
                is_mandatory=True,
            )
            waypoints.append(wp_return)

        return tuple(waypoints)

    @classmethod
    def create_analytical_benchmark_route(
        cls,
        start_wp: RouteWaypoint,
        end_wp: RouteWaypoint,
        rover_profile: RoverProfile,
        route_id: str,
        average_slope_deg: float = 4.5,
    ) -> TraverseRoute:
        """Construct an analytical geometric benchmark route when empirical DEM A* is uninvoked.

        WARNING: This is an analytical geometric estimate, NOT an empirical G7 route.
        Terrain traversability, obstacles, and actual slopes are unverified.
        Feasibility status is strictly UNKNOWN.
        """
        if start_wp.x_m is None or start_wp.y_m is None or end_wp.x_m is None or end_wp.y_m is None:
            raise ValueError(
                f"Waypoint coordinates (x_m, y_m) required for analytical route '{route_id}'."
            )

        dist_m = math.hypot(end_wp.x_m - start_wp.x_m, end_wp.y_m - start_wp.y_m)
        actual_distance_m = dist_m * 1.15
        speed_mps = rover_profile.nominal_speed_mps
        travel_sec = actual_distance_m / speed_mps if speed_mps > 0 else 0.0

        # Locomotion power: pure mechanical drive work
        g_moon = 1.62
        f_roll = rover_profile.mass_kg * g_moon * rover_profile.rolling_resistance_coeff
        f_slope = rover_profile.mass_kg * g_moon * math.sin(math.radians(average_slope_deg))
        mech_power_w = max(0.0, (f_roll + f_slope) * speed_mps / rover_profile.drive_efficiency)
        drive_energy_wh = (mech_power_w * travel_sec) / 3600.0

        return TraverseRoute(
            route_id=route_id,
            algorithm_used=PathfindingAlgorithm.DIRECT_BASELINE,
            waypoints=(start_wp, end_wp),
            segments=(),
            path_coords=((start_wp.row, start_wp.col), (end_wp.row, end_wp.col)),
            total_distance_m=actual_distance_m,
            total_duration_sec=travel_sec,
            total_energy_consumed_wh=drive_energy_wh,
            total_solar_generated_wh=0.0,
            net_energy_wh=-drive_energy_wh,
            max_slope_deg=average_slope_deg + 3.0,
            avg_slope_deg=average_slope_deg,
            feasibility_status=RouteFeasibilityStatus.UNKNOWN,
            feasibility_reasons=(
                "Analytical geometric estimate; empirical G7 terrain traversability and "
                "obstacles unverified.",
            ),
            execution_time_sec=0.001,
        )

    @classmethod
    def resolve_mission_routes(
        cls,
        scenario: MissionScenario,
        waypoints: tuple[RouteWaypoint, ...],
        rover_profile: RoverProfile,
        mobility_routes: Sequence[TraverseRoute] | None = None,
        elevation_grid: np.ndarray | None = None,
        resolution_m: float | None = None,
        origin_x_m: float = 0.0,
        origin_y_m: float = 0.0,
    ) -> tuple[list[TraverseRoute], bool]:
        """Resolve route legs from supplied G7 routes, DEM A* planning, or analytical benchmark.

        Returns:
            (routes, is_empirical_g7): Tuple containing list of TraverseRoute per leg and
            boolean flag indicating whether routes were derived from verified G7 pathfinding.
        """
        expected_legs = len(waypoints) - 1

        # Case 1: Pre-computed empirical G7 routes supplied
        if mobility_routes is not None:
            if len(mobility_routes) != expected_legs:
                raise ValueError(
                    f"Supplied mobility_routes count ({len(mobility_routes)}) does not match "
                    f"expected mission leg count ({expected_legs})."
                )
            return list(mobility_routes), True

        # Case 2: Elevation raster supplied -> execute actual G7 A* pathfinding
        if elevation_grid is not None and resolution_m is not None and resolution_m > 0:
            from simulator.mobility.service import SurfaceMobilityService

            mobility_svc = SurfaceMobilityService()
            planned_routes: list[TraverseRoute] = []

            for i in range(expected_legs):
                w_start = waypoints[i]
                w_end = waypoints[i + 1]
                traversability = mobility_svc.assess_traversability(
                    elevation_grid=elevation_grid,
                    resolution_m=resolution_m,
                    rover=rover_profile,
                )
                obstacle_mask = mobility_svc.detect_obstacles(
                    elevation_grid=elevation_grid,
                    resolution_m=resolution_m,
                    rover=rover_profile,
                )
                route = mobility_svc.plan_traverse(
                    start_wp=w_start,
                    goal_wp=w_end,
                    traversability=traversability,
                    obstacle_mask=obstacle_mask,
                    rover=rover_profile,
                    elevation_grid=elevation_grid,
                )
                planned_routes.append(route)

            return planned_routes, True

        # Case 3: Neither G7 routes nor DEM supplied -> generate analytical benchmark routes
        analytical_routes: list[TraverseRoute] = []
        for i in range(expected_legs):
            w_start = waypoints[i]
            w_end = waypoints[i + 1]
            leg_id = f"ROUTE_BENCHMARK_{i + 1:02d}_{w_start.waypoint_id}_TO_{w_end.waypoint_id}"
            route = cls.create_analytical_benchmark_route(
                start_wp=w_start,
                end_wp=w_end,
                rover_profile=rover_profile,
                route_id=leg_id,
            )
            analytical_routes.append(route)

        return analytical_routes, False
