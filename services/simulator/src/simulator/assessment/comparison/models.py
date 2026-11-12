"""Data models for multi-candidate comparison and sensitivity analysis in Gate G6."""

from __future__ import annotations

from pydantic import Field

from simulator.assessment.contracts import (
    AssessmentOutcome,
    ScoringCriterionId,
    StrictAssessmentModel,
)


class CandidateRankingEntry(StrictAssessmentModel):
    """Ranked candidate entry with explainable score and outcome breakdown."""

    rank: int = Field(ge=1, description="1-based ranking position.")
    candidate_id: str = Field(description="Unique candidate identifier.")
    candidate_name: str = Field(description="Human-readable candidate name.")
    outcome: AssessmentOutcome = Field(description="Assessment outcome.")
    suitability_score: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Composite score, populated only for evaluable candidates.",
    )
    is_evaluable: bool = Field(
        description="True if candidate satisfies hard constraints and sufficient data."
    )
    mandatory_violations: list[str] = Field(
        default_factory=list,
        description="Names of mandatory constraints violated by this candidate.",
    )
    warning_violations: list[str] = Field(
        default_factory=list,
        description="Names of preference warning constraints violated.",
    )
    criterion_scores: dict[ScoringCriterionId, float] = Field(
        default_factory=dict,
        description="Normalized criterion scores in [0, 1].",
    )
    summary_notes: str = Field(
        default="",
        description="Concise rationale for rank position and outcome.",
    )


class PairwiseComparison(StrictAssessmentModel):
    """Pairwise differentiation between two candidates."""

    candidate_a_id: str
    candidate_b_id: str
    score_delta: float | None = Field(
        default=None,
        description="Score difference (Score A - Score B). None if either candidate is not scored.",
    )
    leading_candidate_id: str | None = Field(
        default=None,
        description="Candidate with higher score, or None if tied/unscored.",
    )
    driver_criteria: list[str] = Field(
        default_factory=list,
        description="Criteria that most significantly differentiate candidate A and B.",
    )
    narrative: str = Field(description="Explainable natural-language comparison summary.")


class SensitivityScenarioResult(StrictAssessmentModel):
    """Result of evaluating candidates under an alternative weighting scenario."""

    scenario_name: str = Field(description="Name of the sensitivity scenario.")
    description: str = Field(description="Rationale for the alternative weights.")
    weights: dict[ScoringCriterionId, float] = Field(
        description="Alternative normalized weights applied."
    )
    rankings: list[str] = Field(
        description="Ordered list of candidate IDs in descending rank order."
    )
    scores: dict[str, float] = Field(
        description="Recomputed composite scores under alternative weights."
    )


class SensitivityAnalysisResult(StrictAssessmentModel):
    """Sensitivity analysis assessing candidate rank stability across weighting perturbations."""

    scenarios: list[SensitivityScenarioResult] = Field(
        description="Evaluated sensitivity scenarios."
    )
    rank_shifts: dict[str, dict[str, int]] = Field(
        description="Candidate ID -> (Scenario Name -> Rank position)."
    )
    max_rank_shifts: dict[str, int] = Field(
        description="Candidate ID -> Maximum absolute shift from baseline rank."
    )
    is_ranking_stable: bool = Field(
        description="True if top candidate remains invariant across all evaluated scenarios."
    )
    robustness_narrative: str = Field(
        description="Summary of ranking stability and vulnerabilities to weight changes."
    )


class MultiCandidateComparisonResult(StrictAssessmentModel):
    """Complete multi-candidate comparison output for Gate G6."""

    mission_profile_id: str = Field(
        description="Unique identifier of common mission profile applied."
    )
    mission_profile_name: str = Field(description="Common mission profile applied.")
    profile_version: str | int = Field(description="Version of mission profile.")
    scoring_model_version: str = Field(
        default="AURORA-G6-SCORING-V1.0.0",
        description="Scoring model version applied across all assessments.",
    )
    total_candidates: int = Field(ge=0, description="Total candidates evaluated.")
    evaluable_candidates: int = Field(ge=0, description="Candidates with numeric scores.")
    ineligible_candidates: int = Field(
        ge=0, description="Candidates rejected by hard constraints or missing data."
    )
    rankings: list[CandidateRankingEntry] = Field(
        description="Complete ordered rankings (evaluable first, then ineligible)."
    )
    evaluable_rankings: list[CandidateRankingEntry] = Field(
        default_factory=list,
        description="Segregated rankings of candidates satisfying hard constraints and data.",
    )
    insufficient_data_candidates: list[CandidateRankingEntry] = Field(
        default_factory=list,
        description="Segregated candidates excluded due to incomplete coverage or evidence.",
    )
    unsuitable_candidates: list[CandidateRankingEntry] = Field(
        default_factory=list,
        description="Segregated candidates rejected due to physical hard constraint violations.",
    )
    pairwise_comparisons: list[PairwiseComparison] = Field(
        default_factory=list,
        description="Pairwise differentiation between adjacent ranked candidates.",
    )
    sensitivity_analysis: SensitivityAnalysisResult | None = Field(
        default=None,
        description="Sensitivity analysis results if requested.",
    )
    comparison_notes: list[str] = Field(
        default_factory=list,
        description="Methodological notes and caveats regarding comparison validity.",
    )
