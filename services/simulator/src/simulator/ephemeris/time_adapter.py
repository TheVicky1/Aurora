"""Timezone-aware UTC boundary; the production worker cannot use scientific inputs yet."""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Self
from uuid import uuid4

from pydantic import Field, ValidationError, field_validator, model_validator

from simulator.ephemeris import runtime
from simulator.ephemeris.manifests import (
    BoundaryFailure,
    StrictModel,
    TrustedApprovalConfiguration,
    absolute_components,
    require_secure_platform,
    utc_timestamp,
    verify_declarations,
)
from simulator.ephemeris.runtime import KernelTimeError, TimeConversionProvenance


class TimeConversionResult(StrictModel):
    """Internal result only; constructing one is not evidence of scientific acceptance."""

    input_datetime: datetime
    utc_datetime: datetime
    et_seconds: float = Field(allow_inf_nan=False)
    time_scale: Literal["TDB"] = "TDB"
    epoch: Literal["J2000"] = "J2000"
    provenance: TimeConversionProvenance

    @field_validator("input_datetime", "utc_datetime")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        """Require awareness; retain the original input offset in input_datetime."""
        if value.utcoffset() is None:
            raise ValueError("aware datetime required")
        return value

    @model_validator(mode="after")
    def coherent_epoch(self) -> Self:
        """Result UTC must represent the unchanged input instant at a zero offset."""
        if self.utc_datetime.utcoffset().total_seconds() != 0:
            raise ValueError("normalized UTC required")
        if self.input_datetime.astimezone(UTC) != self.utc_datetime:
            raise ValueError("input instant mismatch")
        return self


class SpiceTimeSession(runtime.SingleUse):
    """One immutable configuration and one attempt; no backend or kernel-use switch."""

    def __init__(
        self,
        *,
        manifest_path: Path,
        kernel_root: Path,
        trusted_approval: TrustedApprovalConfiguration | None,
    ) -> None:
        """Validate fixed operator paths and copy/revalidate independent trust metadata."""
        require_secure_platform()
        super().__init__()
        try:
            self._manifest_path = os.fspath(manifest_path)
            self._kernel_root = os.fspath(kernel_root)
            absolute_components(self._manifest_path)
            absolute_components(self._kernel_root)
            if trusted_approval is not None:
                trusted_approval = TrustedApprovalConfiguration.model_validate(
                    trusted_approval.model_dump()
                )
        except (ValueError, TypeError, AttributeError) as exc:
            raise KernelTimeError("invalid_input") from exc
        self._trusted = trusted_approval

    def _convert(self, value: datetime) -> TimeConversionResult:
        """Validate and correlate all phases; return only after clean shutdown."""
        self.consume()
        require_secure_platform()
        normalized = normalize_utc_datetime(value)
        if self._trusted is None:
            raise KernelTimeError("approval_missing")
        try:
            evidence = verify_declarations(
                self._manifest_path, self._trusted, now=datetime.now(UTC)
            )
        except BoundaryFailure as exc:
            raise KernelTimeError(exc.code) from exc
        client = runtime.WorkerClient()
        sid = str(uuid4())
        try:
            deadline = time.monotonic() + runtime.STARTUP_TIMEOUT
            client.start()
            ready = client.exchange(
                runtime.envelope(
                    sid,
                    "initialize",
                    manifest_path=self._manifest_path,
                    kernel_root=self._kernel_root,
                    trusted_approval=self._trusted,
                ),
                "ready",
                deadline=deadline,
            )
            identity = evidence.manifest.runtime
            if any(
                getattr(ready, name) != getattr(identity, name) for name in identity.model_fields
            ):
                raise KernelTimeError("runtime_identity_mismatch")
            request = runtime.envelope(
                sid,
                "convert",
                utc_datetime=normalized.isoformat(timespec="microseconds").replace("+00:00", "Z"),
            )
            response = client.exchange(
                request, "converted", deadline=time.monotonic() + runtime.CONVERSION_TIMEOUT
            )
            if (
                response.utc_datetime != request.utc_datetime
                or response.provenance != runtime._provenance(evidence, identity)
            ):
                raise KernelTimeError("worker_protocol_error")
            deadline = time.monotonic() + runtime.SHUTDOWN_TIMEOUT
            client.exchange(runtime.envelope(sid, "shutdown"), "stopped", deadline=deadline)
            client.finish(deadline=deadline)
            return TimeConversionResult(
                input_datetime=value,
                utc_datetime=utc_timestamp(response.utc_datetime),
                et_seconds=response.et_seconds,
                provenance=response.provenance,
            )
        except (BoundaryFailure, ValidationError) as exc:
            raise KernelTimeError("worker_protocol_error") from exc
        except KernelTimeError:
            raise
        except Exception as exc:
            raise KernelTimeError("worker_protocol_error") from exc
        finally:
            client.close()  # A containment failure overrides a provisional result/error.


def utc_to_et(value: datetime, *, session: SpiceTimeSession) -> TimeConversionResult:
    """Request TDB seconds past J2000, failing closed under current kernel-use gates."""
    if not isinstance(session, SpiceTimeSession):
        require_secure_platform()
        raise KernelTimeError("invalid_input")
    return session._convert(value)


def normalize_utc_datetime(value: datetime) -> datetime:
    """Validate and normalize a datetime without filesystem, worker or native calls."""
    try:
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError("aware datetime required")
        return value.astimezone(UTC)
    except Exception as exc:
        raise KernelTimeError("invalid_input") from exc
