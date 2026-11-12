"""Terrain elevation coverage and NoData accounting."""

from __future__ import annotations

import numpy as np


def analyze_coverage(
    elevation_grid: np.ndarray,
) -> tuple[np.ndarray, int, int, float]:
    """Assess elevation raster validity and coverage ratio.

    Returns:
        (valid_mask, valid_count, missing_count, coverage_ratio)
    """
    if elevation_grid.ndim != 2:
        raise ValueError(f"elevation_grid must be a 2D array, got {elevation_grid.ndim}D")

    valid_mask = (~np.isnan(elevation_grid)) & (elevation_grid > -9999.0)
    valid_count = int(np.sum(valid_mask))
    total_cells = int(elevation_grid.size)
    missing_count = total_cells - valid_count
    coverage_ratio = (valid_count / total_cells) if total_cells > 0 else 0.0

    return valid_mask, valid_count, missing_count, coverage_ratio
