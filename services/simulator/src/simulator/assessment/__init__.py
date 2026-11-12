"""Project Aurora Gate G6: Mission-Specific Landing-Site Assessment Engine.

Provides candidate site representation, footprint-wide terrain and illumination evaluation,
two-stage mission constraint enforcement, explainable weighted suitability scoring,
multi-candidate ranking with sensitivity analysis, and traceable G7 handoff packaging.
"""

from simulator.assessment.candidate import (
    CandidateSite,
    CandidateSiteManager,
    FootprintShape,
    LandingFootprint,
)
from simulator.assessment.comparison import (
    CandidateRankingEntry,
    MultiCandidateComparisonEngine,
    MultiCandidateComparisonResult,
    PairwiseComparison,
    SensitivityAnalysisResult,
    SensitivityAnalyzer,
    SensitivityScenarioResult,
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
    G7HandoffBundle,
    ScoringCriterionId,
    StrictAssessmentModel,
)
from simulator.assessment.illumination import FootprintIlluminationEvaluator
from simulator.assessment.mission import (
    MissionConstraint,
    MissionProfile,
    ScoringWeights,
)
from simulator.assessment.scoring import (
    SuitabilityScoringEngine,
    normalize_data_confidence_score,
    normalize_illumination_score,
    normalize_roughness_score,
    normalize_shadow_duration_score,
    normalize_slope_score,
)
from simulator.assessment.service import LandingSiteAssessmentService
from simulator.assessment.terrain import FootprintTerrainEvaluator

__all__ = [
    "AssessmentOutcome",
    "AssessmentProvenance",
    "AssessmentUncertaintyState",
    "CandidateAssessmentResult",
    "CandidateRankingEntry",
    "CandidateSite",
    "CandidateSiteManager",
    "ConstraintEvaluationResult",
    "ConstraintEvaluationStatus",
    "ConstraintSeverity",
    "CriterionScore",
    "FootprintIlluminationEvaluator",
    "FootprintIlluminationStatistics",
    "FootprintShape",
    "FootprintTerrainEvaluator",
    "FootprintTerrainStatistics",
    "G7HandoffBundle",
    "LandingFootprint",
    "LandingSiteAssessmentService",
    "MissionConstraint",
    "MissionProfile",
    "MultiCandidateComparisonEngine",
    "MultiCandidateComparisonResult",
    "PairwiseComparison",
    "ScoringCriterionId",
    "ScoringWeights",
    "SensitivityAnalysisResult",
    "SensitivityAnalyzer",
    "SensitivityScenarioResult",
    "StrictAssessmentModel",
    "SuitabilityScoringEngine",
    "normalize_data_confidence_score",
    "normalize_illumination_score",
    "normalize_roughness_score",
    "normalize_shadow_duration_score",
    "normalize_slope_score",
]
