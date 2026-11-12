"""Footprint-wide illumination suitability evaluator for Project Aurora Gate G6."""

from __future__ import annotations

from typing import Any

import numpy as np

from simulator.assessment.contracts import (
    FootprintIlluminationStatistics,
    FootprintShape,
)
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
    ) -> FootprintIlluminationStatistics:
        """Evaluate illumination statistics from G6HandoffBundle or TemporalIlluminationResult."""
        if isinstance(illumination_data, G6HandoffBundle):
            return self.evaluate_bundle(
                g6_bundle=illumination_data,
                footprint=footprint,
                min_illumination_threshold=min_illumination_threshold,
            )
        elif isinstance(illumination_data, TemporalIlluminationResult):
            return self.evaluate_temporal(
                temporal_result=illumination_data,
                footprint=footprint,
                min_illumination_threshold=min_illumination_threshold,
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
                height = spatial_shadow_map.height
                width = spatial_shadow_map.width
                res = spatial_shadow_map.resolution_m
                cy = (height - 1) / 2.0
                cx = (width - 1) / 2.0
                y_idx, x_idx = np.indices((height, width))
                dy_m = (y_idx - cy) * res
                dx_m = (x_idx - cx) * res

                if footprint.shape == FootprintShape.CIRCULAR and footprint.radius_m is not None:
                    fp_mask = np.sqrt(dx_m**2 + dy_m**2) <= footprint.radius_m
                elif (
                    footprint.shape == FootprintShape.RECTANGULAR
                    and footprint.width_m is not None
                    and footprint.length_m is not None
                ):
                    fp_mask = (np.abs(dx_m) <= footprint.width_m / 2.0) & (
                        np.abs(dy_m) <= footprint.length_m / 2.0
                    )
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
