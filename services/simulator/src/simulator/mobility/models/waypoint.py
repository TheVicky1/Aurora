"""Route waypoint construction, validation, and ordering utilities."""

from __future__ import annotations

import math

from simulator.mobility.contracts.models import RouteWaypoint


def create_waypoint(
    waypoint_id: str,
    row: int,
    col: int,
    label: str = "",
    dwell_time_sec: float = 0.0,
    scientific_value: float = 0.5,
    is_mandatory: bool = True,
    resolution_m: float = 1.0,
    elevation_m: float | None = None,
) -> RouteWaypoint:
    """Convenience factory creating a validated RouteWaypoint with metric projected coordinates."""
    if not label:
        label = f"Waypoint {waypoint_id}"
    x_m = float(col) * resolution_m
    y_m = float(row) * resolution_m
    return RouteWaypoint(
        waypoint_id=waypoint_id,
        label=label,
        row=row,
        col=col,
        x_m=x_m,
        y_m=y_m,
        elevation_m=elevation_m,
        dwell_time_sec=dwell_time_sec,
        scientific_value=scientific_value,
        is_mandatory=is_mandatory,
    )


def distance_between_waypoints(
    wp1: RouteWaypoint, wp2: RouteWaypoint, resolution_m: float = 1.0
) -> float:
    """Compute straight-line Euclidean distance between two waypoints in meters."""
    dr = float(wp2.row - wp1.row) * resolution_m
    dc = float(wp2.col - wp1.col) * resolution_m
    de = (wp2.elevation_m or 0.0) - (wp1.elevation_m or 0.0)
    return math.sqrt(dr * dr + dc * dc + de * de)
