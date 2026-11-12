"""Permanently Shadowed Region (PSR) candidate analysis and persistence classification."""

from __future__ import annotations

from simulator.simulation.contracts import (
    PsrAnalysisResult,
    PsrClassification,
    SimulationProvenance,
    TemporalIlluminationResult,
)

# Minimum requirements for evidence-based scientific PSR classification
_DEFAULT_MIN_COVERAGE_FRACTION = 0.85
_DEFAULT_MIN_OBSERVATION_SECONDS = 86_400.0  # 24 hours minimum observation


class PsrCandidateAnalyzer:
    """Analyzes temporal illumination histories to identify candidate PSRs."""

    def __init__(
        self,
        min_coverage_fraction: float = _DEFAULT_MIN_COVERAGE_FRACTION,
        min_observation_seconds: float = _DEFAULT_MIN_OBSERVATION_SECONDS,
    ) -> None:
        self._min_coverage = min_coverage_fraction
        self._min_duration = min_observation_seconds

    def analyze(self, temporal_result: TemporalIlluminationResult) -> PsrAnalysisResult:
        """Classify PSR candidacy based on temporal persistence, coverage, and interval duration."""
        tot_duration = temporal_result.total_duration_seconds
        cov_fraction = temporal_result.coverage_fraction
        valid_count = temporal_result.valid_sample_count
        shadow_count = temporal_result.shadowed_sample_count
        illum_count = temporal_result.illuminated_sample_count

        longest_dark_s = (
            temporal_result.longest_continuous_darkness.duration_seconds
            if temporal_result.longest_continuous_darkness is not None
            else 0.0
        )

        provenance = SimulationProvenance(
            terrain_dataset_id=temporal_result.provenance.terrain_dataset_id,
            terrain_crs=temporal_result.provenance.terrain_crs,
            coordinate_frame=temporal_result.provenance.coordinate_frame,
            kernel_manifest_id=temporal_result.provenance.kernel_manifest_id,
            calculation_epoch_utc=temporal_result.start_utc,
            calculation_method="EVIDENCE_BASED_PERSISTENCE_CLASSIFICATION",
            horizontal_resolution_m=temporal_result.provenance.horizontal_resolution_m,
        )

        # 1. Fail closed on inadequate observation duration or data gaps
        if tot_duration < self._min_duration:
            rationale = (
                f"Observation interval ({tot_duration:.0f}s) is shorter than minimum required "
                f"scientific baseline ({self._min_duration:.0f}s)."
            )
            return PsrAnalysisResult(
                observer_lat_deg=temporal_result.observer_lat_deg,
                observer_lon_deg=temporal_result.observer_lon_deg,
                start_utc=temporal_result.start_utc,
                end_utc=temporal_result.end_utc,
                total_duration_seconds=tot_duration,
                sample_count=temporal_result.sample_count,
                valid_sample_count=valid_count,
                shadow_sample_count=shadow_count,
                shadow_persistence_pct=temporal_result.shadow_percentage,
                longest_darkness_seconds=longest_dark_s,
                temporal_coverage_fraction=cov_fraction,
                classification=PsrClassification.INSUFFICIENT_TEMPORAL_COVERAGE,
                classification_rationale=rationale,
                confidence_score=0.0,
                is_psr_candidate=False,
                provenance=provenance,
            )

        if cov_fraction < self._min_coverage:
            rationale = (
                f"Temporal valid data coverage ({cov_fraction * 100.0:.1f}%) is below the "
                f"required minimum ({self._min_coverage * 100.0:.1f}%)."
            )
            return PsrAnalysisResult(
                observer_lat_deg=temporal_result.observer_lat_deg,
                observer_lon_deg=temporal_result.observer_lon_deg,
                start_utc=temporal_result.start_utc,
                end_utc=temporal_result.end_utc,
                total_duration_seconds=tot_duration,
                sample_count=temporal_result.sample_count,
                valid_sample_count=valid_count,
                shadow_sample_count=shadow_count,
                shadow_persistence_pct=temporal_result.shadow_percentage,
                longest_darkness_seconds=longest_dark_s,
                temporal_coverage_fraction=cov_fraction,
                classification=PsrClassification.INSUFFICIENT_TEMPORAL_COVERAGE,
                classification_rationale=rationale,
                confidence_score=0.0,
                is_psr_candidate=False,
                provenance=provenance,
            )

        shadow_pct = temporal_result.shadow_percentage

        # 2. Strict evidence-based persistence classifications
        # Canonical synodic lunar month ~29.53 days = 2,551,443 seconds
        synodic_month_s = 29.530589 * 86_400.0
        confidence = min(1.0, cov_fraction * min(1.0, tot_duration / synodic_month_s))

        if shadow_pct >= 99.9 and illum_count == 0:
            classification = PsrClassification.OBSERVED_PERSISTENT_SHADOW
            is_cand = True
            rationale = (
                f"Observed 100% terrain darkness ({shadow_count}/{valid_count} valid samples) "
                f"over {tot_duration / 86400.0:.2f} days."
            )
        elif shadow_pct >= 90.0:
            classification = PsrClassification.HIGH_SHADOW_PERSISTENCE
            is_cand = False
            rationale = (
                f"High shadow persistence ({shadow_pct:.1f}%), but intermittent direct sunlight "
                f"detected ({illum_count} samples)."
            )
        elif shadow_pct >= 10.0:
            classification = PsrClassification.INTERMITTENT_ILLUMINATION
            is_cand = False
            rationale = (
                f"Intermittent diurnal illumination observed (shadow: {shadow_pct:.1f}%, "
                f"daylight: {temporal_result.illumination_percentage:.1f}%)."
            )
        else:
            classification = PsrClassification.REGULAR_ILLUMINATION
            is_cand = False
            rationale = (
                f"Regular solar illumination observed "
                f"({temporal_result.illumination_percentage:.1f}% daylight)."
            )

        return PsrAnalysisResult(
            observer_lat_deg=temporal_result.observer_lat_deg,
            observer_lon_deg=temporal_result.observer_lon_deg,
            start_utc=temporal_result.start_utc,
            end_utc=temporal_result.end_utc,
            total_duration_seconds=tot_duration,
            sample_count=temporal_result.sample_count,
            valid_sample_count=valid_count,
            shadow_sample_count=shadow_count,
            shadow_persistence_pct=shadow_pct,
            longest_darkness_seconds=longest_dark_s,
            temporal_coverage_fraction=cov_fraction,
            classification=classification,
            classification_rationale=rationale,
            confidence_score=round(confidence, 4),
            is_psr_candidate=is_cand,
            provenance=provenance,
        )
