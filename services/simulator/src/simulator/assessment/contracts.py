"""Project Aurora Gate G6: Mission-Specific Landing-Site Assessment Engine Contracts.

Defines domain models, enums, outcomes, constraint results, score breakdowns,
footprint statistics, and traceable provenance for mission landing site evaluations.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictAssessmentModel(BaseModel):
    """Base model enforcing immutability, strict type checking, and forbidding extra fields."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
    )


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class AssessmentOutcome(StrEnum):
    """Approved scientific assessment outcome representing the decision state."""

    SUITABLE = "SUITABLE"
    CONDITIONALLY_SUITABLE = "CONDITIONALLY_SUITABLE"
    UNSUITABLE = "UNSUITABLE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    NOT_EVALUATED = "NOT_EVALUATED"


class ConstraintEvaluationStatus(StrEnum):
    """Evaluation status of an individual mission constraint."""

    PASSED = "PASSED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class ConstraintSeverity(StrEnum):
    """Severity level of a mission constraint."""

    MANDATORY = "MANDATORY"  # Violation forces UNSUITABLE outcome
    PREFERENCE_WARNING = "PREFERENCE_WARNING"  # Violation yields caveat / CONDITIONALLY_SUITABLE


class FootprintShape(StrEnum):
    """Geometric shape of a candidate landing footprint."""

    CIRCULAR = "CIRCULAR"
    RECTANGULAR = "RECTANGULAR"


class ScoringCriterionId(StrEnum):
    """Supported scientific scoring criteria identifiers."""

    SLOPE = "SLOPE"
    ROUGHNESS = "ROUGHNESS"
    ILLUMINATION = "ILLUMINATION"
    SHADOW_DURATION = "SHADOW_DURATION"
    DATA_CONFIDENCE = "DATA_CONFIDENCE"


class AssessmentUncertaintyState(StrEnum):
    """Uncertainty representation state for an assessment."""

    UNMODELLED = "UNMODELLED"
    PARAMETRIC_TOLERANCE = "PARAMETRIC_TOLERANCE"
    MEASURED_PROPAGATION = "MEASURED_PROPAGATION"


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------
class AssessmentProvenance(StrictAssessmentModel):
    """Traceable scientific provenance for all G6 landing-site assessments."""

    candidate_id: str
    candidate_version: int = Field(ge=1)
    candidate_scientific_version: int = Field(default=1, ge=1)
    candidate_record_version: int = Field(default=1, ge=1)
    candidate_fingerprint: str = Field(
        default="", description="Deterministic SHA-256 scientific fingerprint."
    )
    mission_profile_id: str
    mission_profile_version: int = Field(ge=1)
    mission_profile_fingerprint: str = Field(
        default="", description="Deterministic SHA-256 fingerprint of mission parameters."
    )
    terrain_dataset_id: str
    terrain_crs: str
    simulation_reference_id: str | None = None
    assessment_engine_version: str = "AURORA-G6-ENGINE-V1.0.0"
    scoring_model_version: str = "AURORA-G6-SCORING-V1.0.0"
    evaluation_timestamp_utc: str
    calculation_method: str = "TWO_STAGE_CONSTRAINED_WEIGHTED_ASSESSMENT"
    metadata: dict[str, str] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Footprint Statistics
# ---------------------------------------------------------------------------
class FootprintTerrainStatistics(StrictAssessmentModel):
    """Quantitative terrain statistics aggregated across an entire landing footprint."""

    mean_slope_deg: float = Field(ge=0.0, le=90.0)
    max_slope_deg: float = Field(ge=0.0, le=90.0)
    p95_slope_deg: float = Field(ge=0.0, le=90.0)
    p50_slope_deg: float = Field(ge=0.0, le=90.0)
    fraction_below_slope_threshold: float = Field(ge=0.0, le=1.0)
    mean_roughness_m: float = Field(
        ge=0.0,
        description="Median-referenced RMS elevation dispersion: sqrt(mean((Z - Z_median)^2))",
    )
    mad_roughness_m: float = Field(
        default=0.0,
        ge=0.0,
        description="Median-referenced Mean Absolute Deviation (MAD): mean(|Z - Z_median|)",
    )
    max_roughness_m: float = Field(ge=0.0)
    total_footprint_cells: int = Field(gt=0)
    valid_terrain_cells: int = Field(ge=0)
    missing_terrain_cells: int = Field(ge=0)
    terrain_coverage_fraction: float = Field(ge=0.0, le=1.0)
    vertical_uncertainty_m: float | None = Field(default=None, ge=0.0)


class FootprintIlluminationStatistics(StrictAssessmentModel):
    """Quantitative illumination statistics aggregated across an entire landing footprint."""

    mean_illumination_fraction: float = Field(ge=0.0, le=1.0)
    min_illumination_fraction: float = Field(ge=0.0, le=1.0)
    max_continuous_darkness_seconds: float = Field(ge=0.0)
    fraction_meeting_illum_threshold: float = Field(ge=0.0, le=1.0)
    persistent_shadow_cell_fraction: float = Field(ge=0.0, le=1.0)
    intermittent_cell_fraction: float = Field(ge=0.0, le=1.0)
    total_temporal_samples: int = Field(ge=0)
    valid_temporal_samples: int = Field(ge=0)
    temporal_coverage_fraction: float = Field(ge=0.0, le=1.0)
    psr_candidate_present: bool = False
    psr_classification: str = "NOT_EVALUATED"
    is_spatial_footprint_resolved: bool = True
    spatial_footprint_coverage_fraction: float = Field(default=1.0, ge=0.0, le=1.0)
    spatial_correspondence_notes: tuple[str, ...] = Field(default_factory=tuple)


# ---------------------------------------------------------------------------
# Constraint & Criterion Models
# ---------------------------------------------------------------------------
class ConstraintEvaluationResult(StrictAssessmentModel):
    """Evaluation result for one mission requirement against observed evidence."""

    constraint_id: str
    name: str
    severity: ConstraintSeverity
    status: ConstraintEvaluationStatus
    threshold_value: float
    observed_value: float | None = None
    units: str
    margin: float | None = None
    rationale: str


class CriterionScore(StrictAssessmentModel):
    """Normalized score and weight contribution for an individual assessment criterion."""

    criterion_id: ScoringCriterionId
    name: str
    raw_value: float | None = None
    normalized_score: float = Field(ge=0.0, le=1.0)
    weight: float = Field(ge=0.0, le=1.0)
    weighted_contribution: float = Field(ge=0.0, le=100.0)
    rationale: str


# ---------------------------------------------------------------------------
# Assessment Result
# ---------------------------------------------------------------------------
class CandidateAssessmentResult(StrictAssessmentModel):
    """Consolidated quantitative mission suitability assessment for one candidate site."""

    candidate_id: str
    candidate_name: str
    profile_id: str
    profile_name: str
    outcome: AssessmentOutcome
    suitability_score: float | None = Field(default=None, ge=0.0, le=100.0)
    is_evaluable: bool
    hard_constraints_passed: bool
    conditions_and_caveats: tuple[str, ...] = Field(default_factory=tuple)
    failed_constraints: tuple[str, ...] = Field(default_factory=tuple)
    constraint_evaluations: tuple[ConstraintEvaluationResult, ...] = Field(default_factory=tuple)
    criterion_scores: tuple[CriterionScore, ...] = Field(default_factory=tuple)
    terrain_statistics: FootprintTerrainStatistics | None = None
    illumination_statistics: FootprintIlluminationStatistics | None = None
    spatial_coverage_fraction: float = Field(ge=0.0, le=1.0)
    temporal_coverage_fraction: float = Field(ge=0.0, le=1.0)
    uncertainty_state: AssessmentUncertaintyState = AssessmentUncertaintyState.UNMODELLED
    explanation_summary: str
    provenance: AssessmentProvenance

    @model_validator(mode="after")
    def validate_outcome_and_score_consistency(self) -> CandidateAssessmentResult:
        """Enforce strict invariant: failed constraints cannot receive suitability scores."""
        if self.suitability_score is not None:
            if not self.hard_constraints_passed:
                raise ValueError(
                    "A candidate with failed hard constraints (hard_constraints_passed=False) "
                    "cannot carry a suitability score. Hard constraints cannot be "
                    "overridden by scores."
                )
            if not self.is_evaluable:
                raise ValueError(
                    "A non-evaluable candidate (is_evaluable=False) cannot carry "
                    "a suitability score."
                )
            if self.outcome in (AssessmentOutcome.UNSUITABLE, AssessmentOutcome.INSUFFICIENT_DATA):
                raise ValueError(
                    f"A candidate with outcome '{self.outcome.value}' cannot carry "
                    "a suitability score."
                )
        return self


class G7HandoffBundle(StrictAssessmentModel):
    """Traceable scientific handoff bundle transferring G6 results to Gate G7."""

    mission_profile_id: str = Field(description="Unique mission profile identifier.")
    mission_profile_name: str = Field(description="Human-readable mission profile name.")
    profile_version: str | int = Field(description="Version string of the mission profile applied.")
    candidate_assessments: tuple[CandidateAssessmentResult, ...] = Field(
        description="Immutable tuple of evaluated candidate assessment results."
    )
    ranked_candidate_ids: tuple[str, ...] = Field(
        description="Candidate IDs in ranked preference order."
    )
    candidate_fingerprints: dict[str, str] = Field(
        default_factory=dict,
        description="Candidate ID -> deterministic scientific fingerprint (SHA-256).",
    )
    candidate_versions: dict[str, dict[str, int]] = Field(
        default_factory=dict,
        description="Candidate ID -> {scientific_version, record_version}.",
    )
    total_evaluated: int = Field(ge=0, description="Total candidates evaluated.")
    evaluable_count: int = Field(ge=0, description="Count of evaluable candidates.")
    ineligible_count: int = Field(
        ge=0, description="Count of rejected or data-deficient candidates."
    )
    handoff_timestamp_utc: str = Field(description="ISO-8601 UTC timestamp of G6 handoff.")
    provenance: AssessmentProvenance = Field(
        description="Comprehensive audit provenance for the entire assessment suite."
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Supplemental metadata or integration flags for Gate G7.",
    )
