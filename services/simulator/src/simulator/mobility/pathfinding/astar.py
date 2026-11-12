"""Optimal 8-connected grid A* pathfinding with diagonal corner-cutting prevention."""

from __future__ import annotations

import heapq
import math
import time

import numpy as np

from simulator.mobility.contracts.models import (
    ObstacleMaskResult,
    PathfindingAlgorithm,
    RouteFeasibilityStatus,
    RouteSegment,
    RouteWaypoint,
    RoverProfile,
    TraversabilityGridResult,
    TraverseRoute,
)
from simulator.mobility.pathfinding.heuristic import euclidean_heuristic


class AStarPlanner:
    """A* grid pathfinder enforcing diagonal corner clearance and watchdog timeouts."""

    # 8-connected neighbor offsets: (dr, dc, is_diagonal)
    DIRECTIONS = (
        (-1, 0, False),
        (1, 0, False),
        (0, -1, False),
        (0, 1, False),
        (-1, -1, True),
        (-1, 1, True),
        (1, -1, True),
        (1, 1, True),
    )

    def plan_route(
        self,
        start_wp: RouteWaypoint,
        goal_wp: RouteWaypoint,
        traversability: TraversabilityGridResult,
        obstacle_mask: ObstacleMaskResult,
        rover: RoverProfile,
        elevation_grid: np.ndarray | None = None,
        algorithm: PathfindingAlgorithm = PathfindingAlgorithm.ASTAR_8CONNECTED,
        max_search_seconds: float = 5.0,
        route_id: str = "ROUTE_001",
        solar_flux_w_m2: float = 0.0,
        roughness_grid: np.ndarray | None = None,
    ) -> TraverseRoute:
        """Find the optimal surface path between start and goal waypoints."""
        start_time = time.perf_counter()
        height = obstacle_mask.height
        width = obstacle_mask.width
        res = traversability.resolution_m

        # Verify grid dimension consistency across evidence inputs
        if (
            obstacle_mask.width != traversability.width
            or obstacle_mask.height != traversability.height
        ):
            raise ValueError(
                f"Obstacle mask dimensions ({obstacle_mask.height}x{obstacle_mask.width}) "
                f"do not match traversability grid ({traversability.height}x{traversability.width})"
            )
        if elevation_grid is not None and elevation_grid.shape != (height, width):
            raise ValueError(
                f"elevation_grid shape {elevation_grid.shape} "
                f"does not match obstacle mask ({height}x{width})"
            )
        if roughness_grid is not None and roughness_grid.shape != (height, width):
            raise ValueError(
                f"roughness_grid shape {roughness_grid.shape} "
                f"does not match obstacle mask ({height}x{width})"
            )

        # Coordinate bounds check
        if (
            start_wp.row < 0
            or start_wp.row >= height
            or start_wp.col < 0
            or start_wp.col >= width
            or goal_wp.row < 0
            or goal_wp.row >= height
            or goal_wp.col < 0
            or goal_wp.col >= width
        ):
            elapsed = time.perf_counter() - start_time
            return self._build_empty_route(
                route_id=route_id,
                algorithm=algorithm,
                start_wp=start_wp,
                goal_wp=goal_wp,
                status=RouteFeasibilityStatus.INFEASIBLE_OBSTACLE,
                reason="Waypoint coordinates out of terrain raster bounds",
                elapsed=elapsed,
            )

        cost_grid = traversability.cost_grid

        # Start or goal in obstacle or infinite-cost check
        if obstacle_mask.mask[start_wp.row][start_wp.col] or math.isinf(
            cost_grid[start_wp.row][start_wp.col]
        ):
            elapsed = time.perf_counter() - start_time
            return self._build_empty_route(
                route_id=route_id,
                algorithm=algorithm,
                start_wp=start_wp,
                goal_wp=goal_wp,
                status=RouteFeasibilityStatus.INFEASIBLE_OBSTACLE,
                reason=(
                    f"Start waypoint ({start_wp.row}, {start_wp.col}) is in an obstacle "
                    "or untraversable zone"
                ),
                elapsed=elapsed,
            )

        if obstacle_mask.mask[goal_wp.row][goal_wp.col] or math.isinf(
            cost_grid[goal_wp.row][goal_wp.col]
        ):
            elapsed = time.perf_counter() - start_time
            return self._build_empty_route(
                route_id=route_id,
                algorithm=algorithm,
                start_wp=start_wp,
                goal_wp=goal_wp,
                status=RouteFeasibilityStatus.INFEASIBLE_OBSTACLE,
                reason=(
                    f"Goal waypoint ({goal_wp.row}, {goal_wp.col}) is in an obstacle "
                    "or untraversable zone"
                ),
                elapsed=elapsed,
            )

        # Trivial path (start == goal)
        if start_wp.row == goal_wp.row and start_wp.col == goal_wp.col:
            elapsed = time.perf_counter() - start_time
            return TraverseRoute(
                route_id=route_id,
                algorithm_used=algorithm,
                waypoints=(start_wp, goal_wp),
                segments=(),
                path_coords=((start_wp.row, start_wp.col),),
                total_distance_m=0.0,
                total_duration_sec=0.0,
                total_energy_consumed_wh=0.0,
                total_solar_generated_wh=0.0,
                net_energy_wh=0.0,
                max_slope_deg=0.0,
                avg_slope_deg=0.0,
                feasibility_status=RouteFeasibilityStatus.FEASIBLE,
                feasibility_reasons=("Start and goal are identical.",),
                execution_time_sec=round(elapsed, 4),
            )

        # Convert mask & cost to fast local lookups
        mask = obstacle_mask.mask
        cost_grid = traversability.cost_grid

        # Slope-minimized modification if requested
        slope_mult = 3.0 if algorithm == PathfindingAlgorithm.ASTAR_SLOPE_MINIMIZED else 1.0

        # A* Priority Queue: (f_score, g_score, (r, c))
        start_pos = (start_wp.row, start_wp.col)
        goal_pos = (goal_wp.row, goal_wp.col)

        h_start = euclidean_heuristic(start_pos[0], start_pos[1], goal_pos[0], goal_pos[1], res)
        open_set: list[tuple[float, float, tuple[int, int]]] = [(h_start, 0.0, start_pos)]
        came_from: dict[tuple[int, int], tuple[int, int]] = {}
        g_scores: dict[tuple[int, int], float] = {start_pos: 0.0}
        closed_set: set[tuple[int, int]] = set()

        iterations = 0
        timed_out = False

        while open_set:
            iterations += 1
            if iterations % 20 == 0:
                if time.perf_counter() - start_time > max_search_seconds:
                    timed_out = True
                    break

            current_f, current_g, current = heapq.heappop(open_set)

            if current == goal_pos:
                break

            if current in closed_set:
                continue
            closed_set.add(current)

            cr, cc = current

            for dr, dc, is_diagonal in self.DIRECTIONS:
                nr, nc = cr + dr, cc + dc

                # Bounds check
                if nr < 0 or nr >= height or nc < 0 or nc >= width:
                    continue

                # Target obstacle check & infinite cost check (unknown terrain under FAIL_CLOSED)
                if mask[nr][nc] or math.isinf(cost_grid[nr][nc]):
                    continue

                # CRITICAL: Diagonal corner-cutting check
                # If diagonal, verify intermediate orthogonal cells are passable and finite-cost
                if is_diagonal:
                    ortho1_blocked = mask[cr + dr][cc] or math.isinf(cost_grid[cr + dr][cc])
                    ortho2_blocked = mask[cr][cc + dc] or math.isinf(cost_grid[cr][cc + dc])
                    if ortho1_blocked or ortho2_blocked:
                        # Forbid diagonal cutting around an obstacle or untraversable corner
                        continue

                # Step metric ground distance
                step_dist = res * (math.sqrt(2.0) if is_diagonal else 1.0)

                # Cost multiplier along transition
                avg_cost = 0.5 * (cost_grid[cr][cc] + cost_grid[nr][nc])
                if algorithm == PathfindingAlgorithm.ASTAR_SLOPE_MINIMIZED:
                    avg_cost *= slope_mult

                tentative_g = current_g + step_dist * avg_cost

                neighbor = (nr, nc)
                if neighbor in closed_set:
                    continue

                if tentative_g < g_scores.get(neighbor, float("inf")):
                    g_scores[neighbor] = tentative_g
                    h_score = euclidean_heuristic(nr, nc, goal_pos[0], goal_pos[1], res)
                    f_score = tentative_g + h_score
                    came_from[neighbor] = current
                    heapq.heappush(open_set, (f_score, tentative_g, neighbor))

        elapsed = time.perf_counter() - start_time

        if timed_out:
            return self._build_empty_route(
                route_id=route_id,
                algorithm=algorithm,
                start_wp=start_wp,
                goal_wp=goal_wp,
                status=RouteFeasibilityStatus.INFEASIBLE_TIMEOUT,
                reason=(
                    f"Search incomplete: pathfinding search exceeded watchdog budget "
                    f"({max_search_seconds:.1f}s), not proven route infeasibility"
                ),
                elapsed=elapsed,
            )

        if goal_pos not in came_from and goal_pos != start_pos:
            return self._build_empty_route(
                route_id=route_id,
                algorithm=algorithm,
                start_wp=start_wp,
                goal_wp=goal_wp,
                status=RouteFeasibilityStatus.INFEASIBLE_NO_PATH,
                reason="No continuous navigable traverse found between waypoints",
                elapsed=elapsed,
            )

        # Reconstruct path
        path: list[tuple[int, int]] = []
        curr = goal_pos
        while curr in came_from:
            path.append(curr)
            curr = came_from[curr]
        path.append(start_pos)
        path.reverse()

        # Build segments and synthesize route
        return self._reconstruct_route(
            route_id=route_id,
            algorithm=algorithm,
            start_wp=start_wp,
            goal_wp=goal_wp,
            path=path,
            resolution_m=res,
            rover=rover,
            elevation_grid=elevation_grid,
            elapsed_sec=elapsed,
            solar_flux_w_m2=solar_flux_w_m2,
            roughness_grid=roughness_grid,
        )

    def _reconstruct_route(
        self,
        route_id: str,
        algorithm: PathfindingAlgorithm,
        start_wp: RouteWaypoint,
        goal_wp: RouteWaypoint,
        path: list[tuple[int, int]],
        resolution_m: float,
        rover: RoverProfile,
        elevation_grid: np.ndarray | None,
        elapsed_sec: float,
        solar_flux_w_m2: float,
        roughness_grid: np.ndarray | None = None,
    ) -> TraverseRoute:
        """Synthesize detailed RouteSegments with physics-based speed, slope, and power."""
        segments: list[RouteSegment] = []
        total_distance = 0.0
        total_duration = 0.0
        total_energy = 0.0
        total_solar = 0.0
        slopes: list[float] = []

        g_moon = 1.62  # m/s^2 lunar surface gravity

        for idx in range(len(path) - 1):
            r1, c1 = path[idx]
            r2, c2 = path[idx + 1]

            is_diag = (r1 != r2) and (c1 != c2)
            seg_dist = resolution_m * (math.sqrt(2.0) if is_diag else 1.0)
            total_distance += seg_dist

            z1 = float(elevation_grid[r1, c1]) if elevation_grid is not None else 0.0
            z2 = float(elevation_grid[r2, c2]) if elevation_grid is not None else 0.0
            delta_z = z2 - z1

            # Directional slope (signed for physics, absolute for display/speed modulation)
            slope_rad = math.atan(delta_z / seg_dist) if seg_dist > 0 else 0.0
            slope_deg = math.degrees(slope_rad)
            abs_slope_deg = abs(slope_deg)
            slopes.append(abs_slope_deg)

            # Look up local micro-roughness from actual terrain data if provided
            if roughness_grid is not None:
                r1_rough = float(roughness_grid[r1, c1])
                r2_rough = float(roughness_grid[r2, c2])
                valid_r = [r for r in (r1_rough, r2_rough) if not np.isnan(r)]
                seg_rough = (sum(valid_r) / len(valid_r)) if valid_r else 0.0
            else:
                seg_rough = 0.0

            # Modulate speed: reduced on steep slope for both climb and descent stability
            slope_ratio = min(1.0, abs_slope_deg / rover.max_incline_deg)
            speed = rover.nominal_speed_mps * max(0.2, 1.0 - 0.7 * slope_ratio)
            speed = max(rover.min_speed_mps, min(rover.nominal_speed_mps, speed))

            duration_sec = seg_dist / speed
            total_duration += duration_sec

            # Mechanistic power calculations:
            # F_drive = m * g * (C_rr * cos(theta) + sin(theta))
            # Uphill (+slope_rad): gravity opposes motion and increases required drive force.
            # Downhill (-slope_rad): gravity assists motion. If gravitational assistance exceeds
            # rolling resistance, mechanical drive force is zero; braking is assumed dissipative
            # (friction / motor counter-torque) rather than regenerative, avoiding unphysical
            # energy generation during descents without a dedicated kinetic energy recovery system.
            f_resistance = (
                rover.mass_kg
                * g_moon
                * (rover.rolling_resistance_coeff * math.cos(slope_rad) + math.sin(slope_rad))
            )
            p_mech = max(0.0, f_resistance * speed)
            p_drive = p_mech / rover.drive_efficiency
            p_total = rover.base_power_w + p_drive

            energy_wh = p_total * (duration_sec / 3600.0)
            total_energy += energy_wh

            # Solar generation (assumes constant solar flux across current leg horizon)
            solar_power = solar_flux_w_m2 * rover.solar_panel_area_m2 * rover.solar_panel_efficiency
            solar_wh = solar_power * (duration_sec / 3600.0)
            total_solar += solar_wh

            net_energy = solar_wh - energy_wh

            segments.append(
                RouteSegment(
                    segment_index=idx,
                    start_row=r1,
                    start_col=c1,
                    end_row=r2,
                    end_col=c2,
                    coordinates=((r1, c1), (r2, c2)),
                    length_m=round(seg_dist, 3),
                    cumulative_distance_m=round(total_distance, 3),
                    elevation_change_m=round(delta_z, 3),
                    avg_slope_deg=round(abs_slope_deg, 2),
                    max_slope_deg=round(abs_slope_deg, 2),
                    avg_roughness_m=round(seg_rough, 4),
                    estimated_duration_sec=round(duration_sec, 2),
                    estimated_energy_wh=round(energy_wh, 4),
                    solar_generation_wh=round(solar_wh, 4),
                    net_energy_wh=round(net_energy, 4),
                    status=RouteFeasibilityStatus.FEASIBLE,
                )
            )

        max_slope = max(slopes) if slopes else 0.0
        avg_slope = (sum(slopes) / len(slopes)) if slopes else 0.0

        return TraverseRoute(
            route_id=route_id,
            algorithm_used=algorithm,
            waypoints=(start_wp, goal_wp),
            segments=tuple(segments),
            path_coords=tuple(path),
            total_distance_m=round(total_distance, 3),
            total_duration_sec=round(total_duration, 2),
            total_energy_consumed_wh=round(total_energy, 4),
            total_solar_generated_wh=round(total_solar, 4),
            net_energy_wh=round(total_solar - total_energy, 4),
            max_slope_deg=round(max_slope, 2),
            avg_slope_deg=round(avg_slope, 2),
            feasibility_status=RouteFeasibilityStatus.FEASIBLE,
            feasibility_reasons=("Continuous collision-free path found.",),
            execution_time_sec=round(elapsed_sec, 4),
        )

    def _build_empty_route(
        self,
        route_id: str,
        algorithm: PathfindingAlgorithm,
        start_wp: RouteWaypoint,
        goal_wp: RouteWaypoint,
        status: RouteFeasibilityStatus,
        reason: str,
        elapsed: float,
    ) -> TraverseRoute:
        """Create standard failed/infeasible route object."""
        return TraverseRoute(
            route_id=route_id,
            algorithm_used=algorithm,
            waypoints=(start_wp, goal_wp),
            segments=(),
            path_coords=(),
            total_distance_m=0.0,
            total_duration_sec=0.0,
            total_energy_consumed_wh=0.0,
            total_solar_generated_wh=0.0,
            net_energy_wh=0.0,
            max_slope_deg=0.0,
            avg_slope_deg=0.0,
            feasibility_status=status,
            feasibility_reasons=(reason,),
            execution_time_sec=round(elapsed, 4),
        )
