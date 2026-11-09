# D1-02 acceptance decision package — proposed revision 2

Status: **PROPOSED; operational use and scientific acceptance remain blocked.**
Prepared against accepted `main` at
`40a00801f6b00da8a09e907cdb6c00a0384d2faa`, including merged PRs #31–#35.
This document requests specific remaining decisions; it records no scientific approval,
actual kernel identity, private record, execution result or scientific acceptance.

Authority and closure requirements:
[Vicky's #19 checklist](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6726728228)
and [Vicky's #20 checklist](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6726729004).
Ordinary D1-02 engineering/PR ownership is delegated; external custody, activation,
scientific execution and final maintainer acceptance are separate gates.

## Current maintainer disposition — custody deferred, science undecided

[Vicky's latest #19 instruction](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6734254171)
explicitly retains **K-C deferral**. No person is authorized yet to acquire,
supply, store, inspect, snapshot, load or execute any real SPICE kernel. K1–K3
remain blocked/pending until the concrete external facts and operation permissions
are supplied. K-A/K-B below are future alternatives, not current permissions.

[Vicky's latest #20 instruction](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6734255226)
does not approve or freeze any R1–R7 scientific source, expectation/property,
precision, tolerance, R5 approach/error budget, runtime/platform scope or execution
authorization. Those remain proposed or deferred pending explicit independent
scientific review and maintainer decisions. Software-only evidence models,
engineering tests, research, documentation and focused PRs remain delegated.

PRs #34 and #35 are merged engineering work. Their approvals do not override these
explicit deferrals, establish real evidence, close #19/#20 or authorize D2-01.
Separate real-input permissions, scientific execution and eventual independent
Level 3/D1-02 team acceptance remain required. Reported matches from doubles and
metadata fingerprints cannot clear any of those gates.

## 1. What is already delivered

| Evidence | Accepted software only |
|---|---|
| #17 / #26 | Pinned binding, strict kernel/approval records, trusted configuration and single-use unavailable worker/time boundary |
| #28 / #29 | Custody/configuration and independent-reference evidence preparation |
| #31 | Dormant secure snapshot/native backend; production backend remains unavailable |
| #32 | Source/tolerance declarations and deterministic blocked preparation plans |
| #33 | Separate engineering-double result ledgers, comparisons and private orchestration |
| #34 | Bound preparation/engineering handoff, reviewed software fixes and proposed acceptance decision package |
| #35 | Dormant snapshot namespace/privacy and post-load validation hardening |

No item establishes actual custody, a scientifically approved tolerance or real
reference execution. #19/#20 remain open. #21–#23 retain predecessor gates;
neither this package nor its merge authorizes their implementation or acceptance.

## 2. Decision K — source, custody and permissions (#19)

**Current disposition: K-C remains in force.** Any future move to K-A/K-B requires
an explicit replacement decision and separate operation permissions:

- **K-A (recommended if available):** Vicky names a custodian to supply an already
  lawfully held exact LSK copy, with an independent verifier.
- **K-B:** Vicky names a human and explicitly permits manual acquisition from an
  identified official source/version. This is not permission for automatic download.
- **K-C:** Continue deferral; operational use and scientific execution stay blocked.

Candidate version remains `naif0012.tls` for the cited reference context. A floating
latest alias is unsuitable. Only an LSK is needed for the time-only scope; no
planetary ephemeris, lunar frame kernel, PCK or terrain dataset is requested.

For K-A/K-B the restricted evidence record must supply all of:

| Required field/decision | Current disposition |
|---|---|
| Approved source URL and exact version | Candidate only; explicit decision required |
| Named custodian and independent verifier | Not supplied by this package |
| Supply/acquisition UTC date and lawful-copy evidence | Required actual evidence |
| Actual byte size and SHA-256 | Required from approved bytes, independently recomputed; no illustrative digest |
| Intended use | Proposed local UTC-to-ET reference validation only |
| Operator/runtime account and storage root | Explicit private configuration outside Git/public artifacts |
| Access controls, retention and cleanup | Required restricted policy, including permission/ownership assumptions |
| Manifest and approval identities | Exact manifest ID/version/byte digest, kernel identity/digest, purpose and runtime |
| Approval issuer and independent verifier | Required named authority; self-declared references are insufficient |
| Record validity start/end | Explicit dates required; no date inferred from a merge |
| Trust refresh and revocation responsibility | At-most-24-hour trust freshness plus immediate known-revocation handling under the accepted contract |
| Snapshot and crash-residue policy | Explicit permission, private location/access, retention and restricted cleanup |

The earlier suggested 30-day record validity is **not approved by this document**.
Validity duration and 24-hour trust freshness are different rules. An operator pin
identifies selected record bytes; independent verification establishes why the
record is trusted. Neither proves scientific accuracy.

Approve/defer each operation separately: supply/acquisition, private storage,
integrity inspection, loading, temporary payload snapshots and scientific reference
execution. Permission for one operation must not imply the others. Keep actual
paths, custody records and payloads in the agreed restricted channel, not this file,
public issues, Git or CI artifacts. Public discussion may use an opaque record ID.

## 3. Decision R — exact reference matrix and comparisons (#20)

All rows below are **proposals awaiting explicit per-case approval**. Accepted
`time_reference_cases.json` remains unchanged, including its pending R2/R4/R5.
ET means TDB seconds past J2000. No observed Aurora ET is recorded here.

| Case | Proposed rule to review | Still required |
|---|---|---|
| R1 | Retain `2017-07-14T19:46:00Z`, published `553333629.183727`; inclusive absolute residual <= `1e-6 s`, relative zero | Explicit source/context/tolerance approval and actual approved input |
| R2 | Retain current 1999 input until its independent target is supplied, **or** approve a versioned alternative from section 4 | Explicit input choice, independent target/precision and tolerance |
| R3 | Original R1 UTC input and `2017-07-15T01:16:00+05:30`; exact finite float equality on one approved runtime/platform | Approve zero absolute/relative tolerance for this property; not another independent absolute reference |
| R4 | Retain current `.123456` input until independently supported, **or** approve a versioned fractional alternative from section 4 | Explicit input choice, source precision, equivalent-offset counterpart and tolerance |
| R5 | Retain `2016-12-31T23:59:59Z` and `2017-01-01T00:00:00Z`; no numerical TDB expectation supplied | Independent interval/behavior evidence, exact comparison definition and tolerance |
| R6 | Ten fresh isolated sessions per selected R1/R2 input; per-input full max-minus-min spread equals zero on one approved runtime/platform | Approve count, context and equality rule; update linked inputs if R2 changes |
| R7 | Six one-defect-at-a-time controls with the proposed codes/stages below | Approve actual scenario construction, stage, exact errors and actual execution context |

R1's tolerance is motivated by six-decimal printed precision, but the platform
allowance still needs review. A matching displayed string is not a residual test.
Cross-platform results must be retained separately; no cross-platform tolerance or
reproducibility guarantee is approved implicitly. Do not widen a rule after seeing
failure without a new reviewed revision.

For absolute cases compare each required observation with the reviewed target.
For R3 compare outputs of both original offset-aware inputs, not the same normalized
string twice. R6 uses the complete spread, not distance from a middle first sample.
Finite inputs that produce overflow in residual arithmetic are failures.

### Proposed R7 controls — all other preconditions valid

| Scenario | Single injected defect and intended stage | Proposed exact error |
|---|---|---|
| Missing kernel | Approved referenced file absent when secure local identity is inspected | `kernel_missing` |
| Wrong kernel | Supplied bytes differ from the approved digest; reject before native load | `integrity_mismatch` |
| Unapproved kernel | Independent trusted approval configuration absent | `approval_missing` |
| Runtime mismatch | Actual binding/toolkit identity differs from approved context | `runtime_identity_mismatch` |
| Load failure | Identity/security/approval checks pass, but the isolated native load fails | `kernel_load_failed` |
| Invalid datetime | Naive or malformed datetime rejected before scientific work | `invalid_input` |

"Wrong kernel" here specifically means byte-identity mismatch, not an arbitrary
version/format failure. Different injected defects can legitimately fail earlier;
do not call any exception a successful control. Operational scenario construction
needs review before real execution. Cleanup/termination/session-consumption failures
are terminal containment failures, never successful controls. Engineering tests
using scripted exceptions are not proof these operational stages ran.

### R5 remains a real evidence blocker

[IERS Bulletin C 52](https://hpiers.obspm.fr/iers/bul/bulc/bulletinc.52) establishes
the leap event and UTC/TAI step, not a numerical TDB interval. Python datetime
cannot express second 60. Its subtraction is not a scientific oracle. Do not assign
an exact two-second TDB target. Choose a separately supported numerical reference
or independently justified behavior/bound, with explicit review; otherwise defer
R5 and leave Level 3 incomplete. No requirement is removed to permit acceptance.

The [separate R5 analytical-bound proposal](D1_02_R5_ANALYTICAL_BOUND_PROPOSAL.md)
offers a conditional mathematical property derived from primary-source equations.
It is not a published exact interval, executable tolerance or approved reference.
Its model assumptions, actual kernel constants, numerical error budget and evidence
representation require independent review; R5 remains blocked.

## 4. Additional independent-source candidates for R2/R4

Source inspected 2026-11-09:
[NAIF Icy `cspice_et2utc`, Example 1](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/IDL/icy/cspice_et2utc.html),
Icy header version 1.1.2 (24-AUG-2021), vector Calendar output. Unlike the older C
example's nominal-pool illustration discussed in the source investigation, this
example directly identifies `naif0012.tls` for the printed calendar rows.

| Review candidate, **not an accepted fixture** | Published calendar UTC | Published printed ET |
|---|---|---:|
| R2 alternative, first vector row | `1983 APR 13 12:09:14.274000` | `-527644192.54036528` |
| R4 alternative, second vector row | `1983 APR 13 14:55:54.274001` | `-527634192.54036528` |

If these alternatives are selected, the proposed exact ISO inputs are
R2 `1983-04-13T12:09:14.274000Z` and R4
`1983-04-13T14:55:54.274001Z` paired with
`1983-04-13T20:25:54.274001+05:30`. The offset counterpart expresses the same
UTC instant; it supplies no additional independent ET value. These input changes
and their comparison thresholds still require explicit approval.

These are published reverse-conversion pairs, not values generated with Aurora.
Both UTC outputs are rounded to six fractional digits; ET is printed to eight.
They are independent of Aurora but use the CSPICE algorithm family, so they do
not independently establish physical time-scale accuracy. No program was executed
and no LSK was fetched to obtain these citations.

**Decision required:** retain current inputs pending exact independent evidence,
or approve explicitly revised cases using these candidates. A candidate `1e-6 s`
absolute/zero-relative comparison threshold is offered for rounding-bound review,
not frozen: the reviewer must justify inverse UTC rounding, printed ET precision,
time-scale sensitivity and platform arithmetic. Do not infer a validated bound
merely by counting digits. If unsupported, keep the candidate blocked.

Any accepted alternative must receive a new case revision, exact ISO input,
reviewed source/precision and tolerance, renewed case/source/context/tolerance
fingerprints, and updated linked R6 targets. The R4 equivalent-offset counterpart
must be reviewed explicitly. Do not silently rewrite the current catalog or count
one observation twice as two separately executed mandatory cases.

## 5. Accepted software handoff (#34)

`simulator.ephemeris.reference_handoff._exercise_prepared_reference` joins the
accepted preparation and engineering-double layers using copied/revalidated inputs:

```python
_exercise_prepared_reference(
    case: ReferenceCase,
    *, context: ReferenceContextDeclaration,
    source: IndependentReferenceDeclaration | None = None,
    frozen_tolerance: FrozenToleranceDeclaration | None = None,
    negative_rule: EngineeringRule | None = None,
    session_factory: _DoubleFactory,
) -> tuple[RunnerPreparationReport, EngineeringRunReport]
```

It requires complete matching fixture declarations and matching declared LSK
version before the trusted double factory can run. R1–R6 engineering comparison
values/tolerances derive from the bound declarations, not an unrelated caller rule.
R7 requires an explicit bound synthetic negative rule; no default is supplied.
Missing, malformed, drifted or unexpected inputs give sanitized `invalid_input`
before any factory call. Current source independence gaps remain visible even if
an unverified source declaration is supplied.

Before attaching declared context, the handoff independently revalidates the
returned engineering ledger and requires the exact requested rule, standalone
assessment and original timestamp strings, including offsets. A schema-valid
ledger using a different tolerance or equivalent-but-replaced offset is rejected.
Unexpected harness exceptions and broken returned results give sanitized
`worker_protocol_error`; honest engineering failure/cleanup-abort ledgers remain
failures rather than being converted to successful results.

Both returned reports keep scientific `not_executed`/`not_established`; the
preparation report keeps zero actual attempts and all mandatory blockers. The
engineering report may record **fixture** attempts/matches only. The immutable pair
retains the same accepted assessment and declared-context fingerprint in both
reports; this fingerprint does not establish actual runtime provenance. The pair
does not authenticate a supplier or constitute a new approval-record schema.
Report hashes identify normalized metadata, not real files, authority or accuracy.
No public entry imports this helper. It must never be connected to a real kernel
or operational session factory. Trusted Python fixture code is not sandboxed.

The helper performs no filesystem, socket, subprocess or native SPICE operation.
It adds no production backend selection, environment switch or public/API schema.
Existing cleanup, comparison, reuse and error policies come from the accepted
engineering harness. Windows tests run normally; operational Windows use remains
controlled `runtime_unavailable`. Existing worker deadlines are unchanged.

## 6. Separate future integration and execution gates

After exact evidence and permissions are reviewed, prepare a focused operational
file plan, not an automatic modification of this private test seam:

1. Authenticate exact case/source/comparison approval independently; declaration
   names, URLs and hashes alone cannot clear scientific review.
2. Verify actual #19 manifest/kernel/approval bytes, purpose, authority, storage,
   runtime identity, validity, revocation and trust freshness at sensitive stages.
3. Design an explicit operator startup path and separate real-result records.
   Preserve fixed engineering/preparation scopes; no environment/request bypass.
4. Reuse isolated single-use workers, exact inventory, correlation, bounded IPC,
   deadlines, secure snapshots and cleanup-before-success. Keep output provisional
   until containment succeeds; record incomplete runs honestly.
5. Obtain separate authorization for actual loading/snapshots/reference execution.
6. Run approved cases only, retaining original/normalized inputs, observations,
   expected values/properties, residuals, tolerance/rationale, failures/skips,
   command/time/commit and actual runtime/kernel/approval/platform provenance.
   Publish no payloads, private absolute paths, credentials or private records.
7. Submit results for independent review and explicit Level 3/team acceptance.
   Missing evidence is blocked, failed evidence stays failed, and skipped tests
   cannot satisfy the scientific gate. No automatic issue closure or D2 start.

## 7. Approval response requested

Vicky should reference **this document's exact reviewed commit and revision** and
respond to each item separately with approved details, amendment or deferral:

| Decision | Required response |
|---|---|
| K: custody | K-A/K-B/K-C; exact source/version, named custodian/verifier and restricted evidence channel |
| K: permitted operations | Separate allowed/deferred operations, private storage/snapshot/residue policy and validity/revocation owners |
| R1 | Exact source/context and numerical threshold/rationale |
| R2 / R4 | Retain pending or select explicit versioned alternatives; actual independent target, precision and tolerance |
| R3 / R6 | Equality/spread policy, fresh-session count, exact context and platform scope |
| R5 | Independent numerical relationship/bound and tolerance, or continued blocked status |
| R7 | Exact control construction, failure stage and code per row |
| Operational integration | Reviewed startup/result/file scope; no implied actual activation |
| Scientific execution | Separate authorization after approved custody, references and integration exist |
| Acceptance | Separate independent result review and explicit Level 3/team decision after actual execution |

Unanswered items remain blocked. A general acknowledgement or merge of this PR
does not approve all choices. Material case/policy changes require a new reviewed
revision. #19/#20 closure requires the corresponding real evidence/results, not
this package or software test success. D2-01 still needs its scientific/team gate
and #21's later separate documentation reconciliation; D2-04 remains untouched.
