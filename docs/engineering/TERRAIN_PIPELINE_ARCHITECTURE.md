# Terrain pipeline architecture

The D1-04 pipeline implements:

`DISCOVER → IDENTIFY → INSPECT → VALIDATE → REGISTER → REPORT`

`TerrainDataPipeline` resolves a manifest-relative file below a configurable root, validates the manifest, runs the D1-03 integrity and raster validators, conditionally evaluates supplied uncertainty and three-tier relationships, derives coverage, and registers only when fatal findings are absent. Unavailable optional inputs generate explicit `NOT_EVALUATED` findings rather than silent skips.

The pipeline is local-only. It does not acquire files, access the network, merge/resample DEMs, calculate horizons, or expose raw rasters through the API.

## Phase 2 Ingestion, Validation & Multi-Scale Additions (Uncommitted)

- **Controlled acquisition guards (`simulator.acquisition`):** Host/path-allowlist enforcement, pre-connect redirect hop validation (`UrllibHttpTransport`), soft-404 HTML blocking, HTTP 206 `Content-Range` prefix verification, opt-in dual-fetch stability mode (`ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH`), and extended PDS3 label parsing (`<km/pixel>`, tuple values, `OBJECT` scopes, `LINE/SAMPLE_PROJECTION_OFFSET`, `MISSING_CONSTANT`, and `PLANETOCENTRIC` validation).
- **CRS & GeoTIFF diagnostics (`simulator.geodesy`, `simulator.data_validation`):** Explicit `CrsVerificationLevel` hierarchy keeping lunar Polar Stereographic headers provisional (`within_tolerance=None` / `NOT_EVALUATED` without external corner control points), pure-Python IFD-0 TIFF/BigTIFF GeoKey inspection, `BandRole` gating so companion layers (`LDEC`, `EFFRES`, `UNCERTAINTY`, `MASK`) validate against their domain rather than lunar radius, and bounded inverse-affine window overlap checks (`validate_multiscale_overlap`).
- **Multi-scale provider & companion propagation (`simulator.terrain_adapter`):** `RealRasterTerrainProvider` uses `source_nodata_mask()` without coercing NoData to `0`; `MultiScaleTerrainRayProvider` separates `LDEC` NoData vs. valid zero vs. feathered zones, preserves `native_resolution_m` distinct from `effective_resolution_m` (`EFFRES`), propagates `uncertainty_spec` (`TOTERR`/`ADJ_ERR`) conservatively, and shares single-open leases across candidate batches via `RealBundleBatchServiceAdapter.calculate_many()`.
- **Fail-closed public posture:** No real NASA files have been downloaded or committed; `POST /api/v1/simulations` remains fail-closed returning HTTP `503`.
