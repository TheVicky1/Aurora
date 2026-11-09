# D1 milestone register

This is the evidence-backed handoff record for D1-01 through D1-05. “Complete” describes the recorded engineering task, not real-lunar scientific validation. The task sequence is retained in [TASK_BREAKDOWN.md](../TASK_BREAKDOWN.md); decisions are retained in [DECISION_LOG.md](../DECISION_LOG.md).

| Milestone | Status | Evidence | Safe foundation? |
|---|---|---|---|
| D1-01 — South-polar LOLA investigation | VERIFIED as documentation/research; no payload acquired | [dataset assessment](../data/LOLA_DATASET_ASSESSMENT.md), D-005/D-008 | Yes, for provenance research only |
| D1-02 — pre-acquisition review | PARTIALLY VERIFIED; acquisition is blocked | assessment discrepancy register, D-010 through D-016 | Yes, do not download/redistribute under project workflow |
| D1-02 — Kernel/Time Bridge (separate engineering task) | SOFTWARE-ONLY #26/#28/#29 and dormant/preparation/engineering follow-ups #31/#32/#33 merged; scientific acceptance BLOCKED | [Contract #18](https://github.com/TheVicky1/Aurora/issues/18), `simulator.ephemeris`, focused software tests, [operational boundary](D1_02_OPERATIONAL_BOUNDARY.md), [remaining decisions](D1_02_ACCEPTANCE_DECISION_PACKAGE.md) | No downstream acceptance: actual custody/use #19, independent references/execution #20 and scientific/team review remain gates |
| D1-03 — synthetic terrain validation | VERIFIED for synthetic fixtures | `simulator.data_validation`, [validation architecture](TERRAIN_VALIDATION_ARCHITECTURE.md), tests | Yes, for structural validation work |
| D1-04 — local validation pipeline and registry | VERIFIED for local/synthetic inputs | `pipeline.py`, `manifests.py`, `registry.py`, pipeline tests | Yes, for private approved data only after gates |
| D1-05 — terrain horizon engine | VERIFIED for synthetic/provider-driven geometry | `simulator.horizon`, horizon tests, [horizon model](../architecture/TERRAIN_HORIZON_MODEL.md) | Yes, within documented limitations |

## D1-01 — investigation and proposed subset

**Objective and original scope.** Identify a small, documented south-polar LOLA starting region and record what must be known before acquisition.

**Completed evidence.** The Site01/Connecting Ridge 5 m suite was proposed after header-only evidence review; the documented 16 km × 16 km grid, uncertainty companions, `NaN` nodata, `MOON_ME`/DE421 context, and near-field limitation are recorded in [LOLA_DATASET_ASSESSMENT.md](../data/LOLA_DATASET_ASSESSMENT.md). The proposed multi-scale architecture is documented in [MULTI_SCALE_TERRAIN_ARCHITECTURE.md](../data/MULTI_SCALE_TERRAIN_ARCHITECTURE.md).

**Interfaces/dependencies/tests.** No code interface or data payload was introduced. Evidence is documentary; no local product validation or scientific horizon calculation occurred.

**Limitations and acceptance.** Product-specific redistribution terms, pixel registration, CRS transformation, and full-content checks remain unresolved. Status is **VERIFIED as research documentation**, not verified acquisition or scientific validation. Safe next work: use synthetic fixtures and preserve the documented gates.

## D1-02 — pre-acquisition acceptance and governance

**Objective and original scope.** Decide whether the proposed products could be acquired and how they could be governed.

**Completed evidence.** The near-field-only restriction, reference-sphere/DE421 context, 80 m and 240 m candidates, staged sizes, and a product-by-product permission matrix are documented in [LOLA_DATA_USAGE_AND_ATTRIBUTION.md](../data/LOLA_DATA_USAGE_AND_ATTRIBUTION.md), [LOLA_COORDINATE_REFERENCE.md](../data/LOLA_COORDINATE_REFERENCE.md), and [LOLA_PROPOSED_DOWNLOAD_MANIFEST.md](../data/LOLA_PROPOSED_DOWNLOAD_MANIFEST.md).

**Acceptance status.** **PARTIALLY VERIFIED / BLOCKED.** No product-specific redistribution authorization was located. The project decision is not to acquire, mirror, publish, or host raster payloads until clarification. A public page is not a redistribution grant.

## D1-02 — Kernel/Time Bridge (software-only)

The separate D1-02 Kernel/Time Bridge introduces bounded strict manifest/approval
records, independent operator-pinned trust, local identity inspection, aware UTC
validation, single-use isolated worker protocol and fail-closed runtime identity
checks. Production loading, snapshots and conversion remain unavailable under
[Vicky's current approval](https://github.com/TheVicky1/Aurora/issues/18#issuecomment-6719733795).
Safe backend-double tests exercise lifecycle/error behavior; pending reference
metadata is not executed scientific evidence. This work does not reopen the
historical D1-02 terrain review or close L-03. D2-01 remains gated on scientific
execution/team acceptance and a later separate documentation reconciliation PR.

[The #19 preparation approval](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6720962567)
adds metadata-only preparation configuration, custody-declaration binding and a
sanitized unavailable report. Even fully matching supplied declarations cannot
verify actual kernel bytes, custody or runtime, authorize loading/snapshots or
enable conversion. This preparation was merged through focused PR #28;
real custody/use evidence and all scientific gates remain unresolved. The #20
validation-evidence preparation is merged separately through #29.

[The next #19 approval](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6724003390)
authorizes the [dormant operational implementation](D1_02_OPERATIONAL_BOUNDARY.md):
secure private snapshots and a native backend tested through the existing worker
with non-kernel bytes and a native double. This follow-up merged through
[PR #31](https://github.com/TheVicky1/Aurora/pull/31); it does not activate the fixed
production worker or authorize real input handling.
Actual custody/use, snapshot-residue policy, independent references and scientific
execution/team acceptance remain gates. No D2 work or scientific claim is implied.

[PR #32](https://github.com/TheVicky1/Aurora/pull/32) merged source/tolerance
declarations and blocked runner preparation; [PR #33](https://github.com/TheVicky1/Aurora/pull/33)
merged separate engineering-double ledgers and comparisons. Neither authenticates
review declarations or records actual scientific results. The
[acceptance decision package](D1_02_ACCEPTANCE_DECISION_PACKAGE.md) identifies the
remaining #19/#20 decisions, candidate references, and engineering-only handoff.
Actual custody/use and independent scientific/team acceptance remain unresolved;
historical D1-02 terrain governance and all other scientific limitations are unchanged.

## D1-03 — synthetic terrain validation foundation

**Objective.** Build deterministic structural terrain checks without NASA payloads.

**Implemented components.** `services/simulator/src/simulator/data_validation/` provides raster inspection, local integrity checks, metadata/content validators, aligned elevation/uncertainty checks, multi-scale compatibility checks, `ValidationReport`/finding records, and `CoverageState` values. Rasterio is used only against temporary synthetic GeoTIFFs created by `tests/terrain_factory.py`.

**Contracts and validation.** `CoverageState` (`COMPLETE`, `PARTIAL`, `UNKNOWN`, `INVALID`) is data-availability information, not a visibility conclusion; see [coverage semantics](TERRAIN_COVERAGE_SEMANTICS.md). Run `uv run pytest` from `services/simulator`. Fixtures and tested cases are documented in [SYNTHETIC_TERRAIN_FIXTURES.md](SYNTHETIC_TERRAIN_FIXTURES.md).

**Limitations.** Full-content inspection is suitable for tiny fixtures, not production rasters; no real data accuracy, CRS transformation, or mission suitability is evaluated. Status: **VERIFIED for synthetic structural validation**.

## D1-04 — local ingestion, manifests, and registry

**Objective.** Orchestrate local terrain validation without network acquisition or publication.

**Implemented components.** `TerrainDataPipeline` executes `DISCOVER → IDENTIFY → INSPECT → VALIDATE → REGISTER → REPORT`. Versioned `TerrainDatasetManifest` records identity, spatial/file/scientific/provenance/governance metadata. Discovery permits only relative paths below a configured root; integrity checks use size and SHA-256; reports omit absolute paths. `TerrainDatasetRegistry` is deterministic, in-memory, and rejects duplicate ID/version conflicts.

**Registration rule.** Registration means a selected local asset passed structural checks. It is not scientific approval, permission to redistribute, API publication, raster merging, or a horizon result. See [pipeline architecture](TERRAIN_PIPELINE_ARCHITECTURE.md), [manifest schema](TERRAIN_DATASET_MANIFEST_SCHEMA.md), and [registry](TERRAIN_DATASET_REGISTRY.md).

**Validation.** Existing pipeline/validation tests use synthetic files only. Status: **VERIFIED for local synthetic pipeline behavior**; real product use remains blocked.

## D1-05 — synthetic terrain horizon engine

**Objective.** Compute deterministic spherical apparent-terrain horizons from an already validated terrain-ray provider.

**Public contract.** `HorizonRequest` supplies a `MOON_ME` observer, observer height, explicit north-clockwise azimuths, maximum support range, and sampling interval. `TerrainRaySample` supplies an along-ray distance, coordinate, optional source/native resolution/height uncertainty, and validity. `TerrainRaySupport` supplies samples, coverage, evaluated extent, missing intervals, and continuous support intervals. `HorizonEngine` produces profile/direction results with provenance, coverage, uncertainty state, and strict `to_dict()` serialization.

**Mathematics.** With `R = 1,737,400 m`, `r_o = R + z_o`, `r_t = R + z_t`, and central angle `δ`: `x = r_t sin(δ)`, `y = r_t cos(δ) − r_o`, and apparent elevation `θ = atan2(y, x)`. Terrain-height-only first-order uncertainty is `dθ/dr_t = r_o sin(δ) / (x² + y²)`. Public angles are degrees; distances/elevations are metres.

**Coverage and direction.** `COMPLETE` is emitted only after the engine independently verifies an endpoint-inclusive `(0, maximum_distance_m]` sample grid, continuous support from zero through endpoint, valid evidence, absence of missing intervals, and an evaluated extent consistent with support. It does not prove unresolved physical features between samples are absent. The engine independently reconstructs spherical distance and initial bearing; samples inconsistent with the requested north-clockwise ray cannot control the obstruction.

**Errors and serialization.** Invalid native resolution raises `HorizonContractError`; invalid request/provider evidence raises `HorizonRequestError`; unsupported or non-finite recursive serialization data raises `HorizonSerializationError`. Unavailable uncertainty is `None`/JSON `null`, never zero.

**Verified validation result.** The final acceptance review reported `61 passed` focused horizon tests; `110 passed, 4 skipped` overall; Ruff lint/format, `uv lock --check`, repository policy, and `git diff --check` passed. These are reported acceptance results, not a claim that they were rerun by every documentation reader.

**Acceptance status.** **ACCEPT WITH DOCUMENTED LIMITATIONS.** It is safe to build upon as a synthetic/provider-driven geometry contract, not as proof of real LOLA accuracy, projected-raster conversion accuracy, SPICE integration, or continuous terrain detection.
