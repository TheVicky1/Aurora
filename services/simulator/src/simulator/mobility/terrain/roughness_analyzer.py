"""Local terrain roughness analysis using median-referenced residual elevation dispersion."""

from __future__ import annotations

import numpy as np


def calculate_roughness_grid(
    elevation_grid: np.ndarray,
    window_size: int = 3,
    min_valid_fraction: float = 0.5,
) -> np.ndarray:
    """Calculate local micro-topographic RMS roughness in meters.

    For each cell, computes root-mean-square residual of elevation relative to
    the local neighborhood median:
        residual = z - median(z_window)
        rms_roughness = sqrt(mean(residual^2))

    Cells with fewer valid neighbors than min_valid_fraction are marked NaN.
    """
    if elevation_grid.ndim != 2:
        raise ValueError(f"elevation_grid must be a 2D array, got {elevation_grid.ndim}D")
    height, width = elevation_grid.shape
    if height < window_size or width < window_size:
        raise ValueError(
            f"grid size ({height}x{width}) must be at least window_size ({window_size})"
        )
    if window_size % 2 == 0 or window_size < 3:
        raise ValueError(f"window_size must be an odd integer >= 3, got {window_size}")

    clean = np.where(
        (~np.isnan(elevation_grid)) & (elevation_grid > -9999.0),
        elevation_grid,
        np.nan,
    )

    pad_radius = window_size // 2
    padded = np.pad(clean, pad_width=pad_radius, mode="constant", constant_values=np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(padded, (window_size, window_size))

    # Determine true number of physically available raster cells per window (excluding padding)
    in_bounds = np.ones((height, width), dtype=bool)
    in_bounds_padded = np.pad(
        in_bounds, pad_width=pad_radius, mode="constant", constant_values=False
    )
    in_bounds_windows = np.lib.stride_tricks.sliding_window_view(
        in_bounds_padded, (window_size, window_size)
    )
    available_counts = np.sum(in_bounds_windows, axis=(2, 3))

    # Identify valid (non-NaN / non-sentinel) cell counts per window
    valid_mask = ~np.isnan(windows)
    valid_counts = np.sum(valid_mask, axis=(2, 3))

    # Compute cell-specific minimum required valid samples based on true available cells
    # At least 2 valid samples required to evaluate residual dispersion relative to median
    min_required_cells = np.maximum(2, np.ceil(available_counts * min_valid_fraction)).astype(int)

    # Compute median across valid window cells
    with np.errstate(all="ignore"):
        local_medians = np.nanmedian(windows, axis=(2, 3), keepdims=True)
        residuals = windows - local_medians
        rms_roughness = np.sqrt(np.nanmean(residuals**2, axis=(2, 3)))

    # Fail closed: mask out cells with insufficient valid samples or invalid center cell
    insufficient_data = (valid_counts < min_required_cells) | np.isnan(clean)
    rms_roughness[insufficient_data] = np.nan

    return rms_roughness
