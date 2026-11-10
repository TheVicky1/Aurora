# M2.4 Pairwise Candidate-Site Comparison Engine

## 1. Scope & Architectural Positioning

Milestone M2.4 introduces an internal, deterministic, and provenance-traceable pairwise comparison engine for evaluated candidate landing sites.

```text
CandidateBatchResult
      │
      ├── configuration (BatchCalculationConfiguration)
      ├── status (BatchExecutionStatus)
      ├── outcomes (tuple[CandidateExecutionOutcome, ...])
      └── summary (CandidateBatchSummary)
            │
            ▼
CandidateBatchComparisonResult  <── [M2.4 Comparison Engine]
      │
      ├── batch_id (str | None)
      ├── total_candidates (int)
      ├── total_pairs_evaluated (int = N*(N-1)/2)
      ├── eligible_pairs_count (int)
      ├── insufficient_evidence_pairs_count (int)
      ├── disjoint_domain_pairs_count (int)
      ├── incompatible_pairs_count (int)
      ├── unavailable_pairs_count (int)
      ├── batch_provenance (BatchProvenanceSummary)
      └── pairs (tuple[CandidatePairComparisonResult, ...])
            │
            ├── pair_id: cmp:{idx_a}:{len_a}:{id_a}:{idx_b}:{len_b}:{id_b}
            ├── candidate_a / candidate_b (CandidateComparisonRecord)
            │     ├── candidate (CandidateSite | None)
            │     ├── raw_input (Any)
            │     ├── provenance (CandidateExecutionProvenance | None)
            │     ├── failure (CandidateExecutionFailure | None)
            │     ├── validation_issues (tuple[CandidateValidationIssue, ...])
            │     └── failure_records (tuple[CandidateFailureRecord, ...])
            ├── eligibility (ComparisonEligibility)
            ├── metrics (AggregateComparisonMetrics | None)
            └── directional_comparisons (tuple[DirectionalHorizonComparison, ...] | None)
```

### In-Scope Responsibilities
- Pure functional, synchronous, in-memory pairwise evaluation ($O(N^2)$ for $N$ batch outcomes).
- Strictly decoupled 4-tier evaluation pipeline:
  1. **Availability**
  2. **Calculation Compatibility**
  3. **Geometric Domain Overlap**
  4. **Numerical Evidence Validity**
- Binary64 float exact equality on simulation configuration parameters within a batch.
- Strict non-null Tripartite Dataset Equivalence (`dataset_identity`, `manifest_identity`, `dataset_checksum_sha256`).
- Collision-proof composite pair identifiers anchored in source input indices.
- Engineering comparison tolerance ($\tau = 10^{-4}$ deg) for directional elevation equality.
- IEEE-754 binary64 azimuth quantization to 4 decimals with strict half-open interval $[0.0, 360.0)$ enforcement (rejection on $360.0^\circ$ rounding, zero modulo wrap).
- Complete preservation of raw inputs, AST validation issues, execution failures, and failure records.
- Strict RFC 8259 JSON serialization with structured serialization diagnostics.

### Out-of-Scope Boundaries (Strictly Enforced)
- **No candidate ranking, scoring, or dominance**: The engine provides descriptive angular differentials; it strictly forbids declaring "winners", landing viability scores, or probability distributions.
- **No cross-batch comparison workflow**: The batch comparison engine (`compare_candidate_batch()`) operates strictly on outcomes belonging to a single `CandidateBatchResult`. While low-level pairwise defensive checks (`compare_candidate_pair()`) verify configuration equality, comparing candidates across disparate batches is out of scope.
- **No public API exposure**: Simulation endpoints remain fail-closed behind HTTP 503.
- **No data mutation**: Source outcomes, profiles, and candidates are immutable and read-only.
- **No external astronomical or lunar ephemeris dependencies**: Operates entirely within the synthetic terrain simulation boundary without SPICE kernels or real lunar topography.

---

## 2. Four-Tier Evaluation Architecture

Every candidate pair $(A, B)$ is evaluated sequentially through four gates. A failure at an earlier tier short-circuits the comparison and guarantees that downstream tiers are not evaluated.

```mermaid
flowchart TD
    Start["Pair (A, B)"] --> Tier1{"Tier 1: Availability\nAre both profiles present?"}
    Tier1 -- No --> Unavail["UNAVAILABLE\n(Attribute reason: rejected, blocked, cancelled, failed)"]
    Tier1 -- Yes --> Tier2{"Tier 2: Compatibility\nTripartite match, frame, convention, config, duplicates, bounds?"}
    Tier2 -- No --> Incomp["INCOMPATIBLE\n(Record all incompatibility reasons)"]
    Tier2 -- Yes --> Tier3{"Tier 3: Domain Overlap\nShared quantized azimuths > 0?"}
    Tier3 -- No --> Disjoint["DISJOINT_DOMAIN\n(NO_SHARED_AZIMUTHS)"]
    Tier3 -- Yes --> Tier4{"Tier 4: Evidence Validity\nValid mutual angles count > 0?"}
    Tier4 -- No --> Insuff["INSUFFICIENT_EVIDENCE\n(ZERO_VALID_MUTUAL_DIRECTIONS;\nmetrics counts preserved, stats = None)"]
    Tier4 -- Yes --> Eligible{"All rays COMPLETE & valid?"}
    Eligible -- Yes --> Comp["ELIGIBLE_MUTUAL_COMPLETE"]
    Eligible -- No --> Part["ELIGIBLE_MUTUAL_PARTIAL"]
```

### Tier 1 — Availability Check
Verifies that both candidates successfully executed and produced a non-null `HorizonProfileResult`.
- If either profile is missing, status collapses to `ComparisonEligibility.UNAVAILABLE`.
- Reason mapping accurately identifies the failing candidate (`CANDIDATE_A_*`, `CANDIDATE_B_*`, or `BOTH_CANDIDATES_UNAVAILABLE`) and lifecycle state (`REJECTED`, `BLOCKED`, `CANCELLED_BEFORE_EXECUTION`, `CANCELLED_DURING_EXECUTION`, `FAILED`).
- `metrics` and `directional_comparisons` are strictly `None`.

### Tier 2 — Calculation Compatibility Check
Verifies physical and computational comparability of the two calculations:
1. **Tripartite Dataset Equivalence**: `dataset_identity`, `manifest_identity`, and `dataset_checksum_sha256` must all be non-empty strings and equal across both candidates. If any field is missing or empty, `UNVERIFIED_DATASET_PROVENANCE` is raised (preventing accidental `None == None` matches).
2. **Coordinate Reference Frame**: `profile_a.observer.frame == profile_b.observer.frame` (expected `"MOON_ME"`).
3. **Azimuth Convention**: `profile_a.azimuth_convention == profile_b.azimuth_convention`.
4. **Configuration Parameters**: Exact binary64 float equality within the batch:
   - `observer_height_m`
   - `maximum_distance_m`
   - `sampling_interval_m`
5. **Profile Azimuth Integrity**: Profile directions must not exceed bounds $[0.0, 360.0)$ or contain intra-profile duplicate quantized azimuth keys.
6. **Manifest Divergence Flag**: If candidates used different configured manifest IDs but share identical tripartite dataset verification, `configured_manifest_divergence` is flagged as `True` without blocking compatibility.

### Tier 3 — Geometric Domain Overlap Check
Computes the intersection of quantized azimuths requested by Candidate A and Candidate B.
- If $\text{keys}(A) \cap \text{keys}(B) = \emptyset$, status is `ComparisonEligibility.DISJOINT_DOMAIN` with `disjoint_domain_reason=NO_SHARED_AZIMUTHS`.
- `metrics` and `directional_comparisons` remain `None`.

### Tier 4 — Numerical Evidence Validity Check
Evaluates horizon elevation angles across all shared azimuths:
- A direction comparison is valid if and only if both $\alpha_a$ and $\alpha_b$ are non-null and finite.
- If valid count $M = 0$, eligibility is `ComparisonEligibility.INSUFFICIENT_EVIDENCE`.
  - **Evidence Preservation Invariant**: `metrics` is **NOT** `None`. All observation counts (`requested_directions_a/b_count`, `mutual_azimuths_count`, `mutual_unknown_directions_count`, `mutual_invalid_directions_count`) are fully populated. Only differential statistics (`mean_angle_difference_deg`, etc.) collapse to `None`.
- If $M > 0$:
  - If $M = \text{mutual\_azimuths}$ and all rays are `CoverageState.COMPLETE` $\implies$ `ELIGIBLE_MUTUAL_COMPLETE`.
  - Otherwise $\implies$ `ELIGIBLE_MUTUAL_PARTIAL`.

---

## 3. Azimuth Quantization & IEEE-754 Boundary Contracts

To ensure exact key matching without floating-point binning artifacts:
- **Quantization Function**: `quantize_azimuth(azimuth_deg: float) -> float` applies round-to-nearest on binary64 IEEE-754 floats to 4 fractional decimal places (`round(v, 4)`).
- **Negative Zero Sanitization**: IEEE-754 `-0.0` and values rounding to `-0.0` are explicitly sanitized to `+0.0`.
- **Strict Half-Open Interval $[0.0, 360.0)$**:
  - Any input value that rounds to $\ge 360.0^\circ$ (such as $359.99996^\circ$) raises an explicit `AzimuthOutOfBoundsError`.
  - The engine strictly refuses to silently wrap $360.0^\circ$ to $0.0^\circ$ using modulo arithmetic, preserving topological boundary safety.
  - Negative values ($< 0.0^\circ$) raise `AzimuthOutOfBoundsError`.
  - Non-finite numbers (`NaN`, `+Inf`, `-Inf`) raise `ValueError`.

---

## 4. Directional Difference & Engineering Tolerance

For each shared azimuth $\theta$, the angular elevation difference is defined as a pure linear signed subtraction:
$$\Delta \alpha(\theta) = \alpha_a(\theta) - \alpha_b(\theta)$$

### Directional Classification Policy
Differences are categorized using an explicit engineering comparison tolerance:
$$\tau = 10^{-4} \text{ degrees} \approx 0.36 \text{ arcseconds}$$

1. **Direction A Higher**: $\Delta \alpha(\theta) > +\tau$
2. **Direction B Higher**: $\Delta \alpha(\theta) < -\tau$
3. **Directions Equal Within Tolerance**: $|\Delta \alpha(\theta)| \le \tau$

> **Engineering Convention & Scope Notice**:
> The threshold $\tau = 10^{-4}$ degrees is designated strictly as a **pragmatic engineering comparison convention**, established to prevent floating-point micro-differentials from arbitrarily biasing directional classifications. It is **not** a scientifically derived threshold, does **not** model physical DEM resolution limits, and implies **no** physical measurement accuracy or scientific uncertainty bounds. Directions satisfying $|\Delta \alpha(\theta)| \le \tau$ are classified as equal *within engineering tolerance*, never as mathematically identical or physically indistinguishable.

---

## 5. Ray Coverage Matrix & Evidence Classification

Evaluation of mutual directions follows a complete $4 \times 4$ coverage truth table:

| Candidate A Ray State | Candidate B Ray State | Valid Comparison? | Ray Quality Classification |
|:----------------------|:----------------------|:-----------------:|:---------------------------|
| `COMPLETE`            | `COMPLETE`            | Yes               | `mutual_complete`          |
| `COMPLETE`            | `PARTIAL`             | Yes               | `mutual_partial`           |
| `PARTIAL`             | `COMPLETE`            | Yes               | `mutual_partial`           |
| `PARTIAL`             | `PARTIAL`             | Yes               | `mutual_partial`           |
| `COMPLETE` / `PARTIAL`| `UNKNOWN` / `INVALID` | No                | `asymmetric_validity`      |
| `UNKNOWN` / `INVALID` | `COMPLETE` / `PARTIAL`| No                | `asymmetric_validity`      |
| `UNKNOWN`             | `UNKNOWN`             | No                | `mutual_unknown`           |
| `INVALID`             | `INVALID`             | No                | `mutual_invalid`           |
| `UNKNOWN`             | `INVALID`             | No                | `mutual_invalid`           |
| `INVALID`             | `UNKNOWN`             | No                | `mutual_invalid`           |

The 5 ray quality classifications are strictly mutually exclusive and satisfy the directional conservation law:
$$\text{mutual\_complete} + \text{mutual\_partial} + \text{asymmetric\_validity} + \text{mutual\_unknown} + \text{mutual\_invalid} = \text{mutual\_azimuths}$$

When neither candidate produces a valid elevation angle, `INVALID` takes precedence over `UNKNOWN` to distinguish data corruption/unavailability from unobserved terrain.

### Separation of Mutual Directions and Domain Asymmetry
- **Mutual Directions**: Directions requested by *both* candidates are classified using the ray state matrix above.
- **Domain Asymmetry**: Directions requested by Candidate A but not Candidate B (and vice versa) are recorded separately as `unmatched_directions_a_count` and `unmatched_directions_b_count`. They are excluded from mutual angle differentials.

### Physical Evidence States (`ComparisonEvidenceState`)
- `COMPLETE_EVIDENCE`: All mutual directions are valid and all rays have complete coverage.
- `PARTIAL_RAY_ONLY`: All mutual directions are valid, but at least one ray had partial obstacle truncation.
- `INCOMPLETE_DIRECTIONS_ONLY`: Valid rays are all complete, but some directions could not be evaluated (`UNKNOWN` or `INVALID`).
- `PARTIAL_RAY_AND_INCOMPLETE_DIRECTIONS`: Both partial rays and missing directions are present.
- `ZERO_VALID_EVIDENCE`: No valid angle comparisons could be computed ($M = 0$).

---

## 6. Lossless Candidate Preservation & Serialization

`CandidateComparisonRecord` guarantees zero data loss across the candidate lifecycle:

```python
class CandidateComparisonRecord(_ComparisonBaseModel):
    input_index: StrictInteger
    candidate_id: str | None
    status: CandidateExecutionStatus
    attempt_count: StrictInteger

    # Validated entity (None if rejected)
    candidate: CandidateSite | None

    # Raw submitted input (Preserved as an isolated snapshot in memory)
    raw_input: Any

    # Execution provenance and verified terrain snapshot
    provenance: CandidateExecutionProvenance | None
    azimuth_convention: str | None

    # Failures and validation issue records
    failure: CandidateExecutionFailure | None
    validation_issues: tuple[CandidateValidationIssue, ...]
    failure_records: tuple[CandidateFailureRecord, ...]

    # In-memory snapshot & RFC 8259 serialization diagnostics
    raw_input_snapshot_issue: RawInputSnapshotIssue | None
    raw_input_serialization_issue: RawInputSerializationIssue | None
```

### Safe In-Memory Snapshot Strategy & Ownership Policy
To prevent external mutations (`raw["latitude"] = 10.0`) from mutating previously recorded candidate state:
- **Intake Snapshot**: At intake (`_build_candidate_comparison_record`), an isolated defensive deep snapshot (`_snapshot_raw_input()`) is created.
- **Complete Isolation for Supported Containers**: Mappings (`dict`), sequences (`list`, `tuple`), sets, and immutable primitives (`str`, `int`, `float`, `bool`, `bytes`, `None`) are recursively cloned into fresh containers. For these supported types, `record.is_snapshot_isolated` is strictly `True` and `record.raw_input_snapshot_issue` is `None`.
- **Cyclic Graph Resolution**: Circular references are resolved via an object memo table (`id(obj) -> clone`), faithfully cloning cyclic structures without infinite recursion.
- **No False Claims of Isolation for Custom Objects**: If an arbitrary custom Python object or uncopyable type is encountered, it is retained by reference so caller data is never discarded, but `record.is_snapshot_isolated` is set to `False` and an explicit `RawInputSnapshotIssue(code=UNSUPPORTED_TYPE)` is recorded. The engine strictly refuses to silently claim complete isolation for non-standard objects.
- **Safe Depth Limiting**: If nesting depth exceeds `_MAX_RAW_INPUT_DEPTH = 20`, recursion terminates safely to protect against stack exhaustion and records `RawInputSnapshotIssue(code=MAX_DEPTH_EXCEEDED)`. Deeper structures are never silently assumed to be isolated.

### Strict RFC 8259 JSON Serialization Protocol
Raw inputs in Python may contain non-JSON objects, circular references, or non-finite numbers.
Calling `to_dict()` invokes `_safe_serialize_raw_input()`:
- Supported primitives (`dict`, `list`, `str`, `int`, finite `float`, `bool`, `None`) are serialized cleanly.
- Problematic inputs produce an explicit `RawInputSerializationIssue`:
  - `NON_MAPPING_RAW_INPUT`: Raw candidate was a non-dict primitive (e.g. `int` or `str`).
  - `CIRCULAR_REFERENCE`: Container references itself or an ancestor.
  - `NON_STRING_KEY`: Dict key is not a string.
  - `UNSUPPORTED_TYPE`: Custom Python class or object.
  - `NON_FINITE_NUMBER`: `NaN` or `Infinity`.
  - `MAX_DEPTH_EXCEEDED`: Nesting depth exceeds 20 levels.

---

## 7. Deterministic Pair Identity & Ordering

For any pair of candidates, canonical ordering is strictly enforced:
$$\text{candidate\_a.input\_index} < \text{candidate\_b.input\_index}$$

### Length-Prefixed Pair ID Structure
To prevent ambiguity when candidate IDs contain delimiters, numbers, or are missing/empty:
$$\text{pair\_id} = \texttt{"cmp:\{idx\_a\}:\{len\_a\}:\{id\_a\}:\{idx\_b\}:\{len\_b\}:\{id\_b\}"}$$

### Scope & Uniqueness Boundary
- **Batch-Scoped Uniqueness Domain:** `pair_id` is an intra-batch identifier. Collision-freedom is strictly guaranteed across all unordered pairs within a single candidate batch. Because every pair within a batch of size $N$ possesses a strictly unique canonical index pair $(i, j)$ with $0 \le i < j < N$, collisions within the batch are mathematically impossible regardless of whether candidate IDs are missing, empty, or duplicated.
- **Cross-Batch Disambiguation:** Across distinct batches, pairs sharing identical input indices and IDs may produce identical `pair_id` strings. For persistence or cross-batch analysis, global uniqueness is established via the composite key `(batch_id, pair_id)`.
- **Identity Normalization of `None` and `""`:** Both unprovided IDs (`None`) and empty strings (`""`) encode with length prefix `0` (`0::`). This equivalence is intentional: under M2.1 candidate identity specifications, blank or whitespace-only IDs fail validation and are normalized to the absence of recoverable candidate identity. Because input indices ($i \ne j$) always differ, candidates with missing or blank IDs never collide.

Examples:
- Standard pair: `cmp:0:6:SITE-1:1:6:SITE-2`
- Missing and empty IDs: `cmp:0:0::1:0:` (Candidate 0 has `None`, Candidate 1 has `""`)
- Duplicate IDs across rejected candidates: `cmp:2:9:DUPLICATE:5:9:DUPLICATE`
- Delimiters in IDs: `cmp:0:3:1:B:1:1:C`

---

## 8. Batch Aggregation & Pairwise Conservation

`compare_candidate_batch()` evaluates all distinct unordered pairs:
$$\text{Total Pairs} = \frac{N(N - 1)}{2}$$

Every evaluated pair falls into exactly one mutually exclusive eligibility bucket:
$$\text{total\_pairs} = N_{\text{eligible}} + N_{\text{insufficient}} + N_{\text{disjoint}} + N_{\text{incompatible}} + N_{\text{unavailable}}$$

The batch result embeds the batch's `BatchProvenanceSummary` and candidate failure records, maintaining complete traceability back to terrain receipts and M1 executions.

