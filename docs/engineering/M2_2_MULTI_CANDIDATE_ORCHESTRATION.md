# M2.2 multi-candidate orchestration

## Scope

M2.2 is an internal Python orchestration layer for running validated M2.1
candidate sites through M1's synthetic horizon application-service boundary.
It does not add a public API, activate the existing HTTP simulation endpoint,
rank candidates, calculate suitability, persist results, or claim real lunar
or landing-site accuracy.

```text
Candidate input
      |
      v
M2.1 validation
      |
      +-- rejected outcomes (never sent to M1)
      |
      v
BatchCalculationConfiguration
      |
      v
CandidateBatchOrchestrator
      |
      +-- sequential execution
      |
      +-- bounded thread execution
      |
      v
Independent M1 application-service calls
      |
      v
Ordered CandidateExecutionOutcome values
```

## Request construction and provenance

`CandidateSite.coordinate` is copied directly to `HorizonRequest.observer`.
The shared `BatchCalculationConfiguration.observer_height_m` is independently
passed to `HorizonRequest.observer_height_m`; M2.2 neither merges nor converts
these values. Configuration also carries the explicit manifest identifier,
azimuths, maximum distance, and sampling interval required by M1.

Each execution outcome retains the input index, candidate identity, candidate
coordinate, observer height, M1 request parameters, manifest identifier,
status, attempt count, safe failure details, M1 profile where available, and
the receipt returned by the same M1 lifecycle. Executed M1 calls record the
verified dataset identity, manifest identity, and SHA-256 checksum; candidates
never scheduled because of cancellation or an earlier integrity failure retain
those fields as unavailable rather than fabricated.

## Scheduling and resource safety

The default mode is sequential. Concurrent mode uses a `ThreadPoolExecutor`
and submits no more work than `max_concurrent_calculations`; it does not create
one task per candidate. The configuration permits one or two workers only.
Two is the current verified upper bound because M1 has an existing test proving
two simultaneous calls receive separate providers and snapshots. It is a
conservative engineering bound, not a throughput claim. A configured limit of
one uses the sequential path.

M2.2 calls only `SyntheticHorizonApplicationService.calculate_with_receipt()`
(or a compatible injected application-service implementation). It does not
construct engines, providers, leases, or snapshots. M1 therefore owns resource
creation, cleanup, verified-snapshot provenance, and per-call isolation.

Returned outcomes remain in original input order even when concurrent work
finishes out of order. A cancellation event stops further scheduling; already
running synchronous M1 calls are allowed to finish so their M1 cleanup executes
safely. Their real results remain preserved.

## Failure handling and retries

M2.1-invalid candidates are `REJECTED`. A complete M1 profile is
`COMPLETED`; any non-complete directional coverage remains `PARTIAL`.
Ordinary isolated `Exception` failures become `FAILED` and do not stop other
eligible candidates.

Typed M1 shared-integrity failures abort scheduling of remaining candidates.
Already-running work is allowed to finish; not-yet-scheduled eligible
candidates are `BLOCKED`. The batch is `ABORTED`.

Cancellation marks unscheduled eligible candidates `CANCELLED`; the batch is
`CANCELLED` unless a shared integrity failure has already made it `ABORTED`.

Retries are off by default (`maximum_attempts=1`). A retry is permitted only
when M1 returns a typed `SyntheticHorizonFailure` with candidate-local scope
and `retry_eligible=True`. Arbitrary exceptions, validation failures,
integrity failures, cancellations, and any failure accompanied by cleanup
failure are never retried. The maximum is two attempts, bounding duplicate
resource use.

Concurrent execution proceeds in bounded completion waves. Before submitting
another wave, M2.2 waits for and classifies every result in the current wave.
This prevents a shared-dataset integrity failure from completing between a
partial result drain and a subsequent submission decision.

## Boundaries and limitations

M2.2 is synthetic-only and is not scientific validation. It does not implement
M2.3 aggregation/reporting, M2.4 comparison eligibility or ranking, data
persistence, public HTTP contracts, real raster processing, SPICE, or real
lunar coordinate transformation.

M1's receipt is available only after a verified calculation lifecycle. An M2.2
outcome that was never sent to M1 cannot truthfully carry verified receipt data.
Cancellation remains cooperative: already-running synchronous M1 calls are not
forcibly interrupted because M1 must complete its own cleanup.
