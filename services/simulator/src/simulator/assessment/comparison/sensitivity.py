"""Sensitivity analysis engine for Project Aurora Gate G6 candidate site rankings."""

from __future__ import annotations

from simulator.assessment.comparison.models import (
    CandidateRankingEntry,
    SensitivityAnalysisResult,
    SensitivityScenarioResult,
)
from simulator.assessment.contracts import ScoringCriterionId
from simulator.assessment.mission.profile import MissionProfile, ScoringWeights


class SensitivityAnalyzer:
    """Evaluates stability of candidate site rankings against weight perturbations."""

    @staticmethod
    def _normalize_weights(raw: dict[ScoringCriterionId, float]) -> dict[ScoringCriterionId, float]:
        """Normalize a dictionary of weights so they sum strictly to 1.0."""
        total = sum(raw.values())
        if total <= 0.0:
            count = len(raw)
            return {k: 1.0 / count for k in raw}
        return {k: round(v / total, 6) for k, v in raw.items()}

    def build_default_scenarios(
        self, baseline_weights: ScoringWeights
    ) -> list[tuple[str, str, dict[ScoringCriterionId, float]]]:
        """Generate canonical sensitivity scenarios for lunar landing site selection."""
        all_criteria = list(ScoringCriterionId)

        # 1. Slope-Priority: terrain landing hazard minimization
        slope_raw = {
            ScoringCriterionId.SLOPE: 0.50,
            ScoringCriterionId.ROUGHNESS: 0.15,
            ScoringCriterionId.ILLUMINATION: 0.15,
            ScoringCriterionId.SHADOW_DURATION: 0.10,
            ScoringCriterionId.DATA_CONFIDENCE: 0.10,
        }

        # 2. Illumination-Priority: power availability focus
        illum_raw = {
            ScoringCriterionId.SLOPE: 0.20,
            ScoringCriterionId.ROUGHNESS: 0.10,
            ScoringCriterionId.ILLUMINATION: 0.50,
            ScoringCriterionId.SHADOW_DURATION: 0.10,
            ScoringCriterionId.DATA_CONFIDENCE: 0.10,
        }

        # 3. Roughness-Priority: micro-topography hazard focus
        rough_raw = {
            ScoringCriterionId.SLOPE: 0.20,
            ScoringCriterionId.ROUGHNESS: 0.40,
            ScoringCriterionId.ILLUMINATION: 0.20,
            ScoringCriterionId.SHADOW_DURATION: 0.10,
            ScoringCriterionId.DATA_CONFIDENCE: 0.10,
        }

        # 4. Darkness-Priority: thermal and battery survival focus
        dark_raw = {
            ScoringCriterionId.SLOPE: 0.20,
            ScoringCriterionId.ROUGHNESS: 0.10,
            ScoringCriterionId.ILLUMINATION: 0.20,
            ScoringCriterionId.SHADOW_DURATION: 0.40,
            ScoringCriterionId.DATA_CONFIDENCE: 0.10,
        }

        # 5. Equal-Weighting: neutral baseline
        equal_raw = {c: 0.20 for c in all_criteria}

        return [
            (
                "Slope Priority",
                "Heavily emphasizes terrain slope stability (50% slope weight).",
                self._normalize_weights(slope_raw),
            ),
            (
                "Illumination Priority",
                "Emphasizes solar power availability (50% illumination weight).",
                self._normalize_weights(illum_raw),
            ),
            (
                "Roughness Priority",
                "Emphasizes local micro-relief and boulder hazard safety (40% roughness weight).",
                self._normalize_weights(rough_raw),
            ),
            (
                "Darkness Duration Priority",
                "Emphasizes minimizing cryogenic battery survival duration (40% darkness weight).",
                self._normalize_weights(dark_raw),
            ),
            (
                "Equal Weighting",
                "Imposes identical 20% weighting across all five scoring criteria.",
                self._normalize_weights(equal_raw),
            ),
        ]

    def analyze(
        self,
        baseline_rankings: list[CandidateRankingEntry],
        mission_profile: MissionProfile,
        custom_scenarios: list[tuple[str, str, dict[ScoringCriterionId, float]]] | None = None,
    ) -> SensitivityAnalysisResult:
        """Execute sensitivity analysis across weighting scenarios."""
        evaluable_entries = [r for r in baseline_rankings if r.is_evaluable]
        if not evaluable_entries:
            return SensitivityAnalysisResult(
                scenarios=[],
                rank_shifts={},
                max_rank_shifts={},
                is_ranking_stable=True,
                robustness_narrative="No evaluable candidates available for sensitivity analysis.",
            )

        baseline_rank_map = {r.candidate_id: r.rank for r in evaluable_entries}
        baseline_winner = evaluable_entries[0].candidate_id

        scenario_defs = custom_scenarios or self.build_default_scenarios(mission_profile.weights)
        scenario_results: list[SensitivityScenarioResult] = []
        candidate_shifts: dict[str, dict[str, int]] = {
            r.candidate_id: {} for r in evaluable_entries
        }
        candidate_max_shifts: dict[str, int] = {r.candidate_id: 0 for r in evaluable_entries}

        ranking_stable = True

        for name, desc, weights in scenario_defs:
            scores: dict[str, float] = {}
            for entry in evaluable_entries:
                score = 0.0
                for crit_id, weight in weights.items():
                    crit_score = entry.criterion_scores.get(crit_id, 0.0)
                    score += weight * crit_score
                scores[entry.candidate_id] = round(score * 100.0, 3)

            # Sort descending by recomputed score, tie-break by slope, illumination, then ID
            sorted_candidates = sorted(
                evaluable_entries,
                key=lambda e: (
                    scores[e.candidate_id],
                    e.criterion_scores.get(ScoringCriterionId.SLOPE, 0.0),
                    e.criterion_scores.get(ScoringCriterionId.ILLUMINATION, 0.0),
                    e.candidate_id,
                ),
                reverse=True,
            )

            sorted_ids = [e.candidate_id for e in sorted_candidates]
            scenario_results.append(
                SensitivityScenarioResult(
                    scenario_name=name,
                    description=desc,
                    weights=weights,
                    rankings=sorted_ids,
                    scores=scores,
                )
            )

            if sorted_ids and sorted_ids[0] != baseline_winner:
                ranking_stable = False

            for new_rank_idx, cand_id in enumerate(sorted_ids, start=1):
                base_rank = baseline_rank_map[cand_id]
                shift = abs(new_rank_idx - base_rank)
                candidate_shifts[cand_id][name] = new_rank_idx
                if shift > candidate_max_shifts[cand_id]:
                    candidate_max_shifts[cand_id] = shift

        # Construct robustness narrative
        narrative_parts = []
        if ranking_stable:
            narrative_parts.append(
                f"Candidate '{baseline_winner}' robustly maintains Rank 1 across all "
                f"{len(scenario_results)} sensitivity weighting scenarios."
            )
        else:
            narrative_parts.append(
                f"Rank 1 is sensitive to scoring weight variations. Candidate '{baseline_winner}' "
                f"does not uniformly lead across all scenarios."
            )

        volatile_candidates = [(c, s) for c, s in candidate_max_shifts.items() if s > 1]
        if volatile_candidates:
            v_desc = ", ".join(f"{c} (max shift ±{s})" for c, s in volatile_candidates)
            narrative_parts.append(f"Notable rank volatility observed in: {v_desc}.")
        else:
            narrative_parts.append("All candidates exhibited low rank volatility (max shift ≤ 1).")

        return SensitivityAnalysisResult(
            scenarios=scenario_results,
            rank_shifts=candidate_shifts,
            max_rank_shifts=candidate_max_shifts,
            is_ranking_stable=ranking_stable,
            robustness_narrative=" ".join(narrative_parts),
        )
