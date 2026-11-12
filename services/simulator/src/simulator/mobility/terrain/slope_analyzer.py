"""Terrain slope field computation using 2D central differences and directional slopes."""

from __future__ import annotations

import math

import numpy as np


def calculate_slope_grid(elevation_grid: np.ndarray, resolution_m: float) -> np.ndarray:
    """Calculate 2D surface slope angle in degrees across elevation raster.

    Uses central differences for interior cells and single-sided differences
    at boundaries via numpy.gradient. Propagates NaN / NoData (<= -9999.0)
    so missing terrain is never assigned false zero slopes.
    """
    if elevation_grid.ndim != 2:
        raise ValueError(f"elevation_grid must be a 2D array, got {elevation_grid.ndim}D")
    height, width = elevation_grid.shape
    if height < 3 or width < 3:
        raise ValueError(f"elevation_grid dimensions must be at least 3x3, got {height}x{width}")
    if resolution_m <= 0.0:
        raise ValueError(f"resolution_m must be strictly positive, got {resolution_m}")

    clean_grid = np.where(
        (~np.isnan(elevation_grid)) & (elevation_grid > -9999.0),
        elevation_grid,
        np.nan,
    )
    gy, gx = np.gradient(clean_grid, resolution_m, resolution_m)
    slope_rad = np.arctan(np.sqrt(gx**2 + gy**2))
    return np.degrees(slope_rad)


def calculate_directional_slope_deg(z1: float, z2: float, horizontal_distance_m: float) -> float:
    """Calculate directional slope angle in degrees along a traverse vector from point 1 to 2.

    Returns positive angle for uphill motion and negative angle for downhill motion.
    """
    if horizontal_distance_m <= 0.0:
        return 0.0
    delta_z = z2 - z1
    slope_rad = math.atan(delta_z / horizontal_distance_m)
    return math.degrees(slope_rad)
