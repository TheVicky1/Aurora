"""Waypoint sequencing, collision validation, and ordering algorithms."""

from __future__ import annotations

from simulator.mobility.contracts.models import (
    ObstacleMaskResult,
    RouteWaypoint,
)
from simulator.mobility.models.waypoint import distance_between_waypoints


def validate_waypoints(
    waypoints: list[RouteWaypoint] | tuple[RouteWaypoint, ...],
    obstacle_mask: ObstacleMaskResult,
) -> tuple[bool, list[str]]:
    """Validate that waypoints are in-bounds and not placed on obstacles."""
    errors: list[str] = []
    if len(waypoints) < 2:
        errors.append(f"At least 2 waypoints are required, got {len(waypoints)}")
        return False, errors

    height = obstacle_mask.height
    width = obstacle_mask.width
    mask = obstacle_mask.mask

    for idx, wp in enumerate(waypoints):
        if wp.row < 0 or wp.row >= height or wp.col < 0 or wp.col >= width:
            errors.append(
                f"Waypoint {wp.waypoint_id} (index {idx}) out of bounds: ({wp.row}, {wp.col})"
            )
        elif mask[wp.row][wp.col]:
            errors.append(
                f"Waypoint {wp.waypoint_id} (index {idx}) at ({wp.row}, {wp.col}) is on an obstacle"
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
