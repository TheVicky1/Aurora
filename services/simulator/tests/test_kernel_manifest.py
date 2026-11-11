"""Adversarial software fixtures only: no approval evidence or real SPICE payloads."""

from __future__ import annotations

import copy
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from simulator.ephemeris import manifests
from simulator.ephemeris.manifests import (
    MAX_KERNEL_BYTES,
    MAX_KERNEL_BYTES_BY_ROLE,
    MAX_RECORD_BYTES,
    BoundaryFailure,
    KernelApprovalRecord,
    KernelManifest,
    TrustedApprovalConfiguration,
    max_bytes_for_role,
    parse_record,
    read_local,
    strict_json,
    verify_declaration_bytes,
    verify_declarations,
    verify_kernel_bytes,
    verify_local_identity,
)

POSIX_FILESYSTEM = pytest.mark.skipif(
    os.name != "posix", reason="Requires secure POSIX descriptor-relative filesystem primitives"
)


def make_context(tmp_path, *, manifest_change=None, approval_change=None):
    """Construct fictitious records and non-kernel bytes; never load these fixtures."""
    root = tmp_path.resolve()
    now = datetime.now(UTC).replace(microsecond=0)
    kernel = b"KPL/LSK\nSOFTWARE STRUCTURE TEST ONLY; NOT A SPICE KERNEL\n"
    runtime = {"binding": "spiceypy", "binding_version": "8.3.0", "toolkit_version": "CSPICE_N0067"}
    manifest = {
        "schema_version": 1,
        "manifest_id": "synthetic-manifest",
        "manifest_version": "test-v1",
        "intended_use": "utc_to_et",
        "runtime": runtime,
        "kernels": [
            {
                "kernel_id": "synthetic-lsk",
                "kernel_version": "test-v1",
                "role": "LSK",
                "relative_path": "synthetic.tls",
                "sha256": hashlib.sha256(kernel).hexdigest(),
                "load_order": 0,
                "source_url": "https://example.invalid/synthetic",
                "custody_reference": "software-test-not-custody",
                "approval_reference": "synthetic-record",
            }
        ],
    }
    if manifest_change:
        manifest_change(manifest)
    manifest_bytes = json.dumps(manifest).encode()
    approval = {
        "schema_version": 1,
        "record_id": "synthetic-record",
        "authority": {"provider": "github", "login": "TheVicky1", "account_id": 224829651},
        "approval_source": "https://example.invalid/not-an-approval",
        "approved_at_utc": (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        "valid_from_utc": (now - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
        "valid_until_utc": (now + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        "status": "approved",
        "revoked_at_utc": None,
        "revocation_reference": None,
        "manifest": {
            "manifest_id": manifest["manifest_id"],
            "manifest_version": manifest["manifest_version"],
            "sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        },
        "kernel": {
            key: manifest["kernels"][0][key]
            for key in (
                "kernel_id",
                "kernel_version",
                "role",
                "sha256",
                "source_url",
                "custody_reference",
            )
        },
        "intended_use": "utc_to_et",
        "runtime": copy.deepcopy(runtime),
    }
    if approval_change:
        approval_change(approval)
    approval_bytes = json.dumps(approval).encode()
    (root / "manifest.json").write_bytes(manifest_bytes)
    (root / "approval.json").write_bytes(approval_bytes)
    (root / "synthetic.tls").write_bytes(kernel)
    trusted = TrustedApprovalConfiguration(
        record_path=str(root / "approval.json")
        if os.name == "posix"
        else "/operator/approval.json",
        record_sha256=hashlib.sha256(approval_bytes).hexdigest(),
        authority_login="TheVicky1",
        authority_account_id=224829651,
        evidence_verified_at_utc=now - timedelta(seconds=1),
        trust_valid_until_utc=now + timedelta(minutes=30),
    )
    return root, manifest, approval, trusted, now


def assert_failure(code, action):
    """Assert stable failure code without relying on raw exception text."""
    with pytest.raises(BoundaryFailure) as caught:
        action()
    assert caught.value.code == code


def verified_context(root, trusted, *, now):
    """Match fixture bytes portably, without invoking the POSIX filesystem boundary."""
    return verify_declaration_bytes(
        (root / "manifest.json").read_bytes(),
        (root / "approval.json").read_bytes(),
        trusted,
        now=now,
    )


def test_matching_declarations_and_identity_are_not_scientific_approval(tmp_path):
    """Keep matched declarations distinct from scientific or file approval."""
    root, _, _, trusted, now = make_context(tmp_path)
    evidence = verified_context(root, trusted, now=now)
    assert evidence.manifest.manifest_id == "synthetic-manifest"
    assert not hasattr(evidence, "scientifically_validated")
    with pytest.raises(ValidationError):
        evidence.manifest.manifest_id = "changed"


@POSIX_FILESYSTEM
def test_secure_filesystem_matches_the_pure_verifier(tmp_path):
    """Retain POSIX file verification and structural identity integration coverage."""
    root, _, _, trusted, now = make_context(tmp_path)
    evidence = verify_declarations(str(root / "manifest.json"), trusted, now=now)
    assert evidence == verified_context(root, trusted, now=now)
    assert verify_local_identity(str(root), evidence.manifest.kernels[0])


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"[]",
        b"null",
        b"{}garbage",
        b"\xff",
        b'{"x":1,"x":2}',
        b'{"x":{"a":1,"a":2}}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":1e999}',
        b"{" + b" " * MAX_RECORD_BYTES + b"}",
        b'{"x":' + b"[" * 1500,
    ],
    # Pytest exports the node ID in PYTEST_CURRENT_TEST. Raw oversized payloads
    # exceed Windows' environment-variable limit before the test can execute.
    ids=[
        "empty",
        "array",
        "null",
        "trailing-garbage",
        "invalid-utf8",
        "duplicate-key",
        "nested-duplicate-key",
        "nan",
        "infinity",
        "numeric-overflow",
        "oversized",
        "deeply-nested",
    ],
)
def test_bounded_json_rejects_ambiguous_or_unsafe_values(data):
    """Reject malformed, ambiguous and nonfinite JSON before model validation."""
    assert_failure("manifest_invalid", lambda: strict_json(data))


@pytest.mark.parametrize(
    "version,code",
    [
        (2, "schema_unsupported"),
        (0, "schema_unsupported"),
        (True, "manifest_invalid"),
        (1.0, "manifest_invalid"),
        ("1", "manifest_invalid"),
    ],
)
def test_strict_schema_version(version, code):
    """Reject coerced schema versions and distinguish unsupported integers."""
    assert_failure(
        code, lambda: parse_record(json.dumps({"schema_version": version}).encode(), KernelManifest)
    )


@pytest.mark.parametrize(
    "path",
    [
        "/absolute.tls",
        "../escape.tls",
        "a/../escape.tls",
        "a//b.tls",
        "a/./b.tls",
        "C:/file.tls",
        "a\\file.tls",
        "file.tm",
        "file.bsp",
        "file.tls\x00",
        "",
    ],
)
def test_manifest_paths_reject_traversal_and_unexpected_types(tmp_path, path):
    """Reject unsafe paths and non-LSK declarations before accessing files."""
    _, manifest, _, _, _ = make_context(tmp_path)
    manifest["kernels"][0]["relative_path"] = path
    assert_failure(
        "manifest_invalid", lambda: parse_record(json.dumps(manifest).encode(), KernelManifest)
    )


@pytest.mark.parametrize(
    "key,value",
    [
        ("sha256", "x" * 64),
        ("sha256", "A" * 64),
        ("sha256", "0" * 63),
        ("load_order", True),
        ("load_order", 0.0),
        ("load_order", -1),
        ("load_order", 1),
        ("role", "SPK"),
        ("kernel_id", "bad id"),
        ("source_url", "http://example.invalid"),
        ("source_url", "https://user:password@example.invalid"),
        ("custody_reference", ""),
    ],
)
def test_kernel_fields_are_strict(tmp_path, key, value):
    """Reject invalid kernel identity, integrity and provenance fields."""
    _, manifest, _, _, _ = make_context(tmp_path)
    manifest["kernels"][0][key] = value
    assert_failure(
        "manifest_invalid", lambda: parse_record(json.dumps(manifest).encode(), KernelManifest)
    )


@pytest.mark.parametrize("mode", ["empty", "duplicate", "conflict", "extra", "runtime"])
def test_exact_one_lsk_and_no_unreviewed_fields(tmp_path, mode):
    """Enforce one LSK and reject duplicate, conflicting or extra declarations."""
    _, manifest, _, _, _ = make_context(tmp_path)
    if mode == "empty":
        manifest["kernels"] = []
    elif mode in {"duplicate", "conflict"}:
        second = copy.deepcopy(manifest["kernels"][0])
        if mode == "conflict":
            second["sha256"] = "f" * 64
        manifest["kernels"].append(second)
    elif mode == "extra":
        manifest["approved"] = True
    else:
        manifest["runtime"]["binding_version"] = "8.2.0"
    assert_failure(
        "manifest_invalid", lambda: parse_record(json.dumps(manifest).encode(), KernelManifest)
    )


@pytest.mark.parametrize(
    "mutation",
    [
        lambda a: a["manifest"].update(manifest_id="other"),
        lambda a: a["manifest"].update(manifest_version="other"),
        lambda a: a["kernel"].update(kernel_version="other"),
        lambda a: a["kernel"].update(kernel_id="other"),
        lambda a: a["kernel"].update(sha256="f" * 64),
        lambda a: a["kernel"].update(source_url="https://example.invalid/other"),
        lambda a: a["kernel"].update(custody_reference="other"),
        lambda a: a["runtime"].update(toolkit_version="other"),
        lambda a: a.update(record_id="other"),
        lambda a: a["authority"].update(login="another-user"),
        lambda a: a["authority"].update(account_id=1),
    ],
)
def test_independent_approval_must_match_every_binding(tmp_path, mutation):
    """Require every approved identity and context field to match the manifest."""
    root, _, _, trusted, now = make_context(tmp_path, approval_change=mutation)
    assert_failure(
        "approval_invalid",
        lambda: verified_context(root, trusted, now=now),
    )


def test_pinned_record_and_original_manifest_bytes_cannot_be_replaced(tmp_path):
    """Detect changes to pinned approval or original manifest bytes."""
    root, _, _, trusted, now = make_context(tmp_path)
    approval_path = root / "approval.json"
    approval_path.write_bytes(approval_path.read_bytes() + b" ")
    assert_failure(
        "integrity_mismatch",
        lambda: verified_context(root, trusted, now=now),
    )
    root, _, _, trusted, now = make_context(tmp_path)
    path = root / "manifest.json"
    path.write_bytes(path.read_bytes() + b" ")
    assert_failure("integrity_mismatch", lambda: verified_context(root, trusted, now=now))


@pytest.mark.parametrize("delta", [-2, 1800, 3600])
def test_operator_trust_is_half_open_and_uses_current_time(tmp_path, delta):
    """Reject trust before its start and at or beyond its expiry."""
    root, _, _, trusted, now = make_context(tmp_path)
    assert_failure(
        "approval_expired",
        lambda: verified_context(root, trusted, now=now + timedelta(seconds=delta)),
    )


@pytest.mark.parametrize("mode", ["expired", "future", "revoked"])
def test_approval_validity_and_revocation(tmp_path, mode):
    """Reject future, expired and revoked approvals independently of trust."""

    def mutate(a):
        """Build the requested synthetic approval-validity failure."""
        now = datetime.now(UTC).replace(microsecond=0)
        if mode == "expired":
            a["valid_from_utc"] = (now - timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
            a["valid_until_utc"] = (now - timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
        elif mode == "future":
            a["valid_from_utc"] = (now + timedelta(seconds=30)).isoformat().replace("+00:00", "Z")
        else:
            a.update(
                status="revoked",
                revoked_at_utc=now.isoformat().replace("+00:00", "Z"),
                revocation_reference="software-test-revocation",
            )

    root, _, _, trusted, now = make_context(tmp_path, approval_change=mutate)
    code = "approval_revoked" if mode == "revoked" else "approval_expired"
    assert_failure(code, lambda: verified_context(root, trusted, now=now))


@pytest.mark.parametrize(
    "mutation",
    [
        lambda a: a.update(revoked_at_utc="2026-01-01T00:00:00Z"),
        lambda a: a.update(status="revoked"),
        lambda a: a.update(valid_until_utc=a["valid_from_utc"]),
        lambda a: a.update(approved_at_utc=a["valid_until_utc"]),
        lambda a: a.update(valid_from_utc="2026-01-01T00:00:00"),
        lambda a: a.update(valid_from_utc="2026-01-01T00:00:00+01:00"),
        lambda a: a.update(scientifically_verified=True),
    ],
)
def test_approval_records_reject_unreviewed_or_incoherent_metadata(tmp_path, mutation):
    """Reject inconsistent approval histories and unsupported metadata."""
    _, _, approval, _, _ = make_context(tmp_path)
    mutation(approval)
    assert_failure(
        "approval_invalid",
        lambda: parse_record(json.dumps(approval).encode(), KernelApprovalRecord),
    )


@pytest.mark.parametrize("hours", [0, -1, 24.001])
def test_operator_freshness_must_not_exceed_24_hours(tmp_path, hours):
    """Enforce positive operator trust freshness of no more than 24 hours."""
    _, _, _, trusted, _ = make_context(tmp_path)
    values = trusted.model_dump()
    values["trust_valid_until_utc"] = trusted.evidence_verified_at_utc + timedelta(hours=hours)
    with pytest.raises(ValidationError):
        TrustedApprovalConfiguration.model_validate(values)


@pytest.mark.parametrize(
    "target,code",
    [
        ("approval.json", "approval_missing"),
        ("manifest.json", "manifest_missing"),
    ],
)
@POSIX_FILESYSTEM
def test_missing_records(tmp_path, target, code):
    """Preserve distinct errors for missing approval and manifest files."""
    root, _, _, trusted, now = make_context(tmp_path)
    (root / target).unlink()
    assert_failure(code, lambda: verify_declarations(str(root / "manifest.json"), trusted, now=now))


@pytest.mark.parametrize("kind", ["leaf_link", "ancestor_link", "directory", "fifo", "oversize"])
@POSIX_FILESYSTEM
def test_safe_open_rejects_symlinks_and_special_files(tmp_path, kind):
    """Reject links and special files without blocking on a FIFO."""
    root = tmp_path.resolve()
    original = root / "file"
    original.write_bytes(b"safe")
    path = root / "target"
    if kind == "leaf_link":
        path.symlink_to(original)
    elif kind == "ancestor_link":
        directory = root / "directory"
        directory.mkdir()
        (directory / "file").write_bytes(b"safe")
        path.symlink_to(directory, target_is_directory=True)
        path = path / "file"
    elif kind == "directory":
        path.mkdir()
    elif kind == "fifo":
        os.mkfifo(path)
    else:
        path.write_bytes(b"x" * (MAX_RECORD_BYTES + 1))
    assert_failure(
        "path_invalid",
        lambda: read_local(str(path), limit=MAX_RECORD_BYTES, missing="manifest_missing"),
    )


@pytest.mark.parametrize(
    "mode,code",
    [
        ("missing", "kernel_missing"),
        ("hash", "integrity_mismatch"),
        ("size", "path_invalid"),
        ("header", "manifest_invalid"),
    ],
)
@POSIX_FILESYSTEM
def test_structural_kernel_checks_never_load_a_kernel(tmp_path, mode, code):
    """Check file identity failures without invoking any SPICE operation."""
    root, manifest, _, _, _ = make_context(tmp_path)
    path = root / "synthetic.tls"
    if mode == "missing":
        path.unlink()
    elif mode == "hash":
        path.write_bytes(b"changed")
    elif mode == "size":
        path.write_bytes(b"x" * (MAX_KERNEL_BYTES + 1))
    else:
        path.write_bytes(b"not-a-kernel")
        manifest["kernels"][0]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    record = KernelManifest.model_validate(manifest).kernels[0]
    assert_failure(code, lambda: verify_local_identity(str(root), record))


@pytest.mark.parametrize("field", ["binding", "binding_version", "toolkit_version"])
def test_manifest_runtime_identity_cannot_be_implicitly_defaulted(tmp_path, field):
    """Require an explicitly declared binding and toolkit context."""
    _, manifest, _, _, _ = make_context(tmp_path)
    del manifest["runtime"][field]
    assert_failure(
        "manifest_invalid", lambda: parse_record(json.dumps(manifest).encode(), KernelManifest)
    )


@POSIX_FILESYSTEM
def test_actual_kernel_path_cannot_escape_through_a_symlink(tmp_path):
    """Prevent kernel inspection from following a link outside its root."""
    root, manifest, _, _, _ = make_context(tmp_path)
    target = root / "synthetic.tls"
    target.unlink()
    outside = root / "outside"
    outside.write_bytes(b"not-a-kernel")
    target.symlink_to(outside)
    record = KernelManifest.model_validate(manifest).kernels[0]
    assert_failure("path_invalid", lambda: verify_local_identity(str(root), record))


def test_approval_schema_version_is_not_conflated_with_missing_approval():
    """Distinguish unsupported approval schemas from unavailable records."""
    assert_failure(
        "schema_unsupported",
        lambda: parse_record(b'{"schema_version":2}', KernelApprovalRecord),
    )


def test_json_length_limit_is_inclusive():
    """Accept the exact JSON size limit and reject one additional byte."""
    data = b"{}" + b" " * (MAX_RECORD_BYTES - 2)
    assert strict_json(data) == {}
    assert_failure("manifest_invalid", lambda: strict_json(data + b" "))


@POSIX_FILESYSTEM
def test_kernel_header_prefix_cannot_masquerade_as_an_lsk_identifier(tmp_path):
    """Require the complete LSK identifier rather than a matching prefix."""
    root, manifest, _, _, _ = make_context(tmp_path)
    data = b"KPL/LSK-NOT-THE-IDENTIFIER\nsoftware test only"
    (root / "synthetic.tls").write_bytes(data)
    manifest["kernels"][0]["sha256"] = hashlib.sha256(data).hexdigest()
    kernel = KernelManifest.model_validate(manifest).kernels[0]
    assert_failure("manifest_invalid", lambda: verify_local_identity(str(root), kernel))


@pytest.mark.parametrize("name", ["nt", "unknown", "posix"])
def test_secure_platform_detection_rejects_missing_posix_primitives(monkeypatch, name):
    """Non-POSIX hosts and incomplete POSIX hosts have no weaker fallback."""
    monkeypatch.setattr(manifests, "os", SimpleNamespace(name=name))
    assert manifests.secure_platform_supported() is False


def test_declared_posix_capabilities_are_required_for_support(monkeypatch):
    """Both no-follow flags and descriptor-relative open support are mandatory."""
    opener = object()
    capabilities = dict(
        name="posix",
        O_DIRECTORY=1,
        O_NOFOLLOW=2,
        O_NONBLOCK=4,
        open=opener,
        supports_dir_fd={opener},
        set_blocking=object(),
    )
    monkeypatch.setattr(manifests, "os", SimpleNamespace(**capabilities))
    assert manifests.secure_platform_supported() is True
    for missing in ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK", "set_blocking", "supports_dir_fd"):
        incomplete = {k: v for k, v in capabilities.items() if k != missing}
        monkeypatch.setattr(manifests, "os", SimpleNamespace(**incomplete))
        assert manifests.secure_platform_supported() is False


def test_pure_approval_binding_still_runs_when_operational_platform_is_unsupported(
    tmp_path, monkeypatch
):
    """Platform unavailability must not disable schema/hash/authority validation."""
    root, _, _, trusted, now = make_context(tmp_path)
    monkeypatch.setattr(manifests, "os", SimpleNamespace(name="nt"))
    assert verified_context(root, trusted, now=now).manifest.manifest_id == "synthetic-manifest"
    path = root / "manifest.json"
    path.write_bytes(path.read_bytes() + b" ")
    assert_failure("integrity_mismatch", lambda: verified_context(root, trusted, now=now))


def _kernel_entry(
    kernel_id: str,
    role: str,
    relative_path: str,
    payload: bytes,
    load_order: int,
) -> dict:
    return {
        "kernel_id": kernel_id,
        "kernel_version": "test-v1",
        "role": role,
        "relative_path": relative_path,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "load_order": load_order,
        "source_url": f"https://example.invalid/{relative_path}",
        "custody_reference": "software-test-not-custody",
        "approval_reference": "synthetic-record",
    }


def test_g1_lunar_ephemeris_manifest_supports_all_roles_and_order(tmp_path):
    """Support LSK -> FK/text PCK -> binary PCK -> SPK multi-kernel manifests per G1."""
    _, base, _, _, _ = make_context(tmp_path)
    lsk = b"KPL/LSK\nSYNTHETIC\n"
    tpc = b"KPL/PCK\nSYNTHETIC\n"
    fk = b"KPL/FK\nSYNTHETIC\n"
    bpc = b"DAF/PCK SYNTHETIC BINARY HEADER"
    bsp = b"DAF/SPK SYNTHETIC BINARY HEADER"
    manifest = {
        **base,
        "intended_use": "lunar_ephemeris",
        "kernels": [
            _kernel_entry("lsk", "LSK", "naif0012.tls", lsk, 0),
            _kernel_entry("tpc", "PCK", "pck00010.tpc", tpc, 1),
            _kernel_entry("fk", "FK", "moon_080317.tf", fk, 2),
            _kernel_entry("bpc", "PCK", "moon_pa_de421.bpc", bpc, 3),
            _kernel_entry("bsp", "SPK", "de421.bsp", bsp, 4),
        ],
    }
    parsed = parse_record(json.dumps(manifest).encode(), KernelManifest)
    assert len(parsed.kernels) == 5
    for record, payload in zip(parsed.kernels, (lsk, tpc, fk, bpc, bsp), strict=True):
        assert verify_kernel_bytes(payload, record) == record.sha256
    assert max_bytes_for_role("LSK") == MAX_KERNEL_BYTES
    assert max_bytes_for_role("FK") == MAX_KERNEL_BYTES
    assert max_bytes_for_role("PCK") == MAX_KERNEL_BYTES_BY_ROLE["PCK"] == 32 * 1_048_576
    assert max_bytes_for_role("SPK") == MAX_KERNEL_BYTES_BY_ROLE["SPK"] == 128 * 1_048_576


@pytest.mark.parametrize(
    "mutation",
    [
        lambda m: m["kernels"][0].update(role="FK"),  # extension .tls != FK
        lambda m: m["kernels"].append(_kernel_entry("k1", "SPK", "bad.tf", b"KPL/FK\n", 1)),
        lambda m: m["kernels"][1].update(load_order=2),  # non-contiguous load_order
        lambda m: m.update(
            kernels=[
                _kernel_entry("bsp", "SPK", "de421.bsp", b"DAF/SPK", 0),
                _kernel_entry("lsk", "LSK", "naif0012.tls", b"KPL/LSK\n", 1),
            ]
        ),
        lambda m: m.update(
            kernels=[
                _kernel_entry("lsk", "LSK", "naif0012.tls", b"KPL/LSK\n", 0),
                _kernel_entry("bsp", "SPK", "de421.bsp", b"DAF/SPK", 1),
                _kernel_entry("bpc", "PCK", "moon_pa.bpc", b"DAF/PCK", 2),
            ]
        ),
        lambda m: m.update(
            kernels=[
                _kernel_entry("lsk", "LSK", "a.tls", b"KPL/LSK\n", 0),
                _kernel_entry("lsk", "LSK", "b.tls", b"KPL/LSK\nB", 1),
            ]
        ),
    ],
)
def test_g1_lunar_ephemeris_manifest_rejects_mismatches_and_bad_order(tmp_path, mutation):
    """Reject role/suffix mismatches, non-contiguous load orders, and invalid SPICE stage order."""
    _, base, _, _, _ = make_context(tmp_path)
    manifest = {
        **base,
        "intended_use": "lunar_ephemeris",
        "kernels": [
            _kernel_entry("lsk", "LSK", "naif0012.tls", b"KPL/LSK\n", 0),
            _kernel_entry("fk", "FK", "moon_080317.tf", b"KPL/FK\n", 1),
        ],
    }
    mutation(manifest)
    assert_failure(
        "manifest_invalid", lambda: parse_record(json.dumps(manifest).encode(), KernelManifest)
    )


def test_role_kernel_bytes_enforces_header_and_transitive_guards(tmp_path):
    """Verify binary DAF / text KPL header validation and meta-kernel directive blocks."""
    _, base, _, _, _ = make_context(tmp_path)
    manifest = {
        **base,
        "intended_use": "lunar_ephemeris",
        "kernels": [
            _kernel_entry("lsk", "LSK", "naif0012.tls", b"KPL/LSK\n", 0),
            _kernel_entry(
                "fk",
                "FK",
                "evil.tf",
                b"KPL/FK\nKERNELS_TO_LOAD = ('x')\n",
                1,
            ),
            _kernel_entry("spk", "SPK", "wrong_hdr.bsp", b"NOT_DAF_SPK", 2),
        ],
    }
    parsed = parse_record(json.dumps(manifest).encode(), KernelManifest)
    assert_failure(
        "manifest_invalid",
        lambda: verify_kernel_bytes(b"KPL/FK\nKERNELS_TO_LOAD = ('x')\n", parsed.kernels[1]),
    )
    assert_failure(
        "manifest_invalid", lambda: verify_kernel_bytes(b"NOT_DAF_SPK", parsed.kernels[2])
    )
    assert_failure("path_invalid", lambda: verify_kernel_bytes(b"", parsed.kernels[0]))
    assert_failure(
        "integrity_mismatch",
        lambda: verify_kernel_bytes(b"DAF/SPK DIFFERENT", parsed.kernels[2]),
    )


def test_role_size_limit_rejects_oversized_binary_kernel_without_weakening_utc_to_et(
    tmp_path, monkeypatch
):
    """Keep role-specific size caps active and reject lunar_ephemeris under utc_to_et trust."""
    _, base, approval, trusted, now = make_context(tmp_path)
    monkeypatch.setitem(MAX_KERNEL_BYTES_BY_ROLE, "PCK", 32)
    oversized_bpc = b"DAF/PCK " + b"0" * 30
    manifest = {
        **base,
        "intended_use": "lunar_ephemeris",
        "kernels": [
            _kernel_entry("lsk", "LSK", "naif0012.tls", b"KPL/LSK\n", 0),
            _kernel_entry("bpc", "PCK", "moon_pa_de421.bpc", oversized_bpc, 1),
        ],
    }
    manifest_bytes = json.dumps(manifest).encode()
    parsed = parse_record(manifest_bytes, KernelManifest)
    assert_failure("path_invalid", lambda: verify_kernel_bytes(oversized_bpc, parsed.kernels[1]))
    # Even if manifest identity matches approval, D1-02 blocks non-utc_to_et fail-closed.
    approval["manifest"]["sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
    approval_bytes = json.dumps(approval).encode()
    rebound_trust = trusted.model_copy(
        update={"record_sha256": hashlib.sha256(approval_bytes).hexdigest()}
    )
    assert_failure(
        "approval_invalid",
        lambda: verify_declaration_bytes(
            manifest_bytes,
            approval_bytes,
            rebound_trust,
            now=now,
        ),
    )
