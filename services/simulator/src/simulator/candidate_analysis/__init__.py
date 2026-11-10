"""Internal M2 candidate identity and validation contracts."""

from simulator.candidate_analysis.models import (
    CandidateSite,
    CandidateValidationIssue,
    CandidateValidationOutcome,
    CandidateValidationStatus,
)
from simulator.candidate_analysis.orchestration import (
    BatchCalculationConfiguration,
    BatchExecutionStatus,
    CandidateBatchOrchestrator,
    CandidateBatchResult,
    CandidateExecutionOutcome,
    CandidateExecutionStatus,
    CandidateOrchestrationError,
    ExecutionMode,
)
from simulator.candidate_analysis.validation import (
    CandidateCollectionValidationError,
    validate_candidates,
)

__all__ = [
    "CandidateSite",
    "CandidateValidationIssue",
    "CandidateValidationOutcome",
    "CandidateValidationStatus",
    "CandidateCollectionValidationError",
    "BatchCalculationConfiguration",
    "BatchExecutionStatus",
    "CandidateBatchOrchestrator",
    "CandidateBatchResult",
    "CandidateExecutionOutcome",
    "CandidateExecutionStatus",
    "CandidateOrchestrationError",
    "ExecutionMode",
    "validate_candidates",
]
