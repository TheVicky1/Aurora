"""Inert reference-runner preparation: declarations/plans, never execution.

Source and frozen-tolerance records are unverified review inputs. No record, hash
or complete plan enables a runtime. This module has no backend callback, file or
network operation and does not depend on the unmerged operational PR.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Annotated, Literal, Self, get_args

from pydantic import Field, field_validator, model_validator

from simulator.ephemeris.manifests import (
    SHA256,
    Reference,
    Version,
    VersionedRecord,
    https_reference,
    strict_json,
    utc_timestamp,
)
from simulator.ephemeris.reference_evidence import (
    Count,
    FiniteNumber,
    InputTimestamp,
    NegativeScenario,
    ReferenceAssessment,
    ReferenceCase,
    ReferenceContextDeclaration,
    Tolerance,
    _instant,
    assess_reference_case,
)
from simulator.ephemeris.runtime import KernelTimeError

ABSOLUTE_CASES = {"R1", "R2", "R4"}
SOURCE_CASES = ABSOLUTE_CASES | {"R5"}
DeclarationState = Literal[
    "not_required", "missing", "invalid", "mismatched", "declared_unverified"
]
ComparisonKind = Literal[
    "absolute_et", "offset_equivalence", "leap_interval", "repeatability", "negative_controls"
]
COMPARISONS = {
    "R1": "absolute_et",
    "R2": "absolute_et",
    "R3": "offset_equivalence",
    "R4": "absolute_et",
    "R5": "leap_interval",
    "R6": "repeatability",
    "R7": "negative_controls",
}


def _digest(model: VersionedRecord) -> str:
    """Fingerprint validated normalized metadata, not original scientific bytes."""
    return hashlib.sha256(model.model_dump_json().encode()).hexdigest()


class IndependentReferenceDeclaration(VersionedRecord):
    """A cited expected value/interval for review, never an independently verified oracle."""

    case_id: Literal["R1", "R2", "R4", "R5"]
    case_model_sha256: SHA256
    source_url: Reference
    source_location: Reference
    source_revision: Version
    source_inspected_on: Annotated[str, Field(min_length=10, max_length=10)]
    independence_statement: Reference
    input_utc: Annotated[tuple[InputTimestamp, ...], Field(min_length=1, max_length=2)]
    candidate_lsk_version: Version
    published_expected_et_seconds: FiniteNumber | None
    published_interval_tdb_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None
    published_decimal_places: Annotated[int, Field(ge=0, le=16)]
    verification_status: Literal["unverified_declaration"] = "unverified_declaration"

    _url = field_validator("source_url")(https_reference)
    _arrays = field_validator("input_utc", mode="before")(ReferenceCase.freeze_arrays.__func__)
    _date = field_validator("source_inspected_on")(ReferenceCase.inspection_date.__func__)
    _metadata = field_validator(
        "source_url", "source_location", "source_revision", "independence_statement"
    )(ReferenceCase.meaningful_metadata.__func__)

    @model_validator(mode="after")
    def coherent_reference(self) -> Self:
        """Keep interval/absolute evidence separate and retain original source precision."""
        instants = tuple(_instant(value) for value in self.input_utc)
        if self.case_id == "R5":
            if (
                self.published_expected_et_seconds is not None
                or self.published_interval_tdb_seconds is None
                or len(instants) != 2
                or instants[0] >= instants[1]
            ):
                raise ValueError("published ordered interval reference required")
        elif (
            len(instants) != 1
            or self.published_expected_et_seconds is None
            or self.published_interval_tdb_seconds is not None
        ):
            raise ValueError("one independent absolute reference required")
        if self.case_id == "R2" and (
            instants[0].year >= 2000 or self.published_expected_et_seconds >= 0
        ):
            raise ValueError("independent pre-2000 negative reference required")
        if self.case_id == "R4" and instants[0].microsecond == 0:
            raise ValueError("fractional independent reference required")
        return self


class FrozenToleranceDeclaration(VersionedRecord):
    """Claimed reviewer-frozen comparison metadata; pinning does not authenticate review."""

    case_model_sha256: SHA256
    context_model_sha256: SHA256
    source_model_sha256: SHA256 | None
    comparison_kind: Literal["absolute_et", "offset_equivalence", "leap_interval", "repeatability"]
    absolute_tolerance_seconds: Tolerance
    relative_tolerance: Literal[0.0]
    tolerance_rationale: Reference
    review_reference: Reference
    reviewer_login: Literal["TheVicky1"]
    reviewer_account_id: Literal[224829651]
    declared_frozen_at_utc: datetime
    verification_status: Literal["unverified_declaration"] = "unverified_declaration"

    _rationale = field_validator("tolerance_rationale", "review_reference")(
        ReferenceCase.meaningful_metadata.__func__
    )
    _review = field_validator("review_reference")(https_reference)

    @field_validator("relative_tolerance", mode="before")
    @classmethod
    def exact_zero_relative(cls, value: object) -> object:
        """Retain the current zero-relative proposal without bool/string coercion."""
        if type(value) not in (int, float) or value != 0:
            raise ValueError("zero numerical relative tolerance required")
        return 0.0

    @field_validator("reviewer_account_id", mode="before")
    @classmethod
    def exact_authority(cls, value: object) -> object:
        """Do not coerce the declared reviewer identity."""
        if type(value) is not int:
            raise ValueError("integer reviewer required")
        return value

    @field_validator("declared_frozen_at_utc", mode="before")
    @classmethod
    def safe_timestamp(cls, value: object) -> datetime:
        """Reject malformed/overflowing timezone objects as model validation errors."""
        try:
            return utc_timestamp(value)
        except Exception:
            raise ValueError("representable aware freeze timestamp required") from None

    @model_validator(mode="after")
    def source_scope(self) -> Self:
        """Absolute/interval declarations need source binding; properties have no oracle."""
        if (self.source_model_sha256 is not None) != (
            self.comparison_kind in {"absolute_et", "leap_interval"}
        ):
            raise ValueError("comparison source binding mismatch")
        return self


class AttemptPlan(VersionedRecord):
    """One group of future attempts; no worker is started or result accepted."""

    input_utc: InputTimestamp
    input_index: Annotated[int, Field(ge=0, le=1)]
    planned_attempt_count: Count
    negative_scenario: NegativeScenario | None
    worker_policy: Literal["fresh_single_use"] = "fresh_single_use"

    @field_validator("input_utc")
    @classmethod
    def canonical_utc(cls, value: str) -> str:
        """Plan only canonical microsecond UTC understood by the accepted boundary."""
        if _instant(value).isoformat(timespec="microseconds").replace("+00:00", "Z") != value:
            raise ValueError("canonical microsecond UTC required")
        return value


def _attempts(assessment: ReferenceAssessment) -> tuple[AttemptPlan, ...]:
    """Create a deterministic plan from valid case metadata, never from observations."""
    if assessment.case_id is None:
        return ()
    if assessment.case_id == "R7":
        return tuple(
            AttemptPlan(
                schema_version=1,
                input_utc=assessment.normalized_utc_inputs[0],
                input_index=0,
                planned_attempt_count=1,
                negative_scenario=scenario,
            )
            for scenario in get_args(NegativeScenario)
        )
    return tuple(
        AttemptPlan(
            schema_version=1,
            input_utc=value,
            input_index=index,
            planned_attempt_count=assessment.planned_repetitions,
            negative_scenario=None,
        )
        for index, value in enumerate(assessment.normalized_utc_inputs)
    )


def _diagnostics(assessment: ReferenceAssessment, source: str, tolerance: str) -> tuple[str, ...]:
    """Mandatory scientific gates cannot be removed by complete declarations."""
    result = set(assessment.blockers) | {
        "execution_backend_not_connected",
        "comparison_rule_review_pending",
    }
    for name, state in (("reference_source", source), ("frozen_tolerance", tolerance)):
        if state != "not_required":
            result.add(f"{name}_{state}")
    return tuple(sorted(result))


class RunnerPreparationReport(VersionedRecord):
    """Persistable preparation report, with no ready/pass/executed state."""

    scope: Literal["runner_preparation_only"] = "runner_preparation_only"
    preparation_status: Literal["blocked", "failed"]
    reference_assessment: ReferenceAssessment
    source_state: DeclarationState
    source_model_sha256: SHA256 | None
    frozen_tolerance_state: DeclarationState
    frozen_tolerance_model_sha256: SHA256 | None
    comparison_kind: ComparisonKind | None
    attempts: Annotated[tuple[AttemptPlan, ...], Field(max_length=6)]
    planned_total_attempts: Annotated[int, Field(ge=0, le=200)]
    blockers: Annotated[tuple[Annotated[str, Field(max_length=80)], ...], Field(max_length=24)]
    actual_attempt_count: Literal[0] = 0
    observations: None = None
    residuals: None = None
    execution_provenance: None = None
    scientific_execution_status: Literal["not_executed"] = "not_executed"
    scientific_acceptance_status: Literal["not_established"] = "not_established"

    _actual = field_validator("actual_attempt_count", mode="before")(
        ReferenceCase.no_execution_count.__func__
    )

    @model_validator(mode="after")
    def coherent_report(self) -> Self:
        """Bind schedule/diagnostics to revalidated cases rather than user-written totals."""
        try:
            assessment = ReferenceAssessment.model_validate(
                self.reference_assessment.model_dump(warnings="error")
            )
            attempts = tuple(
                AttemptPlan.model_validate(item.model_dump(warnings="error"))
                for item in self.attempts
            )
        except Exception:
            raise ValueError("validated report components required") from None
        if attempts != _attempts(assessment) or self.planned_total_attempts != sum(
            item.planned_attempt_count for item in attempts
        ):
            raise ValueError("deterministic planned attempts required")
        if self.comparison_kind != COMPARISONS.get(assessment.case_id):
            raise ValueError("case comparison mismatch")
        for state, digest, required in (
            (self.source_state, self.source_model_sha256, assessment.case_id in SOURCE_CASES),
            (
                self.frozen_tolerance_state,
                self.frozen_tolerance_model_sha256,
                assessment.case_id is not None and assessment.case_id != "R7",
            ),
        ):
            if (digest is not None) != (state in {"mismatched", "declared_unverified"}):
                raise ValueError("declaration digest state mismatch")
            if (state == "missing" and not required) or (state == "not_required" and required):
                raise ValueError("declaration requirement mismatch")
            if state == "declared_unverified" and not required:
                raise ValueError("unexpected declaration scope")
        if self.frozen_tolerance_state == "declared_unverified" and (
            assessment.context_model_sha256 is None
            or self.source_state
            != ("declared_unverified" if assessment.case_id in SOURCE_CASES else "not_required")
        ):
            raise ValueError("matched declaration context and source required")
        failed = assessment.assessment_status == "failed" or any(
            state in {"invalid", "mismatched"}
            for state in (self.source_state, self.frozen_tolerance_state)
        )
        if (self.preparation_status == "failed") != failed:
            raise ValueError("metadata failure classification mismatch")
        if self.blockers != _diagnostics(
            assessment, self.source_state, self.frozen_tolerance_state
        ):
            raise ValueError("complete deterministic blockers required")
        return self


def _parse(data: bytes, model: type[VersionedRecord]) -> VersionedRecord:
    """Parse bounded strict declaration JSON with sanitized domain errors."""
    try:
        if type(data) is not bytes:
            raise ValueError("bytes required")
        raw = strict_json(data)
        if type(raw.get("schema_version")) is not int:
            raise ValueError("integer schema required")
        if raw["schema_version"] != 1:
            raise KernelTimeError("schema_unsupported")
        return model.model_validate(raw)
    except KernelTimeError:
        raise
    except Exception:
        raise KernelTimeError("invalid_input") from None


def parse_independent_reference(data: bytes) -> IndependentReferenceDeclaration:
    """Read explicitly supplied metadata bytes, without opening files or URLs."""
    return _parse(data, IndependentReferenceDeclaration)


def parse_frozen_tolerance(data: bytes) -> FrozenToleranceDeclaration:
    """Parse declared frozen fields; this does not authenticate or accept a tolerance."""
    return _parse(data, FrozenToleranceDeclaration)


def _source_matches(source: IndependentReferenceDeclaration, case: ReferenceCase) -> bool:
    """Bind case, normalized instant(s), LSK context and any existing published target."""
    if source.case_id != case.case_id or source.case_model_sha256 != _digest(case):
        return False
    inputs = tuple(_instant(value) for value in source.input_utc)
    expected = tuple(_instant(value) for value in case.input_utc)
    if source.candidate_lsk_version != case.candidate_lsk_version:
        return False
    if inputs != (expected if case.case_id == "R5" else expected[:1]):
        return False
    if case.published_expected_et_seconds is not None and (
        source.published_expected_et_seconds != case.published_expected_et_seconds
        or source.published_decimal_places != case.published_decimal_places
        or source.source_url != case.source_url
        or source.source_location != case.source_location
    ):
        return False
    return True


def prepare_reference_run(
    case: ReferenceCase | None = None,
    *,
    context: ReferenceContextDeclaration | None = None,
    source: IndependentReferenceDeclaration | None = None,
    frozen_tolerance: FrozenToleranceDeclaration | None = None,
) -> RunnerPreparationReport:
    """Prepare a deterministic blocked schedule; never accept a backend or observations."""
    valid_case = None
    assessed_case = case
    if case is not None:
        try:
            if type(case) is not ReferenceCase:
                raise ValueError("typed case required")
            valid_case = ReferenceCase.model_validate(case.model_dump(warnings="error"))
            assessed_case = valid_case
        except Exception:
            assessed_case = object()  # Accepted assessor reports invalid, not missing.
    assessment = assess_reference_case(assessed_case, context=context)
    source_state: DeclarationState = (
        "missing" if assessment.case_id in SOURCE_CASES else "not_required"
    )
    source_digest = None
    if source is not None:
        try:
            if type(source) is not IndependentReferenceDeclaration:
                raise ValueError("typed source required")
            checked = IndependentReferenceDeclaration.model_validate(
                source.model_dump(warnings="error")
            )
            source_digest = _digest(checked)
            source_state = (
                "declared_unverified"
                if (valid_case is not None and _source_matches(checked, valid_case))
                else "mismatched"
            )
        except Exception:
            source_state, source_digest = "invalid", None
    tolerance_state: DeclarationState = (
        "missing"
        if (assessment.case_id is not None and assessment.case_id != "R7")
        else "not_required"
    )
    tolerance_digest = None
    if frozen_tolerance is not None:
        try:
            if type(frozen_tolerance) is not FrozenToleranceDeclaration:
                raise ValueError("typed tolerance required")
            checked = FrozenToleranceDeclaration.model_validate(
                frozen_tolerance.model_dump(warnings="error")
            )
            tolerance_digest = _digest(checked)
            matched = (
                assessment.case_id is not None
                and assessment.case_id != "R7"
                and checked.case_model_sha256 == assessment.case_model_sha256
                and checked.context_model_sha256 == assessment.context_model_sha256
                and checked.comparison_kind == COMPARISONS[assessment.case_id]
                and checked.source_model_sha256 == source_digest
                and source_state
                == ("declared_unverified" if assessment.case_id in SOURCE_CASES else "not_required")
            )
            tolerance_state = "declared_unverified" if matched else "mismatched"
        except Exception:
            tolerance_state, tolerance_digest = "invalid", None
    attempts = _attempts(assessment)
    failed = assessment.assessment_status == "failed" or any(
        state in {"invalid", "mismatched"} for state in (source_state, tolerance_state)
    )
    return RunnerPreparationReport(
        schema_version=1,
        preparation_status="failed" if failed else "blocked",
        reference_assessment=assessment,
        source_state=source_state,
        source_model_sha256=source_digest,
        frozen_tolerance_state=tolerance_state,
        frozen_tolerance_model_sha256=tolerance_digest,
        comparison_kind=COMPARISONS.get(assessment.case_id),
        attempts=attempts,
        planned_total_attempts=sum(item.planned_attempt_count for item in attempts),
        blockers=_diagnostics(assessment, source_state, tolerance_state),
    )
