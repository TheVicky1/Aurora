# D1-02 acceptance decision package — proposed revision 3

Status: **PROPOSED; operational use and scientific acceptance remain blocked.**
Prepared against accepted `main` at
`f6e0d513d655b360c01f57f2bbae8a43722a7768`, including merged PRs #31–#38.
Revision 3 adds a formal readiness audit and a pending human decision record. It
does not alter the prior proposed scientific rules or record scientific approval,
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

## 8. Revision 3 readiness audit — pending human acceptance review

This section is an evidence-based readiness record, not a scientific result. It
was prepared against `f6e0d513d655b360c01f57f2bbae8a43722a7768` on 2026-11-09.
That commit merged [PR #38](https://github.com/TheVicky1/Aurora/pull/38), which
enforces the R6 **software-plan** count of ten fresh sessions per input. It does
not provide custody, actual execution, an approved tolerance, independent review,
or D1-02 scientific/team acceptance.

### Evidence classification

| Classification | Meaning in this package |
|---|---|
| Verified implementation | Versioned repository code and tests establish a software behavior. |
| Verified governance | A merged record enforces a blocked/proposed/failed state or preserves a gate. |
| Proposed scientific rule | A source, value, property, tolerance, runtime scope, or procedure awaiting explicit review. |
| Independent scientific validation | Reviewed evidence independent of the implementation under test; none is recorded here. |
| Operational readiness | Authorized, verified private custody/runtime/process evidence; none is recorded here. |
| Scientific/team acceptance | Explicit authorized decision after reviewed real evidence; none is recorded here. |

### Readiness findings

| ID | Requirement | Current status and evidence | Evidence quality | Missing evidence / next action | Accountable role | Blocks D2-01 |
|---|---|---|---|---|---|---|
| A-01 | D1-02 software boundary | Verified software-only. PRs #26/#28–#35 and #37/#38 are merged; production remains unavailable. | Repository code and merged history | None for software-only scope; do not reinterpret it as a real conversion. | Maintainer | Yes, indirectly: it is not scientific acceptance. |
| A-02 | Kernel custody and operation permission | K-C deferred. No real kernel may be acquired, supplied, stored, inspected, snapshotted, loaded, or executed. | Explicit maintainer decision in [#19](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6734254171) | Exact source/version, lawful custody route, distinct custodian/verifier, restricted evidence channel, actual identity, and separate operation permissions. | Maintainer; custodian and verifier are unassigned | Yes |
| A-03 | Real kernel/runtime identity | No actual input, file digest, approval record, verified binding/toolkit context, or runtime execution record is present. | Catalog and decision records retain null/blocked fields | Independently verified actual evidence in the restricted channel, then a reviewed operational integration and separate execution authorization. | Custodian, independent verifier, maintainer | Yes |
| A-04 | R1 source and tolerance | Published NAIF value is recorded as a proposal; approved tolerance and observed result are null. | Documentary source metadata; no approved execution evidence | Independent source/context/printed-precision review; explicit tolerance decision; actual approved execution and review. | Scientific reviewer; maintainer | Yes |
| A-05 | R2 independent absolute reference | Blocked. No approved expected value, precision, or tolerance exists. | Catalog status and [#20](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6734255226) | Select and review a versioned independent reference and comparison rule, or retain blocked. | Scientific reviewer; maintainer | Yes |
| A-06 | R3 equivalence property | Software-only property plan exists; no approved runtime/platform, actual result, or independent execution review exists. | Deterministic metadata and engineering-double tests | Approve exact context/equality policy, execute only under later authorization, and review actual evidence. | Scientific reviewer; maintainer | Yes |
| A-07 | R4 fractional-second oracle | Blocked. Candidate reverse-conversion material is not an approved forward oracle. | Source investigation and catalog status | Independently supported forward reference, reviewed precision/tolerance, approved inputs, execution, and review. | Scientific reviewer; maintainer | Yes |
| A-08 | R5 leap-boundary acceptance | Blocked. The analytical-bound proposal is conditional and is not a numerical TDB oracle. | Explicit documentation and catalog status | Independent numerical relationship or defensible reviewed bound, complete error budget, approved comparison, execution, and review. | Scientific reviewer; maintainer | Yes |
| A-09 | R6 repeatability | Verified engineering governance: exactly ten planned sessions for each of two inputs, hence twenty planned attempts. It is not an accuracy result. | PR #38 code/tests and blocked catalog | Approved platform/context, actual authorized executions, retained spread evidence, and review. | Scientific reviewer; maintainer | Yes |
| A-10 | R7 negative controls | Six software-control scenarios are recorded; scripted-double matches do not prove real operational stages. | Code/tests and proposed scenario records | Approved real scenario construction/context, authorized execution, containment evidence, and review. | Maintainer; scientific reviewer | Yes |
| A-11 | Level 3 / D1-02 team acceptance | Not achieved. Catalog observations/repetitions remain null/zero and mandatory cases remain blocked. | Source fixture, decision package, and Issue #20 disposition | Explicit independent review of actual authorized evidence and a separate recorded team decision. | Maintainer and independent scientific reviewer | Yes |
| A-12 | D2-01 documentation reconciliation | Not started by design. It is required only after A-11. | [Issue #21 decision](https://github.com/TheVicky1/Aurora/issues/21#issuecomment-6719735638) and milestone register | After A-11, create a separate documentation-only PR that separates analytical ENU, SPICE realization, and raster conversion. | Maintainer/delegated documentation owner | Yes |

### Executive decision summary

The repository has a fail-closed D1-02 software boundary, proposed custody and
reference evidence structures, a dormant non-production backend, blocked runner
preparation, and engineering-double tests. PR #37 adds custody-governance models;
PR #38 makes the R6 ten-session-per-input rule machine-enforced. These outcomes
are engineering and governance evidence only.

They do not establish any real kernel custody, trusted approval, actual native
load, UTC-to-ET observation, approved reference tolerance, independent scientific
review, or Level 3/team acceptance. A code review, CI run, repository merge, or
LLM-assisted research is not an independent scientific certification.

**Decision required before D2-01:** the authorized maintainer and an appropriate
independent scientific reviewer must decide the outstanding custody, R1–R7,
execution, evidence-review, and final team-acceptance items below. Until then,
D2-01 remains blocked and no documentation may describe the gate as satisfied.

### R1–R7 human acceptance matrix

| Case | Purpose and existing implementation | Available evidence / test result | Independent-review status | Scientific limitation | Pending decision and follow-up |
|---|---|---|---|---|---|
| R1 | Published absolute-regression candidate. The catalog records `2017-07-14T19:46:00Z`, `553333629.183727`, and a proposed `1e-6 s` absolute tolerance. | Documentary NAIF citation and software validation of proposal metadata; no observation. | Pending | Published CSPICE output is not independent physical-time truth; displayed precision alone does not approve a platform allowance. | Approve/amend source/context/precision/tolerance only with rationale; then authorize and review actual execution. |
| R2 | Pre-J2000 independent absolute-reference slot. | No approved expected value, source precision, or tolerance. | Pending / blocked | An implementation-derived or rounded reverse-conversion value is not an acceptable oracle. | Supply or approve a versioned independent target and rule, or explicitly retain blocked. |
| R3 | Same-instant `Z`/`+05:30` metamorphic equivalence. | Software-only planning and double checks; no real run. | Pending for runtime/platform scope | Equality checks consistency, not physical accuracy or a second independent reference. | Approve exact inputs/context/equality policy; later execute and review under separate authorization. |
| R4 | Fractional-second forward-reference slot. | No approved forward UTC-to-ET oracle. | Pending / blocked | A rounded reverse conversion must not be relabeled as an exact forward oracle. | Supply/approve independent forward evidence, precision and tolerance, or retain blocked. |
| R5 | Leap-boundary behavior. | Documentary leap-event material and conditional analytical proposal; no numerical TDB target. | Pending / blocked | UTC/TAI event evidence and Python datetime arithmetic are not a TDB acceptance interval. | Approve an independently justified relationship/error budget or retain blocked. |
| R6 | Repeatability for two selected inputs. | R6 accepts only 10 planned fresh sessions per input / 20 planned attempts total; no actual attempts. | Pending for actual context and review | Repeatability is engineering behavior, not accuracy or independent truth. | Approve input revisions/context/spread rule; later retain actual per-input runs and review. |
| R7 | Six one-defect controls: missing kernel, integrity mismatch, missing approval, runtime mismatch, native load failure, invalid datetime. | Software error/control plans and doubles only; no real operational stage run. | Pending | A scripted exception is not evidence that an actual secure/native stage behaved correctly. | Approve scenario construction/error-stage mapping and review actual contained results. |

### Role and accountability matrix

Only verified identities are named. A code reviewer is not thereby an independent
scientific reviewer.

| Role | Verified identity | Required accountability | Current assignment |
|---|---|---|---|
| Maintainer authority | `TheVicky1` | Approves/defer custody, operational permissions, reviewed scientific rules, and final team acceptance. | Assigned |
| Kernel custodian | None recorded | Supplies or documents the lawful exact input through the restricted channel. | **Unassigned** |
| Independent verifier | None recorded | Independently verifies source, custody, actual identity, and approval evidence; must differ from custodian. | **Unassigned** |
| Independent scientific reviewer | None recorded | Reviews R1–R7 sources, precision, tolerances/properties, results, limitations, and Level 3 evidence. | **Unassigned** |

### Pending human decision record

This template is intentionally incomplete. It becomes an acceptance record only
when the designated humans provide each required field, identify the exact reviewed
revision/commit, and sign an explicit approval or rejection in the approved review
channel. Blank, missing, or general acknowledgements mean **pending**.

| Field | Required decision/evidence | Current value |
|---|---|---|
| Decision ID and date | Unique reviewed decision identifier and UTC date | **PENDING** |
| Reviewed repository revision | Exact commit and package revision | **PENDING** |
| Custody disposition | K-A, K-B, or continued K-C, with exact scope | **PENDING; K-C remains active** |
| Custodian and verifier | Named distinct people and restricted evidence references | **PENDING / unassigned** |
| Operation permissions | Explicitly approve/defer acquisition, storage, inspection, loading, snapshots, and execution separately | **PENDING; all real operations deferred** |
| Runtime and approval context | Verified actual manifest/kernel/approval/runtime/platform identities and validity/revocation evidence | **PENDING** |
| R1 decision | Approved/amended/deferred source, expected value, precision, and tolerance/rationale | **PENDING** |
| R2 decision | Approved case/value/precision/tolerance or explicit continued block | **PENDING** |
| R3 decision | Approved inputs, equality rule, runtime/platform scope | **PENDING** |
| R4 decision | Approved forward oracle, precision, tolerance, and offset counterpart | **PENDING** |
| R5 decision | Approved independent relationship/bound, error budget, comparison rule, tolerance | **PENDING** |
| R6 decision | Approved inputs, ten-session-per-input policy, context, and zero-spread rule | **PENDING** |
| R7 decision | Approved six scenarios, exact stages/codes, and containment criteria | **PENDING** |
| Execution authorization | Separate authorization for the exact approved cases/context | **PENDING** |
| Execution evidence | Actual observations, residuals/properties, failures/skips, cleanup outcome, and non-sensitive provenance | **PENDING** |
| Independent review | Reviewer identity, review reference, findings, and disposition | **PENDING** |
| Scientific/team decision | Explicit approve/reject/defer statement and limitations | **PENDING** |
| D2-01 consequence | Permission only after the preceding scientific/team decision; reconciliation remains separate | **PENDING** |

## 9. Downstream documentation boundary

No D2-01 documentation reconciliation is made by this revision. After, and only
after, the pending scientific/team decision is explicitly approved and verified,
the reconciliation must be a separate documentation-only review that preserves
three distinct layers:

1. **Analytical spherical ENU geometry:** a future deterministic mathematical
   model using declared radius, planetocentric latitude, positive-east longitude,
   north-clockwise azimuth, and the supplied-longitude-meridian convention at an
   exact pole. It is not a physically unique pole heading or a realized frame.
2. **SPICE-backed `MOON_ME` realization:** future historical-kernel verification,
   custody, runtime authorization, UTC-to-ET operation, and physical frame work.
   These remain separately governed by #19/#20.
3. **Raster/pixel-coordinate conversion:** future CRS, pixel registration,
   pixel-to-coordinate, raster-to-`MOON_ME`, DEM, and real-data validation work.
   Analytical ENU does not authorize it.

That later review must retain historical blocked states, name the actual decision
and reviewers, and make no lunar-frame accuracy, raster accuracy, landing
feasibility, or scientific-acceptance claim beyond the approved evidence.

## 10. Proposed Decisions and Two-Person Governance Model — Pending Review

**Status: proposal only.** This section evaluates a proposed decision set and a
two-person working model against the boundaries above. It does not assign a
custodian, certify a reviewer, authorize an operation, approve an R-case, or
replace the pending human decision record in section 8. A future human decision
must identify the reviewed commit and this package revision, record conflicts,
and retain the underlying non-public evidence outside this repository.

### Proposal A assessment

| Finding | Proposal | Assessment | Technical and governance reasoning | Missing evidence / required change | Human approval required |
|---|---|---|---|---|---|
| P-A1 | A1: defer overall scientific acceptance | **ACCEPT** | The stated reasons match the authoritative record: no authorized operational execution, independent validation, or Level 3/team decision exists. Deferral prevents software governance from being relabeled as scientific correctness. | Before any later acceptance: authorized custody and operations, verified runtime/input identity, reviewed actual R1–R7 evidence, independent scientific review, and an explicit team decision with limitations. | Yes; a later Level 3/team decision is mandatory. |
| P-A2 | A2: retain K-C deferred | **ACCEPT WITH CONDITIONS** | Retaining K-C is the only currently safe custody disposition. It keeps every real-kernel operation unavailable. | A later K-A/K-B decision must separately record lawful source/version, licensing/redistribution and data-handling constraints, custodian, distinct verifier, restricted evidence channel, integrity identity, retention/residue policy, revocation/expiry handling, and each permitted operation. | Yes; maintainer authority must explicitly authorize each operation. |
| P-A3 | A3: proposed role assignments | **ACCEPT WITH CONDITIONS** | Naming Vicky Patel as maintainer authority and Harshita as a contributor/reviewer is suitable for engineering accountability. Neither title demonstrates custody-verification competence or scientific qualification. A custodian may never verify their own custody. | Record the exact custodian, evidence-verifier conflict assessment, qualifications relevant to the evidence, and independent scientific-review qualification before their role is used. | Yes; role assignments and conflict review must be recorded. |
| P-A4 | A4: R1–R7 proposed dispositions | **ACCEPT WITH CONDITIONS** | Each disposition correctly confines approval to software design/governance rather than actual scientific behavior. R1, R3, R6, and R7 are not scientific acceptance merely because their designs are reviewed. | Apply the per-case requirements in the R1–R7 table below. No source, value, tolerance, property, or result changes through this proposal. | Yes; every case needs the specified later decision. |
| P-A5 | A5: retain conditional Option A for D2-01 | **ACCEPT** | It matches Issue #21's scoped-separation decision and preserves the distinction between analytical ENU, SPICE realization, and raster conversion. | Keep D2-01 code and documentation reconciliation blocked until the section 8 decision record is completed and accepted; then use a separate documentation-only review. | Yes; the later D1-02 team decision is a prerequisite. |

### R1–R7 proposal assessment

| Finding | Case and proposed decision | Assessment | Engineering-level disposition | Independent scientific review | Evidence required for the next level |
|---|---|---|---|---|---|
| P-R1 | R1: keep proposed pending source/tolerance review | **ACCEPT** | The catalog entry and comparison harness may remain as proposed engineering metadata; they are not an accepted numerical test. | Required before approving the source, printed precision, tolerance, or observed result. | Versioned source/context review, a defensible tolerance rationale, authorized execution, preserved observation/residual, and independent result review. |
| P-R2 | R2: remain blocked | **ACCEPT** | No engineering-level numerical acceptance is possible without an independent absolute oracle. | Required for any target, precision, tolerance, or release from blocked state. | A versioned independent reference, review of its provenance/precision, approved comparison rule, authorized execution, and result review. |
| P-R3 | R3: accept software design only | **ACCEPT WITH CONDITIONS** | The same-instant metamorphic design may be accepted as an engineering property only if it remains explicitly non-scientific and context-bound. | Required before asserting real runtime equivalence. | Approved inputs, runtime/platform identity, equality semantics, authorized observation, and review; equality alone cannot validate physical accuracy. |
| P-R4 | R4: remain blocked | **ACCEPT** | A reverse conversion or rounded value is not an approved forward UTC-to-ET oracle without independent review and approval. | Required for any forward target, precision, tolerance, or release from blocked state. | Independently supported forward reference, fractional-second precision analysis, explicit offset counterpart, authorized execution, and result review. |
| P-R5 | R5: remain blocked | **ACCEPT** | Leap-event documentation and ordinary datetime arithmetic do not establish an ET acceptance interval. | Required for any numerical relationship, bound, or release from blocked state. | Independently justified TDB relationship or error budget, exact comparison rule/tolerance, authorized execution, and review. |
| P-R6 | R6: accept governance rule only | **ACCEPT** | PR #38 can be accepted as enforcement of the ten-session-per-input plan. Repeatability remains neither accuracy nor independent truth. | Required before interpreting an actual spread as operational or scientific evidence. | Approved inputs and context, twenty retained authorized attempts, per-input spread evidence, environment identity, and independent review. |
| P-R7 | R7: accept control design only | **ACCEPT WITH CONDITIONS** | The six one-defect scenarios are useful engineering negative controls, but doubles do not demonstrate native or secure operational stages. | Required before any statement about actual operational failure handling. | Approved real scenario construction, explicit expected stage/code, contained authorized execution, cleanup evidence, and independent review. |

### Recommended two-person arrangement

The two-person team can operate a strong engineering review process, but must not
use that process to manufacture independence that does not exist.

| Responsibility | Recommended arrangement | Boundary |
|---|---|---|
| Maintainer authority | Vicky Patel, subject to the repository's existing controls. | Maintainer authority can approve engineering process decisions but does not create scientific evidence or reviewer qualifications. |
| Ordinary engineering PR review | Vicky reviews Harshita-authored PRs; Harshita reviews Vicky-authored PRs. Author approval is never counted. | Required checks pass, reviewer inspects the actual diff/tests/docs/scope, and the review is recorded before merge. |
| Kernel custody | Prefer a separately assigned custodian. If one team member is later assigned, the other must not source, acquire, alter, or control the custody evidence being verified. | The custodian cannot verify their own custody; K-C remains active until a separately recorded K-A/K-B decision. |
| Custody evidence verification | The non-custodian may perform a separation-of-duties verification only after a documented competence and conflict review. | This is evidence verification, not independent scientific validation; sensitive records remain out of Git. |
| Scientific review and Level 3 acceptance | Assign a suitably qualified, independent subject-matter reviewer outside the author/custodian chain where practicable. | Neither Vicky nor Harshita is scientifically qualified merely by being a maintainer, contributor, or reciprocal reviewer. If qualification/independence is unavailable, the affected scientific decision remains deferred. |

### Recorded two-person engineering agreement

**Status: AGREED for engineering PR review only, on 2026-11-09.** Vicky Patel
and Harshita are the two primary engineering contributors and have explicitly
agreed to the following reciprocal-review model:

| Agreement item | Recorded agreement | Explicit non-effect |
|---|---|---|
| Vicky-authored PRs | Harshita reviews the PR before merge. | Review is engineering review; it does not certify custody, scientific evidence, or a D1-02 acceptance result. |
| Harshita-authored PRs | Vicky Patel reviews the PR before merge. | Review is engineering review; it does not certify custody, scientific evidence, or a D1-02 acceptance result. |
| Self-approval | The author cannot provide the required approval for their own PR. | A merge, acknowledgement, or author approval cannot substitute for the other contributor's recorded review. |
| Review standard | Applicable automated checks must pass and the non-author reviewer must inspect the actual diff, relevant tests, documentation, scope, and CI results. | Passing checks or a review alone cannot establish a scientific result, operational readiness, or independent validation. |
| Separation of roles | Engineering review remains distinct from custody verification, independent scientific validation, and formal maintainer/team acceptance. | This agreement assigns neither kernel custody nor scientific-review authority. |

This agreement leaves K-C deferred; keeps every real-kernel operation
unauthorized; leaves R1–R7 scientific acceptance pending their respective
evidence and review; defers D1-02 Level-3 scientific acceptance; and does not
authorize D2-01 implementation or documentation reconciliation.

### Reciprocal-review safeguards

The following controls are recommended for every future contribution; they do not
change repository settings or branch protection by themselves.

1. **No self-approval or self-merge evidence:** the author cannot supply the
   required independent review. A maintainer performing the merge must preserve
   the other person's recorded approval and required automated checks.
2. **Review the artifact, not the intent:** reviewers inspect the exact merge-base
   diff, tests, documentation, generated/lock-file impact, scope, and CI results.
   A conversational acknowledgement is not an approval.
3. **Declare conflicts before review:** authorship, custody participation,
   financial/personal interest, unavailable access to evidence, or lack of subject
   knowledge disqualifies a person from the affected verification or scientific
   decision. Record the recusal and select another reviewer or defer the decision.
4. **Freeze scientific decision inputs:** any proposed change to an R-case source,
   expected value, tolerance, property, runtime context, acceptance criterion, or
   frozen contract requires a new versioned decision record, rationale, targeted
   review, and—where scientific—qualified independent review. It may not be
   smuggled through a routine engineering PR.
5. **Separate custody from public source control:** record only opaque references
   and non-sensitive summaries in Git. Keep kernel bytes, private locations,
   credentials, approvals, and custody artifacts in the approved restricted
   channel; do not encode them in issues, PRs, test fixtures, or CI logs.
6. **Use explicit operation permits:** acquisition, storage, inspection, hashing,
   snapshotting, loading, execution, cleanup, and retention each require a
   recorded scope and remain denied when missing, expired, revoked, or ambiguous.
7. **Fail closed when the reviewer is unavailable:** do not bypass required review
   for schedule pressure. Defer the change, use a suitably qualified alternate,
   or limit work to a reversible draft branch; an emergency process cannot grant
   scientific acceptance or waive required branch protections.
8. **Preserve an auditable decision trail:** every material decision records a
   decision ID/date, exact commit/package revision, role identities, conflict
   status, evidence references, limitations, approval/defer/reject outcome, and
   next review trigger. Missing fields mean the decision is pending.

### Adversarial findings and documentation-level corrections

| Finding | Risk tested | Result and correction in this package |
|---|---|---|
| P-G1 | Reciprocal engineering review treated as scientific certification | Addressed at documentation level: the role table and safeguards require engineering review, custody verification, scientific review, and team acceptance to remain distinct. |
| P-G2 | Custodian verifies their own evidence | Addressed at documentation level: the proposed arrangement requires a different verifier and conflict review; self-verification is disallowed. |
| P-G3 | Unqualified reviewer approves scientific values/tolerances | Addressed at documentation level: scientific-input changes require qualified independent review and a new decision record. |
| P-G4 | Software-only passes or a documentation edit unblocks D2-01 | Addressed at documentation level: A1, A4, A5, and the safeguards retain evidence and explicit-team-decision prerequisites. |
| P-G5 | A single approval substitutes for missing evidence | Addressed at documentation level: each case requires actual authorized evidence and independent review; a role assignment or PR approval alone has no acceptance effect. |
| P-G6 | Emergency pressure bypasses governance | Addressed at documentation level: the unavailable-reviewer rule permits only deferral, an alternate reviewer, or reversible draft work—not a waiver. |

### Human decision fields for this proposal

Except for the two-person engineering review process agreed below, all fields
are intentionally pending. A reviewer may approve, amend, or defer the
proposal, but no selection becomes effective without an explicit, separately
recorded human decision.

| Field | Required human entry | Current value |
|---|---|---|
| Proposal review ID/date | Identifier, UTC date, reviewer identity, and reviewed commit/revision | **PENDING** |
| A1 overall disposition | Confirm defer, or amend with rationale | **PENDING; defer proposed** |
| A2 custody disposition | Confirm K-C or explicitly define a later K-A/K-B decision process | **PENDING; K-C proposed** |
| Custodian | Named person, scope, competence/authority, and restricted evidence reference | **PENDING / unassigned** |
| Custody verifier | Named distinct person, conflict/competence assessment, and evidence scope | **PENDING / unassigned** |
| Scientific reviewer | Named qualified independent reviewer and basis for qualification/independence | **PENDING / unassigned** |
| R1–R7 dispositions | Per-case approve-as-engineering-only, amend, or defer; no scientific result implied | **PENDING** |
| Two-person engineering process | Confirm reciprocal review/recusal/audit requirements | **AGREED on 2026-11-09 for engineering PR review only; see recorded agreement above** |
| D2-01 consequence | Reaffirm blocked status until actual D1-02 acceptance and later reconciliation | **PENDING; remains blocked** |
