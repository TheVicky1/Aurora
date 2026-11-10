"""Focused M2.2 tests for bounded internal multi-candidate orchestration."""

from __future__ import annotations

import json
from threading import Barrier, Event, Lock, Thread

import pytest
from pydantic import ValidationError

import simulator.candidate_analysis.orchestration as orchestration_module
from simulator.candidate_analysis import (
    BatchCalculationConfiguration,
    BatchExecutionStatus,
    CandidateBatchOrchestrator,
    CandidateCollectionValidationError,
    CandidateExecutionStatus,
    ExecutionMode,
)
from simulator.data_validation.models import CoverageState
from simulator.horizon.models import (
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


def _candidate(candidate_id: str, longitude_deg: float = 0.0) -> dict[str, object]:
    return {
        "candidate_id": candidate_id,
        "label": f"Label {candidate_id}",
        "coordinate": {
            "latitude_deg": 0.0,
            "longitude_deg": longitude_deg,
            "height_m": 10.0 + longitude_deg,
        },
    }


def _configuration(**changes: object) -> BatchCalculationConfiguration:
    values: dict[str, object] = {
        "manifest_id": "synthetic-grid",
        "observer_height_m": 2.0,
        "azimuths_deg": (0.0, 90.0),
        "maximum_distance_m": 1_000.0,
        "sampling_interval_m": 500.0,
    }
    values.update(changes)
    return BatchCalculationConfiguration.model_validate(values)


def _profile(
    request: HorizonRequest, coverage: CoverageState = CoverageState.COMPLETE
) -> HorizonProfileResult:
    direction = HorizonDirectionResult(
        azimuth_deg=request.azimuths_deg[0],
        coverage=coverage,
        horizon_angle_deg=1.0 if coverage is CoverageState.COMPLETE else None,
        controlling_coordinate=request.observer if coverage is CoverageState.COMPLETE else None,
        controlling_distance_m=500.0 if coverage is CoverageState.COMPLETE else None,
        controlling_elevation_m=100.0 if coverage is CoverageState.COMPLETE else None,
        source_id="synthetic-grid:1:1",
        native_resolution_m=10.0,
        angle_uncertainty_deg=None,
        uncertainty_state=UncertaintyState.UNAVAILABLE,
        requested_support_m=request.maximum_distance_m,
        evaluated_support_m=request.maximum_distance_m,
        last_valid_distance_m=request.maximum_distance_m,
        valid_sample_count=2,
        missing_sample_count=0 if coverage is CoverageState.COMPLETE else 1,
        missing_intervals=(),
        diagnostic="test profile",
    )
    return HorizonProfileResult(
        observer=request.observer,
        observer_height_m=request.observer_height_m,
        maximum_distance_m=request.maximum_distance_m,
        sampling_interval_m=request.sampling_interval_m,
        azimuth_convention="north-clockwise",
        directions=(direction,),
    )


def _integrity_error() -> SyntheticHorizonCalculationError:
    return SyntheticHorizonCalculationError(
        SyntheticHorizonFailure(
            SyntheticHorizonFailureCategory.DATASET_INTEGRITY_FAILURE,
            SyntheticHorizonFailureScope.SHARED_DATASET,
            "M1_DATASET_INTEGRITY_FAILURE",
            "shared synthetic terrain integrity verification failed",
            False,
        )
    )


class RecordingM1Service:
    """Controlled M1 application-service double used only at the M2 boundary."""

    def __init__(self, behavior=None) -> None:
        self.requests: list[tuple[str, HorizonRequest]] = []
        self._behavior = behavior or (lambda request: _profile(request))

    @staticmethod
    def _receipt(manifest_id: str) -> SyntheticHorizonProvenanceReceipt:
        return SyntheticHorizonProvenanceReceipt(
            manifest_id=manifest_id,
            dataset_identity="synthetic-grid",
            manifest_identity="synthetic-grid:1:1",
            dataset_checksum_sha256="a" * 64,
        )

    @staticmethod
    def _structured_failure(error: Exception) -> SyntheticHorizonCalculationError:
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
        self.requests.append((manifest_id, request))
        try:
            profile = self._behavior(request)
        except SyntheticHorizonCalculationError:
            raise
        except Exception as error:
            raise self._structured_failure(error) from error
        return SyntheticHorizonCalculation(profile, self._receipt(manifest_id))


def test_one_and_multiple_candidates_use_m1_with_explicit_height_and_stable_association() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("SITE-A", 1.0), _candidate("SITE-B", 2.0)),
        configuration=_configuration(),
    )
    assert batch.status is BatchExecutionStatus.COMPLETED
    assert [outcome.candidate_id for outcome in batch.outcomes] == ["SITE-A", "SITE-B"]
    assert all(outcome.status is CandidateExecutionStatus.COMPLETED for outcome in batch.outcomes)
    assert [manifest_id for manifest_id, _ in service.requests] == [
        "synthetic-grid",
        "synthetic-grid",
    ]
    assert [request.observer.longitude_deg for _, request in service.requests] == [1.0, 2.0]
    assert [request.observer.height_m for _, request in service.requests] == [11.0, 12.0]
    assert all(request.observer_height_m == 2.0 for _, request in service.requests)
    assert all(
        outcome.provenance is not None
        and outcome.provenance.dataset_identity == "synthetic-grid"
        and outcome.provenance.manifest_identity == "synthetic-grid:1:1"
        and outcome.provenance.dataset_checksum_sha256 == "a" * 64
        for outcome in batch.outcomes
    )
    assert json.dumps(batch.to_dict(), allow_nan=False)


def test_empty_collection_completes_without_invoking_m1() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate((), configuration=_configuration())
    assert batch.status is BatchExecutionStatus.COMPLETED
    assert batch.outcomes == () and service.requests == []


def test_rejected_and_duplicate_candidates_never_invoke_m1() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (
            _candidate("DUPLICATE"),
            _candidate("DUPLICATE", 1.0),
            {"candidate_id": "MISSING-COORDINATE"},
            _candidate("VALID", 2.0),
        ),
        configuration=_configuration(),
    )
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.REJECTED,
        CandidateExecutionStatus.REJECTED,
        CandidateExecutionStatus.REJECTED,
        CandidateExecutionStatus.COMPLETED,
    ]
    assert [request.observer.longitude_deg for _, request in service.requests] == [2.0]


def test_case_sensitive_identifiers_remain_distinct() -> None:
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("SITE"), _candidate("site", 1.0)), configuration=_configuration()
    )
    assert batch.status is BatchExecutionStatus.COMPLETED
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.COMPLETED,
        CandidateExecutionStatus.COMPLETED,
    ]


def test_partial_m1_evidence_is_preserved() -> None:
    service = RecordingM1Service(lambda request: _profile(request, CoverageState.PARTIAL))
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("PARTIAL"),), configuration=_configuration()
    )
    assert batch.status is BatchExecutionStatus.COMPLETED_WITH_ISSUES
    assert batch.outcomes[0].status is CandidateExecutionStatus.PARTIAL
    assert batch.outcomes[0].profile is not None


def test_candidate_local_failure_does_not_stop_independent_sequential_candidates() -> None:
    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        if request.observer.longitude_deg == 1.0:
            raise RuntimeError("local test failure")
        return _profile(request)

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("ONE"), _candidate("FAIL", 1.0), _candidate("THREE", 2.0)),
        configuration=_configuration(),
    )
    assert batch.status is BatchExecutionStatus.COMPLETED_WITH_ISSUES
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.COMPLETED,
        CandidateExecutionStatus.FAILED,
        CandidateExecutionStatus.COMPLETED,
    ]
    assert len(service.requests) == 3


def test_shared_snapshot_integrity_failure_blocks_unscheduled_candidates() -> None:
    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        if request.observer.longitude_deg == 1.0:
            raise _integrity_error()
        return _profile(request)

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("ONE"), _candidate("INTEGRITY", 1.0), _candidate("BLOCKED", 2.0)),
        configuration=_configuration(),
    )
    assert batch.status is BatchExecutionStatus.ABORTED
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.COMPLETED,
        CandidateExecutionStatus.FAILED,
        CandidateExecutionStatus.BLOCKED,
    ]
    assert len(service.requests) == 2


def test_concurrent_execution_is_bounded_and_returns_source_order() -> None:
    first_wave = Barrier(2)
    lock = Lock()
    active = 0
    maximum_active = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal active, maximum_active
        with lock:
            active += 1
            maximum_active = max(maximum_active, active)
        if request.observer.longitude_deg in {0.0, 1.0}:
            first_wave.wait(timeout=5)
        with lock:
            active -= 1
        return _profile(request)

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("ZERO"), _candidate("ONE", 1.0), _candidate("TWO", 2.0)),
        configuration=_configuration(
            execution_mode=ExecutionMode.CONCURRENT, max_concurrent_calculations=2
        ),
    )
    assert maximum_active == 2
    assert [outcome.candidate_id for outcome in batch.outcomes] == ["ZERO", "ONE", "TWO"]
    assert all(outcome.status is CandidateExecutionStatus.COMPLETED for outcome in batch.outcomes)


def test_concurrent_integrity_failure_stops_new_scheduling_after_in_flight_work() -> None:
    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        if request.observer.longitude_deg == 0.0:
            raise _integrity_error()
        return _profile(request)

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("FAIL"), _candidate("RUNNING", 1.0), _candidate("BLOCKED", 2.0)),
        configuration=_configuration(
            execution_mode=ExecutionMode.CONCURRENT, max_concurrent_calculations=2
        ),
    )
    assert batch.status is BatchExecutionStatus.ABORTED
    assert batch.outcomes[0].status is CandidateExecutionStatus.FAILED
    assert batch.outcomes[2].status is CandidateExecutionStatus.BLOCKED
    assert len(service.requests) == 2


def test_cancellation_before_execution_prevents_any_m1_call() -> None:
    cancellation = Event()
    cancellation.set()
    service = RecordingM1Service()
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("ONE"), _candidate("TWO", 1.0)),
        configuration=_configuration(),
        cancellation_event=cancellation,
    )
    assert batch.status is BatchExecutionStatus.CANCELLED
    assert all(outcome.status is CandidateExecutionStatus.CANCELLED for outcome in batch.outcomes)
    assert service.requests == []


def test_cancellation_between_sequential_calls_leaves_pending_candidates_cancelled() -> None:
    cancellation = Event()

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        cancellation.set()
        return _profile(request)

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("ONE"), _candidate("TWO", 1.0)),
        configuration=_configuration(),
        cancellation_event=cancellation,
    )
    assert batch.status is BatchExecutionStatus.CANCELLED
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.COMPLETED,
        CandidateExecutionStatus.CANCELLED,
    ]
    assert len(service.requests) == 1


def test_concurrent_cancellation_preserves_in_flight_results_and_stops_pending_work() -> None:
    cancellation = Event()
    first_wave_started = Event()
    release_first_wave = Event()
    lock = Lock()
    started = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal started
        with lock:
            started += 1
            if started == 2:
                first_wave_started.set()
        release_first_wave.wait(timeout=5)
        return _profile(request)

    service = RecordingM1Service(behavior)
    result = []

    def run() -> None:
        result.append(
            CandidateBatchOrchestrator(service).calculate(
                (_candidate("ONE"), _candidate("TWO", 1.0), _candidate("PENDING", 2.0)),
                configuration=_configuration(
                    execution_mode=ExecutionMode.CONCURRENT, max_concurrent_calculations=2
                ),
                cancellation_event=cancellation,
            )
        )

    thread = Thread(target=run)
    thread.start()
    assert first_wave_started.wait(timeout=5)
    cancellation.set()
    release_first_wave.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
    batch = result[0]
    assert batch.status is BatchExecutionStatus.CANCELLED
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.COMPLETED,
        CandidateExecutionStatus.COMPLETED,
        CandidateExecutionStatus.CANCELLED,
    ]
    assert len(service.requests) == 2


def test_retry_requires_explicit_transient_classification_and_is_bounded() -> None:
    calls = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise SyntheticHorizonTransientError("retry once")
        return _profile(request)

    batch = CandidateBatchOrchestrator(RecordingM1Service(behavior)).calculate(
        (_candidate("RETRY"),), configuration=_configuration(maximum_attempts=2)
    )
    assert batch.outcomes[0].status is CandidateExecutionStatus.COMPLETED
    assert batch.outcomes[0].attempt_count == 2


def test_explicit_transient_retry_exhaustion_is_a_failed_candidate() -> None:
    calls = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal calls
        calls += 1
        raise SyntheticHorizonTransientError("retry exhausted")

    batch = CandidateBatchOrchestrator(RecordingM1Service(behavior)).calculate(
        (_candidate("RETRY-EXHAUSTED"),), configuration=_configuration(maximum_attempts=2)
    )
    assert batch.outcomes[0].status is CandidateExecutionStatus.FAILED
    assert batch.outcomes[0].attempt_count == 2 and calls == 2


def test_cleanup_context_disables_transient_retry_even_with_remaining_attempts() -> None:
    calls = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal calls
        calls += 1
        raise SyntheticHorizonCalculationError(
            SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.TRANSIENT_EXECUTION_FAILURE,
                SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
                "M1_TRANSIENT_EXECUTION_FAILURE",
                "M1 transient failure accompanied by cleanup failure",
                False,
                cleanup_failure=True,
            )
        )

    batch = CandidateBatchOrchestrator(RecordingM1Service(behavior)).calculate(
        (_candidate("NO-RETRY-AFTER-CLEANUP"),),
        configuration=_configuration(maximum_attempts=2),
    )
    assert batch.outcomes[0].status is CandidateExecutionStatus.FAILED
    assert batch.outcomes[0].attempt_count == 1 and calls == 1
    assert batch.outcomes[0].failure is not None
    assert batch.outcomes[0].failure.cleanup_failure
    assert not batch.outcomes[0].failure.retry_eligible


def test_concurrent_scheduler_drains_completed_integrity_before_new_submission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workers_started = Barrier(2)
    release_local = Event()
    release_shared = Event()
    scheduler_wait_started = Event()
    shared_completed = Event()
    third_candidate_started = Event()
    original_wait = orchestration_module.wait

    def controlled_wait(*args, **kwargs):
        scheduler_wait_started.set()
        return original_wait(*args, **kwargs)

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        if request.observer.longitude_deg in {0.0, 1.0}:
            workers_started.wait(timeout=5)
        if request.observer.longitude_deg == 0.0:
            assert release_local.wait(timeout=5)
            raise RuntimeError("candidate-local failure")
        if request.observer.longitude_deg == 1.0:
            assert release_shared.wait(timeout=5)
            shared_completed.set()
            raise _integrity_error()
        third_candidate_started.set()
        return _profile(request)

    monkeypatch.setattr(orchestration_module, "wait", controlled_wait)
    service = RecordingM1Service(behavior)
    result = []
    thread = Thread(
        target=lambda: result.append(
            CandidateBatchOrchestrator(service).calculate(
                (_candidate("LOCAL"), _candidate("SHARED", 1.0), _candidate("PENDING", 2.0)),
                configuration=_configuration(
                    execution_mode=ExecutionMode.CONCURRENT, max_concurrent_calculations=2
                ),
            )
        )
    )
    thread.start()
    assert scheduler_wait_started.wait(timeout=5)
    release_local.set()
    release_shared.set()
    assert shared_completed.wait(timeout=5)
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert not third_candidate_started.is_set()
    assert len(service.requests) == 2
    batch = result[0]
    assert batch.status is BatchExecutionStatus.ABORTED
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.FAILED,
        CandidateExecutionStatus.FAILED,
        CandidateExecutionStatus.BLOCKED,
    ]


def test_non_transient_failure_is_not_retried() -> None:
    calls = 0

    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        nonlocal calls
        calls += 1
        raise RuntimeError("not transient")

    batch = CandidateBatchOrchestrator(RecordingM1Service(behavior)).calculate(
        (_candidate("NO-RETRY"),), configuration=_configuration(maximum_attempts=2)
    )
    assert batch.outcomes[0].status is CandidateExecutionStatus.FAILED
    assert batch.outcomes[0].attempt_count == 1 and calls == 1


def test_cleanup_style_exception_group_is_isolated_to_its_candidate() -> None:
    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        if request.observer.longitude_deg == 1.0:
            raise ExceptionGroup(
                "calculation and cleanup", [RuntimeError("calculation"), RuntimeError("cleanup")]
            )
        return _profile(request)

    service = RecordingM1Service(behavior)
    batch = CandidateBatchOrchestrator(service).calculate(
        (_candidate("ONE"), _candidate("GROUP", 1.0), _candidate("THREE", 2.0)),
        configuration=_configuration(),
    )
    assert [outcome.status for outcome in batch.outcomes] == [
        CandidateExecutionStatus.COMPLETED,
        CandidateExecutionStatus.FAILED,
        CandidateExecutionStatus.COMPLETED,
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"observer_height_m": -1.0},
        {"maximum_distance_m": 0.0},
        {"sampling_interval_m": float("inf")},
        {"azimuths_deg": ()},
        {"azimuths_deg": (360.0,)},
        {"manifest_id": " "},
        {"max_concurrent_calculations": 0},
        {"max_concurrent_calculations": 3},
        {"maximum_attempts": 3},
        {"unknown": True},
    ],
)
def test_invalid_configuration_is_rejected(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _configuration(**changes)


def test_invalid_collection_input_is_preserved_as_the_m2_1_structured_error() -> None:
    service = RecordingM1Service()
    with pytest.raises(CandidateCollectionValidationError):
        CandidateBatchOrchestrator(service).calculate(None, configuration=_configuration())
    assert service.requests == []


def test_orchestrator_does_not_swallow_keyboard_interrupt() -> None:
    def behavior(request: HorizonRequest) -> HorizonProfileResult:
        raise KeyboardInterrupt()

    service = RecordingM1Service(behavior)
    with pytest.raises(KeyboardInterrupt):
        CandidateBatchOrchestrator(service).calculate(
            (_candidate("ONE"), _candidate("TWO", 1.0)),
            configuration=_configuration(),
        )
