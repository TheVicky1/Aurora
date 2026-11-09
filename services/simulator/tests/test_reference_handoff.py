"""Cross-layer engineering tests; no kernels, scientific backend or actual oracle."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from simulator.ephemeris.reference_evidence import MANDATORY_BLOCKERS, parse_reference_catalog
from simulator.ephemeris.reference_execution import run_reference_case
from simulator.ephemeris.reference_handoff import _exercise_prepared_reference
from simulator.ephemeris.reference_results import parse_engineering_report
from simulator.ephemeris.reference_runner import (
    SOURCE_CASES,
    FrozenToleranceDeclaration,
    IndependentReferenceDeclaration,
    RunnerPreparationReport,
)
from simulator.ephemeris.runtime import KernelTimeError
from tests.test_reference_evidence import context_declaration
from tests.test_reference_execution import DoubleSession, rule_for
from tests.test_reference_runner import source_fields, tolerance_fields


@pytest.fixture
def cases():
    """Read the unchanged accepted pending catalog before prohibiting operational I/O."""
    return parse_reference_catalog(
        (Path(__file__).parent / "fixtures/time_reference_cases.json").read_bytes()
    ).cases


def fixture_inputs(case):
    """Construct explicitly unverified records with fictitious hashes/identities."""
    fields = context_declaration(complete=True).model_dump()
    fields["kernel"]["kernel_version"] = case.candidate_lsk_version
    context = type(context_declaration()).model_validate(fields)
    source = (
        IndependentReferenceDeclaration(**source_fields(case))
        if case.case_id in SOURCE_CASES
        else None
    )
    tolerance = (
        FrozenToleranceDeclaration(**tolerance_fields(case, context, source))
        if case.case_id != "R7"
        else None
    )
    return dict(
        context=context,
        source=source,
        frozen_tolerance=tolerance,
        negative_rule=rule_for(case) if case.case_id == "R7" else None,
    )


def assert_gates(prepared, result):
    """Engineering results never remove preparation blockers or become scientific evidence."""
    assert prepared.preparation_status == "blocked" and prepared.actual_attempt_count == 0
    assert (
        prepared.scientific_execution_status == result.scientific_execution_status == "not_executed"
    )
    assert (
        prepared.scientific_acceptance_status
        == result.scientific_acceptance_status
        == "not_established"
    )
    assert MANDATORY_BLOCKERS <= set(prepared.blockers)
    assert MANDATORY_BLOCKERS <= set(result.assessment.blockers)
    assert prepared.reference_assessment.case_model_sha256 == result.rule.case_model_sha256
    assert prepared.reference_assessment == result.assessment
    assert prepared.reference_assessment.context_model_sha256 is not None
    assert result.execution_provenance is None
    assert RunnerPreparationReport.model_validate_json(prepared.model_dump_json()) == prepared
    assert parse_engineering_report(result.model_dump_json().encode()) == result


@pytest.mark.parametrize("index", range(7))
def test_merged_preparation_and_engineering_layers_agree(cases, index):
    """Exercise grouped/expanded schedules without promoting either layer's evidence."""
    case = cases[index]
    args = fixture_inputs(case)
    sessions = []

    def factory():
        # All numerical outputs are arbitrary software tokens. R7 scripts errors
        # solely to check exact-error accounting, not to prove operational behavior.
        outcome = (
            KernelTimeError(args["negative_rule"].expected_errors[len(sessions)])
            if index == 6
            else 10.0
        )
        session = DoubleSession(outcome)
        sessions.append(session)
        return session

    prepared, result = _exercise_prepared_reference(case, **args, session_factory=factory)
    assert_gates(prepared, result)
    assert len(sessions) == prepared.planned_total_attempts == result.attempted_count
    assert prepared.comparison_kind == result.rule.comparison_kind
    for group in prepared.attempts:
        attempts = [
            attempt
            for attempt in result.attempts
            if attempt.input_index == group.input_index
            and attempt.negative_scenario == group.negative_scenario
        ]
        assert len(attempts) == group.planned_attempt_count
    if args["frozen_tolerance"]:
        assert (
            result.rule.absolute_tolerance_seconds
            == args["frozen_tolerance"].absolute_tolerance_seconds
        )
    if index in {0, 1, 3}:
        assert result.rule.expected_value == args["source"].published_expected_et_seconds
    if index == 4:
        assert result.rule.expected_value == args["source"].published_interval_tdb_seconds
    if index in {1, 3, 4}:
        assert "independent_reference_missing" in prepared.blockers
    if index in {2, 5, 6}:
        assert result.status == "engineering_matched"


@pytest.mark.parametrize("component", ["context", "source", "frozen_tolerance"])
@pytest.mark.parametrize("bad", [None, {}, "PRIVATE-INPUT", object()])
def test_bad_declarations_never_start_a_fixture(cases, component, bad):
    """Missing, invalid and self-declared inputs are rejected before factory ownership."""
    args = fixture_inputs(cases[0])
    args[component] = bad
    with warnings.catch_warnings(record=True) as emitted, pytest.raises(KernelTimeError) as caught:
        _exercise_prepared_reference(
            cases[0], **args, session_factory=lambda: pytest.fail("factory invoked")
        )
    assert not emitted and str(caught.value) == caught.value.code == "invalid_input"


@pytest.mark.parametrize(
    "mutation", ["case", "kernel-version", "source", "tolerance", "context", "incomplete"]
)
def test_binding_drift_fails_before_factory(cases, mutation):
    """Recheck exact supplied declarations rather than using a previous matching report."""
    case = cases[0]
    args = fixture_inputs(case)
    if mutation == "case":
        case = case.model_copy(update={"case_revision": "changed"})
    elif mutation == "kernel-version":
        fields = args["context"].model_dump()
        fields["kernel"]["kernel_version"] = "another-version"
        args["context"] = type(args["context"]).model_validate(fields)
        # Even a freshly bound claimed tolerance cannot bless wrong LSK context.
        args["frozen_tolerance"] = FrozenToleranceDeclaration(
            **tolerance_fields(case, args["context"], args["source"])
        )
    elif mutation == "source":
        args["source"] = args["source"].model_copy(update={"case_model_sha256": "f" * 64})
    elif mutation == "tolerance":
        args["frozen_tolerance"] = args["frozen_tolerance"].model_copy(
            update={"context_model_sha256": "f" * 64}
        )
    elif mutation == "context":
        args["context"] = args["context"].model_copy(update={"platform": "changed-platform"})
    else:
        # Keep the kernel matching so only context completeness can reject this.
        args["context"] = args["context"].model_copy(update={"platform": None})
        args["frozen_tolerance"] = FrozenToleranceDeclaration(
            **tolerance_fields(case, args["context"], args["source"])
        )
    with pytest.raises(KernelTimeError) as caught:
        _exercise_prepared_reference(case, **args, session_factory=lambda: pytest.fail("called"))
    assert caught.value.code == "invalid_input"


@pytest.mark.parametrize("index", [2, 5])
def test_property_rules_cannot_accept_an_irrelevant_source(cases, index):
    """Properties do not silently inherit an unrelated numerical source."""
    args = fixture_inputs(cases[index])
    args["source"] = fixture_inputs(cases[0])["source"]
    with pytest.raises(KernelTimeError):
        _exercise_prepared_reference(
            cases[index], **args, session_factory=lambda: pytest.fail("called")
        )


@pytest.mark.parametrize("mutation", ["missing", "untyped", "wrong-case", "wrong-kind"])
def test_negative_controls_require_an_explicit_bound_synthetic_rule(cases, mutation):
    """No implicit mapping of scientific negative controls is approved by this handoff."""
    args = fixture_inputs(cases[6])
    if mutation == "missing":
        args["negative_rule"] = None
    elif mutation == "untyped":
        args["negative_rule"] = {}
    elif mutation == "wrong-kind":
        args["negative_rule"] = rule_for(cases[0])
    else:
        args["negative_rule"] = args["negative_rule"].model_copy(
            update={"case_model_sha256": "f" * 64}
        )
    with pytest.raises(KernelTimeError):
        _exercise_prepared_reference(
            cases[6], **args, session_factory=lambda: pytest.fail("called")
        )


def test_unexpected_negative_rule_is_not_ignored(cases):
    """One rule cannot silently override or supplement the bound numerical declarations."""
    args = fixture_inputs(cases[0])
    args["negative_rule"] = rule_for(cases[6])
    with pytest.raises(KernelTimeError):
        _exercise_prepared_reference(
            cases[0], **args, session_factory=lambda: pytest.fail("called")
        )


@pytest.mark.parametrize(
    "component,field,value",
    [
        ("context", "kernel", "PRIVATE-INVALID"),
        ("source", "input_utc", (None,)),
        ("source", "published_expected_et_seconds", object()),
        ("frozen_tolerance", "declared_frozen_at_utc", object()),
        ("frozen_tolerance", "absolute_tolerance_seconds", True),
    ],
)
def test_constructed_or_copied_inputs_cannot_bypass_handoff(cases, component, field, value):
    """Contain malformed copied models, including serialization warning paths."""
    args = fixture_inputs(cases[0])
    args[component] = args[component].model_copy(update={field: value})
    with warnings.catch_warnings(record=True) as emitted, pytest.raises(KernelTimeError) as caught:
        _exercise_prepared_reference(
            cases[0], **args, session_factory=lambda: pytest.fail("called")
        )
    assert not emitted and caught.value.code == str(caught.value) == "invalid_input"


def test_inconsistent_harness_result_is_contained(cases, monkeypatch):
    """A broken internal result cannot leak raw post-execution validation details."""
    from simulator.ephemeris import reference_handoff

    monkeypatch.setattr(reference_handoff, "_exercise_reference_case", lambda *a, **k: None)
    with pytest.raises(KernelTimeError) as caught:
        _exercise_prepared_reference(
            cases[2], **fixture_inputs(cases[2]), session_factory=DoubleSession
        )
    assert str(caught.value) == "worker_protocol_error"


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("PRIVATE-INTERNAL-FAILURE"),
        ValueError("PRIVATE-INTERNAL-FAILURE"),
        KernelTimeError("runtime_unavailable"),
    ],
    ids=["runtime", "value", "unexpected-domain"],
)
def test_harness_exception_is_sanitized(cases, monkeypatch, error):
    """Unexpected internal failures cannot expose private exception details."""
    from simulator.ephemeris import reference_handoff

    def broken(*args, **kwargs):
        raise error

    monkeypatch.setattr(reference_handoff, "_exercise_reference_case", broken)
    with pytest.raises(KernelTimeError) as caught:
        _exercise_prepared_reference(
            cases[2], **fixture_inputs(cases[2]), session_factory=DoubleSession
        )
    assert str(caught.value) == "worker_protocol_error"


@pytest.mark.parametrize("factory", [None, {}, 1, False])
def test_noncallable_factory_is_invalid_input(cases, factory):
    """Reject invalid fixture configuration before entering the harness."""
    with pytest.raises(KernelTimeError) as caught:
        _exercise_prepared_reference(cases[2], **fixture_inputs(cases[2]), session_factory=factory)
    assert str(caught.value) == "invalid_input"


def test_legitimate_cleanup_abort_remains_an_engineering_failure(cases):
    """Result binding must preserve an honest partial ledger after failed cleanup."""

    def factory():
        return DoubleSession(cleanup_error=RuntimeError("PRIVATE-CLEANUP"))

    prepared, result = _exercise_prepared_reference(
        cases[5], **fixture_inputs(cases[5]), session_factory=factory
    )
    assert_gates(prepared, result)
    assert result.attempted_count == 1 and result.planned_attempt_count == 20
    assert result.attempts[0].error_code == "cleanup_failed"
    assert result.status == "engineering_failed" and "PRIVATE" not in result.model_dump_json()


@pytest.mark.parametrize("mutation", ["rule", "original-offset", "case-revision"])
def test_valid_but_unrelated_harness_report_is_rejected(cases, monkeypatch, mutation):
    """A schema-valid internal report must still match the exact requested inputs."""
    from simulator.ephemeris import reference_handoff
    from simulator.ephemeris.reference_execution import _exercise_reference_case
    from simulator.ephemeris.reference_results import EngineeringRunReport

    case = cases[5] if mutation == "case-revision" else cases[2]
    standalone_case = case
    if mutation == "case-revision":
        standalone_case = type(case).model_validate(
            case.model_copy(update={"case_revision": "unrelated-fixture-revision"}).model_dump()
        )
    result = _exercise_reference_case(
        standalone_case, rule=rule_for(standalone_case), session_factory=DoubleSession
    )
    fields = result.model_dump()
    if mutation == "rule":
        fields["rule"]["absolute_tolerance_seconds"] = 123.0
    elif mutation == "original-offset":
        fields["attempts"][1]["original_input"] = case.input_utc[0]
    else:
        # A ledger alone cannot authenticate its case fingerprint; the handoff
        # must check the exact supplied case rather than merely matching hashes.
        from simulator.ephemeris.reference_results import model_digest

        fields["rule"]["case_model_sha256"] = model_digest(case)
        fields["assessment"]["case_model_sha256"] = model_digest(case)
    unrelated = EngineeringRunReport.model_validate(fields)
    monkeypatch.setattr(reference_handoff, "_exercise_reference_case", lambda *a, **k: unrelated)
    with pytest.raises(KernelTimeError) as caught:
        _exercise_prepared_reference(case, **fixture_inputs(case), session_factory=DoubleSession)
    assert str(caught.value) == "worker_protocol_error"


def test_engineering_match_cannot_activate_production(cases, monkeypatch):
    """Complete metadata and a synthetic match never start native/runtime I/O."""
    import builtins
    import socket
    import subprocess

    from simulator.ephemeris import operational, runtime

    args = fixture_inputs(cases[2])

    def forbidden(*args, **kwargs):
        raise AssertionError("operational call forbidden")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(runtime.WorkerClient, "start", forbidden)
    monkeypatch.setattr(operational._SpiceBackend, "load", forbidden)
    prepared, result = _exercise_prepared_reference(cases[2], **args, session_factory=DoubleSession)
    assert result.status == "engineering_matched"
    assert_gates(prepared, result)
    production = run_reference_case(cases[2], context=args["context"])
    assert production.actual_repetitions == 0 and production.observed_et_seconds is None
    assert MANDATORY_BLOCKERS <= set(production.blockers)


def test_portable_nodeids_are_bounded(request):
    """Keep Windows environment-variable case IDs bounded without skipping tests."""
    assert all(
        len(item.nodeid.encode("utf-16-le")) // 2 <= 512
        for item in request.session.items
        if item.path == request.node.path
    )
