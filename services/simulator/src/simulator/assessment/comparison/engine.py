"""Multi-candidate site comparison and ranking engine for Project Aurora Gate G6."""

from __future__ import annotations

import time

from simulator.assessment.comparison.models import (
    CandidateRankingEntry,
    MultiCandidateComparisonResult,
    PairwiseComparison,
)
from simulator.assessment.comparison.sensitivity import SensitivityAnalyzer
from simulator.assessment.contracts import (
    AssessmentOutcome,
    CandidateAssessmentResult,
    ConstraintEvaluationStatus,
    ConstraintSeverity,
    ScoringCriterionId,
)
from simulator.assessment.mission.profile import MissionProfile


class MultiCandidateComparisonEngine:
    """Ranks and differentiates candidate landing sites under a common mission profile."""

    def __init__(self, sensitivity_analyzer: SensitivityAnalyzer | None = None) -> None:
        self._sensitivity = sensitivity_analyzer or SensitivityAnalyzer()

    def compare(
        self,
        assessments: list[CandidateAssessmentResult],
        mission_profile: MissionProfile,
        enable_sensitivity: bool = True,
        max_duration_seconds: float = 5.0,
    ) -> MultiCandidateComparisonResult:
        """Compare and rank multiple candidate landing site assessments."""
        start_time = time.perf_counter()

        if not assessments:
            return MultiCandidateComparisonResult(
                mission_profile_id=mission_profile.profile_id,
                mission_profile_name=mission_profile.name,
                profile_version=mission_profile.version,
                scoring_model_version="AURORA-G6-SCORING-V1.0.0",
                total_candidates=0,
                evaluable_candidates=0,
                ineligible_candidates=0,
                rankings=[],
                evaluable_rankings=[],
                insufficient_data_candidates=[],
                unsuitable_candidates=[],
                pairwise_comparisons=[],
                sensitivity_analysis=None,
                comparison_notes=["No candidate assessments provided for comparison."],
            )

        # Precondition checks: verify candidate uniqueness and profile/dataset consistency
        first_prov = assessments[0].provenance
        seen_candidate_ids: set[str] = set()
        notes: list[str] = []
        for a in assessments:
            if a.candidate_id in seen_candidate_ids:
                raise ValueError(
                    f"Duplicate candidate ID '{a.candidate_id}' in comparison set. "
                    "Each candidate must have exactly one assessment."
                )
            seen_candidate_ids.add(a.candidate_id)

            if a.profile_name != mission_profile.name:
                raise ValueError(
                    f"Profile name mismatch: '{a.candidate_id}' evaluated against "
                    f"'{a.profile_name}', expected '{mission_profile.name}'."
                )
            if a.provenance.mission_profile_id != mission_profile.profile_id:
                raise ValueError(
                    f"Profile ID mismatch: '{a.candidate_id}' evaluated against "
                    f"'{a.provenance.mission_profile_id}', expected '{mission_profile.profile_id}'."
                )
            if a.provenance.mission_profile_version != mission_profile.version:
                raise ValueError(
                    f"Profile version mismatch: '{a.candidate_id}' evaluated against "
                    f"v{a.provenance.mission_profile_version}, expected v{mission_profile.version}."
                )
            if (
                a.provenance.mission_profile_fingerprint
                and mission_profile.fingerprint
                and a.provenance.mission_profile_fingerprint != mission_profile.fingerprint
            ):
                raise ValueError(
                    f"Profile parameter mismatch: '{a.candidate_id}' evaluated under profile "
                    f"fingerprint '{a.provenance.mission_profile_fingerprint}', expected "
                    f"'{mission_profile.fingerprint}'. "
                    "Parameter-inconsistent assessments cannot be compared."
                )
            if a.provenance.scoring_model_version != first_prov.scoring_model_version:
                raise ValueError(
                    f"Scoring model version mismatch: '{a.candidate_id}' has "
                    f"'{a.provenance.scoring_model_version}' vs "
                    f"'{first_prov.scoring_model_version}'."
                )
            if a.provenance.terrain_crs != first_prov.terrain_crs:
                raise ValueError(
                    f"Terrain CRS mismatch: '{a.candidate_id}' evaluated under "
                    f"'{a.provenance.terrain_crs}' vs baseline '{first_prov.terrain_crs}'. "
                    f"Cross-CRS comparison is strictly prohibited without reprojection."
                )
            if a.provenance.terrain_dataset_id != first_prov.terrain_dataset_id:
                raise ValueError(
                    f"Terrain dataset mismatch: '{a.candidate_id}' evaluated under "
                    f"'{a.provenance.terrain_dataset_id}' vs baseline "
                    f"'{first_prov.terrain_dataset_id}'. Multi-dataset comparison is prohibited."
                )

        # Segment candidates into evaluable vs ineligible
        evaluable: list[CandidateAssessmentResult] = []
        ineligible: list[CandidateAssessmentResult] = []

        for a in assessments:
            if a.outcome in (AssessmentOutcome.SUITABLE, AssessmentOutcome.CONDITIONALLY_SUITABLE):
                if a.suitability_score is None:
                    raise ValueError(
                        f"Evaluable candidate '{a.candidate_id}' is missing suitability_score."
                    )
                evaluable.append(a)
            else:
                ineligible.append(a)

        # Sort evaluable candidates:
        # 1. suitability_score descending
        # 2. slope criterion score descending
        # 3. illumination criterion score descending
        # 4. candidate_id ascending
        def _get_crit_score(result: CandidateAssessmentResult, cid: ScoringCriterionId) -> float:
            for s in result.criterion_scores:
                if s.criterion_id == cid:
                    return s.normalized_score
            return 0.0

        sorted_evaluable = sorted(
            evaluable,
            key=lambda a: (
                -(a.suitability_score or 0.0),
                -_get_crit_score(a, ScoringCriterionId.SLOPE),
                -_get_crit_score(a, ScoringCriterionId.ILLUMINATION),
                a.candidate_id,
            ),
        )

        # Sort ineligible candidates: INSUFFICIENT_DATA first, then UNSUITABLE, then NOT_EVALUATED
        def _ineligible_order_key(a: CandidateAssessmentResult) -> tuple[int, str]:
            outcome_order = {
                AssessmentOutcome.INSUFFICIENT_DATA: 1,
                AssessmentOutcome.UNSUITABLE: 2,
                AssessmentOutcome.NOT_EVALUATED: 3,
            }
            return (outcome_order.get(a.outcome, 4), a.candidate_id)

        sorted_ineligible = sorted(ineligible, key=_ineligible_order_key)

        # Build ranking entries
        rankings: list[CandidateRankingEntry] = []
        current_rank = 1

        for a in sorted_evaluable:
            mandatory_v = [
                c.name
                for c in a.constraint_evaluations
                if c.severity == ConstraintSeverity.MANDATORY
                and c.status == ConstraintEvaluationStatus.FAILED
            ]
            warning_v = [
                c.name
                for c in a.constraint_evaluations
                if c.severity == ConstraintSeverity.PREFERENCE_WARNING
                and c.status == ConstraintEvaluationStatus.FAILED
            ]
            c_scores = {s.criterion_id: s.normalized_score for s in a.criterion_scores}

            notes = f"Score: {a.suitability_score:.1f}/100. Outcome: {a.outcome.value}."
            if warning_v:
                notes += f" Soft warnings: {', '.join(warning_v)}."

            rankings.append(
                CandidateRankingEntry(
                    rank=current_rank,
                    candidate_id=a.candidate_id,
                    candidate_name=a.candidate_name,
                    outcome=a.outcome,
                    suitability_score=a.suitability_score,
                    is_evaluable=True,
                    mandatory_violations=mandatory_v,
                    warning_violations=warning_v,
                    criterion_scores=c_scores,
                    summary_notes=notes,
                )
            )
            current_rank += 1

        for a in sorted_ineligible:
            mandatory_v = [
                c.name
                for c in a.constraint_evaluations
                if c.severity == ConstraintSeverity.MANDATORY
                and c.status == ConstraintEvaluationStatus.FAILED
            ]
            warning_v = [
                c.name
                for c in a.constraint_evaluations
                if c.severity == ConstraintSeverity.PREFERENCE_WARNING
                and c.status == ConstraintEvaluationStatus.FAILED
            ]

            reasons: list[str] = []
            if a.outcome == AssessmentOutcome.UNSUITABLE:
                reasons.append(f"Hard constraint violations: {', '.join(mandatory_v) or 'N/A'}")
            elif a.outcome == AssessmentOutcome.INSUFFICIENT_DATA:
                reasons.append("Insufficient data coverage across footprint")
            else:
                reasons.append("Not evaluated")

            rankings.append(
                CandidateRankingEntry(
                    rank=current_rank,
                    candidate_id=a.candidate_id,
                    candidate_name=a.candidate_name,
                    outcome=a.outcome,
                    suitability_score=None,
                    is_evaluable=False,
                    mandatory_violations=mandatory_v,
                    warning_violations=warning_v,
                    criterion_scores={},
                    summary_notes="; ".join(reasons),
                )
            )
            current_rank += 1

        # Generate pairwise comparisons between adjacent ranked candidates
        pairwise: list[PairwiseComparison] = []
        for i in range(len(rankings) - 1):
            r_a = rankings[i]
            r_b = rankings[i + 1]

            if r_a.is_evaluable and r_b.is_evaluable:
                score_a = r_a.suitability_score or 0.0
                score_b = r_b.suitability_score or 0.0
                delta = round(score_a - score_b, 3)

                drivers: list[str] = []
                for cid in ScoringCriterionId:
                    s_a = r_a.criterion_scores.get(cid, 0.0)
                    s_b = r_b.criterion_scores.get(cid, 0.0)
                    c_delta = s_a - s_b
                    if abs(c_delta) > 0.05:
                        direction = "+" if c_delta > 0 else "-"
                        drivers.append(f"{cid.value} ({direction}{abs(c_delta):.2f})")

                leading = (
                    r_a.candidate_id if delta > 0 else (r_b.candidate_id if delta < 0 else None)
                )
                lead_text = f"'{r_a.candidate_id}' leads '{r_b.candidate_id}' by {delta:.1f} pts. "
                disc_text = (
                    f"Key discriminators: {', '.join(drivers) if drivers else 'Uniform parity'}."
                )
                pairwise.append(
                    PairwiseComparison(
                        candidate_a_id=r_a.candidate_id,
                        candidate_b_id=r_b.candidate_id,
                        score_delta=delta,
                        leading_candidate_id=leading,
                        driver_criteria=drivers,
                        narrative=lead_text + disc_text,
                    )
                )
            elif r_a.is_evaluable and not r_b.is_evaluable:
                pairwise.append(
                    PairwiseComparison(
                        candidate_a_id=r_a.candidate_id,
                        candidate_b_id=r_b.candidate_id,
                        score_delta=None,
                        leading_candidate_id=r_a.candidate_id,
                        driver_criteria=[r_b.outcome.value],
                        narrative=(
                            f"Candidate '{r_a.candidate_id}' is evaluable ({r_a.outcome.value}) "
                            f"whereas '{r_b.candidate_id}' is ineligible ({r_b.outcome.value}): "
                            f"{r_b.summary_notes}."
                        ),
                    )
                )
            else:
                pairwise.append(
                    PairwiseComparison(
                        candidate_a_id=r_a.candidate_id,
                        candidate_b_id=r_b.candidate_id,
                        score_delta=None,
                        leading_candidate_id=None,
                        driver_criteria=[],
                        narrative=(
                            f"Both '{r_a.candidate_id}' and '{r_b.candidate_id}' are ineligible "
                            f"({r_a.outcome.value} vs {r_b.outcome.value})."
                        ),
                    )
                )

        # Segregate rankings into evaluable, insufficient_data, and unsuitable groups
        evaluable_rankings = [r for r in rankings if r.is_evaluable]
        insufficient_data = [
            r for r in rankings if r.outcome == AssessmentOutcome.INSUFFICIENT_DATA
        ]
        unsuitable = [r for r in rankings if r.outcome == AssessmentOutcome.UNSUITABLE]

        # Run sensitivity analysis if enabled
        sensitivity_result = None
        if enable_sensitivity and len(sorted_evaluable) >= 2:
            sensitivity_result = self._sensitivity.analyze(
                baseline_rankings=rankings,
                mission_profile=mission_profile,
            )

        elapsed = time.perf_counter() - start_time
        summary_notes = [
            f"Compared {len(assessments)} candidate sites under profile '{mission_profile.name}' "
            f"(id: {mission_profile.profile_id}, v{mission_profile.version}).",
            f"Evaluation completed in {elapsed:.3f}s (budget limit: {max_duration_seconds:.1f}s).",
        ]
        if elapsed > max_duration_seconds:
            summary_notes.append(
                f"WARNING: Elapsed {elapsed:.3f}s exceeded {max_duration_seconds:.1f}s budget."
            )
        summary_notes.extend(notes)

        return MultiCandidateComparisonResult(
            mission_profile_id=mission_profile.profile_id,
            mission_profile_name=mission_profile.name,
            profile_version=mission_profile.version,
            scoring_model_version=first_prov.scoring_model_version,
            total_candidates=len(assessments),
            evaluable_candidates=len(evaluable),
            ineligible_candidates=len(ineligible),
            rankings=rankings,
            evaluable_rankings=evaluable_rankings,
            insufficient_data_candidates=insufficient_data,
            unsuitable_candidates=unsuitable,
            pairwise_comparisons=pairwise,
            sensitivity_analysis=sensitivity_result,
            comparison_notes=summary_notes,
        )
