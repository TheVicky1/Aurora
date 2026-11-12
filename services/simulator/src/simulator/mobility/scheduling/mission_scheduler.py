"""Multi-waypoint mission timeline synthesis and energy-feasible scheduling."""

from __future__ import annotations

import numpy as np

from simulator.mobility.contracts.models import (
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
    ) -> MissionScheduleResult:
        """Synthesize continuous multi-leg mission schedule."""
        if len(waypoints) < 2:
            raise ValueError(f"Mission requires at least 2 waypoints, got {len(waypoints)}")

        legs: list[MissionLeg] = []
        current_time = start_epoch_sec
        current_soc = initial_soc
        min_soc = initial_soc
        warnings: list[str] = []

        overall_status = RouteFeasibilityStatus.FEASIBLE
        total_distance = 0.0
        total_travel_time = 0.0
        total_dwell_time = 0.0

        for i in range(len(waypoints) - 1):
            start_wp = waypoints[i]
            end_wp = waypoints[i + 1]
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
            )

            # Evaluate energy for transit + destination dwell
            energy_budget = self._energy_model.evaluate_route_energy(
                route=route,
                rover=rover,
                initial_soc=current_soc,
                solar_flux_w_m2=solar_flux_w_m2,
                dwell_time_sec=end_wp.dwell_time_sec,
            )

            # Check feasibility
            if route.feasibility_status != RouteFeasibilityStatus.FEASIBLE:
                overall_status = route.feasibility_status
                warnings.append(
                    f"{leg_id}: route infeasible ({route.feasibility_status.value}): "
                    + "; ".join(route.feasibility_reasons)
                )
            elif not energy_budget.is_budget_viable:
                overall_status = RouteFeasibilityStatus.INFEASIBLE_ENERGY
                warnings.append(
                    f"{leg_id}: energy budget deficit ({energy_budget.deficit_wh:.1f} Wh) "
                    f"below minimum safe SoC ({rover.min_safe_battery_soc:.2f})"
                )

            # Track minimum SoC
            if energy_budget.min_soc_reached < min_soc:
                min_soc = energy_budget.min_soc_reached
            current_soc = max(0.0, energy_budget.final_soc)

            # Timeline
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
        schedule_feasible = overall_status == RouteFeasibilityStatus.FEASIBLE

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
            status=overall_status,
            warnings=tuple(warnings),
        )
