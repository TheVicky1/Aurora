"""Footprint-wide illumination suitability evaluator for Project Aurora Gate G6."""

from __future__ import annotations

from typing import Any

import numpy as np

from simulator.assessment.contracts import (
    FootprintIlluminationStatistics,
    FootprintShape,
)
from simulator.geodesy.polar_stereographic import forward_polar_stereographic
from simulator.simulation.contracts import (
    G6HandoffBundle,
    SpatialShadowMapResult,
    TemporalIlluminationResult,
)


class FootprintIlluminationEvaluator:
    """Consumes G5 simulation contracts to aggregate illumination statistics for a footprint."""

    def evaluate(
        self,
        illumination_data: G6HandoffBundle | TemporalIlluminationResult,
        footprint: Any = None,
        min_illumination_threshold: float = 0.50,
        spatial_shadow_map: SpatialShadowMapResult | None = None,
    ) -> FootprintIlluminationStatistics:
        """Evaluate illumination statistics from G6HandoffBundle or TemporalIlluminationResult."""
        if isinstance(illumination_data, G6HandoffBundle):
            return self.evaluate_bundle(
                g6_bundle=illumination_data,
                footprint=footprint,
                min_illumination_threshold=min_illumination_threshold,
                spatial_shadow_map=spatial_shadow_map,
            )
        elif isinstance(illumination_data, TemporalIlluminationResult):
            return self.evaluate_temporal(
                temporal_result=illumination_data,
                footprint=footprint,
                min_illumination_threshold=min_illumination_threshold,
                spatial_shadow_map=spatial_shadow_map,
            )
        raise TypeError(f"Unsupported illumination input: {type(illumination_data)}")

    def evaluate_bundle(
        self,
        g6_bundle: G6HandoffBundle,
        footprint: Any = None,
        min_illumination_threshold: float = 0.50,
        spatial_shadow_map: SpatialShadowMapResult | None = None,
    ) -> FootprintIlluminationStatistics:
        """Extract and aggregate footprint illumination statistics from a G5 handoff bundle."""
        temp = g6_bundle.temporal_analysis
        psr = g6_bundle.psr_analysis

        if temp is None:
            # No temporal simulation performed or available
            return FootprintIlluminationStatistics(
                mean_illumination_fraction=0.0,
                min_illumination_fraction=0.0,
                max_continuous_darkness_seconds=0.0,
                fraction_meeting_illum_threshold=0.0,
                persistent_shadow_cell_fraction=0.0,
                intermittent_cell_fraction=0.0,
                total_temporal_samples=0,
                valid_temporal_samples=0,
                temporal_coverage_fraction=0.0,
                psr_candidate_present=False,
                psr_classification="NOT_EVALUATED",
                is_spatial_footprint_resolved=False,
                spatial_footprint_coverage_fraction=0.0,
                spatial_correspondence_notes=(
                    "No temporal simulation data available in handoff bundle.",
                ),
            )

        return self.evaluate_temporal(
            temporal_result=temp,
            footprint=footprint,
            min_illumination_threshold=min_illumination_threshold,
            spatial_shadow_map=spatial_shadow_map,
            psr_candidate_present=psr.is_psr_candidate if psr is not None else False,
            psr_classification=str(psr.classification) if psr is not None else "NOT_EVALUATED",
        )

    def evaluate_temporal(
        self,
        temporal_result: TemporalIlluminationResult,
        footprint: Any = None,
        min_illumination_threshold: float = 0.50,
        spatial_shadow_map: SpatialShadowMapResult | None = None,
        psr_candidate_present: bool = False,
        psr_classification: str = "NOT_EVALUATED",
    ) -> FootprintIlluminationStatistics:
        """Evaluate illumination metrics directly from TemporalIlluminationResult."""
        total_samples = temporal_result.sample_count
        valid_samples = temporal_result.valid_sample_count
        cov_fraction = temporal_result.coverage_fraction

        if valid_samples == 0:
            return FootprintIlluminationStatistics(
                mean_illumination_fraction=0.0,
                min_illumination_fraction=0.0,
                max_continuous_darkness_seconds=0.0,
                fraction_meeting_illum_threshold=0.0,
                persistent_shadow_cell_fraction=0.0,
                intermittent_cell_fraction=0.0,
                total_temporal_samples=total_samples,
                valid_temporal_samples=0,
                temporal_coverage_fraction=0.0,
                psr_candidate_present=psr_candidate_present,
                psr_classification=psr_classification,
                is_spatial_footprint_resolved=False,
                spatial_footprint_coverage_fraction=0.0,
                spatial_correspondence_notes=("No valid temporal samples available.",),
            )

        mean_illum = temporal_result.illumination_percentage / 100.0

        longest_dark_s = (
            temporal_result.longest_continuous_darkness.duration_seconds
            if temporal_result.longest_continuous_darkness is not None
            else 0.0
        )

        # Spatial shadow map distribution across footprint
        if spatial_shadow_map is not None:
            is_spatial_resolved = True
            notes_list: list[str] = ["Spatial shadow map evaluated across footprint."]

            if footprint is not None and hasattr(footprint, "shape"):
                # 1. Georeferencing and CRS alignment verification
                map_crs = spatial_shadow_map.provenance.terrain_crs
                if hasattr(footprint, "crs") and footprint.crs and map_crs != footprint.crs:
                    is_spatial_resolved = False
                    notes_list.append(
                        f"CRS alignment mismatch: shadow map has '{map_crs}' vs footprint "
                        f"'{footprint.crs}'. Footprint spatial resolution rejected."
                    )

                min_x, min_y, max_x, max_y = spatial_shadow_map.bounds_m
                height = spatial_shadow_map.height
                width = spatial_shadow_map.width

                # Establish candidate origin in planar metric coordinates
                x0: float | None = None
                y0: float | None = None
                if hasattr(footprint, "center_latitude_deg") and hasattr(
                    footprint, "center_longitude_deg"
                ):
                    try:
                        x_proj, y_proj = forward_polar_stereographic(
                            latitude_deg=footprint.center_latitude_deg,
                            longitude_deg=footprint.center_longitude_deg,
                        )
                        if (min_x <= x_proj <= max_x) and (min_y <= y_proj <= max_y):
                            x0 = x_proj
                            y0 = y_proj
                    except Exception:
                        pass

                if (
                    x0 is None
                    and (min_x < 0.0 < max_x)
                    and (min_y < 0.0 < max_y)
                    and abs(min_x + max_x) < 1.0
                    and abs(min_y + max_y) < 1.0
                ):
                    # Verified site-centered local coordinate system
                    x0 = 0.0
                    y0 = 0.0

                if x0 is None or y0 is None:
                    is_spatial_resolved = False
                    x0 = (min_x + max_x) / 2.0
                    y0 = (min_y + max_y) / 2.0
                    notes_list.append(
                        f"Alignment incomplete: shadow map bounds {spatial_shadow_map.bounds_m} "
                        "do not contain candidate footprint center in map CRS."
                    )

                # 2. Footprint boundary bounds encompassment check
                if footprint.shape == FootprintShape.CIRCULAR and footprint.radius_m is not None:
                    reach_m = footprint.radius_m
                elif (
                    footprint.shape == FootprintShape.RECTANGULAR
                    and footprint.width_m is not None
                    and footprint.length_m is not None
                ):
                    reach_m = float(
                        np.sqrt((footprint.width_m / 2.0) ** 2 + (footprint.length_m / 2.0) ** 2)
                    )
                else:
                    reach_m = 0.0

                cy = (height - 1) / 2.0
                cx = (width - 1) / 2.0

                if (
                    (x0 - reach_m) < (min_x - 1e-3)
                    or (x0 + reach_m) > (max_x + 1e-3)
                    or (y0 - reach_m) < (min_y - 1e-3)
                    or (y0 + reach_m) > (max_y + 1e-3)
                ):
                    is_spatial_resolved = False
                    notes_list.append(
                        f"Alignment incomplete: shadow map bounds {spatial_shadow_map.bounds_m} "
                        f"do not contain footprint boundary (reach: {reach_m:.1f}m)."
                    )

                # 3. Explicit georeferenced coordinate grids
                col_coords_x = np.linspace(
                    min_x + 0.5 * (max_x - min_x) / width,
                    max_x - 0.5 * (max_x - min_x) / width,
                    width,
                )
                row_coords_y = np.linspace(
                    max_y - 0.5 * (max_y - min_y) / height,
                    min_y + 0.5 * (max_y - min_y) / height,
                    height,
                )
                x_grid, y_grid = np.meshgrid(col_coords_x, row_coords_y)
                dx_m = x_grid - x0
                dy_m = y_grid - y0

                if footprint.shape == FootprintShape.CIRCULAR and footprint.radius_m is not None:
                    fp_mask = np.sqrt(dx_m**2 + dy_m**2) <= footprint.radius_m
                elif (
                    footprint.shape == FootprintShape.RECTANGULAR
                    and footprint.width_m is not None
                    and footprint.length_m is not None
                ):
                    half_w = footprint.width_m / 2.0
                    half_l = footprint.length_m / 2.0
                    az_rad = np.radians(footprint.orientation_azimuth_deg)
                    cos_az = np.cos(az_rad)
                    sin_az = np.sin(az_rad)
                    x_prime = dx_m * cos_az - dy_m * sin_az
                    y_prime = dx_m * sin_az + dy_m * cos_az
                    fp_mask = (np.abs(x_prime) <= half_w) & (np.abs(y_prime) <= half_l)
                else:
                    fp_mask = np.ones((height, width), dtype=bool)

                total_fp_cells = int(np.sum(fp_mask))
                if total_fp_cells == 0:
                    fp_mask[int(round(cy)), int(round(cx))] = True
                    total_fp_cells = 1

                illum_grid = np.array(spatial_shadow_map.illumination_mask, dtype=bool)
                shadow_grid = np.array(spatial_shadow_map.shadow_mask, dtype=bool)
                unknown_grid = np.array(spatial_shadow_map.unknown_mask, dtype=bool)

                fp_illum = int(np.sum(illum_grid & fp_mask))
                fp_shadow = int(np.sum(shadow_grid & fp_mask))
                fp_unknown = int(np.sum(unknown_grid & fp_mask))
                fp_known = fp_illum + fp_shadow

                spatial_cov_frac = fp_known / total_fp_cells if total_fp_cells > 0 else 0.0
                persistent_shadow_cell_frac = (
                    fp_shadow / total_fp_cells if total_fp_cells > 0 else 0.0
                )
                intermittent_cell_frac = max(
                    0.0, 1.0 - persistent_shadow_cell_frac - (fp_unknown / total_fp_cells)
                )

                # Fail-closed: unknown cells are NEVER counted as illuminated
                spatial_illum_frac = fp_illum / total_fp_cells if total_fp_cells > 0 else 0.0
                min_illum = min(mean_illum, spatial_illum_frac)
                fraction_meeting_thresh = (
                    spatial_illum_frac if mean_illum >= min_illumination_threshold else 0.0
                )

                if fp_unknown > 0:
                    notes_list.append(
                        f"Fail-closed accounting: {fp_unknown} unknown/uncovered cells detected "
                        f"inside footprint."
                    )
            else:
                total_map_cells = spatial_shadow_map.width * spatial_shadow_map.height
                if total_map_cells > 0:
                    shadow_cells = spatial_shadow_map.shadowed_cell_count
                    illum_cells = spatial_shadow_map.illuminated_cell_count
                    unknown_cells = (
                        spatial_shadow_map.unknown_cell_count
                        + spatial_shadow_map.partial_coverage_cell_count
                    )
                    known_cells = total_map_cells - unknown_cells

                    spatial_cov_frac = known_cells / total_map_cells
                    persistent_shadow_cell_frac = shadow_cells / total_map_cells
                    intermittent_cell_frac = max(
                        0.0,
                        1.0 - persistent_shadow_cell_frac - (unknown_cells / total_map_cells),
                    )

                    spatial_illum_frac = illum_cells / total_map_cells
                    min_illum = min(mean_illum, spatial_illum_frac)
                    fraction_meeting_thresh = (
                        spatial_illum_frac if mean_illum >= min_illumination_threshold else 0.0
                    )
                    if unknown_cells > 0:
                        notes_list.append(
                            f"Fail-closed accounting: {unknown_cells} unknown/partial cells "
                            f"excluded from illuminated count."
                        )
                else:
                    spatial_cov_frac = 0.0
                    persistent_shadow_cell_frac = 0.0
                    intermittent_cell_frac = 0.0
                    min_illum = 0.0
                    fraction_meeting_thresh = 0.0
            notes = tuple(notes_list)
        else:
            is_spatial_resolved = False
            spatial_cov_frac = cov_fraction
            persistent_shadow_cell_frac = 0.0
            intermittent_cell_frac = 0.0
            min_illum = mean_illum
            fraction_meeting_thresh = 1.0 if mean_illum >= min_illumination_threshold else 0.0
            notes = (
                "Temporal illumination simulation evaluated at candidate center point. "
                "Spatial variation across footprint boundary is unresolved without "
                "spatial shadow map.",
            )

        return FootprintIlluminationStatistics(
            mean_illumination_fraction=round(mean_illum, 4),
            min_illumination_fraction=round(min_illum, 4),
            max_continuous_darkness_seconds=round(longest_dark_s, 1),
            fraction_meeting_illum_threshold=round(fraction_meeting_thresh, 4),
            persistent_shadow_cell_fraction=round(persistent_shadow_cell_frac, 4),
            intermittent_cell_fraction=round(intermittent_cell_frac, 4),
            total_temporal_samples=total_samples,
            valid_temporal_samples=valid_samples,
            temporal_coverage_fraction=round(cov_fraction, 4),
            psr_candidate_present=psr_candidate_present,
            psr_classification=psr_classification,
            is_spatial_footprint_resolved=is_spatial_resolved,
            spatial_footprint_coverage_fraction=round(spatial_cov_frac, 4),
            spatial_correspondence_notes=notes,
        )
