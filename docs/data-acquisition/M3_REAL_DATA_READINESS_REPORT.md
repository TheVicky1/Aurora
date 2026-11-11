# M3 Real Data Readiness Report: Architectural Verdict & G0 Decision Register

**Milestone:** M3 Architecture Blueprint (Gate G0 Research Specification)  
**Subsystem:** Overall System Architecture  
**Classification:** Strategic Engineering Verdict & Governance Register  
**Review Status:** Gate G0 Technical Rectification Pass (Candidate Regions & Product 90 Manifest)

---

## 1. Project Milestone Status

- **Milestone M2.5 Status:** **CLOSED AND MERGED.** Pull Request #47 (`feat/simulator-candidate-comparison`) has been formally approved and merged into `main` by the project owner. The working tree on `main` is clean. M2.5 sign-off is complete and will not be reopened or repeated.
- **Current Phase:** **Milestone M3 Gate G0 (Data Architecture & Research Specification).** This phase is strictly read-only research, verification, and data-architecture specification. Implementation of Milestone M3 (Gates G1–G7) has not commenced.

---

## 2. Artemis Candidate Region Inventory Audit Summary

- **Authoritative Baseline (NASA August 2022):** 13 candidate landing regions (NASA Press Release 22-088; LLSSB; Bertone et al., PSJ 2025). Adopted as the historical baseline because existing Shape-from-Shading (PGDA 104) and high-resolution DTM suites benchmark these exact 13 sites.
- **Product 81 Intersection Audit ($87.5^\circ\text{S}\text{--}90^\circ\text{S}$):**
  * **Full Intersection (5 regions / 38.5%):** Peak Near Shackleton, Connecting Ridge, Connecting Ridge Extension, de Gerlache Rim 1, de Gerlache Rim 2.
  * **Partial Intersection (1 region / 7.7%):** Haworth (footprint straddles the $-87.5^\circ$ boundary; southern $\sim 40\%$ covered).
  * **Zero Intersection (7 regions / 53.8%):** Faustini Rim A, de Gerlache-Kocher Massif, Malapert Massif, Leibnitz Beta Plateau, Nobile Rim 1, Nobile Rim 2, Amundsen Rim (all located north of $-87.5^\circ$).
  * **Total Audited:** **Exactly 13 regions ($100\%$).**
- **October 2024 Updated Inventory:** NASA announced an updated set of nine candidate regions in October 2024. Aurora retains the 13-region inventory as its historical scientific baseline while supporting the 2024 9-region refined subset as a filtered profile in Gate G7.

---

## 3. Product 69 Operational Context vs Mission-Epoch Modeling

- **Characterization:** NASA GSFC Product 69 rasters (`AVGVISIB_85S_060M_201608.TIF`, `AVGVISIB_85S_060M_201608_EARTH.TIF`, `LPSR_85S_060M_201608.TIF`) provide **long-term contextual illumination, permanent-shadow, and Earth direct-line visibility baselines** integrated over an 18.6-year lunar nodal/precession cycle.
- **Format Verification vs Scientific Validation:** Preliminary tests with `rasterio` demonstrated **software data-format readability and coordinate header compliance**, but do **not** constitute scientific validation.
- **Preservation of Mission-Epoch Modeling:** Long-term average visibility percentages do not represent instantaneous illumination during specific mission landing windows (e.g. Artemis III in 2026–2028). Dynamic, time-dependent solar and Earth line-of-sight ray-tracing at specific observer mast heights ($h_{\text{mast}}$) remains an essential requirement for Gate G5 / G6 modeling.

---

## 4. Product 90 Storage Footprint (Provisional Subset)

- `LDEM_80S_40MPP_ADJ.TIF`: $716,299,920\text{ bytes}$ ($683.12\text{ MB}$)
- `LDEC_80S_40MPP_ADJ.TIF`: $386,669,623\text{ bytes}$ ($368.76\text{ MB}$)
- `LDEM_60S_120MPP_ADJ.TIF`: $821,504,895\text{ bytes}$ ($783.45\text{ MB}$)
- `LDEC_60S_120MPP_ADJ.TIF`: $484,698,084\text{ bytes}$ ($462.24\text{ MB}$)
- `LDEM_60S_120MPP_ADJ_EFFRES.TIF`: $1,047,700,755\text{ bytes}$ ($999.17\text{ MB}$)
- **Elevation-Only Subset Size:** **$1.538\text{ GB}$** ($1,537,804,815\text{ bytes}$).
- **Total Selected 5-File Candidate Subset:** **$3.457\text{ GB}$** ($3,456,873,277\text{ bytes}$).
- **Verification Status:** Sizes retrieved via HTTP `HEAD` `Content-Length`. Checksums remain `UNVERIFIED_PENDING_DOWNLOAD` under Gate G0 download restrictions.

---

## 5. Gate G0 Decision Register

Gate G0 approves scientific source selection and research specifications only—not code implementation, contract changes, scientific validation, or public API activation:

| Subsystem / Item ID | Evaluated Item | Gate G0 Classification | Technical Rationale & Preconditions |
| :--- | :--- | :--- | :--- |
| **G0-01** | NASA-Only Data Provenance Boundary | **APPROVED** | Foreign spacecraft (Kaguya SLDEM, Chandrayaan M3) and third-party databases (Robbins) strictly excluded. |
| **G0-02** | LOLA Product 90 Regional & Far-Field Subset | **CONDITIONAL** | Approved conditionally on provisional subset manifest ($3.46\text{ GB}$, $1.54\text{ GB}$ elevation-only); full payload verification and overlap continuity checks required in G3/G4. |
| **G0-03** | LOLA Product 69 Contextual Illumination & PSR | **CONDITIONAL** | Approved conditionally as long-term contextual layers; mission-epoch time-window and mast-height modeling preserved for G5/G6. |
| **G0-04** | LOLA Product 81 Regional Mosaic ($87.5^\circ\text{S}\text{--}90^\circ\text{S}$) | **CONDITIONAL** | Approved conditionally for regions south of $-87.5^\circ$; requires `LDEC` companion raster to flag blended/interpolated cells; covers only 5 of 13 candidate regions fully. |
| **G0-05** | LOLA Product 78 Targeted Site Suites | **CONDITIONAL** | Approved conditionally for targeted ROI elevation, slope, count, and error; 100 clone files deferred pending methodology review. |
| **G0-06** | LROC NAC Stereo DTMs (3.5 m) | **CONDITIONAL** | Approved conditionally for local micro-relief; documented as geodetically tied to LOLA (not independent elevation truth). |
| **G0-07** | SPICE Astrodynamics Kernel Baseline | **CONDITIONAL** | Approved conditionally on version matching (DE421 vs DE440), time-window validation, and common-frame physical agreement tests in G2. |
| **G0-08** | Shared Contract Migration (Signed Elevation) | **DEFERRED (To Gate G1)** | Definitions of $h_{\text{mast}}$, $h_{\text{terrain}}$, and $R$ established; shared contracts remain unchanged in M2.5 and will be updated in G1. |
| **G0-09** | Product 78 "100 Clones" Suite | **REJECTED (From G0 Ingestion)** | Statistical generation methodology unverified; deferred from uncertainty propagation. |
| **G0-10** | Hard-coded $< 8^\circ$ Slope Stability Limit | **REJECTED (From G0 Ingestion)** | Premature landing stability criterion; vehicle-specific stability thresholds deferred to Milestone M4. |
| **G0-11** | Hard-coded $[-9500, +11000]\text{ m}$ Elevation Bounds | **REJECTED (From G0 Ingestion)** | Unverified contract bounds rejected; specific validation bounds will be derived from dataset metadata in G1. |
| **G0-12** | Universal 700–900 m Surface Offset Claim | **REJECTED** | Disproved; reframed as coordinate-component differences ($661.73\text{ m}$ at pole, $874.74\text{ m}$ at equator) under `pxform` rotation. |
| **G0-13** | Diviner Thermal & Rock Abundance Layers | **UNRESOLVED (Deferred to M3.2)** | Requires PDS3 to GeoTIFF conversion pipeline; deferred to intermediate Milestone M3.2. |
| **G0-14** | Mini-RF SAR CPR & LEND Hydrogen Layers | **UNRESOLVED (Deferred to M3.2/M3.3)** | Secondary environmental and resource layers; deferred to M3.2 / M3.3. |
| **G0-15** | GRAIL Spherical Harmonic Gravity Models | **UNRESOLVED (Deferred to M3.3)** | Complex degree-900 geodetic synthesis; deferred to M3.3. |

---

## 6. Sequenced M3 Implementation Roadmap (Gates G1–G7)

```mermaid
flowchart TD
    G0["Gate G0: Data Architecture & Research Blueprint (OWNER REVIEW READY)"] --> G1
    
    subgraph Milestone3 ["Milestone M3: Real NASA Data Ingestion Engine"]
        G1["Gate G1: Vertical Datum & Shared Contract Migration (h_terrain vs h_mast)"]
        G1 --> G2["Gate G2: SPICE Engine Integration & Horizons Verification (SpiceyPy + pxform)"]
        G2 --> G3["Gate G3: Automated Acquisition Engine (scripts/acquire_nasa_lunar_data.py)"]
        G3 --> G4["Gate G4: Concentric Multi-Scale Terrain Engine (Tier 1 5m, Tier 2 40m, Tier 3 120m)"]
        G4 --> G5["Gate G5: Topographic Horizon Ray-Marcher & Line-of-Sight Occlusion Engine"]
        G5 --> G6["Gate G6: Solar & Earth Visibility Verification on Real Polar Sites"]
        G6 --> G7["Gate G7: Real-Data Pairwise Candidate Site Comparison Engine"]
    end
    
    G7 --> M4["Milestone M4: Vehicle-Specific Landing Safety & Hazard Modeling"]
```

---

## 7. Gate G0 Readiness Statement

The Gate G0 research specification, data register, multi-scale terrain integration architecture, candidate-region coverage audit, and SPICE astrodynamics test specifications have been forensically verified, empirically tested, and rectified against all technical review requirements.

**Gate G0 is formally ready for Project Owner Review.**

*(Implementation of Gates G1 through G7 remains pending Owner Review and Authorization. No code changes, contract modifications, or git commits have been made.)*
