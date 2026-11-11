# Aurora Phase 2 — PR #2 Pre-Review Diff & Repository Audit

**Branch:** `feat/pr2-empirical-nasa-ingestion`  
**HEAD Commit:** `a9e33a24dd03f73cef07939578e585628b4a8ec2` (cherry-pick of prep commit `36054611774bdf49f4488602c546a03877bac8b8` onto `origin/main` `f5b1ac7b5deeaf598c0ee720ee3e08e57d959418`)  
**Upstream Base (`origin/main` & `main`):** `f5b1ac7b5deeaf598c0ee720ee3e08e57d959418`  
**Preserved Historical Branch:** `feat/g3-real-data-verification-prep` at `36054611774bdf49f4488602c546a03877bac8b8`  
**Audit Posture:** Unstaged/uncommitted working tree ready for Project Owner review prior to any `git add`/`commit`/`push`.

---

## 1. Diff Scope & Exclusion Hygiene

1. **Committed delta over `origin/main` (`a9e33a24`):**
   - 5 prep files carried from `36054611`: `G3_REAL_DATA_VERIFICATION_READINESS_REPORT.md`, `services/simulator/pyproject.toml`, `services/simulator/src/simulator/acquisition/__init__.py`, `services/simulator/src/simulator/acquisition/readiness.py`, `services/simulator/tests/test_real_data_verification_gate.py`.
2. **Uncommitted working-tree modifications vs `HEAD` (`git diff --stat`):**
   - **38 modified tracked files** (`4,549` insertions / `406` deletions vs `HEAD`; combined tracked delta `origin/main..working_tree` = **39 files changed, `5,325` insertions / `394` deletions**):
     - Governance, docs & policy (`9` tracked files): `.github/CODEOWNERS`, `.gitignore`, `G3_REAL_DATA_VERIFICATION_READINESS_REPORT.md`, `docs/architecture/G1_ARCHITECTURE_OVERVIEW.md`, `docs/data-governance/DATA_ACQUISITION_APPROVAL_WORKFLOW.md`, `docs/data-governance/PUBLIC_REPOSITORY_AND_CI_DATA_POLICY.md`, `docs/engineering/GEOTIFF_BIGTIFF_COG_SUPPORT.md`, `docs/engineering/TERRAIN_PIPELINE_ARCHITECTURE.md`, `scripts/check_repository_policy.py`
     - Simulator Python modules (`21` files): `acquisition/{__init__,client,guards,pds_labels,readiness}.py`, `data_validation/{__init__,compatibility,inspector,manifests,models,normalization,validators}.py`, `geodesy/{__init__,control,polar_stereographic}.py`, `horizon/{engine,models}.py`, `terrain_adapter/{multiscale,real_provider,real_service,real_store}.py`
     - Simulator test modules (`8` tracked files): `test_{acquisition_safeguards,data_validation_g3,geodesy_and_datum,multiscale_terrain_provider,real_data_verification_gate,real_terrain_adapter,repository_policy,synthetic_matrix_g3}.py`
3. **Untracked files in working tree (`git status -uall --short`, 9 files):**
   - `docs/data-acquisition/NASA_DATA_STAGING_MANIFEST.md`
   - `docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md` — **PRESERVED UNTOUCHED** (`SHA-256 = 8972E4FDCFEA65E7A3128D39F8B291159FB52BC22D11FA39A46E81D92FBF5F03`) and intentionally kept separate from PR #2 scope pending Owner review.
   - `docs/reports/PHASE_2_BRANCH_RECONCILIATION_REPORT.md`
   - `docs/reports/PHASE_2_PR1_POST_MERGE_FORENSIC_AUDIT.md`
   - `docs/reports/PHASE_2_PR2_FINAL_DIFF_AUDIT.md`
   - `docs/reports/PHASE_2_REAL_DATA_VERIFICATION_REPORT.md`
   - `services/simulator/src/simulator/acquisition/staging.py`
   - `services/simulator/tests/test_nasa_automated_staging.py`
   - `services/simulator/tests/test_phase2_hardening_regressions.py`

---

## 2. NASA Payload & Binary Artifact Inspection

- **Zero binary payloads in diff or working tree:** `git diff --numstat origin/main | Select-String "^-"` returned zero binary diffs.
- **`data/` directory contents:** Verified via recursive listing that `data/derived/`, `data/kernels/`, `data/normalized/`, and `data/raw/` contain solely 0-byte `.gitkeep` placeholder files. No `.tif`/`.tiff`/`.img`/`.cub`/`.jp2`/`.bsp`/`.bpc`/`.tpc`/`.tls`/`.tf`/`.zip`/`.gz` scientific files exist in the repository.
- **Repository policy scanner (`scripts/check_repository_policy.py`):** Exited `0` (`Repository data policy passed.`) with new coverage for `data/verified/`, compound archive suffixes, PDS/GIS sidecars, magic-byte signatures, and derived data dumps.
- **Whitespace check (`git diff --check`):** Exited `0` with zero trailing whitespace or conflict markers.

---

## 3. Code & Architecture Checklist

1. **Elevation Datum vs Mast Height vs Radial Distance:** Preserved across `datum.py`, `horizon/{models,engine}.py`, and `real_provider.py`; companion bands (`LDEC`, `EFFRES`, `UNCERTAINTY`, `MASK`) validate finiteness/non-negativity via `BandRole` instead of `-1,737,400 m`.
2. **Provisional CRS & Honesty Guardrails:** `verify_declared_raster_bounds_against_projection()` emits `INTERNALLY_CONSISTENT` / `NOT_EVALUATED` / `within_tolerance=None` when external corner control points are absent; Variant B off-pole scale factors remain supported without falsely accepting `UNSPECIFIED_LUNAR`.
3. **NoData & Multi-Scale Isolation:** `RealRasterTerrainProvider` uses `source_nodata_mask()` without coercing NoData to `0`; `MultiScaleTerrainRayProvider` distinguishes `ldec_nodata_samples`, `ldec_zero_support_samples`, and `ldec_feathered_samples`, keeps `native_resolution_m` distinct from `effective_resolution_m`, propagates `uncertainty_spec`, and closes primary/companion sessions on partial open failures.
4. **Redistribution Inheritance & API Fail-Closed:** Mixed PGDA bundles enforce `RedistributionTier.PRIVATE_RESEARCH_ONLY` and `public_export_allowed=False`; `POST /api/v1/simulations` remains HTTP `503` and `/api/v1/capabilities` keeps `spice_ephemeris=False`.
5. **Contract & Web Sync:** `pnpm contracts:check`, `pnpm web:contracts` (`contracts:generate && git diff --exit-code -- src/generated`), `pnpm web:lint`, `pnpm web:typecheck`, `pnpm web:test`, and `pnpm web:build` all execute cleanly with zero contract schema drift.

---

## 4. Verification Ledger & Git Action Checklist Before Creating PR #2

All local verification commands run after the final consolidated hardening edits on Windows (`Python 3.12`, Node/pnpm):
- **Backend lock, lint, format & policy:** `uv lock --check`, `uv run --directory services/simulator ruff check src tests ../../scripts/check_repository_policy.py`, `uv run --directory services/simulator ruff format --check src tests ../../scripts/check_repository_policy.py`, and `uv run --directory services/simulator python ../../scripts/check_repository_policy.py` — see final verification ledger for exact exit statuses.
- **Full Python suite (`uv run --directory services/simulator pytest -ra`):** See final verification ledger for exact passed/skipped counts (includes expected Windows platform skips for POSIX chmod/symlink/fd helpers, absent local SPICE kernels, and 5 auto-skipped `@pytest.mark.real_data` gates).
- **Targeted benchmark, automated staging, hardening regressions & verification gate (`tests/test_nasa_automated_staging.py`, `tests/test_phase2_hardening_regressions.py`, `tests/test_real_data_verification_gate.py`, `tests/test_performance_benchmarks_g3.py`):** Verified offline using mocked HTTP transports and synthetic fixtures with zero live NASA downloads, verifying structured Step-7 decision governance, archive bomb/symlink/hardlink guards, redirect/userinfo/Range checks, GeoTIFF GeoKey & COG `NEAREST` categorical preservation, PDS3 cross-validation, `NASA_DATA_STAGING_MANIFEST.md` parity, and `StagingValidator` pre-pipeline gates.
- **Contracts & Next.js frontend:** `pnpm contracts:check`, `pnpm web:contracts`, `pnpm web:lint`, `pnpm web:typecheck`, `pnpm web:test`, and `pnpm web:build`.

### Pending Project Owner Actions Before Merging PR #2

1. Review the unstaged working tree (`git status -s`) and decide whether `docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md` should stay separate or follow in a dedicated PR.
2. Stage intended PR #2 paths explicitly (excluding `docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md` if kept separate), commit on `feat/pr2-empirical-nasa-ingestion`, push to origin, and run Linux GitHub Actions CI before merge.
3. Obtain explicit Project Owner sign-off before running any Stage F local real NASA payload download (`@pytest.mark.real_data`) outside Git/CI.
