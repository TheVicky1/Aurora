"""Comprehensive M2.3 tests for deterministic candidate batch aggregation."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from simulator.candidate_analysis import (
    BatchCalculationConfiguration,
    BatchExecutionStatus,
    CandidateBatchOrchestrator,
    CandidateBatchResult,
    CandidateExecutionFailure,
    CandidateExecutionOutcome,
    CandidateExecutionProvenance,
    CandidateExecutionStatus,
    CandidateSite,
    CandidateStatusCounts,
    FailureAttributionOrigin,
    ProvenanceUniformityState,
    aggregate_batch_outcomes,
)
from simulator.data_validation.models import CoverageState
from simulator.horizon.models import (
    DistanceInterval,
    HorizonDirectionResult,
    HorizonProfileResult,
    HorizonRequest,
    UncertaintyState,
)
from simulator.terrain_adapter.service import (
    SyntheticHorizonCalculation,
    SyntheticHorizonCalculationError,
    SyntheticHorizonFailure,
    SyntheticHorizonFailureCategory,
    SyntheticHorizonFailureScope,
    SyntheticHorizonProvenanceReceipt,
    SyntheticHorizonTransientError,
)


def _configuration(**changes: object) -> BatchCalculationConfiguration:
    """Return a test batch calculation configuration with optional overrides."""
    values: dict[str, object] = {
        "manifest_id": "synthetic-grid",
        "observer_height_m": 2.0,
        "azimuths_deg": (0.0, 90.0),
        "maximum_distance_m": 1_000.0,
        "sampling_interval_m": 500.0,
    }
    values.update(changes)
    return BatchCalculationConfiguration.model_validate(values)


def _candidate(candidate_id: str, longitude_deg: float = 0.0) -> dict[str, object]:
    """Return a raw candidate site dictionary fixture."""
    return {
        "candidate_id": candidate_id,
        "label": f"Label {candidate_id}",
        "coordinate": {
            "latitude_deg": 0.0,
            "longitude_deg": longitude_deg,
            "height_m": 10.0 + longitude_deg,
        },
    }


def _direction(
    azimuth_deg: float,
    coverage: CoverageState = CoverageState.COMPLETE,
    valid_samples: int = 2,
    missing_samples: int = 0,
    missing_intervals: tuple[DistanceInterval, ...] = (),
) -> HorizonDirectionResult:
    """Return a horizon direction result fixture."""
    return HorizonDirectionResult(
        azimuth_deg=azimuth_deg,
        coverage=coverage,
        horizon_angle_deg=1.0 if coverage is CoverageState.COMPLETE else None,
        controlling_coordinate=None,
        controlling_distance_m=500.0 if coverage is CoverageState.COMPLETE else None,
        controlling_elevation_m=100.0 if coverage is CoverageState.COMPLETE else None,
        source_id="synthetic-grid:1:1",
        native_resolution_m=10.0,
        angle_uncertainty_deg=None,
        uncertainty_state=UncertaintyState.UNAVAILABLE,
        requested_support_m=1_000.0,
        evaluated_support_m=1_000.0,
        last_valid_distance_m=1_000.0,
        valid_sample_count=valid_samples,
        missing_sample_count=missing_samples,
        missing_intervals=missing_intervals,
        diagnostic="test",
    )


def _profile(
    coverage: CoverageState = CoverageState.COMPLETE,
    valid_samples: int = 2,
    missing_samples: int = 0,
    missing_intervals: tuple[DistanceInterval, ...] = (),
) -> HorizonProfileResult:
    """Return a synthetic horizon profile result fixture."""
    d1 = _direction(0.0, coverage, valid_samples, missing_samples, missing_intervals)
    d2 = _direction(90.0, coverage, valid_samples, missing_samples, missing_intervals)
    from simulator.contracts import LunarCoordinate

    coord = LunarCoordinate(latitude_deg=0.0, longitude_deg=0.0, height_m=10.0)
    return HorizonProfileResult(
        observer=coord,
        observer_height_m=2.0,
        maximum_distance_m=1000.0,
        sampling_interval_m=500.0,
        azimuth_convention="north-clockwise",
        directions=(d1, d2),
    )


class RecordingM1Service:
    """Mock M1 application service recording requests and returning test calculations."""

    def __init__(self, behavior=None) -> None:
        """Initialize the recording service with optional mock behavior."""
        self.requests: list[tuple[str, HorizonRequest]] = []
        self._behavior = behavior or (lambda request: _profile())

    @staticmethod
    def _receipt(manifest_id: str) -> SyntheticHorizonProvenanceReceipt:
        """Return a test synthetic horizon provenance receipt."""
        return SyntheticHorizonProvenanceReceipt(
            manifest_id=manifest_id,
            dataset_identity="synthetic-grid",
            manifest_identity="synthetic-grid:1:1",
            dataset_checksum_sha256="a" * 64,
        )

    @staticmethod
    def _structured_failure(error: Exception) -> SyntheticHorizonCalculationError:
        """Convert an exception into a structured M1 calculation error."""
        if isinstance(error, SyntheticHorizonTransientError):
            failure = SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.TRANSIENT_EXECUTION_FAILURE,
                SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
                "M1_TRANSIENT_EXECUTION_FAILURE",
                "M1 calculation encountered an explicitly transient failure",
                True,
            )
        else:
            failure = SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.CANDIDATE_EXECUTION_FAILURE,
                SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
                "M1_CANDIDATE_EXECUTION_FAILURE",
                "M1 candidate calculation failed",
                False,
            )
        return SyntheticHorizonCalculationError(failure)

    def calculate_with_receipt(
        self, *, manifest_id: str, request: HorizonRequest
    ) -> SyntheticHorizonCalculation:
        """Execute a calculation and record the request."""
        self.requests.append((manifest_id, request))
        try:
            profile = self._behavior(request)
        except SyntheticHorizonCalculationError:
            raise
        except Exception as error:
            raise self._structured_failure(error) from error
        return SyntheticHorizonCalculation(profile, self._receipt(manifest_id))


# ---------------------------------------------------------------------------
# A. Basic Aggregation & Count Conservation Invariants
# ---------------------------------------------------------------------------


def test_empty_batch_produces_truthful_empty_summary() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate((), configuration=_configuration())
    assert batch.status is BatchExecutionStatus.COMPLETED
    assert batch.summary is not None
    summary = batch.summary

    # Counts
    counts = summary.counts
    assert counts.total_submitted == 0
    assert counts.validated == 0
    assert counts.rejected == 0
    assert counts.execution_started == 0
    assert counts.completed == 0
    assert counts.partial == 0
    assert counts.failed == 0
    assert counts.blocked == 0
    assert counts.cancelled == 0

    # Evidence
    evidence = summary.evidence
    assert evidence.candidates_with_evidence == 0
    assert evidence.total_directions_evaluated == 0
    assert evidence.complete_directions_count == 0
    assert evidence.partial_directions_count == 0
    assert evidence.total_valid_samples == 0
    assert evidence.total_missing_samples == 0
    assert evidence.total_missing_intervals == 0
    assert not evidence.has_incomplete_evidence

    # Failures
    assert not summary.failures.has_shared_integrity_failure
    assert not summary.failures.has_cleanup_failures
    assert summary.failures.total_execution_attempts == 0
    assert summary.failures.code_counts == ()
    assert summary.failures.records == ()

    # Provenance
    prov = summary.provenance
    assert prov.configured_manifest_id == "synthetic-grid"
    assert prov.uniformity_state is ProvenanceUniformityState.NO_RECEIPTS
    assert not prov.is_uniform
    assert prov.canonical_checksum_sha256 is None
    assert prov.distinct_datasets == ()
    assert prov.unverified_candidate_ids == ()


def test_all_completed_candidates_aggregate_accurately() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("SITE-1", 0.0), _candidate("SITE-2", 1.0)),
        configuration=_configuration(),
    )
    assert batch.status is BatchExecutionStatus.COMPLETED
    summary = batch.summary
    assert summary.batch_status == "COMPLETED"

    # Counts
    counts = summary.counts
    assert counts.total_submitted == 2
    assert counts.validated == 2
    assert counts.rejected == 0
    assert counts.execution_started == 2
    assert counts.completed == 2
    assert counts.partial == 0
    assert counts.failed == 0
    assert counts.blocked == 0
    assert counts.cancelled == 0

    # Evidence: 2 candidates * 2 directions = 4 directions;
    # 2 valid samples per direction = 8 samples total
    evidence = summary.evidence
    assert evidence.candidates_with_evidence == 2
    assert evidence.total_directions_evaluated == 4
    assert evidence.complete_directions_count == 4
    assert evidence.partial_directions_count == 0
    assert evidence.total_valid_samples == 8
    assert evidence.total_missing_samples == 0
    assert not evidence.has_incomplete_evidence

    # Provenance
    prov = summary.provenance
    assert prov.uniformity_state is ProvenanceUniformityState.UNIFORM
    assert prov.is_uniform
    assert prov.canonical_checksum_sha256 == "a" * 64
    assert len(prov.distinct_datasets) == 1
    assert prov.distinct_datasets[0].count == 2
    assert prov.distinct_datasets[0].candidate_ids == ("SITE-1", "SITE-2")
    assert prov.unverified_candidate_ids == ()


def test_mixed_completed_partial_rejected_failed_candidates() -> None:
    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        if request.observer.longitude_deg == 1.0:
            # Partial coverage with missing samples
            gap = DistanceInterval(start_m=200.0, end_m=400.0)
            return _profile(
                coverage=CoverageState.PARTIAL,
                valid_samples=1,
                missing_samples=1,
                missing_intervals=(gap,),
            )
        if request.observer.longitude_deg == 2.0:
            raise RuntimeError("local engine crash")
        return _profile()

    service = RecordingM1Service(behavior)
    candidates = (
        _candidate("COMPLETED", 0.0),
        _candidate("PARTIAL", 1.0),
        _candidate("FAILED", 2.0),
        {"candidate_id": "REJECTED-NO-COORD"},  # Validation error
    )
    batch = CandidateBatchOrchestrator(service).calculate(
        candidates, configuration=_configuration()
    )
    assert batch.status is BatchExecutionStatus.COMPLETED_WITH_ISSUES
    summary = batch.summary

    # Counts verification
    counts = summary.counts
    assert counts.total_submitted == 4
    assert counts.validated == 3
    assert counts.rejected == 1
    assert counts.execution_started == 3
    assert counts.completed == 1
    assert counts.partial == 1
    assert counts.failed == 1
    assert counts.blocked == 0
    assert counts.cancelled == 0

    # Evidence: 2 candidates with profiles:
    # COMPLETED (4 directions, all complete), PARTIAL (2 directions, both partial)
    # Total evaluated = 4 directions (COMPLETED: 2 complete, PARTIAL: 2 partial)
    evidence = summary.evidence
    assert evidence.candidates_with_evidence == 2
    assert evidence.total_directions_evaluated == 4
    assert evidence.complete_directions_count == 2
    assert evidence.partial_directions_count == 2
    assert evidence.total_valid_samples == 6  # 2*2 for completed + 1*2 for partial
    assert evidence.total_missing_samples == 2  # 0 for completed + 1*2 for partial
    assert evidence.total_missing_intervals == 2  # 0 for completed + 1*2 for partial
    assert evidence.has_incomplete_evidence

    # Failure indexing
    failures = summary.failures
    assert not failures.has_shared_integrity_failure
    assert failures.total_execution_attempts == 3  # 1 each for COMPLETED, PARTIAL, FAILED

    # Records: 1 validation issue (missing coordinate) + 1 execution failure (local engine crash)
    records = failures.records
    assert len(records) == 2
    val_rec = next(r for r in records if r.origin is FailureAttributionOrigin.VALIDATION)
    assert val_rec.input_index == 3
    assert val_rec.candidate_id == "REJECTED-NO-COORD"
    assert val_rec.code == "FIELD_REQUIRED"
    assert val_rec.attempt_count == 0

    exec_rec = next(r for r in records if r.origin is FailureAttributionOrigin.EXECUTION)
    assert exec_rec.input_index == 2
    assert exec_rec.candidate_id == "FAILED"
    assert exec_rec.code == "M1_CANDIDATE_EXECUTION_FAILURE"
    assert exec_rec.category == "CANDIDATE_EXECUTION_FAILURE"
    assert exec_rec.scope == "CANDIDATE_LOCAL"
    assert exec_rec.attempt_count == 1

    # Code counts
    code_names = {(c.origin, c.code): c.count for c in failures.code_counts}
    assert code_names[(FailureAttributionOrigin.VALIDATION, "FIELD_REQUIRED")] == 1
    assert code_names[(FailureAttributionOrigin.EXECUTION, "M1_CANDIDATE_EXECUTION_FAILURE")] == 1


# ---------------------------------------------------------------------------
# B. Execution Accounting, Blocked, Cancelled, and Retries
# ---------------------------------------------------------------------------


def test_shared_integrity_abort_blocks_unscheduled_candidates() -> None:
    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        if request.observer.longitude_deg == 1.0:
            failure = SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.DATASET_INTEGRITY_FAILURE,
                SyntheticHorizonFailureScope.SHARED_DATASET,
                "M1_DATASET_INTEGRITY_FAILURE",
                "checksum mismatch",
                False,
            )
            raise SyntheticHorizonCalculationError(failure)
        return _profile()

    service = RecordingM1Service(behavior)
    candidates = (
        _candidate("FIRST", 0.0),
        _candidate("INTEGRITY-FAIL", 1.0),
        _candidate("BLOCKED-1", 2.0),
        _candidate("BLOCKED-2", 3.0),
    )
    batch = CandidateBatchOrchestrator(service).calculate(
        candidates, configuration=_configuration()
    )
    assert batch.status is BatchExecutionStatus.ABORTED
    summary = batch.summary

    counts = summary.counts
    assert counts.total_submitted == 4
    assert counts.validated == 4
    assert counts.rejected == 0
    assert counts.execution_started == 2
    assert counts.completed == 1
    assert counts.partial == 0
    assert counts.failed == 1
    assert counts.blocked == 2
    assert counts.cancelled == 0

    failures = summary.failures
    assert failures.has_shared_integrity_failure
    # Total attempts = 1 for FIRST + 1 for INTEGRITY-FAIL = 2
    assert failures.total_execution_attempts == 2

    # Blocked candidates appear in failure records with code SHARED_DATASET_INTEGRITY_FAILURE
    blocked_records = [r for r in failures.records if r.code == "SHARED_DATASET_INTEGRITY_FAILURE"]
    assert len(blocked_records) == 2
    assert {r.candidate_id for r in blocked_records} == {"BLOCKED-1", "BLOCKED-2"}
    assert all(r.attempt_count == 0 for r in blocked_records)


def test_cancellation_preserves_executed_and_cancelled_counts() -> None:
    from threading import Event

    cancel_evt = Event()

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        cancel_evt.set()  # Cancel after first execution completes
        return _profile()

    service = RecordingM1Service(behavior)
    candidates = (_candidate("ONE", 0.0), _candidate("TWO", 1.0), _candidate("THREE", 2.0))
    batch = CandidateBatchOrchestrator(service).calculate(
        candidates, configuration=_configuration(), cancellation_event=cancel_evt
    )
    assert batch.status is BatchExecutionStatus.CANCELLED
    summary = batch.summary

    counts = summary.counts
    assert counts.total_submitted == 3
    assert counts.validated == 3
    assert counts.rejected == 0
    assert counts.execution_started == 1
    assert counts.completed == 1
    assert counts.partial == 0
    assert counts.failed == 0
    assert counts.blocked == 0
    assert counts.cancelled == 2

    # Cancelled records
    cancel_records = [r for r in summary.failures.records if r.code == "CANCELLED"]
    assert len(cancel_records) == 2
    assert all(r.attempt_count == 0 for r in cancel_records)


def test_retry_attempts_counted_separately_from_candidate_counts() -> None:
    calls = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise SyntheticHorizonTransientError("retry me")
        return _profile()

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("RETRY-CANDIDATE", 0.0),), configuration=_configuration(maximum_attempts=2)
    )
    assert batch.status is BatchExecutionStatus.COMPLETED
    summary = batch.summary

    # Candidate count is 1, but attempt count is 2
    counts = summary.counts
    assert counts.total_submitted == 1
    assert counts.completed == 1
    assert counts.failed == 0
    assert summary.failures.total_execution_attempts == 2


# ---------------------------------------------------------------------------
# C. Provenance Uniformity & Conflicting Receipts
# ---------------------------------------------------------------------------


def test_provenance_uniformity_detects_conflicting_digests() -> None:
    # Construct a synthetic batch outcome with conflicting provenance receipts
    from simulator.contracts import LunarCoordinate

    coord = LunarCoordinate(latitude_deg=0.0, longitude_deg=0.0, height_m=10.0)
    cand1 = CandidateSite(candidate_id="SITE-A", coordinate=coord)
    cand2 = CandidateSite(candidate_id="SITE-B", coordinate=coord)

    prov1 = CandidateExecutionProvenance(
        candidate=cand1,
        manifest_id="grid",
        dataset_identity="dataset-A",
        manifest_identity="manifest-A:1",
        dataset_checksum_sha256="a" * 64,
        observer_height_m=2.0,
        azimuths_deg=(0.0, 90.0),
        maximum_distance_m=1000.0,
        sampling_interval_m=500.0,
    )
    prov2 = CandidateExecutionProvenance(
        candidate=cand2,
        manifest_id="grid",
        dataset_identity="dataset-B",
        manifest_identity="manifest-B:1",
        dataset_checksum_sha256="b" * 64,
        observer_height_m=2.0,
        azimuths_deg=(0.0, 90.0),
        maximum_distance_m=1000.0,
        sampling_interval_m=500.0,
    )

    out1 = CandidateExecutionOutcome(
        input_index=0,
        candidate_id="SITE-A",
        status=CandidateExecutionStatus.COMPLETED,
        provenance=prov1,
        profile=_profile(),
        attempt_count=1,
    )
    out2 = CandidateExecutionOutcome(
        input_index=1,
        candidate_id="SITE-B",
        status=CandidateExecutionStatus.COMPLETED,
        provenance=prov2,
        profile=_profile(),
        attempt_count=1,
    )

    summary = aggregate_batch_outcomes(
        _configuration(), BatchExecutionStatus.COMPLETED, (out1, out2)
    )
    prov_summary = summary.provenance

    assert prov_summary.uniformity_state is ProvenanceUniformityState.CONFLICTING
    assert not prov_summary.is_uniform
    assert prov_summary.canonical_checksum_sha256 is None
    assert len(prov_summary.distinct_datasets) == 2

    d1, d2 = prov_summary.distinct_datasets
    assert d1.dataset_identity == "dataset-A"
    assert d1.dataset_checksum_sha256 == "a" * 64
    assert d1.candidate_ids == ("SITE-A",)

    assert d2.dataset_identity == "dataset-B"
    assert d2.dataset_checksum_sha256 == "b" * 64
    assert d2.candidate_ids == ("SITE-B",)


# ---------------------------------------------------------------------------
# D. Strict Serialization & Path-Free Output
# ---------------------------------------------------------------------------


def test_batch_summary_serialization_is_strict_and_path_free() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("SITE-1", 0.0), _candidate("SITE-2", 1.0)),
        configuration=_configuration(),
    )
    serialized = batch.to_dict()

    # Must serialize via strict JSON without NaN/Inf
    json_str = json.dumps(serialized, allow_nan=False)
    assert json_str

    # Must contain summary block
    assert "summary" in serialized
    summary_data = serialized["summary"]
    assert summary_data["batch_status"] == "COMPLETED"
    assert summary_data["counts"]["total_submitted"] == 2
    assert summary_data["evidence"]["total_directions_evaluated"] == 4
    assert summary_data["provenance"]["uniformity_state"] == "UNIFORM"
    assert summary_data["provenance"]["distinct_datasets"][0]["dataset_checksum_sha256"] == "a" * 64

    # Assert no local system path is present anywhere in serialized summary
    raw_text = json.dumps(summary_data)
    assert "C:\\" not in raw_text
    assert "Users" not in raw_text
    assert "/tmp" not in raw_text


# ---------------------------------------------------------------------------
# E. Purity and Determinism
# ---------------------------------------------------------------------------


def test_aggregation_is_pure_and_deterministic() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("A", 0.0), _candidate("B", 1.0)), configuration=_configuration()
    )

    s1 = aggregate_batch_outcomes(batch.configuration, batch.status, batch.outcomes)
    s2 = aggregate_batch_outcomes(batch.configuration, batch.status, batch.outcomes)

    assert s1 == s2
    assert s1.to_dict() == s2.to_dict()
    assert batch.summary == s1


# ---------------------------------------------------------------------------
# F. Status Counts Model Validation Invariant Tests
# ---------------------------------------------------------------------------


def test_candidate_status_counts_rejects_inconsistent_totals() -> None:
    with pytest.raises(ValidationError):
        CandidateStatusCounts(
            total_submitted=10,
            validated=5,
            rejected=4,  # Sum = 9 != 10
            execution_started=3,
            completed=2,
            partial=1,
            failed=0,
            blocked=1,
            cancelled=1,
        )


# ---------------------------------------------------------------------------
# G. Targeted Audit Tests (Audit A-F Traceability)
# ---------------------------------------------------------------------------


def test_started_then_cancelled_candidate_accounting() -> None:
    """A candidate cancelled after execution started is not classified as never started."""
    from simulator.candidate_analysis.orchestration import CandidateExecutionFailure

    out = CandidateExecutionOutcome(
        input_index=0,
        candidate_id="STARTED-THEN-CANCELLED",
        status=CandidateExecutionStatus.CANCELLED,
        provenance=CandidateExecutionProvenance(
            candidate=_candidate("STARTED-THEN-CANCELLED"),
            manifest_id="synthetic-grid",
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=100.0,
            sampling_interval_m=50.0,
        ),
        failure=CandidateExecutionFailure(
            code="EXECUTION_CANCELLED", message="cancelled during execution"
        ),
        attempt_count=1,
    )

    summary = aggregate_batch_outcomes(_configuration(), BatchExecutionStatus.CANCELLED, (out,))
    counts = summary.counts

    assert counts.total_submitted == 1
    assert counts.validated == 1
    assert counts.rejected == 0
    assert counts.execution_started == 1
    assert counts.cancelled_after_execution == 1
    assert counts.cancelled == 0
    assert counts.completed == 0
    assert counts.partial == 0
    assert counts.failed == 0
    assert counts.blocked == 0


def test_retry_attempts_followed_by_failure() -> None:
    """Retries ending in failure count attempts separately and the candidate once."""
    calls = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise SyntheticHorizonTransientError("transient retry attempt 1")
        raise SyntheticHorizonCalculationError(
            failure=SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.CANDIDATE_EXECUTION_FAILURE,
                SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
                "PERSISTENT_FAILURE",
                "permanent failure on attempt 2",
                False,
            ),
            provenance=None,
        )

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("SITE-RETRY-FAIL", 0.0),),
        configuration=_configuration(maximum_attempts=2),
    )

    summary = batch.summary
    assert summary.counts.total_submitted == 1
    assert summary.counts.execution_started == 1
    assert summary.counts.failed == 1
    assert summary.failures.total_execution_attempts == 2

    # Check failure record details
    assert len(summary.failures.records) == 1
    record = summary.failures.records[0]
    assert record.candidate_id == "SITE-RETRY-FAIL"
    assert record.code == "PERSISTENT_FAILURE"
    assert record.attempt_count == 2
    assert record.origin == FailureAttributionOrigin.EXECUTION


def test_provenance_manifest_consistency_and_completeness_variations() -> None:
    """Audit B: Distinguish dataset uniformity, manifest consistency, and completeness."""
    c1 = CandidateSite.model_validate(_candidate("C1", 0.0))
    c2 = CandidateSite.model_validate(_candidate("C2", 1.0))

    # Variation 1: Same dataset & checksum, DIFFERENT manifest identity -> CONFLICTING
    out1 = CandidateExecutionOutcome(
        input_index=0,
        candidate_id="C1",
        status=CandidateExecutionStatus.COMPLETED,
        provenance=CandidateExecutionProvenance(
            candidate=c1,
            manifest_id="configured-manifest",
            manifest_identity="manifest-A",
            dataset_identity="dataset-X",
            dataset_checksum_sha256="c" * 64,
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=100.0,
            sampling_interval_m=50.0,
        ),
        profile=_profile(),
        attempt_count=1,
    )
    out2 = CandidateExecutionOutcome(
        input_index=1,
        candidate_id="C2",
        status=CandidateExecutionStatus.COMPLETED,
        provenance=CandidateExecutionProvenance(
            candidate=c2,
            manifest_id="configured-manifest",
            manifest_identity="manifest-B",
            dataset_identity="dataset-X",
            dataset_checksum_sha256="c" * 64,
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=100.0,
            sampling_interval_m=50.0,
        ),
        profile=_profile(),
        attempt_count=1,
    )
    s1 = aggregate_batch_outcomes(
        _configuration(manifest_id="configured-manifest"),
        BatchExecutionStatus.COMPLETED,
        (out1, out2),
    )
    assert s1.provenance.uniformity_state is ProvenanceUniformityState.CONFLICTING
    assert len(s1.provenance.distinct_datasets) == 2

    # Variation 2: Candidate manifest ID does not match configured manifest ID -> CONFLICTING
    out3 = CandidateExecutionOutcome(
        input_index=0,
        candidate_id="C1",
        status=CandidateExecutionStatus.COMPLETED,
        provenance=CandidateExecutionProvenance(
            candidate=c1,
            manifest_id="different-manifest",
            manifest_identity="manifest-X",
            dataset_identity="dataset-X",
            dataset_checksum_sha256="c" * 64,
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=100.0,
            sampling_interval_m=50.0,
        ),
        profile=_profile(),
        attempt_count=1,
    )
    s2 = aggregate_batch_outcomes(
        _configuration(manifest_id="configured-manifest"),
        BatchExecutionStatus.COMPLETED,
        (out3,),
    )
    assert s2.provenance.uniformity_state is ProvenanceUniformityState.CONFLICTING

    # Variation 3: Missing receipts check
    out_blocked = CandidateExecutionOutcome(
        input_index=1,
        candidate_id="C2",
        status=CandidateExecutionStatus.BLOCKED,
        provenance=CandidateExecutionProvenance(
            candidate=c2,
            manifest_id="configured-manifest",
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=100.0,
            sampling_interval_m=50.0,
        ),
        failure=CandidateExecutionFailure(
            code="SHARED_DATASET_INTEGRITY_FAILURE",
            message="not scheduled after shared terrain integrity failure",
            shared_integrity_failure=True,
        ),
        attempt_count=0,
    )
    # out1 has verified receipt, out_blocked has none
    s3 = aggregate_batch_outcomes(
        _configuration(manifest_id="manifest-A"),
        BatchExecutionStatus.ABORTED,
        (out1, out_blocked),
    )
    assert len(s3.provenance.distinct_datasets) == 1
    assert "C2" in s3.provenance.unverified_candidate_ids
    assert not s3.provenance.is_complete


def test_evidence_metrics_distance_spans_and_no_usable_samples() -> None:
    """Audit E: Verify distance spans, empty directions, and no usable samples."""
    c = CandidateSite.model_validate(_candidate("SITE", 0.0))

    # Empty direction with 0 valid samples
    dir_empty = HorizonDirectionResult(
        azimuth_deg=0.0,
        coverage=CoverageState.UNKNOWN,
        horizon_angle_deg=None,
        controlling_coordinate=None,
        controlling_distance_m=None,
        controlling_elevation_m=None,
        source_id=None,
        native_resolution_m=None,
        angle_uncertainty_deg=None,
        uncertainty_state=UncertaintyState.UNAVAILABLE,
        requested_support_m=100.0,
        evaluated_support_m=0.0,
        last_valid_distance_m=None,
        valid_sample_count=0,
        missing_sample_count=2,
        missing_intervals=(),
        diagnostic="no usable samples",
    )
    profile_empty = HorizonProfileResult(
        observer=c.coordinate,
        observer_height_m=2.0,
        maximum_distance_m=100.0,
        sampling_interval_m=50.0,
        azimuth_convention="CLOCKWISE_NORTH",
        directions=(dir_empty,),
    )
    out_empty = CandidateExecutionOutcome(
        input_index=0,
        candidate_id="SITE",
        status=CandidateExecutionStatus.PARTIAL,
        provenance=CandidateExecutionProvenance(
            candidate=c,
            manifest_id="synthetic-grid",
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=100.0,
            sampling_interval_m=50.0,
        ),
        profile=profile_empty,
        attempt_count=1,
    )

    summary_empty = aggregate_batch_outcomes(
        _configuration(), BatchExecutionStatus.COMPLETED_WITH_ISSUES, (out_empty,)
    )
    ev_empty = summary_empty.evidence
    assert ev_empty.candidates_with_evidence == 1
    assert ev_empty.total_valid_samples == 0
    # Must remain None, never convert missing observation into zero
    assert ev_empty.minimum_valid_distance_m is None
    assert ev_empty.maximum_valid_distance_m is None

    # Direction with valid samples
    dir_valid = HorizonDirectionResult(
        azimuth_deg=0.0,
        coverage=CoverageState.COMPLETE,
        horizon_angle_deg=0.5,
        controlling_coordinate=c.coordinate,
        controlling_distance_m=100.0,
        controlling_elevation_m=10.0,
        source_id="src",
        native_resolution_m=20.0,
        angle_uncertainty_deg=0.01,
        uncertainty_state=UncertaintyState.AVAILABLE,
        requested_support_m=100.0,
        evaluated_support_m=100.0,
        last_valid_distance_m=100.0,
        valid_sample_count=2,
        missing_sample_count=0,
        missing_intervals=(),
        diagnostic="complete terrain support",
    )
    profile_valid = HorizonProfileResult(
        observer=c.coordinate,
        observer_height_m=2.0,
        maximum_distance_m=100.0,
        sampling_interval_m=50.0,
        azimuth_convention="CLOCKWISE_NORTH",
        directions=(dir_valid,),
    )
    out_valid = CandidateExecutionOutcome(
        input_index=0,
        candidate_id="SITE",
        status=CandidateExecutionStatus.COMPLETED,
        provenance=CandidateExecutionProvenance(
            candidate=c,
            manifest_id="synthetic-grid",
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=100.0,
            sampling_interval_m=50.0,
        ),
        profile=profile_valid,
        attempt_count=1,
    )
    summary_valid = aggregate_batch_outcomes(
        _configuration(), BatchExecutionStatus.COMPLETED, (out_valid,)
    )
    ev_valid = summary_valid.evidence
    assert ev_valid.total_valid_samples == 2
    assert ev_valid.minimum_valid_distance_m == 50.0
    assert ev_valid.maximum_valid_distance_m == 100.0


def test_batch_result_populates_summary_from_raw_dict() -> None:
    """Audit C: CandidateBatchResult derives summary when omitted and rejects malformed inputs."""
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("SITE-1", 0.0),), configuration=_configuration()
    )

    # Derivation when summary omitted
    constructed = CandidateBatchResult(
        configuration=batch.configuration,
        status=batch.status,
        outcomes=batch.outcomes,
    )
    assert constructed.summary is not None
    assert constructed.summary.counts.total_submitted == 1
    assert constructed.summary.counts.completed == 1

    # Malformed inputs reject
    with pytest.raises(ValidationError):
        CandidateBatchResult(
            configuration=batch.configuration,
            status=batch.status,
            outcomes=("invalid_outcome",),  # type: ignore[arg-type]
        )


def test_incomplete_evidence_when_validated_candidate_lacks_profile() -> None:
    """Batch with COMPLETED and FAILED candidates flags has_incomplete_evidence=True."""
    c1 = CandidateSite.model_validate(_candidate("SITE-1", 0.0))
    c2 = CandidateSite.model_validate(_candidate("SITE-2", 1.0))

    # SITE-1 completed with full coverage
    out1 = CandidateExecutionOutcome(
        input_index=0,
        candidate_id="SITE-1",
        status=CandidateExecutionStatus.COMPLETED,
        provenance=CandidateExecutionProvenance(
            candidate=c1,
            manifest_id="synthetic-grid",
            observer_height_m=2.0,
            azimuths_deg=(0.0, 90.0),
            maximum_distance_m=1000.0,
            sampling_interval_m=500.0,
        ),
        profile=_profile(CoverageState.COMPLETE),
        attempt_count=1,
    )

    # SITE-2 failed without a profile
    out2 = CandidateExecutionOutcome(
        input_index=1,
        candidate_id="SITE-2",
        status=CandidateExecutionStatus.FAILED,
        provenance=CandidateExecutionProvenance(
            candidate=c2,
            manifest_id="synthetic-grid",
            observer_height_m=2.0,
            azimuths_deg=(0.0, 90.0),
            maximum_distance_m=1000.0,
            sampling_interval_m=500.0,
        ),
        failure=CandidateExecutionFailure(code="EXEC_FAIL", message="M1 calculation failed"),
        attempt_count=1,
    )

    summary = aggregate_batch_outcomes(
        _configuration(),
        BatchExecutionStatus.COMPLETED_WITH_ISSUES,
        (out1, out2),
    )

    assert summary.counts.validated == 2
    assert summary.evidence.candidates_with_evidence == 1
    # Because candidates_with_evidence (1) < validated (2), evidence is incomplete
    assert summary.evidence.has_incomplete_evidence is True
