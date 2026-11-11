# LOLA Data Governance Assessment

- **Project:** Aurora — Lunar Landing Site Navigator
- **Gate:** G2 — Data Governance & Acquisition Approval
- **Verification Date:** 2026-11-11
- **Status:** Project Owner Decisions Recorded (`G2-DEC-001`–`G2-DEC-012`: **`OPTION A`** selected for `G2-DEC-002` and `G2-DEC-003`, `G2-DEC-012` safeguards implemented) — Closeout Verification Pending *(Formal Project Owner G2 gate closure remains pending; external clarification `G2-OQ-001` remains unresolved.)*
- **Non-Legal-Advice Notice:** This document establishes engineering governance controls based on verified primary archive records, DOIs, catalogs, and repository history. It is not formal legal advice.

---

## 1. Executive Resolution of the M1–G2 "LOLA Redistribution" Conflict

Repository inspection confirmed a pre-existing documentation conflict (**Conflict 1**):

- **Prior M1 Record (`docs/DECISION_LOG.md`, `docs/data/`):** Decision `D-013` and `D-016` kept Site 01 / LOLA PGDA acquisition blocked on *"product-specific redistribution clarification"*, supported by `docs/data/LOLA_DATA_USAGE_AND_ATTRIBUTION.md` and an unsent draft in `docs/data/LOLA_CLARIFICATION_REQUEST_DRAFT.md` addressed to `Erwan Mazarico`.
- **G0 Blanket Claim (`docs/data-acquisition/DATA_GOVERNANCE_AND_REDISTRIBUTION_REGISTER.md`):** Claimed without exception that PGDA Products `78`, `81`, `90`, and `69` were in the *"worldwide public domain"*.
- **G2 Forensic Finding (`2026-11-11`):**
  1. **Core PDS LOLA Holdings (`EDR`, `RDR`, `RADR`, `SHADR`, pure `data/lola_gdr/`)** carry official NASA PDS DataCite metadata (`10.17189/1520652`, `10.17189/1520642`) declaring U.S. Government Work (*"Foreign copyrights may apply"*) **and** SPDX `cc0-1.0`. However, the `LRO-L-LOLA-4-GDR-V1.0` volume mixes pure LOLA (`data/lola_gdr/`) with **JAXA Kaguya co-registered `sldem2015/`** (`NON_NASA_ORIGIN`), requiring a strict path allowlist.
  2. **GSFC PGDA LOLA Special Products (`78`, `81`, `90`, `69`)** do **not** declare `cc0-1.0` or any open redistribution license. DataCite `10.60903/gsfcpgda-lola-spole` returns `"rightsList": []`, Product `78`/`81`/`69` pages specify only citation instructions and links to general NASA Media Guidelines, and key underlying papers (`Barker et al. 2021`, `Barker et al. 2023`) include **non-federal academic co-authors** (MIT, Brown University, University of Maryland).
  3. **M1 `D-013`/`D-016` Caution Preserved Under `G2-DEC-002` & `G2-DEC-003` (`OPTION A`):** Public redistribution of all PGDA LOLA (`78`, `81`, `90`, `69`) derived outputs remains strictly **`BLOCKED PENDING CLARIFICATION`** (`G2-DEC-003` Option A / `G2-OQ-001`), superseding G0's blanket *"public domain"* assertion (`G2-DEC-004`). Controlled private internal research acquisition (`G2-DEC-002` Option A) is authorized solely under strict repository/storage/terms prerequisites and the Critical Qualification that Project Owner authorization is **not** external legal permission.

---

## 2. Granular Product-Tier Distinctions (7 LOLA & Related Product Tiers)

Aurora MUST never treat "LOLA" as a single legal or technical entity. Governance separates seven distinct tiers:

| LOLA / Related Tier | Canonical G2 Product ID(s) | Host & Verified Terms (`2026-11-11`) | Provenance & Technical Caveats | G2 Eligibility Status |
|---|---|---|---|---|
| **1. Raw LOLA PDS Telemetry** | `LRO-L-LOLA-2-EDR-V1.0` | PDS Geosciences (`edr_ds.cat`); `CC0-1.0` + U.S. Gov Work | Raw spacecraft range/pulse telemetry; not a gridded terrain DEM; preserve PDS3 labels | `APPROVED_FOR_ACQUISITION` |
| **2. Derived PDS Core LOLA Products** | `LRO-L-LOLA-3-RDR-V1.0`, `3-RADR`, `5-SHADR`, `4-GDR-V1.0-PURE`, `LOLA-PDS-EXTRAS-ILLUM` | PDS Geosciences (`10.17189/1520652`, `10.17189/1520642`); `CC0-1.0` + U.S. Gov Work | `LRO-L-LOLA-4-GDR-V1.0` **MUST** enforce `data/lola_gdr/` allowlist & exclude `data/sldem2015/` (Kaguya SELENE). `LOLA-GDRVIS-BROWSE` (`browinfo.txt`) and `MIT-EXTRAS-ILLUM-MIRROR` (`README_ILLUMINATION_2016.TXT` unsupported mirror) are `INELIGIBLE`. | `APPROVED_FOR_ACQUISITION` (`RDR/RADR/SHADR`) / `CONDITIONAL_APPROVAL` (`GDR-PURE`, `EXTRAS-ILLUM`) / `INELIGIBLE` (`SLDEM2015`, `GDRVIS`, `MIT-EXTRAS`) |
| **3. PGDA Product 78 (Site-Specific 5 m/px Suite)** | `PGDA-78-PRIMARY-DEMS`, `PGDA-78-UNCERTAINTY`, `PGDA-78-XYZI`, `PGDA-78-CLONES`, `PGDA-78-ROI-ANCILLARY` | GSFC PGDA (`pgda.gsfc.nasa.gov/products/78`, `LOLA_5mpp/README`); no open data license; `Barker et al. (2021)` | Separate product from P81 (10 sites != all Artemis regions); `.xyzi` uses **kilometres** (unit hazard); `100 Clones` (`Clones/`) remain excluded from ingestion and uncertainty propagation (`RESEARCH_REQUIRED` / `G2-DEC-005` — generation methodology unresolved pending `G2-OQ-002`). | `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` (`Primary/Uncertainty/XYZI` — Option A) / `CONDITIONAL_APPROVAL` (`ROI`) / `RESEARCH_REQUIRED` (`Clones`) |
| **4. PGDA Product 81 (South Pole 5 m/px Mosaic)** | `PGDA-81-LDEM-MOSAIC`, `PGDA-81-LDEC-SUPPORT` | GSFC PGDA (`pgda.gsfc.nasa.gov/products/81`); no PGDA DOI or open data license; `Barker et al. (2021)` | Strict **`87.5°S–90°S`** domain (97 tiled fields); `5/13/1/7` candidate coverage summary is **provisional**; **`LDEC` is an observation-support / shot-count layer, NOT a definitive interpolation detector**; distinguish interpolated fills from direct hits. | `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` (`Option A`) |
| **5. PGDA Product 90 (Multi-Resolution Polar Suite)** | `PGDA-90-LDEM-LDEC-LDSM`, `PGDA-90-LDRM`, `PGDA-90-LPSR`, `PGDA-90-XYZI`, `PGDA-90-NAC-OVERLAYS` | GSFC PGDA (`10.60903/gsfcpgda-lola-spole` -> `"rightsList": []`); `Barker et al. (2023)` | G0/G1 HTTP `HEAD` file sizes are provisional; `LDEM_80S/60S.XYZI` (~61 GiB) deferred by quota; `LPSR` is modeled 20 mpp PSR requiring multi-file ESRI sidecar verification; `LDRM` COGs must read full-res IFD only; NAC overlays require dual-instrument credit. | `APPROVED_FOR_PRIVATE_RESEARCH_ONLY` (core DEM/LDRM/LPSR/XYZI — Option A) / `CONDITIONAL_APPROVAL` (NAC overlays) |
| **6. LOLA Inputs to PGDA Product 104** | `PGDA-104-SFS-ZENODO` vs. `PGDA-104-INPUT-LINEAGE` | Zenodo `10.5281/zenodo.17954508` declares **`CC-BY-4.0`** (`Bertone et al. 2025`, `80GSFC24M0006`); Zenodo Terms v1.3: **"for non-military purposes only"**; PGDA `10.60903/gsfcpgda-sfs-a3clr` has `"rightsList": []` | `CC-BY-4.0` covers the 13 original 2022 Artemis III `.zip` SfS DEMs (~27.2 GB). It **DOES NOT** retroactively re-license underlying PGDA LOLA 78/90 a-priori rasters (`PGDA-104-INPUT-LINEAGE`). Coverage spans the 13 original 2022 sites only (not October 2024's 9-region list) and exhibits SfS shading/albedo uncertainties. | `CONDITIONAL_APPROVAL` (`G2-DEC-007` conditional) |
| **7. Aurora-Generated Derivatives** | Non-PGDA vs. PGDA-derived (`data/derived/`) | Governed by **strictest-input inheritance rule** (`G2-DEC-003` Option A) + NASA Media Guidelines (non-endorsement + SI rule) | Horizons, masks, slopes, solar curves, rankings, and renders inherit input restrictions. Under `G2-DEC-003` (`OPTION A`), ALL PGDA-derived public outputs (rasters, normalized/derived grids, PSRs, horizon profiles, site scores, comparisons, tiles, visuals, and scalar/tabular summaries) stay **blocked pending `G2-OQ-001`**. P104 derivatives follow `CC-BY-4.0` attribution + modification notices. | `BLOCKED PENDING CLARIFICATION` (`G2-DEC-003` Option A) / `CONDITIONAL` (P104 & PDS `GDR-PURE`) |

---

## 3. Permissibility Across All Nine Usage Tiers

| Usage Tier | Core PDS Pure LOLA (`LOLA-4-GDR-PURE` / `RDR` / `EXTRAS-ILLUM`) | GSFC PGDA Products (`78`, `81`, `90`, `69`) | PGDA `78` `Clones/` | PGDA Product `104` (Zenodo `CC-BY-4.0`) |
|---|---|---|---|---|
| **1. Downloading for internal research** | **PERMITTED** (allowlist `data/lola_gdr/` only) | **ELIGIBLE PRIVATELY UNDER `G2-DEC-002` OPTION A** (requires `G2-DEC-012` repo safeguards, Step 4/7 private-terms check, controlled storage; Owner authorization != external legal permission; `P90 XYZI` quota-gated) | **BLOCKED (`G2-DEC-005`)** (`RESEARCH_REQUIRED` until methodology confirmed) | **CONDITIONAL (`G2-DEC-007`)** (check Zenodo v1.3 non-military term + `CC-BY-4.0` + MD5->SHA-256 + input lineage) |
| **2. Storing in private project storage** | **PERMITTED** (gitignored `data/{raw,normalized}/`) | **PERMITTED** (strict access-controlled private store only; audit logged) | **BLOCKED** (do not ingest into M3 storage) | **PERMITTED** (gitignored `data/{raw,normalized}/`) |
| **3. Processing to compute terrain metrics & horizon profiles** | **PERMITTED** | **PERMITTED PRIVATELY** (follow P81 `87.5°S–90°S`, `LDEC` support caveat, P78 `.xyzi` km check, P69/P90 full-res COG IFD rule) | **BLOCKED** | **CONDITIONAL** (model SfS biases & document 2022 13-site limit) |
| **4. Generating visualizations & screenshots** | **PERMITTED PRIVATELY** | **PERMITTED PRIVATELY** (label source product ID & resolution) | **BLOCKED** | **PERMITTED** |
| **5. Publishing derived horizon profiles / terrain metrics / rankings / summary tables** | **PERMITTED** (`CC0-1.0` + PDS/LOLA citation + non-endorsement + SI notice) | **BLOCKED UNDER `G2-DEC-003` OPTION A PENDING `G2-OQ-001`** (no scalar summary/score/table exemption; reconsideration requires documented analysis & Owner sign-off) | **BLOCKED** | **PERMITTED** under `CC-BY-4.0` (credit `Bertone et al. 2025` + creators + `10.5281/zenodo.17954508` + change notice + Zenodo non-military notice) |
| **6. Publishing screenshots or rendered visual outputs** | **PERMITTED** (with NASA/PDS citation & non-endorsement; avoid implying NASA endorsement) | **BLOCKED UNDER `G2-DEC-003` OPTION A PENDING `G2-OQ-001`** (prevent unapproved public exposure) | **BLOCKED** | **PERMITTED** under `CC-BY-4.0` attribution + modification statement + non-endorsement |
| **7. Publishing cropped / reprojected / normalized LOLA rasters** | **CONDITIONAL** (`LOLA-4-GDR-V1.0-PURE` verified pure subset outside Git/CI, with PDS attribution + transform log) | **BLOCKED UNDER `G2-DEC-003` OPTION A** (`rightsList: []`; public PGDA raster redistribution unverified) | **BLOCKED** | **CONDITIONAL** under `CC-BY-4.0` attribution + indicated changes (never bulk raw binaries in Git/CI) |
| **8. Serving LOLA-derived tiles or rasters via a public web API or CDN** | **CONDITIONAL** (`GDR-PURE` external tile store permitted with attribution; Git/CI excluded) | **BLOCKED UNDER `G2-DEC-003` OPTION A** (strict prohibition on serving raw, normalized, or derived PGDA rasters/PSR shapes via public API) | **BLOCKED** | **CONDITIONAL** (only via external storage if `CC-BY-4.0` + change log + non-military scope upheld & owner-approved) |
| **9. Redistributing raw / original NASA PGDA LOLA files** | **PDS ONLY — DISCOURAGED/AVOIDED** (legally `CC0-1.0`, but operational policy directs users to canonical NASA PDS URLs) | **PROHIBITED / BLOCKED** (never mirror or re-host PGDA files; pending written NASA/GSFC authorization) | **PROHIBITED** | **PROHIBITED AS RAW BULK IN REPO;** external share legally `CC-BY-4.0`, but Aurora policy points users to `10.5281/zenodo.17954508` |

---

## 4. Explicit Answers to All Ten Priority LOLA Governance Questions

### Question 1: Does *"LOLA redistribution restriction"* refer to official PDS `LRO-L-LOLA-*` datasets or GSFC PGDA products (`78`, `81`, `90`, `69`), or both?
It refers **primarily to the GSFC PGDA special products (`78`, `81`, `90`, `69`)**, **plus a separate structural exclusion inside `LRO-L-LOLA-4-GDR-V1.0` (`sldem2015/`)**:
- Official core PDS LOLA holdings (`EDR`, `RDR`, `RADR`, `SHADR`, and `LOLA-4-GDR` `data/lola_gdr/` files) carry DataCite `cc0-1.0` + U.S. Government Work declarations (`10.17189/1520652`, `10.17189/1520642`).
- By contrast, GSFC PGDA pages (`products/78`, `products/81`, `products/90`, `products/69`) carry **no open data license** (`10.60903/gsfcpgda-lola-spole` returns `"rightsList": []`), cite general NASA Media Guidelines + academic papers with non-federal co-authors, and directly drove Aurora M1 Decisions `D-013` and `D-016`.
- Simultaneously, `LRO-L-LOLA-4-GDR-V1.0` hosts `sldem2015/` (LOLA + JAXA SELENE Kaguya TC), which is **`INELIGIBLE`** under Aurora's strict NASA-only rule.

### Question 2: What legal or policy differences exist between PGDA 78, PGDA 81, PGDA 90, and core PDS LOLA GDR?
- **Core PDS `LRO-L-LOLA-4-GDR-V1.0` (`data/lola_gdr/`):** Archived under formal PDS3 peer review, assigned DataCite `10.17189/1520642` declaring U.S. Gov Work + `CC0-1.0`, explicit `.LBL` provenance, and no non-PDS co-creator ambiguities inside `lola_gdr/`.
- **PGDA 78 (`LOLA_5mpp/`) & PGDA 81 (`South Pole Mosaic`):** Science-team contributed value-added 5 m/px special products tied to `Barker et al. (2021)` (with MIT/Brown co-authors), lacking dedicated DataCite PD/CC0 declarations and missing explicit public redistribution terms. Product 78 covers 10 discrete sites (with undocumented `Clones/` and km `.xyzi`); Product 81 mosaics 97 fields across `87.5°S–90°S`.
- **PGDA 90 (`LOLA South Pole Suite`):** Has a DataCite DOI (`10.60903/gsfcpgda-lola-spole`), but its `rightsList` metadata array is **explicitly empty (`[]`)** and its creator list spans NASA GSFC, MIT, Brown, and UMD (`Barker et al. 2023`). Therefore none of `78`, `81`, or `90` enjoys confirmed `CC0-1.0` redistribution parity with core PDS LOLA `GDR`.

### Question 3: Are there specific author, co-creator, university, or instrument-team restrictions?
Public records show:
- `Barker et al. (2021)` (P78/P81) and `Barker et al. (2023)` (P90) combine **NASA GSFC federal civil servants** (`G. A. Neumann`, `D. E. Smith`, `E. Mazarico`, `M. K. Barker`) with **non-federal co-authors** affiliated with **MIT** (`M. T. Zuber`, MIT LOLA node `imbrium.mit.edu`), **Brown University** (`J. W. Head`), and **University of Maryland / CRESST II** (`S. Bertone` on P104, etc.).
- Because U.S. copyright waiver (`17 U.S.C. § 105`) applies specifically to works prepared by U.S. Government officers/employees as part of official duties, grant-funded or cooperative-agreement university software/gridding contributions can involve grantee institutional rights unless expressly waived (`CC0` / `CC-BY-4.0`) in the release. Public PGDA records do **not** publish grant IP waivers for `78/81/90/69`, creating uncertainty (not proof of restriction, but `ACCESSIBLE_BUT_REUSE_UNCLEAR`).
- Additionally, MIT's mirror (`imbrium.mit.edu/EXTRAS/ILLUMINATION/README_ILLUMINATION_2016.TXT`) states `"not supported by the PDS or the LOLA Science Team"` and is rejected in favor of canonical PDS `EXTRAS`.

### Question 4: Are academic citations legally required licence conditions or scholarly attribution norms, and how should Aurora treat both?
- For **`LOLA-4-GDR-V1.0-PURE` (`CC0-1.0`)**: Scholarly citations (`Smith et al. 2010`, `Neumann 2011`) are **normative scientific and PDS acknowledgment requirements**, not copyright license conditions; however, NASA Media Guidelines' non-endorsement rule and *"Foreign copyrights may apply"* notice still require clear provenance/credit.
- For **`PGDA-104-SFS-ZENODO` (`CC-BY-4.0`)**: Attribution (`Bertone et al. 2025`, all creators, DOI `10.5281/zenodo.17954508`, NASA `80GSFC24M0006`) and indication of modifications are **legally enforceable license obligations**.
- For **`PGDA 78/81/90/69`**: Only citation requests (`Barker et al. 2021/2023`, `Mazarico et al. 2011`) appear publicly; **Aurora policy treats every requested dataset paper citation, DOI, curator credit, transformation log, and non-endorsement disclaimer as mandatory metadata across all derived outputs.**

### Question 5: May Aurora download LOLA PGDA files privately for local or backend research?
- **Project Owner Decision (`G2-DEC-002` `OPTION A` — `ACCEPTED_BY_PROJECT_OWNER`):** Private research acquisition of NASA GSFC PGDA Products `78`, `81`, `90`, and `69` is authorized solely for controlled internal M3 research, prototyping, terrain evaluation, roughness analysis, horizon-profile evaluation, and PSR/illumination benchmarking, conditional upon: (1) completion of `G2-DEC-012` mandatory repository protections, (2) product-specific provenance and reuse eligibility checks, (3) compliance with applicable source and archive terms, (4) controlled access-restricted storage, (5) no public redistribution while `G2-DEC-003` remains blocked, and (6) all existing product-specific technical/scientific restrictions remaining in force.
- **Critical Qualification:** Project Owner authorization is **not** external legal permission. If private acquisition or internal research rights for a particular product cannot be established from authoritative terms, that product MUST remain blocked pending clarification (`Step 4` / `Step 7`). Never infer private-use permission from public HTTPS accessibility.

### Question 6: May Aurora compute horizon angles and visibility metrics internally from LOLA PGDA rasters?
**YES inside private controlled research pipelines**, subject to five mandatory technical/governance constraints:
1. Enforce G0/G1 carry-forward limits: `PGDA 81` strictly bounded to `87.5°S–90°S` (provisional `5/13/1/7` counts); `LDEC` treated strictly as shot-count/support, not interpolation truth; `PGDA 78 .xyzi` parsed in **km**; `PGDA 69`/`90` COGs sampled from full-resolution IFDs only; `PGDA-78-CLONES` excluded from ingestion and uncertainty propagation (`G2-DEC-005`, `RESEARCH_REQUIRED`).
2. Keep raw, verified, normalized, and derived rasters strictly inside private access-controlled tiers (`data/{raw,normalized,derived}/`, never public Git, CI, Docker, or public APIs).
3. Tag every computed output with immutable input provenance (`product_id`, `sha256`, `redistribution_status: BLOCKED_PENDING_CLARIFICATION`).
4. Never use PGDA `LOLA_5mpp` MIT mirrors (`imbrium.mit.edu`) where canonical NASA GSFC PGDA or PDS paths exist, and never claim G2-validated CRS until G3+ projection tests pass.

### Question 7: May Aurora serve or redistribute normalized LOLA terrain subsets?
- **From PGDA `78`, `81`, `90`, `69`:** **NO (`BLOCKED PENDING CLARIFICATION` — `G2-DEC-003` Option A).** Cropped, reprojected, tiled, or format-converted subsets preserve original spatial elevation values and cannot be served via public APIs, static tiles, GitHub Releases, or CDNs without resolving `G2-OQ-001`.
- **From `LRO-L-LOLA-4-GDR-V1.0-PURE`:** **CONDITIONAL (`CC0-1.0`).** Allowed externally only after automated path verification proves zero `sldem2015/` mixing, with full PDS attribution + transformation provenance + non-endorsement notice, and still excluded from public Git commits and CI artifacts.

### Question 8: May Aurora publish derived non-raster outputs (horizon profiles, shadow masks, site scores, visual renders) computed from LOLA PGDA?
- **Authoritative Policy (`G2-DEC-003` `OPTION A` — `ACCEPTED_BY_PROJECT_OWNER`):** All PGDA-derived public outputs remain blocked while relevant external permission questions (`G2-OQ-001`) are unresolved, including original PGDA rasters, normalized/reprojected PGDA raster data, derived terrain grids, PSR geometries, horizon profiles, site scores, candidate comparison outputs derived from PGDA data, public map tiles, public visualization assets, and numerical or tabular outputs derived from restricted products. **Do not assume that scalar summaries, scores, profiles, or visualizations are automatically exempt from source-data restrictions.** Reconsideration requires documented permission analysis and explicit Project Owner approval.
- **Permitted Non-PGDA Path:** Derived horizon profiles, visibility metrics, rankings, and visual renders computed cleanly from **`LRO-L-LOLA-4-GDR-V1.0-PURE` (`CC0-1.0`)**, **`LRO-L-LROC-5-RDR-NAC-DTM` (`CC0-1.0`)**, or **`PGDA-104-SFS-ZENODO` (`CC-BY-4.0`)** (with required `CC-BY-4.0` attribution + modification log + non-military notice) remain viable for separate downstream public review outside bulk Git/CI once G3+ CRS and technical verification pass (`G2-DEC-007` / `G2-DEC-011`).

### Question 9: What changes if PGDA Product 104 is used alongside or instead of PGDA 78, 81, or 90?
- **Legal/Redistribution Improvement:** Zenodo `10.5281/zenodo.17954508` explicitly grants **`CC-BY-4.0`** across all 13 original 2022 Artemis III `.zip` SfS packages (~27.2 GB, published MD5s), resolving the empty-license ambiguity that blocks PGDA `78/81/90` public derivatives—provided all `G2-DEC-007` conditions pass (`CC-BY-4.0` & attribution verification, Zenodo record/version check, Zenodo v1.3 **"for non-military purposes only"** review, NASA origin & input-lineage compliance, and reconciling `G2-OQ-003`).
- **Technical & Governance Non-Equivalence (Cannot Simply Replace P81/P90/P78):**
  1. **Spatial Gap:** Product 104 covers the **original 13 Artemis III regions (2022)**, **not** October 2024's revised 9-region inventory (notably lacking regional south-polar continuity outside the 13 sites) and **cannot** substitute for regional lower-resolution `P90`/`GDR-PURE` far-field horizon context.
  2. **Methodology Risk:** Product 104 applies Ames Stereo Pipeline (ASP) Shape-from-Shading (`LROC NAC` + `LOLA` a-priori), introducing illumination/albedo artifacts not present in pure altimetry.
  3. **No Retroactive Re-Licensing (`PGDA-104-INPUT-LINEAGE`):** `CC-BY-4.0` on Product 104 outputs does **not** grant `CC-BY-4.0` or `CC0-1.0` rights over standalone `PGDA 78` or `PGDA 90` DEMs.

### Question 10: If external clarification is needed, what exact question, recipient, and fallback strategy apply?
- **Primary Clarifications (`G2_OPEN_QUESTIONS_AND_PERMISSION_REQUESTS.md` — Unresolved & Unsent):**
  - **`G2-OQ-001`:** Formal clarification to **Dr. Erwan Mazarico** (NASA GSFC PGDA / LOLA curator, building on and superseding M1's unsent `docs/data/LOLA_CLARIFICATION_REQUEST_DRAFT.md`) asking for written licensing/redistribution status of PGDA `78`, `81`, `90`, and `69` across (a) private research use, (b) derived numerical horizon/visibility metrics, (c) visual renders, and (d) normalized/derived tile redistribution.
  - **`G2-OQ-002`:** Companion confirmation on `PGDA-78-CLONES` (`100` files/site) generation methodology and release terms (`G2-DEC-005`).
  - **`G2-OQ-003`:** PGDA + CRESST II clarification reconciling `10.60903/gsfcpgda-sfs-a3clr` empty `rightsList: []` with Zenodo `10.5281/zenodo.17954508` `CC-BY-4.0` (`G2-DEC-007`).
- **Fallback Strategy While External Clarifications Remain Unresolved:**
  1. Enforce Aurora's approved two-track separation: consider PGDA `78/81/90/69` strictly for controlled private research under `G2-DEC-002` Option A & Step 4/7 private-terms checks while blocking ALL 10 public output classes under `G2-DEC-003` Option A until `G2-OQ-001` closes.
  2. Build Aurora's public/redistributable real-data pipeline cleanly on **`LRO-L-LOLA-4-GDR-V1.0-PURE`** (`CC0-1.0`), **`LRO-L-LROC-5-RDR-NAC-DTM`** (`CC0-1.0`), **`LOLA-PDS-EXTRAS-ILLUM`** (`CC0-1.0`), **`LROC-WAC-ILLUM-PDS`** / **`LROC-PSR-ATLAS-PDS`** (`CC0-1.0`), and (for the 13 2022 Artemis III sites, pending `G2-DEC-007` & `G2-OQ-003` checks) **`PGDA-104-SFS-ZENODO`** (`CC-BY-4.0`).

---

## 5. Summary Governance Classification Rule for Code & CI Manifests

Every LOLA-related asset manifest in `data/manifests/` MUST store and enforce:

- `product_id`: exact canonical ID from `DATA_LICENSING_AND_REDISTRIBUTION_MATRIX.md`
- `origin_class`: `NASA_ORIGIN_VERIFIED` (must reject `NON_NASA_ORIGIN` such as `sldem2015/`)
- `redistribution_tier`: `PDS_CC0_CONFIRMED` | `ZENODO_CC_BY_4_0_CONDITIONAL` | `PGDA_PRIVATE_RESEARCH_ONLY_BLOCKED_PUBLIC` | `EXCLUDED_RESEARCH_REQUIRED` | `INELIGIBLE`
- `blocking_open_question`: e.g. `G2-OQ-001`, `G2-OQ-002`, `G2-OQ-003` (mandatory non-null whenever public redistribution is blocked)

