"""Dormant-loader engineering tests: native doubles and non-kernel bytes only."""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from simulator.ephemeris import manifests, operational, runtime
from simulator.ephemeris.operational import _PrivateSnapshot, _SpiceBackend
from simulator.ephemeris.runtime import KernelTimeError
from simulator.ephemeris.time_adapter import SpiceTimeSession, utc_to_et
from tests.test_kernel_manifest import make_context, verified_context
from tests.test_time_adapter import requests

POSIX = pytest.mark.skipif(os.name != "posix", reason="Requires secure POSIX snapshot descriptors")
NON_KERNEL = b"KPL/LSK\nSOFTWARE STRUCTURE TEST ONLY; NOT A SPICE KERNEL\n"


def test_operational_nodeids_remain_bounded(request):
    """Skipped tests also enter PYTEST_CURRENT_TEST on Windows during teardown."""
    for item in request.session.items:
        if Path(item.path).name == Path(__file__).name:
            length = len(item.nodeid.encode("utf-16-le")) // 2
            if length > 512:
                pytest.fail(f"Operational test node ID exceeds 512 UTF-16 units: {length}")


class NativeDouble:
    """Record delegation and mutate an imaginary pool; never import or call SPICE."""

    __version__ = "8.3.0"

    def __init__(self, mode="ok"):
        """Start with no pretend loaded files and a configurable failure injection."""
        self.mode = mode
        self.pool = []
        self.calls = []
        self.loaded_bytes = None

    def tkvrsn(self, kind):
        """Return a declared double identity, not an observed toolkit identity."""
        self.calls.append("identity")
        return "other" if self.mode == "identity" else "CSPICE_N0067"

    def ktotal(self, kind):
        """Expose counts without native state or actual kernel inventory."""
        return len(self.pool)

    def kdata(self, index, kind, *lengths):
        """Match the pinned binding's normal four-field inventory shape."""
        return (*self.pool[index], 0)

    def furnsh(self, path):
        """Read only the temporary non-kernel fixture, then simulate a load."""
        self.calls.append("load")
        self.loaded_bytes = Path(path).read_bytes()
        self.pool = [(path, "TEXT", "")]
        if self.mode == "partial_load":
            raise RuntimeError("PRIVATE load diagnostic")
        if self.mode == "load_inventory":
            self.pool.append(("foreign", "TEXT", ""))

    def str2et(self, value):
        """Return an arbitrary negative transport token, never a scientific oracle."""
        self.calls.append(("convert", value))
        if self.mode == "conversion":
            raise RuntimeError("PRIVATE conversion diagnostic")
        if self.mode == "convert_inventory":
            self.pool.append(("foreign", "TEXT", ""))
        return {"nan": float("nan"), "inf": float("inf"), "integer": 1}.get(self.mode, -7.25)

    def kclear(self):
        """Simulate cleanup, including exceptions and a persistently dirty pool."""
        self.calls.append("clear")
        if self.mode == "clear_failure":
            raise RuntimeError("PRIVATE cleanup diagnostic")
        if self.mode != "dirty_clear":
            self.pool = []


def context(tmp_path, mode="ok"):
    """Create fictitious pinned records, private scratch directory and native double."""
    root, _, _, trusted, now = make_context(tmp_path)
    parent = root / "private-scratch"
    parent.mkdir(mode=0o700)
    native = NativeDouble(mode)
    backend = _SpiceBackend(native, manifest_path=root / "manifest.json", snapshot_parent=parent)
    evidence = verified_context(root, trusted, now=now)
    return root, parent, native, backend, evidence


def error(code, action):
    """Require a sanitized stable domain error, excluding raw private diagnostics."""
    with pytest.raises(KernelTimeError) as caught:
        action()
    assert caught.value.code == code
    assert str(caught.value) == code
    assert caught.value.__cause__ is None


def serve(root, backend, evidence):
    """Use the unchanged worker state machine with an explicitly injected double."""
    messages = requests(root, evidence.trusted)
    messages[0] = messages[0].model_copy(
        update={"manifest_path": str(root / "manifest.json"), "kernel_root": str(root)}
    )
    reader = io.BytesIO(b"".join(runtime.encode_message(item) for item in messages))
    writer = io.BytesIO()
    status = runtime._serve(reader, writer, backend)
    writer.seek(0)
    responses = []
    while writer.tell() < len(writer.getvalue()):
        responses.append(runtime._read_frame(writer))
    return status, responses


@POSIX
def test_worker_backend_lifecycle_uses_only_verified_snapshot(tmp_path):
    """Prove the actual integration seam cleans before returning an arbitrary token."""
    root, parent, native, backend, evidence = context(tmp_path)
    status, responses = serve(root, backend, evidence)
    assert status == 0
    assert [item.type for item in responses] == ["ready", "converted", "stopped"]
    assert responses[1].et_seconds == -7.25
    assert responses[1].provenance == runtime._provenance(evidence, backend.identity())
    assert native.loaded_bytes == NON_KERNEL
    assert native.pool == [] and list(parent.iterdir()) == []
    assert backend.snapshot_removed()
    assert native.calls.count("load") == 1 and native.calls.count("clear") == 1
    error("session_consumed", lambda: backend.load(evidence, str(root)))
    error("session_consumed", lambda: backend.convert("1999-01-01T00:00:00.000000Z"))


@POSIX
@pytest.mark.parametrize(
    "mode,code",
    [
        ("identity", "runtime_identity_mismatch"),
        ("partial_load", "kernel_load_failed"),
        ("load_inventory", "kernel_pool_contaminated"),
        ("conversion", "conversion_failed"),
        ("convert_inventory", "kernel_pool_contaminated"),
        ("nan", "nonfinite_result"),
        ("inf", "nonfinite_result"),
        ("integer", "nonfinite_result"),
        ("clear_failure", "cleanup_failed"),
        ("dirty_clear", "cleanup_failed"),
    ],
)
def test_worker_withholds_output_and_removes_snapshot_on_failure(tmp_path, mode, code):
    """No double-driven load/conversion/containment failure returns a converted frame."""
    root, parent, native, backend, evidence = context(tmp_path, mode)
    status, responses = serve(root, backend, evidence)
    assert status == 1 and responses[-1].code == code
    assert all(item.type != "converted" for item in responses)
    assert responses[-1].message == code
    assert list(parent.iterdir()) == []


@POSIX
@pytest.mark.parametrize(
    "change,code",
    [
        ("missing", "kernel_missing"),
        ("hash", "integrity_mismatch"),
        ("symlink", "path_invalid"),
        ("directory", "path_invalid"),
        ("fifo", "path_invalid"),
    ],
)
def test_source_file_failures_never_reach_native_load(tmp_path, change, code):
    """Preserve secure nonblocking descriptor traversal before snapshot creation."""
    root, parent, native, backend, evidence = context(tmp_path)
    source = root / "synthetic.tls"
    source.unlink()
    if change == "hash":
        source.write_bytes(b"changed")
    elif change == "symlink":
        source.symlink_to(root / "manifest.json")
    elif change == "directory":
        source.mkdir()
    elif change == "fifo":
        os.mkfifo(source)
    status, responses = serve(root, backend, evidence)
    assert status == 1 and responses[-1].code == code
    assert "load" not in native.calls and list(parent.iterdir()) == []


@POSIX
def test_source_replacement_cannot_change_loaded_snapshot(tmp_path):
    """Replacement of source after reading does not alter the approved copied bytes."""
    root, parent, native, backend, evidence = context(tmp_path)
    original = backend._snapshot.create

    def replace_source(data, expected):
        """Substitute source content after capture, simulating a file-path race."""
        (root / "synthetic.tls").write_bytes(b"unapproved replacement")
        return original(data, expected)

    backend._snapshot.create = replace_source
    status, _ = serve(root, backend, evidence)
    assert status == 0 and native.loaded_bytes == NON_KERNEL
    assert list(parent.iterdir()) == []


@POSIX
@pytest.mark.parametrize("point", ["before-load", "before-convert", "after-convert"])
def test_snapshot_mutation_is_rejected(tmp_path, point):
    """Detect changed snapshot bytes before load and around a provisional conversion."""
    root, parent, native, backend, evidence = context(tmp_path)
    if point == "before-load":
        original = backend._snapshot.create

        def corrupt(data, expected):
            """Change only temporary non-kernel bytes after snapshot creation."""
            path = original(data, expected)
            Path(path).write_bytes(b"tampered")
            return path

        backend._snapshot.create = corrupt
    else:
        backend.load(evidence, str(root))
        if point == "before-convert":
            Path(backend._snapshot.path).write_bytes(b"tampered")
        else:
            original = native.str2et

            def corrupt(value):
                """Mutate snapshot during double delegation; never call native SPICE."""
                result = original(value)
                Path(backend._snapshot.path).write_bytes(b"tampered")
                return result

            native.str2et = corrupt
        error("integrity_mismatch", lambda: backend.convert("1999-01-01T00:00:00.000000Z"))
        backend.cleanup()
        assert list(parent.iterdir()) == []
        return
    status, responses = serve(root, backend, evidence)
    assert status == 1 and responses[-1].code == "integrity_mismatch"
    assert "load" not in native.calls and list(parent.iterdir()) == []


@POSIX
@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"KPL/MK\n",
        b" KPL/LSK\n",
        b"KPL/LSK\n\x00",
        b"KPL/LSK\nKERNELS_TO_LOAD = ('x')",
        b"KPL/LSK\npath_symbols = ('x')",
        b"KPL/LSK\nPATH_VALUES = ('x')",
        b"KPL/LSK\n" + b"x" * manifests.MAX_KERNEL_BYTES,
    ],
    ids=[
        "empty",
        "meta-header",
        "leading-space",
        "nul-byte",
        "transitive-load",
        "path-symbols",
        "path-values",
        "oversized",
    ],
)
def test_snapshot_rejects_unsupported_structure_before_filesystem(tmp_path, data):
    """Reject even hash-matching unsupported payload shapes before allocating a copy."""
    snapshot = _PrivateSnapshot(tmp_path.resolve())
    error("manifest_invalid", lambda: snapshot.create(data, hashlib.sha256(data).hexdigest()))
    snapshot.cleanup()
    assert list(tmp_path.iterdir()) == []


@POSIX
@pytest.mark.parametrize("change", ["mode", "symlink", "git"])
def test_snapshot_parent_must_be_private_unlinked_and_outside_git(tmp_path, change):
    """Refuse unsafe scratch roots without weakening descriptor path checks."""
    parent = tmp_path.resolve() / "private"
    parent.mkdir(mode=0o700)
    if change == "mode":
        parent.chmod(0o755)
    elif change == "symlink":
        link = tmp_path / "link"
        link.symlink_to(parent, target_is_directory=True)
        parent = link
    else:
        (parent / ".git").write_text("gitdir: elsewhere")
    snapshot = _PrivateSnapshot(parent)
    error(
        "path_invalid", lambda: snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())
    )
    snapshot.cleanup()


@POSIX
def test_snapshot_private_modes_and_idempotent_cleanup(tmp_path):
    """Creation restricts both objects and successful cleanup is safe to repeat."""
    snapshot = _PrivateSnapshot(tmp_path.resolve())
    path = Path(snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest()))
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    snapshot.verify()
    snapshot.cleanup()
    snapshot.cleanup()
    assert snapshot.removed() and not path.parent.exists()


@POSIX
@pytest.mark.parametrize("mutation", ["file-mode", "directory-mode", "hardlink", "file-link"])
def test_snapshot_rejects_identity_or_permission_weakening(tmp_path, mutation):
    """Hash matching alone does not excuse a shared or linked private copy."""
    snapshot = _PrivateSnapshot(tmp_path.resolve())
    path = Path(snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest()))
    if mutation == "file-mode":
        path.chmod(0o644)
    elif mutation == "directory-mode":
        path.parent.chmod(0o755)
    elif mutation == "hardlink":
        os.link(path, tmp_path / "extra-link")
    else:
        path.unlink()
        path.symlink_to(tmp_path / "missing")
    with pytest.raises(KernelTimeError):
        snapshot.verify()
    snapshot.cleanup()


@POSIX
def test_cleanup_failure_is_not_acknowledged(tmp_path):
    """Unexpected entries prevent directory removal and a false cleanup claim."""
    snapshot = _PrivateSnapshot(tmp_path.resolve())
    path = Path(snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest()))
    (path.parent / "unexpected").write_bytes(b"not a payload")
    error("cleanup_failed", snapshot.cleanup)
    assert not snapshot.removed()
    error("cleanup_failed", snapshot.cleanup)


@POSIX
@pytest.mark.parametrize("point", ["before-load", "before-convert", "after-convert"])
def test_approval_mutation_blocks_progress_and_success(tmp_path, point):
    """Re-read pinned original bytes before loading and on both sides of delegation."""
    root, parent, native, backend, evidence = context(tmp_path)
    if point == "before-load":
        (root / "approval.json").write_bytes(b"changed")
        error("integrity_mismatch", lambda: backend.load(evidence, str(root)))
    else:
        backend.load(evidence, str(root))
        if point == "before-convert":
            (root / "approval.json").write_bytes(b"changed")
        else:
            original = native.str2et

            def change(value):
                """Simulate record replacement while the native double is running."""
                (root / "approval.json").write_bytes(b"changed")
                return original(value)

            native.str2et = change
        error("integrity_mismatch", lambda: backend.convert("1999-01-01T00:00:00.000000Z"))
    backend.cleanup()
    assert list(parent.iterdir()) == []


@POSIX
def test_bypassed_models_do_not_open_kernel(tmp_path):
    """Revalidate model-copy bypasses and wall-clock expiry, not the requested UTC."""
    root, parent, native, backend, evidence = context(tmp_path)
    bad = evidence.model_copy(update={"manifest_sha256": "not a hash"})
    error("approval_invalid", lambda: backend.load(bad, str(root)))
    assert "load" not in native.calls
    backend.cleanup()


@POSIX
def test_clock_expiry_during_conversion_withholds_token(tmp_path, monkeypatch):
    """A trust window that closes during delegation cannot produce successful output."""
    root, parent, native, backend, evidence = context(tmp_path)
    backend.load(evidence, str(root))
    original = native.str2et

    class Clock:
        """Controlled wall clock only; never a scientific time-conversion reference."""

        @staticmethod
        def now(zone):
            """Return an instant outside the pinned trust freshness interval."""
            return evidence.trusted.trust_valid_until_utc + timedelta(seconds=1)

    def expire(value):
        """Advance verification time while the arbitrary native token is produced."""
        monkeypatch.setattr(operational, "datetime", Clock)
        return original(value)

    native.str2et = expire
    error("approval_expired", lambda: backend.convert("1999-01-01T00:00:00.000000Z"))
    backend.cleanup()
    assert list(parent.iterdir()) == []


@pytest.mark.parametrize("method", ["identity", "inventory", "load", "convert", "cleanup"])
def test_non_posix_fails_before_native_or_filesystem_calls(monkeypatch, method):
    """Keep platform-boundary tests portable without skipping the entire new suite."""
    monkeypatch.setattr(manifests, "secure_platform_supported", lambda: False)
    backend = _SpiceBackend(object(), manifest_path=Path("unused"), snapshot_parent=Path("unused"))
    arguments = {"load": (None, "unused"), "convert": ("invalid",)}.get(method, ())
    error("runtime_unavailable", lambda: getattr(backend, method)(*arguments))


def test_backend_constructor_and_production_gate_remain_inert(monkeypatch):
    """Import/construction never activates the implementation or imports a native library."""
    backend = _SpiceBackend(object(), manifest_path=Path("unused"), snapshot_parent=Path("unused"))
    assert backend.snapshot_removed()
    monkeypatch.setattr(runtime, "_serve", lambda reader, writer, selected: type(selected))
    if os.name == "posix":
        assert runtime.worker_main() is runtime._UnavailableBackend
    else:
        error("runtime_unavailable", runtime.worker_main)


@POSIX
@pytest.mark.parametrize("write_mode", ["short", "zero", "error"])
def test_partial_snapshot_write_is_bounded_and_cleanup_owned(tmp_path, monkeypatch, write_mode):
    """Short writes complete; zero/failed writes never acknowledge a valid copy."""
    snapshot = _PrivateSnapshot(tmp_path.resolve())
    original = os.write

    def write(fd, data):
        """Inject local write failures only for temporary non-kernel snapshot bytes."""
        if write_mode == "error":
            raise OSError("PRIVATE disk error")
        return 0 if write_mode == "zero" else original(fd, data[:3])

    monkeypatch.setattr(operational.os, "write", write)
    if write_mode == "short":
        snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())
        snapshot.verify()
    else:
        error(
            "path_invalid",
            lambda: snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest()),
        )
    snapshot.cleanup()
    assert list(tmp_path.iterdir()) == []


@POSIX
def test_cleanup_does_not_remove_replacement_directory(tmp_path):
    """A swapped directory is reported, not recursively deleted as if owned."""
    snapshot = _PrivateSnapshot(tmp_path.resolve())
    path = Path(snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest()))
    renamed = path.parent.with_name("displaced")
    path.parent.rename(renamed)
    path.parent.mkdir(mode=0o700)
    (path.parent / "foreign").write_bytes(b"unrelated test bytes")
    error("cleanup_failed", snapshot.cleanup)
    assert not snapshot.removed()
    assert (renamed / "kernel.tls").read_bytes() == NON_KERNEL
    assert (path.parent / "foreign").exists()


@POSIX
@pytest.mark.parametrize("shape", [True, -1, 2, "1", None])
def test_inventory_count_is_strict_and_bounded(tmp_path, shape):
    """Unexpected counts cannot trigger unbounded enumeration or bool coercion."""
    root, parent, native, backend, evidence = context(tmp_path)
    native.ktotal = lambda kind: shape
    error("kernel_pool_contaminated", backend.inventory)


@POSIX
@pytest.mark.parametrize(
    "shape",
    [
        ("snapshot", "TEXT", "", 0, True),
        ["snapshot", "TEXT", "", 0],
        ("snapshot", "TEXT", "", True),
        (None, "TEXT", "", 0),
    ],
)
def test_inventory_record_shape_is_strict(tmp_path, shape):
    """Global SpiceyPy found-check configuration cannot silently change the contract."""
    root, parent, native, backend, evidence = context(tmp_path)
    native.pool = [("snapshot", "TEXT", "")]
    native.kdata = lambda *args: shape
    error("kernel_pool_contaminated", backend.inventory)


@POSIX
@pytest.mark.parametrize("final", [False, 1, "0"])
def test_inventory_recount_cannot_change_type_or_value(tmp_path, final):
    """Recount must remain an exact integer, including the empty-inventory case."""
    root, parent, native, backend, evidence = context(tmp_path)
    values = iter((0, final))
    native.ktotal = lambda kind: next(values)
    error("kernel_pool_contaminated", backend.inventory)


@POSIX
def test_missing_native_runtime_and_preload_conversion_are_unavailable(tmp_path):
    """No default runtime or placeholder conversion can be selected implicitly."""
    backend = _SpiceBackend(object(), manifest_path=Path("unused"), snapshot_parent=tmp_path)
    error("runtime_unavailable", backend.identity)
    error("session_consumed", lambda: backend.convert("1999-01-01T00:00:00.000000Z"))


@POSIX
def test_foreign_initial_pool_is_not_cleared(tmp_path):
    """Reject foreign state before claiming ownership or invoking kclear."""
    root, parent, native, backend, evidence = context(tmp_path)
    native.pool = [("foreign", "TEXT", "")]
    error("kernel_pool_contaminated", lambda: backend.load(evidence, str(root)))
    backend.cleanup()
    assert native.pool == [("foreign", "TEXT", "")]
    assert "clear" not in native.calls and "load" not in native.calls


@POSIX
@pytest.mark.parametrize("mode", ["success", "timeout"])
def test_isolated_process_integration_and_crash_residue(tmp_path, monkeypatch, mode):
    """Exercise real pipes/reaping with a child that only imports the native double."""
    root, parent, native, backend, evidence = context(tmp_path)
    original = subprocess.Popen
    processes = []
    source = Path(__file__).resolve().parents[1]
    script = (
        "import sys,time;"
        f"sys.path[:0]={[str(source / 'src'), str(source)]!r};"
        "from simulator.ephemeris import runtime;"
        "from simulator.ephemeris.operational import _SpiceBackend;"
        "from tests.test_operational_boundary import NativeDouble;"
        "from pathlib import Path;"
        "native=NativeDouble();"
    )
    if mode == "timeout":
        script += "native.str2et=lambda value:time.sleep(60);"
    script += (
        f"backend=_SpiceBackend(native,manifest_path=Path({str(root / 'manifest.json')!r}),"
        f"snapshot_parent=Path({str(parent)!r}));"
        "sys.exit(runtime._serve(sys.stdin.buffer,sys.stdout.buffer,backend))"
    )

    def launch(command, **kwargs):
        """Replace only the test child's fixed launcher; no production injection option."""
        assert command[0] == sys.executable and command[1:3] == ["-I", "-c"]
        process = original([sys.executable, "-I", "-c", script], **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(runtime.subprocess, "Popen", launch)
    monkeypatch.setattr(runtime, "CONVERSION_TIMEOUT", 0.5 if mode == "timeout" else 10.0)
    session = SpiceTimeSession(
        manifest_path=root / "manifest.json",
        kernel_root=root,
        trusted_approval=evidence.trusted,
    )
    started = time.monotonic()
    if mode == "success":
        result = utc_to_et(datetime(1999, 1, 1, tzinfo=UTC), session=session)
        assert result.et_seconds == -7.25
        assert list(parent.iterdir()) == []
    else:
        with pytest.raises(KernelTimeError, match="^worker_timeout$"):
            utc_to_et(datetime(1999, 1, 1, tzinfo=UTC), session=session)
        assert time.monotonic() - started < 10
        # A forcibly killed worker cannot acknowledge cleanup. The operator's
        # private scratch root makes residue inspectable; no automatic sweeping.
        residue = list(parent.iterdir())
        assert len(residue) == 1
        assert stat.S_IMODE(residue[0].stat().st_mode) == 0o700
        assert (residue[0] / "kernel.tls").read_bytes() == NON_KERNEL
    assert len(processes) == 1 and processes[0].poll() is not None
    assert processes[0].stdin.closed and processes[0].stdout.closed
    error("session_consumed", lambda: utc_to_et(datetime.now(UTC), session=session))


@POSIX
@pytest.mark.parametrize(
    "mutation,code",
    [
        ("missing-approval", "approval_missing"),
        ("missing-manifest", "manifest_missing"),
        ("manifest-bytes", "integrity_mismatch"),
        ("expired-trust", "approval_expired"),
        ("revoked", "approval_revoked"),
        ("unsupported", "schema_unsupported"),
        ("authority", "approval_invalid"),
    ],
)
def test_record_failures_do_not_reach_snapshot_or_native_load(tmp_path, mutation, code):
    """Fresh record verification precedes any kernel read or snapshot creation."""
    root, parent, native, backend, evidence = context(tmp_path)
    if mutation == "missing-approval":
        (root / "approval.json").unlink()
    elif mutation == "missing-manifest":
        (root / "manifest.json").unlink()
    elif mutation == "manifest-bytes":
        data = (root / "manifest.json").read_bytes()
        (root / "manifest.json").write_bytes(data + b" ")
    elif mutation == "expired-trust":
        trusted = evidence.trusted.model_copy(
            update={
                "evidence_verified_at_utc": datetime.now(UTC) - timedelta(hours=2),
                "trust_valid_until_utc": datetime.now(UTC) - timedelta(hours=1),
            }
        )
        evidence = evidence.model_copy(update={"trusted": trusted})
    else:
        record = json.loads((root / "approval.json").read_bytes())
        if mutation == "revoked":
            record.update(
                status="revoked",
                revoked_at_utc=record["valid_from_utc"],
                revocation_reference="software-only-test",
            )
        elif mutation == "unsupported":
            record["schema_version"] = 2
        else:
            record["authority"]["login"] = "different"
        data = json.dumps(record).encode()
        (root / "approval.json").write_bytes(data)
        # Test-double trust pin only: never an actual approval/custody assertion.
        trusted = evidence.trusted.model_copy(
            update={"record_sha256": hashlib.sha256(data).hexdigest()}
        )
        evidence = evidence.model_copy(update={"trusted": trusted})
    error(code, lambda: backend.load(evidence, str(root)))
    backend.cleanup()
    assert "load" not in native.calls and list(parent.iterdir()) == []


@POSIX
@pytest.mark.parametrize("mutation", ["parent-link", "world-write", "git", "root-mode"])
def test_source_root_cannot_escape_private_storage(tmp_path, mutation):
    """Reject insecure root configuration while retaining the approved byte identity."""
    root, parent, native, backend, evidence = context(tmp_path)
    selected = root
    if mutation == "parent-link":
        selected = root / "link"
        selected.symlink_to(root, target_is_directory=True)
    elif mutation == "world-write":
        holder = root / "writable"
        holder.mkdir(mode=0o777)
        holder.chmod(0o777)
        selected = holder / "private"
        selected.mkdir(mode=0o700)
        (selected / "synthetic.tls").write_bytes(NON_KERNEL)
    elif mutation == "git":
        (root / ".git").write_text("gitdir: test-only")
    else:
        root.chmod(0o755)
    error("path_invalid", lambda: backend.load(evidence, str(selected)))
    backend.cleanup()
    assert "load" not in native.calls


@POSIX
@pytest.mark.parametrize("point", ["before-convert", "after-convert"])
def test_runtime_identity_change_invalidates_conversion(tmp_path, point):
    """Even an unexpected native identity change cannot leave a successful token."""
    root, parent, native, backend, evidence = context(tmp_path)
    backend.load(evidence, str(root))
    if point == "before-convert":
        native.__version__ = "unapproved"
    else:
        original = native.str2et

        def change(value):
            """Change only the double identity during delegation."""
            native.__version__ = "unapproved"
            return original(value)

        native.str2et = change
    error("runtime_identity_mismatch", lambda: backend.convert("1999-01-01T00:00:00.000000Z"))
    backend.cleanup()
    assert list(parent.iterdir()) == []


@POSIX
def test_descriptor_close_failure_prevents_cleanup_acknowledgement(tmp_path, monkeypatch):
    """Closing one descriptor must not prevent attempts to close the remaining one."""
    snapshot = _PrivateSnapshot(tmp_path.resolve())
    snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())
    original = os.close
    first = snapshot._directory_fd
    closed = []

    def close(fd):
        """Close real test descriptors but inject a sanitized reported close failure."""
        original(fd)
        closed.append(fd)
        if fd == first:
            raise OSError("PRIVATE close failure")

    monkeypatch.setattr(operational.os, "close", close)
    error("cleanup_failed", snapshot.cleanup)
    assert len(closed) == 2 and not snapshot.removed()


@pytest.mark.parametrize("value", [None, 3, b"/bytes-path", object()])
def test_invalid_constructor_paths_are_sanitized(value):
    """Internal configuration mistakes cannot expose raw path-protocol exceptions."""
    error("invalid_input", lambda: _PrivateSnapshot(value))
    error(
        "invalid_input",
        lambda: _SpiceBackend(object(), manifest_path=value, snapshot_parent=Path("unused")),
    )


@pytest.mark.parametrize(
    "method,args",
    [
        ("create", (NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())),
        ("verify", ()),
        ("cleanup", ()),
    ],
)
def test_non_posix_snapshot_methods_fail_before_io(monkeypatch, method, args):
    """Every private filesystem entry retains the explicit unsupported-platform guard."""
    snapshot = _PrivateSnapshot(Path("unused"))
    monkeypatch.setattr(manifests, "secure_platform_supported", lambda: False)
    error("runtime_unavailable", lambda: getattr(snapshot, method)(*args))


@POSIX
def test_failed_snapshot_attempt_is_not_retryable(tmp_path):
    """Failed private-root validation must consume the attempt without leaking descriptors."""
    parent = tmp_path.resolve() / "scratch"
    parent.mkdir(mode=0o755)
    snapshot = _PrivateSnapshot(parent)
    digest = hashlib.sha256(NON_KERNEL).hexdigest()
    error("path_invalid", lambda: snapshot.create(NON_KERNEL, digest))
    held_parent = snapshot._parent_fd
    parent.chmod(0o700)
    error("session_consumed", lambda: snapshot.create(NON_KERNEL, digest))
    assert snapshot._parent_fd == held_parent
    snapshot.cleanup()
    with pytest.raises(OSError):
        os.fstat(held_parent)


@POSIX
def test_backend_cleanup_cannot_clear_new_foreign_state(tmp_path):
    """Once cleanup finishes, a second call cannot erase a later foreign inventory."""
    root, parent, native, backend, evidence = context(tmp_path)
    backend.load(evidence, str(root))
    backend.cleanup()
    backend.cleanup()
    native.pool = [("foreign-after-cleanup", "TEXT", "")]
    error("cleanup_failed", backend.cleanup)
    assert native.calls.count("clear") == 1
    assert native.pool == [("foreign-after-cleanup", "TEXT", "")]


@POSIX
def test_directory_descriptor_handoff_failure_closes_child(tmp_path, monkeypatch):
    """A close error after opening a child must not leak that child's descriptor."""
    original_open, original_close = os.open, os.close
    opened, closed = [], []

    def open_fd(*args, **kwargs):
        """Track directory descriptors without changing their normal semantics."""
        fd = original_open(*args, **kwargs)
        opened.append(fd)
        return fd

    def close_fd(fd):
        """Inject a reported close failure after closing the first actual descriptor."""
        original_close(fd)
        closed.append(fd)
        if len(closed) == 1:
            raise OSError("PRIVATE descriptor close diagnostic")

    monkeypatch.setattr(operational.os, "open", open_fd)
    monkeypatch.setattr(operational.os, "close", close_fd)
    monkeypatch.setattr(operational, "require_secure_platform", lambda: None)
    error("path_invalid", lambda: operational._directory(str(tmp_path.resolve())))
    assert len(opened) == 2
    assert sorted(closed) == sorted(opened)


def replace_scratch_parent(parent, snapshot_path):
    """Retain the owned directory but replace its native pathname with test bytes."""
    displaced = parent.with_name("displaced-scratch")
    parent.rename(displaced)
    parent.mkdir(mode=0o700)
    shadow = parent / Path(snapshot_path).parent.name
    shadow.mkdir(mode=0o700)
    foreign = shadow / "kernel.tls"
    foreign.write_bytes(b"FOREIGN SOFTWARE TEST BYTES; NOT A KERNEL")
    return displaced, foreign


@POSIX
def test_snapshot_verification_binds_native_path_to_owned_parent(tmp_path):
    """Held descriptors cannot vouch for a different native-path scratch directory."""
    parent = tmp_path.resolve() / "scratch"
    parent.mkdir(mode=0o700)
    snapshot = _PrivateSnapshot(parent)
    path = snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())
    displaced, foreign = replace_scratch_parent(parent, path)
    error("integrity_mismatch", snapshot.verify)
    snapshot.cleanup()
    assert snapshot.removed() and list(displaced.iterdir()) == []
    assert foreign.read_bytes() == b"FOREIGN SOFTWARE TEST BYTES; NOT A KERNEL"


@POSIX
@pytest.mark.parametrize("mode", [0o755, 0o770, 0o777], ids=["readable", "group-write", "public"])
def test_snapshot_parent_permissions_are_rechecked(tmp_path, mode):
    """The scratch parent must remain private throughout its lifetime."""
    parent = tmp_path.resolve() / "scratch"
    parent.mkdir(mode=0o700)
    snapshot = _PrivateSnapshot(parent)
    snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())
    parent.chmod(mode)
    error("path_invalid", snapshot.verify)
    snapshot.cleanup()
    assert snapshot.removed() and list(parent.iterdir()) == []


@POSIX
@pytest.mark.parametrize("point", ["before-load", "during-load", "before-convert", "after-convert"])
def test_relocated_scratch_never_returns_worker_success(tmp_path, point):
    """Detect persistent namespace drift at each native boundary and clean only owned files."""
    root, parent, native, backend, evidence = context(tmp_path)
    replacements = []

    def replace():
        replacements.append(replace_scratch_parent(parent, backend._snapshot.path))

    if point == "before-load":
        original = backend._snapshot.create

        def create(data, expected):
            path = original(data, expected)
            replace()
            return path

        backend._snapshot.create = create
    elif point == "during-load":
        original = native.furnsh

        def load(path):
            original(path)
            replace()

        native.furnsh = load
    else:
        original = native.str2et
        if point == "before-convert":
            load = backend.load

            def loaded(*args):
                path = load(*args)
                replace()
                return path

            backend.load = loaded
        else:

            def convert(value):
                result = original(value)
                replace()
                return result

            native.str2et = convert
    status, responses = serve(root, backend, evidence)
    assert status == 1 and responses[-1].code == "integrity_mismatch"
    assert all(item.type != "converted" for item in responses)
    assert native.pool == [] and backend.snapshot_removed()
    if point == "before-load":
        assert "load" not in native.calls
    if point in {"before-load", "during-load", "before-convert"}:
        assert not any(isinstance(call, tuple) for call in native.calls)
    displaced, foreign = replacements[0]
    assert list(displaced.iterdir()) == [] and foreign.exists()


@POSIX
@pytest.mark.parametrize("mutation", ["approval", "runtime", "snapshot"])
def test_load_rechecks_state_before_accepting_native_delegation(tmp_path, mutation):
    """A native-double callback cannot change prerequisites and still finish load."""
    root, parent, native, backend, evidence = context(tmp_path)
    original = native.furnsh

    def load(path):
        original(path)
        if mutation == "approval":
            (root / "approval.json").write_bytes(b"PRIVATE changed record")
        elif mutation == "runtime":
            native.mode = "identity"
        else:
            Path(path).write_bytes(b"PRIVATE changed non-kernel bytes")

    native.furnsh = load
    code = "runtime_identity_mismatch" if mutation == "runtime" else "integrity_mismatch"
    error(code, lambda: backend.load(evidence, str(root)))
    error("session_consumed", lambda: backend.convert("1999-01-01T00:00:00.000000Z"))
    backend.cleanup()
    assert native.pool == [] and list(parent.iterdir()) == []


@POSIX
@pytest.mark.parametrize("mutation", ["missing", "symlink", "ancestor-git", "child-symlink"])
def test_snapshot_location_traversal_rejects_changed_namespace(tmp_path, mutation):
    """Descriptor contents cannot excuse newly unsafe or unreachable path components."""
    parent = tmp_path.resolve() / "scratch"
    parent.mkdir(mode=0o700)
    snapshot = _PrivateSnapshot(parent)
    path = Path(snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest()))
    if mutation in {"missing", "symlink"}:
        displaced = parent.with_name("displaced")
        parent.rename(displaced)
        if mutation == "symlink":
            parent.symlink_to(displaced, target_is_directory=True)
    elif mutation == "ancestor-git":
        (parent.parent / ".git").write_text("SOFTWARE TEST MARKER ONLY")
    else:
        displaced = path.parent.with_name("displaced-child")
        path.parent.rename(displaced)
        path.parent.symlink_to(displaced, target_is_directory=True)
    code = "integrity_mismatch" if mutation == "child-symlink" else "path_invalid"
    error(code, snapshot.verify)
    if mutation == "child-symlink":
        error("cleanup_failed", snapshot.cleanup)
        assert (displaced / "kernel.tls").read_bytes() == NON_KERNEL
        assert path.parent.is_symlink()
    else:
        snapshot.cleanup()
        assert snapshot.removed()


@POSIX
def test_snapshot_rechecks_location_after_reading_owned_bytes(tmp_path, monkeypatch):
    """Namespace replacement during hashing must not escape the final location check."""
    parent = tmp_path.resolve() / "scratch"
    parent.mkdir(mode=0o700)
    snapshot = _PrivateSnapshot(parent)
    path = snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())
    original = operational._lsk_bytes
    replacements = []

    def check(data, expected):
        original(data, expected)
        replacements.append(replace_scratch_parent(parent, path))

    monkeypatch.setattr(operational, "_lsk_bytes", check)
    error("integrity_mismatch", snapshot.verify)
    snapshot.cleanup()
    displaced, foreign = replacements[0]
    assert list(displaced.iterdir()) == [] and foreign.exists()


@POSIX
def test_load_checks_location_after_approval_refresh(tmp_path):
    """A metadata-read callback cannot invalidate an earlier snapshot check unnoticed."""
    root, parent, native, backend, evidence = context(tmp_path)
    original = backend._refresh
    calls = []

    def refresh(record):
        checked = original(record)
        calls.append(checked)
        if len(calls) == 2:
            replace_scratch_parent(parent, backend._snapshot.path)
        return checked

    backend._refresh = refresh
    status, responses = serve(root, backend, evidence)
    assert status == 1 and responses[-1].code == "integrity_mismatch"
    assert "load" not in native.calls
    assert native.pool == [] and backend.snapshot_removed()


@POSIX
@pytest.mark.parametrize("point", ["stat", "close"])
def test_location_check_failure_closes_temporary_descriptor(tmp_path, monkeypatch, point):
    """Filesystem exceptions are sanitized and the newly reopened descriptor is released."""
    parent = tmp_path.resolve() / "scratch"
    parent.mkdir(mode=0o700)
    snapshot = _PrivateSnapshot(parent)
    snapshot.create(NON_KERNEL, hashlib.sha256(NON_KERNEL).hexdigest())
    original_directory, original_stat, original_close = operational._directory, os.fstat, os.close
    temporary = []

    def directory(path):
        fd = original_directory(path)
        temporary.append(fd)
        return fd

    def stat_fd(fd):
        if point == "stat" and temporary and fd == temporary[-1]:
            raise OSError("PRIVATE namespace stat diagnostic")
        return original_stat(fd)

    def close_fd(fd):
        original_close(fd)
        if point == "close" and temporary and fd == temporary[-1]:
            raise OSError("PRIVATE namespace close diagnostic")

    with monkeypatch.context() as patch:
        patch.setattr(operational, "_directory", directory)
        patch.setattr(operational.os, "fstat", stat_fd)
        patch.setattr(operational.os, "close", close_fd)
        error("integrity_mismatch", snapshot.verify)
    assert len(temporary) == 1
    with pytest.raises(OSError):
        os.fstat(temporary[0])
    snapshot.cleanup()
    assert snapshot.removed()
