"""Internal, bounded orchestration of independent M1 candidate calculations."""

from __future__ import annotations

import math
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from enum import Enum
from threading import Event
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from simulator.candidate_analysis.aggregation import (
    CandidateBatchSummary,
    aggregate_batch_outcomes,
)
from simulator.candidate_analysis.models import (
    CandidateSite,
    CandidateValidationIssue,
    CandidateValidationOutcome,
    CandidateValidationStatus,
)
from simulator.candidate_analysis.validation import validate_candidates
from simulator.contracts import FiniteNumber, NonNegativeMeters, PositiveFiniteNumber, StrictInteger
from simulator.data_validation.models import CoverageState
from simulator.horizon.models import HorizonProfileResult, HorizonRequest
from simulator.terrain_adapter.service import (
    SyntheticHorizonApplicationService,
    SyntheticHorizonCalculation,
    SyntheticHorizonCalculationError,
    SyntheticHorizonFailure,
    SyntheticHorizonFailureCategory,
    SyntheticHorizonFailureScope,
    SyntheticHorizonProvenanceReceipt,
)

_MAX_VERIFIED_CONCURRENT_CALCULATIONS = 2


class _OrchestrationModel(BaseModel):
    """Strict internal model base for M2.2 configuration and outcomes."""

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
        strict=True,
    )


class CandidateExecutionStatus(str, Enum):
    """The approved per-candidate M2.2 execution states."""

    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class BatchExecutionStatus(str, Enum):
    """The approved M2.2 batch-level execution states."""

    COMPLETED = "COMPLETED"
    COMPLETED_WITH_ISSUES = "COMPLETED_WITH_ISSUES"
    ABORTED = "ABORTED"
    CANCELLED = "CANCELLED"


class ExecutionMode(str, Enum):
    """Scheduling modes supported by the synchronous M1 service boundary."""

    SEQUENTIAL = "SEQUENTIAL"
    CONCURRENT = "CONCURRENT"


class CandidateOrchestrationError(ValueError):
    """Raised for invalid internal orchestration configuration or dependencies."""


class BatchCalculationConfiguration(_OrchestrationModel):
    """Shared, explicit M1 request configuration for one candidate batch."""

    manifest_id: str
    observer_height_m: NonNegativeMeters
    azimuths_deg: tuple[FiniteNumber, ...] = Field(min_length=1)
    maximum_distance_m: PositiveFiniteNumber
    sampling_interval_m: PositiveFiniteNumber
    execution_mode: ExecutionMode = ExecutionMode.SEQUENTIAL
    max_concurrent_calculations: StrictInteger = Field(
        default=_MAX_VERIFIED_CONCURRENT_CALCULATIONS,
        ge=1,
        le=_MAX_VERIFIED_CONCURRENT_CALCULATIONS,
    )
    maximum_attempts: StrictInteger = Field(default=1, ge=1, le=2)

    @field_validator("manifest_id")
    @classmethod
    def manifest_identifier_must_be_present(cls, value: str) -> str:
        """Require explicit selection while leaving resolver authority to M1."""
        if not value.strip():
            raise ValueError("manifest_id must not be blank")
        return value

    @field_validator("azimuths_deg")
    @classmethod
    def azimuths_must_use_existing_horizon_range(
        cls, value: tuple[float, ...]
    ) -> tuple[float, ...]:
        """Reject values that cannot form valid D1-05 horizon requests."""
        if any(not math.isfinite(azimuth) or not 0.0 <= azimuth < 360.0 for azimuth in value):
            raise ValueError("azimuths_deg values must be finite and in [0, 360)")
        return value


class CandidateExecutionFailure(_OrchestrationModel):
    """Safe internal failure information without raw exception details."""

    code: str
    message: str
    shared_integrity_failure: bool = False
    category: SyntheticHorizonFailureCategory | None = None
    scope: SyntheticHorizonFailureScope | None = None
    retry_eligible: bool = False
    cleanup_failure: bool = False


class OrderedSourceSummary(_OrchestrationModel):
    """Path-free source entry carried in M2 provenance when G3 bundles execute."""

    source_id: str
    product_identifier: str
    dataset_checksum_sha256: str
    origin_class: str
    redistribution_tier: str
    native_resolution_m: PositiveFiniteNumber
    elevation_uncertainty_m: float | None = None
    role: str = "primary"
    used_in_profile: bool = True


class CandidateExecutionProvenance(_OrchestrationModel):
    """M2.2 provenance retained for a later comparison/provenance milestone."""

    candidate: CandidateSite
    manifest_id: str
    dataset_identity: str | None = None
    manifest_identity: str | None = None
    dataset_checksum_sha256: str | None = None
    observer_height_m: NonNegativeMeters
    azimuths_deg: tuple[FiniteNumber, ...]
    maximum_distance_m: PositiveFiniteNumber
    sampling_interval_m: PositiveFiniteNumber
    bundle_digest_sha256: str | None = None
    redistribution_tier: str | None = None
    public_export_allowed: bool | None = None
    crs_status: str | None = None
    crs_provisional: bool | None = None
    seam_blend_mode: str | None = None
    ordered_sources: tuple[OrderedSourceSummary, ...] = ()


class CandidateExecutionOutcome(_OrchestrationModel):
    """One deterministic candidate result or a safe non-execution outcome."""

    input_index: StrictInteger = Field(ge=0)
    candidate_id: str | None = None
    status: CandidateExecutionStatus
    validation_issues: tuple[CandidateValidationIssue, ...] = ()
    provenance: CandidateExecutionProvenance | None = None
    profile: HorizonProfileResult | None = None
    failure: CandidateExecutionFailure | None = None
    attempt_count: StrictInteger = Field(ge=0)

    @model_validator(mode="after")
    def status_must_match_payload(self) -> CandidateExecutionOutcome:
        """Keep rejected, successful, and non-executed outcomes unambiguous."""
        if self.status is CandidateExecutionStatus.REJECTED:
            if (
                not self.validation_issues
                or self.provenance is not None
                or self.profile is not None
            ):
                raise ValueError(
                    "rejected outcomes require validation issues and no execution payload"
                )
        elif self.status in {CandidateExecutionStatus.COMPLETED, CandidateExecutionStatus.PARTIAL}:
            if self.provenance is None or self.profile is None or self.failure is not None:
                raise ValueError(
                    "successful outcomes require provenance and a profile without failure"
                )
        elif self.provenance is None or self.profile is not None or self.failure is None:
            raise ValueError(
                "non-successful execution outcomes require provenance and failure details"
            )
        return self

    def to_dict(self) -> dict[str, object]:
        """Return a strict-JSON-compatible internal representation."""
        return {
            "input_index": self.input_index,
            "candidate_id": self.candidate_id,
            "status": self.status.value,
            "validation_issues": [
                issue.model_dump(mode="json") for issue in self.validation_issues
            ],
            "provenance": (
                self.provenance.model_dump(mode="json") if self.provenance is not None else None
            ),
            "profile": self.profile.to_dict() if self.profile is not None else None,
            "failure": self.failure.model_dump(mode="json") if self.failure is not None else None,
            "attempt_count": self.attempt_count,
        }


class CandidateBatchResult(_OrchestrationModel):
    """Minimal M2.2/M2.3 batch result with authoritative outcomes and derived summary."""

    configuration: BatchCalculationConfiguration
    status: BatchExecutionStatus
    outcomes: tuple[CandidateExecutionOutcome, ...]
    summary: CandidateBatchSummary

    @model_validator(mode="before")
    @classmethod
    def populate_summary(cls, data: object) -> object:
        """Derive the batch summary automatically if omitted during construction."""
        if isinstance(data, dict) and data.get("summary") is None:
            if "configuration" in data and "status" in data and "outcomes" in data:
                try:
                    data_copy = dict(data)
                    raw_config = data_copy["configuration"]
                    config = (
                        raw_config
                        if isinstance(raw_config, BatchCalculationConfiguration)
                        else BatchCalculationConfiguration.model_validate(raw_config)
                    )
                    raw_status = data_copy["status"]
                    status = (
                        raw_status
                        if isinstance(raw_status, BatchExecutionStatus)
                        else BatchExecutionStatus(raw_status)
                    )
                    raw_outcomes = data_copy["outcomes"]
                    if not isinstance(raw_outcomes, (list, tuple)):
                        return data
                    validated_outcomes = tuple(
                        o
                        if isinstance(o, CandidateExecutionOutcome)
                        else CandidateExecutionOutcome.model_validate(o)
                        for o in raw_outcomes
                    )
                    data_copy["configuration"] = config
                    data_copy["status"] = status
                    data_copy["outcomes"] = validated_outcomes
                    data_copy["summary"] = aggregate_batch_outcomes(
                        config, status, validated_outcomes
                    )
                    return data_copy
                except Exception:
                    return data
        return data

    def to_dict(self) -> dict[str, object]:
        """Return deterministic, strict-JSON-compatible batch data."""
        return {
            "configuration": self.configuration.model_dump(mode="json"),
            "status": self.status.value,
            "outcomes": [outcome.to_dict() for outcome in self.outcomes],
            "summary": self.summary.to_dict(),
        }


class HorizonCalculationService(Protocol):
    """The only M1 boundary M2.2 may invoke."""

    def calculate_with_receipt(
        self, *, manifest_id: str, request: HorizonRequest
    ) -> SyntheticHorizonCalculation:
        """Perform one independently resource-scoped M1 calculation with a receipt."""


@dataclass(frozen=True)
class _ExecutionAttempt:
    """Internal worker return value, separated from public M2.2 outcomes."""

    profile: HorizonProfileResult | None
    receipt: SyntheticHorizonProvenanceReceipt | None
    failure: CandidateExecutionFailure | None
    attempt_count: int


def _failure_for(failure: SyntheticHorizonFailure) -> CandidateExecutionFailure:
    """Preserve M1's stable safe failure receipt without exception inspection."""
    return CandidateExecutionFailure(
        code=failure.code,
        message=failure.message,
        shared_integrity_failure=(failure.scope is SyntheticHorizonFailureScope.SHARED_DATASET),
        category=failure.category,
        scope=failure.scope,
        retry_eligible=failure.retry_eligible,
        cleanup_failure=failure.cleanup_failure,
    )


class CandidateBatchOrchestrator:
    """Execute validated candidates through M1 with deterministic bounded scheduling."""

    def __init__(self, service: HorizonCalculationService) -> None:
        """Retain the injected M1 application service, never M1 internals."""
        if not isinstance(service, SyntheticHorizonApplicationService) and not callable(
            getattr(service, "calculate_with_receipt", None)
        ):
            raise CandidateOrchestrationError("service must provide M1 calculate_with_receipt()")
        self._service = service

    @staticmethod
    def _provenance(
        candidate: CandidateSite,
        configuration: BatchCalculationConfiguration,
        receipt: SyntheticHorizonProvenanceReceipt | None,
    ) -> CandidateExecutionProvenance:
        """Record receipt data only when the exact M1/G3 lifecycle supplied it."""
        raw_sources = getattr(receipt, "ordered_sources", ()) if receipt is not None else ()
        ordered_sources = tuple(
            OrderedSourceSummary(
                source_id=item.source_id,
                product_identifier=item.product_identifier,
                dataset_checksum_sha256=item.dataset_checksum_sha256,
                origin_class=(
                    item.origin_class.value
                    if hasattr(item.origin_class, "value")
                    else str(item.origin_class)
                ),
                redistribution_tier=(
                    item.redistribution_tier.value
                    if hasattr(item.redistribution_tier, "value")
                    else str(item.redistribution_tier)
                ),
                native_resolution_m=float(item.native_resolution_m),
                elevation_uncertainty_m=item.elevation_uncertainty_m,
                role=item.role,
                used_in_profile=bool(item.used_in_profile),
            )
            for item in raw_sources
        )
        raw_tier = getattr(receipt, "redistribution_tier", None) if receipt is not None else None
        redistribution_tier = raw_tier.value if hasattr(raw_tier, "value") else raw_tier
        return CandidateExecutionProvenance(
            candidate=candidate,
            manifest_id=configuration.manifest_id,
            dataset_identity=receipt.dataset_identity if receipt is not None else None,
            manifest_identity=receipt.manifest_identity if receipt is not None else None,
            dataset_checksum_sha256=(
                receipt.dataset_checksum_sha256 if receipt is not None else None
            ),
            observer_height_m=configuration.observer_height_m,
            azimuths_deg=configuration.azimuths_deg,
            maximum_distance_m=configuration.maximum_distance_m,
            sampling_interval_m=configuration.sampling_interval_m,
            bundle_digest_sha256=(
                getattr(receipt, "bundle_digest_sha256", None) if receipt is not None else None
            ),
            redistribution_tier=redistribution_tier,
            public_export_allowed=(
                getattr(receipt, "public_export_allowed", None) if receipt is not None else None
            ),
            crs_status=getattr(receipt, "crs_status", None) if receipt is not None else None,
            crs_provisional=(
                getattr(receipt, "crs_provisional", None) if receipt is not None else None
            ),
            seam_blend_mode=(
                getattr(receipt, "seam_blend_mode", None) if receipt is not None else None
            ),
            ordered_sources=ordered_sources,
        )

    @staticmethod
    def _request(
        candidate: CandidateSite, configuration: BatchCalculationConfiguration
    ) -> HorizonRequest:
        """Map the approved separate coordinate and observer-height values to M1."""
        return HorizonRequest(
            observer=candidate.coordinate,
            observer_height_m=configuration.observer_height_m,
            azimuths_deg=configuration.azimuths_deg,
            maximum_distance_m=configuration.maximum_distance_m,
            sampling_interval_m=configuration.sampling_interval_m,
        )

    def _execute(
        self, candidate: CandidateSite, configuration: BatchCalculationConfiguration
    ) -> _ExecutionAttempt:
        """Call M1 with explicit, bounded retry only for classified local failures."""
        request = self._request(candidate, configuration)
        for attempt in range(1, configuration.maximum_attempts + 1):
            try:
                calculation = self._service.calculate_with_receipt(
                    manifest_id=configuration.manifest_id, request=request
                )
                return _ExecutionAttempt(
                    profile=calculation.profile,
                    receipt=calculation.provenance,
                    failure=None,
                    attempt_count=attempt,
                )
            except SyntheticHorizonCalculationError as error:
                failure = error.failure
                if (
                    failure.retry_eligible
                    and failure.scope is SyntheticHorizonFailureScope.CANDIDATE_LOCAL
                    and attempt < configuration.maximum_attempts
                ):
                    continue
                return _ExecutionAttempt(
                    profile=None,
                    receipt=error.provenance,
                    failure=_failure_for(failure),
                    attempt_count=attempt,
                )
            except Exception:
                return _ExecutionAttempt(
                    profile=None,
                    receipt=None,
                    failure=CandidateExecutionFailure(
                        code="M1_CONTRACT_FAILURE",
                        message="M1 did not return a structured calculation receipt",
                    ),
                    attempt_count=attempt,
                )
        raise AssertionError("bounded attempt loop must return an execution attempt")

    @staticmethod
    def _success_status(profile: HorizonProfileResult) -> CandidateExecutionStatus:
        """Preserve M1 incomplete evidence rather than promoting it to completion."""
        return (
            CandidateExecutionStatus.COMPLETED
            if all(direction.coverage is CoverageState.COMPLETE for direction in profile.directions)
            else CandidateExecutionStatus.PARTIAL
        )

    def _outcome_from_attempt(
        self,
        validation: CandidateValidationOutcome,
        configuration: BatchCalculationConfiguration,
        attempt: _ExecutionAttempt,
    ) -> CandidateExecutionOutcome:
        """Attach one M1 attempt to its original validated candidate identity."""
        candidate = validation.candidate
        if candidate is None:
            raise CandidateOrchestrationError("only validated candidates may be executed")
        provenance = self._provenance(candidate, configuration, attempt.receipt)
        if attempt.profile is not None:
            return CandidateExecutionOutcome(
                input_index=validation.input_index,
                candidate_id=candidate.candidate_id,
                status=self._success_status(attempt.profile),
                provenance=provenance,
                profile=attempt.profile,
                attempt_count=attempt.attempt_count,
            )
        if attempt.failure is None:
            raise CandidateOrchestrationError(
                "execution attempt did not return a result or failure"
            )
        return CandidateExecutionOutcome(
            input_index=validation.input_index,
            candidate_id=candidate.candidate_id,
            status=CandidateExecutionStatus.FAILED,
            provenance=provenance,
            failure=attempt.failure,
            attempt_count=attempt.attempt_count,
        )

    def _non_execution_outcome(
        self,
        validation: CandidateValidationOutcome,
        configuration: BatchCalculationConfiguration,
        *,
        status: CandidateExecutionStatus,
        failure: CandidateExecutionFailure,
    ) -> CandidateExecutionOutcome:
        """Represent a valid candidate that was intentionally not sent to M1."""
        candidate = validation.candidate
        if candidate is None:
            raise CandidateOrchestrationError(
                "only validated candidates may be blocked or cancelled"
            )
        return CandidateExecutionOutcome(
            input_index=validation.input_index,
            candidate_id=candidate.candidate_id,
            status=status,
            provenance=self._provenance(candidate, configuration, None),
            failure=failure,
            attempt_count=0,
        )

    @staticmethod
    def _rejected_outcome(validation: CandidateValidationOutcome) -> CandidateExecutionOutcome:
        """Carry M2.1 rejection data forward without invoking M1."""
        return CandidateExecutionOutcome(
            input_index=validation.input_index,
            candidate_id=validation.candidate_id,
            status=CandidateExecutionStatus.REJECTED,
            validation_issues=validation.issues,
            attempt_count=0,
        )

    def _execute_sequential(
        self,
        eligible: tuple[CandidateValidationOutcome, ...],
        configuration: BatchCalculationConfiguration,
        cancellation_event: Event | None,
        outcomes: dict[int, CandidateExecutionOutcome],
    ) -> tuple[bool, bool]:
        """Execute in source order and stop safely after cancellation or integrity failure."""
        cancelled = False
        aborted = False
        for position, validation in enumerate(eligible):
            if cancellation_event is not None and cancellation_event.is_set():
                cancelled = True
                for pending in eligible[position:]:
                    outcomes[pending.input_index] = self._non_execution_outcome(
                        pending,
                        configuration,
                        status=CandidateExecutionStatus.CANCELLED,
                        failure=CandidateExecutionFailure(
                            code="CANCELLED", message="batch cancellation requested"
                        ),
                    )
                break
            attempt = self._execute(validation.candidate, configuration)  # type: ignore[arg-type]
            outcome = self._outcome_from_attempt(validation, configuration, attempt)
            outcomes[validation.input_index] = outcome
            if outcome.failure is not None and outcome.failure.shared_integrity_failure:
                aborted = True
                for pending in eligible[position + 1 :]:
                    outcomes[pending.input_index] = self._non_execution_outcome(
                        pending,
                        configuration,
                        status=CandidateExecutionStatus.BLOCKED,
                        failure=CandidateExecutionFailure(
                            code="SHARED_DATASET_INTEGRITY_FAILURE",
                            message="not scheduled after shared terrain integrity failure",
                            shared_integrity_failure=True,
                        ),
                    )
                break
        return cancelled, aborted

    def _drain_completed_futures(
        self,
        futures: dict[Future[_ExecutionAttempt], CandidateValidationOutcome],
        configuration: BatchCalculationConfiguration,
        outcomes: dict[int, CandidateExecutionOutcome],
    ) -> bool:
        """Record every completion already observable before scheduling more work."""
        shared_integrity_failure = False
        for future in tuple(future for future in futures if future.done()):
            validation = futures.pop(future)
            attempt = future.result()
            outcome = self._outcome_from_attempt(validation, configuration, attempt)
            outcomes[validation.input_index] = outcome
            if outcome.failure is not None and outcome.failure.shared_integrity_failure:
                shared_integrity_failure = True
        return shared_integrity_failure

    def _execute_concurrent(
        self,
        eligible: tuple[CandidateValidationOutcome, ...],
        configuration: BatchCalculationConfiguration,
        cancellation_event: Event | None,
        outcomes: dict[int, CandidateExecutionOutcome],
    ) -> tuple[bool, bool]:
        """Use at most the evidence-backed worker bound without pre-submitting all work."""
        cancelled = False
        aborted = False
        next_position = 0
        futures: dict[Future[_ExecutionAttempt], CandidateValidationOutcome] = {}
        with ThreadPoolExecutor(max_workers=configuration.max_concurrent_calculations) as executor:
            while next_position < len(eligible) or futures:
                if self._drain_completed_futures(futures, configuration, outcomes):
                    aborted = True
                if cancellation_event is not None and cancellation_event.is_set():
                    cancelled = True
                while (
                    next_position < len(eligible)
                    and len(futures) < configuration.max_concurrent_calculations
                    and not cancelled
                    and not aborted
                ):
                    if cancellation_event is not None and cancellation_event.is_set():
                        cancelled = True
                        break
                    validation = eligible[next_position]
                    candidate = validation.candidate
                    if candidate is None:
                        raise CandidateOrchestrationError(
                            "only validated candidates may be scheduled"
                        )
                    futures[executor.submit(self._execute, candidate, configuration)] = validation
                    next_position += 1
                if not futures:
                    break
                # Complete and classify the entire bounded wave before any further
                # submission. This avoids a completion-to-submission race where a
                # shared-integrity failure could otherwise finish just after a
                # partial drain but before the next candidate is submitted.
                wait(futures)
            terminal_status = (
                CandidateExecutionStatus.BLOCKED if aborted else CandidateExecutionStatus.CANCELLED
            )
            terminal_failure = (
                CandidateExecutionFailure(
                    code="SHARED_DATASET_INTEGRITY_FAILURE",
                    message="not scheduled after shared terrain integrity failure",
                    shared_integrity_failure=True,
                )
                if aborted
                else CandidateExecutionFailure(
                    code="CANCELLED", message="batch cancellation requested"
                )
            )
            for pending in eligible[next_position:]:
                outcomes[pending.input_index] = self._non_execution_outcome(
                    pending,
                    configuration,
                    status=terminal_status,
                    failure=terminal_failure,
                )
        return cancelled, aborted

    def calculate(
        self,
        raw_candidates: object,
        *,
        configuration: BatchCalculationConfiguration,
        cancellation_event: Event | None = None,
    ) -> CandidateBatchResult:
        """Validate then execute a bounded, deterministic candidate batch through M1."""
        if not isinstance(configuration, BatchCalculationConfiguration):
            raise CandidateOrchestrationError(
                "configuration must be a BatchCalculationConfiguration"
            )
        validations = validate_candidates(raw_candidates)
        outcomes: dict[int, CandidateExecutionOutcome] = {}
        eligible: list[CandidateValidationOutcome] = []
        for validation in validations:
            if validation.status is CandidateValidationStatus.REJECTED:
                outcomes[validation.input_index] = self._rejected_outcome(validation)
            else:
                eligible.append(validation)
        candidates = tuple(eligible)
        if (
            configuration.execution_mode is ExecutionMode.CONCURRENT
            and configuration.max_concurrent_calculations > 1
        ):
            cancelled, aborted = self._execute_concurrent(
                candidates, configuration, cancellation_event, outcomes
            )
        else:
            cancelled, aborted = self._execute_sequential(
                candidates, configuration, cancellation_event, outcomes
            )
        ordered = tuple(outcomes[index] for index in range(len(validations)))
        if aborted:
            batch_status = BatchExecutionStatus.ABORTED
        elif cancelled:
            batch_status = BatchExecutionStatus.CANCELLED
        elif all(outcome.status is CandidateExecutionStatus.COMPLETED for outcome in ordered):
            batch_status = BatchExecutionStatus.COMPLETED
        else:
            batch_status = BatchExecutionStatus.COMPLETED_WITH_ISSUES
        summary = aggregate_batch_outcomes(configuration, batch_status, ordered)
        return CandidateBatchResult(
            configuration=configuration,
            status=batch_status,
            outcomes=ordered,
            summary=summary,
        )
