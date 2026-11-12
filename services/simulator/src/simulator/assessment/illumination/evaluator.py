"""Footprint-wide illumination suitability evaluator for Project Aurora Gate G6."""

from __future__ import annotations

from typing import Any

from simulator.assessment.contracts import FootprintIlluminationStatistics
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
                min_illumination_threshold=min_illumination_threshold,
            )
        elif isinstance(illumination_data, TemporalIlluminationResult):
            return self.evaluate_temporal(
                temporal_result=illumination_data,
                min_illumination_threshold=min_illumination_threshold,
            )
        raise TypeError(f"Unsupported illumination input: {type(illumination_data)}")

    def evaluate_bundle(
        self,
        g6_bundle: G6HandoffBundle,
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
            )

        return self.evaluate_temporal(
            temporal_result=temp,
            min_illumination_threshold=min_illumination_threshold,
            spatial_shadow_map=spatial_shadow_map,
            psr_candidate_present=psr.is_psr_candidate if psr is not None else False,
            psr_classification=str(psr.classification) if psr is not None else "NOT_EVALUATED",
        )

    def evaluate_temporal(
        self,
        temporal_result: TemporalIlluminationResult,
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
            )

        mean_illum = temporal_result.illumination_percentage / 100.0

        longest_dark_s = (
            temporal_result.longest_continuous_darkness.duration_seconds
            if temporal_result.longest_continuous_darkness is not None
            else 0.0
        )

        # Spatial shadow map distribution across footprint if provided
        persistent_shadow_cell_frac = 0.0
        intermittent_cell_frac = 0.0
        min_illum = mean_illum
        fraction_meeting_thresh = 1.0 if mean_illum >= min_illumination_threshold else 0.0

        if spatial_shadow_map is not None:
            total_map_cells = spatial_shadow_map.width * spatial_shadow_map.height
            if total_map_cells > 0:
                shadow_cells = spatial_shadow_map.shadowed_cell_count
                illum_cells = spatial_shadow_map.illuminated_cell_count
                persistent_shadow_cell_frac = shadow_cells / total_map_cells
                intermittent_cell_frac = 1.0 - persistent_shadow_cell_frac
                min_illum = min(mean_illum, illum_cells / total_map_cells)
                fraction_meeting_thresh = (
                    illum_cells / total_map_cells
                    if mean_illum >= min_illumination_threshold
                    else 0.0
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
        )
