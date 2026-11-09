# Raster-to-horizon integration investigation

**Status:** investigation and design proposal only. It does not authorize real
raster use, a terrain provider, a scientific result, or D2 implementation.
The D1-03 finite-NoData/NaN coverage defect identified by the original
investigation was corrected and merged in PR #41; that software correction is
not scientific acceptance or authorization for real raster use.

**Repository state inspected:** `origin/main` at
`b9fd93660adcf1ffe088d0422aa8214fdfc9de11`. PR #41 merged as
`1a0955c0055ae1953c86839b1d069aee7d4cdd86`; it changed only the D1-03
inspector and its focused regression tests. This report records the current
implementation boundary; it changes no D1-03, D1-04, or D1-05 source.

## 1. Executive summary

The repository intentionally separates three foundations:

1. D1-03 performs structural local-raster inspection and validation
   (`simulator.data_validation.inspector.inspect_raster` and
   `validators.validate_raster`).
2. D1-04 discovers a manifest-relative local file, applies those validations,
   then stores a structurally valid manifest in memory
   (`TerrainDataPipeline.run`, `TerrainDatasetRegistry.register`).
3. D1-05 accepts preconstructed `TerrainRayProvider` samples and calculates a
   spherical horizon; it does not open rasters or transform coordinates
   (`simulator.horizon.models.TerrainRayProvider`, `HorizonEngine`).

There is no raster-backed provider, registered-dataset resolver, CRS-to-`MOON_ME`
transformation, pixel sampler, or D1-04-to-D1-05 integration test. This is a
documented boundary, not an implemented capability
([TERRAIN_VALIDATION_ARCHITECTURE.md](TERRAIN_VALIDATION_ARCHITECTURE.md),
[TERRAIN_PIPELINE_ARCHITECTURE.md](TERRAIN_PIPELINE_ARCHITECTURE.md), and
[TERRAIN_HORIZON_MODEL.md](../architecture/TERRAIN_HORIZON_MODEL.md)).

**Recommendation:** after all data and scientific gates, implement a dedicated
local raster adapter that resolves an immutable registered binding and implements
the existing `TerrainRayProvider` protocol. Keep Rasterio, coordinate conversion,
and sampling policy outside `HorizonEngine`.

PR #41 corrected D1-03's valid-pixel predicate: finite declared NoData values,
`NaN`, positive infinity, and negative infinity are all excluded before the
unchanged whole-array denominator is applied. The correction makes the existing
structural coverage statistic accurate for those representations; it does not
prove a raster is scientifically suitable, usable for a horizon, or compatible
with `MOON_ME`.


## 2. Evidence labels and non-goals

| Label | Meaning |
|---|---|
| **Implemented** | Current source and tests establish software behavior. |
| **Documented intention** | A document describes a future capability; no code is implied. |
| **Proposal** | Recommended future design, not a contract or authorization. |
| **Blocked** | Policy or missing scientific/operational evidence prevents use. |

No NASA payload, SPICE kernel, or external transform was downloaded, opened, or
executed. Real raster payloads remain private/unapproved under
[DATA_DISTRIBUTION_ARCHITECTURE.md](../data/DATA_DISTRIBUTION_ARCHITECTURE.md)
and `scripts/check_repository_policy.py`.

## 3. D1-03 findings: synthetic structural validation

### Implemented

`inspect_raster` opens a local raster with Rasterio and records driver,
dimensions, dtypes, CRS WKT, affine coefficients, bounds, resolution, nodata,
`AREA_OR_POINT`, tags, layout, and full-array finite-content statistics
(`data_validation/inspector.py`). It performs no reprojection, interpolation,
gap filling, or terrain interpretation.

`validate_raster` checks declared dimensions/bands/dtypes, CRS and nodata
presence, finite transform/bounds values, positive resolution, pixel registration,
infinities, valid coverage, optional nodata fraction, and selected tags
(`data_validation/validators.py`). Corrupt/open-failure behavior is covered by
`tests/test_terrain_validation.py::test_empty_raster_and_corrupt_payload_fail_closed`.

`validate_aligned_layers` checks matching dimensions, CRS equivalence, transform,
bounds, pixel registration, vertical-reference tag, and uncertainty metadata.
`validate_multiscale` checks CRS, resolution order, overlap, and grid origins;
neither function resamples or certifies seams (`data_validation/compatibility.py`).
Fixtures are tiny synthetic GeoTIFFs written by `tests/terrain_factory.py`.

### Guarantees and limits

| Question | Finding |
|---|---|
| File opens and basic metadata/content is inspectable | **Implemented.** |
| Affine exists and is finite | **Partially implemented.** It does not establish correct pixel-to-lunar conversion. |
| Pixels are correctly interpreted as lunar terrain | **Not established.** |
| Raster CRS is compatible with `MOON_ME` | **Not established.** WKT presence/equivalence is not frame realization. |
| Vertical datum is compatible with D1-05 | **Not established.** Tags can be compared but semantics are not proven. |
| Elevations are physically meaningful for the use case | **Not established.** No scientific suitability test exists. |

### Resolved implementation finding: finite NoData and NaN coverage

**F-01 — resolved by PR #41.** `inspect_raster` now builds `valid_mask` by
excluding the union of a finite declared NoData sentinel, `nan_mask`, positive
infinity, and negative infinity. The denominator remains the complete inspected
array. PR #41 added synthetic regression cases for finite NoData, NaN without a
finite sentinel, both infinities, mixed invalid values, fully valid and invalid
inputs, all-NoData input, a single-pixel NaN input, deterministic inspection, and
NoData-fraction threshold behavior.

This correction remains structural validation. It neither turns NoData gaps into
terrain evidence nor provides downstream ray-gap handling, raster sampling, or
scientific validation.

Full-array reading is explicitly suitable only for small fixtures; a separately
reviewed windowed/statistical design is required before production ingestion
([TERRAIN_VALIDATION_ARCHITECTURE.md](TERRAIN_VALIDATION_ARCHITECTURE.md)).

## 4. D1-04 findings: manifest and registration

### Current lifecycle

`TerrainDataPipeline` implements:

`DISCOVER → IDENTIFY → INSPECT → VALIDATE → REGISTER → REPORT`

| Stage | Implemented behavior | Output / failure state |
|---|---|---|
| Discover | Relative `storage_reference` resolves under `data_root`; path escape fails. | `Path` or invalid report (`TerrainDataPipeline.discover`). |
| Identify | Existence, optional exact size/SHA-256, source URL, and version are checked. | Structured integrity findings (`validate_integrity`). |
| Inspect/validate | Manifest, D1-03, optional uncertainty and multiscale checks execute. | `PipelineReport` findings and coverage. |
| Register | No fatal report/manifest errors are accepted. | In-memory manifest or `RegistryError`. |
| Report | `PipelineReport.to_dict()` removes only observation keys named `path`. Absolute `storage_reference` values and paths embedded in open-failure messages can remain. | JSON-ready local report; it is not a complete redaction boundary. |

`TerrainDatasetManifest` includes identity, spatial/file/scientific/provenance/
governance metadata and `synthetic` (`data_validation/manifests.py`). Its
portable form contains a relative storage reference, not an absolute path.

### Identity, mutability, and downstream limits

The in-memory registry key is `dataset_id`; duplicate IDs and same-ID version
changes are rejected (`TerrainDatasetRegistry.register`). A supplied checksum is
validated during `pipeline.run`, but no consumer-side resolver exists to recheck
the file before a later use. The registry is neither persistent nor an immutable
file handle.

Registration does not gate on `usage_status`, `redistribution_status`,
`acquisition_status`, or `verification_status`. Nor does `pipeline.run` compare
declared coordinate frame, horizontal datum, units, axis order, declared bounds/
resolution, elevation units, or effective resolution with opened-raster metadata.
It forwards only dimensions, dtype, pixel registration, and an optional vertical
tag to `RasterExpectations` (`pipeline.py`). Thus registration is structural
admission, not permission, scientific approval, or safe raster-provider input.

### Integration-relevant gaps

1. No persistent immutable dataset-ID/version/checksum binding for consumers.
2. No consumer-time containment/SHA recheck or replacement/TOCTOU protection.
3. No mapping from governance states to sampling eligibility.
4. No validated binding between CRS/affine metadata and declared frame/datum/
   axis/unit semantics.
5. No sampling, interpolation, edge, or per-ray coverage policy.
6. No full dataset-version/checksum/method provenance in horizon outputs.

## 5. D1-05 findings: provider-driven horizon

`TerrainRayProvider.samples_for_ray(observer, azimuth_deg, maximum_distance_m,
sampling_interval_m)` returns `TerrainRaySupport` (`horizon/models.py`). The
provider owns raster traversal, pixel registration, nodata detection, source
selection, samples, and support intervals. The engine validates the request,
checks spherical distance/bearing, calculates apparent elevation, selects the
controlling obstruction, classifies coverage, propagates terrain-height-only
uncertainty, and serializes strictly (`horizon/engine.py::HorizonEngine`).

`TerrainRaySample` expects planetocentric, positive-east `MOON_ME` coordinates
and metres above the 1,737,400 m reference sphere (`contracts.py::LunarCoordinate`,
`horizon/models.py`, `engine.py::LUNAR_REFERENCE_RADIUS_M`). Azimuth is degrees
clockwise from north. Distances are metres along the reference-sphere arc and
are independently reconstructed by the engine.

The current contract is non-negative: `LunarCoordinate.height_m` rejects values
below zero, request validation requires a non-negative observer height, and
`apparent_elevation_deg` rejects negative terrain elevation. Consequently, a
future adapter must reject a dataset or sample that requires signed elevation
below the reference sphere unless a separate contract-and-geometry decision
changes that rule. Supporting signed heights is not proposed or authorized here.

`COMPLETE` needs endpoint-inclusive positions over `(0, maximum_distance_m]`,
continuous support from zero through endpoint, no missing/invalid samples or
intervals, and an evaluated extent matching verified support
(`HorizonEngine._has_complete_evidence`). Otherwise known data is `PARTIAL` and
provisional; unknown/no valid data is `UNKNOWN` without an angle; malformed
support metadata is rejected with `HorizonRequestError` by
`HorizonEngine._validate_support`, rather than returned as a direction result.
An explicitly declared `CoverageState.INVALID`, or a direction with no valid
samples after invalid distance/bearing evidence, can produce an `INVALID`
direction result in `HorizonEngine._calculate_direction`. Adapter callers must
handle `HorizonRequestError` separately. Tests cover gaps,
endpoints, wrong bearings, longitude wraparound, polar behavior, uncertainty,
and strict JSON in `tests/test_terrain_horizon.py`.

The spherical formula and first-order terrain-height uncertainty model are
mathematical assumptions, not real lunar measurement validation. The only current
provider is test-local `SyntheticProvider`; no source module opens a raster for
D1-05. `HorizonDirectionResult` preserves only the controlling source ID and
native resolution, so a multi-source adapter needs an auditable linked evidence
record if it must retain all per-interval provenance.

## 6. Current end-to-end flow and integration gap

| Stage | Status | Evidence / remaining work |
|---|---|---|
| Real raster | **Blocked** | Synthetic fixtures only; product permissions/custody required. |
| D1-03 inspection | **Implemented** | Structural metadata/content findings, including finite NoData/NaN/infinity exclusion from valid coverage; no scientific interpretation. |
| D1-04 registration | **Partially implemented** | In-memory structural registry; no immutable consumer binding. |
| Dataset resolution | **Partially implemented** | Pipeline containment only; no consumer re-resolution/recheck. |
| Coordinate transformation | **Missing / blocked** | No transform implementation found under `services/simulator/src`. |
| Pixel lookup/interpolation | **Missing** | No raster sampler exists. |
| Ray sample/support construction | **Missing** | Contracts exist but no adapter supplies them. |
| Horizon geometry | **Implemented** | Provider-driven D1-05 engine. |
| Result provenance | **Partially implemented** | Controlling source/resolution only; no dataset revision/checksum/method link. |

The exact missing boundary is a controlled adapter from a registered, revalidated
raster binding through verified coordinates/pixel lookup to `TerrainRaySample`
and `TerrainRaySupport`. D1-03/04 never produce those objects, and D1-05 never
obtains a raster path or manifest.

## 7. Coordinate and scientific-correctness risks

| Risk | Current handling | Required follow-up |
|---|---|---|
| Geographic/projected CRS | WKT is captured only. | Dataset-specific reviewed transform; reject ambiguity. |
| Planetocentric/planetographic and longitude sense | D1-05 requires planetocentric, positive-east. | Establish actual raster convention and normalize explicitly. |
| Frame identity/time dependence | Literal `MOON_ME`; no realized transform. | Pin/verify compatible DE421 FK/PCK/ephemeris identity. |
| Affine, row direction, pixel centre/corner | Coefficients are inspected, not sampled. | Test acquired-file inverse mapping and pixel convention. |
| Datum, sign, and elevation units | Manifest/tag fields are informational. | Prove compatibility with D1-05 reference sphere; fail closed otherwise. |
| Signed elevation below the reference sphere | Existing coordinate and geometry contracts reject negative height. | Reject such input unless a separate contract/geometry decision authorizes it; test negative-height rejection and any future signed-height policy explicitly. |
| Antimeridian and poles | D1-05 spherical cases are tested. | Independently define projected-raster/pole conversion behavior. |
| Resampling, nodata, edges, seams | Provider-controlled but absent. | Versioned method; no interpolation across gaps; emit missing intervals. |
| Raster resolution vs ray interval | Native resolution is provenance only. | Define supported interval/effective-resolution rule and limitations. |

[LOLA_COORDINATE_REFERENCE.md](../data/LOLA_COORDINATE_REFERENCE.md) requires
acquired-file X/Y handling, a transformation proven compatible with the acquired
CRS and DE421-compatible frame, and further row/pixel-registration reconciliation.
A CRS library alone is not compatibility evidence.

## 8. Architecture options and recommendation

### Option A — raster-backed terrain-ray provider (recommended)

A local `RegisteredRasterTerrainProvider` would resolve an immutable validated
binding, reverify file identity, transform an approved ray to raster coordinates,
sample under an explicit policy, and construct existing D1-05 support objects.

It minimizes coupling, preserves D1-05's independent evidence checks, isolates
Rasterio/coordinate complexity, and permits multi-resolution selection later
without changing `HorizonEngine`. It still requires the coordinate, custody,
licensing, provenance, and scientific gates above.

### Option B — separate terrain-sampling service

A general sampler could serve horizon, statistics, and future consumers. It
reduces duplicate I/O but creates a substantially broader lifecycle, caching, and
service-contract surface before a single adapter has been proven.

### Option C — precomputed horizon products

Precomputed skylines could help performance, but add derived-data custody,
configuration identity, cache invalidation, seam, and interpolation burdens.
They are not a suitable first integration.

**Recommendation:** choose Option A only after a focused contract review; do not
adopt Options B/C to bypass missing scientific evidence.

## 9. Minimum proposed internal adapter contract

| Requirement | Existing field / contract | Proposed adapter obligation |
|---|---|---|
| ID/version/checksum | `TerrainDatasetManifest` fields | Reverify immutable identity before opening. |
| Controlled location | `storage_reference`, `discover` | Re-resolve below approved root; reject replacement/escape. |
| Dimensions/affine/CRS | `RasterMetadata`, `SpatialMetadata` | Compare declared/observed data and retain acquired-file transform. |
| Frame/datum/units/axis | `SpatialMetadata` fields | Require authoritative compatible values; reject missing/unsupported. |
| Vertical/elevation semantics | Manifest fields and optional tag | Prove reference-sphere compatibility; reject mismatches. |
| NoData/coverage | `TerrainRaySupport` intervals | Convert every gap/edge/transform failure into missing evidence. |
| Method/resolution | `native_resolution_m` | Record versioned method, registration, native/effective resolution, interval rule. |
| Uncertainty | aligned layer + sample field | Sample compatible layer only; preserve unavailable as null. |
| Provenance/errors | `source_id`, strict coverage | Use deterministic opaque ID plus private evidence record; no silent fallback. |

This is a proposed internal boundary, not a shared-contract change. Any new public
field requires a separate compatibility decision.

## 10. Test strategy

### Software tests

Use generated synthetic GeoTIFFs only:

1. Affine and pixel-centre/corner lookup; inverse row/column orientation.
2. Cardinal ray behavior, wrapped longitude, polar limits, and exact endpoint grid.
3. Invalid/incompatible CRS, frame, units, datum, and vertical reference rejection.
4. PR #41 covers the D1-03 finite-nodata/NaN/infinity statistic. A future adapter
   still needs its own nodata-island, edge, and interpolation-contamination tests.
5. Partial coverage and source transitions with/without a support gap.
6. Repeatability, provenance, strict JSON, checksum mismatch, and file replacement.
7. Aligned uncertainty sampling; unavailable uncertainty remains null.
8. Full manifest-resolution-to-horizon integration while retaining all existing
   D1-05 regression tests unchanged.
9. Negative-height rejection under the current contract; if signed elevations
   are ever proposed, separately review and test their coordinate, geometry, and
   uncertainty semantics before permitting them.

### Scientific validation

Synthetic tests cannot establish lunar accuracy. Real use needs lawful/versioned
data, independent CRS/frame/axis/pixel/vertical evidence, a reviewed
DE421-compatible frame realization, independently reproduced coordinate/pixel and
elevation cases, representative horizon checks, and qualified scientific review.
No numerical target or tolerance is proposed here.

## 11. Security, licensing, and custody

Real source, normalized, derived, and cache rasters remain private pending
product-specific terms ([DATA_DISTRIBUTION_ARCHITECTURE.md](../data/DATA_DISTRIBUTION_ARCHITECTURE.md)).
The future adapter must use controlled roots, never expose raster bytes/tiles,
redact absolute/private metadata, fail closed on changed/unauthorized input, and
retain checksum/provenance close to open time.

The repository policy rejects protected paths, known scientific binary extensions,
LFS pointers, symlinks, non-regular files, and oversized tracked files
(`scripts/check_repository_policy.py`). It is repository hygiene, not a licence
decision or local-use authorization.

## 12. File-by-file roadmap and blockers

1. **Completed correction:** PR #41 fixed F-01 and added synthetic coverage
   regressions; it did not implement raster-to-horizon processing.
2. **Design gate:** decide immutable binding, governance eligibility, transform
   evidence, pixel convention, sampling method, uncertainty, and redaction.
3. **Proposed new adapter module:** implement a narrow provider outside
   `horizon/engine.py`; do not alter D1-05 geometry.
4. **Proposed D1-04 resolver extension:** add consumer-time containment/identity
   recheck without redefining structural registration.
5. **Synthetic adapter tests:** implement the section 10 matrix.
6. **Separate scientific gate:** review custody/licensing/frame/transform and
   independently validated real results before any lunar-accuracy claim.

Blockers are product permissions/custody, approved private handling, verified
CRS-to-DE421-compatible `MOON_ME` realization, row/pixel-registration resolution,
vertical/elevation compatibility, sampling-policy review, and independent
scientific review. PR #41 resolved only the F-01 software defect.

**Explicit non-goals:** this report implements no provider; changes no D1-03/04/05
contract; downloads/opens no real data; loads no SPICE kernel; chooses no
tolerance; enables no D2 work; does not unblock D2-01 or any other gated
scientific work; does not establish D1-02 scientific or team acceptance; and
changes no CI or policy.

## 13. Recommended next milestone

Create a separate, gated adapter-design and prerequisite-review milestone before
any implementation. It must define the input dataset contract; dataset identity
and provenance; the coordinate-transformation boundary; raster pixel mapping;
sampling/interpolation semantics; NoData and coverage behavior; the output
sample/support contract; uncertainty representation; fail-closed error behavior;
synthetic reference tests; and independent scientific acceptance requirements.

The proposed `RegisteredRasterTerrainProvider` remains an architecture proposal.
It must not be interpreted as implemented capability, approval to acquire or
redistribute NASA/LOLA data, authorization to activate SPICE, or evidence of
lunar terrain accuracy.

## 14. Evidence and reference classification

**Verified implementation facts:**

- `services/simulator/src/simulator/data_validation/inspector.py::inspect_raster`
  performs local structural inspection and now excludes finite NoData, NaN, and
  both infinities from its valid-data statistic.
- `services/simulator/src/simulator/data_validation/pipeline.py::TerrainDataPipeline`
  performs local discovery, integrity/metadata validation, registration, and
  reporting; `registry.py::TerrainDatasetRegistry` is in-memory.
- `services/simulator/src/simulator/horizon/models.py::TerrainRayProvider` is
  provider-driven, and `horizon/engine.py::HorizonEngine` does not open or
  sample raster files.
- PR #41 (`1a0955c0055ae1953c86839b1d069aee7d4cdd86`) is the merged D1-03
  finite-NoData/NaN correction.

**Proposed architecture:** `RegisteredRasterTerrainProvider` and the adapter
contract in sections 8–10 are recommendations only.

**Unresolved scientific and operational questions:** all custody, licensing,
consumer-time identity, CRS/frame realization, pixel convention, vertical datum,
sampling, uncertainty, and independent-review requirements listed above remain
open gates.

**Human/scientific decisions required:** lawful product/version and custody;
qualified independent reviewer; supported transform/raster types/sampling method;
defensible resolution-versus-ray-interval evidence; and public versus restricted
provenance policy.
