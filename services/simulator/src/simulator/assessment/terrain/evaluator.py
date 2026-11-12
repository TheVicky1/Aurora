"""Footprint-wide terrain suitability evaluator for Project Aurora Gate G6."""

from __future__ import annotations

import numpy as np

from simulator.assessment.candidate.models import LandingFootprint
from simulator.assessment.contracts import FootprintShape, FootprintTerrainStatistics


class FootprintTerrainEvaluator:
    """Evaluates slope, roughness, and data coverage across an entire landing footprint."""

    def evaluate(
        self,
        elevation_raster: np.ndarray,
        pixel_size_m: float,
        footprint: LandingFootprint,
        slope_threshold_deg: float = 10.0,
        vertical_uncertainty_m: float | None = None,
    ) -> FootprintTerrainStatistics:
        """Alias for evaluate_grid accepting elevation_raster and pixel_size_m."""
        return self.evaluate_grid(
            elevation_grid=elevation_raster,
            resolution_m=pixel_size_m,
            footprint=footprint,
            slope_threshold_deg=slope_threshold_deg,
            vertical_uncertainty_m=vertical_uncertainty_m,
        )

    def evaluate_grid(
        self,
        elevation_grid: np.ndarray,
        resolution_m: float,
        footprint: LandingFootprint,
        slope_threshold_deg: float = 10.0,
        vertical_uncertainty_m: float | None = None,
    ) -> FootprintTerrainStatistics:
        """Calculate footprint-wide terrain slope, roughness, and coverage metrics."""
        if elevation_grid.ndim != 2:
            raise ValueError("elevation_grid must be a 2D numpy array.")
        height, width = elevation_grid.shape
        if height < 3 or width < 3:
            raise ValueError("elevation_grid dimensions must be at least 3x3 to evaluate slopes.")
        if resolution_m <= 0.0:
            raise ValueError("resolution_m must be strictly positive.")

        # 1. Apply footprint mask (circular or rectangular within the provided grid)
        # Center of grid is (height // 2, width // 2)
        cy = (height - 1) / 2.0
        cx = (width - 1) / 2.0
        y_indices, x_indices = np.indices((height, width))
        # Decreasing row indices (towards row 0 / North) are positive northward
        dy_m = (cy - y_indices) * resolution_m
        dx_m = (x_indices - cx) * resolution_m

        if footprint.shape == FootprintShape.CIRCULAR:
            assert footprint.radius_m is not None
            dist_m = np.sqrt(dx_m**2 + dy_m**2)
            footprint_mask = dist_m <= footprint.radius_m
        else:
            assert footprint.width_m is not None and footprint.length_m is not None
            half_w = footprint.width_m / 2.0
            half_l = footprint.length_m / 2.0
            az_rad = np.radians(footprint.orientation_azimuth_deg)
            cos_az = np.cos(az_rad)
            sin_az = np.sin(az_rad)
            # Rotate planar metric offsets into footprint body coordinate frame
            x_prime = dx_m * cos_az - dy_m * sin_az
            y_prime = dx_m * sin_az + dy_m * cos_az
            footprint_mask = (np.abs(x_prime) <= half_w) & (np.abs(y_prime) <= half_l)

        # Expected nominal cell count for the full physical footprint
        nominal_cell_count = max(1, int(round(footprint.area_m2 / (resolution_m**2))))
        in_raster_cells = int(np.sum(footprint_mask))
        if in_raster_cells == 0:
            # Fallback if footprint is smaller than 1 cell: evaluate center cell
            footprint_mask[int(round(cy)), int(round(cx))] = True
            in_raster_cells = 1

        # Denominator must account for the full footprint, including unobserved areas outside raster
        total_cells = max(in_raster_cells, nominal_cell_count)

        # 2. Extract valid terrain cells (filter out NaN and NoData <= -9999.0)
        elev_fp = elevation_grid[footprint_mask]
        valid_mask = ~np.isnan(elev_fp) & (elev_fp > -9999.0)
        valid_cells = int(np.sum(valid_mask))
        missing_cells = total_cells - valid_cells
        coverage_fraction = valid_cells / total_cells

        if valid_cells == 0:
            # Entire footprint is unknown/missing data
            return FootprintTerrainStatistics(
                mean_slope_deg=0.0,
                max_slope_deg=0.0,
                p95_slope_deg=0.0,
                p50_slope_deg=0.0,
                fraction_below_slope_threshold=0.0,
                mean_roughness_m=0.0,
                max_roughness_m=0.0,
                total_footprint_cells=total_cells,
                valid_terrain_cells=0,
                missing_terrain_cells=total_cells,
                terrain_coverage_fraction=0.0,
                vertical_uncertainty_m=vertical_uncertainty_m,
            )

        # 3. Compute central-difference slope field across entire grid
        # Note: elevation_grid must be in a metric planar projection (e.g. IAU Lunar South Pole
        # Stereographic) with coordinates dx, dy in meters to ensure geometrically accurate slopes.
        clean_grid = np.where(
            (~np.isnan(elevation_grid)) & (elevation_grid > -9999.0),
            elevation_grid,
            np.nan,
        )
        gy, gx = np.gradient(clean_grid, resolution_m, resolution_m)
        slope_rad = np.arctan(np.sqrt(gx**2 + gy**2))
        slope_deg_grid = np.degrees(slope_rad)

        # Extract slopes within footprint for valid elevation cells
        slope_fp = slope_deg_grid[footprint_mask]
        valid_slopes = slope_fp[valid_mask]
        # Remove any NaN gradient artifacts caused by boundary or missing cells
        clean_slopes = valid_slopes[~np.isnan(valid_slopes)]

        if len(clean_slopes) == 0:
            # Gradient could not be computed (e.g. isolated cell surrounded by NaNs).
            # Slope data is completely unavailable; do not report false flat terrain.
            return FootprintTerrainStatistics(
                mean_slope_deg=0.0,
                max_slope_deg=0.0,
                p95_slope_deg=0.0,
                p50_slope_deg=0.0,
                fraction_below_slope_threshold=0.0,
                mean_roughness_m=0.0,
                max_roughness_m=0.0,
                total_footprint_cells=total_cells,
                valid_terrain_cells=0,
                missing_terrain_cells=total_cells,
                terrain_coverage_fraction=0.0,
                vertical_uncertainty_m=vertical_uncertainty_m,
            )

        mean_slope = float(np.mean(clean_slopes))
        max_slope = float(np.max(clean_slopes))
        p95_slope = float(np.percentile(clean_slopes, 95))
        p50_slope = float(np.median(clean_slopes))
        fraction_below = float(np.mean(clean_slopes <= slope_threshold_deg))

        # 4. Compute terrain roughness:
        # - True Residual RMS Roughness: sqrt(mean((Z - Z_median)^2))
        # - Mean Absolute Deviation (MAD) Roughness: mean(|Z - Z_median|)
        valid_elev = elev_fp[valid_mask]
        elev_residuals = valid_elev - np.median(valid_elev)
        rms_roughness = float(np.sqrt(np.mean(elev_residuals**2)))
        mad_roughness = float(np.mean(np.abs(elev_residuals)))
        max_roughness = float(np.max(np.abs(elev_residuals)))

        return FootprintTerrainStatistics(
            mean_slope_deg=round(mean_slope, 3),
            max_slope_deg=round(max_slope, 3),
            p95_slope_deg=round(p95_slope, 3),
            p50_slope_deg=round(p50_slope, 3),
            fraction_below_slope_threshold=round(fraction_below, 4),
            mean_roughness_m=round(rms_roughness, 3),
            mad_roughness_m=round(mad_roughness, 3),
            max_roughness_m=round(max_roughness, 3),
            total_footprint_cells=total_cells,
            valid_terrain_cells=valid_cells,
            missing_terrain_cells=missing_cells,
            terrain_coverage_fraction=round(coverage_fraction, 4),
            vertical_uncertainty_m=vertical_uncertainty_m,
        )
