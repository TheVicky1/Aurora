# Data Acquisition Approval Workflow

- **Project:** Aurora — Lunar Landing Site Navigator
- **Gate:** G2 — Data Governance & Acquisition Approval
- **Verification Date:** 2026-11-11
- **Foundational Principle:** **An HTTP 200 download succeeds on transport alone; it NEVER establishes NASA origin, redistribution rights, freedom from mixed foreign-agency siblings, scientific fitness, or valid coordinate reference definitions.** No external scientific payload may enter compute pipelines without completing all 16 sequential steps below.

---

## Mandatory 16-Step Data Acquisition & Approval Workflow

| Step | Title | Gate Type | Human Approval Required? |
|---:|---|---|---|
| 1 | Product discovery | Pre-acquisition | No |
| 2 | Provenance verification | Pre-acquisition | **Yes (if new/ambiguous origin)** |
| 3 | Product-level documentation review | Pre-acquisition | No |
| 4 | Licence and reuse assessment | Pre-acquisition | **Yes (if unclear/conditional)** |
| 5 | Redistribution assessment | Pre-acquisition | **Yes (Project Owner for public scope)** |
| 6 | Storage approval | Pre-acquisition | **Yes (Quota / ACL sign-off)** |
| 7 | Acquisition approval | Hard Gate | **YES (Mandatory Project Owner / Steward sign-off)** |
| 8 | Controlled download | Execution | No (operator executes pinned fetch) |
| 9 | SHA-256 calculation | Integrity | No |
| 10 | Archive integrity verification | Integrity | No |
| 11 | Metadata inspection | Scientific / Provenance QA | No (escalate on anomaly) |
| 12 | Coordinate-system inspection | Geodetic QA | **Yes (if CRS deviates from G1 spec)** |
| 13 | Raster or file-format verification | Format QA | No (escalate on anomaly) |
| 14 | Dataset registration | Catalog Governance | No |
| 15 | Provenance manifest creation | Audit Record | **Yes (Reviewer PR sign-off for tracked `data/manifests/`)** |
| 16 | Approval for downstream processing | Promotion Gate | **YES (Final Release / Steward Sign-off)** |

---

### Step 1 — Product Discovery
- **Purpose:** Identify candidate NASA lunar product URLs, DOIs, archive volumes, and exact file paths needed for a scoped Aurora M3/G3 requirement.
- **Required evidence:** Candidate Product ID, canonical NASA/PDS/PGDA/NAIF/Zenodo landing URL, DOI (if assigned), spatial/temporal scope, and expected file list + sizes.
- **Responsible component or role:** Planetary Data Engineer / Acquisition Lead.
- **Pass criteria:** Product resolves to an official institutional landing page or catalog index; purpose maps explicitly to an approved G0/G1 requirement; non-official mirrors (e.g., `imbrium.mit.edu/EXTRAS/`) are rejected in favor of canonical PDS/NASA endpoints.
- **Failure conditions:** Product exists only on unverified third-party blogs, GitHub mirrors, or unofficial university web indexes; scope duplicates an excluded baseline (`SLDEM`, `Chandrayaan-1`, `USGS LGRS`, `Robbins`).
- **Whether human approval is required:** **No** (discovery output proceeds to Step 2).

### Step 2 — Provenance Verification
- **Purpose:** Verify strict NASA-origin eligibility (`Section 3.1`) at the individual product and subdirectory level.
- **Required evidence:** Official PDS `catalog/*.cat` files (`DATASET.CAT`, `INST.CAT`, `PERSON.CAT`, `REF.CAT`), DataCite/Crossref JSON metadata, mission/grant identifiers (`LRO`, `NNX*`, `80GSFC*`), and explicit path allowlist/denylist rules for mixed archives.
- **Responsible component or role:** Data Governance Reviewer / Planetary Data Engineer.
- **Pass criteria:** Provenance classifies unambiguously as `NASA_ORIGIN_VERIFIED`; mixed-agency volumes (`LRO-L-LOLA-4-GDR-V1.0`, `LRO-L-LROC-5-RDR-V1.0`, `naif/pub/naif/`) include enforceable path allowlists excluding foreign holdings (`sldem2015/`, `WAC_GLD100/`, `WAC_CSHADE/`, ESA/JAXA spacecraft directories, `LEND` IKI Russia, `Mini-RF Bistatic` Arecibo, `LCROSS` APO).
- **Failure conditions:** `NON_NASA_ORIGIN`, `MIXED_ORIGIN`, or `UNKNOWN` origin (`NAIF-DSK-LUNAR-SHAPE` without per-file proof); reliance on archive domain or `cc0-1.0` DOI alone without verifying physical creator/instrument catalog.
- **Whether human approval is required:** **Yes, if any new product variant or mixed-volume exception is encountered** (must be added to `NASA_DATA_PROVENANCE_AND_OWNERSHIP_REGISTER.md` first).

### Step 3 — Product-Level Documentation Review
- **Purpose:** Capture known scientific limitations, unit hazards, browse/model warnings, and technical G0/G1 carry-forward constraints *before* ingestion.
- **Required evidence:** Review receipt citing PDS `AAREADME.TXT` / `extrinfo.txt` / `browinfo.txt` / PGDA README (`LOLA_5mpp/README`), peer-reviewed papers, and explicit notes on resolution, interpolation fills, SfS shading assumptions, or provisional coverage bounds.
- **Responsible component or role:** Geospatial Systems Architect / Planetary Scientist.
- **Pass criteria:** Scientific utility is confirmed and hazards are logged verbatim (e.g., P81 `87.5°S–90°S` bounds & `LDEC != interpolation detector`; P78 `.xyzi` km units & `Clones/` exclusion; P69/P90 COG overview averaging warning; P90 `HEAD` size provisionality; P104 2022 13-site limit).
- **Failure conditions:** Dataset is `LOLA-GDRVIS-BROWSE` (*"not suitable for science use"*), `PGDA-78-CLONES` (`RESEARCH_REQUIRED`), or undocumented format whose scientific semantics cannot be verified.
- **Whether human approval is required:** **No** (documented review attaches to gate packet).

### Step 4 — Licence and Reuse Assessment
- **Purpose:** Determine exact copyright/licensing terms, open-license conditions, commercial limits, and mandatory attribution strings.
- **Required evidence:** Verified DataCite `rightsList`, SPDX identifier, PDS/LROC/NAIF/Zenodo legal text with retrieval date (`YYYY-MM-DD`), author affiliations, and non-endorsement / SI clauses.
- **Responsible component or role:** Data Governance Lead.
- **Pass criteria:** Licence classification assigned strictly from `DATA_LICENSING_AND_REDISTRIBUTION_MATRIX.md` enums; every attribution/change-notice/non-military condition captured verbatim; zero unsupported extrapolation (never infer public domain where `rightsList: []`).
- **Failure conditions:** `REDISTRIBUTION_RESTRICTED`, `PERMISSION_REQUIRED` without written clearance (`LROC-CURATED-WEB-MEDIA` commercial use), or commercial deployment conflicting with Zenodo v1.3 non-military clause without legal clearance.
- **Whether human approval is required:** **Yes**, whenever classification is `ACCESSIBLE_BUT_REUSE_UNCLEAR`, `REUSE_PERMITTED_WITH_CONDITIONS`, `OPEN_LICENSE_CONFIRMED` with special clauses, or `PERMISSION_REQUIRED`.

### Step 5 — Redistribution Assessment
- **Purpose:** Separate permissible private research storage/compute from public redistribution across rasters, normalized tiles, derived arrays/metrics, screenshots, Git, CI, and Docker.
- **Required evidence:** Matrix lookup across all 9 usage tiers (`LOLA_DATA_GOVERNANCE_ASSESSMENT.md`) and 12 repo/CI categories (`PUBLIC_REPOSITORY_AND_CI_DATA_POLICY.md`), identifying any active `G2-OQ-*` blockers.
- **Responsible component or role:** Data Governance Lead + Project Owner.
- **Pass criteria:** Explicit target classification stamped (`PUBLIC_REDISTRIBUTION_ALLOWED_ATTRIBUTED`, `PRIVATE_RESEARCH_ONLY_BLOCKED_PUBLIC`, or `BLOCKED_PENDING_CLARIFICATION`); downstream output restrictions mapped before touching disk.
- **Failure conditions:** Request seeks to expose `PGDA 78/81/90/69` raw, normalized, or derived assets on public endpoints/Git/CI while `G2-DEC-003` Option A / `G2-OQ-001` remains open.
- **Whether human approval is required:** **Yes (Project Owner approval mandatory whenever target touches public release or relies on controlled PGDA private-research path under `G2-DEC-002` Option A and its per-product private-rights verification qualification).**

### Step 6 — Storage Approval
- **Purpose:** Authorize exact target filesystem/object tier, quota budget, ACL group, and repo-exclusion controls prior to network transfer.
- **Required evidence:** Target path (`data/raw/<product_id>/` or `data/kernels/`), estimated byte footprint (e.g., flagging 61 GiB `PGDA-90-XYZI` or 27.2 GB `PGDA-104`), verified `.gitignore` & `check_repository_policy.py` coverage confirmation (`G2-DEC-012` repo safeguards implemented across `raw/snapshots/normalized/derived/runtime/kernels/scratch/manifests`), and confirmation that Step 4 private-use terms are verified from authoritative records (`G2-DEC-002` critical qualification).
- **Responsible component or role:** Infrastructure / Storage Steward.
- **Pass criteria:** Sufficient private quota allocated, ACL restricted to private research/service roles, public egress disabled for restricted tiers, zero tracked Git path overlap.
- **Failure conditions:** Quota exceeded, unguarded public bucket target, private rights inferred solely from public HTTPS availability, or missing repo exclusion rules for target directory.
- **Whether human approval is required:** **Yes** (mandatory for multi-gigabyte PGDA/P104 allocations or private research tier writes).

### Step 7 — Acquisition Approval
- **Purpose:** Issue formal pre-download authorization binding Steps 1–6 into a pinned individual-product acquisition ticket (`decision_id` / `Step7DecisionRecord`). *(Note: Gate G2 governance approval under `G2-DEC-002` Option A never substitutes for per-product Step 7 readiness approval, and bare `owner_signoff_ref` tokens or un-scoped product flags fail closed in `AutomatedNasaStagingService`.)*
- **Required evidence:** Structured `Step7DecisionRecord` JSON (`--decision-file`) binding all 11 mandatory fields: `decision_id`, `product_identifier`, `asset_ids`, `approved_source_urls`, `permitted_acquisition_method`, `approved_storage_scope`, `permitted_processing_purpose`, `redistribution_restriction`, `approver_identity`, `approval_date_utc`, and `expiry_or_review_condition` (alongside explicit `--allow-conditional-roi`, `--allow-conditional-zenodo`, or `--allow-deferred-spice` flags when conditional/deferred assets are requested).
- **Responsible component or role:** **Project Owner** (or explicitly delegated G3+ Data Steward under signed `G2_DECISION_REGISTER.md` policy).
- **Pass criteria:** Product eligibility is `APPROVED_FOR_ACQUISITION`, `CONDITIONAL_APPROVAL` (conditions met), or `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` with Step 4 private terms established; zero unresolved hard blockers.
- **Failure conditions:** Any `INELIGIBLE`, `PENDING_PERMISSION` (for restricted purpose), `RESEARCH_REQUIRED` status (`PGDA-78-CLONES`, `NAIF-DSK-LUNAR-SHAPE`), or unverified private-use terms.
- **Whether human approval is required:** **YES (Mandatory formal human sign-off before network fetch runs).**

### Step 8 — Controlled Download
- **Purpose:** Retrieve raw upstream files deterministically without text corruption, redirect hijacking, or excluded sibling leakage.
- **Required evidence:** Operator acquisition log containing exact TLS-verified HTTPS GET commands, final resolved URLs, HTTP status codes, `ETag`/`Last-Modified`/`Content-Length`, UTC timestamp, and binary raw-byte capture (no browser cut-and-paste for `.tls`/`.tf` kernels!).
- **Responsible component or role:** Acquisition Runner / Operator.
- **Pass criteria:** HTTP `200`, TLS certificate valid, final URL domain matches allowed NASA/PDS/PGDA/NAIF/Zenodo host, downloaded filenames pass allowlist/denylist check, bytes written read-only (`0444`) into `data/raw/`.
- **Failure conditions:** Any redirect to unexpected third-party host, truncated byte stream (`Content-Length` mismatch), HTTP `403`/`404`, browser copy-paste encoding on SPICE text kernels, or incidental fetch of `sldem2015/`/`WAC_GLD100/`/`Clones/`.
- **Whether human approval is required:** **No** (executes strictly against signed Step 7 ticket).

### Step 9 — SHA-256 Calculation
- **Purpose:** Establish cryptographic identity and immutability immediately upon landing raw bytes on disk.
- **Required evidence:** Full lowercase 64-hex-character `SHA-256` digest + exact byte count per file; cross-comparison against upstream MD5/SHA-256 where published (`10.5281/zenodo.17954508` MD5s, `LRO-L-SPICE-6-V1.0` `index/checksum.tab`, NAIF `spk/planets/aa_checksums.txt`); for unchecksummed NAIF/PGDA files, dual independent download-stream stability verification.
- **Responsible component or role:** Integrity Verifier Script / Operator.
- **Pass criteria:** Exact upstream checksum match where available; reproducible byte-for-byte SHA-256 on repeat check; zero placeholder hashes.
- **Failure conditions:** Upstream MD5/checksum mismatch, truncated byte length vs actual payload (note P90 provisional `HEAD` vs observed body differences must be investigated), or unreadable raw file.
- **Whether human approval is required:** **No** (automated fail-closed gate; failures abort and quarantine).

### Step 10 — Archive Integrity Verification
- **Purpose:** Validate archive containers and multi-file scientific bundles before unpacking or reading.
- **Required evidence:** Archive structure test log (`zipfile` CRC check, zip-slip `..`/symlink escape check, decompression ratio limit), plus multi-file sidecar completeness check (`LPSR` `.tif/.shp/.dbf/.prj/.shx`; PDS `.img` + detached `.lbl`).
- **Responsible component or role:** Verification Pipeline (`services/simulator/data_validation/`).
- **Pass criteria:** All archive CRCs pass cleanly; zero path-traversal entries; every required sidecar present and non-empty; extracted outputs remain inside quarantine until Step 13 passes.
- **Failure conditions:** Corrupt ZIP/TAR CRC, zip-slip entry, missing `.LBL`/`.PRJ`/`.DBF`/`.SHX`, or orphan raster without metadata pair.
- **Whether human approval is required:** **No** (automated quarantine on failure).

### Step 11 — Metadata Inspection
- **Purpose:** Programmatically verify internal file labels/headers match the approved NASA origin and Step 2–3 dossier *after* physical download.
- **Required evidence:** Parsed PDS3/PDS4 `.LBL`/`.XML` keys (`DATA_SET_ID`, `PRODUCT_ID`, `PRODUCER_INSTITUTION_NAME`), GeoTIFF GDAL tags, SPICE kernel `furnsh`/comment block inspection confirming dataset identity.
- **Responsible component or role:** Verification Pipeline / Data Engineer.
- **Pass criteria:** Internal labels confirm pure NASA dataset identity (`LRO-L-LOLA-*`, `LRO-L-LROC-*`, PGDA `78/81/90/104`, approved NAIF kernel), zero foreign-agency (`SELENE`/`KAGUYA`/`DLR`/`IKI`/`ISRO`) tags inside headers.
- **Failure conditions:** Header identifies `SLDEM2015`, `DLR`, missing label version, or mismatched dataset edition vs manifest ticket.
- **Whether human approval is required:** **No** (unless discrepancy requires governance review).

### Step 12 — Coordinate-System Inspection
- **Purpose:** Prevent silent CRS, lunar body frame, pixel-registration, or unit errors from corrupting geometry or horizon math.
- **Required evidence:** Inspection report recording exact GeoTIFF `Projection` / `GeoTransform` / `AREA_OR_POINT`, PDS `MAP_PROJECTION_TYPE` / `A_AXIS_RADIUS` / `CENTER_LATITUDE` / `COORDINATE_SYSTEM_NAME` (`MOON_ME` vs `MOON_PA`), GMT pixel-vs-grid registration (`LOLA_5mpp/README`), and explicit numeric unit checks (e.g., flagging `PGDA-78-XYZI` **km** values vs **m**).
- **Responsible component or role:** Geodetic / Geospatial Architect.
- **Pass criteria:** Parameters match G1 architecture expectation (`R = 1,737,400 m`, south-polar stereographic, explicit scale/offset/units); `PROVISIONAL` CRS tag retained cleanly until G3+ projection validation passes; unit conversion factor explicitly bounded.
- **Failure conditions:** Unknown datum/ellipsoid, Earth EPSG leakage (`EPSG:3032`), inverted axis/sign, ambiguous `PIXEL` vs `POINT` registration, or unflagged km/m scale mismatch.
- **Whether human approval is required:** **Yes, whenever inspected raster CRS differs from G1 documented assumptions or activates a new projection path.**

### Step 13 — Raster or File-Format Verification
- **Purpose:** Confirm numeric readability, nodata masks, full-resolution COG IFD access, and SPICE kernel loading safety without silent distortion.
- **Required evidence:** Format smoke-test log showing dtype, band count, valid min/max elevation percentiles, `nodata` sentinel integrity, explicit base-IFD reads on COGs (`PGDA 69`/`90`, proving no overview-pyramid averaging), and isolated `spiceypy.furnsh` / epoch transform smoke output.
- **Responsible component or role:** Validation Engineer (`data_validation` / `ephemeris`).
- **Pass criteria:** Readable float/int grids within physically plausible lunar south-polar elevations (`-9.5 km` to `+11 km`), nodata properly masked, full-resolution COG IFD verified, clean `spiceypy` load.
- **Failure conditions:** NaN/corrupt blocks, `max(bytes)` schema failure (verified against `ephemeris/manifests.py` role-specific caps — `1 MiB` LSK/FK, `32 MiB` PCK, `128 MiB` SPK — for `lunar_ephemeris` manifests while keeping `utc_to_et` `LSK` bounds), or overview pyramid sampling detected.
- **Whether human approval is required:** **No** (automated failure triggers quarantine).

### Step 14 — Dataset Registration
- **Purpose:** Record the cleared payload in Aurora's internal private inventory registry as immutable, verified input state.
- **Required evidence:** Registry database/index record linking `product_id`, `snapshot_id`, storage URI inside private `data/raw/`/`data/snapshots/`, access classification tier, and verified Step 8–13 logs.
- **Responsible component or role:** Data Platform Steward.
- **Pass criteria:** Every field populated cleanly with non-null provenance, verified SHA-256, restriction flags, and linked approval ticket ID.
- **Failure conditions:** Duplicate conflicting SHA-256 for same version tag, missing access-tier tag, or missing Step 1–13 evidence links.
- **Whether human approval is required:** **No** (automated on complete verification).

### Step 15 — Provenance Manifest Creation
- **Purpose:** Emit the canonical, Git-eligible metadata-only provenance manifest (`data/manifests/<product_id>/<version>.json`) without leaking raw bytes or secrets.
- **Required evidence:** Validated JSON manifest containing `product_id`, `origin_url`, `doi`, `sha256`, `byte_length`, `acquired_at_utc`, `origin_class`, `licence_status`, `redistribution_tier`, `access_control_tier`, `attribution_text`, `parent_dependencies`, `blocking_open_question`, and `provisional_flags`.
- **Responsible component or role:** Acquisition Lead + Automated Policy Check (`check_repository_policy.py`).
- **Pass criteria:** `.json`/`.jsonl` manifest `<= 1 MiB` (per `check_repository_policy.py`), zero binary attachments, zero placeholder hashes, passes schema + attribution checks cleanly.
- **Failure conditions:** Missing mandatory governance fields, non-`.json`/`.jsonl` artifact staged inside `data/manifests/`, or placeholder values.
- **Whether human approval is required:** **Yes (PR review required before merging metadata manifest into public Git `data/manifests/`).**

### Step 16 — Approval for Downstream Processing
- **Purpose:** Authorize promotion from quarantined/raw verification into `data/normalized/` pipelines and private/permitted compute jobs.
- **Required evidence:** Complete evidence dossier uniting Steps 1–15, target pipeline scope (`PRIVATE_RESEARCH_ONLY` vs `CONDITIONAL_PUBLIC_ALLOWED`), inherited derivative output labels, and verification of G3+ CRS readiness.
- **Responsible component or role:** **Project Owner / Release Steward.**
- **Pass criteria:** Explicit written sign-off matching G2 governance tier: PGDA `78/81/90/69` strictly restricted to private research jobs under `G2-DEC-002` Option A & `G2-DEC-003` Option A (`no public API/tile/metric/visual export`); `LOLA-4-GDR-PURE`, `LROC-NAC-DTM`, `LRO-SPICE`, and `PGDA-104` permitted only under logged attribution, CRS, and Zenodo/NAIF constraints.
- **Failure conditions:** Any unclosed blocker affecting requested downstream tier (e.g., attempting public API raster export of PGDA 90 while `G2-OQ-001` is open).
- **Whether human approval is required:** **YES (Mandatory final human gate before compute ingestion).**

