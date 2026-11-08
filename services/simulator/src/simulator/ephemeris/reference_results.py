"""Engineering-double ledgers and comparison rules, never scientific evidence.

These internal records cannot establish custody, trusted approval, runtime identity
or scientific acceptance. They are separate from the accepted zero-execution
preparation records and do not depend on either unmerged operational/preparation PR.
"""

from __future__ import annotations

import hashlib
import math
from typing import Annotated, Literal, Self, get_args

from pydantic import ConfigDict, Field, field_validator, model_validator

from simulator.ephemeris.manifests import SHA256, VersionedRecord, strict_json
from simulator.ephemeris.reference_evidence import (
    FiniteNumber,
    InputTimestamp,
    NegativeScenario,
    ReferenceAssessment,
    ReferenceCase,
    Tolerance,
    _instant,
)
from simulator.ephemeris.runtime import KernelTimeError, KernelTimeErrorCode

RunID = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Index = Annotated[int, Field(ge=0, le=199)]
TERMINAL_ERRORS = frozenset({"cleanup_failed", "worker_termination_failed", "session_consumed"})
COMPARISONS = {
    "R1": "absolute_et",
    "R2": "absolute_et",
    "R3": "offset_equivalence",
    "R4": "absolute_et",
    "R5": "leap_interval",
    "R6": "repeatability",
    "R7": "negative_controls",
}


def model_digest(model: VersionedRecord) -> str:
    """Fingerprint normalized, validated review metadata, not scientific bytes."""
    return hashlib.sha256(model.model_dump_json().encode()).hexdigest()


class EngineeringRule(VersionedRecord):
    """Explicit synthetic comparison inputs; not an oracle or frozen approval."""

    model_config = ConfigDict(revalidate_instances="always")

    evidence_scope: Literal["engineering_double_only"] = "engineering_double_only"
    case_model_sha256: SHA256
    comparison_kind: Literal[
        "absolute_et", "offset_equivalence", "leap_interval", "repeatability", "negative_controls"
    ]
    expected_value: FiniteNumber | None
    absolute_tolerance_seconds: Tolerance | None
    expected_errors: Annotated[tuple[KernelTimeErrorCode, ...], Field(max_length=6)]

    _arrays = field_validator("expected_errors", mode="before")(
        ReferenceCase.freeze_arrays.__func__
    )

    @model_validator(mode="after")
    def coherent_rule(self) -> Self:
        """Keep absolute, property and error comparisons structurally distinct."""
        negative = self.comparison_kind == "negative_controls"
        absolute = self.comparison_kind in {"absolute_et", "leap_interval"}
        if (self.expected_value is not None) != absolute:
            raise ValueError("comparison target scope mismatch")
        if (self.absolute_tolerance_seconds is None) != negative:
            raise ValueError("comparison tolerance scope mismatch")
        if len(self.expected_errors) != (6 if negative else 0):
            raise ValueError("negative-control expectations required in scenario order")
        if self.comparison_kind == "leap_interval" and self.expected_value <= 0:
            raise ValueError("positive synthetic interval required")
        return self


class EngineeringAttempt(VersionedRecord):
    """One attempted double session, with provisional output withheld on failure."""

    model_config = ConfigDict(revalidate_instances="always")

    ordinal: Index
    input_index: Annotated[int, Field(ge=0, le=1)]
    repetition_index: Annotated[int, Field(ge=0, le=99)]
    original_input: InputTimestamp
    negative_scenario: NegativeScenario | None
    session_started: bool
    cleanup_confirmed: bool
    status: Literal["returned", "error"]
    et_seconds: FiniteNumber | None
    error_code: KernelTimeErrorCode | None

    @model_validator(mode="after")
    def coherent_attempt(self) -> Self:
        """A finite provisional value is never retained after cleanup failure."""
        _instant(self.original_input)
        returned = self.status == "returned"
        if returned != (self.et_seconds is not None) or returned != (self.error_code is None):
            raise ValueError("attempt outcome mismatch")
        if returned and not (self.session_started and self.cleanup_confirmed):
            raise ValueError("returned value requires a closed double session")
        if self.cleanup_confirmed and not self.session_started:
            raise ValueError("cleanup without session")
        if (
            self.session_started
            and not self.cleanup_confirmed
            and self.error_code not in {"cleanup_failed", "worker_termination_failed"}
        ):
            raise ValueError("unconfirmed cleanup is terminal")
        return self


def attempt_schedule(assessment: ReferenceAssessment) -> tuple[tuple[int, int, str | None], ...]:
    """Expand the accepted case plan, preserving original input and repeat indices."""
    if assessment.case_id is None:
        return ()
    if assessment.case_id == "R7":
        return tuple((0, 0, scenario) for scenario in get_args(NegativeScenario))
    return tuple(
        (index, repetition, None)
        for index in range(len(assessment.normalized_utc_inputs))
        for repetition in range(assessment.planned_repetitions)
    )


def evaluate_comparison(
    rule: EngineeringRule, attempts: tuple[EngineeringAttempt, ...], planned: int
) -> tuple[str, float | None]:
    """Compute an engineering comparison with exact zero-relative tolerance.

    Use maximum-minus-minimum for repeatability, so drift relative to a middle first
    sample cannot hide an excessive overall spread. Arithmetic overflow is failure.
    """
    if len(attempts) != planned:
        return "not_evaluated", None
    if any(attempt.error_code in TERMINAL_ERRORS for attempt in attempts):
        return "not_evaluated", None
    if rule.comparison_kind == "negative_controls":
        matched = all(
            attempt.status == "error" and attempt.error_code == expected
            for attempt, expected in zip(attempts, rule.expected_errors, strict=True)
        )
        return ("matched" if matched else "mismatched"), None
    if any(attempt.status != "returned" for attempt in attempts):
        return "not_evaluated", None
    values = [attempt.et_seconds for attempt in attempts]
    if rule.comparison_kind == "absolute_et":
        residual = max(abs(value - rule.expected_value) for value in values)
    elif rule.comparison_kind == "leap_interval":
        residual = abs((values[1] - values[0]) - rule.expected_value)
    elif rule.comparison_kind == "offset_equivalence":
        residual = abs(values[1] - values[0])
    else:
        residual = max(
            max(group) - min(group)
            for index in (0, 1)
            if (group := [a.et_seconds for a in attempts if a.input_index == index])
        )
    if not math.isfinite(residual):
        return "arithmetic_failure", None
    return ("matched" if residual <= rule.absolute_tolerance_seconds else "mismatched"), residual


class EngineeringRunReport(VersionedRecord):
    """Tamper-checked double ledger; matching numbers never clear scientific gates."""

    model_config = ConfigDict(revalidate_instances="always")

    scope: Literal["engineering_double_only"] = "engineering_double_only"
    run_id: RunID
    assessment: ReferenceAssessment
    rule: EngineeringRule
    attempts: Annotated[tuple[EngineeringAttempt, ...], Field(max_length=200)]
    planned_attempt_count: Annotated[int, Field(ge=1, le=200)]
    attempted_count: Annotated[int, Field(ge=0, le=200)]
    status: Literal["engineering_matched", "engineering_failed"]
    comparison_status: Literal["matched", "mismatched", "not_evaluated", "arithmetic_failure"]
    maximum_residual_seconds: Tolerance | None
    scientific_execution_status: Literal["not_executed"] = "not_executed"
    scientific_acceptance_status: Literal["not_established"] = "not_established"
    execution_provenance: None = None

    _arrays = field_validator("attempts", mode="before")(ReferenceCase.freeze_arrays.__func__)

    @field_validator("assessment", mode="before")
    @classmethod
    def revalidate_accepted_assessment(cls, value: object) -> object:
        """Validate copied accepted models before their instance validators can run."""
        try:
            if type(value) is ReferenceAssessment:
                return ReferenceAssessment.model_validate(value.model_dump(warnings="error"))
            if type(value) is dict:
                value = dict(value)
                # A nested before-validator receives decoded JSON lists; freeze
                # only the accepted assessor's three tuple wire fields.
                for name in ("normalized_utc_inputs", "blockers", "failure_codes"):
                    if type(value.get(name)) is list:
                        value[name] = tuple(value[name])
            return ReferenceAssessment.model_validate(value)
        except Exception:
            raise ValueError("validated assessment required") from None

    @model_validator(mode="after")
    def coherent_report(self) -> Self:
        """Revalidate nested instances and derive every count, order and outcome."""
        try:
            assessment = ReferenceAssessment.model_validate(
                self.assessment.model_dump(warnings="error")
            )
            rule = EngineeringRule.model_validate(self.rule.model_dump(warnings="error"))
            attempts = tuple(
                EngineeringAttempt.model_validate(a.model_dump(warnings="error"))
                for a in self.attempts
            )
        except Exception:
            raise ValueError("validated ledger components required") from None
        if assessment.assessment_status != "blocked" or assessment.case_id is None:
            raise ValueError("valid engineering case required")
        if (
            rule.case_model_sha256 != assessment.case_model_sha256
            or rule.comparison_kind != COMPARISONS[assessment.case_id]
        ):
            raise ValueError("comparison binding mismatch")
        schedule = attempt_schedule(assessment)
        if (
            self.planned_attempt_count != len(schedule)
            or self.attempted_count != len(attempts)
            or len(attempts) > len(schedule)
        ):
            raise ValueError("attempt accounting mismatch")
        for ordinal, attempt in enumerate(attempts):
            if (
                (attempt.input_index, attempt.repetition_index, attempt.negative_scenario)
                != schedule[ordinal]
                or attempt.ordinal != ordinal
                or _instant(attempt.original_input)
                != _instant(assessment.normalized_utc_inputs[attempt.input_index])
            ):
                raise ValueError("ordered attempt/input binding required")
            if attempt.error_code in TERMINAL_ERRORS and ordinal != len(attempts) - 1:
                raise ValueError("execution after failed containment")
        comparison, residual = evaluate_comparison(rule, attempts, len(schedule))
        if self.comparison_status != comparison or self.maximum_residual_seconds != residual:
            raise ValueError("comparison outcome mismatch")
        healthy = all(not a.session_started or a.cleanup_confirmed for a in attempts)
        matched = comparison == "matched" and healthy
        if (self.status == "engineering_matched") != matched:
            raise ValueError("run outcome mismatch")
        return self


def parse_engineering_report(data: bytes) -> EngineeringRunReport:
    """Parse bounded strict ledger JSON with sanitized, stable domain failures."""
    try:
        if type(data) is not bytes:
            raise ValueError("bytes required")
        raw = strict_json(data)
        if type(raw.get("schema_version")) is not int:
            raise ValueError("integer schema required")
        if raw["schema_version"] != 1:
            raise KernelTimeError("schema_unsupported")
        # Strict JSON mode accepts JSON arrays as immutable tuples, including
        # the accepted assessor's nested tuple fields. Duplicate/nonfinite data
        # has already been rejected independently above.
        return EngineeringRunReport.model_validate_json(data)
    except KernelTimeError:
        raise
    except Exception:
        raise KernelTimeError("invalid_input") from None
