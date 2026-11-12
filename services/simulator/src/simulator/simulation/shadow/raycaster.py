"""Direct 3D terrain raycasting engine for spatial shadow calculation."""

from __future__ import annotations

import numpy as np

from simulator.simulation.contracts import RaycastBoundaryPolicy, RaycastNoDataPolicy

_DEFAULT_EPSILON_Z_M = 0.05  # Lift ray slightly above ground to prevent self-intersection


def compute_raycast_shadow_mask(
    elevation_grid: np.ndarray,
    resolution_m: float,
    sun_dir_local: tuple[float, float, float],
    step_multiplier: float = 0.5,
    max_steps: int = 1000,
    z_epsilon_m: float = _DEFAULT_EPSILON_Z_M,
    required_eval_distance_m: float | None = None,
    boundary_policy: RaycastBoundaryPolicy = RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN,
    nodata_policy: RaycastNoDataPolicy = RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute 2D boolean masks (illum, shadow, unknown, partial_coverage) via 3D raycasting.

    Parameters:
        elevation_grid: 2D array of shape (height, width) with elevation in metres.
                        NaN or values <= -9999 are treated as NoData/invalid.
        resolution_m: Pixel size in metres (dx, dy).
        sun_dir_local: Topocentric unit vector (East, North, Up) pointing TOWARD the Sun.
        step_multiplier: Fraction of pixel resolution to advance per ray step (default 0.5).
        max_steps: Maximum number of steps before terminating ray.
        z_epsilon_m: Small vertical offset to prevent terrain self-intersection.
        required_eval_distance_m: Required search radius in metres. If ray exits DEM boundary
                                  before reaching this distance, treated as partial/unknown.
        boundary_policy: FAIL_CLOSED_UNKNOWN or UNOBSTRUCTED_AT_BOUNDARY.
        nodata_policy: FAIL_CLOSED_ON_UNKNOWN_TERRAIN or IGNORE_NODATA.

    Returns:
        tuple of (illum_mask, shadow_mask, unknown_mask, partial_coverage_mask)
    """
    height, width = elevation_grid.shape
    u_east, u_north, u_up = sun_dir_local

    # Identify invalid/NoData cells in the base raster
    base_unknown_mask = np.isnan(elevation_grid) | (elevation_grid <= -9999.0)
    valid_mask = ~base_unknown_mask

    illum_mask = np.zeros((height, width), dtype=bool)
    shadow_mask = np.zeros((height, width), dtype=bool)
    unknown_mask = base_unknown_mask.copy()
    partial_cov_mask = np.zeros((height, width), dtype=bool)

    # 1. If Sun is at or below local horizontal plane, all valid cells are shadowed
    if u_up <= 0.0:
        shadow_mask[valid_mask] = True
        return illum_mask, shadow_mask, unknown_mask, partial_cov_mask

    # Ray step components in pixel and height units
    # In standard image coordinates: x is East (column +), y is North (row -)
    step_distance_m = resolution_m * step_multiplier
    d_col = (u_east * step_distance_m) / resolution_m
    d_row = (-u_north * step_distance_m) / resolution_m
    d_z = u_up * step_distance_m

    min_required_steps = (
        int(np.ceil(required_eval_distance_m / step_distance_m))
        if required_eval_distance_m is not None
        else 0
    )

    rows, cols = np.where(valid_mask)

    for r_idx, c_idx in zip(rows, cols, strict=False):
        z_start = elevation_grid[r_idx, c_idx] + z_epsilon_m
        is_shadowed = False
        encountered_nodata = False
        exited_prematurely = False

        for step in range(1, max_steps + 1):
            curr_row = r_idx + step * d_row
            curr_col = c_idx + step * d_col
            curr_z = z_start + step * d_z

            grid_r = int(round(curr_row))
            grid_c = int(round(curr_col))

            # Ray exited DEM boundary
            if grid_r < 0 or grid_r >= height or grid_c < 0 or grid_c >= width:
                if (
                    boundary_policy == RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN
                    and min_required_steps > 0
                    and step < min_required_steps
                ):
                    exited_prematurely = True
                break

            terrain_z = elevation_grid[grid_r, grid_c]
            if np.isnan(terrain_z) or terrain_z <= -9999.0:
                if nodata_policy == RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN:
                    encountered_nodata = True
                continue

            # Check obstruction
            if terrain_z > curr_z:
                is_shadowed = True
                break

        # Scientific decision logic
        if is_shadowed:
            shadow_mask[r_idx, c_idx] = True
        elif encountered_nodata:
            # Traversed unmodelled/missing terrain without a confirmed obstruction
            unknown_mask[r_idx, c_idx] = True
        elif exited_prematurely:
            # Exited DEM boundary before required domain coverage was satisfied
            unknown_mask[r_idx, c_idx] = True
            partial_cov_mask[r_idx, c_idx] = True
        else:
            # Confirmed unobstructed over entire required domain
            illum_mask[r_idx, c_idx] = True

    return illum_mask, shadow_mask, unknown_mask, partial_cov_mask
