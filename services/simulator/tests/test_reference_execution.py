"""Portable engineering-double tests. Numerical tokens are not scientific oracles."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest
from pydantic import ValidationError

from simulator.ephemeris.reference_evidence import MANDATORY_BLOCKERS, parse_reference_catalog
from simulator.ephemeris.reference_execution import _exercise_reference_case, run_reference_case
from simulator.ephemeris.reference_results import (
    EngineeringRule,
    EngineeringRunReport,
    model_digest,
    parse_engineering_report,
)
from simulator.ephemeris.runtime import KernelTimeError
from tests.test_reference_evidence import context_declaration


@pytest.fixture
def cases():
    """Read only the accepted pending metadata catalog, never scientific payloads."""
    return parse_reference_catalog(
        (Path(__file__).parent / "fixtures/time_reference_cases.json").read_bytes()
    ).cases


def rule_for(case, *, expected=10.0, tolerance=0.0):
    """Make explicitly synthetic numerical/error expectations for fixture sessions."""
    kind = {
        "R1": "absolute_et",
        "R2": "absolute_et",
        "R3": "offset_equivalence",
        "R4": "absolute_et",
        "R5": "leap_interval",
        "R6": "repeatability",
        "R7": "negative_controls",
    }[case.case_id]
    return EngineeringRule(
        schema_version=1,
        case_model_sha256=model_digest(case),
        comparison_kind=kind,
        expected_value=expected if kind in {"absolute_et", "leap_interval"} else None,
        absolute_tolerance_seconds=None if case.case_id == "R7" else tolerance,
        expected_errors=(
            "kernel_missing",
            "integrity_mismatch",
            "approval_missing",
            "runtime_identity_mismatch",
            "kernel_load_failed",
            "invalid_input",
        )
        if case.case_id == "R7"
        else (),
    )


class DoubleSession:
    """Trusted scripted fixture, with no runtime, worker or scientific dependency."""

    def __init__(self, outcome=10.0, *, cleanup_error=None):
        """Store arbitrary software-test tokens or an injected failure."""
        self.outcome, self.cleanup_error = outcome, cleanup_error
        self.calls = []
        self.closed = 0

    def convert(self, value, scenario):
        """Record exact original aware input and return/raise the scripted token."""
        self.calls.append((value, scenario))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    def close(self):
        """Provide an observable cleanup operation, never native pool cleanup."""
        self.closed += 1
        if self.cleanup_error:
            raise self.cleanup_error


def exercise(case, rule=None, *, outcomes=None, cleanup_error=None):
    """Supply a fresh fixture object for every scheduled ordinal."""
    sessions = []
    outcomes = iter(outcomes) if outcomes is not None else None

    def factory():
        session = DoubleSession(next(outcomes) if outcomes else 10.0, cleanup_error=cleanup_error)
        sessions.append(session)
        return session

    return _exercise_reference_case(
        case, rule=rule or rule_for(case), session_factory=factory
    ), sessions


def no_science(report):
    """Even engineering matches preserve every scientific blocker and absent provenance."""
    assert report.scope == "engineering_double_only"
    assert report.scientific_execution_status == "not_executed"
    assert report.scientific_acceptance_status == "not_established"
    assert report.execution_provenance is None
    assert MANDATORY_BLOCKERS <= set(report.assessment.blockers)
    assert report == EngineeringRunReport.model_validate_json(report.model_dump_json())


@pytest.mark.parametrize("index", range(7))
def test_all_case_schedules_and_engineering_matches(cases, index):
    """Retain original indices and repetitions while keeping matches explicitly synthetic."""
    case = cases[index]
    rule = rule_for(case, expected=-10.0 if index == 1 else 10.0)
    count = [1, 1, 2, 2, 2, 20, 6][index]
    outcomes = (
        [KernelTimeError(code) for code in rule.expected_errors]
        if index == 6
        else [10.0, 20.0]
        if index == 4
        else [-10.0]
        if index == 1
        else [10.0] * count
    )
    report, sessions = exercise(case, rule, outcomes=outcomes)
    no_science(report)
    assert report.status == "engineering_matched"
    assert report.planned_attempt_count == report.attempted_count == len(sessions) == count
    assert all(session.closed == 1 and len(session.calls) == 1 for session in sessions)
    for attempt, session in zip(report.attempts, sessions, strict=True):
        assert session.calls[0][0].isoformat(timespec="microseconds") == case.input_utc[
            attempt.input_index
        ].replace("Z", "+00:00")
        assert session.calls[0][1] == attempt.negative_scenario
    if index == 3:
        assert sessions[0].calls[0][0].microsecond == 123456


@pytest.mark.parametrize("index", range(7))
def test_public_entry_stays_blocked_with_complete_context(cases, index, monkeypatch):
    """No production entry can invoke even the private double harness."""
    from simulator.ephemeris import reference_execution

    def forbidden(*args, **kwargs):
        raise AssertionError("execution is forbidden")

    monkeypatch.setattr(reference_execution, "_exercise_reference_case", forbidden)
    report = run_reference_case(cases[index], context=context_declaration(complete=True))
    assert report.assessment_status == "blocked"
    assert MANDATORY_BLOCKERS <= set(report.blockers)
    assert report.actual_repetitions == 0 and report.observed_et_seconds is None


@pytest.mark.parametrize(
    "outcome,code",
    [
        (float("nan"), "nonfinite_result"),
        (float("inf"), "nonfinite_result"),
        (-float("inf"), "nonfinite_result"),
        (True, "worker_protocol_error"),
        (10, "worker_protocol_error"),
        (None, "worker_protocol_error"),
        (RuntimeError("PRIVATE-DETAILS"), "worker_protocol_error"),
        (KernelTimeError("worker_timeout"), "worker_timeout"),
        (KernelTimeError("worker_crashed"), "worker_crashed"),
    ],
)
def test_conversion_faults_are_sanitized_and_closed(cases, outcome, code):
    """No error, nonfinite result or coerced token becomes a retained observation."""
    report, sessions = exercise(cases[0], outcomes=[outcome])
    attempt = report.attempts[0]
    assert attempt.status == "error" and attempt.error_code == code
    assert attempt.et_seconds is None and attempt.cleanup_confirmed
    assert sessions[0].closed == 1 and report.status == "engineering_failed"
    assert "PRIVATE" not in report.model_dump_json()
    no_science(report)


@pytest.mark.parametrize(
    "error,expected",
    [
        (RuntimeError("PRIVATE-CLEANUP"), "cleanup_failed"),
        (KernelTimeError("cleanup_failed"), "cleanup_failed"),
        (KernelTimeError("worker_termination_failed"), "worker_termination_failed"),
    ],
)
def test_cleanup_overrides_provisional_value_and_aborts(cases, error, expected):
    """Failed containment cannot produce output or start the next session."""
    report, sessions = exercise(cases[5], cleanup_error=error)
    assert len(sessions) == report.attempted_count == 1
    assert report.planned_attempt_count == 20
    attempt = report.attempts[0]
    assert attempt.et_seconds is None and attempt.error_code == expected
    assert not attempt.cleanup_confirmed and report.comparison_status == "not_evaluated"
    assert "PRIVATE" not in report.model_dump_json()
    no_science(report)


def test_reused_session_aborts_without_second_conversion_or_cleanup(cases):
    """Reject object reuse by identity, retaining references against ID recycling."""
    session = DoubleSession()
    report = _exercise_reference_case(
        cases[5], rule=rule_for(cases[5]), session_factory=lambda: session
    )
    assert report.attempted_count == 2
    assert report.attempts[1].error_code == "session_consumed"
    assert not report.attempts[1].session_started
    assert session.closed == len(session.calls) == 1
    assert report.status == "engineering_failed"
    no_science(report)


def test_factory_failure_is_recorded_without_cleanup_or_retry(cases):
    """Factory exceptions count as attempted creation, never a started conversion."""
    calls = []

    def factory():
        calls.append(1)
        raise RuntimeError("PRIVATE-FACTORY")

    report = _exercise_reference_case(cases[2], rule=rule_for(cases[2]), session_factory=factory)
    assert len(calls) == report.attempted_count == 2
    assert all(not a.session_started and not a.cleanup_confirmed for a in report.attempts)
    assert "PRIVATE" not in report.model_dump_json()
    no_science(report)


def test_invalid_double_interface_fails_closed(cases):
    """Malformed trusted fixture objects cannot leak raw AttributeError."""
    report = _exercise_reference_case(cases[5], rule=rule_for(cases[5]), session_factory=object)
    assert report.attempted_count == 1
    assert report.attempts[0].error_code == "cleanup_failed"
    assert report.attempts[0].et_seconds is None
    no_science(report)


def test_mutated_domain_exception_is_not_a_private_error_channel(cases):
    """Domain exception identity alone does not validate a mutated stable code."""
    error = KernelTimeError("invalid_input")
    error.code = "PRIVATE-INVALID-CODE"
    report, _ = exercise(cases[0], outcomes=[error])
    assert report.attempts[0].error_code == "worker_protocol_error"
    assert "PRIVATE" not in report.model_dump_json()


def test_ledger_cannot_claim_continuation_after_cleanup_failure(cases):
    """Persisted ledgers enforce the same abort rule as their producer."""
    report, _ = exercise(cases[2])
    fields = report.model_dump()
    fields["attempts"][0].update(
        cleanup_confirmed=False, et_seconds=None, status="error", error_code="cleanup_failed"
    )
    fields.update(
        status="engineering_failed",
        comparison_status="not_evaluated",
        maximum_residual_seconds=None,
    )
    with pytest.raises(ValidationError):
        EngineeringRunReport.model_validate(fields)


def test_cleanup_failure_overrides_conversion_error(cases):
    """Containment failure takes precedence even when conversion already failed."""
    report, sessions = exercise(
        cases[5],
        outcomes=[KernelTimeError("worker_timeout")],
        cleanup_error=RuntimeError("PRIVATE-ERROR"),
    )
    assert len(sessions) == 1 and report.attempts[0].error_code == "cleanup_failed"
    assert "PRIVATE" not in report.model_dump_json()


@pytest.mark.parametrize("index", [0, 2, 3, 4, 5, 6])
def test_wrong_value_or_wrong_error_never_matches(cases, index):
    """Wrong error types are not successful negative controls; properties need comparison."""
    count = [1, 1, 2, 2, 2, 20, 6][index]
    outcomes = [11.0] * count
    if index in {2, 3, 5}:
        outcomes[-1] = 12.0
    report, _ = exercise(cases[index], outcomes=outcomes)
    assert report.status == "engineering_failed"
    assert report.comparison_status == "mismatched"
    no_science(report)


def test_repeatability_uses_full_spread_not_distance_from_first(cases):
    """A middle first observation cannot hide endpoints farther apart than tolerance."""
    report, _ = exercise(
        cases[5], rule_for(cases[5], tolerance=1.0), outcomes=[10.0, 9.0, 11.0] + [10.0] * 17
    )
    assert report.maximum_residual_seconds == 2.0 and report.status == "engineering_failed"


@pytest.mark.parametrize("index,outcomes", [(2, [-1e308, 1e308]), (4, [-1e308, 1e308])])
def test_finite_inputs_with_overflowing_residual_fail_closed(cases, index, outcomes):
    """Arithmetic overflow is not an infinite/serialized residual or a passing comparison."""
    report, _ = exercise(cases[index], outcomes=outcomes)
    assert report.comparison_status == "arithmetic_failure"
    assert report.maximum_residual_seconds is None and report.status == "engineering_failed"
    no_science(report)


@pytest.mark.parametrize("delta,matched", [(0.0, True), (0.25, True), (0.5, False)])
def test_tolerance_boundary_is_inclusive_and_not_widened(cases, delta, matched):
    """Use exactly the supplied synthetic absolute tolerance, without relative allowance."""
    rule = rule_for(cases[0], tolerance=0.25)
    before = rule.model_dump_json()
    report, _ = exercise(cases[0], rule, outcomes=[10.0 + delta])
    assert (report.status == "engineering_matched") == matched
    assert rule.model_dump_json() == before


@pytest.mark.parametrize(
    "mutation",
    [
        {"attempted_count": 0},
        {"attempted_count": True},
        {"planned_attempt_count": 0},
        {"planned_attempt_count": 20},
        {"status": "passed"},
        {"scope": "scientific"},
        {"scientific_execution_status": "executed"},
        {"scientific_acceptance_status": "accepted"},
        {"execution_provenance": {}},
        {"maximum_residual_seconds": 1.0},
        {"comparison_status": "not_evaluated"},
        {"run_id": "PRIVATE-PATH"},
        {"attempts": ()},
        {"unknown": "field"},
    ],
)
def test_ledger_rejects_tampered_counts_states_and_scientific_claims(cases, mutation):
    """Persisted reports rederive outcome and retain fixed engineering scope."""
    report, _ = exercise(cases[0])
    fields = report.model_dump()
    fields.update(mutation)
    with pytest.raises(ValidationError):
        EngineeringRunReport.model_validate(fields)


@pytest.mark.parametrize(
    "mutation",
    [
        {"ordinal": 1},
        {"input_index": 1},
        {"repetition_index": 1},
        {"original_input": "2017-07-14T19:46:01Z"},
        {"negative_scenario": "missing_kernel"},
        {"cleanup_confirmed": False},
        {"et_seconds": float("nan")},
        {"error_code": "invalid_input"},
        {"session_started": False},
    ],
)
def test_ledger_rejects_forged_attempts_and_order(cases, mutation):
    """Revalidate copied nested records and bind ordered normalized inputs."""
    report, _ = exercise(cases[0])
    fields = report.model_dump()
    fields["attempts"] = (report.attempts[0].model_copy(update=mutation),)
    with pytest.raises(ValidationError):
        EngineeringRunReport.model_validate(fields)


@pytest.mark.parametrize(
    "field,value",
    [
        ("case_model_sha256", "f" * 64),
        ("expected_value", float("nan")),
        ("absolute_tolerance_seconds", True),
        ("comparison_kind", "repeatability"),
        ("evidence_scope", "scientific"),
        ("schema_version", True),
    ],
)
def test_bad_rules_fail_before_factory_and_hide_input(cases, field, value):
    """Typed/copy bypasses and unrelated rules cannot start a fixture session."""
    rule = rule_for(cases[0]).model_copy(update={field: value})
    with pytest.raises(KernelTimeError) as caught:
        _exercise_reference_case(cases[0], rule=rule, session_factory=lambda: pytest.fail("called"))
    assert caught.value.code == str(caught.value) == "invalid_input"


def test_malformed_copies_do_not_emit_warnings(cases):
    """Invalid nested private objects must be contained at the typed entry boundary."""
    case = cases[0].model_copy(update={"input_utc": (object(),)})
    with warnings.catch_warnings(record=True) as emitted, pytest.raises(KernelTimeError):
        _exercise_reference_case(case, rule=rule_for(cases[0]), session_factory=lambda: None)
    assert not emitted


@pytest.mark.parametrize(
    "component,field,value",
    [
        ("attempt", "original_input", None),
        ("attempt", "input_index", None),
        ("assessment", "case_id", "PRIVATE-INVALID"),
        ("assessment", "normalized_utc_inputs", (None,)),
        ("rule", "comparison_kind", None),
        ("rule", "expected_value", object()),
    ],
)
def test_nested_copy_bypasses_raise_validation_errors_not_raw_exceptions(
    cases, component, field, value
):
    """Revalidate nested instances before after-validators can operate on invalid types."""
    report, _ = exercise(cases[0])
    fields = report.model_dump()
    model = report.attempts[0] if component == "attempt" else getattr(report, component)
    malformed = model.model_copy(update={field: value})
    fields["attempts" if component == "attempt" else component] = (
        (malformed,) if component == "attempt" else malformed
    )
    with warnings.catch_warnings(record=True) as emitted, pytest.raises(ValidationError):
        EngineeringRunReport.model_validate(fields)
    assert not emitted


def test_maximum_repeat_count_is_bounded_and_accounted(cases):
    """Support the accepted maximum of 100 repetitions per input without truncation."""
    case = type(cases[5]).model_validate(
        cases[5].model_copy(update={"planned_repetitions": 100}).model_dump()
    )
    report, sessions = exercise(case)
    assert report.attempted_count == len(sessions) == 200 and report.attempts[-1].ordinal == 199
    no_science(report)
    assert parse_engineering_report(report.model_dump_json().encode()) == report


@pytest.mark.parametrize(
    "data,code",
    [
        (b"", "invalid_input"),
        (b"[]", "invalid_input"),
        (b'{"schema_version":1,"schema_version":1}', "invalid_input"),
        (b'{"schema_version":1,"x":NaN}', "invalid_input"),
        (b'{"schema_version":1,"x":1e9999}', "invalid_input"),
        (b'{"schema_version":true}', "invalid_input"),
        (b'{"schema_version":1.0}', "invalid_input"),
        (b'{"schema_version":2}', "schema_unsupported"),
        (b"x" * 65537, "invalid_input"),
        (b"[" * 2000 + b"]" * 2000, "invalid_input"),
        (b"\xff", "invalid_input"),
        (None, "invalid_input"),
        (bytearray(b"{}"), "invalid_input"),
    ],
    ids=[
        "empty",
        "array",
        "duplicate",
        "nan",
        "overflow",
        "bool-version",
        "float-version",
        "unsupported",
        "oversized",
        "deep",
        "invalid-utf8",
        "none",
        "mutable-bytes",
    ],
)
def test_report_wire_parser_is_strict_and_bounded(data, code):
    """Reject malformed ledgers without emitting raw parse data or errors."""
    with pytest.raises(KernelTimeError) as caught:
        parse_engineering_report(data)
    assert caught.value.code == str(caught.value) == code


@pytest.mark.parametrize("index", range(7))
def test_every_case_report_roundtrips_through_bounded_parser(cases, index):
    """Both matched and mismatched engineering outcomes preserve nested tuple semantics."""
    report, _ = exercise(cases[index])
    assert parse_engineering_report(report.model_dump_json().encode()) == report


@pytest.mark.parametrize(
    "code", ["session_consumed", "cleanup_failed", "worker_termination_failed"]
)
def test_terminal_errors_abort_even_if_raised_during_conversion(cases, code):
    """A consumed session or failed containment is never a reason to proceed."""
    report, sessions = exercise(cases[5], outcomes=[KernelTimeError(code)])
    assert len(sessions) == report.attempted_count == 1
    assert report.status == "engineering_failed" and report.comparison_status == "not_evaluated"


def test_cleanup_cannot_report_a_false_acknowledgement(cases):
    """Only the declared successful void cleanup contract confirms cleanup."""

    class BadCleanup(DoubleSession):
        def close(self):
            return False

    report = _exercise_reference_case(cases[0], rule=rule_for(cases[0]), session_factory=BadCleanup)
    assert report.attempts[0].error_code == "cleanup_failed"
    assert report.attempts[0].et_seconds is None and report.status == "engineering_failed"


def test_terminal_cleanup_error_cannot_match_a_negative_control(cases):
    """Even a supplied synthetic expected error cannot bless failed containment."""
    rule = rule_for(cases[6])
    rule = type(rule).model_validate(
        rule.model_copy(
            update={"expected_errors": ("cleanup_failed",) + rule.expected_errors[1:]}
        ).model_dump()
    )
    report, _ = exercise(cases[6], rule, outcomes=[KernelTimeError("cleanup_failed")])
    assert report.comparison_status == "not_evaluated" and report.status == "engineering_failed"


def test_public_entry_has_no_io_or_worker_side_effects(cases, monkeypatch):
    """Even complete declarations do not inspect a kernel, connect or start a process."""
    import builtins
    import socket
    import subprocess

    from simulator.ephemeris import runtime

    def forbidden(*args, **kwargs):
        raise AssertionError("operational call forbidden")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(runtime.WorkerClient, "start", forbidden)
    report = run_reference_case(cases[0], context=context_declaration(complete=True))
    assert report.assessment_status == "blocked"


def test_new_tests_have_bounded_portable_nodeids(request):
    """Prevent large values in pytest's Windows environment-variable case identifier."""
    assert all(
        len(item.nodeid.encode("utf-16-le")) // 2 <= 512
        for item in request.session.items
        if item.path == request.node.path
    )
