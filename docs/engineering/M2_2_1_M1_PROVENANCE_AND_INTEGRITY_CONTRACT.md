# M2.2.1 M1 provenance and integrity contract

## Purpose

M2.2 initially had no calculation-specific dataset checksum and relied on
M1 exception types plus selected messages for shared-integrity handling.
M2.2.1 closes those two gaps without changing M1's existing `calculate()`
profile-returning behavior or the public API.

```text
Resolver -> binding -> verified snapshot -> provider/engine -> profile
                              |                            |
                              +---- actual SHA-256 --------+
                                                           |
                                                           v
                                       SyntheticHorizonCalculation
                                         + immutable provenance receipt
                                         + typed failure receipt on error
                                                           |
                                                           v
                                             M2.2 ordered outcomes
```

## Exact provenance receipt

`SyntheticHorizonApplicationService.calculate_with_receipt()` runs the same
single M1 lifecycle as `calculate()`. Immediately after snapshot verification,
before provider construction or engine calculation, it creates an immutable
`SyntheticHorizonProvenanceReceipt` containing:

- the requested manifest identifier;
- the authoritative binding dataset identity;
- the binding manifest identity;
- the lower-case SHA-256 computed while verifying the exact request-local
  snapshot consumed by that lifecycle.

`SyntheticRasterSnapshot.verify()` computes the actual digest and checks it
against the binding's declared digest before storing it as `verified_sha256`.
The receipt uses that actual verified value, never a later resolver lookup,
filesystem path, or unverified manifest declaration. Receipt serialization is
path-free and immutable.

If a calculation never reaches verified snapshot use, it has no receipt. Once
the verified snapshot exists, the receipt remains attached even when provider
construction, engine calculation, or cleanup subsequently fails. M2.2
represents unavailable provenance fields as unavailable rather than verified.

## Typed failure receipt

`calculate_with_receipt()` translates lifecycle state into
`SyntheticHorizonCalculationError`, which carries a safe
`SyntheticHorizonFailure` value:

| Category | Scope | Retry eligible |
|---|---|---|
| `DATASET_INTEGRITY_FAILURE` | `SHARED_DATASET` | No |
| `CANDIDATE_EXECUTION_FAILURE` | `CANDIDATE_LOCAL` | No |
| `TRANSIENT_EXECUTION_FAILURE` | `CANDIDATE_LOCAL` | Yes, only without cleanup failure |
| `CANCELLATION` | `CANCELLATION` | No |
| `CLEANUP_FAILURE` | `EXECUTION_LIFECYCLE` | No |

Snapshot, binding, and typed dataset-integrity adapter errors are shared
integrity failures. Candidate request and ordinary engine errors are local
unless M1 explicitly classifies them otherwise. A cleanup failure is retained
via `cleanup_failure`; when it accompanies an integrity failure, integrity
remains the primary category and cleanup context is preserved. The structured
receipt contains stable codes and safe messages only—no raw exception,
traceback, internal path, or raster data. Interpreter-level signals
(`KeyboardInterrupt`, `SystemExit`, or any non-`Exception` error / group)
bypass structured translation and are re-raised directly through the legacy
failure path so operator signals are never swallowed.

The legacy `calculate()` re-emits its original exception identity and existing
exception-group behavior. It remains compatible for current M1 callers.

## M2.2 integration and limits

M2.2 now calls `calculate_with_receipt()` exclusively. It copies only the
returned receipt into candidate provenance and uses failure scope from the
typed failure object to decide whether to block future scheduling. It no longer
parses adapter error messages or checks M1 exception names.

Concurrent M2.2 work remains capped at two independently scoped M1 calls.
It treats the bounded in-flight set as a completion wave: the scheduler waits
for the wave, drains every completed future, and evaluates each typed failure
scope before it may submit another wave. When an observed receipt reports
`SHARED_DATASET`, no new work is submitted; already-running synchronous work
has already completed its M1 lifecycle and cleanup before outcomes are
returned. Retry remains off by default and is allowed only when M1 marks the
failure retry eligible; M1 marks a transient failure non-retryable when cleanup
also failed.

M2.2.1 remains synthetic-only. It does not add a public endpoint, database,
real lunar-data claim, M2.3 aggregation, or M2.4 ranking/comparison engine.
