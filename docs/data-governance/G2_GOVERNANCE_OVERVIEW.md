# G2 Governance Overview — Data Governance & Acquisition Approval

- **Project:** Aurora — Lunar Landing Site Navigator
- **Milestone / Gate:** M3 — Real Data & Scientific Foundation | **Gate G2 — Data Governance & Acquisition Approval**
- **Assessment Date:** 2026-11-11 (Primary sources verified 2026-11-11; Owner confirmation of interim `.github/CODEOWNERS` recorded & Linux CI closure gate verified)
- **Overall Gate Status:** **`CONDITIONALLY READY — LINUX CI PENDING`** *(Gates **G0** and **G1** remain `APPROVED`. All 12 decisions `G2-DEC-001`–`G2-DEC-012` — including **Option A** on `G2-DEC-002`/`003` and interim `@TheVicky1` `CODEOWNERS` confirmation — are recorded in `G2_DECISION_REGISTER.md`. G2 MUST NOT be marked `CLOSED` until Linux CI in `.github/workflows/quality.yml` (`ubuntu-24.04`) passes on the committed changes and the Project Owner grants final closure sign-off. Windows validation (`1,087 passed, 157 skipped`) is not a substitute for Linux validation; `G2-OQ-001`–`G2-OQ-008` remain open/tracked.)*
- **Non-Legal-Advice Notice:** This assessment records factual evidence from official NASA, PDS, PGDA, NAIF, LROC, DataCite, Crossref, and Zenodo records to support engineering governance. It does **not** constitute formal legal advice or a formal legal determination.

---

## 1. G2 Objectives & Authority Scope

Before Aurora transitions from synthetic-only terrain simulation to acquiring real lunar data, Gate G2 establishes:

1. **Strict NASA-Origin Enforcement:** Product-level verification that only verified NASA-originated lunar datasets enter Aurora's acquisition pipeline (`NASA_ORIGIN_VERIFIED`), excluding non-NASA and mixed-agency datasets regardless of whether they sit inside NASA archives or carry open licences.
2. **Product-Level Licensing & Redistribution Separation:** Distinction across internal research use, private controlled storage, derivative processing, public redistribution of original/derived assets, and commercial reuse.
3. **LOLA & PGDA Resolution Scoping:** Resolution of the long-standing LOLA redistribution ambiguity flagged in M1 (`D-013`, `D-016`, `LOLA_DATA_USAGE_AND_ATTRIBUTION.md`) across core PDS LOLA archives, PGDA Products `78`, `81`, `90`, `69`, `104`, and Aurora-computed outputs.
4. **SPICE Software vs. Kernel Governance:** Clean separation between NAIF `CSPICE`/`SpiceyPy` software licensing (`CL#05-2438`) and SPICE kernel data rules, without selecting a production kernel set in G2.
5. **Storage, Public Repository & CI Hygiene Controls:** Formal rules across all storage tiers (`raw`, `verified`, `normalized`, `derived`, `kernels`, `snapshots`, `runtime`, `manifests`, `scratch`) preserving the synthetic-only CI and public GitHub boundary.
6. **Evidence-Backed Acquisition Approval Workflow:** A mandatory 16-step gate-and-verification sequence before any real scientific payload can be ingested or promoted to downstream processing.

---

## 2. G0 and G1 Dependencies & Carry-Forward Qualifications

Gates **G0** (`docs/data-acquisition/`) and **G1** (`docs/architecture/`) are formally **APPROVED** by the Project Owner and establish authoritative technical context. G2 governs *data eligibility, storage, redistribution, and compliance* within G0/G1 boundaries and **explicitly preserves six mandatory G0/G1 carry-forward technical qualifications**:

1. **PGDA Product 81 Spatial Coverage Limits:** The `5/13/1/7` candidate coverage summary for PGDA Product 81 (`87.5°S–90°S`, 97 tiled fields) represents provisional latitude-band approximations, not verified full-region terrain readiness.
2. **Product 81 `LDEC` Non-Equivalence:** `LDEC` in PGDA Product 81 (and P78/P90) is an **observation-support / shot-count layer**, not a definitive interpolation detector.
3. **PGDA Product 90 File Size Provision:** HTTP `HEAD` sizes recorded in G0/G1 for PGDA Product 90 are server-reported estimates pending checksum and raster-header verification upon controlled acquisition.
4. **PGDA Product 78 `100 Clones` Exclusion:** The `Clones/` sub-collection (`100` files per site) remains excluded; generation methodology and statistical interpretation remain unresolved (`RESEARCH_REQUIRED`).
5. **Custom Lunar CRS `PROVISIONAL` Status:** Aurora's proposed south-polar stereographic CRS (`MOON_ME` sphere `R = 1,737,400 m`, Variant A scale `k0 = 1.0`) remains `PROVISIONAL` pending G3+ numerical forward/inverse projection validation and exact NASA GeoTIFF/PDS label verification.
6. **SPICE Kernel Baseline Separation:** Kernels researched in G0/G1 (`naif0012.tls`, `de421.bsp`/`de440.bsp`, `moon_pa_de421_1900-2050.bpc`, `moon_080317.tf`, `moon_assoc_me.tf`, etc.) are unapproved candidate baselines, **not** an approved production kernel manifest.

---

## 3. Repository Governance Baseline & Conflict Resolution Status

Inspection of repository state (`feat/simulator-candidate-comparison`, baseline commit `65045fb7fe1d579327e6b742791eb5078a35af22`, plus `G2-DEC-012` pre-acquisition working-tree safeguards) established:

- **Synthetic-Only Simulator State Preserved:** `services/simulator/` executes synthetic horizon and pairwise candidate workflows; public real-data endpoints fail closed (`HTTP 503` on missing `production_data`), `data/{raw,normalized,derived,kernels}` contain only `.gitkeep`, zero real datasets or SPICE kernels were downloaded, and `scripts/` holds only `check_repository_policy.py` and `export_simulator_contract_schema.py`.
- **Conflict 1 — Blanket Public Domain Claim vs. Blocked LOLA Records (`RESOLVED IN GOVERNANCE BY G2-DEC-004`):** G0's `docs/data-acquisition/DATA_GOVERNANCE_AND_REDISTRIBUTION_REGISTER.md` (Section 1) claimed LOLA (`PGDA 78, 81, 90, 69`), LROC NAC DTMs, Diviner L3, GRAIL, and NAIF SPICE kernels were in the *"worldwide public domain"*. This conflicts directly with M1's `docs/DECISION_LOG.md` (`D-013`, `D-016`), `docs/data/LOLA_DATA_USAGE_AND_ATTRIBUTION.md`, `LOLA_CLARIFICATION_REQUEST_DRAFT.md`, and verified G2 evidence showing empty PGDA DOI `rightsList: []` metadata, non-federal co-authors (MIT, Brown, UMD), and NASA's explicit *"Foreign copyrights may apply"* caveat. **`G2-DEC-004` (`ACCEPTED_BY_PROJECT_OWNER`) formally supersedes that blanket claim with product-level G2 matrices without editing historical G0 decisions.**
- **Conflict 2 — Missing Repo Protections for G1 Storage Directories (`REMEDIATED IN WORKING TREE BY G2-DEC-012`):** `.gitignore` and `scripts/check_repository_policy.py` (`PROTECTED_DIRECTORIES`, plus `test_repository_policy.py`) now protect `data/raw/`, `data/snapshots/`, `data/normalized/`, `data/derived/`, `data/runtime/`, `data/kernels/`, and `data/scratch/`, while enforcing `.json`/`.jsonl`-only metadata validation (`<= 1 MiB`) for `data/manifests/` and blocking added scientific suffixes (`.bpc`, `.xyzi`, `.shp`, `.geotiff`, `.gpkg`, `.hdf`, `.npy`, etc.) while preserving approved synthetic fixtures.
- **Conflict 3 — `ephemeris/manifests.py` Schema Mismatch (`REMEDIATED IN CODE`) & G1 Doc Errata (`TRACKED FOR POST-G2 ALIGNMENT`):** `services/simulator/src/simulator/ephemeris/manifests.py` (+ `test_kernel_manifest.py`) was updated under `G2-DEC-012` beyond single-`1_048_576`-byte `LSK` bounds to support `lunar_ephemeris` multi-role manifests (`LSK` `1 MiB`, `FK` `1 MiB`, `PCK` `32 MiB`, `SPK` `128 MiB`, suffix checks, stage ordering) while preserving strict D1-02 `utc_to_et` `LSK` bounds and zero kernel downloads. Approved G1 docs remain frozen here: `docs/architecture/DATA_ACQUISITION_ARCHITECTURE.md` wording (`"Implemented Adapters"`) and `docs/architecture/SPICE_INTEGRATION_ARCHITECTURE.md` (`15.0 MiB` estimate and placeholder SHA-256 values `25a2...b189` for `moon_pa_de421_1900-2050.bpc`, which NAIF publishes at `~1.7 MB`) remain tracked for G3 engineering alignment (`G2-DEC-011`).
- **Conflict 4 — `.github/CODEOWNERS` Coverage (`INTERIM SINGLE-OWNER ACCEPTED BY PROJECT OWNER; PERMANENT MULTI-OWNER OPEN AS G2-OQ-008`):** `.github/CODEOWNERS` protects `/docs/DECISION_LOG.md`, `/docs/DATA_SOURCE_REGISTER.md`, `/docs/data-governance/`, `/docs/data-acquisition/`, `/docs/architecture/`, `/scripts/check_repository_policy.py`, `/.gitignore`, `/.github/CODEOWNERS`, `/.github/workflows/`, `/.github/ISSUE_TEMPLATE/data-acquisition.yml`, `/services/simulator/src/simulator/ephemeris/manifests.py`, and `/services/simulator/src/simulator/data_validation/` under `@TheVicky1`. The Project Owner approved retaining `@TheVicky1` as **interim single owner** (`ACCEPTED_BY_PROJECT_OWNER` under `G2-DEC-012`), which is **not** permanent multi-owner or dual-control governance; permanent role-specific / multi-owner GitHub handle assignment remains **`OPEN`** under `G2-OQ-008`.

---

## 4. Assessment Summary Counts (Derived Deterministically from `DATA_LICENSING_AND_REDISTRIBUTION_MATRIX.md`)

| Governance Metric | Count | Exact Scope / Breakdown |
|---|---:|---|
| **Product families assessed** | **10** | F1–F10 covering LOLA PDS, PGDA 90, PGDA 81, PGDA 78, PGDA 104, LROC, Illumination/PSR, SPICE, Secondary NASA Datasets, Excluded Baselines |
| **Products assessed** | **52** | Distinct product / sub-collection records in `NASA_DATA_PROVENANCE_AND_OWNERSHIP_REGISTER.md` and `DATA_LICENSING_AND_REDISTRIBUTION_MATRIX.md` |
| **`NASA_ORIGIN_VERIFIED`** | **41** | Proven NASA mission/instrument/funding lineage (remainder: `4 MIXED_ORIGIN`, `6 NON_NASA_ORIGIN`, `1 UNKNOWN`) |
| **Confirmed usage conditions (all records / NASA-verified)** | **34 / 27** | All records: `25 PUBLIC_DOMAIN_CONFIRMED` + `1 OPEN_LICENSE_CONFIRMED` + `8 REUSE_PERMITTED_WITH_CONDITIONS` = `34` (`27` are `NASA_ORIGIN_VERIFIED`; `7` are non-NASA/mixed `cc0-1.0` or bilateral exclusions) |
| **`APPROVED_FOR_ACQUISITION`** | **13** | Pure-NASA PDS archives (`LOLA EDR/RDR/RADR/SHADR`, `LROC EDR/CDR`, `Diviner`, `LAMP`, `CRaTER`, `Mini-RF Monostatic`, `GRAIL`, `Lunar Prospector`, `LCROSS Spacecraft`) — eligible for consideration once Step 1–7 per-product readiness checks pass (`G2-DEC-006`) |
| **`APPROVED_FOR_PRIVATE_RESEARCH_ONLY`** | **10** | `PGDA 90` (`4`: `LDEM/LDEC/LDSM`, `LDRM`, `LPSR`, `XYZI`), `PGDA 81` (`2`: `Mosaic`, `LDEC`), `PGDA 78` (`3`: `Primary DEMs`, `Uncertainty`, `XYZI`), `PGDA 69` (`1`: `2025 TIF/COG conversions`) — Owner authorized **Option A** (`G2-DEC-002`) under 6 conditions + Critical Qualification (Owner authorization != external legal permission); public redistribution **BLOCKED (`G2-DEC-003` Option A)** |
| **`CONDITIONAL_APPROVAL`** | **14** | Path-filtered PDS subsets (`LOLA GDR-pure`, `LROC NAC_DTM`, `LROC WAC_POLE`, `LROC WAC_ILLUM`, `LROC NAC_POLE_PSR`, `LOLA EXTRAS/ILLUM`), `PGDA 90 NAC overlays`, `PGDA 78 ROI/metadata`, `PGDA 104 Zenodo CC-BY-4.0` (`G2-DEC-007` conditional) & `PGDA 104 input lineage`, `NAIF SPICE Toolkit`, `Generic LSK/PCK/SPK`, `Generic Lunar FK`, `LRO SPICE PDS Bundle` |
| **`PENDING_PERMISSION`** | **1** | `LROC-CURATED-WEB-MEDIA` (`G2-DEC-008` blocked pending `G2-OQ-004`); **plus** `11` PGDA/P104 records separately requiring external clarification/reconciliation (`G2-OQ-001`, `G2-OQ-003`) before any public redistribution of PGDA LOLA files |
| **`INELIGIBLE`** | **12** | `SLDEM2013/2015`, `Chandrayaan-1 M3`, `Chandrayaan-1 Mini-SAR`, `USGS Artemis LGRS`, `Robbins Craters`, `LRO LEND (IKI Russia)`, `Mini-RF Bistatic (Arecibo-mixed)`, `LCROSS Earth Observatories`, `LROC DLR WAC_GLD100/WAC_CSHADE`, `NAIF-Mirrored Foreign Kernels`, `LOLA GDRVIS Browse`, `MIT EXTRAs Unsupported Mirror` |
| **`RESEARCH_REQUIRED`** | **2** | `PGDA-78-CLONES` (`G2-DEC-005` excluded; methodology unresolved), `NAIF-DSK-LUNAR-SHAPE` (file provenance/licensing unaudited) |

---

## 5. Key Findings & Major Governance Restrictions

1. **Archive Domain & `CC0-1.0` DOI Tags Are Not Proof of NASA Origin (`G2-DEC-001`, `G2-DEC-006`):**
   - NASA PDS DataCite DOIs stamp U.S. Government Work + `cc0-1.0` across foreign-built or multi-agency holdings (`10.17189/p89b-8w72` on Russian IKI's LEND; `10.17189/1520585` on APO Earth telescope observations; `10.17189/a6a1-mw73` enclosing DLR's `WAC_GLD100`/`WAC_CSHADE`; `10.17189/1520642` and `lrolol_1xxx/data/` enclosing JAXA Kaguya `SLDEM2015` right alongside `lola_gdr/`). Meanwhile USGS `10.5066/p14ksanw` carries `cc0-1.0` yet violates Section 3.1. Product-level directory allowlists and PDS label verification are mandatory.
2. **PGDA LOLA (`78`, `81`, `90`, `69`) Dual-Tier Regime (`G2-DEC-002` Option A + `G2-DEC-003` Option A):**
   - `10.60903/gsfcpgda-lola-spole` (`Product 90`) returns `"rightsList": []`, Product `81`/`78`/`69` pages carry no open redistribution license, and associated papers (`Barker et al. 2021, 2023`) involve non-federal MIT/Brown/UMD authors. Under `G2-DEC-002` **Option A**, controlled private M3 research acquisition may be considered after `G2-DEC-012` protections, Step 1–7 per-product term/provenance/quota checks, and restricted storage provisioning — subject to the Critical Qualification that Owner authorization is **not** external legal permission (public accessibility never proves private-use rights). Under `G2-DEC-003` **Option A**, ALL public PGDA-derived outputs remain strictly blocked across all 10 output types (rasters, normalized grids, terrain grids, PSR geometries, horizon profiles, site scores, candidate comparisons, public tiles, visualizations, and numerical/tabular outputs) pending `G2-OQ-001` written GSFC clearance and explicit Project Owner reconsideration.
3. **PGDA Product 104 (`G2-DEC-007` — `ACCEPTED_BY_PROJECT_OWNER — CONDITIONAL`):**
   - Zenodo `10.5281/zenodo.17954508` explicitly grants **`CC-BY-4.0`** for all `13` original 2022 Artemis III `.zip` SfS archives (~27.2 GB, exact MD5s published), funded under NASA CRESST II `80GSFC24M0006`. However, Zenodo Terms of Use v1.3 restrict Zenodo portal access **"for non-military purposes only"**, PGDA's landing DOI (`10.60903/gsfcpgda-sfs-a3clr`) still has `"rightsList": []` (`G2-OQ-003`), and `CC-BY-4.0` requires attribution + indication of changes. Underlying PGDA LOLA a-priori DEMs retain their own PGDA restrictions (`PGDA-104-INPUT-LINEAGE`).
4. **LROC Splits Strictly Into Public-Domain PDS Archives vs. Copyrighted Website Content (`G2-DEC-008`):**
   - `LROC Terms of Use` explicitly place PDS archives (`pds.lroc.im-ldi.com/data/`, `data.lroc.im-ldi.com/*`, `pds.nasa.gov`, `pds-imaging.jpl.nasa.gov`) **in the public domain**, while non-PDS website downloads, Featured Images, and curated interfaces (`©2026 NASA/GSFC/LROC... Arizona State University`, operated with Intuitive Machines per `PERSON.CAT`) remain blocked pending `G2-OQ-004` commercial permission.
5. **NAIF SPICE Software & Kernel Governance Are Legally Separate (`G2-DEC-010`, `G2-DEC-011`):**
   - The `NAIF SPICE Toolkit` (`CL#05-2438`, TSPA) prohibits re-hosting/mirroring unmodified Toolkits without written NAIF Manager permission, **while permitting** linking inside customer software (`SpiceyPy`). Conversely, unmodified NAIF/PDS kernels may be redistributed with NAIF credit and no implied endorsement — **but `lsk/`, `pck/`, and `fk/satellites/` lack NAIF checksum manifests** (`G2-OQ-005`), requiring raw HTTPS capture + local SHA-256 locking before use. Production kernel selection and custom CRS validation remain deferred to G3+ (`G2-DEC-011`).
6. **NASA Brand, Foreign-Copyright & Super Intelligence (SI) Attribution Rules (`G2-OQ-007`):**
   - NASA Media Guidelines clarify U.S. Government works carry the caveat *"Foreign copyrights may apply"*, disallow implied NASA endorsement or commercial logo misuse, and prohibit attributing AI/SI outputs directly to NASA (`"according to NASA"` banned for SI outputs).

---

## 6. Remaining Closeout Conditions, External Blockers & Five-Way Decision Distinction

1. **Authoritative Owner Decisions, Interim Ownership & Safeguards:** All 12 decisions (`G2-DEC-001`–`G2-DEC-012`) are recorded (`Option A` on `G2-DEC-002`/`003`), `G2-DEC-012` safeguards in `.gitignore`, `scripts/check_repository_policy.py` (+ tests), `services/simulator/src/simulator/ephemeris/manifests.py` (+ tests), and `.github/CODEOWNERS` are implemented in the uncommitted working tree, and retaining `@TheVicky1` as **interim** owner in `.github/CODEOWNERS` is **`ACCEPTED_BY_PROJECT_OWNER`** (explicitly **not** permanent multi-owner or dual-control governance).
2. **Mandatory Linux CI Gate (`PENDING`) & Final Owner Sign-Off:** Gate G2 **MUST NOT be marked `CLOSED`** until `.github/workflows/quality.yml` (`Core CI` -> `simulator-quality` on `ubuntu-24.04`, job `Simulator quality (Python 3.12)`) runs cleanly against the resulting commit/PR and executes all tests previously skipped on Windows (`1,087 passed, 157 skipped` on Windows, including `4` symlink tests and `153` `os.name != "posix"` descriptor/subprocess-pipe tests), plus `check_repository_policy.py`, Ruff lint/format, contract fixture, and `git diff --check`. Windows validation results are **not** a substitute for Linux validation; Linux CI has **not yet run** because changes remain uncommitted. Final Project Owner G2 closure sign-off is required after Linux CI passes.
3. **Unresolved External & Internal Questions (`G2_OPEN_QUESTIONS_AND_PERMISSION_REQUESTS.md`):**
   - `G2-OQ-001` (`UNRESOLVED — UNSENT DRAFT`): Written NASA GSFC PGDA clarification (`Erwan Mazarico`) blocking public redistribution of P78/P81/P90/P69 derivatives (`G2-DEC-003`).
   - `G2-OQ-002` (`UNRESOLVED — INCLUDED IN PGDA DRAFT`): PGDA written methodological evidence for `Product 78 Clones/` (`G2-DEC-005`).
   - `G2-OQ-003` (`OPEN — CONDITIONAL`): Reconciliation of empty PGDA P104 DOI `rightsList: []` vs. Zenodo `CC-BY-4.0` + non-military Zenodo v1.3 term review (`G2-DEC-007`).
   - `G2-OQ-004`–`G2-OQ-007`: ASU LROC web media (`G2-DEC-008`, bypassed for PDS-only), NAIF missing upstream hashes (`G2-DEC-010`), `jpl.nasa.gov` browser WAF check (`HTTP 403` to `urllib`), NASA Brand SI copy check (`deferred`).
   - **`G2-OQ-008` (`OPEN`):** Permanent role-specific and multi-owner `.github/CODEOWNERS` GitHub handle assignment remains pending without inventing handles (NOT closed by interim `@TheVicky1` acceptance).
4. **Separate Per-Product Gate Required Prior to Any Download:** G2 closeout separates (i) **Governance approval** (`G2-DEC-001`–`012`), (ii) **Private research acquisition eligibility** (`G2-DEC-002`), (iii) **Product-specific acquisition readiness** (per-product Steps 1–7 legal/quota/checksum tickets — not yet executed for any product), (iv) **Public redistribution permission** (blocked for PGDA via `G2-DEC-003`), and (v) **Scientific validation** (`G2-DEC-011` CRS/SPICE G3+ gates).

