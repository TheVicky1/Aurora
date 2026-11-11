"""M2.3 batch aggregation models, metrics, and pure summarizing functions."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field, model_validator

from simulator.contracts import StrictInteger
from simulator.data_validation.models import CoverageState
from simulator.horizon.engine import _expected_sample_distances

if TYPE_CHECKING:
    from simulator.candidate_analysis.orchestration import (
        BatchCalculationConfiguration,
        BatchExecutionStatus,
        CandidateExecutionOutcome,
    )


class _AggregationModel(BaseModel):
    """Strict internal model base for M2.3 summary models."""

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
        strict=True,
    )


class CandidateStatusCounts(_AggregationModel):
    """Mutually exclusive candidate status counts preserving mathematical conservation."""

    total_submitted: StrictInteger = Field(ge=0)
    validated: StrictInteger = Field(ge=0)
    rejected: StrictInteger = Field(ge=0)
    execution_started: StrictInteger = Field(ge=0)
    completed: StrictInteger = Field(ge=0)
    partial: StrictInteger = Field(ge=0)
    failed: StrictInteger = Field(ge=0)
    blocked: StrictInteger = Field(ge=0)
    cancelled: StrictInteger = Field(ge=0)
    cancelled_after_execution: StrictInteger = Field(default=0, ge=0)

    @model_validator(mode="after")
    def verify_conservation(self) -> CandidateStatusCounts:
        """Enforce strict conservation invariants supported by the candidate lifecycle."""
        if self.total_submitted != self.validated + self.rejected:
            raise ValueError(
                f"total_submitted ({self.total_submitted}) must equal validated "
                f"({self.validated}) + rejected ({self.rejected})"
            )
        if self.validated != self.execution_started + self.blocked + self.cancelled:
            raise ValueError(
                f"validated ({self.validated}) must equal execution_started "
                f"({self.execution_started}) + blocked ({self.blocked}) + "
                f"cancelled ({self.cancelled})"
            )
        expected_started = (
            self.completed + self.partial + self.failed + self.cancelled_after_execution
        )
        if self.execution_started != expected_started:
            raise ValueError(
                f"execution_started ({self.execution_started}) must equal completed "
                f"({self.completed}) + partial ({self.partial}) + failed ({self.failed}) + "
                f"cancelled_after_execution ({self.cancelled_after_execution})"
            )
        return self


class ProvenanceUniformityState(str, Enum):
    """The uniformity state of dataset provenance across executed candidates."""

    UNIFORM = "UNIFORM"
    CONFLICTING = "CONFLICTING"
    NO_RECEIPTS = "NO_RECEIPTS"


class ObservedDatasetProvenance(_AggregationModel):
    """A distinct verified dataset provenance identity observed during the batch run."""

    dataset_identity: str
    manifest_identity: str
    dataset_checksum_sha256: str
    candidate_ids: tuple[str, ...]
    count: StrictInteger = Field(ge=1)


class BatchProvenanceSummary(_AggregationModel):
    """Aggregated dataset provenance and uniformity assessment across the batch."""

    configured_manifest_id: str
    uniformity_state: ProvenanceUniformityState
    distinct_datasets: tuple[ObservedDatasetProvenance, ...]
    unverified_candidate_ids: tuple[str, ...]
    redistribution_tier: str | None = None
    public_export_allowed: bool | None = None

    @property
    def is_uniform(self) -> bool:
        """True if all verified candidates bound to the exact same dataset digest."""
        return self.uniformity_state is ProvenanceUniformityState.UNIFORM

    @property
    def is_manifest_consistent(self) -> bool:
        """True if all observed datasets share the same manifest identity."""
        return len({d.manifest_identity for d in self.distinct_datasets}) <= 1

    @property
    def is_complete(self) -> bool:
        """True if all candidates produced verified provenance with zero unverified entries."""
        return len(self.distinct_datasets) > 0 and len(self.unverified_candidate_ids) == 0

    @property
    def canonical_checksum_sha256(self) -> str | None:
        """Return the verified checksum only if uniformity is established."""
        if self.uniformity_state is ProvenanceUniformityState.UNIFORM and self.distinct_datasets:
            return self.distinct_datasets[0].dataset_checksum_sha256
        return None


class FailureAttributionOrigin(str, Enum):
    """Distinguishes validation rejection issues from post-validation execution failures."""

    VALIDATION = "VALIDATION"
    EXECUTION = "EXECUTION"
    ORCHESTRATION = "ORCHESTRATION"


class CandidateFailureRecord(_AggregationModel):
    """A compact record associating a specific failure or issue with a candidate."""

    input_index: StrictInteger = Field(ge=0)
    candidate_id: str | None = None
    origin: FailureAttributionOrigin
    code: str
    message: str
    category: str | None = None
    scope: str | None = None
    attempt_count: StrictInteger = Field(ge=0)
    cleanup_failure: bool = False


class FailureCodeSummary(_AggregationModel):
    """Roll-up count of distinct issue/failure code occurrences across the batch."""

    origin: FailureAttributionOrigin
    code: str
    count: StrictInteger = Field(ge=1)


class BatchFailureSummary(_AggregationModel):
    """Structured failure and issue index retaining candidate and attempt attribution."""

    has_shared_integrity_failure: bool
    has_cleanup_failures: bool
    total_execution_attempts: StrictInteger = Field(ge=0)
    code_counts: tuple[FailureCodeSummary, ...]
    records: tuple[CandidateFailureRecord, ...]


class BatchEvidenceSummary(_AggregationModel):
    """Aggregate computational terrain evidence grounded strictly in HorizonProfileResult."""

    candidates_with_evidence: StrictInteger = Field(ge=0)
    evaluated_directions: StrictInteger = Field(ge=0)
    complete_directions: StrictInteger = Field(ge=0)
    partial_directions: StrictInteger = Field(ge=0)
    total_valid_samples: StrictInteger = Field(ge=0)
    total_missing_samples: StrictInteger = Field(ge=0)
    total_missing_intervals: StrictInteger = Field(ge=0)
    minimum_valid_distance_m: float | None = None
    maximum_valid_distance_m: float | None = None
    has_incomplete_evidence: bool

    @property
    def total_directions_evaluated(self) -> int:
        """Backward-compatible alias for evaluated_directions."""
        return self.evaluated_directions

    @property
    def complete_directions_count(self) -> int:
        """Backward-compatible alias for complete_directions."""
        return self.complete_directions

    @property
    def partial_directions_count(self) -> int:
        """Backward-compatible alias for partial_directions."""
        return self.partial_directions


class CandidateBatchSummary(_AggregationModel):
    """Immutable batch-level summary consolidating counts, evidence, failures, and provenance."""

    batch_status: str
    counts: CandidateStatusCounts
    evidence: BatchEvidenceSummary
    failures: BatchFailureSummary
    provenance: BatchProvenanceSummary

    def to_dict(self) -> dict[str, object]:
        """Return strict JSON-compatible dictionary without filesystem paths or NaN values."""
        evidence_dict = self.evidence.model_dump(mode="json")
        evidence_dict["total_directions_evaluated"] = self.evidence.evaluated_directions
        evidence_dict["complete_directions_count"] = self.evidence.complete_directions
        evidence_dict["partial_directions_count"] = self.evidence.partial_directions

        provenance_dict: dict[str, object] = {
            "configured_manifest_id": self.provenance.configured_manifest_id,
            "uniformity_state": self.provenance.uniformity_state.value,
            "distinct_datasets": [
                item.model_dump(mode="json") for item in self.provenance.distinct_datasets
            ],
            "unverified_candidate_ids": list(self.provenance.unverified_candidate_ids),
            "is_manifest_consistent": self.provenance.is_manifest_consistent,
            "is_complete": self.provenance.is_complete,
        }
        if self.provenance.redistribution_tier is not None:
            provenance_dict["redistribution_tier"] = self.provenance.redistribution_tier
        if self.provenance.public_export_allowed is not None:
            provenance_dict["public_export_allowed"] = self.provenance.public_export_allowed

        return {
            "batch_status": self.batch_status,
            "counts": self.counts.model_dump(mode="json"),
            "evidence": evidence_dict,
            "failures": {
                "has_shared_integrity_failure": self.failures.has_shared_integrity_failure,
                "has_cleanup_failures": self.failures.has_cleanup_failures,
                "total_execution_attempts": self.failures.total_execution_attempts,
                "code_counts": [item.model_dump(mode="json") for item in self.failures.code_counts],
                "records": [item.model_dump(mode="json") for item in self.failures.records],
            },
            "provenance": provenance_dict,
        }


def aggregate_batch_outcomes(
    configuration: BatchCalculationConfiguration,
    status: BatchExecutionStatus | str,
    outcomes: tuple[CandidateExecutionOutcome, ...],
) -> CandidateBatchSummary:
    """Pure, deterministic aggregation of authoritative candidate outcomes into a batch summary."""
    status_str = status.value if hasattr(status, "value") else str(status)

    # 1. Candidate count derivation
    completed = 0
    partial = 0
    failed = 0
    blocked = 0
    cancelled = 0
    cancelled_after_execution = 0
    rejected = 0

    for outcome in outcomes:
        status_val = (
            outcome.status.value if hasattr(outcome.status, "value") else str(outcome.status)
        )
        match status_val:
            case "COMPLETED":
                completed += 1
            case "PARTIAL":
                partial += 1
            case "FAILED":
                failed += 1
            case "BLOCKED":
                blocked += 1
            case "CANCELLED":
                if outcome.attempt_count > 0:
                    cancelled_after_execution += 1
                else:
                    cancelled += 1
            case "REJECTED":
                rejected += 1

    execution_started = completed + partial + failed + cancelled_after_execution
    validated = execution_started + blocked + cancelled
    total_submitted = len(outcomes)

    counts = CandidateStatusCounts(
        total_submitted=total_submitted,
        validated=validated,
        rejected=rejected,
        execution_started=execution_started,
        completed=completed,
        partial=partial,
        failed=failed,
        blocked=blocked,
        cancelled=cancelled,
        cancelled_after_execution=cancelled_after_execution,
    )

    # 2. Evidence summary derivation
    candidates_with_evidence = 0
    evaluated_directions = 0
    complete_directions = 0
    partial_directions = 0
    total_valid_samples = 0
    total_missing_samples = 0
    total_missing_intervals = 0
    min_distances: list[float] = []
    max_distances: list[float] = []

    for outcome in outcomes:
        profile = outcome.profile
        if profile is not None:
            candidates_with_evidence += 1
            for direction in profile.directions:
                evaluated_directions += 1
                if direction.coverage is CoverageState.COMPLETE:
                    complete_directions += 1
                elif direction.coverage is CoverageState.PARTIAL:
                    partial_directions += 1
                total_valid_samples += direction.valid_sample_count
                total_missing_samples += direction.missing_sample_count
                total_missing_intervals += len(direction.missing_intervals)

                if direction.valid_sample_count > 0 and direction.last_valid_distance_m is not None:
                    max_distances.append(direction.last_valid_distance_m)
                    if direction.controlling_distance_m is not None:
                        min_distances.append(direction.controlling_distance_m)
                        max_distances.append(direction.controlling_distance_m)
                    if direction.valid_sample_count == 1:
                        min_distances.append(direction.last_valid_distance_m)
                    else:
                        expected = _expected_sample_distances(
                            direction.requested_support_m, profile.sampling_interval_m
                        )
                        for dist in expected:
                            if dist > direction.last_valid_distance_m:
                                break
                            in_missing = any(
                                interval.start_m <= dist <= interval.end_m
                                for interval in direction.missing_intervals
                            )
                            if not in_missing:
                                min_distances.append(dist)
                                break

    has_incomplete_evidence = (
        partial_directions > 0
        or total_missing_samples > 0
        or partial > 0
        or candidates_with_evidence < validated
    )

    minimum_valid_distance_m = min(min_distances) if min_distances else None
    maximum_valid_distance_m = max(max_distances) if max_distances else None

    evidence = BatchEvidenceSummary(
        candidates_with_evidence=candidates_with_evidence,
        evaluated_directions=evaluated_directions,
        complete_directions=complete_directions,
        partial_directions=partial_directions,
        total_valid_samples=total_valid_samples,
        total_missing_samples=total_missing_samples,
        total_missing_intervals=total_missing_intervals,
        minimum_valid_distance_m=minimum_valid_distance_m,
        maximum_valid_distance_m=maximum_valid_distance_m,
        has_incomplete_evidence=has_incomplete_evidence,
    )

    # 3. Failure and issue attribution indexing
    failure_records: list[CandidateFailureRecord] = []
    code_counts_map: dict[tuple[FailureAttributionOrigin, str], int] = {}
    has_shared_integrity_failure = False
    has_cleanup_failures = False
    total_execution_attempts = 0

    for outcome in outcomes:
        total_execution_attempts += outcome.attempt_count
        # Record validation rejection issues
        for issue in outcome.validation_issues:
            key = (FailureAttributionOrigin.VALIDATION, issue.code)
            code_counts_map[key] = code_counts_map.get(key, 0) + 1
            failure_records.append(
                CandidateFailureRecord(
                    input_index=outcome.input_index,
                    candidate_id=outcome.candidate_id,
                    origin=FailureAttributionOrigin.VALIDATION,
                    code=issue.code,
                    message=issue.message,
                    category=None,
                    scope=None,
                    attempt_count=0,
                    cleanup_failure=False,
                )
            )

        # Record execution/orchestration failure details
        failure = outcome.failure
        if failure is not None:
            if failure.shared_integrity_failure:
                has_shared_integrity_failure = True
            if failure.cleanup_failure:
                has_cleanup_failures = True

            status_val = (
                outcome.status.value if hasattr(outcome.status, "value") else str(outcome.status)
            )
            if status_val in {"BLOCKED", "CANCELLED"}:
                origin = FailureAttributionOrigin.ORCHESTRATION
            else:
                origin = FailureAttributionOrigin.EXECUTION

            key = (origin, failure.code)
            code_counts_map[key] = code_counts_map.get(key, 0) + 1
            cat_val = (
                failure.category.value
                if hasattr(failure.category, "value")
                else (str(failure.category) if failure.category else None)
            )
            scope_val = (
                failure.scope.value
                if hasattr(failure.scope, "value")
                else (str(failure.scope) if failure.scope else None)
            )
            failure_records.append(
                CandidateFailureRecord(
                    input_index=outcome.input_index,
                    candidate_id=outcome.candidate_id,
                    origin=origin,
                    code=failure.code,
                    message=failure.message,
                    category=cat_val,
                    scope=scope_val,
                    attempt_count=outcome.attempt_count,
                    cleanup_failure=failure.cleanup_failure,
                )
            )

    code_counts_list = [
        FailureCodeSummary(origin=origin, code=code, count=count)
        for (origin, code), count in sorted(
            code_counts_map.items(), key=lambda item: (item[0][0].value, item[0][1])
        )
    ]

    failures = BatchFailureSummary(
        has_shared_integrity_failure=has_shared_integrity_failure,
        has_cleanup_failures=has_cleanup_failures,
        total_execution_attempts=total_execution_attempts,
        code_counts=tuple(code_counts_list),
        records=tuple(failure_records),
    )

    # 4. Provenance grouping and uniformity audit
    provenance_groups: dict[tuple[str, str, str], list[str]] = {}
    unverified_candidates: list[str] = []

    for outcome in outcomes:
        prov = outcome.provenance
        cid = outcome.candidate_id or f"input_index:{outcome.input_index}"
        if prov is not None and prov.dataset_checksum_sha256 is not None:
            dataset_id = prov.dataset_identity or ""
            manifest_id = prov.manifest_identity or ""
            checksum = prov.dataset_checksum_sha256
            key = (dataset_id, manifest_id, checksum)
            if key not in provenance_groups:
                provenance_groups[key] = []
            provenance_groups[key].append(cid)
        else:
            unverified_candidates.append(cid)

    distinct_datasets = [
        ObservedDatasetProvenance(
            dataset_identity=k[0],
            manifest_identity=k[1],
            dataset_checksum_sha256=k[2],
            candidate_ids=tuple(cids),
            count=len(cids),
        )
        for k, cids in sorted(provenance_groups.items(), key=lambda item: item[0])
    ]

    manifest_id_conflict = any(
        outcome.provenance is not None
        and outcome.provenance.manifest_id != configuration.manifest_id
        for outcome in outcomes
    )

    if not distinct_datasets:
        uniformity_state = ProvenanceUniformityState.NO_RECEIPTS
    elif len(distinct_datasets) == 1 and not manifest_id_conflict:
        uniformity_state = ProvenanceUniformityState.UNIFORM
    else:
        uniformity_state = ProvenanceUniformityState.CONFLICTING

    observed_tiers = [
        outcome.provenance.redistribution_tier
        for outcome in outcomes
        if outcome.provenance is not None and outcome.provenance.redistribution_tier is not None
    ]
    batch_redistribution_tier: str | None = None
    batch_public_allowed: bool | None = None
    if observed_tiers:
        tier_set = set(observed_tiers)
        if "BLOCKED" in tier_set:
            batch_redistribution_tier = "BLOCKED"
            batch_public_allowed = False
        elif "PRIVATE_RESEARCH_ONLY" in tier_set:
            batch_redistribution_tier = "PRIVATE_RESEARCH_ONLY"
            batch_public_allowed = False
        elif "CONDITIONAL" in tier_set:
            batch_redistribution_tier = "CONDITIONAL"
            batch_public_allowed = False
        elif tier_set == {"PUBLIC_ALLOWED"} and all(
            outcome.provenance.public_export_allowed is True
            for outcome in outcomes
            if outcome.provenance is not None and outcome.provenance.redistribution_tier is not None
        ):
            batch_redistribution_tier = "PUBLIC_ALLOWED"
            batch_public_allowed = True
        else:
            batch_redistribution_tier = "PRIVATE_RESEARCH_ONLY"
            batch_public_allowed = False

    provenance = BatchProvenanceSummary(
        configured_manifest_id=configuration.manifest_id,
        uniformity_state=uniformity_state,
        distinct_datasets=tuple(distinct_datasets),
        unverified_candidate_ids=tuple(unverified_candidates),
        redistribution_tier=batch_redistribution_tier,
        public_export_allowed=batch_public_allowed,
    )

    return CandidateBatchSummary(
        batch_status=status_str,
        counts=counts,
        evidence=evidence,
        failures=failures,
        provenance=provenance,
    )
