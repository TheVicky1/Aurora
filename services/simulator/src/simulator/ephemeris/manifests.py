"""Strict internal manifest and independently pinned approval-record verification.

Declaration, file identity, operator approval and scientific validation are distinct.
No network access, kernel loading, snapshots or terrain-manifest reuse occurs here.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

MAX_RECORD_BYTES = 65_536
MAX_KERNEL_BYTES = 1_048_576
MAX_KERNEL_BYTES_BY_ROLE: dict[str, int] = {
    "LSK": MAX_KERNEL_BYTES,
    "FK": MAX_KERNEL_BYTES,
    "PCK": 32 * 1_048_576,
    "SPK": 128 * 1_048_576,
}
ALLOWED_SUFFIXES_BY_ROLE: dict[str, tuple[str, ...]] = {
    "LSK": (".tls",),
    "FK": (".tf",),
    "PCK": (".tpc", ".bpc"),
    "SPK": (".bsp",),
}
ALLOWED_KERNEL_SUFFIXES = (".tls", ".tf", ".tpc", ".bpc", ".bsp")
TEXT_KERNEL_HEADERS: dict[str, bytes] = {
    ".tls": b"KPL/LSK",
    ".tf": b"KPL/FK",
    ".tpc": b"KPL/PCK",
}
BINARY_KERNEL_PREFIXES: dict[str, bytes] = {
    ".bpc": b"DAF/PCK",
    ".bsp": b"DAF/SPK",
}
_TRANSITIVE_KERNEL_DIRECTIVE = re.compile(
    rb"\b(?:KERNELS_TO_LOAD|PATH_SYMBOLS|PATH_VALUES)\b", re.IGNORECASE
)
KernelRole = Literal["LSK", "FK", "PCK", "SPK"]
ManifestIntendedUse = Literal["utc_to_et", "lunar_ephemeris"]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")]
Version = Annotated[str, Field(pattern=r"^[\x20-\x7e]{1,64}$")]
SHA256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Reference = Annotated[str, Field(min_length=1, max_length=2048)]
UTC_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$")


def max_bytes_for_role(role: KernelRole) -> int:
    """Return the role-specific upper byte limit aligned with G1/NAIF kernel sizes."""
    return MAX_KERNEL_BYTES_BY_ROLE[role]


def kernel_load_stage(role: KernelRole, relative_path: str) -> int:
    """Return the monotonic G1 SPICE load stage (LSK -> FK/text PCK -> binary PCK -> SPK)."""
    if role == "LSK":
        return 0
    if role == "FK" or (role == "PCK" and relative_path.endswith(".tpc")):
        return 1
    if role == "PCK":
        return 2
    return 3


def secure_platform_supported() -> bool:
    """Require POSIX and the secure primitives; never infer a weaker fallback."""
    return (
        os.name == "posix"
        and all(hasattr(os, flag) for flag in ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK"))
        and hasattr(os, "set_blocking")
        and getattr(os, "open", None) in getattr(os, "supports_dir_fd", ())
    )


def require_secure_platform() -> None:
    """Fail before operational path/I/O use, without coupling pure model imports."""
    if not secure_platform_supported():
        # Runtime imports these models. Import the shared error lazily only when
        # an operational entry point is called, after model initialization.
        from simulator.ephemeris.runtime import KernelTimeError

        raise KernelTimeError("runtime_unavailable")


class BoundaryFailure(Exception):
    """Private parsing/identity failure translated into the runtime error taxonomy."""

    def __init__(self, code: str) -> None:
        """Retain a private stable code for translation at the runtime boundary."""
        self.code = code
        super().__init__(code)


class StrictModel(BaseModel):
    """Frozen, non-coercing records; nested collections use immutable tuples."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, validate_default=True)


def utc_timestamp(value: object) -> datetime:
    """Accept an aware datetime or an explicitly UTC RFC3339 wire timestamp."""
    if isinstance(value, str):
        if not UTC_PATTERN.fullmatch(value):
            raise ValueError("UTC timestamp required")
        value = datetime.fromisoformat(value[:-1] + "+00:00")
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("UTC timestamp required")
    return value.astimezone(UTC)


def https_reference(value: str) -> str:
    """Validate a recorded HTTPS reference without fetching it."""
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or any(ord(c) <= 32 for c in value)
    ):
        raise ValueError("HTTPS reference required")
    return value


class RuntimeRequirement(StrictModel):
    binding: Literal["spiceypy"]
    binding_version: Literal["8.3.0"]
    toolkit_version: Version


class KernelRecord(StrictModel):
    kernel_id: Identifier
    kernel_version: Version
    role: KernelRole
    relative_path: Reference
    sha256: SHA256
    load_order: Annotated[int, Field(ge=0, le=15)]
    source_url: Reference
    custody_reference: Reference
    approval_reference: Identifier

    @field_validator("load_order", mode="before")
    @classmethod
    def integer_order(cls, value: object) -> object:
        """Literal integers must not accept booleans or floats."""
        if type(value) is not int:
            raise ValueError("integer load order required")
        return value

    @field_validator("relative_path")
    @classmethod
    def relative_kernel_path(cls, value: str) -> str:
        """Reject lexical traversal and non-kernel extensions before filesystem access."""
        if (
            value.startswith("/")
            or "\\" in value
            or ":" in value
            or "\x00" in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or any(p in {"", ".", ".."} for p in value.split("/"))
            or not value.endswith(ALLOWED_KERNEL_SUFFIXES)
        ):
            raise ValueError("relative SPICE kernel path required")
        return value

    @model_validator(mode="after")
    def role_matches_suffix(self) -> Self:
        """Require each declared SPICE role to use its sanctioned kernel extension."""
        if not self.relative_path.endswith(ALLOWED_SUFFIXES_BY_ROLE[self.role]):
            raise ValueError("kernel extension does not match declared role")
        return self

    _source_url = field_validator("source_url")(https_reference)


class VersionedRecord(StrictModel):
    schema_version: Literal[1]

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_schema(cls, value: object) -> object:
        """Preserve the distinction between integer 1 and JSON true/1.0."""
        if type(value) is not int:
            raise ValueError("integer schema required")
        return value


class KernelManifest(VersionedRecord):
    manifest_id: Identifier
    manifest_version: Version
    intended_use: ManifestIntendedUse
    runtime: RuntimeRequirement
    kernels: Annotated[tuple[KernelRecord, ...], Field(min_length=1, max_length=16)]

    @field_validator("kernels", mode="before")
    @classmethod
    def array_to_tuple(cls, value: object) -> object:
        """Freeze a JSON array without permitting arbitrary iterables."""
        return tuple(value) if type(value) is list else value

    @model_validator(mode="after")
    def coherent_kernel_pool(self) -> Self:
        """Enforce intended-use boundaries, sequential load order, and G1 pool dependencies."""
        if [kernel.load_order for kernel in self.kernels] != list(range(len(self.kernels))):
            raise ValueError("contiguous sequential load_order required")
        if len({kernel.kernel_id for kernel in self.kernels}) != len(self.kernels):
            raise ValueError("duplicate kernel_id")
        if len({kernel.relative_path for kernel in self.kernels}) != len(self.kernels):
            raise ValueError("duplicate relative_path")
        if len({kernel.sha256 for kernel in self.kernels}) != len(self.kernels):
            raise ValueError("duplicate sha256")
        if self.intended_use == "utc_to_et":
            if len(self.kernels) != 1 or self.kernels[0].role != "LSK":
                raise ValueError("utc_to_et requires a single LSK kernel")
        else:
            if self.kernels[0].role != "LSK":
                raise ValueError("lunar_ephemeris manifest must load LSK first")
            stages = [
                kernel_load_stage(kernel.role, kernel.relative_path) for kernel in self.kernels
            ]
            if stages != sorted(stages):
                raise ValueError("invalid SPICE dependency load order")
        return self


class ApprovalAuthority(StrictModel):
    provider: Literal["github"]
    login: Identifier
    account_id: Annotated[int, Field(gt=0)]


class ApprovedManifestIdentity(StrictModel):
    manifest_id: Identifier
    manifest_version: Version
    sha256: SHA256


class ApprovedKernelIdentity(StrictModel):
    kernel_id: Identifier
    kernel_version: Version
    role: KernelRole
    sha256: SHA256
    source_url: Reference
    custody_reference: Reference

    _source_url = field_validator("source_url")(https_reference)


class KernelApprovalRecord(VersionedRecord):
    record_id: Identifier
    authority: ApprovalAuthority
    approval_source: Reference
    approved_at_utc: datetime
    valid_from_utc: datetime
    valid_until_utc: datetime
    status: Literal["approved", "revoked"]
    revoked_at_utc: datetime | None
    revocation_reference: Reference | None
    manifest: ApprovedManifestIdentity
    kernel: ApprovedKernelIdentity
    intended_use: Literal["utc_to_et"]
    runtime: RuntimeRequirement

    _approval_source = field_validator("approval_source")(https_reference)
    _timestamps = field_validator(
        "approved_at_utc", "valid_from_utc", "valid_until_utc", mode="before"
    )(utc_timestamp)

    @field_validator("revoked_at_utc", mode="before")
    @classmethod
    def optional_timestamp(cls, value: object) -> datetime | None:
        """Preserve absent revocation metadata as null."""
        return None if value is None else utc_timestamp(value)

    @model_validator(mode="after")
    def coherent_dates(self) -> Self:
        """Reject ambiguous validity/revocation histories."""
        if self.valid_until_utc <= self.valid_from_utc:
            raise ValueError("invalid validity interval")
        if self.approved_at_utc > self.valid_from_utc:
            raise ValueError("approval must precede validity")
        if self.status == "approved":
            if self.revoked_at_utc is not None or self.revocation_reference is not None:
                raise ValueError("approved record has revocation metadata")
        elif self.revoked_at_utc is None or self.revocation_reference is None:
            raise ValueError("revocation evidence required")
        return self


class TrustedApprovalConfiguration(StrictModel):
    record_path: Reference
    record_sha256: SHA256
    authority_login: Literal["TheVicky1"]
    authority_account_id: Literal[224829651]
    evidence_verified_at_utc: datetime
    trust_valid_until_utc: datetime

    _timestamps = field_validator(
        "evidence_verified_at_utc", "trust_valid_until_utc", mode="before"
    )(utc_timestamp)

    @field_validator("authority_account_id", mode="before")
    @classmethod
    def integer_authority(cls, value: object) -> object:
        """Do not coerce authority identifiers."""
        if type(value) is not int:
            raise ValueError("integer authority required")
        return value

    @model_validator(mode="after")
    def bounded_trust(self) -> Self:
        """Pin a strictly positive freshness period no longer than 24 hours."""
        delta = self.trust_valid_until_utc - self.evidence_verified_at_utc
        if not timedelta(0) < delta <= timedelta(hours=24):
            raise ValueError("invalid trust freshness")
        absolute_components(self.record_path)
        return self


def strict_json(data: bytes, *, code: str = "manifest_invalid") -> dict:
    """Bounded UTF-8 JSON with duplicate-key/nonfinite rejection at every depth."""

    def pairs(items: list[tuple[str, object]]) -> dict:
        """Reject duplicate keys in each object, including nested objects."""
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    def constant(_: str) -> None:
        """Reject nonstandard JSON NaN and infinity constants."""
        raise ValueError("nonfinite constant")

    def finite_float(value: str) -> float:
        """Reject numeric overflow to infinity during JSON parsing."""
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("nonfinite float")
        return result

    try:
        if not data or len(data) > MAX_RECORD_BYTES:
            raise ValueError("invalid length")
        result = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=pairs,
            parse_constant=constant,
            parse_float=finite_float,
        )
        if not isinstance(result, dict):
            raise ValueError("object required")
        return result
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise BoundaryFailure(code) from exc


def parse_record(data: bytes, model: type[VersionedRecord]) -> VersionedRecord:
    """Validate version separately, preserving controlled unsupported-schema errors."""
    code = "manifest_invalid" if model is KernelManifest else "approval_invalid"
    raw = strict_json(data, code=code)
    if type(raw.get("schema_version")) is not int:
        raise BoundaryFailure(code)
    if raw["schema_version"] != 1:
        raise BoundaryFailure("schema_unsupported")
    try:
        return model.model_validate(raw)
    except (ValidationError, ValueError, OverflowError) as exc:
        raise BoundaryFailure(code) from exc


def absolute_components(path: str) -> tuple[str, ...]:
    """Require explicit absolute paths, without normalization hiding traversal."""
    if (
        not isinstance(path, str)
        or not path.startswith("/")
        or "\x00" in path
        or "\\" in path
        or any(p in {"", ".", ".."} for p in path[1:].split("/"))
    ):
        raise ValueError("explicit absolute path required")
    return tuple(path[1:].split("/"))


def read_local(path: str, *, limit: int, missing: str) -> bytes:
    """Open each component by directory descriptor, rejecting links and special files.

    O_NONBLOCK prevents FIFO/device replacement from hanging validation. Descriptor
    relative traversal prevents ancestor-renaming/symlink races from escaping roots.
    """
    require_secure_platform()
    fd = None
    file_fd = None
    try:
        components = absolute_components(path)
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        for component in components[:-1]:
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            previous = fd
            fd = child
            os.close(previous)
        file_fd = os.open(components[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        handle = os.fdopen(file_fd, "rb")
        file_fd = None  # The stream owns it only after successful construction.
        with handle:
            metadata = os.fstat(handle.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
                raise BoundaryFailure("path_invalid")
            data = handle.read(limit + 1)
            if len(data) > limit:
                raise BoundaryFailure("path_invalid")
            return data
    except FileNotFoundError:
        raise BoundaryFailure(missing) from None
    except (OSError, ValueError):
        raise BoundaryFailure("path_invalid") from None
    finally:
        failed = False
        for owned in (file_fd, fd):
            if owned is not None:
                try:
                    os.close(owned)
                except OSError:
                    failed = True
        if failed:
            raise BoundaryFailure("path_invalid") from None


class VerifiedDeclarations(StrictModel):
    """Matched declarations only; this is neither file approval nor scientific evidence."""

    manifest: KernelManifest
    manifest_sha256: SHA256
    approval: KernelApprovalRecord
    approval_sha256: SHA256
    trusted: TrustedApprovalConfiguration


def _verify_approval_bytes(
    approval_bytes: bytes, trusted: TrustedApprovalConfiguration, *, now: datetime
) -> KernelApprovalRecord:
    """Verify trust and approval bytes without filesystem or platform assumptions."""
    now = utc_timestamp(now)
    if not trusted.evidence_verified_at_utc <= now < trusted.trust_valid_until_utc:
        raise BoundaryFailure("approval_expired")
    if not 0 < len(approval_bytes) <= MAX_RECORD_BYTES:
        raise BoundaryFailure("approval_invalid")
    digest = hashlib.sha256(approval_bytes).hexdigest()
    if digest != trusted.record_sha256:
        raise BoundaryFailure("integrity_mismatch")
    approval = parse_record(approval_bytes, KernelApprovalRecord)
    if approval.status == "revoked":
        raise BoundaryFailure("approval_revoked")
    if not approval.valid_from_utc <= now < approval.valid_until_utc:
        raise BoundaryFailure("approval_expired")
    if (
        approval.authority.login != trusted.authority_login
        or approval.authority.account_id != trusted.authority_account_id
    ):
        raise BoundaryFailure("approval_invalid")
    return approval


def _match_manifest_bytes(
    manifest_bytes: bytes, approval: KernelApprovalRecord, trusted: TrustedApprovalConfiguration
) -> VerifiedDeclarations:
    """Match a manifest to verified approval metadata, without reading any file."""
    if not 0 < len(manifest_bytes) <= MAX_RECORD_BYTES:
        raise BoundaryFailure("manifest_invalid")
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    manifest = parse_record(manifest_bytes, KernelManifest)
    kernel = manifest.kernels[0]
    if manifest_digest != approval.manifest.sha256:
        raise BoundaryFailure("integrity_mismatch")
    if (
        manifest.manifest_id != approval.manifest.manifest_id
        or manifest.manifest_version != approval.manifest.manifest_version
        or manifest.intended_use != approval.intended_use
        or manifest.runtime != approval.runtime
        or kernel.approval_reference != approval.record_id
        or any(
            getattr(kernel, name) != getattr(approval.kernel, name)
            for name in ApprovedKernelIdentity.model_fields
        )
    ):
        raise BoundaryFailure("approval_invalid")
    return VerifiedDeclarations(
        manifest=manifest,
        manifest_sha256=manifest_digest,
        approval=approval,
        approval_sha256=trusted.record_sha256,
        trusted=trusted,
    )


def verify_declaration_bytes(
    manifest_bytes: bytes,
    approval_bytes: bytes,
    trusted: TrustedApprovalConfiguration,
    *,
    now: datetime,
) -> VerifiedDeclarations:
    """Pure binding validation for already supplied bytes; never kernel-use permission."""
    approval = _verify_approval_bytes(approval_bytes, trusted, now=now)
    return _match_manifest_bytes(manifest_bytes, approval, trusted)


def verify_declarations(
    manifest_path: str, trusted: TrustedApprovalConfiguration, *, now: datetime
) -> VerifiedDeclarations:
    """Read records securely on POSIX, verifying approval before manifest access."""
    require_secure_platform()
    now = utc_timestamp(now)
    if not trusted.evidence_verified_at_utc <= now < trusted.trust_valid_until_utc:
        raise BoundaryFailure("approval_expired")
    approval_bytes = read_local(
        trusted.record_path, limit=MAX_RECORD_BYTES, missing="approval_missing"
    )
    approval = _verify_approval_bytes(approval_bytes, trusted, now=now)
    manifest_bytes = read_local(manifest_path, limit=MAX_RECORD_BYTES, missing="manifest_missing")
    return _match_manifest_bytes(manifest_bytes, approval, trusted)


def verify_kernel_bytes(data: bytes, kernel: KernelRecord) -> str:
    """Validate bounded byte size, SHA-256 identity, and role-specific SPICE header."""
    if not 0 < len(data) <= max_bytes_for_role(kernel.role):
        raise BoundaryFailure("path_invalid")
    digest = hashlib.sha256(data).hexdigest()
    if digest != kernel.sha256:
        raise BoundaryFailure("integrity_mismatch")
    suffix = Path(kernel.relative_path).suffix
    if suffix in TEXT_KERNEL_HEADERS:
        if (
            any(byte not in (9, 10, 13) and not 32 <= byte <= 126 for byte in data)
            or _TRANSITIVE_KERNEL_DIRECTIVE.search(data)
            or not data.splitlines()
            or data.splitlines()[0].strip() != TEXT_KERNEL_HEADERS[suffix]
        ):
            raise BoundaryFailure("manifest_invalid")
        return digest
    expected_prefix = BINARY_KERNEL_PREFIXES.get(suffix)
    if expected_prefix is None or not data.startswith(expected_prefix):
        raise BoundaryFailure("manifest_invalid")
    return digest


def verify_local_identity(root: str, kernel: KernelRecord) -> str:
    """Verify bounded local file bytes without loading, copying or approving them.

    This structural helper is not called by the production worker while #19 is
    deferred. Tests use temporary non-kernel bytes; no snapshots are produced.
    """
    require_secure_platform()
    absolute_components(root)
    limit = max_bytes_for_role(kernel.role)
    data = read_local(str(Path(root) / kernel.relative_path), limit=limit, missing="kernel_missing")
    return verify_kernel_bytes(data, kernel)
