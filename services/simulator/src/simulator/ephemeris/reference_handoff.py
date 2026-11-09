"""Private, engineering-only handoff between accepted preparation and double tests.

No operational entry imports this module. Supplied review declarations remain
unverified, and the returned preparation report retains every scientific blocker.
The fixture factory is trusted test code, not a plugin or production backend.
"""

from __future__ import annotations

from simulator.ephemeris.reference_evidence import (
    ReferenceCase,
    ReferenceContextDeclaration,
    assess_reference_case,
)
from simulator.ephemeris.reference_execution import _DoubleFactory, _exercise_reference_case
from simulator.ephemeris.reference_results import (
    EngineeringRule,
    EngineeringRunReport,
    model_digest,
)
from simulator.ephemeris.reference_runner import (
    SOURCE_CASES,
    FrozenToleranceDeclaration,
    IndependentReferenceDeclaration,
    RunnerPreparationReport,
    prepare_reference_run,
)
from simulator.ephemeris.runtime import KernelTimeError


def _exercise_prepared_reference(
    case: ReferenceCase,
    *,
    context: ReferenceContextDeclaration,
    source: IndependentReferenceDeclaration | None = None,
    frozen_tolerance: FrozenToleranceDeclaration | None = None,
    negative_rule: EngineeringRule | None = None,
    session_factory: _DoubleFactory,
) -> tuple[RunnerPreparationReport, EngineeringRunReport]:
    """Bind copied metadata before invoking the existing engineering-only harness.

    Numerical fixture rules come only from matching supplied source/tolerance
    declarations. R7 requires an explicit synthetic error rule; no default error
    mapping or approval is invented. Complete context is required to exercise
    context binding, but no identity is inspected or claimed verified.

    Returning this pair does not authenticate declarations or execute a scientific
    reference. It must never be connected to a real kernel/session factory.
    """
    try:
        if type(case) is not ReferenceCase or type(context) is not ReferenceContextDeclaration:
            raise ValueError("typed case/context required")
        if not callable(session_factory):
            raise ValueError("trusted fixture factory required")
        case = ReferenceCase.model_validate(case.model_dump(warnings="error"))
        context = ReferenceContextDeclaration.model_validate(context.model_dump(warnings="error"))
        if source is not None:
            if type(source) is not IndependentReferenceDeclaration:
                raise ValueError("typed source required")
            source = IndependentReferenceDeclaration.model_validate(
                source.model_dump(warnings="error")
            )
        if frozen_tolerance is not None:
            if type(frozen_tolerance) is not FrozenToleranceDeclaration:
                raise ValueError("typed tolerance required")
            frozen_tolerance = FrozenToleranceDeclaration.model_validate(
                frozen_tolerance.model_dump(warnings="error")
            )
        prepared = prepare_reference_run(
            case, context=context, source=source, frozen_tolerance=frozen_tolerance
        )
        if (
            prepared.preparation_status != "blocked"
            or "runtime_context_incomplete" in prepared.blockers
            or context.kernel is None
            or context.kernel.kernel_version != case.candidate_lsk_version
            or prepared.source_state
            != ("declared_unverified" if case.case_id in SOURCE_CASES else "not_required")
            or prepared.frozen_tolerance_state
            != ("not_required" if case.case_id == "R7" else "declared_unverified")
        ):
            raise ValueError("complete matching fixture declarations required")
        if case.case_id == "R7":
            if type(negative_rule) is not EngineeringRule:
                raise ValueError("explicit synthetic negative rule required")
            rule = EngineeringRule.model_validate(negative_rule.model_dump(warnings="error"))
            if rule.comparison_kind != "negative_controls":
                raise ValueError("negative-control rule required")
        else:
            if negative_rule is not None:
                raise ValueError("unexpected negative rule")
            rule = EngineeringRule(
                schema_version=1,
                case_model_sha256=model_digest(case),
                comparison_kind=frozen_tolerance.comparison_kind,
                expected_value=(
                    source.published_interval_tdb_seconds
                    if case.case_id == "R5"
                    else source.published_expected_et_seconds
                    if case.case_id in SOURCE_CASES
                    else None
                ),
                absolute_tolerance_seconds=frozen_tolerance.absolute_tolerance_seconds,
                expected_errors=(),
            )
        if rule.case_model_sha256 != prepared.reference_assessment.case_model_sha256:
            raise ValueError("fixture rule binding mismatch")
    except Exception:
        raise KernelTimeError("invalid_input") from None
    try:
        result = _exercise_reference_case(case, rule=rule, session_factory=session_factory)
        if type(result) is not EngineeringRunReport:
            raise ValueError("typed engineering result required")
        result = EngineeringRunReport.model_validate(result.model_dump(warnings="error"))
        if (
            result.rule != rule
            or result.assessment != assess_reference_case(case)
            or any(
                attempt.original_input != case.input_utc[attempt.input_index]
                for attempt in result.attempts
            )
        ):
            raise ValueError("exact requested engineering inputs required")
        # Only after verifying the standalone result, preserve the exact declared
        # context without claiming runtime provenance or removing scientific gates.
        fields = result.model_dump(warnings="error")
        fields["assessment"] = prepared.reference_assessment
        result = EngineeringRunReport.model_validate(fields)
    except Exception:
        raise KernelTimeError("worker_protocol_error") from None
    return prepared, result
