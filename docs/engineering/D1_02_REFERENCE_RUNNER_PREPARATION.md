# D1-02 reference-runner preparation — no execution

[Vicky's #20 follow-up approval](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6724004194)
permits independent-reference investigation and runner-facing software preparation.
This phase starts from accepted `main` at
`1c5011162b31128da9a797449f6d8c1ea84cf883`. Operational PR #31 is separate and was
unmerged at branch creation. This implementation neither imports nor depends on it.

[Vicky's delegated engineering authority](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6724679610)
also permits focused implementation, forensic validation and PR delivery. It does
not authorize actual kernel use, scientific execution or final merge approval.

The existing [R1–R7 catalog and assessment](D1_02_REFERENCE_VALIDATION_PREPARATION.md)
remain unchanged. See the [source investigation](D1_02_REFERENCE_SOURCE_INVESTIGATION.md)
for newly inspected documentation, unresolved evidence and candidate alternatives.

## File scope

| File | Responsibility |
|---|---|
| `services/simulator/src/simulator/ephemeris/reference_runner.py` | Strict internal declarations, bounded parsers and deterministic inert planning |
| `services/simulator/tests/test_reference_runner.py` | Portable normal/boundary/adversarial/no-execution tests |
| `docs/engineering/D1_02_REFERENCE_SOURCE_INVESTIGATION.md` | Primary-source investigation and honest case/tolerance disposition |
| `docs/engineering/D1_02_REFERENCE_RUNNER_PREPARATION.md` | Exact interfaces, fields, semantics and future execution gates |
| `docs/engineering/D1_02_REFERENCE_VALIDATION_PREPARATION.md` | Link this separate preparation layer without altering accepted schemas |

No #31 file, existing fixture, shared/API schema, dependency, CI/policy, D1-03/04/05,
D2-04, ENU, skyline, visibility, frontend or mission-scoring change is included.

## Entry points

```python
parse_independent_reference(data: bytes) -> IndependentReferenceDeclaration
parse_frozen_tolerance(data: bytes) -> FrozenToleranceDeclaration
prepare_reference_run(
    case: ReferenceCase | None = None,
    *,
    context: ReferenceContextDeclaration | None = None,
    source: IndependentReferenceDeclaration | None = None,
    frozen_tolerance: FrozenToleranceDeclaration | None = None,
) -> RunnerPreparationReport
```

The parsers reuse bounded strict UTF-8 JSON: maximum 65,536 bytes, no duplicate
keys/nonfinite JSON/unsupported fields/coercion. Unsupported integer versions
give `KernelTimeError("schema_unsupported")`; other invalid inputs give sanitized
`KernelTimeError("invalid_input")`. No parser opens a file or fetches a URL.

Preparation accepts typed review metadata only. It has **no backend/callback,
converter, observations, result ingestion, session or execution parameter**.
All code is portable metadata handling. UTC normalization uses Python datetime;
no SpiceyPy import, worker launch, kernel handling or scientific comparison occurs.

## Exact internal records

All records use strict/frozen `VersionedRecord`, integer `schema_version=1`,
unknown-field rejection and immutable tuples. Digests are lowercase SHA-256 of
validated normalized Pydantic JSON, not original source-document bytes, original
manifest/kernel hashes, custody verification or signed approvals.

### IndependentReferenceDeclaration

| Fields | Contract |
|---|---|
| `case_id`, `case_model_sha256` | R1/R2/R4/R5 and the exact case-model fingerprint |
| `source_url`, `source_location`, `source_revision`, `source_inspected_on` | HTTPS citation, nonblank location/revision and actual ISO inspection-date declaration |
| `independence_statement` | Nonblank explanation for review; not an authenticated independence claim |
| `input_utc`, `candidate_lsk_version` | One aware timestamp for absolute cases; ordered endpoint pair for R5; candidate LSK context |
| `published_expected_et_seconds` | Finite absolute ET for R1/R2/R4; null for R5 |
| `published_interval_tdb_seconds` | Positive finite independently published interval for R5; null for absolute cases |
| `published_decimal_places` | Strict integer 0–16 describing cited precision |
| `verification_status` | Fixed `unverified_declaration` |

R2 requires the accepted pre-2000 input/negative ET constraint. R4 requires
fractional input. R5 requires ordered distinct endpoints. Input normalization
rejects unknown offsets, UTC overflow, literal leap seconds and excess precision.
This declaration cannot reclassify property or negative controls as absolute
references. A time-standard background citation without a numerical TDB target
is research material, not a valid interval reference for this model.

Binding checks case ID/fingerprint, normalized input(s), candidate LSK and any
existing published target, precision, URL and location. R4's second equivalent
offset is retained by the original case fingerprint and planned input index.
New evidence for a pending case remains an unverified declaration, not an update
to the accepted pending catalog. Existing R2/R4/R5 gaps remain visible.

### FrozenToleranceDeclaration

| Fields | Contract |
|---|---|
| `case_model_sha256`, `context_model_sha256`, `source_model_sha256` | Bind exact case/context/source metadata; source is null only for R3/R6 property rules |
| `comparison_kind` | `absolute_et`, `offset_equivalence`, `leap_interval` or `repeatability`; no ET tolerance for R7 |
| `absolute_tolerance_seconds`, `relative_tolerance` | Finite nonnegative seconds; numerical zero relative tolerance under the current proposal |
| `tolerance_rationale`, `review_reference` | Nonblank rationale and HTTPS review citation |
| `reviewer_login`, `reviewer_account_id` | Declared `TheVicky1` / strict integer `224829651`, not proof of authorship |
| `declared_frozen_at_utc` | Representable aware timestamp normalized to UTC |
| `verification_status` | Fixed `unverified_declaration` |

"Frozen" records what the supplier claims was reviewed. It does not authenticate
GitHub review, approve a threshold or clear a gate. A complete matching declaration
still retains `tolerance_not_approved`, `reference_review_pending` and all other
scientific blockers. There is no actual approved/frozen record in the repository.
Changing the claimed threshold changes its fingerprint; a later authorized runner
must independently verify the precise reviewed declaration before any comparison.

### AttemptPlan and RunnerPreparationReport

`AttemptPlan` fields: `schema_version`, canonical microsecond `input_utc`, original
`input_index` (0/1), `planned_attempt_count` (integer 1–100), nullable
`negative_scenario`, fixed `worker_policy="fresh_single_use"`.

The input index is material: a future runner must retrieve the corresponding
original input from the same fingerprint-bound case before invoking the public
aware-datetime adapter. Merely sending the normalized UTC twice would not exercise
original-offset handling. R7's timestamp is only a valid seed; its named scenarios
require separately reviewed negative-control input construction later.

| Case | Grouped schedule | Planned total with current catalog |
|---|---|---:|
| R1/R2 | One input, one attempt | 1 each |
| R3/R4/R5 | Two original indices, one attempt each | 2 each |
| R6 | Two original indices, ten fresh-worker attempts each | 20 |
| R7 | Six distinct accepted negative scenarios, one attempt each | 6 |

No schedule is executed. R6's grouping does not conflate planned attempts with
actual attempts, and repeatability is not independent scientific truth.

Report fields: `schema_version`, fixed `scope="runner_preparation_only"`,
`preparation_status` (`blocked` or metadata `failed`), nested unchanged
`reference_assessment`, `source_state`/`source_model_sha256`,
`frozen_tolerance_state`/`frozen_tolerance_model_sha256`, nullable `comparison_kind`,
immutable `attempts`, `planned_total_attempts` (0–200), sorted exact `blockers`,
strict `actual_attempt_count=0`, null `observations`/`residuals`/
`execution_provenance`, fixed scientific `not_executed`/`not_established` statuses.
R1–R7 comparison kinds are fixed by the accepted category; absent/invalid cases
have no plan. Serialized reports validate plan counts/indices, nested assessments,
digest/state relationships, declaration requirements and exact diagnostics.

## Diagnostics and privacy

Declaration states are `not_required`, `missing`, `invalid`, `mismatched` or
`declared_unverified`. A malformed typed/copy-bypassed record is invalid; a valid
record bound to different metadata is mismatched. Invalid/mismatched states and
the existing assessor's metadata failures produce `preparation_status="failed"`.
This never means a scientific conversion was attempted or failed.

All nested assessor blockers remain. Additional unconditional blockers are
`execution_backend_not_connected` and `comparison_rule_review_pending`.
For each required/supplied declaration, append its state as
`reference_source_<state>` or `frozen_tolerance_<state>` (omit `not_required`).
Exact sorted diagnostics prevent removed/extra/contradictory states. Complete
declarations remain blocked; there is no ready/pass/enable state.

Models supplied through `model_copy`/`model_construct` are revalidated with
serialization warnings treated as contained failures. Reports contain normalized
input times, plans and digests, not source/review text, private context or raw errors.
Raw declarations/direct model exceptions may contain input; do not publish them.

## Future runner path — deliberately unimplemented

1. Review the actual source/case revisions, precision and tolerance declaration;
   authenticate exact approval independently. A matching hash is insufficient.
2. Satisfy #19 actual custody/storage/snapshot/runtime/use permissions. Operational
   PR #31 review/merge alone does not supply actual inputs or execution permission.
3. Separately review the future startup/execution/report interfaces, then authorize
   connecting an operational backend. No such connection is made here.
4. Revalidate all case/source/context/tolerance fingerprints and permission at
   execution time. Reject any drift; do not widen tolerances after observing failure.
5. Execute original inputs through fresh isolated sessions, retain actual command,
   runtime/kernel/approval context and results, then apply the reviewed absolute,
   property, interval or negative-control rule. Do not reuse preparation's fixed
   zero-observation report as an execution result model.
6. Review actual mandatory references and obtain explicit scientific/team acceptance.
   Only then consider the separate #21 ENU documentation reconciliation and D2-01.

No real kernel custody, scientific validation, frozen tolerance acceptance, public
contract change, D2 work or Level 3 completion is implied by this preparation.

## Portability regression protection

Oversized and deeply nested parser inputs have short explicit pytest case IDs.
A portable collection guard bounds this module's test IDs to 512 UTF-16 units,
preventing parser payloads from overflowing Windows' `PYTEST_CURRENT_TEST`
environment variable. All tests in this module run without POSIX-only primitives
or platform skips; native Windows execution is verified separately by PR CI.
