# Harshita Day 01 — Parallel D2-04 terrain statistics and uncertainty handoff

Welcome. You own **D2-04: terrain-scale statistics and uncertainty propagation**. This is a synthetic, provider-driven scientific-contract task. It is not permission to obtain, process, redistribute, or claim accuracy for NASA/LOLA products.

D1-05 supplies an accepted synthetic terrain-horizon contract. Sara owns the separate coordinate-to-visibility chain: D1-02 kernel/UTC-to-ET bridge, D2-01 ENU geometry, D2-02 skyline integration, and D2-03 disk visibility. D2-04 depends on the already accepted D1-03 terrain-validation foundation, so you may work in parallel without waiting for Sara's chain.

Start with [the documentation index](README.md), [task breakdown](TASK_BREAKDOWN.md), [D1 milestone register](engineering/D1_MILESTONE_REGISTER.md), [limitations register](LIMITATIONS_AND_ASSUMPTIONS.md), [D1-03 terrain validation architecture](engineering/TERRAIN_VALIDATION_ARCHITECTURE.md), and [terrain-pipeline documentation](engineering/TERRAIN_PIPELINE_ARCHITECTURE.md). Inspect the current `main`, relevant accepted PRs, and your working tree before creating a branch.

## Ownership, branch, and PR

- **Task owner:** Harshita.
- **Task:** D2-04 — terrain-scale statistics and uncertainty propagation.
- **Branch:** `science/d2-04-terrain-uncertainty`, created from current `origin/main` after confirming the D1-03/D1-04 foundations are present.
- **PR:** exactly one focused PR for D2-04. Do not bundle work from Sara's D1-02, D2-01, D2-02, or D2-03 track.
- **Parallel rule:** you may develop D2-04 while Sara develops her track. Do not import, depend on, or modify her unmerged work. Coordinate only through documented, reviewed contracts.

## Harshita's permissions and prohibited changes

### Harshita may

- Create, push, and update only the dedicated D2-04 branch and its focused PR.
- Add a small, typed D2-04 implementation and focused tests for synthetic terrain-scale statistics, coverage, provenance, and uncertainty behavior.
- Add synthetic/analytical fixtures created at test time. Fixtures must be small, deterministic, and safe for repository policy.
- Update the relevant scientific, architecture, limitations, and development documentation when the accepted D2-04 contract changes.
- Reuse existing public contracts and validation outputs as read-only inputs where they already meet the task's needs.

### Harshita must not

- Edit Sara's branches, PRs, or implementations for D1-02, D2-01, D2-02, or D2-03. In particular, do not change the kernel bridge, ENU/local geometry, skyline, or disk-visibility code without an explicit jointly reviewed follow-up.
- Modify D1-05 horizon semantics, `horizon/` contracts, or its coverage/direction/serialization behavior as part of D2-04.
- Change D1-03/D1-04 ingestion, manifest, registry, validation-pipeline, or coverage semantics to make D2-04 easier. Raise a separate reproducible defect if a shared foundation is genuinely wrong.
- Change CI workflows, repository policy, dependency declarations, lockfiles, branch protections, repository settings, or public API contracts outside the narrowly reviewed D2-04 surface.
- Download, commit, publish, or serve NASA/LOLA rasters, DEMs, SPICE kernels, derived payloads, or private datasets. Do not bypass data-policy checks or `capability_unavailable` behavior.
- Fabricate scientific measurements, ephemerides, accuracy claims, uncertainty values, or data provenance. Unknown is not zero.
- Build landing-safety conclusions, probabilities, site rankings, illumination, communications, power, thermal, or application UI features.
- Merge your own PR, force-push, reset shared history, delete branches, or alter remote settings.

## Non-negotiable scientific contract

1. Keep **footprint**, **landing ellipse**, and **surrounding context** as separately labelled input/output scopes. An aggregate context result must never masquerade as a landing-safety assessment.
2. Carry coverage separately from terrain-quality/statistical values. `PARTIAL`, `UNKNOWN`, and `INVALID` evidence must remain visible; nodata or missing support must never become clear terrain.
3. Carry source identity, source scale/native resolution when supplied, validation/provenance references, and all assumptions in results. Preserve unavailable metadata as `None`/JSON `null`, not invented values.
4. Propagate only uncertainty terms supported by the supplied synthetic/provider evidence. State every omitted or unavailable term. Never convert unknown uncertainty to zero or claim a confidence interval without the necessary assumptions.
5. Do not merge values from different terrain scales or sources without an explicit, tested compatibility rule and provenance for the rule.
6. Use the repository's documented lunar-coordinate conventions (`MOON_ME`, planetocentric positive-east public coordinates, metres) whenever coordinates are part of the interface. Do not silently relabel frames or units.
7. D2-04 produces deterministic terrain statistics and limitations—not a suitability score, probability of safety, or operational recommendation.

## Required implementation sequence

### Phase 0 — contract proposal before code

Before creating the implementation, write a concise proposal in the PR description or an agreed design note that specifies:

- typed inputs and outputs;
- field names, units, coordinate/frame assumptions, and JSON representation;
- the distinct footprint/ellipse/context labels;
- coverage-state mapping and behavior for nodata, invalid samples, partial support, and no data;
- uncertainty inputs, propagation/aggregation method, unavailable terms, and assumptions;
- source/scale/provenance fields;
- deterministic ordering and aggregation rules; and
- compatibility boundaries with the accepted D1-03/D1-04 contracts.

If the proposal needs a shared public-contract change, stop and obtain team agreement before coding. Do not resolve ambiguity by changing Sara's or D1-05's code.

### Phase 1 — implement the isolated synthetic statistics boundary

Implement only the accepted D2-04 contract. Prefer a small module/package dedicated to terrain statistics rather than duplicating data ingestion or horizon logic. Reuse accepted coverage and provenance types where possible; do not fork their meanings.

The implementation must make unavailable/invalid evidence explicit, reject malformed inputs predictably, and produce deterministic results for a fixed ordered evidence set. It must remain useful with synthetic providers even while real terrain data, permissions, and raster adapters are blocked.

### Phase 2 — focused adversarial tests

Add tests for at least:

- normal deterministic aggregation for each of footprint, ellipse, and context;
- each coverage state and transitions between valid, nodata, partial, unknown, and invalid evidence;
- uncertainty present, absent, and invalid/non-finite values;
- mixed source scale/resolution and explicit compatibility acceptance/rejection;
- source/provenance retention and deterministic ordering/tie behavior where applicable;
- malformed units, invalid geometry/scope labels, empty evidence, and unavailable capability paths;
- strict JSON serialization if D2-04 exposes serializable results; and
- a regression proving that no aggregate statistic becomes a safety/probability/recommendation claim.

Use small synthetic values with analytical expected results. Do not add real payloads merely to make tests look realistic.

### Phase 3 — documentation and review handoff

Document the accepted equations/aggregation semantics, coverage guarantees, uncertainty assumptions, source/scale rules, and known limitations. Update the limitations register for all blocked real-data accuracy claims. State plainly that synthetic validation does not establish LOLA accuracy, raster-conversion accuracy, or operational site suitability.

When D2-04 is reviewed, Sara may participate only in a contract/interface review. Integration with Sara's D2-02/D2-03 results must be a separate, explicitly scoped decision after both tracks are accepted.

## Required validation before requesting review

Run from `services/simulator` and attach the actual results to the D2-04 PR:

```powershell
uv sync --locked --extra dev
uv lock --check
uv run python ../../scripts/check_repository_policy.py
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest
git diff --check
```

Also inspect `git status --short` and the complete diff against the branch base. The PR must contain only D2-04 code/tests/docs required by the accepted contract; no generated files, secrets, kernels, rasters, large data, or unrelated formatting churn.

## PR checklist

- [ ] Branch is `science/d2-04-terrain-uncertainty` from current `origin/main`.
- [ ] Exactly one PR covers D2-04 and no Sara-track implementation is included.
- [ ] Contract proposal states fields, units, coverage, uncertainty, provenance, and compatibility rules.
- [ ] Footprint, ellipse, and context remain distinct throughout inputs, outputs, tests, and documentation.
- [ ] Unknown/partial/invalid coverage and uncertainty are not converted to valid/zero values.
- [ ] No real NASA/LOLA/SPICE payload or unsupported scientific claim is included.
- [ ] Tests include normal, boundary, malformed, unavailable, and deterministic cases.
- [ ] Documentation and limitations match the actual implementation.
- [ ] Locked sync, lock check, policy check, Ruff, pytest, and diff check results are attached.
- [ ] Team review is requested before merge; no self-merge or history rewrite.

## Escalation and stop conditions

Stop and ask for team direction rather than guessing if any of these occur:

- the task requires a new shared public contract or a change to D1-03/D1-04/D1-05 semantics;
- a real terrain product, kernel, data permission, raster transform, or accuracy claim is needed;
- coverage or uncertainty cannot be represented honestly from the available evidence;
- a required input has incompatible units/frame/provenance or a source-scale merge lacks a reviewed rule; or
- the desired work expands into visibility, illumination, communications, power, scoring, or application features.

## What follows D2-04

Do not start D3 automatically. After D2-04 and Sara's D2-03 are accepted, the team performs an interface review and opens a D3 planning decision record. D3 scope, mission constraints, application/UI behavior, and scoring must be explicitly planned rather than inferred from D2-04.
