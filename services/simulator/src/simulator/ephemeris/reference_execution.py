"""Blocked production entry and private engineering-double orchestration.

There is no operational backend registry, native SPICE import, kernel input or enable
switch. The private harness accepts trusted test code, not untrusted plugins; it
does not sandbox a callable or enforce subprocess deadlines. Real worker lifecycle
and operational integration remain separate reviewed work.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Protocol
from uuid import uuid4

from simulator.ephemeris.reference_evidence import (
    ReferenceAssessment,
    ReferenceCase,
    ReferenceContextDeclaration,
    assess_reference_case,
)
from simulator.ephemeris.reference_results import (
    COMPARISONS,
    TERMINAL_ERRORS,
    EngineeringAttempt,
    EngineeringRule,
    EngineeringRunReport,
    attempt_schedule,
    evaluate_comparison,
    model_digest,
)
from simulator.ephemeris.runtime import KernelTimeError


def run_reference_case(
    case: ReferenceCase | None = None, *, context: ReferenceContextDeclaration | None = None
) -> ReferenceAssessment:
    """Return the accepted blocked/invalid assessment, with zero execution.

    Complete declarations cannot enable this entry. No backend, observations or
    callback is accepted. All mandatory custody/scientific blockers remain.
    """
    return assess_reference_case(case, context=context)


class _DoubleSession(Protocol):
    """Trusted fixture seam; never selected by the public entry point."""

    def convert(self, value: datetime, scenario: str | None) -> float: ...
    def close(self) -> None: ...


class _DoubleFactory(Protocol):
    """Supply a new fixture session for each ordinal, without filesystem discovery."""

    def __call__(self) -> _DoubleSession: ...


def _error_code(exc: Exception) -> str:
    """Contain raw exception content and mutated domain exception instances."""
    if type(exc) is KernelTimeError:
        try:
            return KernelTimeError(exc.code).code
        except Exception:
            pass
    return "worker_protocol_error"


def _exercise_reference_case(
    case: ReferenceCase, *, rule: EngineeringRule, session_factory: _DoubleFactory
) -> EngineeringRunReport:
    """Exercise deterministic software behavior only, using trusted fixture doubles.

    Each invocation consumes fresh session objects. Complete cleanup precedes
    retaining any value. An unclosed/reused session aborts remaining attempts;
    ordinary conversion/factory failures are recorded and the schedule continues.
    No retries occur, and neither observations nor expected values are scientific
    evidence. This function must not be wired to an operational session factory.
    """
    try:
        if type(case) is not ReferenceCase or type(rule) is not EngineeringRule:
            raise ValueError("typed case and engineering rule required")
        case = ReferenceCase.model_validate(case.model_dump(warnings="error"))
        rule = EngineeringRule.model_validate(rule.model_dump(warnings="error"))
        if (
            rule.case_model_sha256 != model_digest(case)
            or rule.comparison_kind != COMPARISONS[case.case_id]
            or not callable(session_factory)
        ):
            raise ValueError("bound engineering inputs required")
    except Exception:
        raise KernelTimeError("invalid_input") from None
    assessment = assess_reference_case(case)
    schedule = attempt_schedule(assessment)
    attempts = []
    # Retain object references, avoiding false reuse matches after Python ID recycling.
    sessions = []
    for ordinal, (index, repetition, scenario) in enumerate(schedule):
        session = None
        started = cleaned = False
        value = None
        code = None
        reused = False
        try:
            session = session_factory()
            if any(session is previous for previous in sessions):
                reused = True
                raise KernelTimeError("session_consumed")
            # Establish cleanup ownership before validating or calling fixture methods.
            sessions.append(session)
            started = True
            value = session.convert(
                datetime.fromisoformat(case.input_utc[index].replace("Z", "+00:00")), scenario
            )
            if type(value) is not float:
                raise KernelTimeError("worker_protocol_error")
            if not math.isfinite(value):
                raise KernelTimeError("nonfinite_result")
        except Exception as exc:
            code = _error_code(exc)
            value = None
        finally:
            if started:
                try:
                    if session.close() is not None:
                        raise KernelTimeError("cleanup_failed")
                    cleaned = True
                except Exception as exc:
                    code = (
                        "worker_termination_failed"
                        if _error_code(exc) == "worker_termination_failed"
                        else "cleanup_failed"
                    )
                    value = None
        attempts.append(
            EngineeringAttempt(
                schema_version=1,
                ordinal=ordinal,
                input_index=index,
                repetition_index=repetition,
                original_input=case.input_utc[index],
                negative_scenario=scenario,
                session_started=started,
                cleanup_confirmed=cleaned,
                status="returned" if code is None else "error",
                et_seconds=value,
                error_code=code,
            )
        )
        if reused or code in TERMINAL_ERRORS or (started and not cleaned):
            break
    attempts = tuple(attempts)
    comparison, residual = evaluate_comparison(rule, attempts, len(schedule))
    healthy = all(not a.session_started or a.cleanup_confirmed for a in attempts)
    return EngineeringRunReport(
        schema_version=1,
        run_id=uuid4().hex,
        assessment=assessment,
        rule=rule,
        attempts=attempts,
        planned_attempt_count=len(schedule),
        attempted_count=len(attempts),
        status="engineering_matched"
        if comparison == "matched" and healthy
        else "engineering_failed",
        comparison_status=comparison,
        maximum_residual_seconds=residual,
    )
