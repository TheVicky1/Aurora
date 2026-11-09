"""Strict reference-planning evidence, with no scientific execution capability.

Sources, expected values and runtime contexts are declarations for review. This
module neither queries a runtime nor accepts observations or scientific passes.
It deliberately does not depend on the separate #19 preparation implementation.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self, get_args

from pydantic import Field, field_validator, model_validator

from simulator.ephemeris.manifests import (
    SHA256,
    ApprovedKernelIdentity,
    ApprovedManifestIdentity,
    Identifier,
    Reference,
    RuntimeRequirement,
    Version,
    VersionedRecord,
    https_reference,
    strict_json,
)
from simulator.ephemeris.runtime import KernelTimeError

CaseID = Literal["R1", "R2", "R3", "R4", "R5", "R6", "R7"]
EvidenceKind = Literal["independent_absolute_reference", "metamorphic_check", "negative_control"]
PropertyKind = Literal["offset_equivalence", "leap_boundary", "repeatability"]
NegativeScenario = Literal[
    "missing_kernel",
    "wrong_kernel",
    "unapproved_kernel",
    "runtime_identity_mismatch",
    "kernel_load_failure",
    "invalid_datetime",
]
FiniteNumber = Annotated[float, Field(allow_inf_nan=False)]
Tolerance = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=1, le=100)]
InputTimestamp = Annotated[str, Field(min_length=20, max_length=32)]
UTC_INPUT = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$"
)
CASE_KINDS = {
    "R1": ("independent_absolute_reference", None),
    "R2": ("independent_absolute_reference", None),
    "R3": ("metamorphic_check", "offset_equivalence"),
    "R4": ("independent_absolute_reference", None),
    "R5": ("metamorphic_check", "leap_boundary"),
    "R6": ("metamorphic_check", "repeatability"),
    "R7": ("negative_control", None),
}


def _instant(value: str) -> datetime:
    """Normalize representable aware inputs without a kernel or UTC/ET assumption."""
    if not UTC_INPUT.fullmatch(value) or value.endswith("-00:00"):
        raise ValueError("explicit offset timestamp required")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except OverflowError:
        raise ValueError("representable UTC instant required") from None


class ReferenceCase(VersionedRecord):
    """A proposed R1–R7 case; approved scientific inputs/results remain absent."""

    case_id: CaseID
    case_revision: Version
    evidence_kind: EvidenceKind
    property_kind: PropertyKind | None
    input_utc: Annotated[tuple[InputTimestamp, ...], Field(min_length=1, max_length=2)]
    source_url: Reference | None
    source_location: Reference | None
    source_inspected_on: Annotated[str, Field(min_length=10, max_length=10)] | None
    source_review_status: Literal["proposed", "pending_independent_evidence"]
    published_expected_et_seconds: FiniteNumber | None
    published_decimal_places: Annotated[int, Field(ge=0, le=16)] | None
    expected_relationship: Reference | None
    candidate_lsk_version: Version
    proposed_absolute_tolerance_seconds: Tolerance | None
    proposed_relative_tolerance: Tolerance | None
    tolerance_proposal_rationale: Reference | None
    approved_absolute_tolerance_seconds: None
    approved_kernel_sha256: None
    observed_et_seconds: None
    planned_repetitions: Count
    actual_repetitions: Literal[0]
    negative_scenarios: Annotated[tuple[NegativeScenario, ...], Field(max_length=6)]
    status: Literal["blocked"]
    reason: Reference

    @field_validator("input_utc", "negative_scenarios", mode="before")
    @classmethod
    def freeze_arrays(cls, value: object) -> object:
        """Accept JSON arrays and immutable tuples, not arbitrary iterables."""
        return tuple(value) if type(value) is list else value

    @field_validator("actual_repetitions", mode="before")
    @classmethod
    def no_execution_count(cls, value: object) -> object:
        """Neither booleans nor numerical coercion can claim an execution count."""
        if type(value) is not int:
            raise ValueError("integer count required")
        return value

    @field_validator("source_url")
    @classmethod
    def proposed_source(cls, value: str | None) -> str | None:
        """Record an HTTPS citation without fetching it or approving it."""
        return None if value is None else https_reference(value)

    @field_validator(
        "source_location", "expected_relationship", "tolerance_proposal_rationale", "reason"
    )
    @classmethod
    def meaningful_metadata(cls, value: str | None) -> str | None:
        """Blank or control-bearing text cannot substitute for evidence metadata."""
        if value is not None and (
            not value.strip()
            or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value)
        ):
            raise ValueError("meaningful metadata required")
        return value

    @field_validator("source_inspected_on")
    @classmethod
    def inspection_date(cls, value: str | None) -> str | None:
        """An inspection date identifies document inspection, not execution."""
        if value is not None and (
            not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
            or date.fromisoformat(value).isoformat() != value
        ):
            raise ValueError("ISO inspection date required")
        return value

    @model_validator(mode="after")
    def coherent_plan(self) -> Self:
        """Prevent category changes, invented precision or contradictory plans."""
        if (self.evidence_kind, self.property_kind) != CASE_KINDS[self.case_id]:
            raise ValueError("case classification mismatch")
        instants = tuple(_instant(value) for value in self.input_utc)
        if self.case_id in {"R1", "R2", "R7"} and len(instants) != 1:
            raise ValueError("one input required")
        if self.case_id == "R2" and (
            instants[0].year >= 2000
            or (
                self.published_expected_et_seconds is not None
                and self.published_expected_et_seconds >= 0
            )
        ):
            raise ValueError("pre-2000 input and independently sourced negative ET required")
        if self.case_id in {"R3", "R4"} and (len(instants) != 2 or instants[0] != instants[1]):
            raise ValueError("equivalent input pair required")
        if self.case_id == "R4" and instants[0].microsecond == 0:
            raise ValueError("fractional input required")
        if self.case_id == "R5" and (len(instants) != 2 or instants[0] >= instants[1]):
            raise ValueError("ordered distinct input pair required")
        if self.case_id == "R6" and (len(instants) != 2 or instants[0] == instants[1]):
            raise ValueError("distinct repeatability inputs required")
        if self.evidence_kind != "independent_absolute_reference" and (
            self.published_expected_et_seconds is not None
            or self.published_decimal_places is not None
        ):
            raise ValueError("property/control is not an absolute reference")
        if self.published_expected_et_seconds is not None:
            if (
                self.source_url is None
                or self.source_location is None
                or self.source_inspected_on is None
                or self.published_decimal_places is None
                or self.source_review_status != "proposed"
            ):
                raise ValueError("independent source/precision required")
        elif self.published_decimal_places is not None:
            raise ValueError("precision without reference value")
        if self.evidence_kind != "metamorphic_check" and (self.expected_relationship is not None):
            raise ValueError("only a metamorphic check may declare a property")
        proposal = (
            self.proposed_absolute_tolerance_seconds,
            self.proposed_relative_tolerance,
            self.tolerance_proposal_rationale,
        )
        if any(v is not None for v in proposal) and any(v is None for v in proposal):
            raise ValueError("complete tolerance proposal required")
        if self.case_id == "R7":
            if set(self.negative_scenarios) != set(get_args(NegativeScenario)) or any(
                v is not None for v in proposal
            ):
                raise ValueError("distinct negative scenarios without numerical tolerance required")
        elif self.negative_scenarios:
            raise ValueError("unexpected negative scenarios")
        if self.case_id != "R6" and self.planned_repetitions != 1:
            raise ValueError("repeatability plan belongs to R6")
        if self.case_id == "R6" and self.planned_repetitions != 10:
            raise ValueError("R6 requires exactly ten planned attempts per input")
        return self


class ReferenceCatalog(VersionedRecord):
    """Complete ordered preparation matrix; no execution-authorizing switch."""

    scope: Literal["pending_reference_metadata_only"]
    scientific_execution_authorized: Literal[False]
    custody_gate: Reference
    reference_gate: Reference
    cases: Annotated[tuple[ReferenceCase, ...], Field(min_length=7, max_length=7)]

    _gates = field_validator("custody_gate", "reference_gate")(https_reference)
    _arrays = field_validator("cases", mode="before")(ReferenceCase.freeze_arrays.__func__)

    @field_validator("scientific_execution_authorized", mode="before")
    @classmethod
    def no_authorization(cls, value: object) -> object:
        """JSON false is a fixed scope declaration, never a permissive flag."""
        if value is not False:
            raise ValueError("scientific execution is not authorized")
        return value

    @model_validator(mode="after")
    def complete_matrix(self) -> Self:
        """Reject omitted, duplicate or reordered cases rather than hiding gaps."""
        if tuple(case.case_id for case in self.cases) != tuple(CASE_KINDS):
            raise ValueError("ordered R1-R7 matrix required")
        if _instant(self.cases[2].input_utc[0]) != _instant(self.cases[0].input_utc[0]):
            raise ValueError("R3 must target the R1 instant")
        repeat_inputs = {_instant(value) for value in self.cases[5].input_utc}
        if repeat_inputs != {
            _instant(self.cases[0].input_utc[0]),
            _instant(self.cases[1].input_utc[0]),
        }:
            raise ValueError("R6 must plan repetition of R1 and R2")
        return self


class ReferenceContextDeclaration(VersionedRecord):
    """Optional future provenance declarations; never verified runtime/custody."""

    manifest: ApprovedManifestIdentity | None
    kernel: ApprovedKernelIdentity | None
    approval_record_id: Identifier | None
    approval_record_sha256: SHA256 | None
    runtime: RuntimeRequirement | None
    python_version: Version | None
    platform: Identifier | None
    source_commit: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")] | None
    verification_status: Literal["not_verified"] = "not_verified"


Blocker = Literal[
    "scientific_execution_not_authorized",
    "kernel_custody_unavailable",
    "runtime_context_unverified",
    "reference_review_pending",
    "reference_case_missing",
    "reference_case_invalid",
    "runtime_context_missing",
    "runtime_context_incomplete",
    "runtime_context_invalid",
    "independent_reference_missing",
    "tolerance_not_approved",
    "property_definition_missing",
]
Failure = Literal["reference_case_invalid", "runtime_context_invalid"]
MANDATORY_BLOCKERS = frozenset(
    {
        "scientific_execution_not_authorized",
        "kernel_custody_unavailable",
        "runtime_context_unverified",
        "reference_review_pending",
    }
)


class ReferenceAssessment(VersionedRecord):
    """Metadata-validation outcome; no observed ET or scientific-pass state exists."""

    assessment_scope: Literal["metadata_only"] = "metadata_only"
    assessment_status: Literal["blocked", "failed"]
    case_id: CaseID | None
    case_revision: Version | None
    evidence_kind: EvidenceKind | None
    case_model_sha256: SHA256 | None
    context_model_sha256: SHA256 | None
    normalized_utc_inputs: Annotated[tuple[InputTimestamp, ...], Field(max_length=2)]
    planned_repetitions: Count | None
    blockers: Annotated[tuple[Blocker, ...], Field(max_length=12)]
    failure_codes: Annotated[tuple[Failure, ...], Field(max_length=2)]
    actual_repetitions: Literal[0] = 0
    observed_et_seconds: None = None
    residual_seconds: None = None
    execution_provenance: None = None
    scientific_execution_status: Literal["not_executed"] = "not_executed"
    scientific_acceptance_status: Literal["not_established"] = "not_established"

    _count = field_validator("actual_repetitions", mode="before")(
        ReferenceCase.no_execution_count.__func__
    )

    @model_validator(mode="after")
    def coherent_assessment(self) -> Self:
        """Keep failures, blocked reasons and absent execution evidence consistent."""
        if self.blockers != tuple(sorted(set(self.blockers))) or self.failure_codes != tuple(
            sorted(set(self.failure_codes))
        ):
            raise ValueError("unique ordered diagnostics required")
        if not MANDATORY_BLOCKERS.issubset(self.blockers):
            raise ValueError("scientific gates required")
        if (self.assessment_status == "failed") != bool(self.failure_codes):
            raise ValueError("failure classification mismatch")
        if set(self.failure_codes) != {
            b for b in self.blockers if b in {"reference_case_invalid", "runtime_context_invalid"}
        }:
            raise ValueError("failure diagnostics mismatch")
        if {"reference_case_missing", "reference_case_invalid"}.issubset(self.blockers):
            raise ValueError("contradictory case state")
        if "independent_reference_missing" in self.blockers and self.case_id not in {
            "R1",
            "R2",
            "R4",
            "R5",
        }:
            raise ValueError("independent reference scope mismatch")
        if "property_definition_missing" in self.blockers and self.case_id not in {
            "R3",
            "R5",
            "R6",
        }:
            raise ValueError("property scope mismatch")
        if self.case_id is None:
            if (
                any(
                    v is not None
                    for v in (
                        self.case_revision,
                        self.evidence_kind,
                        self.case_model_sha256,
                        self.planned_repetitions,
                    )
                )
                or self.normalized_utc_inputs
                or not {"reference_case_missing", "reference_case_invalid"}.intersection(
                    self.blockers
                )
            ):
                raise ValueError("absent case metadata required")
        elif (
            any(
                v is None
                for v in (
                    self.case_revision,
                    self.evidence_kind,
                    self.case_model_sha256,
                    self.planned_repetitions,
                )
            )
            or not self.normalized_utc_inputs
            or {"reference_case_missing", "reference_case_invalid"}.intersection(self.blockers)
        ):
            raise ValueError("matched case metadata required")
        if self.case_id is not None:
            if self.evidence_kind != CASE_KINDS[self.case_id][0]:
                raise ValueError("case category mismatch")
            if ("tolerance_not_approved" in self.blockers) != (self.case_id != "R7"):
                raise ValueError("tolerance gate mismatch")
            for value in self.normalized_utc_inputs:
                if (
                    _instant(value).isoformat(timespec="microseconds").replace("+00:00", "Z")
                    != value
                ):
                    raise ValueError("canonical UTC assessment input required")
            instants = tuple(_instant(value) for value in self.normalized_utc_inputs)
            if len(instants) != (1 if self.case_id in {"R1", "R2", "R7"} else 2):
                raise ValueError("case input count mismatch")
            if self.case_id in {"R3", "R4"} and instants[0] != instants[1]:
                raise ValueError("case offset-equivalence mismatch")
            if self.case_id == "R4" and instants[0].microsecond == 0:
                raise ValueError("fractional case input required")
            if self.case_id == "R2" and instants[0].year >= 2000:
                raise ValueError("pre-2000 case input required")
            if self.case_id == "R5" and instants[0] >= instants[1]:
                raise ValueError("ordered leap-boundary endpoints required")
            if self.case_id == "R6" and instants[0] == instants[1]:
                raise ValueError("distinct repetition targets required")
            if self.case_id != "R6" and self.planned_repetitions != 1:
                raise ValueError("repetition scope mismatch")
            if self.case_id == "R6" and self.planned_repetitions != 10:
                raise ValueError("R6 requires exactly ten planned attempts per input")
        context_problems = {
            "runtime_context_missing",
            "runtime_context_incomplete",
            "runtime_context_invalid",
        }.intersection(self.blockers)
        if len(context_problems) > 1:
            raise ValueError("contradictory context state")
        if self.context_model_sha256 is None:
            if not {"runtime_context_missing", "runtime_context_invalid"}.intersection(
                self.blockers
            ):
                raise ValueError("missing context reason required")
        elif {"runtime_context_missing", "runtime_context_invalid"}.intersection(self.blockers):
            raise ValueError("context digest state mismatch")
        return self


def parse_reference_catalog(data: bytes) -> ReferenceCatalog:
    """Strict bounded parser with sanitized errors, never raw validation inputs."""
    try:
        if type(data) is not bytes:
            raise ValueError("bytes required")
        raw = strict_json(data)
        if type(raw.get("schema_version")) is not int:
            raise ValueError("integer schema required")
        if raw["schema_version"] != 1:
            raise KernelTimeError("schema_unsupported")
        return ReferenceCatalog.model_validate(raw)
    except KernelTimeError:
        raise
    except Exception:
        raise KernelTimeError("invalid_input") from None


def assess_reference_case(
    case: ReferenceCase | None = None, *, context: ReferenceContextDeclaration | None = None
) -> ReferenceAssessment:
    """Validate and fingerprint metadata without calling any scientific backend.

    model_copy/model_construct inputs are revalidated from their dumped fields.
    Hashes identify normalized model JSON, not original kernel/approval file bytes.
    Failed means metadata validation failed, never an executed scientific result.
    """
    blockers: set[Blocker] = set(MANDATORY_BLOCKERS)
    failures: set[Failure] = set()
    validated = None
    if case is None:
        blockers.add("reference_case_missing")
    else:
        try:
            if type(case) is not ReferenceCase:
                raise ValueError("typed reference case required")
            validated = ReferenceCase.model_validate(case.model_dump(warnings="error"))
        except Exception:
            blockers.add("reference_case_invalid")
            failures.add("reference_case_invalid")

    context_digest = None
    if context is None:
        blockers.add("runtime_context_missing")
    else:
        try:
            if type(context) is not ReferenceContextDeclaration:
                raise ValueError("typed context required")
            declaration = ReferenceContextDeclaration.model_validate(
                context.model_dump(warnings="error")
            )
            context_digest = hashlib.sha256(declaration.model_dump_json().encode()).hexdigest()
            if any(value is None for value in declaration.model_dump().values()):
                blockers.add("runtime_context_incomplete")
        except Exception:
            blockers.add("runtime_context_invalid")
            failures.add("runtime_context_invalid")

    if validated is not None:
        if validated.case_id != "R7":
            blockers.add("tolerance_not_approved")
        if (
            validated.case_id in {"R1", "R2", "R4"}
            and (validated.published_expected_et_seconds is None)
            or validated.case_id == "R5"
            and validated.source_review_status == ("pending_independent_evidence")
        ):
            blockers.add("independent_reference_missing")
        if validated.evidence_kind == "metamorphic_check" and (
            validated.expected_relationship is None
        ):
            blockers.add("property_definition_missing")

    return ReferenceAssessment(
        schema_version=1,
        assessment_status="failed" if failures else "blocked",
        case_id=validated.case_id if validated else None,
        case_revision=validated.case_revision if validated else None,
        evidence_kind=validated.evidence_kind if validated else None,
        case_model_sha256=(
            hashlib.sha256(validated.model_dump_json().encode()).hexdigest() if validated else None
        ),
        context_model_sha256=context_digest,
        normalized_utc_inputs=tuple(
            _instant(value).isoformat(timespec="microseconds").replace("+00:00", "Z")
            for value in validated.input_utc
        )
        if validated
        else (),
        planned_repetitions=validated.planned_repetitions if validated else None,
        blockers=tuple(sorted(blockers)),
        failure_codes=tuple(sorted(failures)),
    )
