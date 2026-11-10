"""Internal M2 candidate identity and validation contracts."""

from simulator.candidate_analysis.aggregation import (
    BatchEvidenceSummary,
    BatchFailureSummary,
    BatchProvenanceSummary,
    CandidateBatchSummary,
    CandidateFailureRecord,
    CandidateStatusCounts,
    FailureAttributionOrigin,
    FailureCodeSummary,
    ObservedDatasetProvenance,
    ProvenanceUniformityState,
    aggregate_batch_outcomes,
)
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
    CandidateExecutionFailure,
    CandidateExecutionOutcome,
    CandidateExecutionProvenance,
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
    "CandidateExecutionFailure",
    "CandidateExecutionOutcome",
    "CandidateExecutionProvenance",
    "CandidateExecutionStatus",
    "CandidateOrchestrationError",
    "ExecutionMode",
    "validate_candidates",
    "BatchEvidenceSummary",
    "BatchFailureSummary",
    "BatchProvenanceSummary",
    "CandidateBatchSummary",
    "CandidateFailureRecord",
    "CandidateStatusCounts",
    "FailureAttributionOrigin",
    "FailureCodeSummary",
    "ObservedDatasetProvenance",
    "ProvenanceUniformityState",
    "aggregate_batch_outcomes",
]
