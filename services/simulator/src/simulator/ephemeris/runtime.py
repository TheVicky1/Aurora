"""Bounded single-use worker protocol with a deliberately unavailable science backend.

Issue #18 permits software lifecycle testing, not kernel use. There is intentionally
no furnsh/str2et, kernel snapshot implementation, environment switch or operational
backend registration in this module. Kernel custody #19 and reference #20 remain gates.
"""

from __future__ import annotations

import importlib
import json
import math
import os
import selectors
import struct
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, BinaryIO, Literal, Protocol, get_args
from uuid import UUID, uuid4

from pydantic import Field, ValidationError, field_validator

from simulator.ephemeris.manifests import (
    SHA256,
    BoundaryFailure,
    Identifier,
    Reference,
    RuntimeRequirement,
    StrictModel,
    TrustedApprovalConfiguration,
    VerifiedDeclarations,
    Version,
    absolute_components,
    require_secure_platform,
    strict_json,
    utc_timestamp,
    verify_declarations,
)

STARTUP_TIMEOUT = 10.0
CONVERSION_TIMEOUT = 10.0
SHUTDOWN_TIMEOUT = 2.0
TERMINATION_GRACE = 1.0
FINAL_REAP_TIMEOUT = 1.0
MAX_MESSAGE_BYTES = 65_536

KernelTimeErrorCode = Literal[
    "invalid_input",
    "manifest_missing",
    "manifest_invalid",
    "schema_unsupported",
    "path_invalid",
    "kernel_missing",
    "integrity_mismatch",
    "approval_missing",
    "approval_invalid",
    "approval_expired",
    "approval_revoked",
    "runtime_unavailable",
    "runtime_identity_mismatch",
    "kernel_load_failed",
    "kernel_pool_contaminated",
    "cleanup_failed",
    "conversion_failed",
    "nonfinite_result",
    "worker_timeout",
    "worker_crashed",
    "worker_protocol_error",
    "worker_termination_failed",
    "session_consumed",
    "scientific_evidence_unavailable",
]


class KernelTimeError(Exception):
    """Stable sanitized internal error; never includes paths, backend text or payloads."""

    def __init__(self, code: KernelTimeErrorCode) -> None:
        """Expose only known stable codes as sanitized caller-facing messages."""
        if code not in get_args(KernelTimeErrorCode):
            raise ValueError("unknown kernel/time error code")
        self.code = code
        super().__init__(code)


class TimeConversionProvenance(StrictModel):
    manifest_id: Identifier
    manifest_version: Version
    manifest_sha256: SHA256
    kernel_id: Identifier
    kernel_version: Version
    kernel_sha256: SHA256
    approval_record_id: Identifier
    approval_record_sha256: SHA256
    approval_source: Reference
    approval_evidence_verified_at_utc: datetime
    binding: Literal["spiceypy"]
    binding_version: Literal["8.3.0"]
    toolkit_version: Version
    scientific_validation_status: Literal["not_established_by_this_conversion"]

    _timestamp = field_validator("approval_evidence_verified_at_utc", mode="before")(utc_timestamp)


class Envelope(StrictModel):
    protocol_version: Literal[1]
    session_id: str
    request_id: str

    @field_validator("protocol_version", mode="before")
    @classmethod
    def strict_version(cls, value: object) -> object:
        """Disallow bool/float substitutes for protocol integers."""
        if type(value) is not int:
            raise ValueError("integer protocol version required")
        return value

    @field_validator("session_id", "request_id")
    @classmethod
    def canonical_uuid(cls, value: str) -> str:
        """Require canonical, bounded identifiers before correlation."""
        if len(value) != 36 or str(UUID(value)) != value:
            raise ValueError("canonical UUID required")
        return value


class Initialize(Envelope):
    type: Literal["initialize"]
    manifest_path: Reference
    kernel_root: Reference
    trusted_approval: TrustedApprovalConfiguration

    @field_validator("manifest_path", "kernel_root")
    @classmethod
    def explicit_path(cls, value: str) -> str:
        """Wire paths cannot conceal lexical traversal."""
        absolute_components(value)
        return value


class Convert(Envelope):
    type: Literal["convert"]
    utc_datetime: str

    @field_validator("utc_datetime")
    @classmethod
    def exact_utc(cls, value: str) -> str:
        """Require six fractional digits and canonical UTC, including years <1000."""
        normalized = utc_timestamp(value)
        if normalized.isoformat(timespec="microseconds").replace("+00:00", "Z") != value:
            raise ValueError("canonical microsecond UTC required")
        return value


class Shutdown(Envelope):
    type: Literal["shutdown"]


class Ready(Envelope):
    type: Literal["ready"]
    binding: Literal["spiceypy"]
    binding_version: Literal["8.3.0"]
    toolkit_version: Version
    initial_kernel_count: Annotated[int, Field(ge=0, le=0)]


class Converted(Envelope):
    type: Literal["converted"]
    utc_datetime: str
    et_seconds: Annotated[float, Field(allow_inf_nan=False)]
    provenance: TimeConversionProvenance
    cleanup_verified: Literal[True]

    _utc = field_validator("utc_datetime")(Convert.exact_utc.__func__)

    @field_validator("cleanup_verified", mode="before")
    @classmethod
    def strict_cleanup_flag(cls, value: object) -> object:
        """Do not accept 1 as an acknowledged cleanup."""
        if value is not True:
            raise ValueError("verified cleanup required")
        return value


class Stopped(Envelope):
    type: Literal["stopped"]
    kernel_count: Annotated[int, Field(ge=0, le=0)]
    snapshot_removed: Literal[True]

    _removed = field_validator("snapshot_removed", mode="before")(
        Converted.strict_cleanup_flag.__func__
    )


class Error(Envelope):
    type: Literal["error"]
    code: KernelTimeErrorCode
    message: Annotated[str, Field(min_length=1, max_length=512)]


MESSAGE_MODELS = {
    "initialize": Initialize,
    "convert": Convert,
    "shutdown": Shutdown,
    "ready": Ready,
    "converted": Converted,
    "stopped": Stopped,
    "error": Error,
}


def decode_message(payload: bytes) -> Envelope:
    """Validate every field before any protocol state transition."""
    try:
        raw = strict_json(payload, code="worker_protocol_error")
        model = MESSAGE_MODELS.get(raw.get("type"))
        if model is None:
            raise ValueError("unknown message")
        return model.model_validate(raw)
    except (BoundaryFailure, ValueError, TypeError, OverflowError) as exc:
        raise KernelTimeError("worker_protocol_error") from exc


def encode_message(message: Envelope) -> bytes:
    """Revalidate then encode one finite, bounded length-prefixed message."""
    try:
        payload = json.dumps(
            message.model_dump(mode="json"), allow_nan=False, separators=(",", ":")
        ).encode("utf-8")
        if not 0 < len(payload) <= MAX_MESSAGE_BYTES:
            raise ValueError("message too large")
        decode_message(payload)
        return struct.pack(">I", len(payload)) + payload
    except (ValueError, TypeError, RecursionError) as exc:
        raise KernelTimeError("worker_protocol_error") from exc


def _read_frame(stream: BinaryIO) -> Envelope:
    """Read worker-side frames; parent watchdog supplies the external deadline."""

    def exact(size: int) -> bytes:
        """Read one bounded frame component or reject premature EOF."""
        result = bytearray()
        while len(result) < size:
            chunk = stream.read(size - len(result))
            if not chunk:
                raise KernelTimeError("worker_protocol_error")
            result.extend(chunk)
        return bytes(result)

    size = struct.unpack(">I", exact(4))[0]
    if not 0 < size <= MAX_MESSAGE_BYTES:
        raise KernelTimeError("worker_protocol_error")
    return decode_message(exact(size))


def _write_frame(stream: BinaryIO, message: Envelope) -> None:
    """Write a complete worker response with no stdout diagnostics."""
    stream.write(encode_message(message))
    stream.flush()


class Backend(Protocol):
    """Private lifecycle seam for safe test doubles; no production loader is supplied."""

    def identity(self) -> RuntimeRequirement: ...
    def inventory(self) -> tuple[tuple[str, str, str], ...]: ...
    def load(self, evidence: VerifiedDeclarations, root: str) -> str: ...
    def convert(self, value: str) -> float: ...
    def cleanup(self) -> None: ...
    def snapshot_removed(self) -> bool: ...


class _UnavailableBackend:
    """Runtime identity only: current custody decision forbids real kernel use."""

    def identity(self) -> RuntimeRequirement:
        """Import and query identity without loading kernels or calculating science."""
        require_secure_platform()
        try:
            self._spice = importlib.import_module("spiceypy")
            return RuntimeRequirement(
                binding="spiceypy",
                binding_version=self._spice.__version__,
                toolkit_version=self._spice.tkvrsn("TOOLKIT"),
            )
        except ValidationError as exc:
            raise KernelTimeError("runtime_identity_mismatch") from exc
        except Exception as exc:
            raise KernelTimeError("runtime_unavailable") from exc

    def inventory(self) -> tuple[tuple[str, str, str], ...]:
        """Require the newly isolated process to be empty, without clearing foreign state."""
        require_secure_platform()
        if self._spice.ktotal("ALL") != 0:
            raise KernelTimeError("kernel_pool_contaminated")
        return ()

    def load(self, evidence: VerifiedDeclarations, root: str) -> str:
        """Fail before opening/copying/loading kernel bytes; no opt-in bypass exists."""
        require_secure_platform()
        raise KernelTimeError("scientific_evidence_unavailable")

    def convert(self, value: str) -> float:
        """Real scientific conversion is not authorized by #18."""
        require_secure_platform()
        raise KernelTimeError("scientific_evidence_unavailable")

    def cleanup(self) -> None:
        """Nothing has been loaded; preserve and check the empty owned process."""
        self.inventory()

    def snapshot_removed(self) -> bool:
        """No production snapshot is ever created under the current custody gate."""
        return True


def _provenance(
    evidence: VerifiedDeclarations, identity: RuntimeRequirement
) -> TimeConversionProvenance:
    """Build provenance only from matched declarations and actual backend identity."""
    manifest, approval = evidence.manifest, evidence.approval
    kernel = manifest.kernels[0]
    return TimeConversionProvenance(
        manifest_id=manifest.manifest_id,
        manifest_version=manifest.manifest_version,
        manifest_sha256=evidence.manifest_sha256,
        kernel_id=kernel.kernel_id,
        kernel_version=kernel.kernel_version,
        kernel_sha256=kernel.sha256,
        approval_record_id=approval.record_id,
        approval_record_sha256=evidence.approval_sha256,
        approval_source=approval.approval_source,
        approval_evidence_verified_at_utc=evidence.trusted.evidence_verified_at_utc,
        **identity.model_dump(),
        scientific_validation_status="not_established_by_this_conversion",
    )


def _serve(reader: BinaryIO, writer: BinaryIO, backend: Backend) -> int:
    """Run the single-use state machine; backend injection is an internal test seam."""
    current = None
    cleanup_needed = False
    try:
        init = current = _read_frame(reader)
        if not isinstance(init, Initialize):
            raise KernelTimeError("worker_protocol_error")
        identity = backend.identity()
        if backend.inventory():
            raise KernelTimeError("kernel_pool_contaminated")
        _write_frame(
            writer,
            Ready(
                **init.model_dump(include={"protocol_version", "session_id", "request_id"}),
                type="ready",
                **identity.model_dump(),
                initial_kernel_count=0,
            ),
        )
        request = current = _read_frame(reader)
        if (
            not isinstance(request, Convert)
            or request.session_id != init.session_id
            or request.request_id == init.request_id
        ):
            raise KernelTimeError("worker_protocol_error")
        evidence = verify_declarations(
            init.manifest_path, init.trusted_approval, now=datetime.now(UTC)
        )
        if identity != evidence.manifest.runtime:
            raise KernelTimeError("runtime_identity_mismatch")
        if backend.inventory():
            raise KernelTimeError("kernel_pool_contaminated")
        cleanup_needed = True  # Includes partial loading, exceptions and contamination.
        snapshot = backend.load(evidence, init.kernel_root)
        expected = ((snapshot, "TEXT", ""),)
        if backend.inventory() != expected:
            raise KernelTimeError("kernel_pool_contaminated")
        try:
            result = backend.convert(request.utc_datetime)
        except KernelTimeError:
            raise
        except Exception as exc:
            raise KernelTimeError("conversion_failed") from exc
        if type(result) is not float or not math.isfinite(result):
            raise KernelTimeError("nonfinite_result")
        if backend.inventory() != expected:
            raise KernelTimeError("kernel_pool_contaminated")
        try:
            backend.cleanup()
        except Exception as exc:
            raise KernelTimeError("cleanup_failed") from exc
        cleanup_needed = False
        if backend.inventory() or not backend.snapshot_removed():
            raise KernelTimeError("cleanup_failed")
        _write_frame(
            writer,
            Converted(
                **request.model_dump(exclude={"type"}),
                type="converted",
                et_seconds=result,
                provenance=_provenance(evidence, identity),
                cleanup_verified=True,
            ),
        )
        stop = current = _read_frame(reader)
        if (
            not isinstance(stop, Shutdown)
            or stop.session_id != init.session_id
            or stop.request_id in {init.request_id, request.request_id}
        ):
            raise KernelTimeError("worker_protocol_error")
        if backend.inventory() or not backend.snapshot_removed():
            raise KernelTimeError("cleanup_failed")
        _write_frame(
            writer,
            Stopped(
                **stop.model_dump(exclude={"type"}),
                type="stopped",
                kernel_count=0,
                snapshot_removed=True,
            ),
        )
        if reader.read(1):
            raise KernelTimeError("worker_protocol_error")
        return 0
    except Exception as exc:
        code = (
            exc.code
            if isinstance(exc, (KernelTimeError, BoundaryFailure))
            else "kernel_load_failed"
        )
        if cleanup_needed:
            try:
                backend.cleanup()
                if backend.inventory() or not backend.snapshot_removed():
                    raise KernelTimeError("cleanup_failed")
            except Exception:
                code = "cleanup_failed"
        if current is not None:
            try:
                _write_frame(
                    writer,
                    Error(
                        **current.model_dump(
                            include={"protocol_version", "session_id", "request_id"}
                        ),
                        type="error",
                        code=code,
                        message=code,
                    ),
                )
            except Exception:
                pass  # Parent observes EOF/timeout, never a fabricated success.
        return 1


class WorkerClient:
    """One owned subprocess, bounded nonblocking pipe I/O and unconditional reaping."""

    def __init__(self) -> None:
        """Begin without an owned process; failed startup can safely be closed."""
        self.process = None

    def start(self) -> None:
        """Start only the fixed installed module; never execute request-supplied commands."""
        require_secure_platform()
        try:
            source_root = str(Path(__file__).resolve().parents[2])
            launcher = (
                "import sys;"
                f"sys.path.insert(0,{source_root!r});"
                "from simulator.ephemeris.runtime import worker_main;"
                "sys.exit(worker_main())"
            )
            self.process = subprocess.Popen(
                [sys.executable, "-I", "-c", launcher],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
                close_fds=True,
            )
            os.set_blocking(self.process.stdin.fileno(), False)
            os.set_blocking(self.process.stdout.fileno(), False)
        except OSError as exc:
            raise KernelTimeError("runtime_unavailable") from exc

    def _transfer(self, *, read: bool, data: bytes = b"", size: int = 0, deadline: float) -> bytes:
        """Enforce an absolute deadline on partial reads/writes, including pipe stalls."""
        require_secure_platform()
        stream = self.process.stdout if read else self.process.stdin
        result = bytearray()
        position = 0
        with selectors.DefaultSelector() as selector:
            selector.register(stream, selectors.EVENT_READ if read else selectors.EVENT_WRITE)
            while (len(result) if read else position) < (size if read else len(data)):
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise KernelTimeError("worker_timeout")
                try:
                    if read:
                        chunk = os.read(stream.fileno(), size - len(result))
                        if not chunk:
                            raise KernelTimeError("worker_crashed")
                        result.extend(chunk)
                    else:
                        position += os.write(stream.fileno(), data[position:])
                except BlockingIOError:
                    continue
                except OSError as exc:
                    raise KernelTimeError("worker_crashed") from exc
        return bytes(result)

    def exchange(self, request: Envelope, expected: str, *, deadline: float) -> Envelope:
        """Correlate one bounded response; caller verifies semantic provenance too."""
        self._transfer(read=False, data=encode_message(request), deadline=deadline)
        size = struct.unpack(">I", self._transfer(read=True, size=4, deadline=deadline))[0]
        if not 0 < size <= MAX_MESSAGE_BYTES:
            raise KernelTimeError("worker_protocol_error")
        response = decode_message(self._transfer(read=True, size=size, deadline=deadline))
        if response.session_id != request.session_id or response.request_id != request.request_id:
            raise KernelTimeError("worker_protocol_error")
        if isinstance(response, Error):
            raise KernelTimeError(response.code)
        if response.type != expected:
            raise KernelTimeError("worker_protocol_error")
        return response

    def finish(self, *, deadline: float) -> None:
        """Require clean process exit and EOF: reject extra frames or diagnostics."""
        require_secure_platform()
        self.process.stdin.close()
        try:
            code = self.process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as exc:
            raise KernelTimeError("worker_timeout") from exc
        if code != 0:
            raise KernelTimeError("worker_crashed")
        if os.read(self.process.stdout.fileno(), MAX_MESSAGE_BYTES + 1):
            raise KernelTimeError("worker_protocol_error")

    def close(self) -> None:
        """Terminate on every failure and escalate, without swallowing failed containment."""
        if self.process is None:
            return
        process = self.process
        try:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=TERMINATION_GRACE)
                except subprocess.TimeoutExpired:
                    process.kill()
                    try:
                        process.wait(timeout=FINAL_REAP_TIMEOUT)
                    except subprocess.TimeoutExpired as exc:
                        raise KernelTimeError("worker_termination_failed") from exc
        except OSError as exc:
            raise KernelTimeError("worker_termination_failed") from exc
        finally:
            for stream in (process.stdin, process.stdout):
                if stream is not None:
                    stream.close()


class SingleUse:
    """Consume a session atomically, including simultaneous callers and invalid attempts."""

    def __init__(self) -> None:
        """Create a lock and unconsumed state for atomic admission."""
        self._lock = Lock()
        self._used = False

    def consume(self) -> None:
        """Exactly one caller may attempt conversion."""
        with self._lock:
            if self._used:
                raise KernelTimeError("session_consumed")
            self._used = True


def envelope(session_id: str, message_type: str, **fields: object) -> Envelope:
    """Create an internal request with a fresh correlation ID."""
    try:
        return MESSAGE_MODELS[message_type](
            protocol_version=1,
            session_id=session_id,
            request_id=str(uuid4()),
            type=message_type,
            **fields,
        )
    except (ValueError, KeyError) as exc:
        raise KernelTimeError("invalid_input") from exc


def worker_main() -> int:
    """Fixed subprocess entry point, with no operational backend injection option."""
    require_secure_platform()
    return _serve(sys.stdin.buffer, sys.stdout.buffer, _UnavailableBackend())


if __name__ == "__main__":
    sys.exit(worker_main())
