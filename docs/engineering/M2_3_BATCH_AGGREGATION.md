# M2.3 Candidate Batch Aggregation

## 1. Scope & Architectural Positioning

Milestone M2.3 introduces an internal, pure, and deterministic aggregation layer for multi-candidate horizon batches.

```text
CandidateBatchResult
      │
      ├── configuration (BatchCalculationConfiguration)
      ├── status (BatchExecutionStatus)
      ├── outcomes (tuple[CandidateExecutionOutcome, ...])
      └── summary (CandidateBatchSummary)  <── [M2.3 Aggregation Layer]
                ├── batch_status (str: COMPLETED, COMPLETED_WITH_ISSUES, ABORTED, CANCELLED)
                ├── counts (CandidateStatusCounts)
                ├── evidence (BatchEvidenceSummary)
                ├── failures (BatchFailureSummary)
                └── provenance (BatchProvenanceSummary)
```

### In-Scope Responsibilities
- Pure functional derivation (`aggregate_batch_outcomes()`) of lightweight, serializable summaries from immutable outcome tuples.
- Mathematical verification of lifecycle count conservation laws across all execution branches.
- Bounded computational evidence summarization (evaluated directions, valid samples, distance spans) grounded strictly in M1 `HorizonProfileResult` objects.
- Deterministic failure cataloging and indexing preserving candidate ID, attempt count, origin (`VALIDATION`, `EXECUTION`, `ORCHESTRATION`), and error codes.
- Provenance auditing assessing dataset uniformity, manifest consistency, and completeness across executed candidates.

### Out-of-Scope Boundaries (Strictly Enforced)
- **No scientific landing site scoring or ranking**: Aggregation calculates mathematical sums and extents; it does not grade, rank, or recommend landing sites (deferred to M2.4).
- **No public API exposure**: The FastAPI simulation endpoint (`POST /api/v1/simulations`) remains fail-closed with HTTP 503.
- **No data mutation**: Batch outcomes remain authoritative and immutable; aggregation never alters, drops, or reorders candidate outcomes.
- **No real lunar datasets or external dependencies**: Operates entirely within the internal synthetic terrain simulation architecture.

---

## 2. Candidate Lifecycle Accounting & Conservation Invariants

Every batch outcome satisfies strict conservation equations. The counts are encapsulated within `CandidateStatusCounts`.

### Fundamental Lifecycle Invariants
$$\text{total\_submitted} = \text{validated} + \text{rejected}$$
$$\text{validated} = \text{execution\_started} + \text{blocked} + \text{cancelled}$$
$$\text{execution\_started} = \text{completed} + \text{partial} + \text{failed} + \text{cancelled\_after\_execution}$$

### Candidate Lifecycle States
1. **Validated Candidates (`validated`)**: Candidates that passed M2.1 schema and coordinate validation.
2. **Rejected Candidates (`rejected`)**: Candidates discarded during validation (never scheduled or sent to M1).
3. **Execution-Started Candidates (`execution_started`)**: Validated candidates that reached at least one M1 execution attempt (`attempt_count > 0` or status in `{COMPLETED, PARTIAL, FAILED}`).
4. **Completed Horizon Profiles (`completed`)**: Candidates whose horizon calculation achieved 100% directional coverage (`CoverageState.COMPLETE`).
5. **Partial Horizon Profiles (`partial`)**: Candidates where M1 succeeded but directional coverage was non-complete (`CoverageState.PARTIAL`).
6. **Failed Execution Candidates (`failed`)**: Candidates where M1 execution failed after all retry attempts.
7. **Candidates Cancelled Before Execution (`cancelled`)**: Validated candidates marked `CANCELLED` that were never scheduled (`attempt_count == 0`).
8. **Candidates Cancelled After Execution Started (`cancelled_after_execution`)**: Candidates that entered execution (`attempt_count > 0`) but were cancelled. In M2.2 cooperative wave scheduling, in-flight attempts run to completion to ensure resource cleanup, so this is 0 in standard execution but mathematically accounted for.
9. **Blocked Candidates (`blocked`)**: Validated candidates marked `BLOCKED` that were never scheduled (`attempt_count == 0`) because an earlier shared-integrity failure aborted the batch.

Attempts are counted separately in `failures.total_execution_attempts` and never inflate candidate counts.

---

## 3. Computational Evidence Semantics

`BatchEvidenceSummary` aggregates geometric metrics from candidates that successfully executed and produced horizon profiles:

- **`candidates_with_evidence`**: Count of outcomes with non-null `HorizonProfileResult`.
- **`evaluated_directions`**: Total number of azimuth directions evaluated across all profiles.
- **`complete_directions`**: Count of evaluated directions with full horizon coverage.
- **`partial_directions`**: Count of evaluated directions with partial horizon coverage.
- **`total_valid_samples`**: Total number of valid ray samples computed across all profile directions.
- **`total_missing_samples`**: Total number of missing ray samples along evaluated directions.
- **`total_missing_intervals`**: Total number of missing distance intervals along evaluated directions.
- **`minimum_valid_distance_m`**: Minimum valid sample distance observed across all profiles (strictly `None` if zero valid samples exist; never coerced to 0.0).
- **`maximum_valid_distance_m`**: Maximum valid sample distance observed across all profiles (strictly `None` if zero valid samples exist).
- **`has_incomplete_evidence`**: Boolean flag indicating partial coverage, missing samples, or non-complete candidates.

> **Limitation Notice**: Evidence metrics reflect pure geometry from synthetic raster calculations. They do not represent real lunar topography or mission certification.

---

## 4. Failure Indexing & Attribution

`BatchFailureSummary` indexes and groups errors across the batch without information loss:

- **Attribution Origin (`FailureAttributionOrigin`)**:
  - `VALIDATION`: Candidates rejected before execution due to malformed coordinates or attributes.
  - `EXECUTION`: Failures originating from the M1 horizon calculation service.
  - `ORCHESTRATION`: System or batch-level dispatch exceptions (e.g. `BLOCKED` or `CANCELLED`).
- **Candidate Failure Record (`CandidateFailureRecord`)**:
  - Stores `input_index`, `candidate_id`, `origin`, `code`, `message`, `attempt_count`, `cleanup_failure`, and optional `category` and `scope`.
  - Cleanup failures are recorded as boolean flags without replacing the primary failure code.
  - Categories and scopes are read from structured typed models, never parsed from error strings.
- **Code Counts (`FailureCodeSummary`)**:
  - Sorted deterministically by origin and error code, tracking exact recurrence frequencies.

---

## 5. Provenance Auditing & Grouping

`BatchProvenanceSummary` audits dataset and manifest identity across all executed candidates to detect data integrity anomalies:

- **Three Provenance Dimensions**:
  1. **Dataset Uniformity (`uniformity_state`)**:
     - `UNIFORM`: Exactly one verified dataset digest observed across all executed candidates, and every candidate's manifest identifier matched the batch configuration.
     - `CONFLICTING`: Multiple distinct dataset digests observed across executed candidates, or candidate manifest ID mismatched batch configuration.
     - `NO_RECEIPTS`: No candidate executed to the point of producing verified dataset provenance.
  2. **Manifest Consistency (`is_manifest_consistent`)**:
     - Evaluates whether all observed datasets share the same manifest identity.
  3. **Provenance Completeness (`is_complete`)**:
     - Evaluates whether all candidates produced verified provenance with zero unverified entries (`len(unverified_candidate_ids) == 0`).
- **Observed Datasets (`ObservedDatasetProvenance`)**:
  - Grouped by `(dataset_identity, manifest_identity, dataset_checksum_sha256)`.
  - Never leaks local filesystem paths.

---

## 6. Serialization & Safety

- All models are frozen Pydantic models (`frozen=True`, `extra="forbid"`).
- Numeric types enforce strict constraints (`StrictInteger`, `StrictFloat`, `ge=0`).
- Model serialization via `model_dump(mode="json")` and `to_dict()` produces stable, clean JSON structures without path disclosures, NaN, or Infinity values.
- Backward compatibility: `CandidateBatchResult` automatically derives its summary via `@model_validator(mode="before")` when instantiated without an explicit summary argument.
