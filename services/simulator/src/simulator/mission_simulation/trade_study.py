"""Project Aurora Gate M7: Multi-Candidate Pareto Trade Study Engine.

Provides multi-objective Pareto optimization, Goldberg's fast non-dominated
sorting, multi-criteria decision analysis (MCDA), pairwise trade matrices,
stakeholder posture sensitivity, and cryptographic SHA-256 provenance for
lunar surface mission landing site selection.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any

from pydantic import Field

from simulator.mission_simulation.contracts import (
    LunarSurfaceCoordinate,
    StrictSimulationModel,
)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class TradeCriterion(StrEnum):
    """The four core evaluation dimensions for lunar landing site trade studies."""

    LANDING_SAFETY = "LANDING_SAFETY"
    MOBILITY_EFFICIENCY = "MOBILITY_EFFICIENCY"
    ENERGY_SURVIVAL = "ENERGY_SURVIVAL"
    SCIENCE_RETURN = "SCIENCE_RETURN"


class StakeholderPosture(StrEnum):
    """Predefined mission prioritization postures with calibrated criterion weightings."""

    BALANCED_BASELINE = "BALANCED_BASELINE"
    SAFETY_CONSERVATIVE = "SAFETY_CONSERVATIVE"
    SCIENCE_MAXIMIZED = "SCIENCE_MAXIMIZED"
    MOBILITY_FOCUSED = "MOBILITY_FOCUSED"
    CUSTOM = "CUSTOM"


# Standard calibrated weightings summing to 1.0
POSTURE_WEIGHTS: dict[StakeholderPosture, dict[TradeCriterion, float]] = {
    StakeholderPosture.BALANCED_BASELINE: {
        TradeCriterion.LANDING_SAFETY: 0.25,
        TradeCriterion.MOBILITY_EFFICIENCY: 0.25,
        TradeCriterion.ENERGY_SURVIVAL: 0.25,
        TradeCriterion.SCIENCE_RETURN: 0.25,
    },
    StakeholderPosture.SAFETY_CONSERVATIVE: {
        TradeCriterion.LANDING_SAFETY: 0.45,
        TradeCriterion.MOBILITY_EFFICIENCY: 0.15,
        TradeCriterion.ENERGY_SURVIVAL: 0.30,
        TradeCriterion.SCIENCE_RETURN: 0.10,
    },
    StakeholderPosture.SCIENCE_MAXIMIZED: {
        TradeCriterion.LANDING_SAFETY: 0.15,
        TradeCriterion.MOBILITY_EFFICIENCY: 0.15,
        TradeCriterion.ENERGY_SURVIVAL: 0.15,
        TradeCriterion.SCIENCE_RETURN: 0.55,
    },
    StakeholderPosture.MOBILITY_FOCUSED: {
        TradeCriterion.LANDING_SAFETY: 0.20,
        TradeCriterion.MOBILITY_EFFICIENCY: 0.45,
        TradeCriterion.ENERGY_SURVIVAL: 0.20,
        TradeCriterion.SCIENCE_RETURN: 0.15,
    },
}


# ---------------------------------------------------------------------------
# Input Candidate Evaluation Model
# ---------------------------------------------------------------------------
class CandidateTradeInput(StrictSimulationModel):
    """Input parameters and raw performance metrics for a candidate landing site."""

    candidate_id: str = Field(description="Unique candidate site identifier.")
    candidate_name: str = Field(description="Human-readable candidate site name.")
    coordinates: LunarSurfaceCoordinate = Field(description="Lunar surface coordinate.")

    landing_safety_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Landing safety score from G6 slope/roughness & M4 clearance.",
    )
    mobility_efficiency_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Mobility score from G7 traversability, reach & locomotion Wh/m.",
    )
    energy_survival_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Survival score from M5 min battery SoC margin & return contingency.",
    )
    science_return_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Science score from M5 PSR dwell & active payload exploration.",
    )

    key_advantages: tuple[str, ...] = Field(
        default=(), description="Notable operational advantages."
    )
    key_risks: tuple[str, ...] = Field(default=(), description="Operational risks or constraints.")


# ---------------------------------------------------------------------------
# Evaluated Candidate Output Model
# ---------------------------------------------------------------------------
class CandidateTradeEvaluation(StrictSimulationModel):
    """Evaluated candidate site with Pareto ranking, dominance relations, and utility scores."""

    candidate_id: str
    candidate_name: str
    coordinates: LunarSurfaceCoordinate
    landing_safety_score: float
    mobility_efficiency_score: float
    energy_survival_score: float
    science_return_score: float

    pareto_rank: int = Field(ge=1, description="Pareto non-dominated front rank (1 = Optimal).")
    is_pareto_optimal: bool = Field(
        description="True if member of Front 1 (non-dominated Pareto frontier)."
    )
    composite_utility_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Weighted multi-criteria composite score under active stakeholder posture.",
    )

    dominated_by_candidate_ids: tuple[str, ...] = Field(
        default=(), description="Candidate IDs that strictly dominate this candidate."
    )
    dominates_candidate_ids: tuple[str, ...] = Field(
        default=(), description="Candidate IDs that are strictly dominated by this candidate."
    )

    key_advantages: tuple[str, ...] = ()
    key_risks: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Pairwise Delta Matrix Model
# ---------------------------------------------------------------------------
class TradeStudyMatrixRow(StrictSimulationModel):
    """Pairwise performance deltas comparing a candidate against the baseline site."""

    candidate_id: str
    candidate_name: str
    delta_safety_vs_baseline: float
    delta_mobility_vs_baseline: float
    delta_survival_vs_baseline: float
    delta_science_vs_baseline: float
    composite_utility_delta: float
    marginal_trade_off_ratio: float | None = Field(
        default=None,
        description="Marginal science gain per unit safety risk (ΔScience / -ΔSafety).",
    )


# ---------------------------------------------------------------------------
# Master Trade Study Result Model
# ---------------------------------------------------------------------------
class TradeStudyResult(StrictSimulationModel):
    """Comprehensive output of the Gate M7 Multi-Candidate Pareto Trade Study."""

    trade_study_id: str = Field(description="Unique trade study evaluation identifier.")
    baseline_candidate_id: str = Field(description="Reference baseline candidate site ID.")
    active_posture: StakeholderPosture = Field(
        description="Active stakeholder prioritization posture."
    )
    criterion_weights: dict[str, float] = Field(
        description="Normalized criterion weights used for composite utility scoring."
    )

    candidates: tuple[CandidateTradeEvaluation, ...] = Field(
        description="Evaluated candidates sorted by composite utility score (descending)."
    )
    pareto_frontier_candidate_ids: tuple[str, ...] = Field(
        description="All candidates belonging to Front 1 (non-dominated)."
    )
    recommended_candidate_id: str = Field(
        description="Top recommended candidate under active posture."
    )

    trade_matrix: tuple[TradeStudyMatrixRow, ...] = Field(
        description="Pairwise comparative trade matrix against baseline site."
    )
    posture_sensitivity: dict[str, str] = Field(
        description="Mapping from StakeholderPosture to its winning candidate ID."
    )

    provenance_digest: str = Field(
        description="Deterministic SHA-256 fingerprint binding inputs and algorithm."
    )
    redistribution_tier: str = Field(
        default="PUBLIC_ALLOWED", description="M6 Public Egress distribution tier."
    )
    public_export_allowed: bool = Field(
        default=True, description="Whether payload can be exported publicly."
    )
    origin_class: str = Field(default="NASA_SOLE", description="Provenance origin classification.")
    disclaimer: str = Field(
        default=(
            "Transparent multi-objective Pareto trade study. Evaluates empirical trade-offs "
            "across landing safety, mobility, survival, and science without black-box bias."
        )
    )


# ---------------------------------------------------------------------------
# Trade Study Service
# ---------------------------------------------------------------------------
class TradeStudyService:
    """Computes Pareto dominance frontiers, MCDA utility, and trade matrices."""

    @staticmethod
    def _dominates(a: CandidateTradeInput, b: CandidateTradeInput) -> bool:
        """Return True if candidate `a` Pareto-dominates candidate `b`."""
        scores_a = (
            a.landing_safety_score,
            a.mobility_efficiency_score,
            a.energy_survival_score,
            a.science_return_score,
        )
        scores_b = (
            b.landing_safety_score,
            b.mobility_efficiency_score,
            b.energy_survival_score,
            b.science_return_score,
        )

        greater_or_equal = all(x >= y for x, y in zip(scores_a, scores_b, strict=True))
        strictly_greater = any(x > y for x, y in zip(scores_a, scores_b, strict=True))
        return greater_or_equal and strictly_greater

    @classmethod
    def compute_pareto_fronts(
        cls, candidates: list[CandidateTradeInput]
    ) -> tuple[dict[str, int], dict[str, list[str]], dict[str, list[str]]]:
        """Goldberg's fast non-dominated sorting algorithm O(M * N^2)."""
        n = len(candidates)
        domination_count: dict[str, int] = {c.candidate_id: 0 for c in candidates}
        dominates_map: dict[str, list[str]] = {c.candidate_id: [] for c in candidates}
        dominated_by_map: dict[str, list[str]] = {c.candidate_id: [] for c in candidates}

        for i in range(n):
            p = candidates[i]
            for j in range(i + 1, n):
                q = candidates[j]
                if cls._dominates(p, q):
                    dominates_map[p.candidate_id].append(q.candidate_id)
                    dominated_by_map[q.candidate_id].append(p.candidate_id)
                    domination_count[q.candidate_id] += 1
                elif cls._dominates(q, p):
                    dominates_map[q.candidate_id].append(p.candidate_id)
                    dominated_by_map[p.candidate_id].append(q.candidate_id)
                    domination_count[p.candidate_id] += 1

        pareto_ranks: dict[str, int] = {}
        current_front = [cid for cid, count in domination_count.items() if count == 0]
        current_rank = 1

        while current_front:
            next_front: list[str] = []
            for p_id in current_front:
                pareto_ranks[p_id] = current_rank
                for q_id in dominates_map[p_id]:
                    domination_count[q_id] -= 1
                    if domination_count[q_id] == 0:
                        next_front.append(q_id)
            current_rank += 1
            current_front = next_front

        return pareto_ranks, dominated_by_map, dominates_map

    @classmethod
    def evaluate_trade_study(
        cls,
        candidates: list[CandidateTradeInput],
        baseline_candidate_id: str | None = None,
        posture: StakeholderPosture = StakeholderPosture.BALANCED_BASELINE,
        custom_weights: dict[str, float] | None = None,
        trade_study_id: str = "TS-AURORA-M7-001",
    ) -> TradeStudyResult:
        """Execute a full multi-candidate Pareto trade study."""
        if not candidates:
            raise ValueError("CandidateTradeInput list cannot be empty.")

        c_map = {c.candidate_id: c for c in candidates}
        if baseline_candidate_id and baseline_candidate_id in c_map:
            baseline_id = baseline_candidate_id
        else:
            baseline_id = candidates[0].candidate_id

        if posture == StakeholderPosture.CUSTOM and custom_weights:
            total_w = sum(custom_weights.values())
            if total_w <= 0:
                raise ValueError("Custom weights must sum to a positive value.")
            weights = {k: v / total_w for k, v in custom_weights.items()}
        else:
            std_weights = POSTURE_WEIGHTS.get(
                posture, POSTURE_WEIGHTS[StakeholderPosture.BALANCED_BASELINE]
            )
            weights = {k.value: v for k, v in std_weights.items()}

        ranks, dominated_by, dominates = cls.compute_pareto_fronts(candidates)

        evaluated_list: list[CandidateTradeEvaluation] = []
        for c in candidates:
            cid = c.candidate_id
            u_score = (
                weights.get(TradeCriterion.LANDING_SAFETY.value, 0.25) * c.landing_safety_score
                + weights.get(TradeCriterion.MOBILITY_EFFICIENCY.value, 0.25)
                * c.mobility_efficiency_score
                + weights.get(TradeCriterion.ENERGY_SURVIVAL.value, 0.25) * c.energy_survival_score
                + weights.get(TradeCriterion.SCIENCE_RETURN.value, 0.25) * c.science_return_score
            )
            evaluated_list.append(
                CandidateTradeEvaluation(
                    candidate_id=cid,
                    candidate_name=c.candidate_name,
                    coordinates=c.coordinates,
                    landing_safety_score=round(c.landing_safety_score, 2),
                    mobility_efficiency_score=round(c.mobility_efficiency_score, 2),
                    energy_survival_score=round(c.energy_survival_score, 2),
                    science_return_score=round(c.science_return_score, 2),
                    pareto_rank=ranks[cid],
                    is_pareto_optimal=(ranks[cid] == 1),
                    composite_utility_score=round(u_score, 2),
                    dominated_by_candidate_ids=tuple(sorted(dominated_by[cid])),
                    dominates_candidate_ids=tuple(sorted(dominates[cid])),
                    key_advantages=c.key_advantages,
                    key_risks=c.key_risks,
                )
            )

        evaluated_list.sort(key=lambda x: x.composite_utility_score, reverse=True)

        pareto_optimal_ids = tuple(
            sorted([c.candidate_id for c in evaluated_list if c.is_pareto_optimal])
        )
        recommended_id = evaluated_list[0].candidate_id

        baseline_eval = next(c for c in evaluated_list if c.candidate_id == baseline_id)
        trade_matrix_rows: list[TradeStudyMatrixRow] = []
        for c in evaluated_list:
            delta_safety = round(c.landing_safety_score - baseline_eval.landing_safety_score, 2)
            delta_mobility = round(
                c.mobility_efficiency_score - baseline_eval.mobility_efficiency_score, 2
            )
            delta_survival = round(c.energy_survival_score - baseline_eval.energy_survival_score, 2)
            delta_science = round(c.science_return_score - baseline_eval.science_return_score, 2)
            u_delta = round(c.composite_utility_score - baseline_eval.composite_utility_score, 2)

            marginal_ratio: float | None = None
            if delta_safety < 0 and delta_science > 0:
                marginal_ratio = round(delta_science / abs(delta_safety), 2)

            trade_matrix_rows.append(
                TradeStudyMatrixRow(
                    candidate_id=c.candidate_id,
                    candidate_name=c.candidate_name,
                    delta_safety_vs_baseline=delta_safety,
                    delta_mobility_vs_baseline=delta_mobility,
                    delta_survival_vs_baseline=delta_survival,
                    delta_science_vs_baseline=delta_science,
                    composite_utility_delta=u_delta,
                    marginal_trade_off_ratio=marginal_ratio,
                )
            )

        sensitivity: dict[str, str] = {}
        for test_posture, p_weights in POSTURE_WEIGHTS.items():
            best_id = ""
            best_score = -1.0
            for c in candidates:
                s = (
                    p_weights[TradeCriterion.LANDING_SAFETY] * c.landing_safety_score
                    + p_weights[TradeCriterion.MOBILITY_EFFICIENCY] * c.mobility_efficiency_score
                    + p_weights[TradeCriterion.ENERGY_SURVIVAL] * c.energy_survival_score
                    + p_weights[TradeCriterion.SCIENCE_RETURN] * c.science_return_score
                )
                if s > best_score:
                    best_score = s
                    best_id = c.candidate_id
            sensitivity[test_posture.value] = best_id

        digest_payload = {
            "study_id": trade_study_id,
            "baseline": baseline_id,
            "posture": posture.value,
            "weights": weights,
            "candidates": [
                {
                    "id": c.candidate_id,
                    "s": [
                        c.landing_safety_score,
                        c.mobility_efficiency_score,
                        c.energy_survival_score,
                        c.science_return_score,
                    ],
                }
                for c in candidates
            ],
        }
        digest = hashlib.sha256(json.dumps(digest_payload, sort_keys=True).encode()).hexdigest()

        return TradeStudyResult(
            trade_study_id=trade_study_id,
            baseline_candidate_id=baseline_id,
            active_posture=posture,
            criterion_weights=weights,
            candidates=tuple(evaluated_list),
            pareto_frontier_candidate_ids=pareto_optimal_ids,
            recommended_candidate_id=recommended_id,
            trade_matrix=tuple(trade_matrix_rows),
            posture_sensitivity=sensitivity,
            provenance_digest=digest,
            redistribution_tier="PUBLIC_ALLOWED",
            public_export_allowed=True,
            origin_class="NASA_SOLE",
        )


# ---------------------------------------------------------------------------
# Exporter Pipeline
# ---------------------------------------------------------------------------
class TradeStudyExporter:
    """Exports Gate M7 Trade Study Decision Packages to JSON and Markdown."""

    @staticmethod
    def export_trade_study_json(result: TradeStudyResult) -> dict[str, Any]:
        """Convert result to clean JSON serializable dictionary with metadata."""
        return result.model_dump(mode="json")

    @staticmethod
    def export_trade_study_markdown(result: TradeStudyResult) -> str:
        """Generate full publication-grade Markdown Trade Study Decision Package."""
        lines: list[str] = [
            f"# Project Aurora: Lunar Landing Site Trade Study Report ({result.trade_study_id})",
            "",
            "> **Gate M7 Operational Milestone:** Multi-Candidate Pareto Decision Package",
            f"> **Active Prioritization Posture:** `{result.active_posture.value}`",
            f"> **Recommended Site:** `{result.recommended_candidate_id}`",
            f"> **Cryptographic Integrity Digest:** `{result.provenance_digest}`",
            "",
            "---",
            "",
            "## 1. Executive Summary & Recommendation",
            "",
            (
                f"Under the **{result.active_posture.value}** posture, "
                f"site **{result.recommended_candidate_id}** is the optimal compromise."
            ),
            (
                f"- **Pareto Optimal Frontier:** `{len(result.pareto_frontier_candidate_ids)}` "
                f"of `{len(result.candidates)}` candidate sites are non-dominated."
            ),
            f"- **Reference Baseline Site:** `{result.baseline_candidate_id}`.",
            "",
            "### Criterion Weighting Allocation",
            "| Evaluation Dimension | Weight (%) | Metric Focus |",
            "| :--- | :--- | :--- |",
        ]

        for k, v in result.criterion_weights.items():
            lines.append(f"| `{k}` | {v * 100:.1f}% | 4-Dimensional Empirical Metric |")

        lines.extend(
            [
                "",
                "---",
                "",
                "## 2. Multi-Candidate Pareto Ranking Table",
                "",
                (
                    "| Rank | Candidate Site | Pareto Rank | Frontier? | "
                    "Safety | Mobility | Survival | Science | Composite Score |"
                ),
                ("| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"),
            ]
        )

        for i, c in enumerate(result.candidates, 1):
            frontier_badge = "★ FRONT 1" if c.is_pareto_optimal else f"FRONT {c.pareto_rank}"
            lines.append(
                f"| {i} | `{c.candidate_name}` (`{c.candidate_id}`) | {c.pareto_rank} | "
                f"**{frontier_badge}** | {c.landing_safety_score:.1f} | "
                f"{c.mobility_efficiency_score:.1f} | {c.energy_survival_score:.1f} | "
                f"{c.science_return_score:.1f} | **{c.composite_utility_score:.2f}** |"
            )

        lines.extend(
            [
                "",
                "---",
                "",
                "## 3. Pairwise Trade Matrix (Relative to Baseline)",
                "",
                f"Comparative trade deltas relative to baseline `{result.baseline_candidate_id}`:",
                "",
                (
                    "| Candidate Site | Δ Safety | Δ Mobility | Δ Survival | "
                    "Δ Science | Δ Composite | Marginal Gain (ΔSci / -ΔSafe) |"
                ),
                ("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |"),
            ]
        )

        for row in result.trade_matrix:
            ratio_str = (
                f"{row.marginal_trade_off_ratio:.2f}x"
                if row.marginal_trade_off_ratio is not None
                else "N/A"
            )
            lines.append(
                f"| `{row.candidate_name}` | {row.delta_safety_vs_baseline:+.1f} | "
                f"{row.delta_mobility_vs_baseline:+.1f} | {row.delta_survival_vs_baseline:+.1f} | "
                f"{row.delta_science_vs_baseline:+.1f} | **{row.composite_utility_delta:+.2f}** | "
                f"{ratio_str} |"
            )

        lines.extend(
            [
                "",
                "---",
                "",
                "## 4. Stakeholder Posture Sensitivity Analysis",
                "",
                "Site recommendations under varying stakeholder mission priorities:",
                "",
                "| Prioritization Posture | Top Recommended Site | Operational Emphasis |",
                "| :--- | :--- | :--- |",
            ]
        )

        for p_name, win_id in result.posture_sensitivity.items():
            lines.append(f"| `{p_name}` | `{win_id}` | Calibrated Multi-Criteria Weighting |")

        lines.extend(
            [
                "",
                "---",
                "",
                "## 5. Provenance & Egress Compliance",
                "",
                (
                    f"- **M6 Egress Policy:** `{result.redistribution_tier}` "
                    f"(`public_export_allowed = {result.public_export_allowed}`)."
                ),
                "- **Provenance Authority:** `NASA PDS Geosciences Node · LRO LOLA & LROC DTM`.",
                f"- **Integrity SHA-256 Digest:** `{result.provenance_digest}`.",
                "",
                "```text",
                result.disclaimer,
                "```",
                "",
            ]
        )

        return "\n".join(lines)
