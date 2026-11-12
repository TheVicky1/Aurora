"""Two-stage landing-site suitability assessment and explainable scoring engine."""

from __future__ import annotations

from datetime import UTC, datetime

from simulator.assessment.candidate.models import (
    CandidateSite,
    FootprintShape,
    LandingFootprint,
)
from simulator.assessment.contracts import (
    AssessmentOutcome,
    AssessmentProvenance,
    AssessmentUncertaintyState,
    CandidateAssessmentResult,
    ConstraintEvaluationResult,
    ConstraintEvaluationStatus,
    ConstraintSeverity,
    CriterionScore,
    FootprintIlluminationStatistics,
    FootprintTerrainStatistics,
    ScoringCriterionId,
)
from simulator.assessment.mission.profile import MissionConstraint, MissionProfile
from simulator.assessment.scoring.normalizers import (
    normalize_data_confidence_score,
    normalize_illumination_score,
    normalize_roughness_score,
    normalize_shadow_duration_score,
    normalize_slope_score,
)


class SuitabilityScoringEngine:
    """Executes Stage 1 hard-constraint filtering and Stage 2 weighted suitability scoring."""

    def evaluate(
        self,
        candidate_id: str | None = None,
        candidate_name: str | None = None,
        mission_profile: MissionProfile | None = None,
        terrain_stats: FootprintTerrainStatistics | None = None,
        illum_stats: FootprintIlluminationStatistics | None = None,
        candidate: CandidateSite | None = None,
        uncertainty_state: AssessmentUncertaintyState = AssessmentUncertaintyState.UNMODELLED,
        evaluation_timestamp_utc: str | None = None,
    ) -> CandidateAssessmentResult:
        """Evaluate candidate suitability, accepting CandidateSite or explicit metadata."""
        if mission_profile is None:
            raise ValueError("mission_profile is required.")

        if candidate is None:
            if candidate_id is None or candidate_name is None:
                raise ValueError("Must provide either candidate or candidate_id + candidate_name.")
            dummy_fp = LandingFootprint(
                footprint_id=f"FP-{candidate_id}",
                center_latitude_deg=0.0,
                center_longitude_deg=0.0,
                shape=FootprintShape.CIRCULAR,
                radius_m=100.0,
            )
            candidate = CandidateSite(
                candidate_id=candidate_id,
                name=candidate_name,
                latitude_deg=0.0,
                longitude_deg=0.0,
                footprint=dummy_fp,
                terrain_dataset_id="DEFAULT_TERRAIN",
            )

        ts = evaluation_timestamp_utc or datetime.now(UTC).isoformat()
        return self.evaluate_candidate(
            candidate=candidate,
            mission_profile=mission_profile,
            terrain_stats=terrain_stats,
            illum_stats=illum_stats,
            evaluation_timestamp_utc=ts,
        )

    def evaluate_candidate(
        self,
        candidate: CandidateSite,
        mission_profile: MissionProfile,
        terrain_stats: FootprintTerrainStatistics | None,
        illum_stats: FootprintIlluminationStatistics | None,
        evaluation_timestamp_utc: str,
    ) -> CandidateAssessmentResult:
        """Run complete two-stage assessment pipeline on candidate site evidence."""
        # 1. Stage 1: Evaluate all constraints
        effective_constraints = mission_profile.build_effective_constraints()
        constraint_results: list[ConstraintEvaluationResult] = []
        failed_mandatory: list[str] = []
        unknown_mandatory: list[str] = []
        caveats: list[str] = []

        spatial_cov = terrain_stats.terrain_coverage_fraction if terrain_stats is not None else 0.0
        temporal_cov = illum_stats.temporal_coverage_fraction if illum_stats is not None else 0.0

        for constraint in effective_constraints:
            res = self._evaluate_single_constraint(
                constraint=constraint,
                terrain_stats=terrain_stats,
                illum_stats=illum_stats,
            )
            constraint_results.append(res)

            if res.status == ConstraintEvaluationStatus.FAILED:
                if constraint.severity == ConstraintSeverity.MANDATORY:
                    failed_mandatory.append(f"{constraint.name} ({res.rationale})")
                else:
                    caveats.append(f"Preference Warning: {constraint.name} ({res.rationale})")
            elif res.status == ConstraintEvaluationStatus.UNKNOWN:
                if constraint.severity == ConstraintSeverity.MANDATORY:
                    unknown_mandatory.append(f"{constraint.name} ({res.rationale})")
                else:
                    caveats.append(
                        f"Data Warning: {constraint.name} unverified due to missing data."
                    )

        # Check coverage constraints directly
        if spatial_cov < mission_profile.min_terrain_coverage_fraction:
            unknown_mandatory.append(
                f"Terrain data coverage ({spatial_cov * 100:.1f}%) is below mandatory threshold "
                f"({mission_profile.min_terrain_coverage_fraction * 100:.1f}%)."
            )
        if temporal_cov < mission_profile.min_illumination_coverage_fraction:
            unknown_mandatory.append(
                f"Temporal coverage ({temporal_cov * 100:.1f}%) is below mandatory threshold "
                f"({mission_profile.min_illumination_coverage_fraction * 100:.1f}%)."
            )
        if illum_stats is not None:
            has_spatial_map = any(
                "Spatial shadow map evaluated" in note
                for note in illum_stats.spatial_correspondence_notes
            )
            if has_spatial_map:
                if not illum_stats.is_spatial_footprint_resolved:
                    unknown_mandatory.append(
                        "Spatial illumination footprint resolution failed: "
                        + "; ".join(illum_stats.spatial_correspondence_notes)
                    )
                elif (
                    illum_stats.spatial_footprint_coverage_fraction
                    < mission_profile.min_illumination_coverage_fraction
                ):
                    unknown_mandatory.append(
                        f"Spatial illumination footprint coverage "
                        f"({illum_stats.spatial_footprint_coverage_fraction * 100:.1f}%) "
                        f"is below mandatory threshold "
                        f"({mission_profile.min_illumination_coverage_fraction * 100:.1f}%)."
                    )

        # 2. Determine Stage 1 Outcome
        if len(failed_mandatory) > 0:
            outcome = AssessmentOutcome.UNSUITABLE
            is_evaluable = False
            hard_constraints_passed = False
            final_score: float | None = None
        elif len(unknown_mandatory) > 0:
            outcome = AssessmentOutcome.INSUFFICIENT_DATA
            is_evaluable = False
            hard_constraints_passed = False
            final_score = None
        elif len(caveats) > 0 or (illum_stats is not None and illum_stats.psr_candidate_present):
            outcome = AssessmentOutcome.CONDITIONALLY_SUITABLE
            is_evaluable = True
            hard_constraints_passed = True
            if illum_stats is not None and illum_stats.psr_candidate_present:
                caveats.append(
                    f"PSR Proximity Caveat: Intersects {illum_stats.psr_classification}."
                )
        else:
            outcome = AssessmentOutcome.SUITABLE
            is_evaluable = True
            hard_constraints_passed = True

        # 3. Stage 2: Calculate Weighted Suitability Score if candidate is evaluable
        criterion_scores: list[CriterionScore] = []
        if is_evaluable:
            assert terrain_stats is not None and illum_stats is not None
            weights = mission_profile.weights

            # Slope criterion (evaluates 95th percentile slope)
            s_slope = normalize_slope_score(
                observed_slope_deg=terrain_stats.p95_slope_deg,
                max_allowed_slope_deg=mission_profile.max_slope_deg,
            )
            w_slope = weights.slope_weight
            criterion_scores.append(
                CriterionScore(
                    criterion_id=ScoringCriterionId.SLOPE,
                    name="Terrain Slope (p95)",
                    raw_value=terrain_stats.p95_slope_deg,
                    normalized_score=round(s_slope, 4),
                    weight=w_slope,
                    weighted_contribution=round(s_slope * w_slope * 100.0, 2),
                    rationale=(
                        f"p95 slope {terrain_stats.p95_slope_deg:.2f} deg vs "
                        f"max {mission_profile.max_slope_deg:.1f} deg."
                    ),
                )
            )

            # Roughness criterion
            s_rough = normalize_roughness_score(
                observed_roughness_m=terrain_stats.mean_roughness_m,
                max_allowed_roughness_m=mission_profile.max_roughness_m,
            )
            w_rough = weights.roughness_weight
            criterion_scores.append(
                CriterionScore(
                    criterion_id=ScoringCriterionId.ROUGHNESS,
                    name="Surface Roughness (RMS)",
                    raw_value=terrain_stats.mean_roughness_m,
                    normalized_score=round(s_rough, 4),
                    weight=w_rough,
                    weighted_contribution=round(s_rough * w_rough * 100.0, 2),
                    rationale=(
                        f"Roughness {terrain_stats.mean_roughness_m:.2f} m vs "
                        f"max {mission_profile.max_roughness_m:.2f} m."
                    ),
                )
            )

            # Illumination criterion
            s_illum = normalize_illumination_score(
                observed_illum_fraction=illum_stats.mean_illumination_fraction,
                required_illum_fraction=mission_profile.min_illumination_fraction,
            )
            w_illum = weights.illumination_weight
            criterion_scores.append(
                CriterionScore(
                    criterion_id=ScoringCriterionId.ILLUMINATION,
                    name="Direct Illumination Availability",
                    raw_value=illum_stats.mean_illumination_fraction,
                    normalized_score=round(s_illum, 4),
                    weight=w_illum,
                    weighted_contribution=round(s_illum * w_illum * 100.0, 2),
                    rationale=(
                        f"Mean illum {illum_stats.mean_illumination_fraction * 100:.1f}% vs "
                        f"req {mission_profile.min_illumination_fraction * 100:.1f}%."
                    ),
                )
            )

            # Continuous darkness duration criterion
            s_dark = normalize_shadow_duration_score(
                observed_darkness_seconds=illum_stats.max_continuous_darkness_seconds,
                max_allowed_darkness_seconds=mission_profile.max_continuous_darkness_seconds,
            )
            w_dark = weights.shadow_duration_weight
            criterion_scores.append(
                CriterionScore(
                    criterion_id=ScoringCriterionId.SHADOW_DURATION,
                    name="Continuous Shadow Duration",
                    raw_value=illum_stats.max_continuous_darkness_seconds,
                    normalized_score=round(s_dark, 4),
                    weight=w_dark,
                    weighted_contribution=round(s_dark * w_dark * 100.0, 2),
                    rationale=(
                        f"Darkness {illum_stats.max_continuous_darkness_seconds / 3600.0:.1f}h vs "
                        f"limit {mission_profile.max_continuous_darkness_seconds / 3600.0:.1f}h."
                    ),
                )
            )

            # Data confidence criterion
            has_uncert = terrain_stats.vertical_uncertainty_m is not None
            s_conf = normalize_data_confidence_score(
                terrain_coverage_fraction=spatial_cov,
                illumination_coverage_fraction=temporal_cov,
                has_measured_uncertainty=has_uncert,
                vertical_uncertainty_m=terrain_stats.vertical_uncertainty_m,
                max_vertical_uncertainty_m=mission_profile.max_vertical_uncertainty_m,
            )
            w_conf = weights.data_confidence_weight
            uncert_str = (
                f"±{terrain_stats.vertical_uncertainty_m:.2f}m"
                if terrain_stats.vertical_uncertainty_m is not None
                else "Unmodelled"
            )
            criterion_scores.append(
                CriterionScore(
                    criterion_id=ScoringCriterionId.DATA_CONFIDENCE,
                    name="Evidence Completeness & Uncertainty",
                    raw_value=min(spatial_cov, temporal_cov),
                    normalized_score=round(s_conf, 4),
                    weight=w_conf,
                    weighted_contribution=round(s_conf * w_conf * 100.0, 2),
                    rationale=(
                        f"Spatial {spatial_cov * 100:.1f}%, temporal {temporal_cov * 100:.1f}%, "
                        f"vertical uncertainty: {uncert_str}."
                    ),
                )
            )

            total_weighted_score = sum(c.weighted_contribution for c in criterion_scores)
            final_score = round(total_weighted_score, 2)

        # 4. Generate Explainable Narrative
        explanation = self._build_explanation(
            outcome=outcome,
            score=final_score,
            failed_mandatory=failed_mandatory,
            unknown_mandatory=unknown_mandatory,
            caveats=caveats,
            criterion_scores=criterion_scores,
        )

        uncert_state = (
            AssessmentUncertaintyState.MEASURED_PROPAGATION
            if (terrain_stats is not None and terrain_stats.vertical_uncertainty_m is not None)
            else AssessmentUncertaintyState.PARAMETRIC_TOLERANCE
        )

        provenance = AssessmentProvenance(
            candidate_id=candidate.candidate_id,
            candidate_version=candidate.scientific_version,
            candidate_scientific_version=candidate.scientific_version,
            candidate_record_version=candidate.record_version,
            candidate_fingerprint=candidate.scientific_fingerprint,
            mission_profile_id=mission_profile.profile_id,
            mission_profile_version=mission_profile.version,
            mission_profile_fingerprint=mission_profile.fingerprint,
            terrain_dataset_id=candidate.terrain_dataset_id,
            terrain_crs=candidate.footprint.crs,
            simulation_reference_id=candidate.simulation_reference,
            evaluation_timestamp_utc=evaluation_timestamp_utc,
            calculation_method="TWO_STAGE_CONSTRAINED_WEIGHTED_ASSESSMENT",
        )

        return CandidateAssessmentResult(
            candidate_id=candidate.candidate_id,
            candidate_name=candidate.name,
            profile_id=mission_profile.profile_id,
            profile_name=mission_profile.name,
            outcome=outcome,
            suitability_score=final_score,
            is_evaluable=is_evaluable,
            hard_constraints_passed=hard_constraints_passed,
            conditions_and_caveats=tuple(caveats),
            failed_constraints=tuple(failed_mandatory),
            constraint_evaluations=tuple(constraint_results),
            criterion_scores=tuple(criterion_scores),
            terrain_statistics=terrain_stats,
            illumination_statistics=illum_stats,
            spatial_coverage_fraction=round(spatial_cov, 4),
            temporal_coverage_fraction=round(temporal_cov, 4),
            uncertainty_state=uncert_state,
            explanation_summary=explanation,
            provenance=provenance,
        )

    def _evaluate_single_constraint(
        self,
        constraint: MissionConstraint,
        terrain_stats: FootprintTerrainStatistics | None,
        illum_stats: FootprintIlluminationStatistics | None,
    ) -> ConstraintEvaluationResult:
        """Evaluate an individual constraint against observed statistics."""
        observed: float | None = None

        if constraint.criterion == ScoringCriterionId.SLOPE:
            if terrain_stats is not None and terrain_stats.valid_terrain_cells > 0:
                observed = terrain_stats.max_slope_deg
        elif constraint.criterion == ScoringCriterionId.ROUGHNESS:
            if terrain_stats is not None and terrain_stats.valid_terrain_cells > 0:
                observed = terrain_stats.mean_roughness_m
        elif constraint.criterion == ScoringCriterionId.ILLUMINATION:
            if illum_stats is not None and illum_stats.valid_temporal_samples > 0:
                observed = illum_stats.mean_illumination_fraction
        elif constraint.criterion == ScoringCriterionId.SHADOW_DURATION:
            if illum_stats is not None and illum_stats.valid_temporal_samples > 0:
                observed = illum_stats.max_continuous_darkness_seconds
        elif constraint.criterion == ScoringCriterionId.DATA_CONFIDENCE:
            if "terrain" in constraint.constraint_id.lower():
                observed = (
                    terrain_stats.terrain_coverage_fraction if terrain_stats is not None else 0.0
                )
            else:
                observed = (
                    illum_stats.temporal_coverage_fraction if illum_stats is not None else 0.0
                )
            if observed < constraint.threshold_value:
                return ConstraintEvaluationResult(
                    constraint_id=constraint.constraint_id,
                    name=constraint.name,
                    severity=constraint.severity,
                    status=ConstraintEvaluationStatus.UNKNOWN,
                    threshold_value=constraint.threshold_value,
                    observed_value=observed,
                    units=constraint.units,
                    margin=round(observed - constraint.threshold_value, 3),
                    rationale=(
                        f"Coverage {observed * 100:.1f}% is below required "
                        f"{constraint.threshold_value * 100:.1f}%; cannot establish safety."
                    ),
                )

        if observed is None:
            return ConstraintEvaluationResult(
                constraint_id=constraint.constraint_id,
                name=constraint.name,
                severity=constraint.severity,
                status=ConstraintEvaluationStatus.UNKNOWN,
                threshold_value=constraint.threshold_value,
                observed_value=None,
                units=constraint.units,
                margin=None,
                rationale="Required scientific data is missing or incomplete.",
            )

        # Check threshold
        if constraint.is_upper_bound:
            margin = constraint.threshold_value - observed
            passed = observed <= constraint.threshold_value
            margin_desc = f"Margin: {margin:+.2f} {constraint.units} below limit."
        else:
            margin = observed - constraint.threshold_value
            passed = observed >= constraint.threshold_value
            margin_desc = f"Margin: {margin:+.2f} {constraint.units} above threshold."

        status = ConstraintEvaluationStatus.PASSED if passed else ConstraintEvaluationStatus.FAILED
        u = constraint.units
        t = constraint.threshold_value
        if passed:
            rationale = f"Observed {observed:.2f} {u} meets threshold {t:.2f} {u}. {margin_desc}"
        else:
            rationale = f"Observed {observed:.2f} {u} violates threshold {t:.2f} {u}. {margin_desc}"

        return ConstraintEvaluationResult(
            constraint_id=constraint.constraint_id,
            name=constraint.name,
            severity=constraint.severity,
            status=status,
            threshold_value=constraint.threshold_value,
            observed_value=observed,
            units=constraint.units,
            margin=round(margin, 3),
            rationale=rationale,
        )

    def _build_explanation(
        self,
        outcome: AssessmentOutcome,
        score: float | None,
        failed_mandatory: list[str],
        unknown_mandatory: list[str],
        caveats: list[str],
        criterion_scores: list[CriterionScore],
    ) -> str:
        """Synthesize explainable assessment summary from quantitative components."""
        if outcome == AssessmentOutcome.UNSUITABLE:
            reasons = "; ".join(failed_mandatory)
            return (
                f"Candidate classified as UNSUITABLE due to mandatory violations: {reasons}. "
                "Suitability scoring was withheld under fail-closed governance."
            )
        if outcome == AssessmentOutcome.INSUFFICIENT_DATA:
            reasons = "; ".join(unknown_mandatory)
            return (
                f"Candidate classified as INSUFFICIENT_DATA due to missing coverage: {reasons}. "
                "Suitability scoring cannot be defensibly computed."
            )

        strengths = [c.name for c in criterion_scores if c.normalized_score >= 0.80]
        weaknesses = [c.name for c in criterion_scores if c.normalized_score <= 0.50]

        parts = [f"Suitability Score: {score:.1f}/100 ({outcome.value})."]
        if strengths:
            parts.append(f"Key strengths: {', '.join(strengths)}.")
        if weaknesses:
            parts.append(f"Primary areas of concern: {', '.join(weaknesses)}.")
        if caveats:
            parts.append(f"Operational caveats: {'; '.join(caveats)}.")

        return " ".join(parts)
