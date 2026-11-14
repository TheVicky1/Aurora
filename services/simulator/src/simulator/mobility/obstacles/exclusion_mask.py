"""Obstacle identification, step discontinuity detection, and exclusion masking."""

from __future__ import annotations

import numpy as np

from simulator.mobility.contracts.models import (
    ObstacleMaskResult,
    ObstacleType,
    RoverProfile,
    UnknownTerrainPolicy,
)


def create_obstacle_mask(
    elevation_grid: np.ndarray,
    slope_grid: np.ndarray,
    roughness_grid: np.ndarray,
    rover: RoverProfile,
    unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED,
    apply_dilation: bool = False,
    psr_mask: np.ndarray | None = None,
    resolution_m: float = 1.0,
) -> ObstacleMaskResult:
    """Construct unified boolean exclusion mask and obstacle classification grid.

    A cell is marked as an obstacle (True) if:
    1. Slope exceeds rover.max_incline_deg (SLOPE_EXCESS)
    2. Roughness exceeds rover.max_roughness_m (ROUGHNESS_EXCESS)
    3. Step height difference with an adjacent cell exceeds step threshold (STEP_DISCONTINUITY)
    4. Elevation is missing / NoData (NODATA_OR_UNKNOWN under FAIL_CLOSED)
    5. Cell is within a restricted PSR region (PSR_RESTRICTED if psr_mask provided)
    6. Cell is within safety dilation radius of an obstacle (DILATION_MARGIN if apply_dilation)
    """
    if elevation_grid.ndim != 2:
        raise ValueError(f"elevation_grid must be a 2D array, got {elevation_grid.ndim}D")
    if slope_grid.shape != elevation_grid.shape:
        raise ValueError(
            f"slope_grid shape {slope_grid.shape} != elevation_grid shape {elevation_grid.shape}"
        )
    if roughness_grid.shape != elevation_grid.shape:
        raise ValueError(
            f"roughness_grid shape {roughness_grid.shape} != "
            f"elevation_grid shape {elevation_grid.shape}"
        )
    if psr_mask is not None and psr_mask.shape != elevation_grid.shape:
        raise ValueError(
            f"psr_mask shape {psr_mask.shape} != elevation_grid shape {elevation_grid.shape}"
        )

    height, width = elevation_grid.shape
    obstacle_mask = np.zeros((height, width), dtype=bool)
    type_grid = np.full((height, width), None, dtype=object)

    clean_elev = np.where(
        (~np.isnan(elevation_grid)) & (elevation_grid > -9999.0),
        elevation_grid,
        np.nan,
    )
    is_nodata = np.isnan(clean_elev)

    # 1. NoData / Unknown terrain (Fail-Closed vs Fail-Open)
    unknown_cells = is_nodata | np.isnan(slope_grid) | np.isnan(roughness_grid)
    if unknown_policy == UnknownTerrainPolicy.FAIL_CLOSED:
        obstacle_mask[unknown_cells] = True
        type_grid[unknown_cells] = ObstacleType.NODATA_OR_UNKNOWN
    else:
        # FAIL_OPEN: unknown cells are permitted through the obstacle mask
        obstacle_mask[unknown_cells] = False

    # 2. Step Discontinuities (cliff edges exceeding rover step threshold)
    evaluable = ~obstacle_mask
    step_threshold = max(
        rover.clearance_m,
        resolution_m * np.tan(np.radians(rover.max_incline_deg)),
    )
    y_diff = np.abs(clean_elev[1:, :] - clean_elev[:-1, :])
    y_step_high = (y_diff > step_threshold) & ~np.isnan(y_diff)
    step_y_mask = np.zeros((height, width), dtype=bool)
    step_y_mask[:-1, :][y_step_high] = True
    step_y_mask[1:, :][y_step_high] = True

    x_diff = np.abs(clean_elev[:, 1:] - clean_elev[:, :-1])
    x_step_high = (x_diff > step_threshold) & ~np.isnan(x_diff)
    step_x_mask = np.zeros((height, width), dtype=bool)
    step_x_mask[:, :-1][x_step_high] = True
    step_x_mask[:, 1:][x_step_high] = True

    step_mask = evaluable & (step_y_mask | step_x_mask)
    obstacle_mask[step_mask] = True
    type_grid[step_mask] = ObstacleType.STEP_DISCONTINUITY

    # 3. Slope Excess
    evaluable = ~obstacle_mask
    slope_excess = evaluable & (slope_grid > rover.max_incline_deg)
    obstacle_mask[slope_excess] = True
    type_grid[slope_excess] = ObstacleType.SLOPE_EXCESS

    # 4. Roughness Excess
    evaluable = ~obstacle_mask
    rough_excess = evaluable & (roughness_grid > rover.max_roughness_m)
    obstacle_mask[rough_excess] = True
    type_grid[rough_excess] = ObstacleType.ROUGHNESS_EXCESS

    # 5. PSR Restricted (if provided, True indicates restricted dark zone)
    if psr_mask is not None:
        evaluable = ~obstacle_mask
        psr_active = evaluable & psr_mask
        obstacle_mask[psr_active] = True
        type_grid[psr_active] = ObstacleType.PSR_RESTRICTED

    # 6. Dilation Margin
    if apply_dilation and rover.safety_margin_cells > 0:
        radius = rover.safety_margin_cells
        dilated = np.copy(obstacle_mask)
        # 8-connected morphological dilation within radius
        for dr in range(-radius, radius + 1):
            for dc in range(-radius, radius + 1):
                if dr == 0 and dc == 0:
                    continue
                r_start, r_end = max(0, dr), min(height, height + dr)
                c_start, c_end = max(0, dc), min(width, width + dc)
                orig_r_start, orig_r_end = max(0, -dr), min(height, height - dr)
                orig_c_start, orig_c_end = max(0, -dc), min(width, width - dc)
                dilated[r_start:r_end, c_start:c_end] |= obstacle_mask[
                    orig_r_start:orig_r_end, orig_c_start:orig_c_end
                ]

        new_dilation = dilated & ~obstacle_mask
        obstacle_mask[new_dilation] = True
        type_grid[new_dilation] = ObstacleType.DILATION_MARGIN

    obstacle_count = int(np.sum(obstacle_mask))
    total_cells = height * width
    fraction = (obstacle_count / total_cells) if total_cells > 0 else 0.0

    mask_tuple = tuple(tuple(bool(val) for val in row) for row in obstacle_mask)
    type_tuple = tuple(
        tuple((ObstacleType(item) if item is not None else None) for item in row)
        for row in type_grid
    )

    return ObstacleMaskResult(
        width=width,
        height=height,
        obstacle_cell_count=obstacle_count,
        total_cells=total_cells,
        obstacle_fraction=round(fraction, 4),
        mask=mask_tuple,
        obstacle_types=type_tuple,
    )
