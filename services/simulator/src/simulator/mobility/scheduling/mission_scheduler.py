"""Multi-waypoint mission timeline synthesis and energy-feasible scheduling."""

from __future__ import annotations

import numpy as np

from simulator.mobility.contracts.models import (
    EnergyBudgetResult,
    MissionLeg,
    MissionScheduleResult,
    ObstacleMaskResult,
    PathfindingAlgorithm,
    RouteFeasibilityStatus,
    RouteWaypoint,
    RoverProfile,
    TraversabilityGridResult,
)
from simulator.mobility.energy.energy_model import EnergyModel
from simulator.mobility.energy.simplified_energy_model import SimplifiedEnergyModel
from simulator.mobility.pathfinding.astar import AStarPlanner
from simulator.mobility.scheduling.waypoint_planner import (
    sequence_waypoints,
    validate_waypoints,
)
from simulator.mobility.terrain.roughness_analyzer import calculate_roughness_grid


class MissionScheduler:
    """Schedules exploration traverses across ordered waypoints with energy accounting."""

    def __init__(
        self,
        planner: AStarPlanner | None = None,
        energy_model: EnergyModel | None = None,
    ) -> None:
        self._planner = planner or AStarPlanner()
        self._energy_model = energy_model or SimplifiedEnergyModel()

    def schedule_mission(
        self,
        mission_id: str,
        waypoints: list[RouteWaypoint] | tuple[RouteWaypoint, ...],
        traversability: TraversabilityGridResult,
        obstacle_mask: ObstacleMaskResult,
        rover: RoverProfile,
        elevation_grid: np.ndarray | None = None,
        initial_soc: float = 1.0,
        start_epoch_sec: float = 0.0,
        solar_flux_w_m2: float = 0.0,
        algorithm: PathfindingAlgorithm = PathfindingAlgorithm.ASTAR_8CONNECTED,
        max_leg_search_sec: float = 5.0,
        reorder_waypoints: bool = False,
        roughness_grid: np.ndarray | None = None,
    ) -> MissionScheduleResult:
        """Synthesize continuous multi-leg mission schedule."""
        if len(waypoints) < 2:
            raise ValueError(f"Mission requires at least 2 waypoints, got {len(waypoints)}")

        if roughness_grid is None and elevation_grid is not None:
            roughness_grid = calculate_roughness_grid(elevation_grid)

        # 1. Validate all waypoints against raster bounds and obstacles
        are_valid, val_errors = validate_waypoints(waypoints, obstacle_mask)
        if not are_valid:
            return MissionScheduleResult(
                mission_id=mission_id,
                rover_profile_id=rover.profile_id,
                legs=(),
                total_mission_distance_m=0.0,
                total_travel_duration_sec=0.0,
                total_dwell_duration_sec=0.0,
                total_mission_duration_sec=0.0,
                initial_soc=round(initial_soc, 4),
                final_soc=round(initial_soc, 4),
                min_soc_encountered=round(initial_soc, 4),
                schedule_feasible=False,
                geometric_feasible=False,
                energy_feasible=True,
                status=RouteFeasibilityStatus.INFEASIBLE_OBSTACLE,
                warnings=tuple(val_errors),
            )

        # 2. Sequence waypoints (configured order preserved by default; NN is opt-in)
        ordered_wps = sequence_waypoints(
            waypoints=waypoints,
            reorder_nearest_neighbor=reorder_waypoints,
            resolution_m=traversability.resolution_m,
        )

        legs: list[MissionLeg] = []
        current_time = start_epoch_sec
        current_soc = initial_soc
        min_soc = initial_soc
        warnings: list[str] = []

        overall_status = RouteFeasibilityStatus.FEASIBLE
        geometric_feasible = True
        energy_feasible = True
        total_distance = 0.0
        total_travel_time = 0.0
        total_dwell_time = 0.0

        for i in range(len(ordered_wps) - 1):
            start_wp = ordered_wps[i]
            end_wp = ordered_wps[i + 1]
            leg_id = f"LEG_{i + 1:03d}_{start_wp.waypoint_id}_TO_{end_wp.waypoint_id}"

            # Plan route for this leg
            route = self._planner.plan_route(
                start_wp=start_wp,
                goal_wp=end_wp,
                traversability=traversability,
                obstacle_mask=obstacle_mask,
                rover=rover,
                elevation_grid=elevation_grid,
                algorithm=algorithm,
                max_search_seconds=max_leg_search_sec,
                route_id=f"ROUTE_LEG_{i + 1:03d}",
                solar_flux_w_m2=solar_flux_w_m2,
                roughness_grid=roughness_grid,
            )

            # Check geometric feasibility first
            if route.feasibility_status != RouteFeasibilityStatus.FEASIBLE:
                geometric_feasible = False
                if overall_status == RouteFeasibilityStatus.FEASIBLE:
                    overall_status = route.feasibility_status
                warnings.append(
                    f"{leg_id}: route infeasible ({route.feasibility_status.value}): "
                    + "; ".join(route.feasibility_reasons)
                )

                # Do NOT calculate misleading energy on empty route
                failed_energy = EnergyBudgetResult(
                    initial_battery_wh=round(current_soc * rover.battery_capacity_wh, 3),
                    initial_soc=round(current_soc, 4),
                    drive_energy_consumed_wh=0.0,
                    hotel_energy_consumed_wh=0.0,
                    total_energy_consumed_wh=0.0,
                    solar_energy_generated_wh=0.0,
                    net_energy_delta_wh=0.0,
                    final_battery_wh=round(current_soc * rover.battery_capacity_wh, 3),
                    final_soc=round(current_soc, 4),
                    min_soc_reached=round(current_soc, 4),
                    is_budget_viable=False,
                    deficit_wh=0.0,
                    margin_percentage=0.0,
                )

                legs.append(
                    MissionLeg(
                        leg_id=leg_id,
                        start_waypoint=start_wp,
                        end_waypoint=end_wp,
                        route=route,
                        energy_budget=failed_energy,
                        scheduled_start_sec=round(current_time, 2),
                        scheduled_arrival_sec=round(current_time, 2),
                        scheduled_departure_sec=round(current_time, 2),
                        travel_duration_sec=0.0,
                        dwell_duration_sec=0.0,
                    )
                )

                # If leg was required/mandatory, stop and explicitly invalidate downstream legs
                if end_wp.is_mandatory:
                    warnings.append(
                        f"Mandatory waypoint '{end_wp.waypoint_id}' unreachable. "
                        "Subsequent downstream legs halted and marked invalid."
                    )
                    for j in range(i + 1, len(ordered_wps) - 1):
                        dw_start = ordered_wps[j]
                        dw_end = ordered_wps[j + 1]
                        dw_leg_id = (
                            f"LEG_{j + 1:03d}_{dw_start.waypoint_id}_TO_{dw_end.waypoint_id}"
                        )
                        empty_rt = self._planner._build_empty_route(
                            route_id=f"ROUTE_LEG_{j + 1:03d}",
                            algorithm=algorithm,
                            start_wp=dw_start,
                            goal_wp=dw_end,
                            status=RouteFeasibilityStatus.INFEASIBLE_NO_PATH,
                            reason=f"Preceding mandatory leg '{leg_id}' was infeasible",
                            elapsed=0.0,
                        )
                        legs.append(
                            MissionLeg(
                                leg_id=dw_leg_id,
                                start_waypoint=dw_start,
                                end_waypoint=dw_end,
                                route=empty_rt,
                                energy_budget=failed_energy,
                                scheduled_start_sec=round(current_time, 2),
                                scheduled_arrival_sec=round(current_time, 2),
                                scheduled_departure_sec=round(current_time, 2),
                                travel_duration_sec=0.0,
                                dwell_duration_sec=0.0,
                            )
                        )
                    break
                else:
                    # Optional waypoint failed; continue from current waypoint location
                    continue

            # Route is geometrically feasible: evaluate energy for transit + destination dwell
            energy_budget = self._energy_model.evaluate_route_energy(
                route=route,
                rover=rover,
                initial_soc=current_soc,
                solar_flux_w_m2=solar_flux_w_m2,
                dwell_time_sec=end_wp.dwell_time_sec,
            )

            # Check energy viability
            if not energy_budget.is_budget_viable:
                energy_feasible = False
                if overall_status == RouteFeasibilityStatus.FEASIBLE:
                    overall_status = RouteFeasibilityStatus.INFEASIBLE_ENERGY
                warnings.append(
                    f"{leg_id}: energy budget deficit ({energy_budget.deficit_wh:.1f} Wh) "
                    f"below minimum safe SoC ({rover.min_safe_battery_soc:.2f})"
                )

            # Track minimum SoC
            if energy_budget.min_soc_reached < min_soc:
                min_soc = energy_budget.min_soc_reached
            current_soc = max(0.0, energy_budget.final_soc)

            # Timeline accounting
            leg_start = current_time
            leg_arrival = leg_start + route.total_duration_sec
            leg_departure = leg_arrival + end_wp.dwell_time_sec
            current_time = leg_departure

            total_distance += route.total_distance_m
            total_travel_time += route.total_duration_sec
            total_dwell_time += end_wp.dwell_time_sec

            legs.append(
                MissionLeg(
                    leg_id=leg_id,
                    start_waypoint=start_wp,
                    end_waypoint=end_wp,
                    route=route,
                    energy_budget=energy_budget,
                    scheduled_start_sec=round(leg_start, 2),
                    scheduled_arrival_sec=round(leg_arrival, 2),
                    scheduled_departure_sec=round(leg_departure, 2),
                    travel_duration_sec=round(route.total_duration_sec, 2),
                    dwell_duration_sec=round(end_wp.dwell_time_sec, 2),
                )
            )

        total_mission_duration = total_travel_time + total_dwell_time
        schedule_feasible = (
            overall_status == RouteFeasibilityStatus.FEASIBLE
            and geometric_feasible
            and energy_feasible
        )

        return MissionScheduleResult(
            mission_id=mission_id,
            rover_profile_id=rover.profile_id,
            legs=tuple(legs),
            total_mission_distance_m=round(total_distance, 3),
            total_travel_duration_sec=round(total_travel_time, 2),
            total_dwell_duration_sec=round(total_dwell_time, 2),
            total_mission_duration_sec=round(total_mission_duration, 2),
            initial_soc=round(initial_soc, 4),
            final_soc=round(current_soc, 4),
            min_soc_encountered=round(min_soc, 4),
            schedule_feasible=schedule_feasible,
            geometric_feasible=geometric_feasible,
            energy_feasible=energy_feasible,
            status=overall_status,
            warnings=tuple(warnings),
        )
