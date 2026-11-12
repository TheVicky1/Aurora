"""Waypoint sequencing, collision validation, and ordering algorithms."""

from __future__ import annotations

from simulator.mobility.contracts.models import (
    ObstacleMaskResult,
    RouteWaypoint,
)
from simulator.mobility.models.waypoint import distance_between_waypoints


def validate_waypoints(
    waypoints: list[RouteWaypoint] | tuple[RouteWaypoint, ...],
    obstacle_mask: ObstacleMaskResult | None = None,
) -> tuple[bool, list[str]]:
    """Validate that waypoints have unique IDs, valid parameters, and no obstacle collisions."""
    errors: list[str] = []
    if len(waypoints) < 2:
        errors.append(f"At least 2 waypoints are required, got {len(waypoints)}")
        return False, errors

    seen_ids: set[str] = set()
    for idx, wp in enumerate(waypoints):
        if wp.waypoint_id in seen_ids:
            errors.append(f"Duplicate waypoint ID '{wp.waypoint_id}' detected at index {idx}")
        seen_ids.add(wp.waypoint_id)

        if wp.dwell_time_sec < 0.0:
            errors.append(
                f"Waypoint '{wp.waypoint_id}' has negative dwell time: {wp.dwell_time_sec}s"
            )

        if obstacle_mask is not None:
            height = obstacle_mask.height
            width = obstacle_mask.width
            mask = obstacle_mask.mask

            if wp.row < 0 or wp.row >= height or wp.col < 0 or wp.col >= width:
                errors.append(
                    f"Waypoint {wp.waypoint_id} (index {idx}) out of bounds: ({wp.row}, {wp.col})"
                )
            elif mask[wp.row][wp.col]:
                errors.append(
                    f"Waypoint {wp.waypoint_id} (index {idx}) at "
                    f"({wp.row}, {wp.col}) is on an obstacle"
                )

    return (len(errors) == 0), errors


def order_waypoints_nearest_neighbor(
    waypoints: list[RouteWaypoint], resolution_m: float = 1.0
) -> list[RouteWaypoint]:
    """Sort intermediate scientific waypoints using greedy nearest-neighbor TSP heuristic.

    Preserves the first waypoint as departure point (e.g. lander).
    """
    if len(waypoints) <= 2:
        return list(waypoints)

    ordered: list[RouteWaypoint] = [waypoints[0]]
    remaining = list(waypoints[1:])

    while remaining:
        current = ordered[-1]
        best_idx = 0
        best_dist = float("inf")
        for i, candidate in enumerate(remaining):
            d = distance_between_waypoints(current, candidate, resolution_m)
            if d < best_dist:
                best_dist = d
                best_idx = i
        ordered.append(remaining.pop(best_idx))

    return ordered


def sequence_waypoints(
    waypoints: list[RouteWaypoint] | tuple[RouteWaypoint, ...],
    reorder_nearest_neighbor: bool = False,
    resolution_m: float = 1.0,
) -> list[RouteWaypoint]:
    """Sequence waypoints, preserving configured order by default or using nearest-neighbor."""
    if not reorder_nearest_neighbor or len(waypoints) <= 2:
        return list(waypoints)
    return order_waypoints_nearest_neighbor(list(waypoints), resolution_m=resolution_m)
