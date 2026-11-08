"""Portable runner preparation tests; all nonpublished numbers are arbitrary metadata tokens."""

from __future__ import annotations

import hashlib
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from simulator.ephemeris import reference_runner as runner
from simulator.ephemeris.manifests import MAX_RECORD_BYTES
from simulator.ephemeris.reference_evidence import MANDATORY_BLOCKERS, parse_reference_catalog
from simulator.ephemeris.reference_runner import (
    AttemptPlan,
    FrozenToleranceDeclaration,
    IndependentReferenceDeclaration,
    RunnerPreparationReport,
    parse_frozen_tolerance,
    parse_independent_reference,
    prepare_reference_run,
)
from simulator.ephemeris.runtime import KernelTimeError
from tests.test_reference_evidence import context_declaration


@pytest.fixture
def cases():
    """Reuse the unchanged pending catalog; reading this test fixture is not kernel use."""
    return parse_reference_catalog(
        (Path(__file__).parent / "fixtures/time_reference_cases.json").read_bytes()
    ).cases


def digest(model):
    """Independent test calculation of the documented normalized-model fingerprint."""
    return hashlib.sha256(model.model_dump_json().encode()).hexdigest()


def source_fields(case):
    """Construct unverified source metadata; invented tokens below are never scientific oracles."""
    return {
        "schema_version": 1,
        "case_id": case.case_id,
        "case_model_sha256": digest(case),
        "source_url": case.source_url or "https://example.invalid/not-scientific-evidence",
        "source_location": case.source_location or "SOFTWARE DECLARATION TEST ONLY",
        "source_revision": "software-test-v1",
        "source_inspected_on": "2026-11-08",
        "independence_statement": "TEST DECLARATION ONLY; no actual independent review performed",
        "input_utc": case.input_utc if case.case_id == "R5" else case.input_utc[:1],
        "candidate_lsk_version": case.candidate_lsk_version,
        "published_expected_et_seconds": (
            None
            if case.case_id == "R5"
            else case.published_expected_et_seconds
            if case.published_expected_et_seconds is not None
            else -1.25
        ),
        "published_interval_tdb_seconds": 1.25 if case.case_id == "R5" else None,
        "published_decimal_places": case.published_decimal_places
        if case.published_decimal_places is not None
        else 2,
    }


def tolerance_fields(case, context, source=None):
    """Claim a frozen declaration using fictitious review evidence, never accepted approval."""
    return {
        "schema_version": 1,
        "case_model_sha256": digest(case),
        "context_model_sha256": digest(context),
        "source_model_sha256": digest(source) if source else None,
        "comparison_kind": runner.COMPARISONS[case.case_id],
        "absolute_tolerance_seconds": 0.0,
        "relative_tolerance": 0.0,
        "tolerance_rationale": "SOFTWARE TEST ONLY; not a scientific threshold",
        "review_reference": "https://example.invalid/not-an-approval",
        "reviewer_login": "TheVicky1",
        "reviewer_account_id": 224829651,
        "declared_frozen_at_utc": "2026-11-08T00:00:00Z",
    }


def no_science(report):
    """Every report retains real gates and zero execution, even with complete declarations."""
    assert report.preparation_status in {"blocked", "failed"}
    assert MANDATORY_BLOCKERS <= set(report.blockers)
    assert "execution_backend_not_connected" in report.blockers
    assert report.actual_attempt_count == 0 and type(report.actual_attempt_count) is int
    assert report.observations is report.residuals is report.execution_provenance is None
    assert report.scientific_execution_status == "not_executed"
    assert report.scientific_acceptance_status == "not_established"


def invalid(action, code="invalid_input"):
    """Assert sanitized domain errors, never direct Pydantic/private input details."""
    with pytest.raises(KernelTimeError) as caught:
        action()
    assert caught.value.code == code and str(caught.value) == code


def test_all_cases_have_deterministic_bound_plans_and_roundtrip(cases):
    """R1-R7 plans have exact grouped attempts and remain blocked on any platform."""
    expected = [1, 1, 2, 2, 2, 20, 6]
    for case, count in zip(cases, expected, strict=True):
        report = prepare_reference_run(case)
        no_science(report)
        assert report.preparation_status == "blocked"
        assert report.planned_total_attempts == count
        assert report == prepare_reference_run(case)
        assert RunnerPreparationReport.model_validate_json(report.model_dump_json()) == report
        assert tuple(attempt.input_index for attempt in report.attempts) == (
            (0,) * 6 if case.case_id == "R7" else (0,) if case.case_id in {"R1", "R2"} else (0, 1)
        )
    assert cases[2].input_utc[0] != cases[2].input_utc[1]
    assert (
        prepare_reference_run(cases[2]).attempts[0].input_utc
        == prepare_reference_run(cases[2]).attempts[1].input_utc
    )
    assert [a.negative_scenario for a in prepare_reference_run(cases[6]).attempts] == list(
        cases[6].negative_scenarios
    )


def test_reference_runner_nodeids_remain_bounded(request):
    """Large parser payloads must never become Windows environment-variable values."""
    oversized = [
        item
        for item in request.session.items
        if item.path == request.node.path and len(item.nodeid.encode("utf-16-le")) // 2 > 512
    ]
    if oversized:
        pytest.fail("reference-runner test IDs exceed the 512 UTF-16-unit budget")


def test_missing_and_invalid_case_are_distinct():
    """Invalid input does not masquerade as missing evidence or an executed failure."""
    missing = prepare_reference_run()
    bad = prepare_reference_run(object())
    assert missing.preparation_status == "blocked" and bad.preparation_status == "failed"
    assert "reference_case_missing" in missing.blockers
    assert "reference_case_invalid" in bad.blockers
    assert missing.attempts == bad.attempts == ()
    no_science(missing)
    no_science(bad)


@pytest.mark.parametrize("index", range(6))
def test_complete_unverified_declarations_never_enable_execution(cases, index):
    """Claimed reviewer names and hashes are not authenticated approval."""
    case, context = cases[index], context_declaration(complete=True)
    source = (
        IndependentReferenceDeclaration(**source_fields(case))
        if case.case_id in runner.SOURCE_CASES
        else None
    )
    tolerance = FrozenToleranceDeclaration(**tolerance_fields(case, context, source))
    report = prepare_reference_run(case, context=context, source=source, frozen_tolerance=tolerance)
    no_science(report)
    assert report.preparation_status == "blocked"
    assert report.frozen_tolerance_state == "declared_unverified"
    assert "tolerance_not_approved" in report.blockers
    assert report.source_state == ("declared_unverified" if source else "not_required")
    serialized = report.model_dump_json()
    assert "not-an-approval" not in serialized
    assert "TEST DECLARATION" not in serialized


@pytest.mark.parametrize(
    "field,value",
    [
        ("case_model_sha256", "f" * 64),
        ("case_id", "R2"),
        ("candidate_lsk_version", "different-version"),
        ("input_utc", ("2017-07-14T19:46:01Z",)),
        ("published_expected_et_seconds", 1.25),
        ("published_decimal_places", 5),
        ("source_url", "https://example.invalid/different"),
        ("source_location", "different"),
    ],
)
def test_source_mismatches_are_failed_metadata_not_science(cases, field, value):
    """Revalidated but unrelated source declarations cannot bind to an existing case."""
    fields = source_fields(cases[0])
    fields[field] = value
    source = IndependentReferenceDeclaration.model_construct(**fields)
    report = prepare_reference_run(cases[0], source=source)
    no_science(report)
    assert report.preparation_status == "failed"
    assert report.source_state in {"mismatched", "invalid"}


@pytest.mark.parametrize(
    "field,value",
    [
        ("case_model_sha256", "f" * 64),
        ("context_model_sha256", "f" * 64),
        ("source_model_sha256", "f" * 64),
        ("comparison_kind", "leap_interval"),
    ],
)
def test_tolerance_binds_all_model_digests_and_comparison(cases, field, value):
    """Tolerance declarations cannot drift to another case, source, context or rule."""
    case, context = cases[0], context_declaration(complete=True)
    source = IndependentReferenceDeclaration(**source_fields(case))
    fields = tolerance_fields(case, context, source)
    fields[field] = value
    tolerance = FrozenToleranceDeclaration(**fields)
    report = prepare_reference_run(case, context=context, source=source, frozen_tolerance=tolerance)
    assert report.frozen_tolerance_state == "mismatched" and report.preparation_status == "failed"
    no_science(report)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"[]",
        b"null",
        b"{",
        b"\xff",
        b" " * (MAX_RECORD_BYTES + 1),
        b'{"schema_version":1,"schema_version":1}',
        b'{"schema_version":true}',
        b'{"schema_version":1.0}',
        b'{"schema_version":1,"extra":NaN}',
        b'{"schema_version":1,"extra":1e9999}',
        b"[" * 2000 + b"]" * 2000,
        None,
        "{}",
        bytearray(b"{}"),
    ],
    ids=[
        "empty",
        "array",
        "null",
        "incomplete",
        "invalid-utf8",
        "oversized",
        "duplicate-key",
        "boolean-schema",
        "float-schema",
        "nan",
        "overflow-number",
        "deep-nesting",
        "none",
        "text",
        "mutable-bytes",
    ],
)
@pytest.mark.parametrize("parser", [parse_independent_reference, parse_frozen_tolerance])
def test_bounded_strict_declaration_parsers(data, parser):
    """Reject malformed/coercing/unbounded JSON without private parse errors."""
    invalid(lambda: parser(data))


@pytest.mark.parametrize("parser", [parse_independent_reference, parse_frozen_tolerance])
def test_unsupported_declaration_schema(parser):
    """Only actual unsupported integer versions get the stable schema code."""
    invalid(lambda: parser(b'{"schema_version":2}'), "schema_unsupported")


@pytest.mark.parametrize(
    "field,value",
    [
        ("absolute_tolerance_seconds", -1.0),
        ("absolute_tolerance_seconds", float("nan")),
        ("absolute_tolerance_seconds", float("inf")),
        ("absolute_tolerance_seconds", True),
        ("relative_tolerance", True),
        ("relative_tolerance", "0"),
        ("relative_tolerance", 1e-6),
        ("reviewer_account_id", 224829651.0),
        ("reviewer_login", "other"),
        ("review_reference", "http://example.invalid"),
        ("tolerance_rationale", " "),
        ("verification_status", "verified"),
        ("declared_frozen_at_utc", datetime(2026, 11, 8)),
        ("declared_frozen_at_utc", datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1)))),
    ],
)
def test_frozen_fields_are_strict_and_unverified(cases, field, value):
    """Finite immutable comparison metadata still needs independent review."""
    fields = tolerance_fields(
        cases[0], context_declaration(), IndependentReferenceDeclaration(**source_fields(cases[0]))
    )
    fields[field] = value
    with pytest.raises(ValidationError):
        FrozenToleranceDeclaration(**fields)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_url", "http://example.invalid"),
        ("source_url", "https://a:b@example.invalid"),
        ("source_revision", " "),
        ("source_location", "\ud800"),
        ("independence_statement", "\x00"),
        ("source_inspected_on", "2026-02-30"),
        ("published_decimal_places", True),
        ("published_decimal_places", 17),
        ("published_expected_et_seconds", float("nan")),
        ("published_interval_tdb_seconds", 1.25),
        ("verification_status", "verified"),
        ("input_utc", ("0001-01-01T00:00:00+01:00",)),
        ("input_utc", ("2016-12-31T23:59:60Z",)),
    ],
)
def test_source_records_do_not_accept_ambiguous_or_coercing_metadata(cases, field, value):
    """Validate review declarations without fabricating scientific compatibility."""
    fields = source_fields(cases[0])
    fields[field] = value
    with pytest.raises(ValidationError):
        IndependentReferenceDeclaration(**fields)


@pytest.mark.parametrize("index", [1, 3, 4])
def test_pending_cases_stay_pending_and_fixture_is_unchanged(cases, index):
    """Preparation cannot silently turn R2/R4/R5 research gaps into references."""
    case = cases[index]
    before = case.model_dump_json()
    report = prepare_reference_run(case)
    assert "independent_reference_missing" in report.blockers
    assert report.source_state == "missing"
    assert before == case.model_dump_json()
    assert case.published_expected_et_seconds is None
    no_science(report)


@pytest.mark.parametrize(
    "mutation",
    [
        {"actual_attempt_count": 1},
        {"actual_attempt_count": False},
        {"observations": [1.25]},
        {"residuals": [0.0]},
        {"execution_provenance": {}},
        {"scientific_execution_status": "executed"},
        {"scientific_acceptance_status": "passed"},
        {"preparation_status": "ready"},
        {"planned_total_attempts": True},
        {"planned_total_attempts": 19},
        {"attempts": ()},
        {"comparison_kind": "absolute_et"},
        {"source_state": "declared_unverified", "source_model_sha256": "f" * 64},
        {"frozen_tolerance_state": "missing", "frozen_tolerance_model_sha256": "f" * 64},
        {"blockers": ()},
    ],
)
def test_persisted_report_rejects_fake_success_and_contradictory_plans(cases, mutation):
    """Reports are strict records, not dictionaries where gates/counts can disappear."""
    fields = prepare_reference_run(cases[5]).model_dump()
    fields.update(mutation)
    with pytest.raises(ValidationError):
        RunnerPreparationReport.model_validate(fields)


@pytest.mark.parametrize("field", ["source", "frozen_tolerance"])
@pytest.mark.parametrize("bad", [object(), {}, "private-input", False])
def test_untyped_declarations_fail_without_exposing_input(cases, field, bad):
    """Malformed declarations produce sanitized metadata failures on every platform."""
    with warnings.catch_warnings(record=True) as emitted:
        report = prepare_reference_run(cases[0], **{field: bad})
    assert not emitted and report.preparation_status == "failed"
    assert "private-input" not in report.model_dump_json()
    no_science(report)


def test_model_copy_bypasses_are_revalidated_without_warning_leaks(cases):
    """Malformed copied values cannot bypass validation or disclose private values."""
    source = IndependentReferenceDeclaration(**source_fields(cases[0]))
    malformed = source.model_copy(update={"published_expected_et_seconds": "PRIVATE-VALUE"})
    bad_case = cases[0].model_copy(update={"input_utc": ("PRIVATE-TIME",)})
    with warnings.catch_warnings(record=True) as emitted:
        source_report = prepare_reference_run(cases[0], source=malformed)
        case_report = prepare_reference_run(bad_case)
    assert not emitted
    assert source_report.source_state == "invalid"
    assert case_report.reference_assessment.case_id is None
    for report in (source_report, case_report):
        no_science(report)
        assert report.preparation_status == "failed" and "PRIVATE" not in report.model_dump_json()


def test_json_roundtrips_preserve_declarations_and_fixed_status(cases):
    """Parser output records declaration identity, never reviewer authenticity."""
    source = IndependentReferenceDeclaration(**source_fields(cases[0]))
    tolerance = FrozenToleranceDeclaration(
        **tolerance_fields(cases[0], context_declaration(), source)
    )
    assert parse_independent_reference(source.model_dump_json().encode()) == source
    assert parse_frozen_tolerance(tolerance.model_dump_json().encode()) == tolerance
    with pytest.raises(ValidationError):
        tolerance.absolute_tolerance_seconds = 1.0


def test_preparation_has_no_operational_side_effects(cases, monkeypatch):
    """Even complete declarations cannot open a file, start a worker or call a converter."""
    import builtins
    import socket
    import subprocess

    from simulator.ephemeris import runtime

    def forbidden(*args, **kwargs):
        """Fail immediately if any execution boundary is crossed by preparation."""
        raise AssertionError("operational call forbidden")

    context = context_declaration(complete=True)
    source = IndependentReferenceDeclaration(**source_fields(cases[0]))
    tolerance = FrozenToleranceDeclaration(**tolerance_fields(cases[0], context, source))
    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(runtime.WorkerClient, "start", forbidden)
    report = prepare_reference_run(
        cases[0], context=context, source=source, frozen_tolerance=tolerance
    )
    assert report.preparation_status == "blocked"
    no_science(report)


def test_invalid_source_cannot_become_a_matched_property_tolerance(cases):
    """An irrelevant malformed source must not vanish into a null digest match."""
    case, context = cases[2], context_declaration(complete=True)
    tolerance = FrozenToleranceDeclaration(**tolerance_fields(case, context))
    report = prepare_reference_run(
        case, context=context, source=object(), frozen_tolerance=tolerance
    )
    assert report.source_state == "invalid" and report.frozen_tolerance_state == "mismatched"
    assert report.preparation_status == "failed"


@pytest.mark.parametrize(
    "field,value",
    [
        ("input_utc", "0001-01-01T00:00:00+01:00"),
        ("input_utc", "9999-12-31T23:59:59.999999-01:00"),
        ("input_index", True),
        ("planned_attempt_count", False),
        ("planned_attempt_count", 101),
        ("worker_policy", "reuse"),
    ],
)
def test_attempt_inputs_are_canonical_bounded_and_explicit(field, value):
    """Even direct plan construction cannot claim unsupported worker/input behavior."""
    fields = {
        "schema_version": 1,
        "input_utc": "1999-01-01T00:00:00.000000Z",
        "input_index": 0,
        "planned_attempt_count": 1,
        "negative_scenario": None,
    }
    fields[field] = value
    with pytest.raises(ValidationError):
        AttemptPlan(**fields)


@pytest.mark.parametrize("changed", ["case", "source", "tolerance", "context"])
def test_malformed_copied_models_never_leak_warnings_or_claim_science(cases, changed):
    """Contain invalid nested declarations at every typed entry seam."""
    case, context = cases[0], context_declaration(complete=True)
    source = IndependentReferenceDeclaration(**source_fields(case))
    tolerance = FrozenToleranceDeclaration(**tolerance_fields(case, context, source))
    if changed == "case":
        case = case.model_copy(update={"case_id": "PRIVATE-INVALID"})
    elif changed == "source":
        source = source.model_copy(update={"source_revision": object()})
    elif changed == "tolerance":
        tolerance = tolerance.model_copy(update={"absolute_tolerance_seconds": "PRIVATE-INVALID"})
    else:
        context = context.model_copy(update={"kernel": "PRIVATE-INVALID"})
    with warnings.catch_warnings(record=True) as emitted:
        report = prepare_reference_run(
            case, context=context, source=source, frozen_tolerance=tolerance
        )
    assert not emitted and report.preparation_status == "failed"
    assert "PRIVATE" not in report.model_dump_json()
    no_science(report)


def test_nested_report_bypasses_are_revalidated(cases):
    """A constructed nested assessor cannot remove mandatory scientific gates."""
    report = prepare_reference_run(cases[0])
    fields = report.model_dump()
    fields["reference_assessment"] = report.reference_assessment.model_copy(update={"blockers": ()})
    with pytest.raises(ValidationError):
        RunnerPreparationReport.model_validate(fields)


def test_bad_source_context_state_cannot_claim_matched_tolerance(cases):
    """Persisted reports preserve the same binding prerequisites as their producer."""
    context = context_declaration(complete=True)
    source = IndependentReferenceDeclaration(**source_fields(cases[0]))
    tolerance = FrozenToleranceDeclaration(**tolerance_fields(cases[0], context, source))
    report = prepare_reference_run(
        cases[0], context=context, source=source, frozen_tolerance=tolerance
    )
    fields = report.model_dump()
    fields.update(source_state="invalid", source_model_sha256=None, preparation_status="failed")
    fields["blockers"] = runner._diagnostics(
        report.reference_assessment, "invalid", "declared_unverified"
    )
    with pytest.raises(ValidationError):
        RunnerPreparationReport.model_validate(fields)


def test_change_to_either_original_offset_invalidates_old_bindings(cases):
    """Equal normalized instants do not excuse modifying a reviewed case's original input."""
    original, context = cases[3], context_declaration(complete=True)
    source = IndependentReferenceDeclaration(**source_fields(original))
    tolerance = FrozenToleranceDeclaration(**tolerance_fields(original, context, source))
    changed = original.model_copy(
        update={"input_utc": (original.input_utc[0], original.input_utc[0])}
    )
    report = prepare_reference_run(
        changed, context=context, source=source, frozen_tolerance=tolerance
    )
    assert report.source_state == report.frozen_tolerance_state == "mismatched"
    no_science(report)
