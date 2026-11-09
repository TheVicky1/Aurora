# D1-02 reference-validation preparation

[Vicky's #20 decision](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6720963128)
authorizes preparation of evidence models, blocked-state handling and software
tests. It does not authorize scientific execution. This work starts from accepted
`main` at `320ae9b96191fd6f6cd324aec6bb516e89a4d816`, including merged #19
preparation PR #28. It does not import or depend on #19 preparation types, and
leaves that implementation unchanged.

## Scope and entry points

`simulator.ephemeris.reference_evidence` provides:

- `parse_reference_catalog(data: bytes) -> ReferenceCatalog`: bounded strict JSON
  parsing of the internal pending R1–R7 catalog. Unknown integer catalog versions
  raise `KernelTimeError("schema_unsupported")`; all other invalid catalog inputs
  raise sanitized `KernelTimeError("invalid_input")` without raw input/error text.
- `assess_reference_case(case=None, *, context=None) -> ReferenceAssessment`:
  pure metadata validation/fingerprinting. Typed inputs are copied and revalidated
  to contain `model_copy`/`model_construct` bypasses. Serializer warnings are treated
  as errors and contained, so malformed input values cannot leak through warnings.

No function discovers/opens files, fetches URLs, imports SpiceyPy, queries runtime
identity, starts workers, loads/snapshots kernels, converts UTC to ET, compares
observed ET against expectations or grants scientific acceptance. UTC input
normalization uses Python datetime only and is not UTC-to-ET conversion.

The APIs operate on explicitly supplied metadata. Raw records and direct model
validation exceptions may contain private input; do not publish them. Assessments
contain stable diagnostics, normalized timestamps and model digests, not raw
custody/source/runtime declarations or private paths.

## Strict internal records

All records are internal v1 Pydantic models: frozen, unknown-field rejecting,
strict types and immutable tuples. Manifest/approval/kernel/public contracts are
unchanged. Catalog input is limited to 65,536 original UTF-8 bytes and rejects
duplicate keys, nonfinite/recursive JSON and unsupported versions. JSON arrays are
explicitly frozen as tuples; arbitrary iterables are not accepted.

| Record | Exact fields |
|---|---|
| `ReferenceCatalog` | `schema_version=1`, `scope="pending_reference_metadata_only"`, `scientific_execution_authorized=false`, HTTPS `custody_gate`/`reference_gate`, exactly seven ordered `cases` R1–R7. JSON `0` cannot substitute for `false`. |
| `ReferenceCase` identity/category | `schema_version=1`, `case_id` R1–R7, `case_revision`, `evidence_kind`, nullable `property_kind`. Each ID has a fixed category/property; a property cannot be reclassified as an absolute reference. |
| Case input/source | `input_utc` (one/two inputs according to the case), nullable `source_url`, `source_location`, `source_inspected_on`, `source_review_status="proposed"\|"pending_independent_evidence"`, nullable `published_expected_et_seconds`, `published_decimal_places`, `expected_relationship`, and `candidate_lsk_version`. |
| Case tolerance | Nullable `proposed_absolute_tolerance_seconds`, `proposed_relative_tolerance`, `tolerance_proposal_rationale`: supplied together, finite/nonnegative, and never approval. `approved_absolute_tolerance_seconds` must be null. |
| Case execution/control | `approved_kernel_sha256` and `observed_et_seconds` must be null; `planned_repetitions` is exactly one outside R6 and exactly ten per input for R6, `actual_repetitions` is strictly integer zero; `negative_scenarios` contains exactly the six distinct proposed scenarios for R7 and is empty otherwise; `status="blocked"`, nonblank `reason`. |
| `ReferenceContextDeclaration` | `schema_version=1`; nullable `manifest` (`ApprovedManifestIdentity`), `kernel` (`ApprovedKernelIdentity`), `approval_record_id`, `approval_record_sha256`, `runtime` (`RuntimeRequirement`), `python_version`, `platform`, `source_commit` (40 lowercase hexadecimal characters); fixed `verification_status="not_verified"`. All optional evidence fields must be explicitly present, with null for absence. |
| `ReferenceAssessment` identity | `schema_version=1`, `assessment_scope="metadata_only"`, `assessment_status="blocked"\|"failed"`, nullable `case_id`, `case_revision`, `evidence_kind`, `case_model_sha256`, `context_model_sha256`, `planned_repetitions`; immutable `normalized_utc_inputs`, sorted unique `blockers` and `failure_codes`. |
| Assessment execution | Strict integer `actual_repetitions=0`; `observed_et_seconds`, `residual_seconds`, `execution_provenance` are null; `scientific_execution_status="not_executed"`; `scientific_acceptance_status="not_established"`. There is no pass/ready/execute state. |

Absolute reference numbers must have an HTTPS source, nonblank location, real ISO
inspection date and published precision (integer 0–16). This checks declaration
consistency, not source authenticity. A source inspection date is not an execution
date or approval. Property/negative-control cases cannot carry absolute ET values
or decimal precision. Blank/control-bearing evidence descriptions are rejected.

Timestamp inputs use explicit ISO offsets and at most six fractional digits.
Naive, invalid calendar/offset, literal leap-second `:60`, excess precision, UTC
overflow and unknown `-00:00` offset inputs are rejected instead of approximated.
Equivalent-offset cases must normalize to the same instant. R3 must target the
catalog's R1 instant, not merely any equivalent pair. Normalized report inputs use
six fractional digits and `Z`. R5 has ordered distinct endpoints; R6
has distinct inputs matching the catalog's R1 and R2. No TDB interval is inferred
from a Python datetime difference.

R2 deliberately requires a pre-2000 calendar input for this pre-J2000 test plan,
and a negative expected ET if independently sourced later. This conservative
planning constraint is not a computed UTC-to-ET threshold or a substitute for an
independent value. Persisted assessments also validate input count, normalization,
equivalence and repetition shape against their case category.

Model hashes identify normalized validated Pydantic JSON under the locked software
context. They are not original-file hashes, kernel checksums, custody verification,
approval signatures or scientific evidence. `ReferenceContextDeclaration` can
record complete future provenance, but it never proves those declarations match
actual inputs, approved custody or a running toolkit. Reports do not assert that
declared context is compatible with a case.

## Outcome and failure semantics

Every assessment retains:

- `scientific_execution_not_authorized`;
- `kernel_custody_unavailable`;
- `runtime_context_unverified`;
- `reference_review_pending`.

Missing case/context gives `reference_case_missing`/`runtime_context_missing`.
Partially specified context gives `runtime_context_incomplete`. Malformed typed
objects give `reference_case_invalid`/`runtime_context_invalid` and corresponding
`failure_codes`, changing assessment status to **failed metadata validation**.
This is not a scientific test failure or an attempted conversion. Complete valid
declarations still produce **blocked**, never pass.

Missing R1/R2/R4 absolute expectations or pending R5 independent evidence retain
`independent_reference_missing`. Missing property definitions retain
`property_definition_missing`. R1–R6 always retain `tolerance_not_approved`, even
when a tolerance proposal exists. R7 is an error-control plan and needs no numerical
ET comparison tolerance. Models reject contradictory categories, context states,
case identity, failure diagnostics, removed gates or inserted execution evidence.
Missing and invalid cases are mutually exclusive, and missing absolute/property
evidence diagnostics cannot be attached to an unrelated case category. R7 cannot
carry an expected metamorphic relationship.

## Proposed R1–R7 matrix

| Case | Evidence class and plan | Missing/blocked evidence |
|---|---|---|
| R1 | Independent absolute target: UTC `2017-07-14T19:46:00Z`, published ET `553333629.183727`, six decimal places, candidate `naif0012.tls`. Proposed absolute tolerance `1e-6 s`, relative tolerance zero, with recorded rounding/platform rationale. | Actual LSK identity/custody/runtime, final source/context review, accepted tolerance and execution permission. |
| R2 | Independent pre-J2000 candidate: `1999-01-01T00:00:00Z`. | Independent expected ET/source/precision and tolerance remain absent. |
| R3 | Metamorphic offset equivalence: R1 instant as UTC and `2017-07-15T01:16:00+05:30`. Proposed same-platform exact-result equality under the same pinned context. | Reviewed comparison rule and actual authorized execution. This is not a second independent absolute reference. |
| R4 | Independent fractional-second target with `.123456` UTC and equivalent `+05:30` input. | Independent fractional expected ET/source/precision and tolerance remain absent. No exact fixed UTC/ET increment is assumed. |
| R5 | Metamorphic leap-boundary plan using representable `2016-12-31T23:59:59Z` and `2017-01-01T00:00:00Z`. | Independently reviewed relationship, source/LSK evidence and tolerance; no literal `:60` datetime or invented TDB interval. |
| R6 | Metamorphic repeatability: exactly ten fresh isolated-worker attempts per R1/R2 input under identical pinned context; the record rejects any other count. | Comparison rule/repeatability execution review. Actual repetitions remain zero; repeatability does not establish independent truth. |
| R7 | Negative controls: missing/wrong/unapproved kernel, runtime identity mismatch, kernel-load failure and invalid datetime. | Plan only. Software validation/error tests may run; no actual kernel-load control or scientific execution is authorized. |

R1 source: [NAIF str2et_c, first example](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/str2et_c.html#Examples),
inspected 2026-11-08. The example documents the LSK name, input, published value
and six-decimal output. It is documentary reference evidence, not an Aurora run.
The toolkit defines ET as TDB seconds past J2000. No operational conversion or
observed result is introduced by retaining this citation.

## Validation and remaining gates

Tests exercise parsing, classifications, input precision, source/tolerance
consistency, missing/invalid context, forbidden execution claims, model-copy
bypasses, private warning containment, provenance hashes and no operational calls.
They run on Ubuntu and Windows without new platform skips. Existing D1-02 POSIX
operation tests retain their existing narrowly scoped Windows skips.

Run focused tests and the complete locked Python validation, repository policy,
Ruff, pytest, whitespace and existing client-contract fixture. Record actual counts,
warnings/failures/skips and distinguish software-test passes from scientific
references. No mock or skip may establish Level 3.

Operational input use still requires [#19](https://github.com/TheVicky1/Aurora/issues/19)
review identifying actual lawful custody, source/version, real hash, custodian/
verifier, private storage and approval/revocation context. [#20](https://github.com/TheVicky1/Aurora/issues/20)
must approve independent references, tolerances and execution before a separately
authorized operational implementation and actual reference execution. No API,
dependency, CI, D1-03/04/05, D2-04 or scientific-availability contract changes occur.
Windows operation stays fail-closed. D1-02 scientific/team acceptance, the separate
ENU documentation reconciliation and D2-01 remain future gates.

## Separate runner-facing preparation

[Vicky's later #20 approval](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6724004194)
permits the separate [runner-preparation layer](D1_02_REFERENCE_RUNNER_PREPARATION.md)
and [independent-source investigation](D1_02_REFERENCE_SOURCE_INVESTIGATION.md).
It reuses these unchanged pending records and preserves all mandatory blockers.
Source/frozen-tolerance declarations and deterministic schedules are review
metadata, not authenticated approval, actual results or execution authorization.
No operational backend, real kernel or scientific comparison is connected.
