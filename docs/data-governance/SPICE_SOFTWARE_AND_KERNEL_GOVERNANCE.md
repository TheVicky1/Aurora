# SPICE Software and Kernel Governance

- **Project:** Aurora — Lunar Landing Site Navigator
- **Gate:** G2 — Data Governance & Acquisition Approval
- **Verification Date:** 2026-11-11
- **Production Kernel Non-Selection Notice:** G2 evaluates **governance and legal separation only**. G2 **does NOT select, endorse, or approve a production SPICE kernel set** (candidate kernels named in G0/G1 remain `UNAPPROVED_CANDIDATES` pending G3+ numerical validation).

---

## 1. Mandatory Five-Way SPICE Separation

Aurora separates SPICE assets into five legally and operationally distinct categories (`naif.jpl.nasa.gov/naif/rules.html`, `naif.jpl.nasa.gov/naif/credit.html`, DataCite `10.17189/1520116`, verified `2026-11-11`):

| Category | Canonical Examples | Licensing & Governance Regime | Aurora Operational Boundary |
|---|---|---|---|
| **1. SPICE Toolkit Software** | NAIF C `CSPICE N0067` (`CL#05-2438`, TSPA), `SpiceyPy` (MIT Python wrapper) | **Unmodified Toolkit mirroring PROHIBITED** without written permission from the NAIF Manager. **Inclusion in customer-built software is PERMITTED** without royalty/permission under NAIF Software Rules, provided Aurora states NAIF origin (`CL#05-2438`) and avoids implying NAIF endorsement or warranty. | Install `SpiceyPy` via pinned lockfile (`uv.lock`) in Python environments; **never** commit or mirror standalone `cspice.tar.gz` / unmodified NAIF Toolkit source tarballs in Git, Releases, or object buckets. |
| **2. NASA Generic & Mission SPICE Kernels** | `naif0012.tls` (LSK), `de421.bsp`/`de440.bsp` (SPK), `moon_pa_de421_1900-2050.bpc` (PCK), `moon_080317.tf`/`moon_assoc_me.tf` (FK), `LRO-L-SPICE-6-V1.0` (`SPK/CK/FK/IK/LSK/SCLK`) | Unmodified NAIF kernels carry no separate copyright restriction and **may be freely downloaded and redistributed with NAIF credit** (`CL#05-2438`) and zero implied endorsement; `LRO-L-SPICE-6-V1.0` PDS bundle carries **`cc0-1.0`** + U.S. Gov Work. **Modification rule:** any altered kernel **MUST be renamed** and embedded NAIF credit/provenance replaced. Foreign-agency kernels mirrored by NAIF (`NAIF-MIRRORED-NON-NASA-KERNELS`) are **`INELIGIBLE`**. | Keep binary/bulk kernels out of Git and CI (`data/kernels/` external controlled store); acquire via raw HTTPS byte download ONLY; run mandatory SHA-256 verification before registration. |
| **3. NAIF Kernel Docs & Software Manuals** | NAIF HTML guides, `.req` documents, `naif_rules.html`, `AAREADME.TXT` | Covered by NAIF Software & Data Rules: do **not** mirror standalone NAIF Toolkit documentation archives without permission; cite official URLs instead. | Link canonical `naif.jpl.nasa.gov` URLs and record excerpts in provenance receipts; do not mirror NAIF documentation bundles. |
| **4. Mission Ancillary / Operational Kernel Feeds** | PDS-archived `lrosp_1000` (`10.17189/1520116`) vs. non-PDS operational flight project kernels (`naif/data.html` Tier 2) | `naif.jpl.nasa.gov/naif/data.html` explicitly warns **Tier 2 Operational Kernels** have not completed PDS peer review and may lack DOI/`CC0-1.0` archival permanence. | Allowlist **Tier 1 (`LRO-L-SPICE-6-V1.0` PDS)** and verified **Tier 3 (`NASA Generic Kernels`)** only; Tier 2 operational feeds require separate human waiver if ever proposed. |
| **5. Aurora Derived Ephemeris & Geometry Outputs** | Sun azimuth/elevation series, sub-solar coordinates, `pxform`/`sxform` `MOON_ME`/`MOON_PA` matrices, horizon blockage windows | Computed outputs belong to Aurora (`PERMITTED` to publish/serve), provided responses carry kernel ID/version/SHA-256 provenance, NAIF acknowledgment, and non-endorsement notice. | Include immutable `kernel_manifest_sha256` & epoch UTC metadata in every real-data ephemeris/illumination result once M3 real-data runtime activates. |

---

## 2. Evaluation Across Aurora Deployment & Usage Scenarios

| Scenario | Governance Assessment & Required Controls | Status |
|---|---|---|
| **Backend ephemeris computation** | Permitted (`SpiceyPy` MIT + `CSPICE` runtime) using privately cached, SHA-256-verified NASA kernels only. Reject any non-NASA kernel or unpinned system kernel path. | `CONDITIONAL_APPROVAL` |
| **Bundling in software dependencies (`PyPI`/`uv`)** | Permitted under NAIF rules when linked via `SpiceyPy` / customer-compiled binaries cleanly separated from standalone Toolkit mirroring; declare NAIF (`CL#05-2438`) + `SpiceyPy` (MIT) in `THIRD_PARTY_NOTICES`. | `CONDITIONAL_APPROVAL` |
| **Distribution in public GitHub / Releases / Docker images** | Code + dependency manifests + synthetic CI unit fixtures + **metadata-only kernel manifests (`data/manifests/`)** MAY live in Git/Releases/Docker; **NO large `.bsp`/`.bpc` kernels, NO unmodified NAIF Toolkit archives, and NO unverified operational kernels** may be committed to Git or baked into public releases/Docker layers. | `ALLOWED FOR CODE & MANIFESTS; PROHIBITED FOR BULK KERNELS & TOOLKIT MIRRORS` |
| **Live runtime download during API requests or CI** | **STRICTLY PROHIBITED.** Runtime endpoints MUST NOT download kernels on demand from `naif.jpl.nasa.gov` (breaks determinism, risks silent upstream overwrite of generic files, fails closed offline). CI stays synthetic-only. | `PROHIBITED` |
| **Private external caching (`data/kernels/`)** | Required deployment pattern: populate `data/kernels/` via offline controlled operator acquisition workflow -> SHA-256 verification -> immutable local/private object mount attached read-only to Aurora worker containers. | `RECOMMENDED` |
| **Publishing kernel manifests & checksums publicly** | **PERMITTED AND REQUIRED.** Publishing filenames, canonical NAIF/PDS URLs, release versions, byte counts, and locally generated SHA-256 digests (`data/manifests/kernels/*.json`) enables reproducible external audits without redistributing binary files or unmodified Toolkits. | `APPROVED POLICY TARGET` |
| **Version pinning & integrity manifests** | Every kernel MUST be pinned by exact filename, kernel role (`LSK`, `SPK`, `PCK`, `FK`, `IK`, `CK`, `SCLK`, `MK`), canonical URL, exact byte length, upstream checksum (if provided), and verified local SHA-256. Never reference floating `"latest"` URLs without immutable filename + hash locks. | `MANDATORY CONTROL` |

---

## 3. Verified Technical & Provenance Hazards Observed (`2026-11-11`)

1. **Missing Upstream NAIF Checksums (`lsk/`, `pck/`, `fk/satellites/`, `dsk/`):** Direct inspection of `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/` confirmed that `spk/planets/` publishes `aa_checksums.txt` and PDS `LRO-L-SPICE-6-V1.0` publishes `index/checksum.tab` (MD5), whereas `lsk/`, `pck/`, `fk/satellites/`, and `dsk/` have **no upstream checksum manifest**. Therefore Aurora MUST perform TLS-verified multi-fetch/byte-stability checks during operator acquisition, immediately compute and lock local SHA-256 digests, and flag missing upstream hashes under `G2-OQ-005`.
2. **Text-Kernel Line-Ending Corruption Warning (`naif.jpl.nasa.gov/naif/data.html`):** NAIF explicitly warns users **`"do not CUT/PASTE the text kernel contents displayed in your browser"`** because line-ending or whitespace translation silently corrupts `.tls` / `.tf` kernels (`CSPICE` comment/data blocks). Acquisition MUST write raw HTTPS response bytes directly to disk without text re-encoding.
3. **Digital Shape Kernels (`NAIF-DSK-LUNAR-SHAPE`) Status:** No lunar DSK file in `pub/naif/generic_kernels/dsk/` was verified for NASA origin or needed by G1's DEM-raster pipeline (`RESEARCH_REQUIRED` until individually audited).
4. **DE421 vs. DE440 Pairing & Multi-Agency Risk:** Generic FK `moon_de440_250416.tf` vs. `moon_080317.tf` must pair strictly with matching DE ephemeris/PCK generation in G3+, and NAIF's mirror policy (`naif/data.html`) mixes ESA/JAXA spacecraft directories alongside NASA directories (`NAIF-MIRRORED-NON-NASA-KERNELS` -> `INELIGIBLE`).
5. **Repository Architecture & Schema Alignment (`Conflict 3` — `ephemeris/manifests.py` Fixed Under `G2-DEC-012`; G1 Doc Errata Tracked):**
   - `services/simulator/src/simulator/ephemeris/manifests.py` (+ `test_kernel_manifest.py`) was updated under `G2-DEC-012` to support G1 `lunar_ephemeris` multi-role manifests across `LSK` (`1 MiB`), `FK` (`1 MiB`), `PCK` (`32 MiB`), and `SPK` (`128 MiB`), with role-suffix checks, sequential `load_order`, and SPICE stage ordering (`LSK -> FK/text PCK -> binary PCK -> SPK`), while preserving strict D1-02 `utc_to_et` single-`LSK` bounds (`MAX_KERNEL_BYTES = 1_048_576`) without downloading kernels or selecting a production kernel set (`G2-DEC-011`).
   - `docs/architecture/SPICE_INTEGRATION_ARCHITECTURE.md` (frozen G1 doc) estimates `moon_pa_de421_1900-2050.bpc` at `15.0 MiB` with placeholder SHA-256 values (`25a2...b189`), whereas NAIF's live index (`pub/naif/generic_kernels/pck/`) lists `moon_pa_de421_1900-2050.bpc` at **`1.7M`** (`moon_pa_de440_200625.bpc` at **`12M`**) — tracked for G3 engineering alignment (`G2-DEC-011`).
   - `jpl.nasa.gov` web image-policy endpoints (`imagepolicy/`, `copyrights.php`, `jpl-image-use-policy`) returned **`HTTP 403 Forbidden`** to automated `urllib` fetches; operational `naif.jpl.nasa.gov` rules/credit/data pages succeeded cleanly (`HTTP 200`). (`G2-OQ-006` records manual browser verification for JPL's general policy page.)

