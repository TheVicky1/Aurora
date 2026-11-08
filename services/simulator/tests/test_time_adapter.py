"""Protocol/containment tests with arbitrary backend doubles, never SPICE conversions."""

from __future__ import annotations

import io
import json
import math
import os
import struct
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from simulator.ephemeris import manifests, runtime, time_adapter
from simulator.ephemeris.manifests import RuntimeRequirement
from simulator.ephemeris.runtime import KernelTimeError
from simulator.ephemeris.time_adapter import SpiceTimeSession, normalize_utc_datetime, utc_to_et
from tests.test_kernel_manifest import make_context, verified_context

POSIX_WORKER = pytest.mark.skipif(
    os.name != "posix", reason="Requires the supported POSIX session/subprocess-pipe boundary"
)


class FoldTimezone(tzinfo):
    """Deterministic repeated-hour offset fixture without a host timezone database."""

    def utcoffset(self, value):
        """Represent the two explicit offsets of the synthetic repeated hour."""
        return timedelta(hours=-4 - value.fold)

    def dst(self, value):
        """No external daylight-saving database is needed for this offset fixture."""
        return timedelta(0)


class SafeBackend:
    """In-memory inventory and arbitrary numeric token; not a time-conversion oracle."""

    def __init__(self, mode="ok"):
        self.mode = mode
        self.pool = ()
        self.cleaned = False

    def identity(self):
        """Report a fictitious matching identity for software state-machine tests."""
        if self.mode == "missingruntime":
            raise KernelTimeError("runtime_unavailable")
        return RuntimeRequirement(
            binding="spiceypy",
            binding_version="8.3.0",
            toolkit_version="other" if self.mode == "identity" else "CSPICE_N0067",
        )

    def inventory(self):
        """Expose controlled inventory mutations without any native/kernel calls."""
        if self.mode == "initialpool":
            return (("foreign", "TEXT", ""),)
        return self.pool

    def load(self, evidence, root):
        """Simulate loading only: no file read, copy, snapshot or kernel operation."""
        self.pool = (("virtual-snapshot-not-a-file", "TEXT", ""),)
        if self.mode == "partialload":
            raise RuntimeError("private backend text must never escape")
        if self.mode == "loadinventory":
            self.pool += (("foreign", "TEXT", ""),)
        if self.mode in {"hangconvert", "ignoreterminate"}:
            time.sleep(60)
        return "virtual-snapshot-not-a-file"

    def convert(self, value):
        """Return -123.25 solely to exercise negative finite output transport."""
        if self.mode == "backendexception":
            raise RuntimeError("private path and secret must never escape")
        if self.mode == "nan":
            return math.nan
        if self.mode == "inf":
            return math.inf
        if self.mode == "integer":
            return 1
        if self.mode == "afterpool":
            self.pool += (("foreign", "TEXT", ""),)
        return -123.25

    def cleanup(self):
        """Clear the fake inventory or simulate cleanup failure."""
        self.cleaned = True
        if self.mode == "cleanup":
            raise RuntimeError("cleanup error")
        self.pool = ()
        if self.mode == "dirtycleanup":
            self.pool = (("leftover", "TEXT", ""),)

    def snapshot_removed(self):
        """A false flag tests withholding output after failed fake snapshot cleanup."""
        return self.mode != "snapshot"


def requests(root, trusted, value="1999-01-01T00:00:00.123456Z"):
    """Build a valid single-use transcript with independently generated request IDs."""
    sid = str(uuid4())
    return [
        runtime.envelope(
            sid,
            "initialize",
            manifest_path="/software-test/manifest.json",
            kernel_root="/software-test",
            trusted_approval=trusted,
        ),
        runtime.envelope(sid, "convert", utc_datetime=value),
        runtime.envelope(sid, "shutdown"),
    ]


def transcript(messages, backend, *, root):
    """Exercise the state machine portably; metadata and backend calls are pure doubles."""
    reader = io.BytesIO(b"".join(runtime.encode_message(m) for m in messages))
    writer = io.BytesIO()
    evidence = verified_context(root, messages[0].trusted_approval, now=datetime.now(UTC))
    with patch.object(runtime, "verify_declarations", return_value=evidence):
        status = runtime._serve(reader, writer, backend)
    writer.seek(0)
    result = []
    while writer.tell() < len(writer.getvalue()):
        result.append(runtime._read_frame(writer))
    return status, result


def session(root, trusted):
    """Use only fixed application paths and independently supplied trust configuration."""
    return SpiceTimeSession(
        manifest_path=root / "manifest.json", kernel_root=root, trusted_approval=trusted
    )


def install_child(monkeypatch, mode):
    """Replace process launch only in tests; production has no fake-backend option."""
    original = subprocess.Popen
    processes = []
    root = Path(__file__).resolve().parents[1]
    prelude = f"import sys;sys.path[:0]={[str(root / 'src'), str(root)]!r};"
    script = prelude + (
        "from simulator.ephemeris import runtime;from tests.test_time_adapter import SafeBackend;"
    )
    if mode == "hangstart":
        script += "import time;time.sleep(60)"
    elif mode == "crashstart":
        script += "sys.exit(31)"
    elif mode == "oversize":
        script += "sys.stdout.buffer.write((65537).to_bytes(4,'big'));sys.stdout.buffer.flush()"
    elif mode == "wrongid":
        script += (
            "m=runtime._read_frame(sys.stdin.buffer);"
            "runtime._write_frame(sys.stdout.buffer,runtime.Ready("
            "protocol_version=1,session_id=m.session_id,request_id=str(runtime.uuid4()),"
            "type='ready',binding='spiceypy',binding_version='8.3.0',"
            "toolkit_version='CSPICE_N0067',initial_kernel_count=0))"
        )
    else:
        if mode == "ignoreterminate":
            script += "import signal;signal.signal(signal.SIGTERM,signal.SIG_IGN);"
        if mode in {"hangshutdown", "trailing", "badexit", "provenance"}:
            script += (
                "original=runtime._write_frame\n"
                "def changed(writer,message):\n"
                f" if {mode!r}=='hangshutdown' and message.type=='stopped':\n"
                "  import time;time.sleep(60)\n"
                f" if {mode!r}=='provenance' and message.type=='converted':\n"
                "  message=message.model_copy(update={'provenance':message.provenance.model_copy("
                "update={'kernel_sha256':'f'*64})})\n"
                " original(writer,message)\n"
                "runtime._write_frame=changed\n"
            )
        script += (
            f"status=runtime._serve(sys.stdin.buffer,sys.stdout.buffer,SafeBackend({mode!r}));"
        )
        if mode == "trailing":
            script += "sys.stdout.buffer.write(b'extra');sys.stdout.buffer.flush();"
        if mode == "badexit":
            script += "sys.exit(7)"
        else:
            script += "sys.exit(status)"

    def launch(command, **kwargs):
        """Launch the selected safe test worker and track it for reaping checks."""
        assert command[0] == sys.executable
        assert command[1:3] == ["-I", "-c"]
        process = original([sys.executable, "-I", "-c", script], **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(runtime.subprocess, "Popen", launch)
    return processes


def test_worker_transcript_preserves_negative_token_and_exact_provenance(tmp_path):
    """Transport a negative double token with exact matched provenance."""
    root, _, _, trusted, now = make_context(tmp_path)
    backend = SafeBackend()
    status, messages = transcript(requests(root, trusted), backend, root=root)
    assert status == 0
    assert [m.type for m in messages] == ["ready", "converted", "stopped"]
    assert messages[1].et_seconds == -123.25  # Arbitrary test token, not an ET reference.
    assert messages[1].provenance == runtime._provenance(
        verified_context(root, trusted, now=now), backend.identity()
    )
    assert backend.cleaned and backend.pool == ()


@pytest.mark.parametrize(
    "mode,code",
    [
        ("missingruntime", "runtime_unavailable"),
        ("identity", "runtime_identity_mismatch"),
        ("initialpool", "kernel_pool_contaminated"),
        ("partialload", "kernel_load_failed"),
        ("loadinventory", "kernel_pool_contaminated"),
        ("afterpool", "kernel_pool_contaminated"),
        ("backendexception", "conversion_failed"),
        ("nan", "nonfinite_result"),
        ("inf", "nonfinite_result"),
        ("integer", "nonfinite_result"),
        ("cleanup", "cleanup_failed"),
        ("dirtycleanup", "cleanup_failed"),
        ("snapshot", "cleanup_failed"),
    ],
)
def test_worker_withholds_result_on_every_backend_failure(tmp_path, mode, code):
    """Withhold conversion output after backend or containment failures."""
    root, _, _, trusted, _ = make_context(tmp_path)
    backend = SafeBackend(mode)
    status, messages = transcript(requests(root, trusted), backend, root=root)
    assert status == 1
    assert messages[-1].code == code
    assert all(m.type != "converted" for m in messages)
    assert "private" not in messages[-1].message
    if mode not in {"missingruntime", "identity", "initialpool"}:
        assert backend.cleaned


@pytest.mark.parametrize(
    "mutation", ["wrong_session", "duplicate_request", "wrong_phase", "stopid"]
)
def test_worker_rejects_replay_and_out_of_order_requests(tmp_path, mutation):
    """Reject wrong-session, replayed and out-of-order worker messages."""
    root, _, _, trusted, _ = make_context(tmp_path)
    messages = requests(root, trusted)
    if mutation == "wrong_session":
        messages[1] = messages[1].model_copy(update={"session_id": str(uuid4())})
    elif mutation == "duplicate_request":
        messages[1] = messages[1].model_copy(update={"request_id": messages[0].request_id})
    elif mutation == "stopid":
        messages[2] = messages[2].model_copy(update={"request_id": messages[1].request_id})
    else:
        messages[1] = messages[2]
    status, responses = transcript(messages, SafeBackend(), root=root)
    assert status == 1 and responses[-1].code == "worker_protocol_error"


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x00",
        struct.pack(">I", 0),
        struct.pack(">I", 65537),
        struct.pack(">I", 10) + b"{}",
        struct.pack(">I", 2) + b"[]",
    ],
)
def test_worker_rejects_incomplete_and_oversized_frames(data):
    """Reject invalid length prefixes and truncated worker frames."""
    with pytest.raises(KernelTimeError) as caught:
        runtime._read_frame(io.BytesIO(data))
    assert caught.value.code == "worker_protocol_error"


@pytest.mark.parametrize(
    "mutation",
    [
        {"protocol_version": True},
        {"protocol_version": 1.0},
        {"protocol_version": 2},
        {"session_id": "bad"},
        {"request_id": "A" * 36},
        {"extra": 1},
        {"type": "unknown"},
        {"utc_datetime": "2000-01-01T00:00:00Z"},
        {"utc_datetime": "2016-12-31T23:59:60.000000Z"},
        {"utc_datetime": "2000-01-01T00:00:00.000000+00:00"},
    ],
)
def test_wire_messages_have_exact_types_and_no_ambiguous_time_formats(mutation):
    """Reject noncanonical protocol types, identifiers and UTC timestamps."""
    message = runtime.envelope(str(uuid4()), "convert", utc_datetime="1999-01-01T00:00:00.000000Z")
    data = message.model_dump()
    data.update(mutation)
    with pytest.raises(KernelTimeError) as caught:
        runtime.decode_message(json.dumps(data).encode())
    assert caught.value.code == "worker_protocol_error"


@pytest.mark.parametrize("value", [None, "2000-01-01", 0, datetime(2000, 1, 1)])
@POSIX_WORKER
def test_invalid_inputs_consume_session_and_never_spawn(tmp_path, monkeypatch, value):
    """Consume invalid attempts without launching a child process."""
    root, _, _, trusted, _ = make_context(tmp_path)
    monkeypatch.setattr(runtime.WorkerClient, "start", lambda _: pytest.fail("must not spawn"))
    current = session(root, trusted)
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(value, session=current)
    assert caught.value.code == "invalid_input"
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=current)
    assert caught.value.code == "session_consumed"


@POSIX_WORKER
def test_missing_trust_is_unavailable_and_cannot_be_self_declared(tmp_path):
    """Reject a session without independently supplied trust configuration."""
    current = session(tmp_path.resolve(), None)
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=current)
    assert caught.value.code == "approval_missing"


def test_invalid_session_and_normalization_overflow():
    """Reject invalid sessions and datetime normalization overflow."""
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=None)
    assert caught.value.code == ("invalid_input" if os.name == "posix" else "runtime_unavailable")
    value = datetime.min.replace(tzinfo=timezone(timedelta(hours=1)))
    with pytest.raises(KernelTimeError) as caught:
        normalize_utc_datetime(value)
    assert caught.value.code == "invalid_input"


@pytest.mark.parametrize("offset", [0, 5.5, -7])
@POSIX_WORKER
def test_actual_child_protocol_preserves_utc_offset_microseconds_and_prej2000(
    tmp_path,
    monkeypatch,
    offset,
):
    """Preserve valid input offsets and microseconds across a real child."""
    root, _, _, trusted, _ = make_context(tmp_path)
    processes = install_child(monkeypatch, "ok")
    utc = datetime(1999, 1, 1, 0, 0, 0, 123456, tzinfo=UTC)
    value = utc.astimezone(timezone(timedelta(hours=offset)))
    result = utc_to_et(value, session=session(root, trusted))
    assert result.utc_datetime == utc
    assert result.input_datetime.utcoffset() == value.utcoffset()
    assert result.et_seconds == -123.25  # Transport-only arbitrary double value.
    assert result.time_scale == "TDB" and result.epoch == "J2000"
    assert result.provenance.scientific_validation_status == "not_established_by_this_conversion"
    json.dumps(result.model_dump(mode="json"), allow_nan=False)
    assert len(processes) == 1 and processes[0].poll() == 0


@pytest.mark.parametrize(
    "mode,code",
    [
        ("crashstart", "worker_crashed"),
        ("oversize", "worker_protocol_error"),
        ("wrongid", "worker_protocol_error"),
        ("identity", "runtime_identity_mismatch"),
        ("provenance", "worker_protocol_error"),
        ("badexit", "worker_crashed"),
        ("trailing", "worker_protocol_error"),
    ],
)
@POSIX_WORKER
def test_actual_child_bad_responses_never_return_a_result(tmp_path, monkeypatch, mode, code):
    """Reject malformed child responses, altered provenance and failed exits."""
    root, _, _, trusted, _ = make_context(tmp_path)
    processes = install_child(monkeypatch, mode)
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=session(root, trusted))
    assert caught.value.code == code
    assert processes and all(p.poll() is not None for p in processes)


@pytest.mark.parametrize("mode", ["hangstart", "hangconvert", "hangshutdown", "ignoreterminate"])
@POSIX_WORKER
def test_actual_worker_timeouts_kill_and_reap_without_provisional_success(
    tmp_path, monkeypatch, mode
):
    """Bound stalled workers and reap them without releasing a result."""
    root, _, _, trusted, _ = make_context(tmp_path)
    processes = install_child(monkeypatch, mode)
    monkeypatch.setattr(runtime, "TERMINATION_GRACE", 0.1)
    if mode == "hangstart":
        monkeypatch.setattr(runtime, "STARTUP_TIMEOUT", 0.05)
    elif mode == "hangshutdown":
        monkeypatch.setattr(runtime, "SHUTDOWN_TIMEOUT", 0.1)
    else:
        monkeypatch.setattr(runtime, "CONVERSION_TIMEOUT", 0.1)
    start = time.monotonic()
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=session(root, trusted))
    assert caught.value.code == "worker_timeout"
    assert time.monotonic() - start < 8
    assert processes and all(p.poll() is not None for p in processes)


def test_simultaneous_attempts_cannot_reuse_a_session():
    """Allow exactly one concurrent caller to consume a session."""
    current = runtime.SingleUse()

    def attempt(_):
        """Attempt concurrent consumption and retain the stable outcome."""
        try:
            current.consume()
            return "consumed"
        except KernelTimeError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(attempt, range(32)))
    assert results.count("consumed") == 1
    assert results.count("session_consumed") == 31


@POSIX_WORKER
def test_production_worker_remains_unavailable_even_for_matching_synthetic_records(tmp_path):
    """Keep matching synthetic metadata from enabling production science."""
    root, _, _, trusted, _ = make_context(tmp_path)
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=session(root, trusted))
    assert caught.value.code == "scientific_evidence_unavailable"


def test_production_backend_cannot_load_or_convert_and_never_creates_snapshots():
    """Keep production loading, conversion and snapshots unavailable."""
    backend = runtime._UnavailableBackend()
    for action in (lambda: backend.load(None, "/unused"), lambda: backend.convert("unused")):
        with pytest.raises(KernelTimeError) as caught:
            action()
        assert caught.value.code == (
            "scientific_evidence_unavailable" if os.name == "posix" else "runtime_unavailable"
        )
    assert backend.snapshot_removed() is True


@POSIX_WORKER
def test_native_import_and_runtime_identity_errors_are_controlled(monkeypatch):
    """Sanitize missing native-runtime failures into a stable error."""

    def missing(_):
        """Simulate a missing binding without exposing private import details."""
        raise ImportError("private error")

    monkeypatch.setattr(runtime.importlib, "import_module", missing)
    with pytest.raises(KernelTimeError) as caught:
        runtime._UnavailableBackend().identity()
    assert caught.value.code == "runtime_unavailable"


def test_failed_containment_is_not_swallowed(monkeypatch):
    """Report a worker that cannot be confirmed terminated."""

    class Process:
        stdin = io.BytesIO()
        stdout = io.BytesIO()

        def poll(self):
            return None

        def terminate(self):
            pass

        def kill(self):
            pass

        def wait(self, *, timeout):
            raise subprocess.TimeoutExpired("fake", timeout)

    client = runtime.WorkerClient()
    client.process = Process()
    with pytest.raises(KernelTimeError) as caught:
        client.close()
    assert caught.value.code == "worker_termination_failed"
    assert client.process.stdin.closed and client.process.stdout.closed


def test_trailing_worker_requests_are_rejected_even_after_shutdown_ack(tmp_path):
    """Reject trailing requests after the shutdown acknowledgement."""
    root, _, _, trusted, _ = make_context(tmp_path)
    messages = requests(root, trusted)
    status, responses = transcript(messages + [messages[-1]], SafeBackend(), root=root)
    assert status == 1
    assert responses[-1].code == "worker_protocol_error"


def test_bool_zero_and_integer_cleanup_acknowledgements_are_not_accepted():
    """Reject boolean counts and integer substitutes for cleanup flags."""
    common = dict(protocol_version=1, session_id=str(uuid4()), request_id=str(uuid4()))
    candidates = [
        dict(
            common,
            type="ready",
            binding="spiceypy",
            binding_version="8.3.0",
            toolkit_version="CSPICE_N0067",
            initial_kernel_count=False,
        ),
        dict(common, type="stopped", kernel_count=0, snapshot_removed=1),
    ]
    for candidate in candidates:
        with pytest.raises(KernelTimeError) as caught:
            runtime.decode_message(json.dumps(candidate).encode())
        assert caught.value.code == "worker_protocol_error"


@POSIX_WORKER
def test_native_identity_mismatch_is_not_reported_as_valid_runtime(monkeypatch):
    """Reject an installed binding with an unapproved version."""

    class WrongBinding:
        __version__ = "0.0.0"

        @staticmethod
        def tkvrsn(_):
            return "other"

    monkeypatch.setattr(runtime.importlib, "import_module", lambda _: WrongBinding())
    with pytest.raises(KernelTimeError) as caught:
        runtime._UnavailableBackend().identity()
    assert caught.value.code == "runtime_identity_mismatch"


@POSIX_WORKER
def test_production_conversion_does_not_inspect_or_copy_kernel_bytes(tmp_path, monkeypatch):
    """Stop production conversion before kernel inspection or copying."""
    root, _, _, trusted, _ = make_context(tmp_path)
    (root / "synthetic.tls").unlink()
    before = set(root.iterdir())
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=session(root, trusted))
    assert caught.value.code == "scientific_evidence_unavailable"
    assert set(root.iterdir()) == before


def test_unicode_and_recursive_protocol_payloads_are_controlled():
    """Reject malformed Unicode, recursive JSON and nonfinite payloads."""
    for payload in [b"\xff", b'{"x":1,"x":2}', b'{"x":1e999}', b'{"x":' + b"[" * 1500]:
        with pytest.raises(KernelTimeError) as caught:
            runtime.decode_message(payload)
        assert caught.value.code == "worker_protocol_error"


def test_broken_timezone_object_cannot_leak_an_uncontrolled_error():
    """Sanitize exceptions from a caller-supplied timezone implementation."""

    class BrokenTimezone(tzinfo):
        def utcoffset(self, value):
            raise RuntimeError("private caller error")

    with pytest.raises(KernelTimeError) as caught:
        normalize_utc_datetime(datetime(2000, 1, 1, tzinfo=BrokenTimezone()))
    assert caught.value.code == "invalid_input"


def test_cleanup_failure_overrides_an_earlier_conversion_error(tmp_path):
    """Prioritize failed cleanup over an earlier backend conversion error."""

    class BrokenTwice(SafeBackend):
        def convert(self, value):
            raise RuntimeError("conversion failure")

        def cleanup(self):
            raise RuntimeError("cleanup failure")

    root, _, _, trusted, _ = make_context(tmp_path)
    status, responses = transcript(requests(root, trusted), BrokenTwice(), root=root)
    assert status == 1 and responses[-1].code == "cleanup_failed"
    assert all(m.type != "converted" for m in responses)


@POSIX_WORKER
def test_unexpected_transport_error_is_controlled_and_process_is_closed(tmp_path, monkeypatch):
    """Sanitize unexpected transport errors and still close the client."""
    closed = []

    class BrokenTransport(runtime.WorkerClient):
        def start(self):
            raise OSError("private transport error")

        def close(self):
            closed.append(True)

    root, _, _, trusted, _ = make_context(tmp_path)
    monkeypatch.setattr(runtime, "WorkerClient", BrokenTransport)
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=session(root, trusted))
    assert caught.value.code == "worker_protocol_error"
    assert closed == [True]


@pytest.mark.parametrize("fold", [0, 1])
@POSIX_WORKER
def test_repeated_local_hour_preserves_the_selected_utc_instant(tmp_path, monkeypatch, fold):
    """Both DST folds are valid aware inputs and must survive result validation."""
    root, _, _, trusted, _ = make_context(tmp_path)
    processes = install_child(monkeypatch, "ok")
    value = datetime(2026, 11, 1, 1, 30, 0, 123456, tzinfo=ZoneInfo("America/New_York"), fold=fold)
    result = utc_to_et(value, session=session(root, trusted))
    assert result.utc_datetime == value.astimezone(UTC)
    assert result.utc_datetime.hour == 5 + fold
    assert result.input_datetime.fold == fold
    assert result.input_datetime.utcoffset() == value.utcoffset()
    assert all(p.poll() == 0 for p in processes)


def test_result_still_rejects_a_different_utc_instant_during_a_repeated_hour(tmp_path):
    """UTC normalization must not weaken the guard against an altered instant."""
    from pydantic import ValidationError

    from simulator.ephemeris.time_adapter import TimeConversionResult

    root, _, _, trusted, now = make_context(tmp_path)
    evidence = verified_context(root, trusted, now=now)
    value = datetime(2026, 11, 1, 1, 30, tzinfo=FoldTimezone(), fold=1)
    with pytest.raises(ValidationError, match="input instant mismatch"):
        TimeConversionResult(
            input_datetime=value,
            utc_datetime=value.astimezone(UTC) - timedelta(hours=1),
            et_seconds=-123.25,
            provenance=runtime._provenance(evidence, evidence.manifest.runtime),
        )


@pytest.mark.parametrize("value", [None, "2000-01-01", 0, datetime(2000, 1, 1)])
def test_pure_datetime_validation_is_portable(value):
    """Reject invalid UTC inputs independently of the operational host platform."""
    with pytest.raises(KernelTimeError) as caught:
        normalize_utc_datetime(value)
    assert caught.value.code == "invalid_input"


@pytest.mark.parametrize("offset", [0, 5.5, -7])
@pytest.mark.parametrize("fold", [0, 1])
def test_pure_utc_normalization_and_result_validation_need_no_posix_runtime(tmp_path, offset, fold):
    """Exercise offsets, repeated hours and microseconds even on Windows."""
    from simulator.ephemeris.time_adapter import TimeConversionResult

    root, _, _, trusted, now = make_context(tmp_path)
    evidence = verified_context(root, trusted, now=now)
    original = datetime(2026, 11, 1, 1, 30, 0, 123456, tzinfo=FoldTimezone(), fold=fold)
    utc = normalize_utc_datetime(original)
    assert utc.hour == 5 + fold
    assert utc.microsecond == 123456
    equivalent = utc.astimezone(timezone(timedelta(hours=offset)))
    assert normalize_utc_datetime(equivalent) == utc
    result = TimeConversionResult(
        input_datetime=original,
        utc_datetime=utc,
        et_seconds=-123.25,
        provenance=runtime._provenance(evidence, evidence.manifest.runtime),
    )
    assert result.input_datetime.fold == fold


def test_non_posix_public_entry_fails_before_paths_files_or_worker_calls(monkeypatch):
    """Native Windows paths and absent POSIX APIs must never reach operational code."""

    def forbidden(*args, **kwargs):
        raise AssertionError("operational primitive must not be touched")

    class UninterpretablePath:
        def __fspath__(self):
            raise NotImplementedError("private platform details")

    monkeypatch.setattr(manifests, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(time_adapter, "os", SimpleNamespace(fspath=forbidden))
    monkeypatch.setattr(manifests, "absolute_components", forbidden)
    monkeypatch.setattr(manifests, "read_local", forbidden)
    monkeypatch.setattr(runtime.subprocess, "Popen", forbidden)
    for path in ("C:\\private\\manifest.json", UninterpretablePath()):
        with pytest.raises(KernelTimeError) as caught:
            utc_to_et(
                datetime.now(UTC),
                session=SpiceTimeSession(
                    manifest_path=path,
                    kernel_root="C:\\private\\kernels",
                    trusted_approval=None,
                ),
            )
        assert type(caught.value) is KernelTimeError
        assert caught.value.code == "runtime_unavailable"
        assert str(caught.value) == "runtime_unavailable"
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=None)
    assert caught.value.code == "runtime_unavailable"


@pytest.mark.parametrize(
    "entry",
    [
        "read_local",
        "verify_declarations",
        "verify_local_identity",
        "worker_start",
        "worker_transfer",
        "worker_finish",
        "worker_main",
        "backend_identity",
        "backend_inventory",
    ],
)
def test_direct_operational_entries_fail_closed_without_any_posix_attributes(monkeypatch, entry):
    """Missing platform attributes cannot escape as AttributeError or raw OS errors."""
    original_reader = manifests.read_local
    monkeypatch.setattr(manifests, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(runtime, "os", SimpleNamespace())
    client = runtime.WorkerClient()
    backend = runtime._UnavailableBackend()
    calls = {
        "read_local": lambda: original_reader("C:\\private", limit=10, missing="manifest_missing"),
        "verify_declarations": lambda: manifests.verify_declarations(None, None, now=None),
        "verify_local_identity": lambda: manifests.verify_local_identity(None, None),
        "worker_start": client.start,
        "worker_transfer": lambda: client._transfer(read=True, size=1, deadline=0),
        "worker_finish": lambda: client.finish(deadline=0),
        "worker_main": runtime.worker_main,
        "backend_identity": backend.identity,
        "backend_inventory": backend.inventory,
    }
    with pytest.raises(KernelTimeError) as caught:
        calls[entry]()
    assert type(caught.value) is KernelTimeError
    assert caught.value.code == "runtime_unavailable"


def test_unsupported_attempt_consumes_an_existing_session_without_touching_configuration(
    monkeypatch,
):
    """An unsupported attempt cannot leak errors or allow an admitted session's reuse."""
    current = object.__new__(SpiceTimeSession)
    runtime.SingleUse.__init__(current)
    monkeypatch.setattr(manifests, "os", SimpleNamespace(name="nt"))
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=current)
    assert caught.value.code == "runtime_unavailable"
    with pytest.raises(KernelTimeError) as caught:
        utc_to_et(datetime.now(UTC), session=current)
    assert caught.value.code == "session_consumed"
