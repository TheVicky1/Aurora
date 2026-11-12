"""Direct 3D terrain raycasting engine for spatial shadow calculation."""

from __future__ import annotations

import numpy as np

_DEFAULT_EPSILON_Z_M = 0.05  # Lift ray slightly above ground to prevent self-intersection


def compute_raycast_shadow_mask(
    elevation_grid: np.ndarray,
    resolution_m: float,
    sun_dir_local: tuple[float, float, float],
    step_multiplier: float = 0.5,
    max_steps: int = 1000,
    z_epsilon_m: float = _DEFAULT_EPSILON_Z_M,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute 2D boolean masks (illuminated, shadowed, unknown) via direct 3D raycasting.

    Parameters:
        elevation_grid: 2D array of shape (height, width) with elevation in metres.
                        NaN or values <= -9999 are treated as NoData/invalid.
        resolution_m: Pixel size in metres (dx, dy).
        sun_dir_local: Topocentric unit vector (East, North, Up) pointing TOWARD the Sun.
        step_multiplier: Fraction of pixel resolution to advance per ray step (default 0.5).
        max_steps: Maximum number of steps before terminating ray.
        z_epsilon_m: Small vertical offset to prevent terrain self-intersection.

    Returns:
        tuple of (illum_mask, shadow_mask, unknown_mask) as 2D boolean numpy arrays.
    """
    height, width = elevation_grid.shape
    u_east, u_north, u_up = sun_dir_local

    # Identify invalid/NoData cells
    unknown_mask = np.isnan(elevation_grid) | (elevation_grid <= -9999.0)
    valid_mask = ~unknown_mask

    illum_mask = np.zeros((height, width), dtype=bool)
    shadow_mask = np.zeros((height, width), dtype=bool)

    # 1. If Sun is at or below local horizontal plane, all valid cells are shadowed
    if u_up <= 0.0:
        shadow_mask[valid_mask] = True
        return illum_mask, shadow_mask, unknown_mask

    # Ray step components in pixel and height units
    # In standard image coordinates: x is East (column +), y is North (row -)
    step_distance_m = resolution_m * step_multiplier
    d_col = (u_east * step_distance_m) / resolution_m
    d_row = (-u_north * step_distance_m) / resolution_m
    d_z = u_up * step_distance_m

    # For each valid cell, trace ray outward toward the Sun
    rows, cols = np.where(valid_mask)

    for r_idx, c_idx in zip(rows, cols, strict=False):
        z_start = elevation_grid[r_idx, c_idx] + z_epsilon_m
        is_shadowed = False

        # Step along ray
        for step in range(1, max_steps + 1):
            curr_row = r_idx + step * d_row
            curr_col = c_idx + step * d_col
            curr_z = z_start + step * d_z

            # Nearest-neighbor or bilinear grid sampling
            grid_r = int(round(curr_row))
            grid_c = int(round(curr_col))

            # If ray exits DEM boundary, it is unobstructed
            if grid_r < 0 or grid_r >= height or grid_c < 0 or grid_c >= width:
                break

            # If ray hits an unknown/NoData pixel along ray, treat as boundary exit
            terrain_z = elevation_grid[grid_r, grid_c]
            if np.isnan(terrain_z) or terrain_z <= -9999.0:
                continue

            # Check obstruction
            if terrain_z > curr_z:
                is_shadowed = True
                break

        if is_shadowed:
            shadow_mask[r_idx, c_idx] = True
        else:
            illum_mask[r_idx, c_idx] = True

    return illum_mask, shadow_mask, unknown_mask
