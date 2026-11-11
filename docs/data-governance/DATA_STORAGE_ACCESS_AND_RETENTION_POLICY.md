# Data Storage, Access, and Retention Policy

- **Project:** Aurora — Lunar Landing Site Navigator
- **Gate:** G2 — Data Governance & Acquisition Approval
- **Verification Date:** 2026-11-11
- **Scope:** Storage tiers, integrity controls, format conversion inheritance, runtime hosting options, access control, backups, retention, and revocation. *(Cloud provider selection remains `DEFERRED` per `G2-DEC-009`; mandatory `.gitignore` and `scripts/check_repository_policy.py` safeguards per `G2-DEC-012` are implemented in the working tree pending verification and Gate G2 closeout.)*

---

## 1. Repository & G1 Directory Alignment (`Conflict 2` — Remediated Under `G2-DEC-012`)

G1 architecture documents (`docs/architecture/DATA_INGESTION_PIPELINE.md`, `DATA_ACQUISITION_ARCHITECTURE.md`) define operational directories across `data/`. Under `G2-DEC-012`, `.gitignore` and `scripts/check_repository_policy.py` (`PROTECTED_DIRECTORIES`, `MANIFEST_DIRECTORY`, `PROHIBITED_SUFFIXES`, plus tests in `services/simulator/tests/test_repository_policy.py`) now enforce protection across all controlled directories while preserving synthetic fixtures and metadata-only manifests:

| Directory Tier | Purpose | Protected in `.gitignore` & `check_repository_policy.py`? | Mandatory G2 Target Policy |
|---|---|---|---|
| `data/raw/` | Immutable NASA/Zenodo/PDS source downloads + detached `.LBL`/`.XML`/sidecars | **Yes** (`.gitignore`; `PROTECTED_DIRECTORIES`) | Strictly external/private; never committed to Git or CI |
| `data/verified/` *(logical gate / promotion)* | Quarantine-cleared payloads after passing all 6 verification checks (or immutable pointer inside `data/snapshots/`) | Covered logically inside external `data/snapshots/` | Strictly private/controlled; immutable after sign-off |
| `data/normalized/` | Standardized CRS/elevation GeoTIFFs, COG full-res pyramids, tiles | **Yes** (`.gitignore`; `PROTECTED_DIRECTORIES`) | Never committed; inherits strictest input redistribution tier |
| `data/derived/` | Computed horizons, sky masks, slopes, solar metrics, comparisons, renders | **Yes** (`.gitignore`; `PROTECTED_DIRECTORIES`) | Never bulk-committed; strict non-unrestricted inheritance |
| `data/kernels/` | Verified SPICE `.tls`, `.tf`, `.bsp`, `.bpc`, `.tsc` binary/text payloads | **Yes** (`.gitignore`; `PROTECTED_DIRECTORIES`) | External controlled volume only; never committed or baked raw |
| `data/snapshots/` | **G1 Tier (`Conflict 2`):** Immutable terrain/kernel build bundles | **Yes — Implemented (`G2-DEC-012`)** (`.gitignore` + `PROTECTED_DIRECTORIES`) | Strictly external/private; never committed to Git or CI |
| `data/runtime/` | **G1 Tier (`Conflict 2`):** Production worker read-only serving cache | **Yes — Implemented (`G2-DEC-012`)** (`.gitignore` + `PROTECTED_DIRECTORIES`) | Read-only private mounts; never committed to Git or CI |
| `data/manifests/` | **G1 Tier (`Conflict 2`):** Lightweight `.json`/`.jsonl` metadata, URLs, SHA-256 & provenance receipts (zero pixel/kernel binaries) | **Yes — Implemented (`G2-DEC-012`)** (`.gitignore` un-ignores `.json`/`.jsonl` + `.gitkeep`; `check_repository_policy.py` rejects non-manifest suffixes & `> 1 MiB` files) | Metadata-only `.json`/`.jsonl` `<= 1 MiB` with zero credentials/binary blobs; PR review required |
| `data/scratch/` | **G1 Tier (`Conflict 2`):** Ephemeral extraction/reprojection temp files | **Yes — Implemented (`G2-DEC-012`)** (`.gitignore` + `PROTECTED_DIRECTORIES`) | Ephemeral private storage only; TTL auto-purge |

---

## 2. Lifecycle Tier Policies

### 2.1 Raw Downloaded Files (`data/raw/`)
Every raw acquisition MUST satisfy:
1. **Immutability:** Read-only POSIX ACL (`0444` / object lock / write-once) immediately upon Step 8 download completion; never edited in place.
2. **Original Filenames & Archive Structure:** Preserve exact upstream filenames, PDS3/PDS4 detached labels (`.LBL`, `.XML`), ESRI multi-file sidecars (`.SHP`, `.DBF`, `.PRJ`, `.SHX` for `PGDA-90-LPSR`), and archive folder structures without silent renaming (exception: `.tf` text kernels saved strictly from raw response bytes without browser copy/paste).
3. **Provenance Header Fields (Logged per File):** Canonical `product_id`, exact source `origin_url` + redirect chain, `acquired_at_utc` (ISO-8601), HTTP `ETag`/`Last-Modified`/`Content-Length`, upstream published hash (if any, e.g., Zenodo MD5 or `checksum.tab`), calculated **SHA-256**, provenance/licence classifications, access tier, and owner approval reference.
4. **Private Controlled Access:** Authenticated operator/worker service accounts only; public anonymous read **PROHIBITED** across `data/raw/`.

### 2.2 Verified Files (Mandatory 6 Verification Checks Before Promotion)
No payload may enter `data/normalized/` or compute workflows until all **six checks** pass and produce a signed verification receipt:
1. **Source & Allowlist Verification:** Final resolved URL domain matches approved NASA PDS/PGDA/NAIF/Zenodo host and passes collection allowlist/denylist (e.g., rejects `sldem2015/`, `WAC_GLD100/`, `WAC_CSHADE/`, `Clones/`, `imbrium.mit.edu`).
2. **Cryptographic Integrity:** Recomputed local SHA-256 matches download receipt, upstream MD5/SHA-256 matches (Zenodo `10.5281/zenodo.17954508`, LRO `checksum.tab`, NAIF `aa_checksums.txt`), or multi-fetch byte stability verified where upstream omits checksums (`lsk/`, `pck/`, `fk/`, PGDA).
3. **Archive Safety & Completeness:** Compressed archives (`.zip`, `.tar.gz`, e.g., Product 104) validate cleanly against path traversal (`..` zip-slip), symlink escape, and decompression-ratio bounds before extraction; multi-file ESRI shapefiles (`LPSR`) and PDS label pairs (`.IMG` + `.LBL`) verified complete.
4. **Metadata & Provenance Inspection:** PDS label / GeoTIFF tags confirm expected mission, instrument, product version, and absence of mixed foreign-agency identifiers.
5. **Coordinate System & Unit Validation:** Check spatial reference frame (`MOON_ME` vs `MOON_PA`), projection parameters, pixel registration (grid vs pixel-is-point / GMT offsets), vertical datum reference, and **unit sanity** (e.g., `PGDA-78-XYZI` coordinates in **km**, not metres).
6. **Structural Readability Check:** Readable by target reader (`rasterio`/`GDAL` single full-resolution IFD read — rejecting `PGDA 69`/`90` COG overview averaging for quantitative science — or `spiceypy.furnsh` syntax pass on isolated pool).

### 2.3 Normalized / Reprojected Files (`data/normalized/`) — Five Conversion Rules
1. **Immutable Parent Linkage:** Every normalized raster stores `parent_product_id`, `parent_sha256`, software tool version, resampling algorithm (`bilinear`, `cubic`, etc.), and transformation timestamp.
2. **Strictest-Input Inheritance:** Reprojecting, cropping, tiling, or format-converting **never upgrades redistribution rights**. Any normalized artifact built from `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` inputs (`PGDA 78/81/90/69`) remains **`BLOCKED_FOR_PUBLIC_REDISTRIBUTION`**. Normalized `CC-BY-4.0` Product 104 tiles MUST retain change notices (`"Modified from Bertone et al. 2025..."`).
3. **No Silent Quantitative Degradation:** Never sample COG downsampled overviews (`PGDA 69` warning) to synthesize base DEMs; maintain float32/float64 elevation precision and explicit `nodata` masks.
4. **Explicit CRS Tagging:** Stamp normalized headers and manifests with verified CRS status (preserving **Carry-Forward #5 `PROVISIONAL`** flag until G3+ forward/inverse numerical equivalence tests pass).
5. **Zero Source Mutation:** Writes exclusively to `data/normalized/<product_id>/<build_id>/`; `data/raw/` remains untouched.

### 2.4 Derived Datasets (`data/derived/`) & Non-Unrestricted Inheritance
Covered **8 derived output classes**:
1. Horizon elevation / angular skyline profiles (`horizon_profiles`)
2. Azimuthal visibility / sky-factor masks (`sky_masks`)
3. Terrain slope, aspect, roughness & curvature grids (`terrain_morphometry`)
4. Solar illumination / solar exposure time-series (`illumination_series`)
5. Permanently Shadowed Region (`PSR`) intersection metrics (`psr_overlays`)
6. Landing-site suitability & hazard composite scores (`site_scores`)
7. Pairwise candidate rankings & statistical summaries (`candidate_comparisons`)
8. Rendered preview PNGs, hillshades, contour plots & WebGL thumbnails (`rendered_visuals`)

**Non-Unrestricted Derivative Inheritance Rule:** Processing an input dataset **DOES NOT strip upstream restrictions**:
- Outputs derived from **any** `PRIVATE_RESEARCH_ONLY` input (`PGDA 78/81/90/69`) inherit **`PRIVATE_RESEARCH_ONLY` (`BLOCKED_PUBLIC`)** across original rasters, normalized/reprojected grids, derived terrain grids, PSR geometries, horizon profiles, site scores, candidate comparisons, public tiles, public visuals, and numerical/tabular outputs under **`G2-DEC-003` (`OPTION A` — `ACCEPTED_BY_PROJECT_OWNER`)** until `G2-OQ-001` closes and Project Owner approves reconsideration.
- Outputs derived from **`PGDA-104-SFS-ZENODO`** carry **`CC-BY-4.0`** attribution + indication of processing modifications + Zenodo v1.3 non-military notice.
- Outputs derived exclusively from verified **`PUBLIC_DOMAIN_CONFIRMED`** PDS archives (`LOLA-4-GDR-PURE`, `LROC-NAC-DTM`, `LOLA-EXTRAS-ILLUM`) are redistributable with NASA/PDS citation + non-endorsement + Super Intelligence (`"according to NASA"` prohibited) compliance.

### 2.5 Runtime Assets (`data/runtime/`) — Seven Hosting & Access Options Compared
*(No cloud provider selected in G2; G3+ selects deployment infrastructure per Project Owner sign-off on `G2-DEC-009`.)*

| Runtime Hosting / Access Option | Legal / Governance Suitability | Verdict |
|---|---|---|
| **1. Operator-managed local / private NAS volume** | Keeps `PRIVATE_RESEARCH_ONLY` PGDA and heavy rasters fully under owner control with zero accidental public egress. | **APPROVED FOR PRIVATE M3 RESEARCH** |
| **2. Private VPC Object Store (IAM / short-lived signed URLs)** | Supports multi-worker backend compute inside authenticated boundary; blocks unauthenticated external scraping. | **APPROVED WITH ACCESS CONTROLS** |
| **3. Self-hosted authenticated internal API / tile gateway** | Can separate public synthetic UI routes from authenticated internal real-data routes cleanly. | **CONDITIONAL (Auth + Provenance Guard Required)** |
| **4. Baked inside container image (Docker/OCI)** | Bloats images with multi-GB payloads; high risk of leaking PGDA files through public registries or image layers. | **PROHIBITED FOR PGDA / BULK NASA ASSETS** |
| **5. Public CDN / public read-only object bucket** | Acceptable **ONLY** for `PUBLIC_DOMAIN_CONFIRMED` PDS derivatives (`GDR-PURE`, `LROC NAC`) or cleared `CC-BY-4.0` P104 outputs with notices; **STRICTLY FORBIDDEN** for PGDA `78/81/90/69`. | **PROHIBITED FOR PGDA; CONDITIONAL FOR PD/CC-BY** |
| **6. Live on-demand runtime fetching from NASA/Zenodo** | Breaks determinism, lacks pre-compute checksum quarantine, overloads upstream servers, risks silent version drift. | **PROHIBITED** |
| **7. Split Public Synthetic UI + Private/Gated Real-Data Compute Tier** | Preserves Aurora's existing synthetic CI/public API while enabling private M3 scientific validation until `G2-OQ-001` closes. | **RECOMMENDED CONSERVATIVE ARCHITECTURE** |

### 2.6 Temporary / Intermediate Files (`data/scratch/`), Manifests & Backups
- **Temporary (`data/scratch/`):** Job-scoped subdirectories (`scratch/<job_uuid>/`), automatic purge on job completion or `<= 14 days` TTL, excluded from backups, Git, and CI.
- **Manifests (`data/manifests/`):** Pure `.json`/`.jsonl` provenance metadata files (`<= 1 MiB` each, metadata + URLs + SHA-256 + licence tags ONLY) are eligible for version control (`check_repository_policy.py` rejects non-manifest suffixes and files `> 1 MiB`) alongside PR ownership review.
- **Backups:** Restricted exclusively to encrypted private storage covering `data/raw/`, `data/manifests/`, and approved `data/kernels/`; normalized/derived tiers are reproducible from `raw + manifests`; **no cross-boundary replication of PGDA files to public/unencrypted cloud locations**.

---

## 3. Retention, Access Control & Revocation Matrix

### 3.1 Retention Schedule
| Data Category | Retention Duration | Deletion / Rebuild Rule |
|---|---|---|
| `data/manifests/` & Audit Receipts | **Permanent / Project lifetime** | Never delete provenance history; superseded manifests mark `status: SUPERSEDED` or `REVOKED` |
| `data/raw/` & Approved `data/kernels/` | **Active phase + 1-year post-deprecation hold** | Purge if revoked (`Section 3.3`) or superseded and unreferenced by active snapshots |
| `data/verified/` / `data/snapshots/` | **Active release lifecycle** | Deterministic rebuild from `data/raw/` + pinned code/manifest |
| `data/normalized/` & `data/derived/` | **Release lifecycle + 90 days** | Purge stale builds cleanly; cascade-delete immediately upon parent revocation |
| `data/scratch/` | **`<= 14 days` (or immediate post-job)** | Automated TTL sweeper |
| Access / Verification Logs | **`>= 3 years`** | Retain download URLs, hashes, operator approvals & revocation records |

### 3.2 Governance Access Classification Labels
Every manifest entry MUST populate four required enum fields:
- `origin_class`: `NASA_ORIGIN_VERIFIED` | `MIXED_ORIGIN_REJECTED` | `NON_NASA_ORIGIN_REJECTED` | `UNKNOWN_REJECTED`
- `redistribution_tier`: `PUBLIC_DOMAIN_CONFIRMED` | `OPEN_LICENSE_CONFIRMED` | `REUSE_PERMITTED_WITH_CONDITIONS` | `PRIVATE_RESEARCH_ONLY_BLOCKED_PUBLIC` | `PENDING_PERMISSION` | `RESEARCH_REQUIRED` | `INELIGIBLE`
- `access_control_tier`: `PUBLIC_METADATA_ONLY` | `INTERNAL_PRIVATE_ONLY` | `AUTHENTICATED_OPERATOR_ONLY` | `QUARANTINED`
- `blocker_ref`: `null` | `G2-OQ-001`..`G2-OQ-008`

### 3.3 Revocation, Withdrawal & Provenance-Error Takedown Procedure
If NASA/PGDA/Zenodo revokes access, issues a safety erratum, denies `G2-OQ-001`, or post-ingest auditing uncovers excluded mixed-origin files (e.g., accidental `sldem2015/` or `WAC_GLD100/` ingestion):
1. **Immediate Fail-Closed Disable (<= 1 hour):** Flip manifest `status = REVOKED`, detach runtime mounts/signed URLs, verify affected API endpoints return `HTTP 503`.
2. **Quarantine & Cascade Purge:** Move affected `raw`/`normalized`/`derived` directories to isolated `data/quarantine/<incident_id>/`, trace all downstream builds referencing affected `parent_sha256`, and purge private copies + private backups within `72 hours` once root cause is captured.
3. **Immutable Tombstone:** Retain ONLY the zero-byte-payload incident receipt (`incident_id`, `product_id`, `sha256`, `revocation_reason`, `verified_purge_timestamp`) in `docs/DECISION_LOG.md` / `data/manifests/revocations/` to prevent re-acquisition.

