# Phase 2 — Stage A: Post-Merge PR #1 (GitHub PR #49) Forensic Audit

**Audit Date:** 2026-11-11  
**Audited Merge Commit:** `f5b1ac7b5deeaf598c0ee720ee3e08e57d959418` (`feat(simulator,contracts,web): implement G3 real terrain provider, geodesy, validation, acquisition safeguards, and multi-scale integration (#49)`)  
**Squash-Merge Parent (`origin/main` base):** `643b0a29420a136d0b99819d5fe19b677e95745e` (`#48`, G0–G2 governance docs)  
**Exact Audited Range:** `643b0a29420a136d0b99819d5fe19b677e95745e..f5b1ac7b5deeaf598c0ee720ee3e08e57d959418` (`50` files changed, `+8,549 / -97` lines)  
**Parity Verification:** `git diff --stat a78a214 f5b1ac7b5deeaf598c0ee720ee3e08e57d959418` is empty (`origin/main` preserves all PR #49 CodeRabbit fixes).

---

## 1. Executive Verdict

PR #49 established a strong architectural and synthetic verification foundation for Aurora's real-terrain provider, lunar datum separation, fail-closed API posture, and governance metadata propagation. However, **the merged implementation is NOT safe to point at live downloaded NASA rasters as-is**. Concrete gaps remain across repository artifact protection, URL/host allowlisting, missing HTTPS transport and dual-fetch checksum verification, GeoTIFF GeoKey/PDS3 metadata reconciliation, CRS Variant B & unattested-frame classification, provider NoData casting, LDEC `nodata=0` vs. zero-support distinction, effective-resolution preservation, and multi-scale companion/overlap verification.

All findings below are remediated in Phase 2 (Stages C–E) rather than tidying PR #49 retroactively.

---

## 2. Safeguards Verified as Sound

| Area | Verified Module(s) | Audited Evidence |
|---|---|---|
| **Signed elevation, mast height & radial separation** | `services/simulator/src/simulator/geodesy/datum.py`, `services/simulator/src/simulator/horizon/engine.py` | Negative, zero, and positive terrain elevations are validated solely by `R_ref + elevation_datum_m > 0` (`LUNAR_REFERENCE_RADIUS_M = 1_737_400.0`). Observer mast height (`observer_height_m >= 0`) enters separately along `radial_zenith_unit_vector` (`u_hat_Zenith`, explicitly distinct from surface normal `n_hat_surface` and gravity plumb). `_coordinate_datum_elevation_m()` rejects conflicting legacy `height_m` vs. `elevation_datum_m`. |
| **Pole & antimeridian geodesic stepping** | `services/simulator/src/simulator/geodesy/rays.py` | `ray_point_on_sphere()` uses 3D orthonormal ENU tangent vectors on Body 301's unit sphere, avoiding singularities at `-90°` and `±180°`. |
| **Public API fail-closed guard** | `services/simulator/src/simulator/api/main.py` | `GET /api/v1/capabilities` advertises `spice_ephemeris=False, terrain_horizon=False` and `POST /api/v1/simulations` fails closed with HTTP `503`. |
| **Provenance & tier inheritance** | `services/simulator/src/simulator/terrain_adapter/real_service.py`, `multiscale.py` | `aggregate_redistribution_tier()` refuses `PUBLIC_ALLOWED` whenever any source (used or transitive) is non-`NASA_SOLE`, `BLOCKED`, `PRIVATE_RESEARCH_ONLY`, or `CONDITIONAL`, emitting path-free deterministic `bundle_digest_sha256` receipts. |
| **Base-IFD read discipline & lease hygiene** | `services/simulator/src/simulator/terrain_adapter/real_provider.py`, `real_store.py` | Tile cache reads base IFD 0 blocks (`_BaseIfdTileCache`), never overwrites Missing/NoData with zero, checks symlink components (`_check_no_symlinks_under_root`), rejects hardlinks (`st_nlink != 1`), and checks open FD vs. `lstat()` identity before commit. |

---

## 3. Forensic Findings by Severity

### Critical / High (Must Fix in Phase 2 Before Live Acquisition)

1. **`VERIFIED_READONLY_STORE` filesystem immutability assumption (`real_store.py:519-547, 617-659, 803-809`):**
   - `os.O_RDONLY` descriptors and user read-only mode bits (`_try_set_readonly` / `0o444`) do not prevent another process under the same OS user (or administrator) from changing permissions and mutating the file on disk.
   - `VerifiedRealRasterSession.verify_unchanged_before_commit()` checks `os.fstat` / `lstat` (`st_dev`, `st_ino`, `st_size`, `st_mtime_ns`, `st_nlink`), not content SHA-256; same-size in-place overwrites preserving timestamps or coarse FS timestamp resolution would not be caught during commit, and `admit_raster()` calls `VerifiedRealRasterSession(..., verify_sha256_on_open=False)`.
   - *Phase 2 Fix:* Strengthen threat-model controls with explicit immutable-store copy verification option, pre-commit SHA-256 verification policy option, and clearer isolation invariants (`ISOLATED_TEMP_COPY` vs. store-level digest checks).

2. **Repository policy bypass gaps (`scripts/check_repository_policy.py`, `.gitignore`):**
   - `data/verified/` is missing from both `PROTECTED_DIRECTORIES` and `.gitignore`.
   - `PROHIBITED_SUFFIXES` omits archive formats (`.zip`, `.tar`, `.tgz`, `.gz`, `.7z`, `.bz2`, `.xz`) and PDS sidecars/labels (`.lbl`, `.cat`, `.hdr`, `.prj`); checking only `Path(relative).suffix` allows compound names such as `dem.tif.gz` to evade detection.
   - Only `GIT_LFS_POINTER` magic is checked (`violations()` explicitly notes it does not inspect other signatures), allowing renamed binary rasters (`< 1 MiB`) and small restricted PGDA-derived artifacts (`.csv`, `.json`, `.geojson`, `.png`) to bypass size limits, including inside `data/manifests/`.

3. **Acquisition allowlists, transport placeholder, and catalog gaps (`guards.py`, `client.py`, `real_store.py`):**
   - `APPROVED_NASA_HOSTS` (`guards.py:16-27`) omits documented NASA/PDS endpoints (`pds.lroc.im-ldi.com`, `lroc.im-ldi.com`, `pds.mcp.nasa.gov`, `pds.nasa.gov`) while listing `data.lroc.im-ldi.com`; URL traversal segments and scheme/port/userinfo quirks need strict path-prefix rules per archive.
   - `validate_http_response_preflight()` (`guards.py:115-137`) skips HTML/XML soft-404 MIME blocking whenever `expect_binary_raster=False`.
   - `ControlledNasaDownloader` (`client.py`) has no concrete tested HTTPS `HttpTransport` implementation, no retry/backoff or response metadata receipt capture (`final_url`, `ETag`, `Last-Modified`), and no explicitly labelled dual-fetch stability mode for PGDA products lacking upstream SHA-256 checksums.
   - `NASA_LUNAR_PRODUCT_CATALOG` (`real_store.py:86-159`) omits `PGDA-69` illumination variants and `PGDA-90-20M` / `PGDA-90-60M` / `PGDA-90-LPSR` metadata; `validate_product_governance()` (`real_store.py:166-203`) performs raw substring checks against `upper` before normalized keys and lacks suffix-prefix matching for product variants (e.g., `NAC_DTM_SHACKRDGE02`).

4. **CRS empirical reconciliation & PDS3/GeoTIFF metadata gaps (`polar_stereographic.py`, `pds_labels.py`, `inspector.py`, `control.py`):**
   - **Provisional status & unattested frame risk:** `crs_is_compatible_with_south_pole_me()` (`polar_stereographic.py:389-402`) permits `LunarFrameKind.UNSPECIFIED_LUNAR`, omits radius verification on return, and asserts `abs(parsed.scale_factor_k0 - 1.0) <= 1e-9` — which rejects valid off-pole Variant B headers (`lat_ts != -90`). `_detect_frame_kind()` treats `UNSPECIFIED_LUNAR` too close to attested `MOON_ME` downstream.
   - **GeoTIFF GeoKey blind spot:** `inspector.py` reads Rasterio's parsed CRS WKT/tags without exposing raw TIFF GeoKeys (`34735` GeoKeyDirectoryTag, `34736` GeoDoubleParamsTag, `34737` GeoAsciiParamsTag, `33922` ModelTiepointTag, `33550` ModelPixelScaleTag, `34264` ModelTransformationTag) needed to reconcile `Site01` `RasterPixelIsArea` vs. GMT pixel-centered documentation.
   - **PDS3 parser omissions (`pds_labels.py`):** Only converts `<km>`, failing `<km/pixel>`; omits `LINE_PROJECTION_OFFSET`, `SAMPLE_PROJECTION_OFFSET`, `LINE_FIRST_PIXEL`/`LAST_PIXEL`, `SAMPLE_FIRST_PIXEL`/`LAST_PIXEL`, `MAP_PROJECTION_ROTATION`, `MAP_RESOLUTION`, `PROJECTION_LATITUDE_TYPE`, `MISSING_CONSTANT`, `DATA_SET_ID`, `PRODUCT_ID`, and `CORNER_LATITUDE`/`CORNER_LONGITUDE` bounds.
   - **Vacuous control check (`control.py:141-142`):** `verify_declared_raster_bounds_against_projection()` sets `within_tolerance = True` when `expected_corner_lat_lon is None`, allowing unverified bounds checks to appear passing.
   - **Band-role assumption (`inspector.py:91-113`):** `_scan_raster_blocks()` interprets Band 1 of every GeoTIFF as signed height above `LUNAR_REFERENCE_RADIUS_M`, misinterpreting auxiliary LDEC/error/slope/PSR bands.

### Medium (Must Fix in Phase 2 Provider & Multiscale Track)

5. **Direct dtype cast NoData risk (`real_provider.py:110-113`):** `_BaseIfdTileCache._load_tile()` executes `raw.dtype.type(self._raw_nodata)` directly instead of calling shared `source_nodata_mask(raw, self._raw_nodata)`, risking `OverflowError` or wrong sentinel coercion on integer rasters.
6. **PGDA-81 LDEC `nodata=0` masking conflict (`multiscale.py:445-456`):** When an LDEC raster sets `nodata=0`, `RealRasterTerrainProvider` returns `reason="nodata", valid=False`, causing `_sample_runtime()` to skip `ldec_zero_hits` and bypass `LdecSupportPolicy.REJECT_ZERO_SUPPORT`. Additionally, NoData, valid `0`, positive count, and interpolated support are not tracked as distinct states.
7. **Effective resolution overwrites `native_resolution_m` (`multiscale.py:457-462, 603-610`):** `TerrainRaySample.native_resolution_m` receives `eff_res` when an `EFFRES` companion is present, erasing true native pixel spacing.
8. **Companion layer association & overlap validation limits (`compatibility.py`):**
   - `validate_aligned_layers()` rejects any companion raster lacking custom `LAYER_ROLE`/`UNITS` tags (blocking standard untagged NASA `*_toterr.tif`/`*_ERR.TIF`/`LDEC` companions unless re-tagged), without structured filename/product-ID association.
   - `validate_multiscale_overlap()` samples a hardcoded `16×16` axis-aligned floor loop (`(x - c) / a`, ignoring affine rotation/shear, registration overrides, NoData discontinuities, uncertainty/support steps, and emitting thousands of NumPy 2.5 `DeprecationWarning`s on `out=` reads).

---

## 4. Baseline Verification Evidence on Reconciled PR #1 Codebase

* **Command context:** Executed in `services/simulator` on branch `feat/pr2-empirical-nasa-ingestion` (`a9e33a2`, PR #1 squash commit `f5b1ac7` + unmodified 5-file prep commit `3605461`).
* **Repository data policy (`uv run python ../../scripts/check_repository_policy.py`):** Passed (`Repository data policy passed.`).
* **Ruff (`uv run ruff check src tests`):** Passed (`All checks passed!`).
* **Pytest (`uv run pytest -o addopts=""`):** `1,160 passed, 161 skipped in 8.61s` on Windows (Windows symlink/FD POSIX tests and `@pytest.mark.real_data` tests skipped). No live NASA downloads executed; all G3 checks use synthetic fixtures or mocked HTTP responses.

