"""Metadata-only D1-02 preparation; matching declarations never enables kernel use.

Callers supply bounded record bytes and independently pinned trust. This module
does not discover/read paths, inspect kernel bytes, query SPICE or start workers.
Custody declarations are review material, not independently verified custody.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal, Self

from pydantic import Field, ValidationError, field_validator, model_validator

from simulator.ephemeris.manifests import (
    MAX_RECORD_BYTES,
    SHA256,
    ApprovedKernelIdentity,
    ApprovedManifestIdentity,
    BoundaryFailure,
    Identifier,
    Reference,
    RuntimeRequirement,
    TrustedApprovalConfiguration,
    VerifiedDeclarations,
    VersionedRecord,
    absolute_components,
    secure_platform_supported,
    strict_json,
    utc_timestamp,
    verify_declaration_bytes,
)
from simulator.ephemeris.runtime import KernelTimeError

PreparationBlocker = Literal[
    "configuration_missing",
    "configuration_invalid",
    "configuration_schema_unsupported",
    "manifest_missing",
    "manifest_invalid",
    "schema_unsupported",
    "approval_missing",
    "approval_invalid",
    "approval_expired",
    "approval_revoked",
    "integrity_mismatch",
    "custody_declaration_missing",
    "custody_declaration_mismatch",
    "runtime_unavailable",
    "operational_review_required",
]

RECORD_BLOCKERS = frozenset(
    {
        "manifest_missing",
        "manifest_invalid",
        "schema_unsupported",
        "approval_missing",
        "approval_invalid",
        "approval_expired",
        "approval_revoked",
        "integrity_mismatch",
    }
)


class CustodyDeclaration(VersionedRecord):
    """Proposed local-use evidence; no field asserts independently verified use."""

    # Match the accepted opaque KernelRecord.custody_reference, including URLs.
    record_id: Reference
    manifest: ApprovedManifestIdentity
    kernel: ApprovedKernelIdentity
    runtime: RuntimeRequirement
    intended_use: Literal["utc_to_et"]
    approval_record_id: Identifier
    custodian: Identifier
    independent_verifier: Identifier
    lawful_copy_reference: Reference
    custody_chain_reference: Reference
    verification_reference: Reference
    private_storage_reference: Identifier

    @field_validator(
        "record_id", "lawful_copy_reference", "custody_chain_reference", "verification_reference"
    )
    @classmethod
    def meaningful_reference(cls, value: str) -> str:
        """Reject blank/control-bearing evidence references without fetching them."""
        if not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("evidence reference required")
        return value

    @model_validator(mode="after")
    def distinct_roles(self) -> Self:
        """Different labels are necessary, but do not prove independent people."""
        if self.custodian.casefold() == self.independent_verifier.casefold():
            raise ValueError("independent verifier required")
        return self


class PreparationConfiguration(VersionedRecord):
    """Explicit operator path declarations, validated lexically and never opened."""

    configuration_id: Identifier
    manifest_path: Reference = Field(repr=False)
    kernel_root: Reference = Field(repr=False)
    custody: CustodyDeclaration | None

    @field_validator("manifest_path", "kernel_root")
    @classmethod
    def declared_absolute_path(cls, value: str) -> str:
        """Reuse the accepted POSIX lexical contract without filesystem access."""
        try:
            absolute_components(value)
        except BoundaryFailure:
            raise ValueError("explicit secure path declaration required") from None
        return value


class MatchedRecordSummary(VersionedRecord):
    """Only matched declaration identity; no private paths or custody contents."""

    manifest: ApprovedManifestIdentity
    approval_record_id: Identifier
    approval_record_sha256: SHA256
    runtime_requirement: RuntimeRequirement


class PreparationReport(VersionedRecord):
    """A non-authorizing report with no success/ready/enable operational state."""

    assessed_at_utc: datetime
    platform_supported: bool
    configuration_sha256: SHA256 | None
    matched_records: MatchedRecordSummary | None
    custody_declaration_matched: bool
    blockers: tuple[PreparationBlocker, ...]
    operation_status: Literal["unavailable"] = "unavailable"
    kernel_identity_status: Literal["not_inspected"] = "not_inspected"
    runtime_identity_status: Literal["not_queried"] = "not_queried"
    scientific_validation_status: Literal["not_performed"] = "not_performed"

    _timestamp = field_validator("assessed_at_utc", mode="before")(utc_timestamp)

    @model_validator(mode="after")
    def consistent_blockers(self) -> Self:
        """Preserve the unconditional review gate and deterministic diagnostics."""
        if self.blockers != tuple(sorted(set(self.blockers))):
            raise ValueError("unique ordered blockers required")
        if "operational_review_required" not in self.blockers:
            raise ValueError("operational review remains required")
        if ("runtime_unavailable" in self.blockers) == self.platform_supported:
            raise ValueError("platform status mismatch")
        if self.custody_declaration_matched and self.matched_records is None:
            raise ValueError("matched records required")
        config_failures = {
            "configuration_missing",
            "configuration_invalid",
            "configuration_schema_unsupported",
        }.intersection(self.blockers)
        if (self.configuration_sha256 is None) != bool(config_failures):
            raise ValueError("configuration matching status mismatch")
        if self.custody_declaration_matched and (
            self.configuration_sha256 is None
            or {
                "configuration_missing",
                "configuration_invalid",
                "configuration_schema_unsupported",
                "custody_declaration_missing",
                "custody_declaration_mismatch",
            }.intersection(self.blockers)
        ):
            raise ValueError("matched configuration required")
        record_failures = RECORD_BLOCKERS.intersection(self.blockers)
        if (self.matched_records is None) != bool(record_failures):
            raise ValueError("record matching status mismatch")
        if (
            self.matched_records is not None
            and self.configuration_sha256 is not None
            and not self.custody_declaration_matched
            and not {"custody_declaration_missing", "custody_declaration_mismatch"}.intersection(
                self.blockers
            )
        ):
            raise ValueError("unmatched custody reason required")
        return self


def _configuration(data: bytes) -> PreparationConfiguration:
    """Bound and strictly parse configuration without constructing any file path."""
    raw = strict_json(data)
    if type(raw.get("schema_version")) is not int:
        raise BoundaryFailure("configuration_invalid")
    if raw["schema_version"] != 1:
        raise BoundaryFailure("schema_unsupported")
    return PreparationConfiguration.model_validate(raw)


def _custody_matches(custody: CustodyDeclaration, records: VerifiedDeclarations) -> bool:
    """Bind every repeated identity field; do not verify real-world custody."""
    return (
        custody.manifest == records.approval.manifest
        and custody.kernel == records.approval.kernel
        and custody.runtime == records.manifest.runtime
        and custody.intended_use == records.manifest.intended_use
        and custody.approval_record_id == records.approval.record_id
        and custody.record_id == records.manifest.kernels[0].custody_reference
    )


def assess_preparation(
    *,
    now: datetime,
    configuration_bytes: bytes | None = None,
    manifest_bytes: bytes | None = None,
    approval_bytes: bytes | None = None,
    trusted_approval: TrustedApprovalConfiguration | None = None,
) -> PreparationReport:
    """Assess supplied metadata on any platform, returning only sanitized blockers.

    Even complete matched declarations retain operational_review_required. Paths
    and references are not accessed. Actual file identity, authority, custody and
    runtime verification remain external review prerequisites, not report claims.
    Invalid assessment time is a controlled invalid_input error; invalid/missing
    preparation inputs are diagnostics. No exception details enter the report.
    """
    try:
        if not isinstance(now, datetime):
            raise ValueError("aware assessment datetime required")
        assessed_at = utc_timestamp(now)
    except Exception:
        raise KernelTimeError("invalid_input") from None

    blockers: set[PreparationBlocker] = {"operational_review_required"}
    supported = secure_platform_supported()
    if not supported:
        blockers.add("runtime_unavailable")

    config = None
    if configuration_bytes is None:
        blockers.add("configuration_missing")
    elif type(configuration_bytes) is not bytes:
        blockers.add("configuration_invalid")
    else:
        try:
            config = _configuration(configuration_bytes)
        except BoundaryFailure as exc:
            blockers.add(
                "configuration_schema_unsupported"
                if exc.code == "schema_unsupported"
                else "configuration_invalid"
            )
        except (ValidationError, ValueError, OverflowError, RecursionError):
            blockers.add("configuration_invalid")

    trusted = None
    if trusted_approval is None:
        blockers.add("approval_missing")
    elif type(trusted_approval) is not TrustedApprovalConfiguration:
        blockers.add("approval_invalid")
    else:
        try:
            # Revalidate a copy: Pydantic model_copy/model_construct can bypass
            # validators, and must not weaken the independently pinned boundary.
            trusted = TrustedApprovalConfiguration.model_validate(trusted_approval.model_dump())
        except Exception:
            # A malformed copied model can carry caller-defined datetime/tzinfo
            # objects or fail serialization. Never expose their exception text.
            blockers.add("approval_invalid")

    valid_bytes = True
    for data, missing, invalid in (
        (manifest_bytes, "manifest_missing", "manifest_invalid"),
        (approval_bytes, "approval_missing", "approval_invalid"),
    ):
        if data is None:
            blockers.add(missing)
            valid_bytes = False
        elif type(data) is not bytes or not 0 < len(data) <= MAX_RECORD_BYTES:
            blockers.add(invalid)
            valid_bytes = False

    records = None
    if valid_bytes and trusted is not None:
        try:
            records = verify_declaration_bytes(
                manifest_bytes, approval_bytes, trusted, now=assessed_at
            )
        except BoundaryFailure as exc:
            blockers.add(exc.code)

    custody_matched = False
    if config is not None:
        if config.custody is None:
            blockers.add("custody_declaration_missing")
        elif records is not None:
            custody_matched = _custody_matches(config.custody, records)
            if not custody_matched:
                blockers.add("custody_declaration_mismatch")

    summary = None
    if records is not None:
        summary = MatchedRecordSummary(
            schema_version=1,
            manifest=records.approval.manifest,
            approval_record_id=records.approval.record_id,
            approval_record_sha256=records.approval_sha256,
            runtime_requirement=records.manifest.runtime,
        )
    return PreparationReport(
        schema_version=1,
        assessed_at_utc=assessed_at,
        platform_supported=supported,
        configuration_sha256=(
            hashlib.sha256(configuration_bytes).hexdigest() if config is not None else None
        ),
        matched_records=summary,
        custody_declaration_matched=custody_matched,
        blockers=tuple(sorted(blockers)),
    )
