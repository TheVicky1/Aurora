"""Metadata-only #19 fixtures: no files, kernels, custody or real approvals."""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta, tzinfo
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from simulator.ephemeris import manifests, runtime
from simulator.ephemeris.manifests import MAX_RECORD_BYTES, TrustedApprovalConfiguration
from simulator.ephemeris.preparation import (
    CustodyDeclaration,
    PreparationConfiguration,
    PreparationReport,
    assess_preparation,
)


def encoded(value):
    """Serialize fixture declarations, not payloads or actual evidence."""
    return json.dumps(value).encode()


@pytest.fixture
def context():
    """Build independently mutable fictitious metadata without filesystem calls."""
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    runtime_context = {
        "binding": "spiceypy",
        "binding_version": "8.3.0",
        "toolkit_version": "SOFTWARE_FIXTURE_ONLY",
    }
    kernel = {
        "kernel_id": "fixture-lsk",
        "kernel_version": "fixture-v1",
        "role": "LSK",
        "relative_path": "fixture.tls",
        "sha256": hashlib.sha256(b"NO KERNEL EXISTS").hexdigest(),
        "load_order": 0,
        "source_url": "https://example.invalid/no-kernel",
        "custody_reference": "fixture-custody",
        "approval_reference": "fixture-approval",
    }
    manifest = {
        "schema_version": 1,
        "manifest_id": "fixture-manifest",
        "manifest_version": "fixture-v1",
        "intended_use": "utc_to_et",
        "runtime": runtime_context,
        "kernels": [kernel],
    }
    manifest_identity = {
        "manifest_id": manifest["manifest_id"],
        "manifest_version": manifest["manifest_version"],
        "sha256": hashlib.sha256(encoded(manifest)).hexdigest(),
    }
    kernel_identity = {
        key: kernel[key]
        for key in (
            "kernel_id",
            "kernel_version",
            "role",
            "sha256",
            "source_url",
            "custody_reference",
        )
    }
    approval = {
        "schema_version": 1,
        "record_id": "fixture-approval",
        "authority": {"provider": "github", "login": "TheVicky1", "account_id": 224829651},
        "approval_source": "https://example.invalid/no-approval",
        "approved_at_utc": "2026-01-01T10:00:00Z",
        "valid_from_utc": "2026-01-01T11:00:00Z",
        "valid_until_utc": "2026-01-01T13:00:00Z",
        "status": "approved",
        "revoked_at_utc": None,
        "revocation_reference": None,
        "manifest": manifest_identity,
        "kernel": kernel_identity,
        "intended_use": "utc_to_et",
        "runtime": runtime_context,
    }
    custody = {
        "schema_version": 1,
        "record_id": "fixture-custody",
        "manifest": manifest_identity,
        "kernel": kernel_identity,
        "runtime": runtime_context,
        "intended_use": "utc_to_et",
        "approval_record_id": "fixture-approval",
        "custodian": "fixture-custodian",
        "independent_verifier": "fixture-verifier",
        "lawful_copy_reference": "fixture-no-actual-copy",
        "custody_chain_reference": "fixture-no-transfer",
        "verification_reference": "fixture-not-independent-evidence",
        "private_storage_reference": "fixture-no-storage",
    }
    configuration = {
        "schema_version": 1,
        "configuration_id": "fixture-configuration",
        "manifest_path": "/private/operator/manifest.json",
        "kernel_root": "/private/operator/kernels",
        "custody": custody,
    }
    return {
        "now": now,
        "configuration": copy.deepcopy(configuration),
        "manifest": copy.deepcopy(manifest),
        "approval": copy.deepcopy(approval),
    }


def arguments(context):
    """Pin exactly the fixture approval bytes; do not infer trust from a manifest."""
    approval_bytes = encoded(context["approval"])
    return {
        "now": context["now"],
        "configuration_bytes": encoded(context["configuration"]),
        "manifest_bytes": encoded(context["manifest"]),
        "approval_bytes": approval_bytes,
        "trusted_approval": TrustedApprovalConfiguration(
            record_path="/private/operator/approval.json",
            record_sha256=hashlib.sha256(approval_bytes).hexdigest(),
            authority_login="TheVicky1",
            authority_account_id=224829651,
            evidence_verified_at_utc=context["now"] - timedelta(minutes=30),
            trust_valid_until_utc=context["now"] + timedelta(minutes=30),
        ),
    }


def assert_unavailable(report):
    """Every report, including fully matched metadata, retains all scientific gates."""
    assert report.operation_status == "unavailable"
    assert report.kernel_identity_status == "not_inspected"
    assert report.runtime_identity_status == "not_queried"
    assert report.scientific_validation_status == "not_performed"
    assert "operational_review_required" in report.blockers
    assert report.blockers == tuple(sorted(set(report.blockers)))


def governance(context, *, status="pending", permissions=None, lifecycle=None):
    """Build synthetic governance metadata only; it never describes real custody."""
    kernel = context["manifest"]["kernels"][0]
    evidence = {
        "schema_version": 1,
        "custody_reference": "fixture-custody",
        "status": status,
        "custodian": None,
        "independent_verifier": None,
        "acquisition_source_url": None,
        "supplied_at_utc": None,
        "byte_size": None,
        "custodian_sha256": None,
        "custody_chain_reference": None,
        "restricted_evidence_channel_reference": None,
        "independently_verified_at_utc": None,
        "independent_verifier_sha256": None,
        "verification_reference": None,
    }
    if status in {"supplied", "independently_verified"}:
        evidence.update(
            custodian="fixture-custodian",
            independent_verifier="fixture-verifier",
            acquisition_source_url=kernel["source_url"],
            supplied_at_utc="2026-01-01T11:00:00Z",
            byte_size=47,
            custodian_sha256=kernel["sha256"],
            custody_chain_reference="fixture-no-transfer",
            restricted_evidence_channel_reference="fixture-channel",
        )
    if status == "independently_verified":
        evidence.update(
            independently_verified_at_utc="2026-01-01T11:30:00Z",
            independent_verifier_sha256=kernel["sha256"],
            verification_reference="fixture-not-independent-evidence",
        )
    operations = {
        "schema_version": 1,
        "authority_reference": None,
        "acquisition_or_supply": "deferred",
        "private_storage": "deferred",
        "integrity_inspection": "deferred",
        "ephemeral_snapshot": "deferred",
        "native_loading": "deferred",
        "scientific_execution": "deferred",
    }
    if permissions:
        operations.update(permissions)
    accountability = {
        "schema_version": 1,
        "revocation_owner": None,
        "revocation_responsibility_reference": None,
        "crash_residue_owner": None,
        "crash_residue_inspection_reference": None,
        "cleanup_owner": None,
        "cleanup_responsibility_reference": None,
    }
    if lifecycle:
        accountability.update(lifecycle)
    return {
        "schema_version": 1,
        "custody_evidence": evidence,
        "operation_permissions": operations,
        "lifecycle": accountability,
    }


def test_matched_declarations_never_authorize_or_verify_operation(context):
    """A syntactically complete plan is not approved custody or kernel identity."""
    report = assess_preparation(**arguments(context))
    assert_unavailable(report)
    assert report.matched_records.manifest.manifest_id == "fixture-manifest"
    assert report.custody_declaration_matched is True
    assert report.platform_supported == manifests.secure_platform_supported()
    assert report == assess_preparation(**arguments(context))
    assert PreparationReport.model_validate_json(report.model_dump_json()) == report


def test_completely_missing_preparation_reports_every_missing_input(context):
    """Explicit absence cannot become a valid or operationally ready plan."""
    report = assess_preparation(now=context["now"])
    assert_unavailable(report)
    assert {"configuration_missing", "manifest_missing", "approval_missing"} <= set(report.blockers)
    assert report.matched_records is None
    assert report.custody_declaration_matched is False


@pytest.mark.parametrize(
    "status,expectation",
    [
        ("pending", "pending"),
        ("supplied", "supplied"),
        ("independently_verified", "independently_verified"),
    ],
)
def test_governance_evidence_stages_are_auditable_but_never_operational(
    context, status, expectation
):
    """Pending or complete synthetic declarations retain the unavailable boundary."""
    context["configuration"]["governance"] = governance(context, status=status)
    if status != "independently_verified":
        context["configuration"]["custody"] = None
    report = assess_preparation(**arguments(context))
    assert report.governance_status == expectation
    assert_unavailable(report)


def test_pending_governance_represents_selected_roles_or_partial_evidence(context):
    """K-C can retain no roles, selected roles, or incomplete supplied facts honestly."""
    value = governance(context)
    evidence = value["custody_evidence"]
    evidence.update(custodian="fixture-custodian", independent_verifier="fixture-verifier")
    context["configuration"]["custody"] = None
    context["configuration"]["governance"] = value
    assert assess_preparation(**arguments(context)).governance_status == "pending"
    evidence["custodian_sha256"] = context["manifest"]["kernels"][0]["sha256"]
    assert assess_preparation(**arguments(context)).governance_status == "pending"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value["custody_evidence"].update(
            custodian="fixture-verifier", independent_verifier="fixture-verifier"
        ),
        lambda value: value["custody_evidence"].update(
            independently_verified_at_utc="2026-01-01T11:30:00Z",
            independent_verifier_sha256=None,
        ),
        lambda value: value["custody_evidence"].update(
            status="independently_verified",
            independently_verified_at_utc="2026-01-01T11:30:00Z",
            independent_verifier_sha256="0" * 64,
            verification_reference="fixture-verification",
        ),
    ],
    ids=["same-roles", "incomplete-verification", "digest-mismatch"],
)
def test_invalid_event_evidence_is_not_relabelled_as_pending(context, mutate):
    """Contradictory role or digest claims are invalid rather than silently deferred."""
    value = governance(context, status="independently_verified")
    mutate(value)
    context["configuration"]["custody"] = None
    context["configuration"]["governance"] = value
    report = assess_preparation(**arguments(context))
    assert "configuration_invalid" in report.blockers
    assert report.governance_status == "not_declared"


@pytest.mark.parametrize(
    "field,value",
    [
        ("acquisition_source_url", "http://example.invalid/not-secure"),
        ("byte_size", 0),
        ("byte_size", 1.0),
        ("restricted_evidence_channel_reference", "/private/channel"),
    ],
    ids=["non-https-source", "zero-byte-size", "float-byte-size", "private-channel-path"],
)
def test_event_evidence_rejects_invalid_future_facts(context, field, value):
    """A pending state preserves absence, never malformed evidence or a private path."""
    declaration = governance(context, status="supplied")
    declaration["custody_evidence"][field] = value
    context["configuration"]["custody"] = None
    context["configuration"]["governance"] = declaration
    report = assess_preparation(**arguments(context))
    assert "configuration_invalid" in report.blockers


def test_permitted_operations_need_an_explicit_authority_reference(context):
    """A completed custody claim cannot make an operation permission implicit."""
    declaration = governance(
        context,
        status="independently_verified",
        permissions={"native_loading": "permitted"},
    )
    context["configuration"]["governance"] = declaration
    report = assess_preparation(**arguments(context))
    assert "configuration_invalid" in report.blockers


def test_accountability_owner_and_reference_are_indivisible(context):
    """A named cleanup owner without an opaque procedure reference is invalid."""
    declaration = governance(
        context,
        lifecycle={"cleanup_owner": "fixture-cleanup"},
    )
    context["configuration"]["custody"] = None
    context["configuration"]["governance"] = declaration
    report = assess_preparation(**arguments(context))
    assert "configuration_invalid" in report.blockers


def test_one_declared_permission_cannot_imply_other_operations_or_enable_runtime(context):
    """A permission is individual and needs verified evidence, a binding and authority."""
    value = governance(
        context,
        status="independently_verified",
        permissions={
            "authority_reference": "fixture-permission",
            "integrity_inspection": "permitted",
        },
    )
    context["configuration"]["governance"] = value
    report = assess_preparation(**arguments(context))
    assert_unavailable(report)
    assert value["operation_permissions"]["native_loading"] == "deferred"
    assert value["operation_permissions"]["scientific_execution"] == "deferred"


def test_permitted_operation_needs_verified_evidence_and_lifecycle_accountability(context):
    """No permission declaration bypasses evidence or snapshot/load cleanup ownership."""
    value = governance(
        context,
        permissions={"authority_reference": "fixture-permission", "native_loading": "permitted"},
    )
    context["configuration"]["custody"] = None
    context["configuration"]["governance"] = value
    report = assess_preparation(**arguments(context))
    assert "configuration_invalid" in report.blockers

    value = governance(
        context,
        status="independently_verified",
        permissions={
            "authority_reference": "fixture-permission",
            "ephemeral_snapshot": "permitted",
        },
    )
    context["configuration"]["governance"] = value
    report = assess_preparation(**arguments(context))
    assert "configuration_invalid" in report.blockers


@pytest.mark.parametrize(
    "field,code",
    [
        ("configuration_bytes", "configuration_missing"),
        ("manifest_bytes", "manifest_missing"),
        ("approval_bytes", "approval_missing"),
        ("trusted_approval", "approval_missing"),
    ],
)
def test_individual_missing_inputs_remain_unavailable(context, field, code):
    """One complete input cannot substitute for a missing independent prerequisite."""
    values = arguments(context)
    values[field] = None
    report = assess_preparation(**values)
    assert_unavailable(report)
    assert code in report.blockers


@pytest.mark.parametrize("field", ["configuration_bytes", "manifest_bytes", "approval_bytes"])
@pytest.mark.parametrize(
    "value",
    ["private-not-bytes", bytearray(b"{}"), b"", b"[", b" " * (MAX_RECORD_BYTES + 1)],
    ids=["string", "bytearray", "empty", "malformed", "oversized"],
)
def test_invalid_record_inputs_have_bounded_sanitized_diagnostics(context, field, value):
    """Malformed/oversized values produce stable blockers, never exception text."""
    values = arguments(context)
    values[field] = value
    report = assess_preparation(**values)
    assert_unavailable(report)
    expected = (
        "configuration_invalid"
        if field == "configuration_bytes"
        else ("manifest_invalid" if field == "manifest_bytes" else "approval_invalid")
    )
    # Approval integrity is checked before parsing; replaced bytes cannot pass a pin.
    assert expected in report.blockers or "integrity_mismatch" in report.blockers
    assert "private-not-bytes" not in report.model_dump_json()


@pytest.mark.parametrize("field", ["manifest_path", "kernel_root"])
@pytest.mark.parametrize(
    "path", ["relative/path", "/private/../escape", "/a//b", "C:\\private", "/a\x00b", "/"]
)
def test_path_declarations_reject_unsafe_lexical_forms_without_access(context, field, path):
    """Configuration never normalizes traversal into an apparently safe path."""
    context["configuration"][field] = path
    report = assess_preparation(**arguments(context))
    assert_unavailable(report)
    assert "configuration_invalid" in report.blockers


@pytest.mark.parametrize("version", [0, 2, True, 1.0, "1"])
def test_configuration_version_is_strict_and_explicit(context, version):
    """Only integer v1 is supported; no implicit bool/float/string coercion."""
    context["configuration"]["schema_version"] = version
    report = assess_preparation(**arguments(context))
    assert (
        "configuration_schema_unsupported" if type(version) is int else "configuration_invalid"
    ) in (report.blockers)


@pytest.mark.parametrize(
    "field,value",
    [
        ("custodian", "fixture-verifier"),
        ("custodian", "FIXTURE-VERIFIER"),
        ("lawful_copy_reference", "  "),
        ("verification_reference", "private\nvalue"),
        ("custody_chain_reference", "bad\x7fvalue"),
        ("private_storage_reference", "/private/path"),
        ("unreviewed_permission", True),
        ("intended_use", "ephemeris"),
    ],
)
def test_invalid_custody_declarations_do_not_become_trust(context, field, value):
    """Reject incomplete/contradictory declarations and unapproved enabling fields."""
    context["configuration"]["custody"][field] = value
    report = assess_preparation(**arguments(context))
    assert_unavailable(report)
    assert "configuration_invalid" in report.blockers
    assert report.custody_declaration_matched is False


@pytest.mark.parametrize(
    "path,value",
    [
        (("record_id",), "other-custody"),
        (("approval_record_id",), "other-approval"),
        (("manifest", "manifest_id"), "other-manifest"),
        (("manifest", "manifest_version"), "other-version"),
        (("manifest", "sha256"), "0" * 64),
        (("kernel", "kernel_id"), "other-kernel"),
        (("kernel", "kernel_version"), "other-version"),
        (("kernel", "sha256"), "0" * 64),
        (("kernel", "source_url"), "https://example.invalid/other"),
        (("kernel", "custody_reference"), "other-custody"),
        (("runtime", "toolkit_version"), "other-toolkit"),
    ],
    ids=[
        "custody-id",
        "approval-id",
        "manifest-id",
        "manifest-version",
        "manifest-hash",
        "kernel-id",
        "kernel-version",
        "kernel-hash",
        "source",
        "custody-ref",
        "runtime",
    ],
)
def test_every_custody_identity_binding_is_checked(context, path, value):
    """Changing one declared identity cannot retain a matched custody declaration."""
    target = context["configuration"]["custody"]
    for component in path[:-1]:
        target = target[component]
    target[path[-1]] = value
    report = assess_preparation(**arguments(context))
    assert_unavailable(report)
    assert report.matched_records is not None
    assert report.custody_declaration_matched is False
    assert "custody_declaration_mismatch" in report.blockers


def test_missing_custody_is_explicit_even_when_approval_bytes_match(context):
    """An approval record is not a substitute for independently reviewed custody."""
    context["configuration"]["custody"] = None
    report = assess_preparation(**arguments(context))
    assert_unavailable(report)
    assert report.matched_records is not None
    assert "custody_declaration_missing" in report.blockers


@pytest.mark.parametrize("delta", [-1801, 1800, 3600])
def test_expired_or_future_operator_trust_is_not_matched(context, delta):
    """Trust uses the supplied assessment time and retains half-open validity."""
    values = arguments(context)
    values["now"] += timedelta(seconds=delta)
    report = assess_preparation(**values)
    assert_unavailable(report)
    assert "approval_expired" in report.blockers
    assert report.matched_records is None


@pytest.mark.parametrize("mode", ["expired", "revoked", "wrong-authority", "wrong-runtime"])
def test_independently_pinned_but_invalid_approval_is_still_rejected(context, mode):
    """A matching approval digest cannot bypass validity, authority or binding checks."""
    approval = context["approval"]
    if mode == "expired":
        approval["valid_until_utc"] = "2026-01-01T12:00:00Z"
    elif mode == "revoked":
        approval.update(
            status="revoked",
            revoked_at_utc="2026-01-01T11:30:00Z",
            revocation_reference="fixture-revoked",
        )
    elif mode == "wrong-authority":
        approval["authority"]["account_id"] = 1
    else:
        approval["runtime"]["toolkit_version"] = "other-toolkit"
    report = assess_preparation(**arguments(context))
    assert_unavailable(report)
    expected = {"expired": "approval_expired", "revoked": "approval_revoked"}.get(
        mode, "approval_invalid"
    )
    assert expected in report.blockers
    assert report.matched_records is None


def test_replaced_manifest_or_approval_bytes_cannot_match(context):
    """Hash matching is over original bytes rather than equivalent JSON objects."""
    for name in ("manifest_bytes", "approval_bytes"):
        values = arguments(context)
        values[name] += b" "
        report = assess_preparation(**values)
        assert "integrity_mismatch" in report.blockers
        assert report.matched_records is None


@pytest.mark.parametrize("override", ["missing", "long-freshness", "authority", "invalid-path"])
def test_unvalidated_trust_objects_cannot_bypass_existing_contract(context, override):
    """Revalidate model_copy/model_construct values before matching record bytes."""
    values = arguments(context)
    trusted = values["trusted_approval"]
    if override == "missing":
        values["trusted_approval"] = TrustedApprovalConfiguration.model_construct()
    elif override == "long-freshness":
        values["trusted_approval"] = trusted.model_copy(
            update={"trust_valid_until_utc": context["now"] + timedelta(days=2)}
        )
    elif override == "authority":
        values["trusted_approval"] = trusted.model_copy(update={"authority_account_id": True})
    else:
        values["trusted_approval"] = trusted.model_copy(update={"record_path": "../private"})
    report = assess_preparation(**values)
    assert_unavailable(report)
    assert "approval_invalid" in report.blockers
    assert report.matched_records is None


def test_report_contains_no_private_paths_or_custody_contents(context):
    """Reports export only bounded declaration identities and stable diagnostics."""
    report = assess_preparation(**arguments(context))
    serialized = report.model_dump_json()
    for secret in (
        "/private/operator",
        "fixture-no-actual-copy",
        "fixture-no-storage",
        "fixture-custodian",
        "fixture-not-independent-evidence",
    ):
        assert secret not in serialized
    with pytest.raises(ValidationError):
        report.operation_status = "ready"
    with pytest.raises(ValidationError):
        report.matched_records.runtime_requirement.toolkit_version = "changed"


def test_no_filesystem_native_runtime_or_worker_call_is_made(context, monkeypatch):
    """Metadata validation must not become an operational adapter by accident."""
    values = arguments(context)

    def forbidden(*args, **kwargs):
        """Fail the test on any attempted operational access."""
        raise AssertionError("operational call forbidden")

    monkeypatch.setattr(manifests, "read_local", forbidden)
    monkeypatch.setattr(manifests, "verify_local_identity", forbidden)
    monkeypatch.setattr(runtime, "worker_main", forbidden)
    monkeypatch.setattr(runtime.WorkerClient, "start", forbidden)
    monkeypatch.setattr(runtime._UnavailableBackend, "identity", forbidden)
    monkeypatch.setattr(runtime._UnavailableBackend, "load", forbidden)
    monkeypatch.setattr(runtime._UnavailableBackend, "convert", forbidden)
    with patch("builtins.open", forbidden), patch("os.open", forbidden):
        report = assess_preparation(**values)
    assert_unavailable(report)
    assert report.custody_declaration_matched is True


def test_metadata_assessment_remains_portable_without_posix_primitives(context, monkeypatch):
    """Windows can validate declarations while operation is explicitly unavailable."""
    values = arguments(context)
    monkeypatch.setattr(manifests, "os", SimpleNamespace(name="nt"))
    report = assess_preparation(**values)
    assert_unavailable(report)
    assert report.platform_supported is False
    assert report.custody_declaration_matched is True
    assert report.blockers == ("operational_review_required", "runtime_unavailable")


@pytest.mark.parametrize(
    "value", [None, "2026-01-01", "2026-01-01T12:00:00Z", datetime(2026, 1, 1), True]
)
def test_invalid_assessment_time_has_only_a_controlled_error(value):
    """A missing/naive assessment clock cannot establish record freshness."""
    with pytest.raises(runtime.KernelTimeError) as caught:
        assess_preparation(now=value)
    assert str(caught.value) == "invalid_input"


def test_broken_timezone_does_not_escape_as_a_private_exception():
    """Caller timezone failures do not leak messages or establish validity."""

    class BrokenTimezone(tzinfo):
        def utcoffset(self, value):
            """Model an invalid caller implementation."""
            raise RuntimeError("private-timezone-details")

    with pytest.raises(runtime.KernelTimeError) as caught:
        assess_preparation(now=datetime(2026, 1, 1, tzinfo=BrokenTimezone()))
    assert str(caught.value) == "invalid_input"
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("field", ["evidence_verified_at_utc", "trust_valid_until_utc"])
def test_broken_trust_timezone_cannot_leak_a_raw_exception(context, field):
    """Malformed copied trust objects cannot leak exceptions during revalidation."""

    class BrokenTimezone(tzinfo):
        def utcoffset(self, value):
            """Raise private caller text from trust timestamp validation."""
            raise RuntimeError("private-trust-timezone-details")

    values = arguments(context)
    values["trusted_approval"] = values["trusted_approval"].model_copy(
        update={field: datetime(2026, 1, 1, tzinfo=BrokenTimezone())}
    )
    report = assess_preparation(**values)
    assert "approval_invalid" in report.blockers
    assert report.matched_records is None
    assert "private-trust-timezone-details" not in report.model_dump_json()
    assert_unavailable(report)


def test_configuration_and_record_schema_failures_remain_distinct(context):
    """One unsupported input must not mask which other declarations matched."""
    context["configuration"]["schema_version"] = 2
    report = assess_preparation(**arguments(context))
    assert report.matched_records is not None
    assert report.configuration_sha256 is None
    assert "configuration_schema_unsupported" in report.blockers
    assert "schema_unsupported" not in report.blockers
    context["manifest"]["schema_version"] = 2
    report = assess_preparation(**arguments(context))
    assert report.matched_records is None
    assert {"configuration_schema_unsupported", "schema_unsupported"} <= set(report.blockers)


def test_preparation_records_reject_permission_flags_and_unknown_fields(context):
    """No declarative flag may enable actual kernel use or replace approval policy."""
    for field in ("enabled", "load_kernels", "scientific_execution_authorized", "authority"):
        config = copy.deepcopy(context["configuration"])
        config[field] = True
        with pytest.raises(ValidationError):
            PreparationConfiguration.model_validate(config)
    with pytest.raises(ValidationError):
        CustodyDeclaration.model_validate(context["configuration"]["custody"] | {"verified": True})


@pytest.mark.parametrize(
    "data",
    [
        b'{"schema_version":1,"schema_version":1}',
        b'{"x":NaN}',
        b'{"x":1e999}',
        b"\xff",
        b"{} trailing",
        b'{"x":' + b"[" * 1500,
    ],
    ids=["duplicate", "nan", "overflow", "utf8", "trailing", "deep"],
)
def test_configuration_parser_never_accepts_ambiguous_or_nonfinite_json(context, data):
    """Configuration uses the same bounded strict JSON rules as accepted records."""
    values = arguments(context)
    values["configuration_bytes"] = data
    report = assess_preparation(**values)
    assert "configuration_invalid" in report.blockers
    assert report.configuration_sha256 is None


@pytest.mark.parametrize("record", ["manifest", "approval"])
@pytest.mark.parametrize("version", [2, True, "1"])
def test_record_schema_errors_remain_controlled_by_the_preparation_boundary(
    context, record, version
):
    """Re-pinned but unsupported/malformed records never yield a matched identity."""
    context[record]["schema_version"] = version
    report = assess_preparation(**arguments(context))
    expected = (
        "schema_unsupported"
        if type(version) is int
        else ("manifest_invalid" if record == "manifest" else "approval_invalid")
    )
    assert expected in report.blockers
    assert report.matched_records is None
    assert_unavailable(report)


def test_configuration_digest_tracks_exact_bytes_without_private_content(context):
    """Audit identity changes even for whitespace-equivalent configuration JSON."""
    values = arguments(context)
    first = assess_preparation(**values)
    assert first.configuration_sha256 == hashlib.sha256(values["configuration_bytes"]).hexdigest()
    values["configuration_bytes"] += b" "
    second = assess_preparation(**values)
    assert second.configuration_sha256 != first.configuration_sha256
    assert second.custody_declaration_matched is True
    assert_unavailable(second)


def test_opaque_custody_reference_identity_is_not_restricted_to_a_local_identifier(context):
    """Preserve accepted opaque reference semantics without fetching a URL."""
    reference = "https://example.invalid/custody-record"
    context["manifest"]["kernels"][0]["custody_reference"] = reference
    manifest_digest = hashlib.sha256(encoded(context["manifest"])).hexdigest()
    context["approval"]["manifest"]["sha256"] = manifest_digest
    context["approval"]["kernel"]["custody_reference"] = reference
    context["configuration"]["custody"]["manifest"]["sha256"] = manifest_digest
    context["configuration"]["custody"]["kernel"]["custody_reference"] = reference
    context["configuration"]["custody"]["record_id"] = reference
    report = assess_preparation(**arguments(context))
    assert report.custody_declaration_matched is True
    assert_unavailable(report)


@pytest.mark.parametrize(
    "update",
    [
        {"operation_status": "available"},
        {"kernel_identity_status": "verified"},
        {"runtime_identity_status": "verified"},
        {"scientific_validation_status": "passed"},
        {"blockers": ()},
        {"configuration_sha256": None},
        {"matched_records": None},
        {"custody_declaration_matched": False},
        {
            "custody_declaration_matched": False,
            "blockers": (
                "configuration_invalid",
                "operational_review_required",
                "runtime_unavailable",
            ),
        },
        {"blockers": ("approval_expired", "operational_review_required", "runtime_unavailable")},
        {
            "platform_supported": True,
            "blockers": ("operational_review_required", "runtime_unavailable"),
        },
        {"blockers": ("operational_review_required", "operational_review_required")},
    ],
    ids=[
        "operation",
        "kernel",
        "runtime",
        "scientific",
        "review",
        "config",
        "records",
        "custody-reason",
        "invalid-config-hash",
        "expired-records",
        "platform",
        "duplicates",
    ],
)
def test_report_rejects_ready_claims_and_contradictory_evidence(context, monkeypatch, update):
    """Exported evidence must not contradict a review gate or identity status."""
    monkeypatch.setattr(manifests, "os", SimpleNamespace(name="posix"))
    report = assess_preparation(**arguments(context))
    with pytest.raises(ValidationError):
        PreparationReport.model_validate(report.model_dump() | update)
