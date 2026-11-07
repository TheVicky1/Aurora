# Sara Day 01 — Post-D1-05 engineering handoff

Welcome. D1-05 is accepted for a **synthetic/provider-driven** terrain-horizon engine only. It is not a real-LOLA terrain result, raster adapter, SPICE solution, illumination model, communications model, or landing recommendation.

Start with [the documentation index](README.md), [D1 milestone register](engineering/D1_MILESTONE_REGISTER.md), [limitations register](LIMITATIONS_AND_ASSUMPTIONS.md), and [task breakdown](TASK_BREAKDOWN.md). D1-05 was accepted and merged through PR #13; inspect the current `main` and your working tree before creating work.

## Team ownership and parallel work

Sara owns the coordinate-to-visibility track: the D1-02 kernel/UTC bridge, D2-01, D2-02, and D2-03. Harshita owns D2-04 terrain-scale statistics and uncertainty in a separate branch and PR. These tracks may proceed in parallel after both contributors read the shared-contract rules below.

Sara must not start or edit Harshita's D2-04 implementation. Harshita must not edit Sara's kernel, ENU, skyline, or disk-visibility implementation. Neither contributor may change a shared public contract without first proposing the exact field names, units, coverage semantics, and compatibility impact for team review.

## Non-negotiable boundaries

- Do not download, commit, publish, or serve NASA/LOLA raster payloads. Product-specific redistribution permission remains blocked.
- Do not treat a structurally registered dataset as scientifically approved or permission-cleared.
- Preserve D1-05 `COMPLETE`: it means verified **discrete provider support**, not continuous terrain-feature detection.
- Preserve `MOON_ME`, planetocentric/positive-east public coordinates, north-clockwise azimuths, metres, and strict horizon serialization.
- Do not begin illumination, Earth visibility, communications, power, or scoring until the stated predecessor PR and scientific gates are satisfied.
- Use synthetic fixtures and analytical references until the relevant real-data and SPICE gates are resolved.

## Sara's permissions and prohibited changes

### Sara may

- Create and push only her assigned feature branches and open one focused PR per assigned task.
- Add code and tests for the D1-02 bridge, D2-01, D2-02, and D2-03 after their stated prerequisites are accepted.
- Add or update the authoritative coordinate, horizon, scientific, architecture, and limitations documentation when her accepted contract changes.
- Add synthetic/analytical fixtures created at test time; validate through the existing locked toolchain.

### Sara must not

- Edit Harshita's D2-04 branch, package, tests, or PR without explicit agreement.
- Modify existing D1-03/D1-04 validation semantics, manifests, registry behavior, CI workflows, dependencies, lockfiles, repository policy, or branch protection as part of this track.
- Modify D1-05 horizon coverage, direction, uncertainty, or serialization contracts except through a separate reviewed defect-fix PR with a reproducible failure.
- Download kernels or NASA data; add raw/normalized/derived raster payloads; bypass `capability_unavailable`; or fabricate ephemeris/visibility values.
- Merge, force-push, reset shared history, or change repository settings.

## Shared PR rules

Create **one PR for each assigned task below**. Do not combine the D1-02 bridge, D2-01, D2-02, or D2-03 in one PR. D2-04 is deliberately not Sara's task; it has its own parallel PR owned by Harshita.

Every PR must include:

1. A branch named `science/d2-0X-<short-name>`.
2. A focused scope matching only that task.
3. Tests for normal, boundary, invalid, and unavailable cases.
4. Updated authoritative documentation and limitations, if behavior/contracts change.
5. The validation results below, run from `services/simulator`:

   ```powershell
   uv sync --locked --extra dev
   uv lock --check
   uv run python ../../scripts/check_repository_policy.py
   uv run ruff check src tests
   uv run ruff format --check src tests
   uv run pytest
   git diff --check
   ```

6. A PR description listing: purpose, changed contracts, synthetic versus real-data evidence, scientific assumptions, validation output, limitations, and follow-up blockers.

Never merge your own PR without the team’s review procedure. Do not force-push or alter shared history.

---

## Phase 0 — orientation and dependency check (no implementation PR)

**Goal:** establish the state before beginning D2 work.

- Read `docs/engineering/D1_MILESTONE_REGISTER.md`, `docs/LIMITATIONS_AND_ASSUMPTIONS.md`, `docs/COORDINATE_AND_TIME_CONVENTIONS.md`, and `docs/architecture/TERRAIN_HORIZON_MODEL.md`.
- Inspect `services/simulator/src/simulator/contracts.py`, `data_validation/`, and `horizon/` before designing an interface.
- Confirm whether a pinned, reviewable SPICE kernel manifest and a verified projected-raster-to-`MOON_ME` transform now exist. Repository evidence currently says they do **not**.

## Required bridge before D2-01 — close the missing D1-02 kernel prerequisite

The repository task breakdown records a separate, unimplemented D1-02 dependency: a kernel-manifest loader and UTC-to-ET adapter with controlled errors and independent reference cases. For this handoff’s strict sequence, complete this bridge before beginning D2-01; **D2-03 must not start until this bridge is accepted**.

**Create prerequisite PR:** `science/d1-02-kernel-manifest`

- Implement the typed, pinned local kernel-manifest boundary **and** UTC-to-ET adapter specified by the existing scientific/coordinate documents, including successful independent reference cases.
- Add UTC-aware input, unavailable/error, and independent analytical/reference tests; record kernel checksums, frame/version provenance, and failure behavior.
- Do not download kernels, call an unpinned live service, or return invented celestial positions.
- If the required approved kernel evidence is unavailable, keep runtime use unavailable and document the blocker; do not skip directly to real disk visibility.

This bridge is a prerequisite closure, not a re-opening of data acquisition. NASA terrain-product permission remains a separate blocker.

---

## Phase 1 — D2-01: local ENU transforms and analytic geometry

**Create PR 1:** `science/d2-01-enu-geometry`

### Objective

Define and test the local East-North-Up geometry that future ephemeris and terrain adapters will use. This is the coordinate foundation for all later D2 work.

### Deliverables

- A small, typed local-frame interface consistent with `LunarCoordinate` and the documented `MOON_ME` convention.
- Analytic spherical/reference-frame tests for east, north, up, cardinal axes, longitude wraparound, and both poles.
- Explicit units and frame/version provenance requirements for any future SPICE-backed implementation.
- Controlled unavailable behavior where a requested operation needs an absent kernel manifest or unverified frame transform.
- Updates to the coordinate/architecture documentation and limitations register only where the actual contract changes.

### Must not do

- Do not download kernels or silently substitute `IAU_MOON` for `MOON_ME`.
- Do not claim UTC-to-ET/SPICE correctness without a pinned kernel manifest and independent references.
- Do not modify D1-05 horizon math to fit the new interface without a demonstrated defect.

### Acceptance evidence

- Independent analytical tests cover axes, pole behavior, wraps, invalid coordinates, and frame mismatch.
- No fabricated celestial position is returned when kernels are unavailable.
- The PR clearly labels any kernel-backed portion as blocked if the manifest gate remains unresolved.

**Next task starts only after:** the D1-02 kernel-manifest bridge and D2-01 contracts/tests are reviewed and accepted.

---

## Phase 2 — D2-02: curvature-aware terrain skyline integration

**Create PR 2:** `science/d2-02-terrain-skyline`

### Objective

Integrate the accepted D1-05 horizon contract into the D2 scientific boundary using synthetic terrain-ray providers. Demonstrate sampling/convergence behavior without connecting unapproved real rasters.

### Deliverables

- A narrowly scoped adapter/interface from D2 local-frame geometry to `TerrainRayProvider` evidence, using synthetic providers only unless all data gates are independently resolved.
- Analytical skyline/convergence cases: flat surface, ridge, curvature, observer height, sampling interval sensitivity, partial support, source transitions, and unknown coverage.
- Clear preservation of D1-05 coverage semantics, provenance, native-resolution validation, and strict JSON serialization.
- Documentation explaining that a D1-05 `COMPLETE` profile is complete for declared sampled support only.

### Must not do

- Do not open or merge real DEMs, infer nodata as clear terrain, or bypass the D1-04 manifest/validation boundary.
- Do not claim real Site01, LOLA, or projected-raster accuracy.
- Do not add solar/earth-disk visibility in this PR.

### Acceptance evidence

- Synthetic providers cannot cause sparse, wrong-bearing, or incomplete support to produce a complete skyline.
- Sampling/range changes have documented, deterministic effects.
- The D1-05 regression suite remains green unchanged.

**Next task starts only after:** D2-02 has an accepted synthetic skyline/profile boundary. Real terrain adapters still require L-01, L-02, L-06, and L-10 gates in the limitations register.

---

## Phase 3 — D2-03: disk visibility and time-window aggregation

**Create PR 3:** `science/d2-03-disk-visibility`

### Objective

Use a validated local sky direction and a D2-02 horizon profile to model synthetic celestial-disk visibility and aggregate deterministic time windows.

### Deliverables

- Typed inputs/outputs distinguishing geometric visibility from mission conclusions.
- Analytical tests for fully visible, fully blocked, horizon-tangent, and partial-disk cases.
- Explicit timestep/window aggregation behavior and sensitivity tests.
- Coverage propagation: `PARTIAL`, `UNKNOWN`, or `INVALID` terrain support must remain visible in the output; no clear-sky assumption from a gap.
- Controlled unavailable behavior when required ephemeris/kernel input is absent.

### Must not do

- Do not report solar illumination or Earth communication results from fabricated ephemerides.
- Do not infer RF link availability from geometric Earth visibility.
- Do not start power, thermal, scoring, or frontend work.

### Acceptance evidence

- Synthetic analytic geometry validates disk-edge and time-window cases.
- Outputs carry horizon/provenance/coverage limitations.
- Kernel-dependent runtime paths fail closed until D2-01’s scientific gate is actually resolved.

**Next task starts only after:** D2-03 geometric contracts are reviewed. Any real-world use remains blocked by terrain-data validation and data-governance gates.

---

## Parallel work owned by Harshita — D2-04: terrain-scale statistics and uncertainty propagation

D2-04 is intentionally assigned to Harshita as a separate, parallel scientific track. It depends on the already accepted D1-03 validation foundation—not on Sara's D1-02, D2-01, D2-02, or D2-03 work—so it may proceed now in an isolated branch and PR.

Sara must not implement, edit, or approve a contract change in D2-04 unilaterally. Read [Harshita Day 01](Harshita%20Day%2001.md) for the authoritative D2-04 scope, permissions, validation, and handoff rules. Sara must participate in the joint interface review after D2-03 and D2-04 are accepted, before D3 planning begins.

## Strict sequence summary

```text
D1-05 accepted synthetic horizon contract
  → close D1-02 kernel-manifest/UTC-to-ET prerequisite PR
  → D2-01 ENU/local geometry PR
  → D2-02 synthetic skyline integration PR
  → D2-03 synthetic disk visibility/window PR

Parallel, independently after D1-03:
  → Harshita: D2-04 terrain statistics/uncertainty PR

After D2-03 and D2-04 are both accepted:
  → joint interface review
  → D3 planning gate (not automatic implementation)
```

Sara's track is intentionally linear. D2-04 is a separate parallel track with its own owner, branch, and PR; it must not be folded into Sara's D2-03 PR.

## After Sara's D2-03 and Harshita's D2-04

Do not begin D3 application/scoring work automatically. The current roadmap lists D3 contract export, mission constraints, UI, and comparison design, but its final scope is pending planning and depends on accepted D2 outputs. Open a planning issue/decision record first; do not invent D3 requirements.

## Handoff checklist

- [ ] Read the four Phase 0 documents.
- [ ] Close or explicitly preserve the D1-02 kernel-manifest prerequisite before D2-03.
- [ ] Confirm branch/worktree state before creating a branch.
- [ ] Open only the D1-02/D2-01/D2-02/D2-03 PR for the current Sara phase.
- [ ] Preserve all D1 coverage, coordinate, provenance, and governance contracts.
- [ ] Record blocked real-data/SPICE integration honestly.
- [ ] Run the shared validation commands and attach results to the PR.
- [ ] Request review before moving to the next phase.
