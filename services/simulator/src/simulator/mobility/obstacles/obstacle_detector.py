"""Obstacle detection facade integrating terrain slope, roughness, and step hazards."""

from __future__ import annotations

import numpy as np

from simulator.mobility.contracts.models import (
    ObstacleMaskResult,
    RoverProfile,
    UnknownTerrainPolicy,
)
from simulator.mobility.obstacles.exclusion_mask import create_obstacle_mask
from simulator.mobility.terrain.roughness_analyzer import calculate_roughness_grid
from simulator.mobility.terrain.slope_analyzer import calculate_slope_grid


class ObstacleDetector:
    """Detects terrain hazards against rover mechanical clearance and slope limits."""

    def detect(
        self,
        elevation_grid: np.ndarray,
        resolution_m: float,
        rover: RoverProfile,
        unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
        apply_dilation: bool = False,
        psr_mask: np.ndarray | None = None,
    ) -> ObstacleMaskResult:
        """Analyze elevation grid and generate complete obstacle exclusion mask."""
        slope_grid = calculate_slope_grid(elevation_grid, resolution_m)
        roughness_grid = calculate_roughness_grid(elevation_grid)

        return create_obstacle_mask(
            elevation_grid=elevation_grid,
            slope_grid=slope_grid,
            roughness_grid=roughness_grid,
            rover=rover,
            unknown_policy=unknown_policy,
            apply_dilation=apply_dilation,
            psr_mask=psr_mask,
            resolution_m=resolution_m,
        )
