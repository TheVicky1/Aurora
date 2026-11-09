# D1-02 engineering execution records and double orchestration

This is engineering software under [Vicky's delegated #20 authority](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6724679610).
It does not perform scientific conversions or authorize real kernel handling.

## Baseline and file scope

The branch starts at accepted `main`, commit
`1c5011162b31128da9a797449f6d8c1ea84cf883`. PRs #31 and #32 were unmerged at
branch creation. This implementation imports neither PR, changes none of their
files, and does not require their merge to run its engineering tests.

| File | Responsibility |
|---|---|
| `services/simulator/src/simulator/ephemeris/reference_results.py` | Strict engineering rules, attempt/run ledgers, scheduling, comparison evaluation and bounded report parsing |
| `services/simulator/src/simulator/ephemeris/reference_execution.py` | Permanently blocked production entry and private trusted-double harness |
| `services/simulator/tests/test_reference_execution.py` | Portable model, orchestration, failure, comparison, serialization and no-activation tests |
| `docs/engineering/D1_02_ENGINEERING_EXECUTION_RECORDS.md` | Contracts, failure policy, evidence limits and integration gates |

Accepted `ReferenceCase`, `ReferenceAssessment`, custody/approval models, public
contracts, dependencies, CI, D1-03/04/05 and D2-04 remain unchanged. Existing
reference fixtures remain pending and unchanged. No ENU, skyline, visibility,
frontend, scoring or operational worker activation is included.

## Production entry

```python
run_reference_case(
    case: ReferenceCase | None = None,
    *,
    context: ReferenceContextDeclaration | None = None,
) -> ReferenceAssessment
```

This function delegates only to the accepted metadata assessor. Complete context
and reference declarations cannot enable execution. It accepts no backend,
session factory, observations, private paths or activation switch. It retains
all four mandatory blockers: scientific execution not authorized, custody
unavailable, runtime context unverified and reference review pending. Malformed
metadata remains failed metadata, not a failed scientific run. Actual repetitions
stay zero and observed ET/provenance stay absent.

## Separate engineering records

All new models use the existing strict, frozen, extra-field-rejecting v1 base.
Tuple collections are immutable. JSON arrays are accepted as tuple wire values;
booleans cannot stand in for integer counts or numerical tolerances.

### EngineeringRule

| Field | Meaning |
|---|---|
| `schema_version` | Strict integer 1 |
| `evidence_scope` | Fixed `engineering_double_only` |
| `case_model_sha256` | SHA-256 of the normalized validated case JSON; not original scientific bytes or approval |
| `comparison_kind` | `absolute_et`, `offset_equivalence`, `leap_interval`, `repeatability` or `negative_controls` |
| `expected_value` | Finite synthetic target for absolute/interval rules; null for other rules |
| `absolute_tolerance_seconds` | Finite nonnegative synthetic threshold, null only for negative controls; no relative tolerance |
| `expected_errors` | Six existing stable error codes in accepted scenario order for R7; empty otherwise |

An interval target must be positive. These values are engineering fixture inputs,
not independent references, authenticated frozen tolerances or scientific
approvals. The harness never copies values from this rule into observations.
R1/R2/R4 use absolute rules, R3 equivalence, R5 interval, R6 repeatability and R7
negative controls. Case fingerprints and rule kind must match before any double
factory call. This binding is not a trust mechanism.

### EngineeringAttempt

Fields: `schema_version`, `ordinal` (0–199), `input_index` (0/1),
`repetition_index` (0–99), `original_input` (accepted aware timestamp string),
nullable `negative_scenario`, strict boolean `session_started` and
`cleanup_confirmed`, `status` (`returned`/`error`), nullable finite `et_seconds`
and nullable existing `error_code`.

A returned value requires a started session and successful cleanup. An error
contains an error code and no retained value. A failed factory is an attempted
creation with no started session and no claimed cleanup. If session ownership
was established but cleanup is unconfirmed, only `cleanup_failed` or
`worker_termination_failed` is valid. Raw exception content is never recorded.

### EngineeringRunReport

Fields: `schema_version`, fixed `scope=engineering_double_only`, 32-lowercase-hex
`run_id`, accepted sanitized `assessment`, `rule`, immutable `attempts`,
`planned_attempt_count` (1–200), `attempted_count` (0–200),
`status` (`engineering_matched`/`engineering_failed`), `comparison_status`
(`matched`/`mismatched`/`not_evaluated`/`arithmetic_failure`), nullable nonnegative
finite `maximum_residual_seconds`, fixed scientific `not_executed` and
`not_established` statuses, and null `execution_provenance`.

Actual **engineering** attempted counts may be nonzero; the nested accepted
assessment still correctly says zero scientific executions. This is distinct
from a production execution result. There is no verified kernel/runtime/source
provenance in this ledger, and no field allowing scientific acceptance.

Validation revalidates copied/constructed nested records; binds case fingerprint
and comparison kind; derives counts, schedule, comparison residual and status;
checks ordered attempt ordinals, input/repetition/scenario indices and normalized
input instants; and rejects continuation after terminal errors. Report validation
does not authenticate its supplier or original-offset strings against unavailable
original case bytes. Future operational consumers must independently rebind the
original reviewed case, not treat a persisted engineering ledger as authorization.
The producer obtains original strings directly from the revalidated case.

## Private harness and failure policy

```python
_exercise_reference_case(
    case: ReferenceCase,
    *,
    rule: EngineeringRule,
    session_factory: _DoubleFactory,
) -> EngineeringRunReport
```

The fixture factory returns a fresh object with
`convert(value: datetime, scenario: str | None) -> float` and `close() -> None`.
It is a **private trusted-test seam**, never called by the production entry. It
is not a plugin sandbox or an operational SPICE/session factory. Python code with
permission to call or replace internals can execute arbitrary code; private names
are not an operating-system security boundary.

1. Revalidate typed case/rule, including serialization warnings, and check binding
   before invoking the factory. Invalid inputs give sanitized `invalid_input`.
2. Expand the accepted schedule in original input order, then repetition order.
   R1/R2 have one attempt, R3/R4/R5 two, R6 exactly twenty (ten fresh sessions
   per input) and R7 six. The catalog and persisted assessment reject any other
   R6 count; no silent truncation or count change is permitted.
3. Create a fresh double per ordinal. Retain all object references for the run to
   prevent Python object-ID recycling from creating false reuse matches. Reusing
   an object gives `session_consumed`, with no second conversion or close call.
4. Pass the original aware input, including offset and microseconds. The R7
   timestamp is a valid seed plus named scenario; actual negative-control input
   construction and operational failure verification are not implemented here.
5. Accept only exact float, finite double output. Integers/bools/other objects
   give `worker_protocol_error`; nonfinite floats give `nonfinite_result`.
6. Always call close after ownership transfer, including conversion failure.
   Only successful void return confirms cleanup. Other returns/exceptions produce
   `cleanup_failed`, except an explicit termination failure retains its code.
   Any provisional value is discarded on cleanup failure.
7. Record factory/conversion failures without retry. Ordinary errors allow the
   remaining schedule to proceed so reporting exposes all attempted checks.
   `session_consumed`, `cleanup_failed` and `worker_termination_failed` are
   terminal regardless of which phase raised them; abort remaining attempts.
8. Compare only a complete schedule, with no terminal error. Ordinary conversion
   errors prevent numerical comparison. Negative controls require exact expected
   codes, not any exception. An expected containment failure cannot bless a run.

Factory code owns cleanup of resources allocated before it returns a session.
After return, the harness owns that session's close call. The harness is
synchronous and does not impose new timeouts on arbitrary fixture callables.
Timeout/crash behavior is fault-injected as stable errors; it is not proof of
real process containment. The accepted isolated-worker deadlines remain unchanged:
startup 10 s, conversion 10 s, shutdown 2 s, termination grace 1 s, final reap 1 s.
Their operational use and integration require a later reviewed phase.

## Comparison definitions

- Absolute: maximum `abs(observed - synthetic target)` across the case inputs.
- Equivalence: absolute difference of the two equivalent-input returns.
- Interval: `abs((second - first) - synthetic interval target)`; no UTC subtraction
  or fixed UTC-to-TDB offset is used to construct a target.
- Repeatability: maximum of `(maximum - minimum)` separately for each original
  input, including every repetition. Distance from the first sample alone would
  miss drift on opposite sides of a middle first sample.
- Negative controls: each attempt's error must match the corresponding supplied
  expectation in the accepted six-scenario order.

Numeric comparisons use inclusive absolute `residual <= tolerance`, with no
relative allowance or threshold widening. Overflow from otherwise finite operands
gives `arithmetic_failure`, null residual and a failed engineering run. Missing
attempts or non-comparable outcomes give `not_evaluated`. Scientific blockers
remain even when a synthetic comparison matches.

## Wire parsing and privacy

`parse_engineering_report(data: bytes) -> EngineeringRunReport` reuses the
65,536-byte strict JSON guard: duplicate keys at every depth, nonfinite numbers,
malformed UTF-8, excessive/deep data and unknown fields fail closed. An unsupported
integer version gives `schema_unsupported`; other invalid inputs give sanitized
`invalid_input`. JSON-mode model validation preserves nested immutable tuples.
Maximum-plan reports are covered by parser round-trip tests.

Ledgers contain only engineering tokens, original timestamps, stable error codes,
normalized assessment data and fingerprints. No source/custody/review text, private
paths, kernel bytes or actual runtime provenance is added. Direct model-validation
exceptions can contain input; use the sanitized parser for untrusted wire data,
and never publish raw declarations or validation exceptions.

## Remaining gates

This phase does not consume #32's unverified source/frozen-tolerance declarations,
import #31's dormant backend, authenticate approvals, or connect a worker. After
those predecessors are accepted, review a focused integration file plan. Preserve
their exact bindings and production unavailability until actual #19 custody/use
and #20 execution permissions and independent reference/tolerance evidence exist.

R2/R4/R5 remain pending. No kernel is acquired, supplied, stored, inspected,
snapshotted or loaded; no scientific UTC-to-ET case is run. Software doubles and
passing CI cannot establish Level 3 or close D1-02. D2-01 remains gated, including
#21's later separate documentation reconciliation after scientific/team acceptance.
Windows operational behavior remains `runtime_unavailable`; these new portable
models and double tests require no POSIX primitives or platform skips.
