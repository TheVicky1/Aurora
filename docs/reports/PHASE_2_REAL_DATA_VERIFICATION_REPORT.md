# Aurora Phase 2 — Real-Data Ingestion Readiness & Synthetic Verification Report

**Branch:** `feat/pr2-empirical-nasa-ingestion` (HEAD `a9e33a24dd03f73cef07939578e585628b4a8ec2`, rebased/cherry-picked from `36054611774bdf49f4488602c546a03877bac8b8` onto `origin/main` `f5b1ac7b5deeaf598c0ee720ee3e08e57d959418`)  
**Historical Reference Preserved:** `feat/g3-real-data-verification-prep` at `36054611774bdf49f4488602c546a03877bac8b8`  
**Audit Date:** 2026-11-11  
**Working Tree State:** All Phase 2 implementation changes are unstaged/uncommitted in the local working tree for Project Owner review.

---

## 1. Honest Verification Status Taxonomy

Per Project Owner instructions, Aurora separates engineering verification from empirical NASA payload validation and scientific validation:

| Claim Category | Status on `feat/pr2-empirical-nasa-ingestion` | Evidence / Constraint Basis |
|---|---|---|
| **Implemented (Code & Safeguards)** | **DONE** | Stages C, D, E, G, H, I, J changes and consolidated Phase 2 hardening applied across repository policy, `acquisition`, `geodesy`, `data_validation`, `horizon`, `terrain_adapter`, tests, and docs. |
| **Locally Verified (Windows Synthetic + Mocked)** | **PASSED** | `uv run pytest -ra`, Ruff lint/format, `uv lock --check`, `scripts/check_repository_policy.py`, contract fixtures, `staging.py` CLI (`-W default`), and `apps/web` lint/typecheck/vitest/next-build. |
| **CI Verified on PR #2** | **NOT YET EXECUTED** | No commits pushed, no PR #2 created, and Linux GitHub Actions CI has not run on PR #2 yet. |
| **Verified Against Real NASA Payloads (Stage F)** | **BLOCKED / UNAPPROVED** | Project Owner has not authorized live NASA dataset or SPICE kernel downloads; all 5 `@pytest.mark.real_data` tests auto-skip locally; `data/{raw,normalized,derived,kernels}` contain only `.gitkeep`. |
| **Lunar Coordinate System Status (`MOON_ME`)** | **PROVISIONAL (`provisional=True`)** | `verify_declared_raster_bounds_against_projection()` separates `PARSED` / `INTERNALLY_CONSISTENT` (`NOT_EVALUATED`, `within_tolerance=None`) from `EMPIRICALLY_MATCHED` (`PASS`), which stays unverified against real PGDA/LOLA/NAC headers until Stage F approval. |
| **Public Simulation API (`POST /api/v1/simulations`)** | **FAIL-CLOSED (`HTTP 503`)** | `/api/v1/simulations` returns HTTP `503` (`code="capability_unavailable"`); `/api/v1/capabilities` reports `spice_ephemeris=False`. |
| **Scientifically Validated** | **BLOCKED** | Requires real NASA DEM/SPICE empirical verification (Stage F+) and downstream M4/G5/G6 validation. |

---

## 2. Phase 2 Remediation Summary (Stages C–E)

### Stage C — Repository Governance, Acquisition Hardening & Store Threat Model

1. **Repository Data Policy (`.gitignore`, `.github/CODEOWNERS`, `scripts/check_repository_policy.py`):**
   - Added `data/verified/**` to `.gitignore` and `PROTECTED_DIRECTORIES` alongside `data/raw/`, `data/normalized/`, `data/derived/`, `data/kernels/`, `data/scratch/`, `data/snapshots/`, `data/runtime/`.
   - Expanded `scripts/check_repository_policy.py` to inspect compound suffixes via `Path.suffixes` (`dem.tif.gz`, `.aux.xml`), archives (`PROHIBITED_ARCHIVE_SUFFIXES`), PDS/GIS sidecars (`.lbl`, `.lblx`, `.cat`, `.hdr`, `.prj`, `.geojson`, `.topojson`, `.kml`, `.kmz`, `.gml`, `.tfw`, `.fmt`, `.tab`), scientific binary magic signatures (TIFF/BigTIFF, HDF5/NetCDF, FITS, JP2, NPY/NPZ, SPICE DAF, compressed archives, PNG/JPEG outside `docs/assets/`), PDS3/PDS4/SPICE text headers, and restricted derived JSON/CSV dumps.
   - Mapped `/docs/reports/`, `/services/simulator/src/simulator/acquisition/`, `/services/simulator/src/simulator/terrain_adapter/`, and `/services/simulator/src/simulator/geodesy/` to `@TheVicky1` in `.github/CODEOWNERS`.
2. **URL Governance & HTTPS Transport (`simulator/acquisition/guards.py`, `client.py`):**
   - Added documented NASA/PDS/LROC hosts (`pds.nasa.gov`, `pds.mcp.nasa.gov`, `pds.lroc.im-ldi.com`, `lroc.im-ldi.com`) with narrow per-host path regexes, recursive percent-decoding (`_recursive_unquote`, max 4 passes), credentials/port/backslash/`.`/`..` rejections, universal HTML/XHTML soft-404 blocking, and HTTP 206 `Content-Range` prefix verification.
   - Implemented `UrllibHttpTransport` with TLS default context, per-hop pre-connect redirect validation (`HTTPRedirectHandler` calling `validate_acquisition_url`), bounded retries, HTTP 206 resume, `ChecksumVerificationMode` (`UPSTREAM_PINNED` vs. explicit opt-in `LOCALLY_COMPUTED_DUAL_FETCH`), and `download_with_dual_fetch_stability()` keeping `network_execution_enabled=False` by default.
3. **Catalog & Read-Only Store Hardening (`simulator/terrain_adapter/real_store.py`):**
   - Expanded `NASA_LUNAR_PRODUCT_CATALOG` (`NAC_DTM`, `NAC_DTM_SHACKRDGE02`, `PGDA-104`, `PGDA-78-5M`, `PGDA-81-5M`, `PGDA-78-20M`, `PGDA-90-{20M,30M,40M,60M,80M,120M,240M,LPSR}`, `PGDA-69-{60M-PSR,PSR,60M-VISIB}`, `LOLA-4-GDR-PURE`).
   - Hardened `validate_product_governance()` normalization and prefix matching against non-NASA/blocked IDs (`PGDA-78-CLONES`, `SLDEM2015`, Kaguya, Chandrayaan, Robbins, USGS).
   - Added `verify_sha256_before_commit`, writable-bit drift checks during `verify_unchanged_before_commit()`, and `verify_sha256_on_open=True` default in `VerifiedRealRasterStore.admit_raster()`.

### Stage D — CRS Reconciliation, GeoTIFF IFD-0 GeoKeys & PDS3 Cross-Validation

1. **Polar Stereographic & Control Verification (`simulator/geodesy/polar_stereographic.py`, `control.py`):**
   - Added 6-level `CrsVerificationLevel` (`PARSED`, `SYNTACTICALLY_VALID`, `INTERNALLY_CONSISTENT`, `MATHEMATICALLY_TRANSFORMABLE`, `EMPIRICALLY_MATCHED`, `SCIENTIFICALLY_VALIDATED`).
   - Updated `crs_is_compatible_with_south_pole_me()` to default `allow_unspecified_lunar=False`, validate `expected_radius_m=LUNAR_REFERENCE_RADIUS_M`, and support secant Variant B (`allow_variant_b=True`).
   - Added `independent_polar_stereographic_check()` and updated `verify_declared_raster_bounds_against_projection()` so absent `expected_corner_lat_lon` reports `within_tolerance=None`, `evaluation_status="NOT_EVALUATED"`, `control_points_supplied=False`, and `verification_level="INTERNALLY_CONSISTENT"` instead of vacuously returning `True`.
2. **GeoTIFF IFD-0 GeoKeys, COG & `BandRole` (`simulator/data_validation/{models,inspector,validators,normalization}.py`):**
   - Added pure-Python TIFF/BigTIFF IFD-0 GeoKey reader (`_extract_geotiff_ifd0_keys`) inspecting tags `33550`, `33922`, `34264`, `34735`–`34737`, reconciling `GTRasterTypeGeoKey` against `AREA_OR_POINT`.
   - Added `BandRole` (`ELEVATION`, `SLOPE`, `LDEC`, `UNCERTAINTY`, `EFFRES`, `MASK`, `UNSPECIFIED`) with `check_band_role_dtype()` / `check_band_role_domain()` enforced uniformly in both `validate_raster()` and `StagingValidator` (integer/bool dtype requirement for `MASK`, `[0, 90]` deg for `SLOPE`, `> 0` for `EFFRES`, `>= 0` for `LDEC`/`UNCERTAINTY`/`MASK`, explicit caveats for float `LDEC` and RMS `UNCERTAINTY`, gating physical lunar-radius validation strictly to `BandRole.ELEVATION`).
   - Upgraded `normalize_raster_to_cog()` to write true `LAYOUT=COG` GeoTIFFs with internal overviews (`AVERAGE` for continuous bands; `NEAREST` + integer dtype preservation for `MASK`/`LDEC`).
3. **PDS3 Label Cross-Validation (`simulator/acquisition/pds_labels.py`):**
   - Added `<km/pixel>` scaling, tuple parsing, `OBJECT = IMAGE` vs. `IMAGE_MAP_PROJECTION` block scoping, projection offsets (`LINE/SAMPLE_PROJECTION_OFFSET`), pixel index spans, rotation, `PROJECTION_LATITUDE_TYPE == "PLANETOCENTRIC"`, and `MISSING_CONSTANT` cross-checking against GeoTIFF `nodata`.

### Stage E — Provider NoData, Companion Separation & Multi-Scale Integration

1. **NoData & `BandRole` Provider Safety (`simulator/terrain_adapter/real_provider.py`):**
   - `_BaseIfdTileCache._load_tile()` uses `source_nodata_mask(raw, self._raw_nodata)` so NoData values (including `int16 -32768` or `float32 NaN`) are never coerced to `0.0`.
   - Added `band_role: BandRole = BandRole.ELEVATION` on `RealRasterTerrainProvider` so companion rasters (`LDEC`, `UNCERTAINTY`, `EFFRES`, `MASK`) validate finiteness and non-negative domain instead of lunar radius.
2. **Resolution Separation, Spatial Uncertainty & LDEC Accounting (`simulator/horizon/{models,engine}.py`, `terrain_adapter/{multiscale,real_service}.py`):**
   - Preserved `native_resolution_m` on `TerrainRaySample` / `HorizonDirectionResult` while propagating optional `effective_resolution_m` from `EFFRES` companions separately.
   - Added `uncertainty_spec: RealRasterSourceSpec | None` (`BandRole.UNCERTAINTY`) on `MultiScaleLayerConfig` with RSS annulus blending (`math.hypot(w * u1, (1 - w) * u2)`), `uncertainty_checksum_sha256` on `OrderedSourceProvenance` and `compute_bundle_digest_sha256()`, and `ldec_nodata_samples` distinct from `ldec_zero_support_samples` and `ldec_feathered_samples` on `RealTerrainProvenanceReceipt`.
   - Replaced per-pixel 4,096-loop reads in `validate_multiscale_overlap()` (`compatibility.py`) with bounded inverse-affine window reads (`_sample_window_points`), registration overrides, and `p95_abs_difference_m` diagnostics.
   - Added `calculate_many()` on `RealHorizonApplicationService`, `MultiScaleHorizonApplicationService`, and `RealBundleBatchServiceAdapter` holding one verified session open per batch lease.

---

## 3. Stage G (16-Area Offline Matrix) & Stage H (End-to-End Synthetic Pipeline)

`services/simulator/tests/test_real_data_verification_gate.py` now executes:
- **4 non-marked unit/gate tests** covering CI fail-closed gating, byte totals (`1,760,558,267` B across Stage 1/2/3 manifests), soft-404/LFS/traversal rejection, and synthetic read-only session checks.
- **Stage G 16-area parameterized offline matrix (`test_stage_g_16_area_offline_verification_matrix`):** `G01_stage_manifest_byte_inventory` through `G16_public_api_remains_fail_closed_503`, covering manifest counts (`6/4/3/3`), soft-404/LFS rejection, PGDA clones & unsafe URL blocking, HTTP 206 `Content-Range` checks, mocked dual-fetch + read-only store admission, `Area` vs `Point` GeoTIFF tags, `CrsVerificationLevel` provisional checks, PDS3 `km/pixel` + `PLANETOCENTRIC` cross-validation, `int16 -32768` NoData preservation, `BandRole` domain checks, signed elevation datum (`-2500.0 m`) vs radial distance separation, LDEC NoData/zero/feathered discrimination, `native_resolution_m` vs `effective_resolution_m` & uncertainty propagation, overlap step diagnostics, single-open `calculate_many()` batch receipts (`PRIVATE_RESEARCH_ONLY`, `public_export_allowed=False`), and HTTP `503` verification.
- **Stage H E2E PGDA-Structure Pipeline (`test_stage_h_e2e_synthetic_multiscale_pgda_pipeline_and_api_503`):** Simulates 3 concentric PGDA tiers (`PGDA-78-5M` + `LDEC` + `EFFRES` + `TOTERR`, `PGDA-90-80M`, `PGDA-90-240M`) admitted to a content-addressed `VerifiedRealRasterStore`, blended across conditional cosine seams, executed via `RealBundleBatchServiceAdapter.calculate_many()` (`open_count == 3` across 2 multi-azimuth requests), handed off to `MOON_ME`, and re-verifying HTTP `503` on `/api/v1/simulations`.
- **5 `@pytest.mark.real_data` local-only gates:** All 5 auto-skip in CI and local runs without Owner-approved local NASA files (`4 real_data` single-stage checks + `test_real_data_e2e_staged_pipeline_when_approved`).

---

## 4. Stage I Verification & Performance Measurements

- **Synthetic benchmark (`tests/test_performance_benchmarks_g3.py`):** Passed on synthetic 512×512 (`50 m/px`) + 256×256 (`150 m/px`) local GeoTIFFs (`18,000` samples per `360`-azimuth ray cast), verifying `open_count == 1`, `sha256_check_count == 1`, LRU tile hit ratio `> 0.99`, traced peak heap `< 64 MiB`, multi-scale `open_count == 2`, and 2-worker concurrent execution (`AURORA_RUN_BENCHMARKS=1` optional wall-clock assertions were not enabled; synthetic fixture limitation documented in test docstring).
- **Stage F Status:** Intentionally skipped / unexecuted (no live network calls, no NASA or SPICE files downloaded or staged).
- **Automated Staging Manifest, Step-7 Decision Governance & Regression Verification:** Documented in `docs/data-acquisition/NASA_DATA_STAGING_MANIFEST.md` and implemented in `services/simulator/src/simulator/acquisition/staging.py` (`AutomatedNasaStagingService` + `StagingValidator` + CLI), enforcing structured `Step7DecisionRecord` (`--decision-file`), explicit `--allow-conditional-roi` / `--allow-conditional-zenodo` / `--allow-deferred-spice` flags, signed `receipt_sha256` verification, archive bomb/symlink/hardlink guards, and symlink-safe target containment, verified offline in `tests/test_nasa_automated_staging.py` and `tests/test_phase2_hardening_regressions.py` (including compact GeoJSON & 1 MiB derived-JSON scanning in `scripts/check_repository_policy.py` and `NASA_DATA_STAGING_MANIFEST.md` parity).
- **Exact final test/lint/build command results** are recorded after the final documentation edits in Section 4 of `docs/reports/PHASE_2_PR2_FINAL_DIFF_AUDIT.md` and in the final status summary.

