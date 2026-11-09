"""Metadata-only D1-02 preparation; matching declarations never enables kernel use.

Callers supply bounded record bytes and independently pinned trust. This module
does not discover/read paths, inspect kernel bytes, query SPICE or start workers.
Custody declarations are review material, not independently verified custody.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Annotated, Literal, Self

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
    https_reference,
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


CustodyEvidenceStatus = Literal["pending", "supplied", "independently_verified"]
OperationPermission = Literal["deferred", "permitted"]


class CustodyEvidence(VersionedRecord):
    """Event evidence, separate from approved identity and operational permission.

    ``pending`` deliberately permits partial future facts: it can describe no
    roles, selected roles with no acquisition, or an incomplete supply record.
    It cannot claim independent verification. ``supplied`` and
    ``independently_verified`` require progressively complete evidence.
    """

    custody_reference: Reference
    status: CustodyEvidenceStatus
    custodian: Identifier | None
    independent_verifier: Identifier | None
    acquisition_source_url: Reference | None
    supplied_at_utc: datetime | None
    byte_size: Annotated[int, Field(gt=0)] | None
    custodian_sha256: SHA256 | None
    custody_chain_reference: Reference | None
    restricted_evidence_channel_reference: Identifier | None
    independently_verified_at_utc: datetime | None
    independent_verifier_sha256: SHA256 | None
    verification_reference: Reference | None

    @field_validator("acquisition_source_url")
    @classmethod
    def source_reference(cls, value: str | None) -> str | None:
        """Require an HTTPS acquisition source when a future event supplies one."""
        return None if value is None else https_reference(value)

    @field_validator("supplied_at_utc", "independently_verified_at_utc", mode="before")
    @classmethod
    def optional_event_timestamp(cls, value: object) -> datetime | None:
        """Keep unavailable future timestamps null rather than manufacturing dates."""
        return None if value is None else utc_timestamp(value)

    @field_validator("byte_size", mode="before")
    @classmethod
    def integer_byte_size(cls, value: object) -> object:
        """Reject booleans and floats rather than coercing an observed size."""
        if value is not None and type(value) is not int:
            raise ValueError("integer byte size required")
        return value

    @field_validator(
        "custody_reference",
        "custody_chain_reference",
        "verification_reference",
    )
    @classmethod
    def evidence_reference(cls, value: str | None) -> str | None:
        """Retain opaque nonblank references without resolving a private channel."""
        if value is not None and (
            not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)
        ):
            raise ValueError("evidence reference required")
        return value

    @model_validator(mode="after")
    def coherent_event(self) -> Self:
        """Keep pending facts auditable without treating them as verified evidence."""
        if (self.custodian is None) != (self.independent_verifier is None):
            raise ValueError("both event roles or neither role required")
        if (
            self.custodian is not None
            and self.custodian.casefold() == self.independent_verifier.casefold()
        ):
            raise ValueError("independent verifier required")
        supply = (
            self.custodian,
            self.independent_verifier,
            self.acquisition_source_url,
            self.supplied_at_utc,
            self.byte_size,
            self.custodian_sha256,
            self.custody_chain_reference,
            self.restricted_evidence_channel_reference,
        )
        verified = (
            self.independently_verified_at_utc,
            self.independent_verifier_sha256,
            self.verification_reference,
        )
        if self.status == "pending":
            if any(item is not None for item in verified):
                raise ValueError("pending evidence cannot claim independent verification")
        elif any(item is None for item in supply):
            raise ValueError("complete supply evidence required")
        if self.status == "supplied" and any(item is not None for item in verified):
            raise ValueError("supplied evidence cannot claim verification")
        if self.status == "independently_verified":
            if any(item is None for item in verified):
                raise ValueError("complete independent verification required")
            if self.custodian_sha256 != self.independent_verifier_sha256:
                raise ValueError("independent digest mismatch")
        return self


class OperationPermissions(VersionedRecord):
    """Independent declared permissions; this record never enables a backend."""

    authority_reference: Reference | None
    acquisition_or_supply: OperationPermission
    private_storage: OperationPermission
    integrity_inspection: OperationPermission
    ephemeral_snapshot: OperationPermission
    native_loading: OperationPermission
    scientific_execution: OperationPermission

    @field_validator("authority_reference")
    @classmethod
    def permission_reference(cls, value: str | None) -> str | None:
        """Require a nonblank reference only when an authority is declared."""
        if value is not None and (
            not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)
        ):
            raise ValueError("permission reference required")
        return value

    @model_validator(mode="after")
    def authority_for_permitted_operations(self) -> Self:
        """A declared permission cannot be anonymous or implied by custody facts."""
        values = (
            self.acquisition_or_supply,
            self.private_storage,
            self.integrity_inspection,
            self.ephemeral_snapshot,
            self.native_loading,
            self.scientific_execution,
        )
        if ("permitted" in values) != (self.authority_reference is not None):
            raise ValueError("authority reference required for permitted operations")
        return self


class LifecycleAccountability(VersionedRecord):
    """Ownership references for future revocation and private-residue handling."""

    revocation_owner: Identifier | None
    revocation_responsibility_reference: Reference | None
    crash_residue_owner: Identifier | None
    crash_residue_inspection_reference: Reference | None
    cleanup_owner: Identifier | None
    cleanup_responsibility_reference: Reference | None

    @field_validator(
        "revocation_responsibility_reference",
        "crash_residue_inspection_reference",
        "cleanup_responsibility_reference",
    )
    @classmethod
    def accountability_reference(cls, value: str | None) -> str | None:
        """Keep private procedures as opaque references rather than paths or content."""
        if value is not None and (
            not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)
        ):
            raise ValueError("accountability reference required")
        return value

    @model_validator(mode="after")
    def paired_accountability(self) -> Self:
        """An owner and a responsibility reference are meaningful only together."""
        pairs = (
            (self.revocation_owner, self.revocation_responsibility_reference),
            (self.crash_residue_owner, self.crash_residue_inspection_reference),
            (self.cleanup_owner, self.cleanup_responsibility_reference),
        )
        if any((owner is None) != (reference is None) for owner, reference in pairs):
            raise ValueError("accountability owner and reference required together")
        return self


class GovernanceDeclaration(VersionedRecord):
    """Optional metadata-only assembly of evidence, permissions and accountability."""

    custody_evidence: CustodyEvidence
    operation_permissions: OperationPermissions
    lifecycle: LifecycleAccountability


class PreparationConfiguration(VersionedRecord):
    """Explicit operator path declarations, validated lexically and never opened."""

    configuration_id: Identifier
    manifest_path: Reference = Field(repr=False)
    kernel_root: Reference = Field(repr=False)
    custody: CustodyDeclaration | None
    governance: GovernanceDeclaration | None = None

    @field_validator("manifest_path", "kernel_root")
    @classmethod
    def declared_absolute_path(cls, value: str) -> str:
        """Reuse the accepted POSIX lexical contract without filesystem access."""
        try:
            absolute_components(value)
        except BoundaryFailure:
            raise ValueError("explicit secure path declaration required") from None
        return value

    @model_validator(mode="after")
    def governance_bindings(self) -> Self:
        """Bind fully declared governance facts without enabling real operations."""
        if self.governance is None:
            return self
        evidence = self.governance.custody_evidence
        permissions = self.governance.operation_permissions
        permitted = {
            "ephemeral_snapshot": permissions.ephemeral_snapshot,
            "native_loading": permissions.native_loading,
            "scientific_execution": permissions.scientific_execution,
        }
        if (
            "permitted" in permissions.model_dump().values()
            and evidence.status != "independently_verified"
        ):
            raise ValueError("verified custody evidence required for permitted operations")
        if self.custody is not None:
            if evidence.status != "independently_verified":
                raise ValueError("verified event evidence required for custody declaration")
            if (
                evidence.custody_reference != self.custody.record_id
                or evidence.custodian != self.custody.custodian
                or evidence.independent_verifier != self.custody.independent_verifier
                or evidence.custody_chain_reference != self.custody.custody_chain_reference
                or evidence.verification_reference != self.custody.verification_reference
                or evidence.custodian_sha256 != self.custody.kernel.sha256
            ):
                raise ValueError("custody event binding mismatch")
        lifecycle = self.governance.lifecycle
        if permitted["ephemeral_snapshot"] == "permitted" and (
            lifecycle.crash_residue_owner is None or lifecycle.cleanup_owner is None
        ):
            raise ValueError("snapshot accountability required")
        if (
            permitted["native_loading"] == "permitted"
            or permitted["scientific_execution"] == "permitted"
        ) and lifecycle.revocation_owner is None:
            raise ValueError("revocation accountability required")
        return self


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
    governance_status: Literal["not_declared", "pending", "supplied", "independently_verified"] = (
        "not_declared"
    )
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
        governance_status=(
            "not_declared"
            if config is None or config.governance is None
            else config.governance.custody_evidence.status
        ),
        blockers=tuple(sorted(blockers)),
    )
