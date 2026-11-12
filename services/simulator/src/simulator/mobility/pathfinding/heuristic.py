"""Admissible heuristic estimators for 8-connected grid A* pathfinding."""

from __future__ import annotations

import math


def euclidean_heuristic(r1: int, c1: int, r2: int, c2: int, resolution_m: float = 1.0) -> float:
    """Compute admissible Euclidean distance heuristic in meters.

    Because traversal cost per step >= Euclidean ground distance,
    this heuristic is guaranteed to be admissible and monotonic.
    """
    dr = float(r2 - r1) * resolution_m
    dc = float(c2 - c1) * resolution_m
    return math.sqrt(dr * dr + dc * dc)


def octile_heuristic(r1: int, c1: int, r2: int, c2: int, resolution_m: float = 1.0) -> float:
    """Compute admissible Octile distance heuristic for 8-connected grid movement."""
    dr = abs(r2 - r1) * resolution_m
    dc = abs(c2 - c1) * resolution_m
    diag = min(dr, dc)
    straight = abs(dr - dc)
    return diag * math.sqrt(2.0) + straight
