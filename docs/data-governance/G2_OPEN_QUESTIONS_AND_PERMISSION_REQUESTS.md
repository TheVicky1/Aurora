# G2 Open Questions and Permission Requests

- **Project:** Aurora — Lunar Landing Site Navigator
- **Gate:** G2 — Data Governance & Acquisition Approval
- **Verification Date:** 2026-11-11
- **Critical Safeguard:** **NO external emails, portal tickets, or permission requests have been sent during G2.** Every template below is strictly an **`UNSENT DRAFT`** requiring explicit Project Owner authorization, institutional sender details, and final review prior to dispatch.

---

## Summary Index of Open Questions (`G2-OQ-001` – `G2-OQ-008`)

| ID | Subject | Institutional Contact / Channel | Blocking Scope | Current Status |
|---|---|---|---|---|
| `G2-OQ-001` | PGDA Products `78`, `81`, `90`, `69` licensing & derived output redistribution | NASA GSFC PGDA / LOLA Curator (**Dr. Erwan Mazarico**) | Blocks public redistribution of all 10 PGDA-derived output classes under `G2-DEC-003` Option A (rasters, normalized/derived grids, PSRs, horizon profiles, site scores, comparisons, tiles, visuals, numerical/tabular outputs); private research via `G2-DEC-002` Option A also requires verified private-use rights per product | `UNRESOLVED — UNSENT DRAFT` (supersedes/updates M1 `docs/data/LOLA_CLARIFICATION_REQUEST_DRAFT.md`) |
| `G2-OQ-002` | PGDA Product `78` `Clones/` (`100` files/site) methodology & release terms | NASA GSFC PGDA / LOLA Curator (**Dr. Erwan Mazarico** / Dr. M. K. Barker) | Blocks ingestion & uncertainty propagation of `PGDA-78-CLONES` (`RESEARCH_REQUIRED` / `G2-DEC-005`) | `UNRESOLVED — INCLUDED IN PGDA DRAFT` |
| `G2-OQ-003` | PGDA Product `104` DOI `rightsList: []` vs. Zenodo `CC-BY-4.0` + Zenodo v1.3 non-military clause | NASA GSFC PGDA (`pgda@gsfc` / `E. Mazarico` / `S. Bertone`) + Project Owner review | Blocks final closure of metadata discrepancy; conditional consideration under `G2-DEC-007` requires `CC-BY-4.0`, Zenodo record/version, non-military term & input-lineage verification | `OPEN — CONDITIONAL` |
| `G2-OQ-004` | LROC curated non-PDS web imagery/atlas commercial permission | Arizona State University / LROC Science Operations (`lroc.im-ldi.com/terms-of-use/`) | Curated LROC web media (`LROC-CURATED-WEB-MEDIA`) remains blocked from public redistribution under `G2-DEC-008`; **no impact** on PDS `/data/` URLs | `OPEN — BLOCKED BY G2-DEC-008 (BYPASSED FOR PDS-ONLY)` |
| `G2-OQ-005` | NAIF generic kernel checksum manifests (`lsk/`, `pck/`, `fk/satellites/`) & `.bpc` verification | NASA JPL NAIF Group (`naif.jpl.nasa.gov`) + internal engineering check | Requires local SHA-256 locking (`G2-DEC-010`) and future G3 confirmation of actual `1.7 MB` vs frozen G1 doc `15.0 MiB` `.bpc` baseline (`ephemeris/manifests.py` fixed under `G2-DEC-012`) | `OPEN — MITIGATED BY LOCAL SHA-256` |
| `G2-OQ-006` | Manual browser inspection of `jpl.nasa.gov` Image Use Policy (`HTTP 403` to automated `urllib`) | Project Owner / Human Operator browser access (`jpl.nasa.gov/jpl-image-use-policy`) | Needed to confirm general JPL web media text archived behind Cloudflare/WAF | `OPEN — HUMAN CHECK REQUIRED` |
| `G2-OQ-007` | NASA Brand Center non-endorsement & Super Intelligence (`"according to NASA"` prohibition) UI/copy check | NASA Brand Center (`nasa-merchandise-&-brand-team@mail.nasa.gov`) / Project Owner | Pre-launch check required only if shipping public AI-generated NASA commentary or graphical branding | `DEFERRED TO PRE-PUBLIC RELEASE` |
| `G2-OQ-008` | Permanent multi-owner / role-specific `.github/CODEOWNERS` assignment (`Conflict 4`) | **Project Owner / Repository Admin** | Interim single-owner `@TheVicky1` in `.github/CODEOWNERS` is `ACCEPTED_BY_PROJECT_OWNER` (explicitly NOT permanent multi-owner or dual-control governance); permanent role-specific / multi-owner GitHub handle assignment remains pending without inventing handles | `OPEN` |

---

## Detailed Open Questions, Official Channels, UNSENT Drafts & Closure Evidence

### `G2-OQ-001` — GSFC PGDA Products `78`, `81`, `90`, and `69` Usage & Redistribution Clarification
- **Unresolved Gap:** PGDA `10.60903/gsfcpgda-lola-spole` returns `"rightsList": []`, Product `78`/`81`/`69` pages omit explicit open licenses, and underlying publications (`Barker et al. 2021, 2023`) include non-federal university co-authors (MIT, Brown, UMD). It is unverified whether NASA GSFC/PGDA considers all derived metrics, normalized rasters, PSR extracts, and rendered graphics redistributable under U.S. public-domain/CC0 norms or restricted by academic co-creator terms. *(Note: M1 previously prepared an unsent draft in `docs/data/LOLA_CLARIFICATION_REQUEST_DRAFT.md` anchored only to Site 01 / LOLA; G2 expands this inquiry across `78`, `81`, `90`, and `69`.)*
- **Official Contact / Channel:** **Dr. Erwan Mazarico** (NASA GSFC Planetary Geodesy Data Archive / LOLA Science Team curator — profile: `https://science.gsfc.nasa.gov/sci/bio/erwan.m.mazarico`; contact email to be filled by Project Owner from GSFC directory prior to dispatch).

> **UNSENT DRAFT — DO NOT SEND WITHOUT PROJECT OWNER AUTHORIZATION**
>
> **Subject:** Data Licensing & Redistribution Clarification for NASA GSFC PGDA Products 78, 81, 90, and 69 (Aurora Lunar Landing Site Navigator)
>
> Dear Dr. Mazarico,
>
> I am writing on behalf of the **Aurora — Lunar Landing Site Navigator** engineering project to confirm the exact reuse and redistribution terms for NASA GSFC PGDA LOLA products (`78`, `81`, `90`, and `69`), including DataCite DOI `10.60903/gsfcpgda-lola-spole`.
>
> While core PDS LOLA holdings (`LRO-L-LOLA-*-V1.0`) declare `CC0-1.0` / U.S. Government Work in DataCite metadata, the PGDA landing pages and DOI `10.60903/gsfcpgda-lola-spole` list paper citations (`Barker et al. 2021, 2023`; `Mazarico et al. 2011`) alongside an empty `rightsList`, and the publications include co-authors from non-federal institutions (MIT, Brown, UMD).
>
> Could you please clarify in writing:
> 1. Are PGDA Products `78` (`LOLA_5mpp`), `81` (`South Pole Mosaic`), `90` (`LDEM/LDEC/LDSM/LDRM/LPSR/XYZI`), and `69` (`Illumination GeoTIFF/COG`) treated as unrestricted U.S. Government / public-domain data, or do non-federal co-author or institutional conditions apply?
> 2. Specifically, may an open-source research/web application (with full citation attribution and non-endorsement notice):
>    (a) store private copies internally to compute lunar terrain slope, PSR metrics, and horizon profiles;
>    (b) publish non-raster derived outputs (computed horizon elevation masks, solar exposure percentages, candidate rankings, and preview PNG renders) without redistributing the source GeoTIFFs;
>    (c) serve cropped, reprojected, or derived GeoTIFF/tile subsets publicly via an API or portal; and
>    (d) permit downstream users to use those derived outputs in commercial or educational settings?
> 3. Also (see companion question `G2-OQ-002`): what is the generation methodology and intended statistical usage of the `100` files in each `LOLA_5mpp/*/Clones/` directory under Product `78`?
>
> Thank you very much for your guidance and stewardship of the LOLA PGDA archive.
>
> Sincerely,  
> *[Project Owner Name / Organization / Contact Email]*

- **Evidence Required to Close:** Written reply from PGDA / NASA GSFC curator or NASA GSFC Open Data / STI office explicitly addressing items (1)–(3), plus Project Owner `DECISION_LOG.md` sign-off lifting `D-013`/`D-016` and `G2-DEC-003`.

---

### `G2-OQ-002` — PGDA Product `78` `Clones/` (`100` Files/Site) Methodology
- **Unresolved Gap:** `PGDA-78-CLONES` contains 100 terrain files per site, but neither `pgda.gsfc.nasa.gov/products/78` nor `LOLA_5mpp/README` documents their generation algorithm or statistical interpretation (`RESEARCH_REQUIRED` per G0/G1 carry-forward #4).
- **Official Contact / Channel:** Included cleanly in Item 3 of the `G2-OQ-001` **UNSENT DRAFT** above (Dr. Erwan Mazarico / Dr. Michael K. Barker, NASA GSFC PGDA).
- **Evidence Required to Close:** Written methodological confirmation or cited peer-reviewed appendix defining what each clone represents (e.g., perturbations, bootstrap resamples, or correlated error realizations) plus confirmed license terms.

---

### `G2-OQ-003` — PGDA Product `104` Empty PGDA DOI Metadata vs. Zenodo `CC-BY-4.0` & Zenodo v1.3 Terms
- **Unresolved Gap:** Zenodo (`10.5281/zenodo.17954508`) cleanly assigns SPDX **`CC-BY-4.0`** across all `13` 2022 Artemis III `.zip` files (`Bertone et al. 2025`, `80GSFC24M0006`), whereas PGDA's landing DOI (`10.60903/gsfcpgda-sfs-a3clr`) carries `"rightsList": []`, and Zenodo Terms of Use v1.3 stipulate portal access **"for non-military purposes only"**.
- **Official Contact / Channel:** NASA GSFC PGDA (`S. Bertone` / `E. Mazarico` / `M. K. Barker`) for DOI metadata alignment; **Project Owner / Legal Review** for Zenodo v1.3 non-military compliance check.

> **UNSENT DRAFT — DO NOT SEND WITHOUT PROJECT OWNER AUTHORIZATION**
>
> **Subject:** DataCite Metadata Clarification — NASA PGDA Product 104 (`10.60903/gsfcpgda-sfs-a3clr`) vs. Zenodo (`10.5281/zenodo.17954508`)
>
> Dear Dr. Bertone and Dr. Mazarico,
>
> We are reviewing license metadata for PGDA Product `104` (*Artemis III Candidate Landing Regions 5 m/px Shape-from-Shading DEMs*) under the Aurora project. Zenodo record `10.5281/zenodo.17954508` explicitly publishes SPDX `CC-BY-4.0` (Grant `80GSFC24M0006`), whereas PGDA DOI `10.60903/gsfcpgda-sfs-a3clr` currently displays an empty `rightsList` in DataCite.
>
> Could you confirm that `CC-BY-4.0` (with required creator + `Bertone et al. 2025` attribution and indication of modifications) governs downstream use of the Product `104` SfS GeoTIFFs across both references, and verify whether any separate terms apply to the referenced LOLA/LROC input citations?
>
> Sincerely,  
> *[Project Owner Name / Contact]*

- **Evidence Required to Close:** Written confirmation that `CC-BY-4.0` applies cleanly to Product `104` SfS DEMs (without granting rights over external PGDA `78`/`90` downloads) **and** Project Owner written sign-off confirming non-military compliance under Zenodo v1.3.

---

### `G2-OQ-004` — LROC Non-PDS Curated Web Media Commercial Permission *(Bypassed if PDS-Only)*
- **Unresolved Gap:** `lroc.im-ldi.com/terms-of-use/` places PDS archive URLs (`/data/`, `pds.lroc.im-ldi.com`, `data.lroc.im-ldi.com/*`) in the public domain, whereas non-PDS curated web images, Featured Images, and curated interfaces require prior permission for **all commercial uses**.
- **Official Contact / Channel:** Arizona State University / LROC Science Operations (`https://lroc.im-ldi.com/terms-of-use/`). **Only needed if Aurora chooses to use non-PDS curated web media (`G2-DEC-008`).**

> **UNSENT DRAFT — DO NOT SEND WITHOUT PROJECT OWNER AUTHORIZATION**
>
> **Subject:** Permission Request for Commercial / Software Display of Non-PDS LROC Curated Media
>
> Dear LROC Operations & Outreach Team (Arizona State University),
>
> Per `lroc.im-ldi.com/terms-of-use/`, non-PDS LROC website graphics require prior permission for commercial uses. While our primary scientific ingestion uses PDS archive files directly, we are requesting written permission to display *[specific LROC web image/atlas URL]* inside *[Aurora interface description]* with mandatory `"NASA/GSFC/Arizona State University"` credit.
>
> Sincerely,  
> *[Project Owner Name / Legal Entity]*

- **Evidence Required to Close:** Either written ASU permission for named assets **or** continued enforcement of `G2-DEC-008` (`ACCEPTED_BY_PROJECT_OWNER` — acquiring strictly via PDS `/data/` endpoints only while keeping non-PDS curated LROC web media blocked).

---

### `G2-OQ-005` — NAIF Upstream Checksum Policy for `lsk/`, `pck/`, `fk/satellites/`
- **Unresolved Gap:** `pub/naif/generic_kernels/{lsk,pck,fk/satellites,dsk}/` publish no `aa_checksums.txt` manifest (unlike `spk/planets/` and PDS `lrosp_1000` `index/checksum.tab`), requiring local SHA-256 locks and dual-fetch verification.
- **Official Contact / Channel:** NASA JPL NAIF Team (`https://naif.jpl.nasa.gov/naif/contact.html`) — optional informational inquiry; operationally mitigated immediately via Steps 8–9 in Aurora workflow (`G2-DEC-010`).

> **UNSENT DRAFT — DO NOT SEND WITHOUT PROJECT OWNER AUTHORIZATION**
>
> **Subject:** Inquiry: SHA-256 / Checksum Manifest Availability for Generic Kernels (`lsk`, `pck`, `fk/satellites`)
>
> Dear NAIF Team,
>
> For automated integrity auditing of NASA generic lunar kernels (`naif0012.tls`, `moon_pa_de421_1900-2050.bpc`, `moon_pa_de440_200625.bpc`, `moon_080317.tf`, `moon_assoc_me.tf`), `spk/planets/` includes `aa_checksums.txt` and `lrosp_1000` includes `checksum.tab`, whereas `lsk/`, `pck/`, and `fk/satellites/` currently do not list checksum manifests. Is there an official NAIF checksum manifest location for generic text/PCK kernels, or should downstream consumers pin HTTPS-fetched local SHA-256 digests directly?
>
> Sincerely,  
> *[Project Owner / Engineering Contact]*

- **Evidence Required to Close:** Official NAIF reply **or** Project Owner approval of Aurora's multi-fetch raw-byte SHA-256 verification protocol under `G2-DEC-010`.

---

### `G2-OQ-006` — Manual Browser Verification of `jpl.nasa.gov` General Image Policy
- **Unresolved Gap:** `https://www.jpl.nasa.gov/jpl-image-use-policy`, `https://www.jpl.nasa.gov/imagepolicy/`, and `https://www.jpl.nasa.gov/copyrights.php` all returned **`HTTP 403 Forbidden`** to automated `urllib` fetches on `2026-11-11`. (`naif.jpl.nasa.gov` rules and credit pages succeeded independently via `HTTP 200`.)
- **Official Contact / Channel:** Human operator interactive browser access (`https://www.jpl.nasa.gov/jpl-image-use-policy`). **No draft needed.**
- **Evidence Required to Close:** Saved text/PDF receipt & access timestamp captured cleanly by human operator in interactive browser confirming JPL general web media wording does not alter NAIF `CL#05-2438` kernel/Toolkit rules.

---

### `G2-OQ-007` — NASA Brand Center Non-Endorsement & Super Intelligence (`SI`) UI Copy Check
- **Unresolved Gap:** `https://www.nasa.gov/nasa-brand-center/images-and-media/` disallows implying NASA endorsement, bars commercial logo use, and under **Super Intelligence (SI)** specifies that *"Attribution of the information directly to NASA is not permitted"* / *"References like 'according to NASA' or similar are prohibited in SI products"*.
- **Official Contact / Channel:** `nasa-merchandise-&-brand-team@mail.nasa.gov` (or legal/UI compliance review before public launch). **Only needed if shipping public commercial branding or LLM-narrated summaries citing NASA.**

> **UNSENT DRAFT — DO NOT SEND WITHOUT PROJECT OWNER AUTHORIZATION**
>
> **Subject:** Pre-Release Review Inquiry — NASA Brand & Media Attribution / Non-Endorsement Wording (Aurora Application)
>
> Dear NASA Merchandise & Brand Team,
>
> We are preparing attribution and non-endorsement notices for software visualizations rendered from public-domain NASA PDS lunar altimetry (`LRO LOLA` / `LROC`). Our UI will display dataset citations (`doi:10.17189/...`), refrain from displaying the NASA Insignia or Logotype, include an explicit non-endorsement notice, and avoid `"according to NASA"` phrasing in any automated text summaries. Could you confirm our attached credit text complies with the NASA Media Usage Guidelines?
>
> Sincerely,  
> *[Project Owner / Organization]*

- **Evidence Required to Close:** Approved `THIRD_PARTY_NOTICES` & UI non-endorsement disclaimer template signed off by Project Owner (plus NASA Brand reply if external branding/marketing clearance is desired).

---

### `G2-OQ-008` — Permanent Multi-Owner / Role-Specific `.github/CODEOWNERS` Assignment (`Conflict 4`) — **`OPEN`**
- **Unresolved Gap:** Repository history and configuration confirm only `@TheVicky1`. Under `G2-DEC-012`, `.github/CODEOWNERS` expands path coverage for governance docs (`docs/data-governance/`, `docs/DECISION_LOG.md`, `docs/DATA_SOURCE_REGISTER.md`), acquisition/architecture docs (`docs/data-acquisition/`, `docs/architecture/`), policy enforcement (`scripts/check_repository_policy.py`, `.gitignore`, `.github/`), and critical ingest modules (`services/simulator/src/simulator/ephemeris/manifests.py`, `services/simulator/src/simulator/data_validation/`) under `@TheVicky1`. The Project Owner approved retaining `@TheVicky1` as **interim owner** (`ACCEPTED_BY_PROJECT_OWNER`); however, this interim single-owner arrangement is **not** permanent multi-owner or dual-control governance, and no permanent role-specific or additional GitHub handles were invented or established. **`G2-OQ-008` remains explicitly `OPEN`.**
- **Mandatory Linux CI Closure Gate Note:** Before Gate G2 may be marked `CLOSED`, `.github/workflows/quality.yml` (`Core CI` -> `Simulator quality (Python 3.12)` on `ubuntu-24.04`) MUST execute successfully against the committed changes to cover all `157` Windows-skipped POSIX descriptor/pipe and symlink tests (`1,087 passed, 157 skipped` on Windows does **not** substitute for Linux validation), followed by explicit Project Owner final G2 closure approval.
- **Official Contact / Channel:** **Project Owner / Repository Administrator** (internal GitHub organization/collaborator governance decision — **no external draft required**).
- **Evidence Required to Close:** Project Owner designation of real verified GitHub user handles or team slugs for distinct roles (Data Governance Lead, Planetary Science Reviewer, CI/Repository Policy Steward) and corresponding `.github/CODEOWNERS` update enforcing multi-reviewer separation before tracked real-data manifests enter Git.

