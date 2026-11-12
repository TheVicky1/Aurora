"""Evaluates full-grid terrain traversability against a rover's mechanical limits."""

from __future__ import annotations

import numpy as np

from simulator.mobility.contracts.models import (
    RoverProfile,
    TraversabilityGridResult,
    TraversabilityStatus,
    UnknownTerrainPolicy,
)
from simulator.mobility.terrain.coverage_analyzer import analyze_coverage
from simulator.mobility.terrain.roughness_analyzer import calculate_roughness_grid
from simulator.mobility.terrain.slope_analyzer import calculate_slope_grid


class TraversabilityEngine:
    """Engine assessing terrain slope, micro-roughness, and traversability cost."""

    def evaluate(
        self,
        elevation_grid: np.ndarray,
        resolution_m: float,
        rover: RoverProfile,
        unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
        roughness_window_size: int = 3,
    ) -> TraversabilityGridResult:
        """Evaluate full-grid traversability and cost multiplier raster."""
        if elevation_grid.ndim != 2:
            raise ValueError(f"elevation_grid must be a 2D array, got {elevation_grid.ndim}D")
        height, width = elevation_grid.shape
        if height < 3 or width < 3:
            raise ValueError(f"grid dimensions must be at least 3x3, got {height}x{width}")
        if resolution_m <= 0.0:
            raise ValueError(f"resolution_m must be strictly positive, got {resolution_m}")

        # 1. Compute slope and roughness fields
        slope_grid = calculate_slope_grid(elevation_grid, resolution_m)
        roughness_grid = calculate_roughness_grid(elevation_grid, window_size=roughness_window_size)
        valid_mask, _, _, _ = analyze_coverage(elevation_grid)

        # 2. Vectorized classification
        status_matrix = np.full((height, width), TraversabilityStatus.UNKNOWN, dtype=object)
        cost_matrix = np.full((height, width), np.inf, dtype=np.float64)

        # Identify valid slope & roughness cells
        evaluable_mask = valid_mask & ~np.isnan(slope_grid) & ~np.isnan(roughness_grid)

        # Masks for criteria
        slope_impassable = evaluable_mask & (slope_grid > rover.max_incline_deg)
        rough_impassable = (
            evaluable_mask & (roughness_grid > rover.max_roughness_m) & ~slope_impassable
        )
        caution_mask = (
            evaluable_mask
            & ~slope_impassable
            & ~rough_impassable
            & (
                (slope_grid > rover.caution_incline_deg)
                | (roughness_grid > rover.caution_roughness_m)
            )
        )
        traversable_mask = evaluable_mask & ~slope_impassable & ~rough_impassable & ~caution_mask

        # Assign statuses
        status_matrix[slope_impassable] = TraversabilityStatus.IMPASSABLE_SLOPE
        status_matrix[rough_impassable] = TraversabilityStatus.IMPASSABLE_ROUGHNESS
        status_matrix[caution_mask] = TraversabilityStatus.CAUTION
        status_matrix[traversable_mask] = TraversabilityStatus.TRAVERSABLE

        # Explicit handling of unknown / unmodeled terrain policy
        unevaluable_mask = ~evaluable_mask
        if unknown_policy == UnknownTerrainPolicy.FAIL_CLOSED:
            status_matrix[unevaluable_mask] = TraversabilityStatus.UNKNOWN
            cost_matrix[unevaluable_mask] = np.inf
        else:
            # FAIL_OPEN: permits traversal of unknown cells with high caution penalty
            status_matrix[unevaluable_mask] = TraversabilityStatus.CAUTION
            cost_matrix[unevaluable_mask] = 5.0

        # Compute cost multipliers for traversable and caution cells
        # Clear / nominal cells: base 1.0 + slight slope/roughness factor
        s_norm = slope_grid / max(rover.caution_incline_deg, 1.0)
        r_norm = roughness_grid / max(rover.caution_roughness_m, 1.0)
        nominal_cost = 1.0 + 0.8 * (s_norm**1.5) + 0.5 * (r_norm**1.5)
        cost_matrix[traversable_mask] = nominal_cost[traversable_mask]

        # Caution cells: base 2.5 + non-linear penalty towards max threshold
        s_span = rover.max_incline_deg - rover.caution_incline_deg + 1e-6
        r_span = rover.max_roughness_m - rover.caution_roughness_m + 1e-6
        s_excess = np.clip((slope_grid - rover.caution_incline_deg) / s_span, 0.0, 1.0)
        r_excess = np.clip((roughness_grid - rover.caution_roughness_m) / r_span, 0.0, 1.0)
        caution_cost = 2.5 + 4.0 * (s_excess**2) + 3.0 * (r_excess**2)
        cost_matrix[caution_mask] = caution_cost[caution_mask]

        # Impassable cells carry infinite cost
        cost_matrix[slope_impassable | rough_impassable] = np.inf

        # Summary statistics
        traversable_count = int(np.sum(status_matrix == TraversabilityStatus.TRAVERSABLE))
        caution_count = int(np.sum(status_matrix == TraversabilityStatus.CAUTION))
        impassable_count = int(np.sum(slope_impassable | rough_impassable))
        unknown_count = int(np.sum(unevaluable_mask))

        valid_slopes = slope_grid[evaluable_mask]
        valid_rough = roughness_grid[evaluable_mask]

        max_slope = float(np.max(valid_slopes)) if len(valid_slopes) > 0 else 0.0
        mean_slope = float(np.mean(valid_slopes)) if len(valid_slopes) > 0 else 0.0
        max_rough = float(np.max(valid_rough)) if len(valid_rough) > 0 else 0.0
        mean_rough = float(np.mean(valid_rough)) if len(valid_rough) > 0 else 0.0

        total_cells = height * width
        navigable_cells = traversable_count + caution_count
        traversability_ratio = (navigable_cells / total_cells) if total_cells > 0 else 0.0

        # Build immutable 2D tuples
        cost_grid_tuple = tuple(tuple(float(c) for c in row) for row in cost_matrix)
        status_grid_tuple = tuple(
            tuple(TraversabilityStatus(s) for s in row) for row in status_matrix
        )

        return TraversabilityGridResult(
            width=width,
            height=height,
            resolution_m=resolution_m,
            traversable_cell_count=traversable_count,
            caution_cell_count=caution_count,
            impassable_cell_count=impassable_count,
            unknown_cell_count=unknown_count,
            traversability_ratio=round(traversability_ratio, 4),
            max_slope_deg=round(max_slope, 3),
            mean_slope_deg=round(mean_slope, 3),
            max_roughness_m=round(max_rough, 4),
            mean_roughness_m=round(mean_rough, 4),
            cost_grid=cost_grid_tuple,
            status_grid=status_grid_tuple,
        )
