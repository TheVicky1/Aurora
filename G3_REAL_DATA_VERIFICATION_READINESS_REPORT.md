# AURORA — G3 Real-Data Verification & PR #2 Readiness Report

**Milestone:** M3 — Real Data & Scientific Foundation  
**Phase 1 Baseline Branch / Commit:** `feat/g3-real-terrain-provider` @ `4e7a6df` (based on `origin/main` @ `643b0a2`)  
**Phase 2 Preparation Branch:** `feat/g3-real-data-verification-prep`  
**Operational Posture:** Synthetic-only CI active; no real NASA payloads or SPICE kernels acquired; CRS remains `PROVISIONAL`; public simulation API (`POST /api/v1/simulations`) remains fail-closed `HTTP 503`.

> [!NOTE]
> **Phase 2 Implementation Update (`feat/pr2-empirical-nasa-ingestion`):** The completed offline engineering items from Sections 2, 3, and 6 below (acquisition URL/redirect/archive/receipt hardening, structured Step-7 decision governance, GeoTIFF IFD-0 GeoKeys, PDS3 `.LBL` `<km/pixel>` + `PLANETOCENTRIC` cross-validation, `BandRole` domain/dtype checks, `source_nodata_mask()` preservation, true `LAYOUT=COG` normalization with `NEAREST` categorical resampling, multi-scale overlap/LDEC/EffRes/uncertainty propagation, and `.github/CODEOWNERS` / `check_repository_policy.py` protections) have since been implemented and verified offline with synthetic/mocked suites; see `docs/reports/PHASE_2_REAL_DATA_VERIFICATION_REPORT.md`. PDS4 `.xml` support in `pds_labels.py` remains **pending / deferred** (`pds_labels.py` handles PDS3 `.LBL` labels only). Real NASA payload downloads (`@pytest.mark.real_data`), empirical CRS validation against downloaded NASA headers, and Gate G4 SPICE activation remain **unexecuted / blocked** pending Project Owner Step-7 approvals.

---

## Executive Readiness Summary

- **Acquisition Governance:** `CONDITIONALLY READY — LINUX CI PENDING`. Owner approved `G2-DEC-001..012` (with Option A private-research eligibility for GSFC PGDA Products `78`, `81`, `90`, `69` under `G2-DEC-002` and full public block on PGDA derivatives under `G2-DEC-003`), **but zero real payloads may be downloaded yet** because Phase 1 Linux CI (`ubuntu-24.04`) has not run and **zero** products have completed per-product Step 1–7 intake/legal/quota sign-off under `docs/data-governance/DATA_ACQUISITION_APPROVAL_WORKFLOW.md`.
- **Empirical CRS Status:** **`PROVISIONAL`**. Analytical vs. PROJ checks pass mathematically (`max_forward_error_m < 1e-6`, `max_inverse_latitude_error_deg < 1e-9`), yet empirical NASA header discrepancies (Site01 `unnamed/unknown` citation vs. `Moon (2015) - Sphere / Ocentric / South Polar` on 80m/240m COGs, `D_Moon` on `NAC_DTM_SHACKRDGE02.TIF`, `Moon2000_spole` on `LPSR_85S_060M_201608.TIF`, Site01 `RasterPixelIsArea` vs. GMT pixel-centered documentation, unresolved row direction) and missing PDS3 offset/bound parsing keep CRS unverified against real terrain.
- **Integration Readiness:** Offline PR #2 code and synthetic verification items across URL/host allowlists, PDS3 `.LBL` label cross-validation, unattested/Variant-B CRS gating, NoData masking in `RealRasterTerrainProvider`, `LDEC == 0` vs. `NoData == 0` distinction, companion error/uncertainty layer wiring, overlap diagnostics, and byte-bounded tile caching have been implemented on `feat/pr2-empirical-nasa-ingestion` (see `docs/reports/PHASE_2_REAL_DATA_VERIFICATION_REPORT.md`); PDS4 `.xml` support and live empirical NASA-header verification remain pending.
- **Phase 2 Non-Downloading Harness Prepared Here:** Registered `@pytest.mark.real_data` in `services/simulator/pyproject.toml`, added `services/simulator/src/simulator/acquisition/readiness.py`, and added `services/simulator/tests/test_real_data_verification_gate.py` (which enforces CI fail-closed exclusion, `AURORA_RUN_REAL_DATA=1` opt-in, exact Stage 1/2/3 byte sizes, and fail-closed soft-404/LFS/checksum inspection without downloading any NASA files).

---

## 1. Acquisition Status & Product Approval Matrix

### 1.1 Product Governance Matrix

| Product Family | Canonical G2 ID(s) | Origin & Host(s) | Staged Candidate Assets & Sizes | Current G2 Status | Blocking Gate(s) Before Acquisition |
|---|---|---|---|---|---|
| **PGDA 78** (Targeted 5 m Sites) | `PGDA-78-PRIMARY-DEMS`, `PGDA-78-UNCERTAINTY`, `PGDA-78-XYZI`, `PGDA-78-ROI-ANCILLARY` | NASA GSFC PGDA (`pgda.gsfc.nasa.gov`, `doi:10.1016/j.pss.2020.105119`) | **Stage 1 Site01 (`6` files, `204,906,884 B` / `195.41 MiB`; disk reserve `>= 1.0 GiB`):** `Site01_final_adj_5mpp_surf.tif` (`40,980,810 B`), `_ldec.tif` (`40,980,744 B`), `_toterr.tif` (`40,980,810 B`), `_slp.tif` (`40,980,776 B`), `_slperr.tif` (`40,980,810 B`), `Site01_ROIs.tgz` (`2,934 B`). Note: `Site01_README.txt` returns `HTTP 200` Soft-404 HTML (`3,789 B`). | `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` (`G2-DEC-002` Opt. A) / `ROI` `CONDITIONAL_APPROVAL`; **public export blocked** (`G2-DEC-003` Opt. A) | Linux CI closure condition; `G2-OQ-001` (for any reuse/clarification); per-product Steps 1–7 (`DATA_ACQUISITION_APPROVAL_WORKFLOW.md`) |
| **PGDA 78 Clones** | `PGDA-78-CLONES` | NASA GSFC PGDA (`pgda.gsfc.nasa.gov`) | `100` Monte Carlo realizations/site (`_0001_err.tif`..`_0100_err.tif`) | **EXCLUDED** (`RESEARCH_REQUIRED` / `BLOCKED` by `G2-DEC-005`) | `G2-OQ-002` & explicit future sensitivity study budget |
| **PGDA 81** (South Pole 5 m Mosaic) | `PGDA-81-LDEM-MOSAIC`, `PGDA-81-LDEC-SUPPORT` | NASA GSFC PGDA (`pgda.gsfc.nasa.gov`) | `ldem_87s_5mpp.tif` (`3,543.0 MB` / `3.3 GB`, `-87.5..-90°S`), `ldec_87s_5mpp.tif` (`1,820.0 MB`, `nodata=0`), slope `4.9 GB` | `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` (`G2-DEC-002` Opt. A); public export blocked | Deferred past Stages 1–3 (`D-009`); Linux CI + `G2-OQ-001` / Steps 1–7 |
| **PGDA 90** (Regional & Far-Field COGs) | `PGDA-90-LDEM-LDEC-LDSM`, `PGDA-90-LDRM`, `PGDA-90-LPSR`, `PGDA-90-XYZI`, `PGDA-90-NAC-OVERLAYS` | NASA GSFC PGDA (`pgda.gsfc.nasa.gov`, `doi:10.3847/PSJ/acf3e1`) | **Stage 2 80m (`4` files, `809,853,466 B` / `772.34 MiB`):** `LDEM_80S_80MPP_ADJ.TIF` (`189,158,392 B`), `LDEC_80S_` (`115,657,642 B`), `_EFFRES` (`250,228,467 B`), `_ERR` (`254,808,965 B`).<br>**Stage 3 240m (`3` files, `745,797,917 B` / `711.25 MiB`):** `LDEM_60S_240MPP_ADJ.TIF` (`218,961,039 B`), `_EFFRES` (`259,831,703 B`), `_ERR` (`267,005,175 B`). *(Alternative G0 `40m`/`120m` 5-file subset = `3,456,873,277 B`; `XYZI` = `61 GiB`)* | `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` (`G2-DEC-002` Opt. A); NAC overlays `CONDITIONAL_APPROVAL` | Linux CI + `G2-OQ-001` / Steps 1–7 (`61 GiB` XYZI additionally Step-6 quota-gated); reconcile `80m/240m` vs `40m/120m` manifest choice |
| **PGDA 69** (Illumination / PSR) | `PGDA-69-ILLUM-TIF-COG-2025` | NASA GSFC PGDA (`pgda.gsfc.nasa.gov`, 2025 COG release) | `AVGVISIB_85S_060M_201608.TIF` (`33.9 MB`), `_EARTH.TIF` (`24.8 MB`), `LPSR_85S_060M_201608.TIF` (`656,183 B`, `int16`, `-32768`, verified G0 control digest `e9544c08...`). *(Reject `MIT-EXTRAS-ILLUM-MIRROR`)* | `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` (`G2-DEC-002` Opt. A); public export blocked | Linux CI + Steps 1–7 + add `PGDA-69-*` to `real_store.py` catalog (IFD-0 base-read only) |
| **PGDA 104** (Artemis III 5 m SfS) | `PGDA-104-SFS-ZENODO`, `PGDA-104-INPUT-LINEAGE` | Zenodo `10.5281/zenodo.17954508` v1.0.0 (`zenodo.org`) & PGDA (`pgda.gsfc.nasa.gov`) | `13` `.zip` archives (`~27.2 GB`), 13 original 2022 Artemis III sites | `CONDITIONAL_APPROVAL` (`G2-DEC-007` — `CC-BY-4.0`, Zenodo v1.3 non-military clause) | Resolve `G2-OQ-003` (empty PGDA `rightsList` vs `CC-BY-4.0`), Steps 1–7, zip CRC/ratio check |
| **PDS LOLA GDR** | `LRO-L-LOLA-4-GDR-V1.0-PURE`, `LOLA-PDS-EXTRAS-ILLUM` | NASA PDS Geosciences (`pds-geosciences.wustl.edu`) | Strictly allowlisted `data/lola_gdr/` (and `extras/illumination/`); zero specific `.IMG`/`.LBL` tile pinned yet | `CONDITIONAL_APPROVAL` (`PUBLIC_ALLOWED` `CC0-1.0` once `.LBL` & path verified) | Pin exact tile IDs; enforce `data/lola_gdr/` vs mixed JAXA `sldem2015/` & `browse/lola_gdr/` |
| **LROC NAC DTMs** | `LRO-L-LROC-5-RDR-NAC-DTM` | ASU / Intuitive Machines PDS (`pds.lroc.im-ldi.com`, redirects to `pds.mcp.nasa.gov`) | Allowlisted `DATA/SDP/NAC_DTM/` (verified G0 control sample: `NAC_DTM_SHACKRDGE02.LBL` `3,590 B` + `.TIF` `10,073,090 B`, `2.0 m/px`, nodata `-3.4028e38`) | `CONDITIONAL_APPROVAL` (`PUBLIC_ALLOWED` `CC0-1.0` once `.LBL` & path verified) | Add `pds.lroc.im-ldi.com` & `pds.mcp.nasa.gov` to `guards.py`; enforce `DATA/SDP/NAC_DTM/` vs DLR `WAC_GLD100`/`WAC_CSHADE` |
| **Excluded Non-NASA / Web Datasets** | `SLDEM-2013-2015`, `LROC-RDR-WAC-GLD100-CSHADE`, `LRO-LEND-PDS`, `CHANDRAYAAN1-*`, `LOLA-GDRVIS-BROWSE`, `MIT-EXTRAS-ILLUM-MIRROR`, `LROC-CURATED-WEB-MEDIA`, `NAIF-DSK-LUNAR-SHAPE` | JAXA, DLR, IKI Russia, ISRO, MIT mirror, web media | N/A | **`INELIGIBLE` / `BLOCKED`** (`G2-DEC-001`, `006`, `008`) | Permanently excluded from Aurora inputs |

**Combined Staged NASA Terrain Payload (Stages 1 + 2 + 3):** `13` files = `1,760,558,267 B` (`1.64 GiB`; minimum `>= 6 GiB` free disk headroom required before execution).

### 1.2 Checksum Strategy & Local Git-Ignored Storage Governance

- **No Fabricated or Truncated Checksums:** Truncated hashes printed in early G1/SPICE docs (e.g., `4b91...a12c`, `25a2...b189`) are non-authoritative placeholders and strictly prohibited.
- **PGDA Upstream Checksum Gap:** PGDA Products `78`, `81`, `90`, and `69` publish HTTP `Content-Length` and `Last-Modified` headers without an upstream SHA-256 manifest (`G2-OQ-005` / `G2-RISK-06`). Per `DATA_ACQUISITION_APPROVAL_WORKFLOW.md` Step 9, initial TLS acquisition must perform dual independent stream byte-stability checks, verify `Content-Length` match, inspect magic bytes, and pin full 64-character lowercase SHA-256 digests in tracked `data/manifests/*.json` (`<= 1 MiB`) alongside `ETag` / `Last-Modified`.
- **Empirical Baseline Digests Already Observed in `DATA_DOWNLOAD_AND_EXTRACTION_REPORT.md`:**
  - `NAC_DTM_SHACKRDGE02.LBL` (`3,590 B`): `cd901f773d194e04bdeca2f9b3b33aaae7e5b88d05be16d32d2fd45a97546e72`
  - `NAC_DTM_SHACKRDGE02.TIF` (`10,073,090 B`): `89d19c6ba6b0c987b503cedc3324606d9fd61d522f83db9788d3314c45f80c8a`
  - `LPSR_85S_060M_201608.TIF` (`656,183 B`): `e9544c081dd4e36f079e92bc3a376d0913857a61a4a53c209175c081762de43c`
  - `naif0012.tls` (`5,257 B`): `678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b`
  - `moon_080317.tf` (`21,437 B`): `78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993`
- **Local Directory Lifecycle (`DATA_STORAGE_ACCESS_AND_RETENTION_POLICY.md`):**
  - `.gitignore` excludes `data/{raw,snapshots,normalized,derived,runtime,kernels,scratch,manifests}/**` except `*.json`/`*.jsonl` in `data/manifests/` and `.gitkeep` sentinels; `scripts/check_repository_policy.py` enforces the same boundary against `git ls-files -z` with a `1,048,576 B` ceiling. Currently only zero-byte `.gitkeep` sentinels exist under `data/`.
  - `data/raw/` receives read-only (`0444`) original payloads; `data/snapshots/` isolates execution copies; `data/normalized/` stores verified immutable derivatives (full-res IFD 0 only, never COG overviews, inheriting strictest redistribution tier); `data/derived/` keeps all 10 PGDA-derived output classes blocked publicly under `G2-DEC-003` Option A.

---

## 2. CRS Empirical Verification Status

- **Explicit Status:** **`PROVISIONAL`** across both code and documentation (`CANONICAL_SOUTH_POLE_STERE_SPEC.provisional = True`, `ProvisionalCrsStatus.PROVISIONAL_VARIANT_A`, `DEFAULT_ELEVATION_DATUM_LABEL = "MOON_ME_SPHERE_R1737400M_PROVISIONAL"`, `ObserverBodyFixedState.status = "PROVISIONAL_G3_HANDOFF"`).
- **Configured Variant A Model:** Polar Stereographic south pole (`lat_0 = -90.0°`, `lon_0 = 0.0°`, `k_0 = 1.0`, `x_0 = 0.0 m`, `y_0 = 0.0 m`, sphere `R_ref = 1,737,400.0 m` centered at NAIF Body `301` `MOON_ME` frame `31006`, positive-east `(-180°, +180°]` longitude, radial zenith `u_hat_Zenith` distinct from `n_hat_surface`). Analytical vs. PROJ checks pass `< 1e-6 m` forward and `< 1e-9 deg` inverse, and `Earth`/`EPSG:3032`/`MOON_PA` (`31007`) headers are rejected.

### Empirical Metadata Discrepancies Requiring Verification on Downloaded Payloads

1. **Site01 `AREA_OR_POINT` vs. GMT Pixel-Centered Paradox:** Raw `Site01_final_adj_5mpp_surf.tif` embeds `RasterPixelIsArea` (`tiepoint X = -19,000 m, Y = -4,000 m`, bounds `[-19,000, -3,000] x [-20,000, -4,000] m`, `3,200 x 3,200` at `5 m`), while PGDA documentation describes GMT pixel-registered coordinates — creating a potential half-pixel (`±2.5 m`) ambiguity. Code already supports explicit opt-in `PixelGridGeometry(..., declared_center_tiepoint_override=True)` shifting `(col, row)` by `+0.5`, **but raw GeoTIFF GeoKeys (`GTRasterTypeGeoKey = 1025`, `ModelTiepointTag = 33922`, `ModelPixelScaleTag = 33550`) are not yet inspected**, and `PixelGridGeometry` does not use `PixelRegistration.POINT` unless the override flag is explicitly set.
2. **Site01 Row Orientation & Citation Mismatch:** Row direction (`+Y` vs `-Y` storage order) is flagged **`unresolved`** pending full local file readback. Site01 embeds `unnamed/unknown` GCS/datum/ellipsoid strings (GeoTIFF method key `15`), whereas 2023 `PGDA-90` COGs cite `Moon (2015) - Sphere / Ocentric / South Polar` (matching Site01 GeoDouble SHA-256), `NAC_DTM_SHACKRDGE02.TIF` cites `D_Moon` / `Moon_polarRadius`, and `LPSR_85S_060M_201608.TIF` cites `D_Moon_2000` / `Moon_2000_IAU_IAG`.
3. **Code Bugs Uncovered by WS3 Audit:**
   - `parse_lunar_polar_stereographic_crs()` and `crs_is_compatible_with_south_pole_me()` (`polar_stereographic.py:260,360`) treat `LunarFrameKind.UNSPECIFIED_LUNAR` identically to attested `MOON_ME` without surfacing an unattested warning/flag.
   - `crs_is_compatible_with_south_pole_me()` (`polar_stereographic.py:362`) enforces `abs(k0 - 1.0) <= 1e-9`, rejecting valid Variant B headers with off-pole standard parallels (`lat_ts = -70/-75/-78`).
   - `pds_labels.py` omits `LINE_PROJECTION_OFFSET`, `SAMPLE_PROJECTION_OFFSET`, `PROJECTION_LATITUDE_TYPE`, corner bounds (`MAXIMUM_LATITUDE`, `MINIMUM_LATITUDE`, `EASTERNMOST_LONGITUDE`, `WESTERNMOST_LONGITUDE`), `MISSING_CONSTANT` vs. `ds.nodata` checks, `DATA_SET_ID`/`PRODUCT_ID` lineage checks, `<km/pixel>` scaling (`54-61` only parses `"<km>"`), and PDS4 `.xml` support.
   - `control.py:114-151` returns `within_tolerance=True` vacuously when `expected_corner_lat_lon=None` and assumes two rectangular corners, failing for pole-centered circular caps (`ldem_87s_*`, `LDEM_80S_*`, `LDEM_60S_*`).
4. **DE421 FK/PCK & Control-Point Procedure Pending:** Historical DE421 kernels (`naif0012.tls`, `moon_080317.tf`, `moon_pa_de421_1900-2050.bpc`, `de421.bsp`) are not yet downloaded/staged (final kernel approval deferred to Gate G4 under `G2-DEC-011`). Empirical NASA corner-bound (`<= 1e-3 m` / `1e-6 deg`), 4-corner/interior GCP readback, and DE421 SPICE rotation orthogonality (`||R*R^T - I|| < 1.0e-14`) remain to be executed once payloads arrive.

---

## 3. Real-Data Integration Validation Status (12 Areas)

| # | Validation Area | Current Synthetic G3 Coverage | Empirical Real-Data Gap & Code Findings |
|---|---|---|---|
| 1 | **Ingestion (Guards, PDS, BigTIFF/COG)** | HTTPS allowlist/denylist, mock HTTP 206 resume, soft-404 HTML, LFS pointer, zip-slip, PDS3 `.LBL`, small tiled BigTIFF (`test_acquisition_safeguards.py`, `S23`) | Zero PGDA downloads executed; `pds.lroc.im-ldi.com` & `pds.mcp.nasa.gov` missing in `guards.py`; Rasterio does not verify COG HTTP byte/overview order (`GEOTIFF_BIGTIFF_COG_SUPPORT.md`); ESRI shapefile sidecars (`LPSR`) unchecked; `VerifiedRealRasterSession.open()` uses `inspect_content=False`. |
| 2 | **CRS & Geodetic Frame** | Variant A/B math vs. PROJ (`< 1e-6 m`), Earth/`MOON_PA`/ellipsoid rejection (`test_geodesy_and_datum.py`, `S01`–`S03`) | `UNSPECIFIED_LUNAR` silently passes `MOON_ME` check; `crs_is_compatible_with_south_pole_me()` breaks for `k0 != 1`; no `LINE_PROJECTION_OFFSET`/corner-bound verification; all 5 catalogued products marked SPICE alignment `UNRESOLVED`. |
| 3 | **Native NoData & Numeric Integrity** | `float32` `-9999`/`-3.4e38`, all-NoData `UNKNOWN`, `R_ref + z <= 0` guard, `source_nodata_mask()` (`test_real_terrain_adapter.py`, `S04`, `S09`, `S13`) | **`real_provider.py:110` uses `raw.dtype.type(self._raw_nodata)` instead of `source_nodata_mask()`**, risking wrap/overflow on real `int16`/`uint8` or `nodata=0`; real `-3.4028226550889045e+38` (`NAC_DTM`) and `-32768` (`LPSR`/`PGDA-69`) untested in ray provider. |
| 4 | **Area vs. Point Registration** | Synthetic `Area`/`Point`, `declared_center_tiepoint_override=True`, `UNKNOWN` rejection (`test_geodesy_and_datum.py`, `S06`) | Site01 `RasterPixelIsArea` vs. GMT pixel-center conflict unresolved on real rasters; raw TIFF GeoKeys (`1025`/`33922`/`33550`) not extracted; `PixelRegistration.POINT` without override flag behaves identically to `AREA`. |
| 5 | **LDEC Support Semantics** | Synthetic `ldec=4.0` + `0.0` strip under `SamplingMode.NEAREST` & `REJECT_ZERO_SUPPORT` (`test_multiscale_terrain_provider.py`, `S21`) | **Bug on `PGDA-81` (`nodata=0`)**: `real_provider.py` maps `0` to `NaN` (`valid=False`), causing `multiscale.py:416` to skip `ldec_zero_hits` under `REJECT_ZERO_SUPPORT`. Non-integer blended overlap counts (`97` sub-fields) and ~90% interpolated Site01 behavior untested empirically; must preserve caveat that LDEC is return count, not definitive interpolation proof. |
| 6 | **EffRes vs. Nominal Spacing** | Constant `12.5` `effres` synthetic test (`test_multiscale_terrain_provider.py`, `S21`) | Spatially varying real `PGDA-90` `_EFFRES.TIF` (`~120 m` at pole degrading to `> 1.5–2 km` near `-60°S`) untested; `multiscale.py:576` overwrites `TerrainRaySample.native_resolution_m` with `eff_res` instead of storing nominal vs. effective resolution distinctly. |
| 7 | **Multi-Scale Selection** | Tier cutoffs (`400/800/1500 m` on synthetic `50/100/200 m`), NoData/OOB fallback, `-87.5°S` `PGDA-81` gate (`S18`, `S19`) | Real 13-region (2022) / 9-region (2024) intersections (especially `Haworth` partial ~40% `-87.5°S` seam) and `5 km / 25 km / 120 km` vs. `5 km / 100 km / >100 km` band sensitivity untested; `PGDA-69-*`, `PGDA-90-20M`, `PGDA-90-LPSR` missing in `real_store.py`. |
| 8 | **Overlap & Coverage Diagnostics** | `validate_multiscale` structural check & `validate_multiscale_overlap` on constant flat synthetic grids (`test_data_validation_g3.py`, `S14`, `S20`) | `validate_multiscale_overlap()` only probes `16 x 16` (`256`) nearest-floor points without `declared_center_tiepoint_override`, lacks quantile/std-dev/NoData-mismatch/annulus metrics and angular impact `delta_h / s`, and rejects legitimate steep crater differences `> 5.0 m` identically to systematic vertical datum bias. |
| 9 | **Seam / Step Limits** | `CONDITIONAL_COSINE_ANNULUS` (`delta=200 m`, `max_blend_step_m=5 m`) & cliff rejection (`S20`) | Empirical vertical step distributions at real `5 km` and `25/100 km` transitions untested; default `UNBLENDED_EXPLICIT` skips `_validate_all_adjacent_tier_overlaps()` (`multiscale.py:331-332`); `multiscale.py:577` drops coarse uncertainty inside blended annuli. |
| 10 | **Provenance Propagation** | Strictest G2 inheritance, path redaction, `bundle_digest_sha256`, M2 batch parity (`test_workstream_e_integration.py`, `S22`) | Real `data/manifests/*.json` -> `CandidateExecutionProvenance` still drops `ldec_spec`/`effres_spec` digests, per-seam details (`SeamTransitionRecord`), cache/open counts, and `observer_body_fixed_frame`; `validate_aligned_layers` rejects untagged NASA `_toterr`/`_ERR` layers lacking `LAYER_ROLE`/`UNITS`. |
| 11 | **Snapshot Integrity & Concurrency** | `VERIFIED_READONLY_STORE`, `st_nlink != 1` hardlink block, mid-run mutation detection, `ISOLATED_TEMP_COPY` 2-worker cleanup (`S12`, `S16`, `S17`) | Multi-GB (`195 MiB`–`3.5 GiB`) `ISOLATED_TEMP_COPY` disk/time overhead and Linux POSIX/symlink parity untested; `RealBundleBatchServiceAdapter` re-opens and re-hashes bundles per candidate when `multiscale_service=None` (`real_service.py:397-405`). |
| 12 | **Failure Behavior** | Fail-closed `HTTP 503`, shared integrity `ABORTED`/`BLOCKED`, soft-404, non-lunar CRS, seam cliffs (`S22`, `S23`) | Live failure behavior on corrupt interior compressed COG tiles (`inspect_content=False`), untagged NASA error TIFFs, and overview-IFD misuse (`PGDA-69`/`PGDA-90-LDRM`) untested against actual NASA files. |

### Documented Resource, Cache, and Benchmark Budgets (Synthetic Baseline Only)

- Zero real-data runtime timings exist yet. Synthetic benchmarks (`services/simulator/tests/test_performance_benchmarks_g3.py`, `512 x 512` `~1 MiB` local GeoTIFFs, 360 azimuths x 50 samples) check `hit_ratio > 0.99`, peak `tracemalloc < 64 MiB`, single-tier `< 10.0 s`, provenance `< 50.0 ms`, multi-scale/2-worker `< 15.0 s`.
- Architectural production budgets (`DATA_ACQUISITION_ARCHITECTURE.md`, `DATA_STORAGE_AND_VERSIONING_DESIGN.md`): `4 MiB` download streaming chunks (`< 20 MiB` RAM); `GDAL_CACHEMAX=512MB`, `VSI_CACHE=TRUE`, byte-bounded `AURORA_TILE_CACHE_MB` default `1,024 MiB` (`real_provider.py` currently uses fixed `max_cached_tiles=32` count rather than byte budget), `AURORA_MAX_DERIVED_GB=20 GB`, and `max_concurrent_calculations <= 2`.

---

## 4. Test Results & Evidence References

- **Phase 1 Baseline Commit (`feat/g3-real-terrain-provider` @ `4e7a6df`):**
  - Windows full Python test suite: **`1,150 passed, 157 skipped`** (`4` Windows symlink/permission skips + `153` POSIX-specific descriptor/pipe/fork tests requiring Linux verification).
  - Web quality suite: lint, typecheck, production build, and **`14 passed`** frontend tests.
  - Tooling & policy checks: `ruff`, `uv lock --check`, `scripts/check_repository_policy.py`, `git diff --check` passed.
  - Tracked G3 code/test/doc files committed in PR #1: `50` files (`docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md` kept excluded/untracked).
- **Phase 2 Readiness Preparation Added on `feat/g3-real-data-verification-prep`:**
  - `services/simulator/pyproject.toml` (registered `real_data` pytest marker).
  - `services/simulator/src/simulator/acquisition/readiness.py` & `services/simulator/src/simulator/acquisition/__init__.py` (non-downloading staging manifest expectations and fail-closed file inspection).
  - `services/simulator/tests/test_real_data_verification_gate.py` (`4` deterministic synthetic unit tests covering CI fail-closed guard, `AURORA_RUN_REAL_DATA=1` opt-in, exact Stage 1/2/3 byte totals = `1,760,558,267 B`, soft-404/LFS/size/hash/traversal rejection, and header/readonly-session helper execution + `4` `@pytest.mark.real_data` gated skeleton tests that auto-skip cleanly when disabled/absent).
- **Phase 2 Validation Observed on Windows:** `git diff --check`, `scripts/check_repository_policy.py` (`Repository data policy passed.`), `ruff check src tests` (`All checks passed!`), `ruff format --check src tests` (`91 files already formatted`), and `uv run --directory services/simulator pytest -ra` (**`1,154 passed, 161 skipped`**: the `157` Windows POSIX/symlink skips + `4` disabled `@pytest.mark.real_data` skips).

---

## 5. Remaining Governance & Scientific Blockers

1. **Phase 1 PR #1 & Mandatory Linux CI Closure Condition (`G2-DEC-012`):** PR #1 (`https://github.com/TheVicky1/Aurora/pull/new/feat/g3-real-terrain-provider`) must be opened by the Project Owner (`gh` CLI is unauthenticated locally and CI workflows only trigger on `pull_request`/`push` to `main` or `workflow_dispatch`), and `.github/workflows/quality.yml` (`ubuntu-24.04` / `Simulator quality (Python 3.12)`) must execute and pass all `157` Windows-skipped POSIX tests.
2. **Per-Product Acquisition Gate (`Steps 1–7` of `DATA_ACQUISITION_APPROVAL_WORKFLOW.md`):** Zero products currently have signed Step 1–7 acquisition tickets. No downloads may begin until each target dataset clears origin verification, reuse/private-research sign-off, Step 6 disk/band quota approval (explicit for `61 GiB` `P90 XYZI`), and Owner authorization.
3. **Unresolved G2 Open Questions (`G2_OPEN_QUESTIONS_AND_PERMISSION_REQUESTS.md`):**
   - `G2-OQ-001` (`UNSENT DRAFT`): PGDA `78`/`81`/`90`/`69` redistribution & derivative clarity (keep `G2-DEC-003` Option A public block enforced).
   - `G2-OQ-002` (`UNSENT DRAFT`): `PGDA-78-CLONES` methodology (`G2-DEC-005` keeps clones excluded).
   - `G2-OQ-003` (`OPEN`): PGDA 104 Zenodo `CC-BY-4.0` + v1.3 non-military clause vs. empty PGDA `rightsList: []` (`G2-DEC-007`).
   - `G2-OQ-004` (`BYPASSED FOR PDS-ONLY` by `G2-DEC-008`), `G2-OQ-005` (`MITIGATED` by local SHA-256 dual-fetch pinning), `G2-OQ-006` (`HUMAN CHECK REQUIRED` on JPL `HTTP 403` policy), `G2-OQ-007` (pre-public NASA brand compliance), `G2-OQ-008` (`OPEN` permanent multi-owner `.github/CODEOWNERS` handles).
4. **Scientific / Operational Holds:** CRS remains `PROVISIONAL` (`G2-DEC-011`); DE421 SPICE baseline awaits Gate G4 validation; `POST /api/v1/simulations` remains fail-closed `HTTP 503` (never serving PGDA derivatives or real NASA products publicly).

---

## 6. Historical PR #2 Scoping Baseline *(Completed Offline Items Implemented on `feat/pr2-empirical-nasa-ingestion` / PR #50)*

*(Historical Phase 1 scoping record: items originally staged on `feat/g3-real-data-verification-prep` — `real_data` pytest marker + `readiness.py` non-downloading staging preflight + `test_real_data_verification_gate.py` skeleton — together with the completed Phase 2 offline items listed below have since been implemented on `feat/pr2-empirical-nasa-ingestion` for PR #50. Exception: `pds_labels.py` currently parses PDS3 `.LBL` labels only, so PDS4 `.xml` support remains **pending / deferred**, and real NASA downloads/empirical CRS verification remain **unexecuted**. See `docs/reports/PHASE_2_REAL_DATA_VERIFICATION_REPORT.md` for current status.)*

1. **Acquisition Host, Allowlist, Label & Dual-Fetch Fixes (`acquisition/`):**
   - `guards.py`: Add `pds.lroc.im-ldi.com`, `pds.mcp.nasa.gov`, `pds.nasa.gov`, and `/data/`-restricted `www.lroc.asu.edu` / `lroc.im-ldi.com`; fix `wms.lroc.asu.edu/lroc/view_rdr_product/` rule; add PDS positive path allowlists (`data/lola_gdr/`, `extras/illumination/`, `DATA/SDP/NAC_DTM/`); expand denylist (`browse/lola_gdr`, `gdrvis`, `browinfo`, `sldem`, `/gld100`, `lrolen_`, `lro-l-lend`, `/lend/`, `bistatic`, `atlases/psr`, `selene`, `_0001_err`); enforce soft-404 check even when `expect_binary_raster=False` and add zip/tar symlink + CRC + compression-ratio guards.
   - `client.py`: Add a concrete TLS 1.3 `HttpTransport` (HTTP 206 resume, `429`/`503` backoff, `<= 2` per-domain concurrency, `Content-Length` match, `ETag`/`Last-Modified` capture, `0444` commit chmod), signature-aware non-TIFF validation (`.zip`, `.tgz`, `.lbl`, `.img`, `.tf`, `.tls`, `.bpc`, `.bsp`), and dual-fetch initial SHA-256 pinning workflow for PGDA/NAIF assets lacking upstream checksums.
   - `pds_labels.py`: Fix `<km/pixel>` bug in `_parse_numeric_scalar`; parse and verify `LINE_PROJECTION_OFFSET`, `SAMPLE_PROJECTION_OFFSET`, `PROJECTION_LATITUDE_TYPE` (`PLANETOCENTRIC`), lat/lon bounds (`MAXIMUM_LATITUDE`, `MINIMUM_LATITUDE`, `EASTERNMOST_LONGITUDE`, `WESTERNMOST_LONGITUDE`), `MISSING_CONSTANT` vs. `ds.nodata`, Variant B standard parallel, and `DATA_SET_ID`/`PRODUCT_ID`/`PRODUCER_INSTITUTION_NAME`; PDS4 `.xml` support remains **pending / deferred** (`pds_labels.py` handles PDS3 `.LBL` labels only).
2. **Geodesy, GeoKey Inspection & Empirical CRS Verification (`geodesy/`, `data_validation/`):**
   - `inspector.py`: Extract raw TIFF GeoKeys/tags (`GTRasterTypeGeoKey` = `1025`, `ModelTiepointTag` = `33922`, `ModelPixelScaleTag` = `33550`), remove unconditional Band-1 elevation assumption (`R_ref + z`), and add windowed sampling metrics for multi-GB rasters.
   - `polar_stereographic.py`: Distinguish attested `MOON_ME` vs. unattested `UNSPECIFIED_LUNAR` explicitly; fix `crs_is_compatible_with_south_pole_me()` so valid off-pole Variant B (`k0 != 1.0`) passes; inspect WKT2 axes/meridian metadata; ensure `PixelGridGeometry` reconciles explicit center-tiepoint offsets cleanly.
   - `control.py`: Fix vacuous `expected_corner_lat_lon=None` pass; support 4-corner/annulus polar-cap bounds and optional tiepoint override; add deterministic real-NASA control-point verification harness.
3. **Catalog, Provider, Companion Layers, Overlap & Provenance (`terrain_adapter/`, `data_validation/`, `candidate_analysis/`):**
   - `real_store.py` & `manifests.py`: Add `PGDA-69-SOLAR`, `PGDA-69-EARTH`, `PGDA-69-PSR`, `PGDA-90-20M`, `PGDA-90-LPSR`; fix `validate_product_governance()` lookup (`normalized` vs. `upper`), block unknown/excluded IDs from claiming `PUBLIC_ALLOWED` by default, add `PGDA-90` latitude bounds, enforce `validate_product_governance()` inside `validate_manifest()`, and verify band count `== 1` plus pixel squareness/resolution consistency.
   - `real_provider.py`: Replace `raw.dtype.type(self._raw_nodata)` with `source_nodata_mask(raw, self._raw_nodata)` prior to `float64` casting; avoid elevation-radius rejection on `LDEC`/`EFFRES` layers; support byte-bounded tile caching (`AURORA_TILE_CACHE_MB`) and fix single-source `used_in_profile` counting before `outside_bilinear_hull`.
   - `multiscale.py` & `real_service.py` & `orchestration.py`: Distinguish `LDEC == 0` vs. `LDEC NoData == 0` (`PGDA-81` `ldec_87s_5mpp`); preserve separate nominal spacing vs. effective resolution (`EFFRES`); attach per-pixel elevation-uncertainty companion layers (`*_toterr.tif`, `*_ADJ_ERR.TIF`); validate intra-tier companion geometry and cross-tier overlaps even under `UNBLENDED_EXPLICIT`; avoid per-candidate multi-GB re-hashing in `RealBundleBatchServiceAdapter`; propagate full seam/`LDEC`/`EFFRES` provenance into `CandidateExecutionProvenance`.
   - `compatibility.py` & `normalization.py` & `pipeline.py`: Make `validate_aligned_layers()` handle untagged NASA companion GeoTIFFs safely; upgrade `validate_multiscale_overlap()` beyond `16 x 16` nearest-floor to support annulus/quantile/NoData-mismatch diagnostics separating systematic datum bias from steep local crater relief; preserve native integer dtypes (`int16` `LPSR`/`LDEC`) and produce real tiled COGs with base-IFD controls in `normalize_raster_to_cog()`; validate `effective_resolution_dataset_id` in `pipeline.py`.
4. **CI Isolation Status (`.github/workflows/quality.yml`):**
   - `.github/workflows/quality.yml` runs `uv run pytest -ra`; `@pytest.mark.real_data` tests automatically skip when `CI` is set or `AURORA_RUN_REAL_DATA != 1` (enforced by `test_real_data_verification_gate.py`), preserving full test discovery on CI while keeping `scripts/check_repository_policy.py` active.

---

## 7. Proposed Scope for PR #2

- **In Scope:**
  1. Implementing all verified PR #2 code, catalog, PDS label, GeoKey/tiepoint, NoData/LDEC/EffRes/Err, overlap-diagnostic, and CI isolation fixes listed in Section 6.
  2. Executing controlled private download and cryptographic verification (Steps 8–15) of Stage 1 (`Site01`), G0 control samples (`NAC_DTM_SHACKRDGE02`, `LPSR_85S_060M_201608`), Stage 2 (`PGDA-90 80m`), and Stage 3 (`PGDA-90 240m`) **only after** Step 1–7 tickets and Linux CI pass.
  3. Generating git-tracked metadata-only provenance manifests (`data/manifests/*.json`) pinning exact observed SHA-256 digests and HTTP headers, and running `AURORA_RUN_REAL_DATA=1 uv run pytest -m real_data -ra` locally to empirically reconcile `Site01` tiepoint/row conventions, bounds/GCP residuals, `LDEC`/`EFFRES`/`*ERR` behavior, and multi-scale seams.
  4. Documenting empirical CRS verification findings (removing `PROVISIONAL` only for explicitly verified products once all GCP/PDS checks pass).
- **Out of Scope:** Enabling public simulation endpoints (`HTTP 503` remains active), exporting or hosting PGDA derivatives publicly (`G2-DEC-003`), ingesting `PGDA-78-CLONES`, committing binary rasters or SPICE kernels to Git, or final Gate G4 DE421 SPICE production baseline certification.

---

## 8. Proposed PR #2 Title and Description

### Proposed Title

`feat(simulator): PR #2 empirical NASA terrain ingestion, CRS reconciliation & real-data verification`

### Proposed Description

```markdown
## Summary
Executes Milestone M3 Gate G3 PR #2: completes code readiness fixes discovered during G3 diff & architecture audits, verifies local git-ignored NASA LOLA/PGDA/LROC sample rasters via the `@pytest.mark.real_data` verification suite, and records empirical CRS/tiepoint/overlap findings in metadata-only `data/manifests/*.json`.

### Key Changes
- **Acquisition & Catalog Hardening:** Adds `pds.lroc.im-ldi.com`, `pds.mcp.nasa.gov`, and `pds.nasa.gov` with PDS path allowlists and expanded third-party denylists in `guards.py`; registers `PGDA-69-*`, `PGDA-90-20M`, and `PGDA-90-LPSR` and fixes catalog ID normalization in `real_store.py`; adds concrete TLS streaming transport with dual-fetch SHA-256 pinning support in `client.py`.
- **Empirical CRS & PDS Verification:** Fixes `<km/pixel>` scaling and adds `LINE_PROJECTION_OFFSET`, `SAMPLE_PROJECTION_OFFSET`, `PROJECTION_LATITUDE_TYPE`, corner bounds, and `DATA_SET_ID` verification in `pds_labels.py` (PDS3 `.LBL` implemented; PDS4 `.xml` remains pending/deferred); extracts GeoTIFF `GTRasterTypeGeoKey`/`ModelTiepointTag`/`ModelPixelScaleTag` in `inspector.py`; distinguishes unattested `UNSPECIFIED_LUNAR` vs. attested `MOON_ME` and fixes Variant B compatibility in `polar_stereographic.py`; replaces vacuous corner checks in `control.py`.
- **Multi-Scale Real-Data Semantics:** Switches `real_provider.py` to `source_nodata_mask()` prior to numeric widening; preserves `PGDA-81` `nodata=0` vs. `LDEC==0` semantics, separates `EFFRES` from nominal spacing, wires per-pixel elevation error companion layers (`*_toterr.tif`/`*_ADJ_ERR.TIF`), and expands overlap diagnostics in `multiscale.py` and `compatibility.py`.
- **CI Isolation & Local Verification:** Configures `.github/workflows/quality.yml` to run synthetic-only CI (`-m "not real_data"`) while verifying staged private assets locally via `AURORA_RUN_REAL_DATA=1 uv run pytest -m real_data -ra` and committing metadata-only `data/manifests/*.json`.

### Governance & Safety Invariants Preserved
- Zero binary terrain files, archives, or SPICE kernels tracked in Git (`check_repository_policy.py` passes).
- Public API simulation endpoint remains fail-closed `HTTP 503`; PGDA derivatives remain blocked from public export under `G2-DEC-003` Option A.
- Non-NASA datasets (`SLDEM2015`, `WAC_GLD100`, `LEND`, Chandrayaan, `PGDA-78-CLONES`) remain strictly excluded.
```

---

## 9. Exact Files Expected to Change in PR #2

- `.github/workflows/quality.yml`
- `services/simulator/src/simulator/acquisition/guards.py`
- `services/simulator/src/simulator/acquisition/client.py`
- `services/simulator/src/simulator/acquisition/pds_labels.py`
- `services/simulator/src/simulator/acquisition/readiness.py` *(already added on readiness prep branch; update with pinned manifest cross-checks)*
- `services/simulator/src/simulator/data_validation/compatibility.py`
- `services/simulator/src/simulator/data_validation/inspector.py`
- `services/simulator/src/simulator/data_validation/manifests.py`
- `services/simulator/src/simulator/data_validation/normalization.py`
- `services/simulator/src/simulator/data_validation/pipeline.py`
- `services/simulator/src/simulator/geodesy/control.py`
- `services/simulator/src/simulator/geodesy/polar_stereographic.py`
- `services/simulator/src/simulator/terrain_adapter/real_store.py`
- `services/simulator/src/simulator/terrain_adapter/real_provider.py`
- `services/simulator/src/simulator/terrain_adapter/multiscale.py`
- `services/simulator/src/simulator/terrain_adapter/real_service.py`
- `services/simulator/src/simulator/candidate_analysis/orchestration.py`
- `services/simulator/tests/test_acquisition_safeguards.py`
- `services/simulator/tests/test_geodesy_and_datum.py`
- `services/simulator/tests/test_data_validation_g3.py`
- `services/simulator/tests/test_real_terrain_adapter.py`
- `services/simulator/tests/test_multiscale_terrain_provider.py`
- `services/simulator/tests/test_real_data_verification_gate.py` *(expand `@pytest.mark.real_data` assertions once payloads land)*
- `data/manifests/*.json` *(new tracked metadata-only SHA-256 & provenance manifests `<= 1 MiB`; zero binary payloads in `data/raw`)*
- `docs/data/LOLA_COORDINATE_REFERENCE.md` & `docs/data/LOLA_PROPOSED_DOWNLOAD_MANIFEST.md` *(empirical reconciliation status & verified SHA-256 digests)*

---

## 10. Dependencies and Recommended Execution Order

1. **Owner opens Phase 1 PR #1 & confirms green Linux CI (`G2-DEC-012`):** Open `https://github.com/TheVicky1/Aurora/pull/new/feat/g3-real-terrain-provider` against `main`, observe `Simulator quality (Python 3.12)` on `ubuntu-24.04` pass all `157` Windows-skipped POSIX tests (fixing any CI issue on PR #1 branch before merging), and merge PR #1 cleanly.
2. **Rebase / Branch PR #2 from updated `main`:** Bring `feat/g3-real-data-verification-prep` onto merged `main`.
3. **Complete Pre-Acquisition Intake Tickets (`Steps 1–7`):** Issue and sign Step 1–7 tickets for Stage 1 (`Site01`), G0 controls (`NAC_DTM_SHACKRDGE02`, `LPSR_85S_060M_201608`), Stage 2 (`PGDA-90 80m`), and Stage 3 (`PGDA-90 240m`); resolve `G2-OQ-008` permanent CODEOWNERS separately as governance schedule permits.
4. **Land Code & Test Prerequisites First:** Apply the Section 6 code changes (`guards.py`, `pds_labels.py`, `inspector.py`, `polar_stereographic.py`, `control.py`, `real_store.py`, `real_provider.py`, `multiscale.py`, `compatibility.py`, `normalization.py`, `.github/workflows/quality.yml`) and expand synthetic regression tests.
5. **Execute Staged Controlled Acquisition (`Steps 8–15`):** Acquire Stage 1 + control samples first (`~206 MiB`), verify dual-stream SHA-256 + GeoKey/tiepoint/corner-bound readback via `AURORA_RUN_REAL_DATA=1 uv run pytest -m real_data -ra`, commit metadata-only `data/manifests/*.json`, then stage and verify Stage 2 (`80 m`, `772.34 MiB`) and Stage 3 (`240 m`, `711.25 MiB`) multi-scale overlap & seam behavior.
6. **Publish Empirical Verification Evidence & Open PR #2:** Update CRS reconciliation records, run complete local synthetic + `real_data` suites + `check_repository_policy.py` + web checks, and submit PR #2 cleanly to `main`.
