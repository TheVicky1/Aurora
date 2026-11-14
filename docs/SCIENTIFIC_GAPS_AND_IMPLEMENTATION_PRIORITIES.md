# Aurora scientific gaps and implementation priorities

**Review date:** 2026-11-08 (Asia/Kolkata)

**Status:** Proposed for team review; not an approved roadmap or implementation authorization.

**Repository:** [TheVicky1/Aurora](https://github.com/TheVicky1/Aurora)

## Purpose and evidence boundary

This document compares the proposed *Final Feature Enhancement & Technical
Robustness Specification*, version 1.0, with Aurora's actual implementation. It
records missing capabilities, work already underway, scientific qualifications,
and a recommended development sequence. The proposal supplied in conversation is
not itself a repository decision record.

The review covers:

- Merged `main` at `d0a277093c66804fc9324f57f97a0e13033d42e1`.
- Open [PR #13](https://github.com/TheVicky1/Aurora/pull/13), terrain-horizon work
  by `TheVicky1`, refreshed through `3f4c747448808cd1ba6766f718c344256677b3c5`.
- Existing scientific specifications, architecture, data-governance documents,
  backend contracts, validation implementation, tests, and contribution rules.

These are pinned observations, not a continuously updated status dashboard.
Recheck `main`, active PRs, assignments, and relevant decisions before starting
implementation. Code inspection and reported CI results do not establish physical
validation. No local test execution is claimed by this review.

Accepted repository decisions remain authoritative. Preserve Next.js/FastAPI,
canonical Pydantic contracts, existing identifiers, the logo assets, and the
manifest-based data boundary. Do not create duplicate engines or bypass current
data-acquisition gates. Ownership recommendations below are unassigned.

## Current implementation baseline

Merged code provides request validation, health/capability endpoints, and a
simulation endpoint that deliberately returns HTTP 503 `capability_unavailable`.
It also provides local terrain manifests, raster inspection, integrity checks,
structural compatibility checks, an in-memory registry, and JSON validation
reports. These are foundations, not environmental simulation results.

The frontend and shared-contract package contain placeholder READMEs. SPICE,
physical visibility, temporal analysis, mission evaluation, and a functioning UI
are not implemented on the reviewed `main`.

PR #13 adds a synthetic/provider-driven spherical horizon engine with direction,
distance, discrete support, provenance, and strict serialization checks. It does
not implement real raster traversal, projected-raster conversion, SPICE, physical
lunar validation, or visibility calculations. Build on its accepted interfaces
after review rather than writing a parallel horizon engine.

The refreshed PR fixes the previously observed expected-grid allocation issue
and replaces the small-angle separation formula with a more stable formulation.
Those specific observations must not be carried forward as unresolved defects.
General workload limits are still needed before public API integration.

Primary evidence:
[contracts](../services/simulator/src/simulator/contracts.py),
[API](../services/simulator/src/simulator/api/main.py),
[terrain validation](../services/simulator/src/simulator/data_validation/),
[tests](../services/simulator/tests/),
[decision log](DECISION_LOG.md), and [task breakdown](TASK_BREAKDOWN.md).

## Proposal coverage and disposition

“Planned” means documented without the corresponding completed implementation.
“In progress” refers to PR code, not merged or scientifically accepted behavior.

| Proposal | Current state | Recommended disposition |
|---|---|---|
| P0.1 Coordinates/time | Basic bounds and aware-timestamp validation; transformations and UTC-to-ET missing | Essential foundation; resolve height/frame semantics first |
| P0.2 SPICE geometry | Planned; no runtime or verified manifest | Implement pinned inputs, coverage checks, adapters, and references |
| P0.3 Terrain/horizon | Structural validation merged; synthetic horizon in PR #13 | Reuse PR; add approved providers, real-data interpretation, and convergence |
| P0.4 Finite-disc visibility | Specified; unimplemented | Implement analytic cases, then justified skyline treatment |
| P0.5 Adaptive temporal events | Aggregation planned; discovery/refinement safeguards more explicit in proposal | High-value addition; separate discovery from root precision |
| P0.6 Windows/environmental metrics | Broadly planned; interval semantics and calculations missing | Essential reusable module, initially using synthetic inputs |
| P0.7 Templates/custom requirements | Four existing mission IDs; configurable evaluation missing | Implement requirements first; review profile compatibility |
| P0.8 Three-state constraints | Hard constraints planned; explicit aggregation missing | Adopt satisfied/violated/unknown records and aggregate semantics |
| P0.9 Preference scoring | Planned; normalization and weights unapproved | Defer until reliable metrics and constraints exist |
| P0.10 Explanations | Intended; no implementation | Build deterministic explanations from evaluation records |
| P0.11 Lunar map | Frontend absent | Start with supported sites, coordinates, and coverage |
| P0.12 Horizon visualization | Planned; absent | High-value view consuming the accepted horizon contract |
| P0.13 Timeline | Planned; absent | Essential; show unknown intervals and estimated boundaries |
| P0.14 Comparison | Site comparison planned; reuse rules are more explicit in proposal | Support bounded user-selected sites/dates and identical requirements |
| P0.15 Scientific status UI | Internal coverage states only | Define result semantics early and expose them in the UI |
| R1 Verification | Structural tests exist; physical references mostly absent | Required alongside every scientific increment |
| R2 Convergence | Documented; systematic studies missing | Required; distinguish physical sensitivity from convergence |
| R3 Missing data/uncertainty | Strong documentation; partial structural handling | Propagate through geometry, intervals, constraints, and UI |
| R4 Provenance | Manifest/report foundations exist | Extend into complete scientific result provenance |
| R5 Capability boundaries | Accepted principle; API fails closed | Preserve in every result and user-facing explanation |
| P1.1 Ranking robustness | No ranking/sensitivity engine | Defer ranking; perform numerical studies earlier |
| P1.2 Caching | Absent | Design identities early; add bounded reuse after correctness |
| P1.3 Analysis export | Validation JSON only | Include minimal scientific JSON export in the complete demonstration |

## Essential implementation gaps

### 1. Scientific scenario and result contracts

Separate three logical records within the existing modular application:

1. Scientific scenario: location, observer configuration, interval, visibility
   definitions, and numerical settings.
2. Environmental result: geometry, horizon, intervals, metrics, evidence, and
   limitations.
3. Mission evaluation: configured requirements applied to an environmental result.

The current `SimulationRequest` requires a mission, and `SimulationResult` supports
only blocked output. They cannot yet support mission-optional exploration or
reuse of an environmental result across different preference configurations.

Keep execution status, model-validity checks, data completeness, numerical
limitations, and mission outcomes separate. Avoid a single “validated” or
“success” flag. Scientific measurements should be independent of mission weights,
while still depending explicitly on physical scenario inputs such as instrument
height and evaluation interval.

Acceptance evidence: reviewed Pydantic schemas, client-compatible schema export,
consumer fixtures, and tests for partial/unavailable results. Contract changes
must follow the existing specification and decision-review procedure.

### 2. Time, frames, and observer geometry

Resolve these concrete gaps before real scientific integration:

- The current timestamp validator rejects naive values but does not normalize an
  accepted offset-aware timestamp to UTC.
- `LunarCoordinate.height_m` is nonnegative. Datum-relative elevation may be
  signed; distinguish it from nonnegative instrument height above terrain.
  PR #13 inherits the nonnegative-elevation assumption.
- Define longitude normalization, pole conventions, and a shared local vertical.
- Pin the actual `MOON_ME` realization, reference sphere, and compatible kernels;
  a generic frame label is insufficient provenance.
- Implement kernel identity/checksum/coverage checks, UTC-to-ET conversion,
  topocentric geometry, apparent angular radii, and aberration/light-time policy.

Acceptance evidence: independent axes/pole/wrap/round-trip tests, time reference
cases, matching frame conventions, explicit unavailable behavior, and documented
external geometry comparisons. Reference agreement is not independent physical
validation when underlying ephemerides overlap.

### 3. Production terrain providers and acceptance

Connect existing manifest validation to approved raster interpretation and the
terrain-ray provider boundary. PR #13 owns horizon geometry; the future provider
owns raster traversal, native pixel registration, nodata detection, source
selection, and evidence supplied to the engine.

Missing work includes:

- Compare actual CRS, transform, bounds, resolution, units, and nodata against
  accepted expectations; current checks do not enforce every manifest declaration.
- Verify pixel-center interpretation and projected-to-body-fixed conversion.
- Implement native-resolution multiscale source selection and overlap diagnostics.
- Replace full-array inspection with reviewed windowed processing for large data.
- Quantify sampling, azimuth, range, and source-transition effects.

Registration remains structural, not permission or scientific approval. Preserve
the current acquisition gate and use synthetic providers until accepted inputs
and transforms are available. See [coordinate reference](data/LOLA_COORDINATE_REFERENCE.md),
[multiscale compatibility](data/MULTI_SCALE_DEM_COMPATIBILITY.md), and
[data usage](data/LOLA_DATA_USAGE_AND_ATTRIBUTION.md).

### 4. Visibility, events, and continuous metrics

Implement a common, independently testable temporal core:

- Center, any-disc, full-disc, and configured fractional visibility criteria.
- Explicit skyline interpolation, including azimuth wraparound and missing sectors.
- Event discovery, bracket refinement, unresolved boundaries, and limitations.
- Visible, obstructed, and unknown intervals with deterministic endpoints.
- Mission clipping, intersection, total duration, longest interruptions, and
  simultaneous Sun/Earth visibility.

Use synthetic full/partial/contact cases, short events, tangencies, same-sign
endpoint events, multiple crossings, interval conservation, and convergence tests.
Do not let unknown evidence become clear sky or darkness by default.

### 5. Constraints and deterministic explanations

Each hard requirement should return satisfied, violated, or unknown, with a metric
identifier, value or supported bounds, threshold, units, evidence, and reason.

- Any supported violation makes the aggregate violated.
- Otherwise, any unknown makes it undetermined.
- All applicable requirements satisfied makes it satisfied.
- An empty set is explicitly “no constraints evaluated,” not demonstrated feasibility.

Render explanations from these records. Scores cannot override violations or
hide missing evidence. No separate service or generative model is needed.

### 6. Bounded application and reproducible output

Build supported-site selection, horizon visualization, UTC timelines, comparison,
and scientific-status views against agreed contracts. Clearly label synthetic
fixtures. Preserve scenario inputs when changing comparison dates or profiles.

Include a minimal JSON export with inputs, source/kernel hashes, frames, height
definitions, algorithm/code versions, numerical settings, intervals, metrics,
constraints, and limitations. CSV and polished reports can follow.

## Scientific qualifications to add to the proposal

### Validation belongs in every phase

Analytical/reference cases, missing-data tests, units, and numerical limits must
accompany each scientific implementation. A late phase should perform end-to-end
validation, not introduce scientific checks for the first time.

### Convergence is distinct from physical sensitivity

Changing radial/azimuth sampling or temporal refinement tests discretization.
Changing observer height changes the physical scenario. Alternate terrain/error
models test source/model sensitivity. Record these studies separately; numerical
stability does not establish physical accuracy.

### Missing-time denominators and bounds must be explicit

For a ten-hour interval with six hours established visible, two obstructed, and
two unknown, visibility over the whole interval is bounded between 60% and 80%,
assuming classified durations are otherwise established. “75% of evaluated time”
uses a different denominator and must be labeled accordingly.

Where justified, propagate bounds into requirements: a proven minimum darkness
already exceeding a limit establishes violation; a range crossing the threshold
remains unknown. Do not discard unknown time or manufacture unsupported bounds.

### Root precision is not event completeness

A tightly refined bracket does not establish that all events were discovered.
Report search assumptions/resolution, discovered brackets, boundary precision,
and unresolved intervals separately. Sign changes alone cannot guarantee detection
of short events or tangencies. Temporal refinement also cannot repair an
inadequately resolved terrain skyline.

### Sample completeness is not physical skyline completeness

Preserve PR #13's contract: `COMPLETE` verifies declared discrete support, not every
terrain feature between samples. Source coverage, sample-grid completeness,
numerical convergence, and scientific validation are distinct claims.

Its first-order angle uncertainty concerns the selected controlling sample with
other geometry fixed. It is not a full uncertainty distribution for the skyline
maximum, where another sample may become controlling as elevations vary.

### Visibility definitions need explicit geometry

Specify center/any/full/fraction thresholds, contact equality, numerical tolerance,
ideal tangent versus smooth-body horizon interpretation, and interpolation across
north. Unknown sectors must be considered across the apparent disc, not only at
its center. A constant-horizon circular-segment model needs a declared applicability
limit before use against a varying skyline.

### Useful uncertainty precedes ensembles

Expose available, unavailable, and excluded uncertainty terms from the first
result. Keep physical/source uncertainty separate from numerical error. Formal
ensemble intervals need a justified spatial-error and sampling model; do not
replace correlated source errors with unjustified independent pixel noise.

## Additional engineering safeguards

| Safeguard | Required behavior / evidence |
|---|---|
| Workload budgets | Bound sites, interval, evaluations, azimuths, radial samples, memory, and runtime jointly; reject unsupported workloads explicitly |
| SPICE state ownership | Prevent concurrent requests from altering shared kernel state and contaminating results; define loading and isolation policy |
| Schema compatibility | Generate client contracts from canonical models and test consumers for drift |
| Independent test formulations | Add a Cartesian/vector horizon reference so test oracles do not merely repeat production equations |
| Metamorphic tests | Check justified relationships such as fixed-terrain horizon response to observer height, candidate-set invariance, and interval-duration conservation |
| Reproducible benchmark | Establish one approved end-to-end scenario with pinned inputs, conventions, reference comparisons, and justified tolerances |
| Dynamic capabilities | Resolve availability for the requested location, date, sources, and operation rather than relying on hardcoded global flags |
| Complete cache identities | Include source hashes, kernels, frame/height conventions, algorithm versions, visibility definitions, interval, and numerical settings as applicable |

These safeguards do not imply that a database, distributed cache, or worker system
is required. Introduce infrastructure only when measured workloads justify it.

## Scope adjustments and deferred work

- **Preference scores:** implement after reliable metrics and constraints. Use
  candidate-independent, documented mappings and reviewed weights. Initially
  withhold aggregates when configured criteria lack evidence; avoid misleading
  partial-score comparability. Never label a score mission-success probability.
- **Mission templates:** preserve existing `solar_rover`, `short_lander`,
  `polar_lander`, and `science_resource` identifiers until compatibility is reviewed.
  Begin with one supported configurable template rather than four shallow ones.
- **PSR explorer:** defer as a featured workflow until authoritative target context
  exists. Darkness in one mission interval does not establish permanent shadow;
  target coordinates do not establish reachability.
- **Candidate discovery:** user-selected bounded comparisons are recommended for
  the first release. This narrows the existing candidate-generation direction and
  requires team review, not silent roadmap replacement.
- **Global coverage:** valid global coordinates do not establish global terrain
  support. A geometry-only mode requires explicit contracts and review of the
  current fail-closed boundary; never silently substitute it for terrain analysis.
- **Caching:** design identities early; implement bounded local reuse after a
  correctness baseline. Ranking sensitivity follows a validated ranking model.
- **Remain deferred:** exhaustive optimization, certified hazards, full power or
  thermal models, RF link budgets, rover routing, advanced 3D, and unsupported
  AI-generated suitability claims.

## Recommended sequence and collaboration

| Stage | Deliverable | Acceptance evidence |
|---|---|---|
| 1 | Shared scientific/result contracts and metric semantics | Reviewed schemas, status/height/interval definitions, consumer fixtures |
| 2 | Time/frame/kernel foundation and reviewed horizon reuse | Analytical and configured reference cases; unavailable paths preserved |
| 3 | Disc, temporal, interval, and metric components | Contacts, unknowns, short events, conservation, and convergence |
| 4 | One approved real-data scientific scenario | Accepted providers/transforms, complete provenance, reproducible benchmark |
| 5 | Requirements and deterministic explanations | Evidence-linked outcomes, threshold/boundary/unknown tests |
| 6 | Supported-site UI and comparisons | Horizon/timeline/status views and end-to-end partial/unavailable behavior |
| 7 | Selective extensions | JSON export by the complete demo; measured caching, extra profiles, then optional scoring |

Validation accompanies every stage. Synthetic frontend work can run in parallel
after interfaces are agreed, but PR #13's handoff proposes a strict D2 sequence and
a D3 planning gate. Coordinate any change to that sequence with the team.

The recommended initial contribution is interval algebra and continuous-window
metrics, followed separately by adaptive event detection. This overlaps planned
D2-03 work; confirm ownership before implementation. Coordinate terrain work with
PR #13. Do not infer that an absent issue or assignee means work is unowned.

Implementation PRs should remain small, preserve existing boundaries, include
relevant tests and evidence, and follow the [development guide](DEVELOPMENT_GUIDE.md).
This document creates no assignment, authorizes no data acquisition, and does not
supersede the [decision log](DECISION_LOG.md).

## References and interpretation limits

- [Scientific specification](SCIENTIFIC_SPECIFICATION.md)
- [Mathematical methodology](MATHEMATICAL_METHODOLOGY.md)
- [Coordinate/time conventions](COORDINATE_AND_TIME_CONVENTIONS.md)
- [Uncertainty methodology](UNCERTAINTY_METHODOLOGY.md)
- [Mission profiles](MISSION_PROFILES.md)
- [Validation plan](VALIDATION_PLAN.md)
- [NAIF lunar-frame documentation](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/fk/satellites/aareadme.txt)
- [NAIF Geometry Finder documentation](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/req/gf.html)
- [NASA PGDA Site01 products](https://pgda.gsfc.nasa.gov/products/78)

The official sources support frame compatibility, event-search limitations, and
terrain interpolation/uncertainty considerations. They do not validate Aurora's
implementation. Product-specific acquisition/redistribution clarification, actual
team assignments, final numerical tolerances, and approved mission thresholds
remain unresolved in the reviewed evidence.

## Owner-authorized correctness hardening — 2026-11-13 implementation record

This entry records engineering work authorized after the review above; it does
not approve the proposed research roadmap or close scientific acceptance gates.

- Baseline: fetched `origin/main` `838b82f27ba6b61ff8f07f95b04d36dd9966d516`,
  including merged M5 scenario work. Work is isolated in
  `codex/aurora-correctness-hardening`, worktree
  `/private/tmp/aurora-correctness-hardening`. No commit or publication authorized.
- Explorer Phase 2 checkpoint remains `e64cb748998a3c2b9c77e36edc82ae385d5bc8f8`
  on `codex/explorer-redesign`, PR #62. It is separate and unmodified. Shared
  business logic exists on main; the responsive Phase 2 shell is absent there.
  Combined UI/M5 integration needs explicitly authorized reconciliation and new
  end-to-end acceptance after both change sets are available together.
- G5 horizon interpolation returns unknown (`None`) unless both angular brackets
  are valid; exact samples use their own validity, including circular wrap.
  Numeric legacy sentinels cannot create illumination claims. Temporal aggregation
  excludes unknown samples from daylight/darkness; transition refinement stops
  when its support is unknown. Synthetic regressions cover these paths.
- M4 validates canonical UTC timestamps, ordered distinct trajectory states,
  frame consistency and matching declared bounds. Only implemented LINEAR
  interpolation is accepted. Requested windows use inclusive boundary samples,
  clipped to actual trajectory coverage in geometry, corridor, visibility,
  communication and operational windows. No positive overlap is a validation
  error. Provenance states the effective interval and retains requested bounds.
- All M4 engines require the existing pinned-kernel TimeConverter to verify
  supplied UTC/ET pairs. No arithmetic UTC/TDB conversion was added to production.
  Missing/inconsistent conversion returns HTTP 503. Legacy mathematical tests use
  a visibly scoped synthetic oracle; they do not establish SPICE correctness.
  Duplicate states that previously manufactured zero-duration coverage are now
  rejected. Unknown constraint observations serialize as null rather than NaN.
- Python M4 models export `packages/shared-contracts/mission-design.schema.json`;
  generated TypeScript and Ajv checks enforce the canonical snake_case contract.
  Synthetic request/response fixtures establish boundary compatibility only.
- M4/M5 benchmark GET requires an exact candidate ID and matching provenance.
  Missing records return 404. Neither POST nor frontend failures substitute a
  successful benchmark. Explorer never manufactures trajectories or scenarios
  from map coordinates. Public POST execution is explicitly unavailable pending
  approved inputs and release enforcement; M4 malformed contracts return 422.
- Explorer benchmark requests have cancellation, generation ownership and a
  semantic identity covering candidate, constraints, category, rover, epoch and
  configuration. Results clear immediately on identity change. Runtime benchmark
  decoding requires semantic equality with the candidate-specific preset; it is
  deliberately not a live-result adapter.
- One evaluated benchmark list feeds search, Guided Mode, Inspector, comparison
  and counts. Hard failures withhold scores. Category selection preserves user
  constraints; applying recommendations is explicit. This remains a client
  preview, not Python G6 qualification. Route records lack explicit candidate
  ownership, so Inspector and Guided Mode show unavailable instead of proximity
  matching or first-route fallback. Future routes require matching stable owner
  and provenance IDs.
- Epoch stepping uses exact elapsed UTC milliseconds. Copy success waits for the
  clipboard promise. Source labels, layers, rover and footprint preferences are
  qualified; none claims a new scientific computation. A dedicated Three.js host
  preserves React control ownership on main without changing scene or camera
  semantics. This overlaps PR #62's ownership repair and needs reconciliation.

Validation is separated by evidence level: Vitest covers contract decoding,
request races, constraints and attribution; Python covers deterministic synthetic
G5/M4 and existing G6/G7/M5 regressions. `scripts/verify_correctness_http.py`
checks real local Next/FastAPI 200 benchmark, 404, 422 and 503 responses without
mocks. No successful live scientific analysis is claimed. Browser smoke tooling
is `apps/web/scripts/verify-correctness-browser.mjs` (requires an externally
available Playwright and Chrome; no new project dependency). Main-based browser
checks establish functional behavior, not Phase 2 visual acceptance. Screenshot
artifacts are local under `/private/tmp/aurora-hardening-screenshots/`.

Remaining prerequisites: approved spacecraft trajectory and verified time runtime;
reference/kernel acceptance; candidate-owned route records; complete approved M5
scenario inputs and combined Explorer/M5 acceptance. G2 data restrictions remain
unchanged. M6 is not implemented by this work: public scientific activation is
still prohibited. No dataset, kernel or derived private result was added. The next
milestone is reviewed integration of the isolated branches and deterministic
acceptance workflows, followed by separately approved real-data/reference work.

### Validation recorded for this worktree

- `pnpm web:lint`, `pnpm web:typecheck`, `pnpm web:build`, and
  `git diff --check`: passed.
- `pnpm web:test`: 41 passed across six files. The 11 hardening tests also passed
  under `TZ=America/New_York` and `TZ=Europe/Berlin` (DST/UTC stepping coverage).
- `services/simulator/.venv/bin/python -m pytest services/simulator/tests -m 'not real_data' --disable-warnings --tb=short`:
  1,586 passed, 24 skipped, five deselected; 1,583 dependency/deprecation warnings.
- Ruff over simulator source/tests/export scripts and the local HTTP script:
  passed. Canonical schema drift and synthetic M4 contract fixtures passed.
- Real local HTTP: nine assertions passed for exact M4/M5 benchmarks, missing
  candidate records, malformed timestamps and explicit 503 unavailability.
  No mock was substituted and no successful live scientific analysis claimed.
- Browser: 36 assertions passed; nine mode/size combinations at 1440×900,
  768×1024 and 390×844 each retained one canvas and showed no document horizontal
  overflow. No uncaught page exceptions; 18 repeated transitions plus the size
  matrix. Search, category/constraint preservation, failed/withheld assessments
  in Inspector/Guided/comparison, route unavailability, epoch stepping, zoom/reset
  and mobile panel/selection retention passed. Network traffic used only explicit
  benchmark GETs. This does not revalidate PR #62's shell, modal accessibility or
  its prior lifecycle instrumentation. No heap/GPU-driver leak audit performed.
- M4 corridor clipping reuses the existing physical-frame conversion helper
  before geodetic evaluation. No new coordinate transformation mathematics.
  G5 samples outside the effective M4 interval are UNKNOWN; aggregate duration/
  fraction evidence must cover that interval and contain no unknown samples.

All scientific acceptance limitations above remain open despite passing software
checks. M6 enforcement is still absent; gating Explorer's two POST adapters does
not implement a project-wide release policy or secure every generic API proxy.
Do not publicly activate scientific services. All changes remain uncommitted.

## Explorer + correctness integration — 2026-11-14

This owner-authorized integration supersedes only the earlier limitation that
the UI and correctness work had only independent verification. It does not supersede
scientific decisions or grant release/scientific acceptance.

### Baseline and preservation

Remote refs were fetched and unchanged: main `838b82f`, Explorer `e64cb74`.
Their actual common ancestor is `711e0ee`; main subsequently gained M5 and the
contact-form implementation. Integration stays uncommitted on
`codex/aurora-correctness-hardening` in `/private/tmp/aurora-correctness-hardening`.
The original Explorer worktree remains clean and PR #62 remains separate.

All 44 pre-integration hardening files, including 15 new files, were copied with
SHA-256 records to `/private/tmp/aurora-hardening-before-integration/files/`.
That directory also holds `manifest.json`, the binary tracked diff, baseline refs
and per-path integration results. No temporary commit, stash, reset, Git merge,
branch switch or index staging was used. `git merge-file` integrated only the ten
Explorer UI paths relative to `711e0ee`, followed by behavioral conflict repair.

### Integrated behavior and intentional presentation changes

- Approved Explorer page, route-scoped CSS and component CSS are byte-identical
  to PR #62. Header, viewport, charcoal palette, typography, native dialogs,
  responsive panels and HUD placement are preserved. No global or marketing
  styles changed.
- Seven shared components combine approved presentation with hardening handlers.
  Compact viewport controls retain UTC arithmetic; dialog headings keep their
  accessible IDs and truthful preview labels. Shared evaluated candidates feed
  the search, counts, Guided Mode, Inspector and comparison.
- The old Phase 2 object-reference attribution guard was removed. The hardened
  benchmark decoder verifies semantic preset content/provenance, and request
  ownership/cancellation prevents stale rendering. M5 remains present and uses
  its exact-candidate benchmark endpoint. Neither live POST path is enabled.
- Candidate counts now reflect evaluated records; missing route counts display
  accessible `N/A`, rather than a clipped long label or fabricated number.
  Qualification copy lives within the mission panel's scrolling content so its
  fixed navigation hierarchy is preserved. Template application is explicit.
- Unavailable/error cards use the existing Inspector surface and state the
  missing trajectory/scenario prerequisites. Known benchmarks remain qualified;
  the procedural Moon is unchanged. Mobile density remains an interim limitation.
- Three.js has one dedicated host. Cleanup preserves the approved texture,
  renderer/context, canvas, scene-reference and animation/listener disposal,
  including Mesh/Points/Line resources. Geometry, textures, lighting, camera and
  renderer mode semantics were not changed by integration.
- All pre-integration backend/scientific/shared-schema files remain byte-identical
  to their preserved hardening snapshot. M5 contracts/services and the contact
  form remain intact. No data/kernel acquisition or dependency changes occurred.

### Integration evidence

- Web lint/typecheck/production build and whitespace checks passed; Vitest:
  **43 passed in seven files**, including two new rendered integration tests.
  These verify consistent failure/withheld assessment across the three views,
  serialized benchmark rendering, retained M5 and candidate-change unavailability.
- Python full non-real-data suite: **1,586 passed, 24 skipped, five deselected**;
  1,583 existing dependency/deprecation warnings. M5 focused suite: **22 passed**.
  Targeted G5/M4 hardening suite: **49 passed, one skipped**.
  Ruff passed. Shared schema regeneration, generated client contracts and data
  policy checks passed, including new/untracked integration files.
- Both New York and Berlin timezone runs: **13 hardening/integration tests passed
  each**. Chrome also stepped the real epoch controls across New York's fallback
  boundary and verified the UTC elapsed interval stayed six hours.
- Real local Next/FastAPI HTTP: **13 checks passed**. Exact benchmarks returned
  200, missing candidates 404, malformed M4 timestamps 422, and Explorer execution
  remained 503. An existing synthetic M5 fixture validated successfully and its
  local backend report remained UNKNOWN; malformed M5 input returned 422. This
  is real HTTP/contract evidence with synthetic inputs, not scientific acceptance.
- Chrome production-build workflow suite: **253 assertions passed**, no uncaught
  page exceptions. All three modes at 1440×900, 1280×800, 768×1024 and 390×844 had
  one canvas, valid canvas dimensions and no horizontal document overflow.
  Panel state, dialog focus/Escape/overflow, search, category preservation,
  explicit templates, shared suitability, comparison, rover preferences, route
  unavailability, M4/M5 benchmarks and Planner/contact/marketing were exercised.
- Error/stale-response browser cases explicitly inject a 502 and delay an actual
  local benchmark response. They are fault-injection evidence, distinct from the
  normal real HTTP checks. No synthetic scientific result is substituted.
- Separate renderer instrumentation: **41 assertions**, 48 rapid transitions and
  six client-side unmount/remount cycles. Each observed mount disposed all 35
  resources; memory counters, pending frames and resize listeners cleared, canvas
  disconnected, context released, and rendering stopped. Initial test attempts
  timed out waiting for external-font page-load completion; DOM/renderer-ready
  navigation waits fixed the harness. No exhaustive heap/GPU-driver audit claimed.
- Sixteen screenshots and detailed workflow/lifecycle records are local in
  `/private/tmp/aurora-integration-verification/`. Visual comparison with approved
  `/private/tmp/aurora-phase2-final/` screenshots confirmed the retained shell.
  Moon rotation/UTC-clock capture timing is nondeterministic; corrected labels,
  evaluated counts, preview explanations and the retained M5 tab are intentional.

### Review and release boundary

Software integration is ready for code review; it is not scientific acceptance.
Approved frame-consistent trajectories, verified kernel/time execution, real-data
reference acceptance and candidate-owned route records remain prerequisites.
M5 needs approved complete scenarios for operational use. G2 restrictions remain;
M6 project-wide enforcement is not implemented, including the pre-existing generic
API proxy boundary. Public scientific activation remains prohibited.

Recommended publication plan, only after explicit approval: create a consolidated
integration PR from a dedicated `codex/explorer-correctness-integration` branch
against current main, then supersede PR #62 after consolidated review/approval.
Do not merge the overlapping PRs independently without reconciling their shared
components. No commit, push, PR change, merge or deployment was performed here.
