"""Spatial shadow and illumination computation engine."""

from __future__ import annotations

import numpy as np

from simulator.geometry.contracts import SunTerrainVectorResult
from simulator.simulation.contracts import (
    RaycastBoundaryPolicy,
    RaycastNoDataPolicy,
    ShadowComputationMethod,
    SimulationConfigurationError,
    SimulationProvenance,
    SpatialShadowMapResult,
)
from simulator.simulation.shadow.raycaster import compute_raycast_shadow_mask


class SpatialShadowEngine:
    """Computes high-resolution spatial shadow and illumination masks."""

    def compute_shadow_map(
        self,
        elevation_grid: np.ndarray,
        bounds_m: tuple[float, float, float, float],  # (min_x, min_y, max_x, max_y)
        resolution_m: float,
        sun_vector: SunTerrainVectorResult,
        method: ShadowComputationMethod = ShadowComputationMethod.TERRAIN_RAYCAST,
        dataset_id: str = "G3_DEM",
        crs: str = "IAU_2015:30100",
        required_eval_distance_m: float | None = None,
        boundary_policy: RaycastBoundaryPolicy = RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN,
        nodata_policy: RaycastNoDataPolicy = RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
    ) -> SpatialShadowMapResult:
        """Compute spatial shadow map for a regional elevation grid."""
        if elevation_grid.ndim != 2:
            raise SimulationConfigurationError("elevation_grid must be a 2D numpy array.")
        height, width = elevation_grid.shape
        if height == 0 or width == 0:
            raise SimulationConfigurationError("elevation_grid dimensions must be non-zero.")
        if resolution_m <= 0:
            raise SimulationConfigurationError("resolution_m must be strictly positive.")

        u_local = sun_vector.sun_direction_local_enu

        illum, shadow, unknown, partial_cov = compute_raycast_shadow_mask(
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            sun_dir_local=u_local,
            required_eval_distance_m=required_eval_distance_m,
            boundary_policy=boundary_policy,
            nodata_policy=nodata_policy,
        )

        illum_count = int(np.sum(illum))
        shadow_count = int(np.sum(shadow))
        unknown_count = int(np.sum(unknown))
        partial_cov_count = int(np.sum(partial_cov))

        provenance = SimulationProvenance(
            terrain_dataset_id=dataset_id,
            terrain_crs=crs,
            coordinate_frame=sun_vector.reference_frame,
            kernel_manifest_id=sun_vector.kernel_manifest_id,
            calculation_epoch_utc=sun_vector.epoch_utc,
            calculation_method=str(method),
            horizontal_resolution_m=resolution_m,
        )

        return SpatialShadowMapResult(
            epoch_utc=sun_vector.epoch_utc,
            bounds_m=bounds_m,
            width=width,
            height=height,
            resolution_m=resolution_m,
            solar_elevation_deg=sun_vector.solar_elevation_deg,
            solar_azimuth_deg=sun_vector.solar_azimuth_deg,
            azimuth_defined=sun_vector.azimuth_defined,
            illumination_mask=tuple(tuple(bool(x) for x in row) for row in illum),
            shadow_mask=tuple(tuple(bool(x) for x in row) for row in shadow),
            unknown_mask=tuple(tuple(bool(x) for x in row) for row in unknown),
            illuminated_cell_count=illum_count,
            shadowed_cell_count=shadow_count,
            unknown_cell_count=unknown_count,
            partial_coverage_cell_count=partial_cov_count,
            boundary_policy=boundary_policy,
            nodata_policy=nodata_policy,
            method=method,
            provenance=provenance,
        )
