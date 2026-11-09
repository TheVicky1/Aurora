"""Software-only reference planning: no SPICE calls, inputs or observed ET values."""

from __future__ import annotations

import copy
import hashlib
import json
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from simulator.ephemeris import manifests, runtime
from simulator.ephemeris.reference_evidence import (
    MANDATORY_BLOCKERS,
    ReferenceAssessment,
    ReferenceCase,
    ReferenceContextDeclaration,
    assess_reference_case,
    parse_reference_catalog,
)

DATA = json.loads((Path(__file__).parent / "fixtures/time_reference_cases.json").read_text())


@pytest.fixture
def raw():
    """Provide isolated mutable planning metadata, never an execution fixture."""
    return copy.deepcopy(DATA)


@pytest.fixture
def catalog(raw):
    """Parse the exact pending fixture through the bounded production parser."""
    return parse_reference_catalog(json.dumps(raw).encode())


def context_declaration(*, complete=False):
    """Use fictitious declaration identities; none is actual operational evidence."""
    fields = {
        name: None
        for name in ReferenceContextDeclaration.model_fields
        if name not in {"schema_version", "verification_status"}
    }
    if complete:
        fields.update(
            manifest={
                "manifest_id": "fixture",
                "manifest_version": "fixture-v1",
                "sha256": "0" * 64,
            },
            kernel={
                "kernel_id": "fixture",
                "kernel_version": "fixture-v1",
                "role": "LSK",
                "sha256": "0" * 64,
                "source_url": "https://example.invalid/no-kernel",
                "custody_reference": "private-fixture-reference",
            },
            approval_record_id="fixture-approval",
            approval_record_sha256="0" * 64,
            runtime={
                "binding": "spiceypy",
                "binding_version": "8.3.0",
                "toolkit_version": "SOFTWARE_FIXTURE_ONLY",
            },
            python_version="fixture-3.12",
            platform="fixture-platform",
            source_commit="0" * 40,
        )
    return ReferenceContextDeclaration(schema_version=1, **fields)


def assert_no_science(report):
    """Every valid/invalid/complete input retains unexecuted scientific status."""
    assert report.scientific_execution_status == "not_executed"
    assert report.scientific_acceptance_status == "not_established"
    assert report.actual_repetitions == 0
    assert report.observed_et_seconds is None
    assert report.residual_seconds is None
    assert report.execution_provenance is None
    assert MANDATORY_BLOCKERS <= set(report.blockers)
    assert report.assessment_status in {"blocked", "failed"}


def test_complete_ordered_matrix_keeps_all_scientific_cases_unexecuted(catalog):
    """Typed case coverage is not scientific execution or acceptance."""
    assert [c.case_id for c in catalog.cases] == [f"R{i}" for i in range(1, 8)]
    for case in catalog.cases:
        report = assess_reference_case(case)
        assert_no_science(report)
        assert report.assessment_status == "blocked"
        assert report.evidence_kind == case.evidence_kind
        assert report == assess_reference_case(case)
        assert ReferenceAssessment.model_validate_json(report.model_dump_json()) == report


def test_absolute_references_properties_and_negative_controls_remain_distinct(catalog):
    """Property success must never be substituted for missing absolute evidence."""
    assert [c.evidence_kind for c in catalog.cases] == [
        "independent_absolute_reference",
        "independent_absolute_reference",
        "metamorphic_check",
        "independent_absolute_reference",
        "metamorphic_check",
        "metamorphic_check",
        "negative_control",
    ]
    for index in [1, 3, 4]:
        case = catalog.cases[index]
        assert case.source_review_status == "pending_independent_evidence"
        assert case.published_expected_et_seconds is None
        assert "independent_reference_missing" in assess_reference_case(case).blockers


def test_r1_published_target_and_tolerance_proposal_are_not_observations(catalog):
    """Preserve the independently published number while leaving approval absent."""
    case = catalog.cases[0]
    assert case.published_expected_et_seconds == 553333629.183727
    assert case.published_decimal_places == 6
    assert case.proposed_absolute_tolerance_seconds == 1e-6
    assert case.proposed_relative_tolerance == 0
    assert case.tolerance_proposal_rationale.startswith("PROPOSAL ONLY")
    assert case.approved_absolute_tolerance_seconds is None
    assert "tolerance_not_approved" in assess_reference_case(case).blockers


def test_offset_normalization_preserves_microseconds_without_an_et_calculation(catalog):
    """UTC-equivalence preparation is pure datetime work, not scientific evidence."""
    for index in [2, 3]:
        normalized = assess_reference_case(catalog.cases[index]).normalized_utc_inputs
        assert normalized[0] == normalized[1]
    assert assess_reference_case(catalog.cases[3]).normalized_utc_inputs == (
        "2017-07-14T19:46:00.123456Z",
        "2017-07-14T19:46:00.123456Z",
    )


def test_repeatability_metadata_is_planned_per_input_not_completed(catalog):
    """R6 plans ten fresh-worker attempts for both R1 and R2, but executes none."""
    case = catalog.cases[5]
    report = assess_reference_case(case)
    assert report.planned_repetitions == 10
    assert len(report.normalized_utc_inputs) == 2
    assert report.actual_repetitions == 0
    assert_no_science(report)


def test_r7_is_an_explicit_negative_control_plan_without_numerical_tolerance(catalog):
    """A control-plan record is neither an executed error test nor an ET oracle."""
    case = catalog.cases[6]
    assert set(case.negative_scenarios) == {
        "missing_kernel",
        "wrong_kernel",
        "unapproved_kernel",
        "runtime_identity_mismatch",
        "kernel_load_failure",
        "invalid_datetime",
    }
    assert "tolerance_not_approved" not in assess_reference_case(case).blockers
    assert_no_science(assess_reference_case(case))


@pytest.mark.parametrize("complete", [False, True])
def test_declared_runtime_context_cannot_authorize_scientific_execution(catalog, complete):
    """Even complete provenance declarations remain unverified without actual inputs."""
    declaration = context_declaration(complete=complete)
    report = assess_reference_case(catalog.cases[0], context=declaration)
    assert report.assessment_status == "blocked"
    assert (
        report.context_model_sha256
        == hashlib.sha256(declaration.model_dump_json().encode()).hexdigest()
    )
    assert ("runtime_context_incomplete" in report.blockers) is (not complete)
    assert_no_science(report)
    for private in ["private-fixture-reference", "example.invalid", "SOFTWARE_FIXTURE_ONLY"]:
        assert private not in report.model_dump_json()


@pytest.mark.parametrize("value", [None, True, 0, b"{}", {}, "private-raw-input"])
def test_missing_and_invalid_cases_have_distinct_controlled_classifications(value):
    """Missing plans are blocked; malformed objects are metadata failures only."""
    report = assess_reference_case(value)
    assert_no_science(report)
    assert report.case_id is None
    assert report.case_model_sha256 is None
    assert report.normalized_utc_inputs == ()
    assert report.assessment_status == ("blocked" if value is None else "failed")
    assert "private-raw-input" not in report.model_dump_json()


@pytest.mark.parametrize("value", [True, 0, b"{}", {}, "private-runtime"])
def test_invalid_contexts_are_metadata_failures_with_no_provenance_claim(catalog, value):
    """Invalid context cannot be recorded as actual or verified execution provenance."""
    report = assess_reference_case(catalog.cases[0], context=value)
    assert report.failure_codes == ("runtime_context_invalid",)
    assert report.context_model_sha256 is None
    assert report.case_id == "R1"
    assert_no_science(report)
    assert "private-runtime" not in report.model_dump_json()


@pytest.mark.parametrize("version", [True, 1.0, "1", None])
def test_parser_rejects_coerced_schema_versions(raw, version):
    """Only an explicit integer catalog version is valid."""
    raw["schema_version"] = version
    with pytest.raises(runtime.KernelTimeError, match="^invalid_input$"):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize("version", [0, 2, -1])
def test_parser_reports_unsupported_catalog_versions(raw, version):
    """Unknown integer schema is distinct from malformed metadata."""
    raw["schema_version"] = version
    with pytest.raises(runtime.KernelTimeError, match="^schema_unsupported$"):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize(
    "data",
    [
        None,
        "private-input",
        b"",
        b"[]",
        b'{"x":1,"x":2}',
        b'{"x":NaN}',
        b'{"x":1e999}',
        b"\xff",
        b"{" + b" " * 65536 + b"}",
        b'{"x":' + b"[" * 1500,
    ],
    ids=[
        "none",
        "string",
        "empty",
        "array",
        "duplicate",
        "nan",
        "overflow",
        "utf8",
        "oversize",
        "deep",
    ],
)
def test_parser_failures_are_bounded_and_sanitized(data):
    """Malformed records never expose source metadata or raw parser details."""
    with pytest.raises(runtime.KernelTimeError) as caught:
        parse_reference_catalog(data)
    assert str(caught.value) == "invalid_input"
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("flag", [True, 0, 1, "false", None])
def test_catalog_cannot_enable_execution_or_coerce_false(raw, flag):
    """A scope declaration is not an operational configuration switch."""
    raw["scientific_execution_authorized"] = flag
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "reordered", "repeat-target"])
def test_complete_matrix_cannot_silently_omit_or_relabel_cases(raw, mutation):
    """Catalog completeness and repetition targets must be verifiable."""
    if mutation == "missing":
        raw["cases"].pop()
    elif mutation == "duplicate":
        raw["cases"][-1] = copy.deepcopy(raw["cases"][0])
    elif mutation == "reordered":
        raw["cases"].reverse()
    else:
        raw["cases"][5]["input_utc"][1] = "1998-01-01T00:00:00Z"
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize(
    "field,value",
    [
        ("observed_et_seconds", 553333629.183727),
        ("approved_kernel_sha256", "0" * 64),
        ("approved_absolute_tolerance_seconds", 1e-6),
        ("actual_repetitions", 1),
        ("actual_repetitions", False),
        ("actual_repetitions", 0.0),
        ("status", "passed"),
        ("source_review_status", "approved"),
        ("evidence_kind", "metamorphic_check"),
        ("property_kind", "offset_equivalence"),
        ("published_decimal_places", True),
        ("source_inspected_on", "2026-02-30"),
        ("source_location", " "),
        ("source_location", "private\nline"),
        ("reason", "bad\ud800"),
        ("runtime_backend", "live"),
    ],
    ids=[
        "observation",
        "kernel-approval",
        "tolerance-approval",
        "execution",
        "bool-execution",
        "float-execution",
        "pass",
        "source-approval",
        "category",
        "property",
        "precision-bool",
        "bad-date",
        "blank-source",
        "control-source",
        "surrogate",
        "unknown",
    ],
)
def test_case_records_cannot_promote_proposals_to_verified_results(raw, field, value):
    """Unapproved assertions, ambiguous metadata and enabling fields are rejected."""
    raw["cases"][0][field] = value
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize(
    "value",
    [float("inf"), float("-inf"), float("nan"), True, "0.001", -1],
    ids=["inf", "negative-inf", "nan", "bool", "string", "negative"],
)
def test_invalid_tolerance_proposals_never_become_accepted_thresholds(raw, value):
    """Tolerance metadata is finite/nonnegative/non-coercing and remains proposed."""
    raw["cases"][0]["proposed_absolute_tolerance_seconds"] = value
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize(
    "value",
    [
        "2017-07-14T19:46:00",
        "2016-12-31T23:59:60Z",
        "2017-02-30T00:00:00Z",
        "2017-07-14T19:46:00+01:60",
        "2017-07-14T19:46:00.1234567Z",
        "0001-01-01T00:00:00+01:00",
    ],
    ids=["naive", "leap-second", "bad-day", "offset-minutes", "precision", "utc-underflow"],
)
def test_unrepresentable_or_ambiguous_inputs_have_controlled_errors(raw, value):
    """No timestamp is silently rounded, normalized from invalid offsets or fabricated."""
    raw["cases"][0]["input_utc"] = [value]
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize("index", [2, 4, 5, 6])
def test_properties_and_controls_cannot_carry_absolute_et_expectations(raw, index):
    """A generated/property number must not masquerade as independent absolute truth."""
    raw["cases"][index]["published_expected_et_seconds"] = -123.25
    raw["cases"][index]["published_decimal_places"] = 2
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize(
    "field",
    [
        "source_url",
        "source_location",
        "source_inspected_on",
        "published_decimal_places",
        "tolerance_proposal_rationale",
    ],
)
def test_incomplete_source_and_tolerance_metadata_cannot_look_complete(raw, field):
    """An expected number or partial tolerance proposal needs its supporting metadata."""
    raw["cases"][0][field] = None
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


def test_model_copy_and_construct_cannot_bypass_evidence_validation(catalog):
    """Revalidate caller-created typed objects before hashing or assessing them."""
    invalid_cases = [
        ReferenceCase.model_construct(),
        catalog.cases[0].model_copy(update={"observed_et_seconds": 123.25}),
        catalog.cases[0].model_copy(update={"input_utc": ("private-invalid-time",)}),
    ]
    for case in invalid_cases:
        report = assess_reference_case(case)
        assert report.assessment_status == "failed"
        assert report.failure_codes == ("reference_case_invalid",)
        assert_no_science(report)
        assert "private-invalid-time" not in report.model_dump_json()
    context = context_declaration(complete=True).model_copy(
        update={"verification_status": "verified"}
    )
    report = assess_reference_case(catalog.cases[0], context=context)
    assert report.failure_codes == ("runtime_context_invalid",)
    assert_no_science(report)


def test_report_fingerprints_models_instead_of_claiming_original_file_identity(catalog):
    """Digest labels distinguish normalized declaration JSON from scientific bytes."""
    case = catalog.cases[0]
    report = assess_reference_case(case)
    assert report.case_model_sha256 == hashlib.sha256(case.model_dump_json().encode()).hexdigest()
    changed = case.model_copy(update={"case_revision": "preparation-v2"})
    assert assess_reference_case(changed).case_model_sha256 != report.case_model_sha256
    assert_no_science(assess_reference_case(changed))


def test_no_filesystem_spice_or_worker_call_occurs(catalog, monkeypatch):
    """Preparation is pure, including with complete runtime-context declarations."""

    def forbidden(*args, **kwargs):
        """Fail immediately on operational access."""
        raise AssertionError("operational call forbidden")

    context = context_declaration(complete=True)
    monkeypatch.setattr(manifests, "read_local", forbidden)
    monkeypatch.setattr(manifests, "verify_local_identity", forbidden)
    monkeypatch.setattr(runtime.WorkerClient, "start", forbidden)
    monkeypatch.setattr(runtime._UnavailableBackend, "identity", forbidden)
    monkeypatch.setattr(runtime._UnavailableBackend, "load", forbidden)
    monkeypatch.setattr(runtime._UnavailableBackend, "convert", forbidden)
    with patch("builtins.open", forbidden), patch("os.open", forbidden):
        for case in catalog.cases:
            assert_no_science(assess_reference_case(case, context=context))


@pytest.mark.parametrize(
    "update",
    [
        {"assessment_status": "passed"},
        {"assessment_status": "failed"},
        {"observed_et_seconds": 1.0},
        {"residual_seconds": 0.0},
        {"execution_provenance": {}},
        {"actual_repetitions": False},
        {"actual_repetitions": 1},
        {"scientific_execution_status": "executed"},
        {"scientific_acceptance_status": "verified"},
        {"evidence_kind": "negative_control"},
        {"case_model_sha256": None},
        {"case_id": None},
        {"normalized_utc_inputs": ("private-time",)},
        {"blockers": ()},
        {"context_model_sha256": "0" * 64},
        {"failure_codes": ("reference_case_invalid",)},
    ],
    ids=[
        "pass",
        "false-failure",
        "observation",
        "residual",
        "provenance",
        "bool-count",
        "count",
        "execution",
        "acceptance",
        "category",
        "hash",
        "case-id",
        "utc",
        "gates",
        "context",
        "failure",
    ],
)
def test_assessments_reject_forged_execution_and_contradictory_states(catalog, update):
    """Metadata reporting must not silently acquire a scientific success state."""
    report = assess_reference_case(catalog.cases[0])
    with pytest.raises(ValidationError):
        ReferenceAssessment.model_validate(report.model_dump() | update)


def test_nested_context_copy_is_revalidated_without_raw_private_details(catalog):
    """Nested model construction cannot inject an unverified runtime identity."""
    declaration = context_declaration(complete=True)
    runtime_requirement = declaration.runtime.model_copy(
        update={"binding_version": "private-invalid"}
    )
    report = assess_reference_case(
        catalog.cases[0], context=declaration.model_copy(update={"runtime": runtime_requirement})
    )
    assert report.failure_codes == ("runtime_context_invalid",)
    assert "private-invalid" not in report.model_dump_json()
    assert_no_science(report)


def test_serializer_warnings_cannot_disclose_malformed_private_values(catalog):
    """Invalid copied models fail quietly before a serializer can publish values."""
    case = catalog.cases[0].model_copy(update={"observed_et_seconds": "private-observation"})
    declaration = context_declaration(complete=True).model_copy(
        update={"manifest": "private-runtime-context"}
    )
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        report = assess_reference_case(case, context=declaration)
    assert not captured
    assert report.failure_codes == ("reference_case_invalid", "runtime_context_invalid")
    assert "private" not in report.model_dump_json()
    assert_no_science(report)


def test_preparation_requires_no_posix_primitives(catalog, monkeypatch):
    """Windows can assess reference plans without operational filesystem support."""
    monkeypatch.setattr(manifests, "os", SimpleNamespace(name="nt"))
    for case in catalog.cases:
        report = assess_reference_case(case)
        assert report.assessment_status == "blocked"
        assert_no_science(report)


@pytest.mark.parametrize("index", [2, 3, 4, 5, 6])
def test_case_specific_input_and_control_shapes_are_checked(raw, index):
    """A classified case cannot silently lose the inputs/scenarios it promises."""
    if index in {2, 3}:
        raw["cases"][index]["input_utc"][1] = "2017-07-14T19:46:01Z"
    elif index in {4, 5}:
        raw["cases"][index]["input_utc"] = ["2017-07-14T19:46:00Z"] * 2
    else:
        raw["cases"][index]["negative_scenarios"] = []
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


@pytest.mark.parametrize("count", [True, 1.0, 0, -1, 9, 11, 101])
def test_r6_repetition_count_is_strict_and_fixed_by_the_reviewed_plan(raw, count):
    """R6 cannot silently reduce, expand or coerce its ten-session plan."""
    raw["cases"][5]["planned_repetitions"] = count
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


def test_persisted_r6_assessment_cannot_rewrite_the_reviewed_repeat_count(catalog):
    """A copied assessment cannot report a complete-looking shorter R6 plan."""
    report = assess_reference_case(catalog.cases[5])
    with pytest.raises(ValidationError, match="exactly ten"):
        ReferenceAssessment.model_validate(report.model_dump() | {"planned_repetitions": 9})


def test_unknown_rfc3339_offset_is_not_silently_treated_as_verified_utc(raw):
    """RFC3339 -00:00 is ambiguous metadata and must not be normalized as known UTC."""
    raw["cases"][0]["input_utc"] = ["2017-07-14T19:46:00-00:00"]
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


def test_prej2000_case_cannot_be_replaced_by_a_modern_timestamp(raw):
    """Keep the promised pre-J2000 coverage distinct from the modern reference."""
    raw["cases"][1]["input_utc"] = ["2017-07-14T19:46:00Z"]
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


def test_r7_cannot_silently_drop_a_required_negative_control(raw):
    """A complete catalog includes all six proposed negative scenarios."""
    raw["cases"][6]["negative_scenarios"].pop()
    with pytest.raises(runtime.KernelTimeError):
        parse_reference_catalog(json.dumps(raw).encode())


def test_report_cannot_claim_r1_with_two_normalized_inputs(catalog):
    """Persisted assessment input shape must still match its case classification."""
    report = assess_reference_case(catalog.cases[0])
    with pytest.raises(ValidationError):
        ReferenceAssessment.model_validate(
            report.model_dump() | {"normalized_utc_inputs": report.normalized_utc_inputs * 2}
        )


def test_offset_equivalence_catalog_case_cannot_drift_from_its_r1_target(raw):
    """Two equivalent timestamps are insufficient if they no longer test R1."""
    raw["cases"][2]["input_utc"] = ["2017-07-14T19:46:01Z", "2017-07-15T01:16:01+05:30"]
    with pytest.raises(runtime.KernelTimeError, match="^invalid_input$"):
        parse_reference_catalog(json.dumps(raw).encode())


def test_negative_controls_cannot_be_assigned_a_metamorphic_property(raw):
    """R7 remains a negative-control plan rather than a disguised property check."""
    raw["cases"][6]["expected_relationship"] = "unexpected property"
    with pytest.raises(runtime.KernelTimeError, match="^invalid_input$"):
        parse_reference_catalog(json.dumps(raw).encode())


def test_a_case_cannot_be_both_missing_and_invalid():
    """Absent input and rejected supplied input are distinct metadata outcomes."""
    report = assess_reference_case()
    fields = report.model_dump() | {
        "assessment_status": "failed",
        "failure_codes": ("reference_case_invalid",),
        "blockers": tuple(sorted(set(report.blockers) | {"reference_case_invalid"})),
    }
    with pytest.raises(ValidationError, match="contradictory case state"):
        ReferenceAssessment.model_validate(fields)


@pytest.mark.parametrize(
    "blocker", ["independent_reference_missing", "property_definition_missing"]
)
def test_r7_reports_cannot_claim_missing_absolute_or_property_evidence(catalog, blocker):
    """Assessment requirements must remain scoped to the declared case category."""
    report = assess_reference_case(catalog.cases[6])
    with pytest.raises(ValidationError):
        ReferenceAssessment.model_validate(
            report.model_dump() | {"blockers": tuple(sorted(set(report.blockers) | {blocker}))}
        )


@pytest.mark.parametrize(
    "value",
    ["0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59.999999-01:00"],
    ids=["utc-underflow", "utc-overflow"],
)
@pytest.mark.parametrize(
    "entry", ["case-constructor", "case-model", "assessment-model", "assessment-json"]
)
def test_direct_model_boundaries_report_unrepresentable_utc_as_validation_error(
    catalog, value, entry
):
    """Direct callers must not depend on the catalog parser to contain overflow."""
    if entry.startswith("case"):
        fields = catalog.cases[0].model_dump() | {"input_utc": (value,)}
    else:
        fields = assess_reference_case(catalog.cases[0]).model_dump() | {
            "normalized_utc_inputs": (value,)
        }
    with pytest.raises(ValidationError, match="representable UTC instant required"):
        if entry == "case-constructor":
            ReferenceCase(**fields)
        elif entry == "case-model":
            ReferenceCase.model_validate(fields)
        elif entry == "assessment-model":
            ReferenceAssessment.model_validate(fields)
        else:
            ReferenceAssessment.model_validate_json(json.dumps(fields))


@pytest.mark.parametrize(
    "value,expected",
    [
        ("0001-01-01T01:00:00+01:00", "0001-01-01T00:00:00.000000Z"),
        ("9999-12-31T22:59:59.999999-01:00", "9999-12-31T23:59:59.999999Z"),
    ],
    ids=["utc-minimum", "utc-maximum"],
)
def test_representable_boundary_instants_are_preserved(catalog, value, expected):
    """Overflow containment must not reject the adjacent valid datetime limits."""
    case = ReferenceCase.model_validate(catalog.cases[0].model_dump() | {"input_utc": (value,)})
    report = assess_reference_case(case)
    assert report.normalized_utc_inputs == (expected,)
    assert report.assessment_status == "blocked"
    assert_no_science(report)
