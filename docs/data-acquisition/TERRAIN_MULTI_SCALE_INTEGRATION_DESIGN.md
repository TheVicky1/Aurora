# Terrain Multi-Scale Integration Design: Near-Field, Regional, & Far-Field

**Milestone:** M3 Architecture Blueprint (Gate G0 Research Specification)  
**Subsystem:** Geospatial Raster Engine & Horizon Ray-Marcher  
**Classification:** Computational Geometry & Topographic Blending Design  
**Review Status:** Gate G0 Technical Rectification Pass (Candidate Regions & Product 90 Manifest)

---

## 1. Problem Statement & Mathematical Foundation

Calculating the true horizon profile at high lunar latitudes ($> 80^\circ\text{S}$) presents unique geometric challenges:
1. **Low Solar Elevation Angles:** The Sun never rises more than $\sim 1.5^\circ$ above the local geodetic horizon at the lunar poles. As a consequence, topography located tens to hundreds of kilometers away can completely occlude direct solar illumination.
2. **Multi-Scale Occlusion:** An observer's illumination is simultaneously governed by immediate boulder/crater micro-topography ($0\text{--}500\text{ m}$), the rim of the host crater ($2\text{--}10\text{ km}$), and massive distant topographic massifs such as Malapert Massif, Leibnitz Plateau, or Shackleton Rim ($50\text{--}120+\text{ km}$).
3. **Computational Tractability:** Operating over a uniform $5\text{ m/pixel}$ grid covering a $120\text{ km}$ radius would require an array of $(48,000 \times 48,000)$ float32 values ($\sim 9.2\text{ GB}$ per site). This is computationally intractable for fast comparative evaluation.

Aurora addresses this using a **3-Tier Concentric Pyramid** with a **Variable-Step Radial Ray-Marching Algorithm**.

---

## 2. Multi-Scale Layer Composition & Spatial Extents

```mermaid
flowchart LR
    Center["Observer (0, 0)"] ---|0 - 5 km| T1["Tier 1: Near-Field Core (5m / 3.5m)"]
    T1 ---|5 - 25 km| T2["Tier 2: Regional Buffer (80m)"]
    T2 ---|25 - 120+ km| T3["Tier 3: Far-Field Ring (240m)"]
```

### 2.1 Spatial Extents and Product Assignment

| Tier Level | Inner Radius ($r_{\text{in}}$) | Outer Radius ($r_{\text{out}}$) | Resolution ($\Delta s$) | Candidate Datasets | Spatial Coverage Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Core)** | $0\text{ km}$ | $5.0\text{ km}$ | $5.0\text{ m}$ ($3.5\text{ m}$ if NAC available) | • LOLA PGDA 78 (Site Suites)<br>• LOLA PGDA 81 (Mosaic)<br>• LROC NAC DTMs<br>• LROC PGDA 104 (SfS) | • Sites in $87.5^\circ\text{S}\text{--}90^\circ\text{S}$ ($-90^\circ$ through $-87.5^\circ$): PGDA 81 mosaic or PGDA 78.<br>• Sites in $84^\circ\text{S}\text{--}87.5^\circ\text{S}$ ($-87.5^\circ$ through $-84^\circ$): PGDA 78, PGDA 104, or NAC DTMs (PGDA 81 has zero coverage). |
| **Tier 2 (Regional)** | $5.0\text{ km}$ | $25.0\text{ km}$ | $80.0\text{ m}$ | LOLA PGDA 90 (`LDEM_80S_80MPP_ADJ.TIF`) with LDEC, EFFRES, and ERR companions | Polar cap coverage ($80^\circ\text{S}\text{--}90^\circ\text{S}$, $-90^\circ$ through $-80^\circ$). |
| **Tier 3 (Far-Field)**| $25.0\text{ km}$ | $120.0+\text{ km}$ | $240.0\text{ m}$ | LOLA PGDA 90 (`LDEM_60S_240MPP_ADJ.TIF`) with EFFRES and ERR companions | Extended coverage down to $60^\circ\text{S}$ ($-90^\circ$ through $-60^\circ$). |

---

## 3. Product 81 Observation-Count Semantics (`LDEC`)

Product 81 consists of two companion rasters covering $87.5^\circ\text{S}\text{--}90^\circ\text{S}$ ($-90.0^\circ$ through $-87.5^\circ$ signed latitude):
- Elevation model: `ldem_87s_5mpp.tif`
- Observation support: `ldec_87s_5mpp.tif`

### 3.1 Authoritative Documentation Semantics (Barker et al., 2016; GSFC PGDA)
1. **Count Layer (`LDEC`):**
   - `LDEC` is the observation support layer recording LOLA return counts.
   - The final mosaic was constructed by merging 97 individual $20 \times 20\text{ km}$ sub-fields. In overlap zones between adjacent sub-fields, feathering and weighted blending were applied; consequently, **non-integer count values can occur** in blended overlap regions.
   - **Zero Value (`LDEC == 0`):** Indicates that no LOLA returns were registered in that grid cell across the underlying orbit tracks.
2. **Elevation Layer (`LDEM`):**
   - According to official Product 81 documentation (Barker et al., 2016), empty pixels where no LOLA track passed are **filled via interpolation** to create a continuous surface.
   - **Representation:** Interpolated elevations are stored directly as continuous numerical values in `ldem_87s_5mpp.tif`. There is **no separate NoData code** inside the DEM to identify interpolated cells. The only way to detect interpolated terrain is by referencing the companion `ldec_87s_5mpp.tif` raster.
   - An algorithm must not infer a specific continuous-curvature or spline formulation from zero alone unless explicitly established by source documentation for that sub-field.
3. **Separation of Measurement, Error, and Proposed Diagnostics:**
   To maintain scientific rigor, Aurora strictly separates three layers of information:
   - **NASA-Provided Observation Support:** `ldec_87s_5mpp.tif` (return counts / blended support).
   - **NASA-Provided Elevation and Error:** `ldem_87s_5mpp.tif` (elevation) and associated LOLA GDR vertical error maps (`_ERR`).
   - **Aurora-Derived Diagnostic (Proposed):** If Aurora calculates an on-the-fly Euclidean Distance Transform (EDT) from `LDEC == 0` cells to the nearest sounding, this is explicitly designated as an **Aurora-derived diagnostic**, NOT a NASA-provided uncertainty product. It serves as a geometric distance proxy and cannot account for terrain slope, beam incidence angle, or orbital track jitter.

---

## 4. Artemis Candidate Region Inventory & Product 81 Intersection Audit

### 4.1 Authoritative Baseline Inventory (NASA August 2022) vs October 2024 Refinements
- **Authoritative Historical Research Baseline:** In August 2022, NASA announced **13 candidate landing regions for Artemis III** (NASA Press Release 22-088; Lunar Landing Site Selection Board / LLSSB). Aurora adopts this 2022 13-region inventory as its initial scientific research baseline because existing multi-mission products, including Shape-from-Shading datasets (PGDA 104, Bertone et al., PSJ 2025; DOI: `10.3847/PSJ/ae5b70`), were specifically derived and benchmarked against these exact 13 regions.
- **October 2024 Updated Inventory:** In October 2024, NASA announced an updated, refined set of **nine candidate landing regions** for Artemis III (Peak near Shackleton, Connecting Ridge, Connecting Ridge Extension, de Gerlache Rim 1, de Gerlache Rim 2, Haworth, Malapert Massif, Nobile Rim 1, and Mons Mouton plateau refinements). Aurora retains the 2022 13-region set for comprehensive historical baseline comparison, and will support the 2024 9-region refined subset as a filtered profile during Gate G7 site evaluation.

### 4.2 Reproducible Intersection Evidence: The 13 Candidate Regions
Each candidate landing region is evaluated as an approximate **$15 \times 15\text{ km}$ evaluation footprint (bounding box / polygon)** in Planetocentric coordinates on the lunar reference sphere ($R_{\text{ref}} = 1,737,400\text{ m}$).

Product 81 raster coverage is strictly bounded by **$87.5^\circ\text{S}\text{--}90^\circ\text{S}$** ($-90.0^\circ$ through $-87.5^\circ$ signed latitude). Testing the geometric footprints against this boundary yields:

| Region # | Official Candidate Region Name (NASA 2022) | Representative Center Coordinate | Approximate Footprint Latitude Bounds | Geometry Type & Provenance | Intersection Classification with Product 81 (87.5°S–90°S) | Approx. % Footprint Covered by Product 81 | Ingestion Note & Alternative Tier 1 Source |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **1** | **Peak Near Shackleton** | $89.80^\circ\text{S}, 128.8^\circ\text{E}$ | $-89.95^\circ\text{ to } -89.65^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **FULL INTERSECTION** | $100\%$ | Within Product 81 mosaic footprint. |
| **2** | **Connecting Ridge** | $89.44^\circ\text{S}, 222.6^\circ\text{E}$ | $-89.58^\circ\text{ to } -89.30^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **FULL INTERSECTION** | $100\%$ | Within Product 81 mosaic footprint; covered by `NAC_DTM_SHACKRDGE02`. |
| **3** | **Connecting Ridge Extension** | $89.17^\circ\text{S}, 224.2^\circ\text{E}$ | $-89.32^\circ\text{ to } -89.02^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **FULL INTERSECTION** | $100\%$ | Within Product 81 mosaic footprint. |
| **4** | **de Gerlache Rim 1** | $88.71^\circ\text{S}, 291.0^\circ\text{E}$ | $-88.85^\circ\text{ to } -88.55^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **FULL INTERSECTION** | $100\%$ | Within Product 81 mosaic footprint. |
| **5** | **de Gerlache Rim 2** | $88.34^\circ\text{S}, 290.0^\circ\text{E}$ | $-88.48^\circ\text{ to } -88.18^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **FULL INTERSECTION** | $100\%$ | Within Product 81 mosaic footprint. |
| **6** | **Haworth** | $87.49^\circ\text{S}, 354.7^\circ\text{E}$ | $-87.70^\circ\text{ to } -87.25^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **PARTIAL INTERSECTION** | $\sim 40\%$ | Footprint straddles the $-87.5^\circ$ boundary; northern 60% requires PGDA 104 / Product 78. |
| **7** | **Faustini Rim A** | $87.16^\circ\text{S}, 67.0^\circ\text{E}$ | $-87.35^\circ\text{ to } -86.95^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **ZERO INTERSECTION** | $0\%$ | Entirely north of $-87.5^\circ$; requires PGDA 104 (`sdem_artemis_site01`) or Product 78. |
| **8** | **de Gerlache-Kocher Massif** | $85.84^\circ\text{S}, 245.5^\circ\text{E}$ | $-86.05^\circ\text{ to } -85.60^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **ZERO INTERSECTION** | $0\%$ | Entirely north of $-87.5^\circ$; requires PGDA 104 or LROC NAC DTMs. |
| **9** | **Malapert Massif** | $85.99^\circ\text{S}, 2.9^\circ\text{E}$ | $-86.20^\circ\text{ to } -85.75^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **ZERO INTERSECTION** | $0\%$ | Entirely north of $-87.5^\circ$; requires PGDA 104 or LROC NAC DTMs. |
| **10** | **Leibnitz Beta Plateau** | $85.79^\circ\text{S}, 29.5^\circ\text{E}$ | $-86.00^\circ\text{ to } -85.55^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **ZERO INTERSECTION** | $0\%$ | Entirely north of $-87.5^\circ$; requires PGDA 104 or LROC NAC DTMs. |
| **11** | **Nobile Rim 1** | $85.25^\circ\text{S}, 53.5^\circ\text{E}$ | $-85.45^\circ\text{ to } -85.00^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **ZERO INTERSECTION** | $0\%$ | Entirely north of $-87.5^\circ$; requires PGDA 104 or LROC NAC DTMs. |
| **12** | **Nobile Rim 2** | $85.36^\circ\text{S}, 36.6^\circ\text{E}$ | $-85.55^\circ\text{ to } -85.15^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **ZERO INTERSECTION** | $0\%$ | Entirely north of $-87.5^\circ$; requires PGDA 104 or LROC NAC DTMs. |
| **13** | **Amundsen Rim** | $84.50^\circ\text{S}, 85.6^\circ\text{E}$ | $-84.70^\circ\text{ to } -84.25^\circ$ | Evaluation Box ($\sim 15\times 15\text{ km}$), NASA LLSSB / Bertone 2025 | **ZERO INTERSECTION** | $0\%$ | Entirely north of $-87.5^\circ$; requires PGDA 104 or LROC NAC DTMs. |

#### Summary of Intersection Categories:
- **FULL INTERSECTION:** **5 regions** ($38.5\%$)
- **PARTIAL INTERSECTION:** **1 region** ($7.7\%$)
- **ZERO INTERSECTION:** **7 regions** ($53.8\%$)
- **Total Regions Audited:** **Exactly 13 regions** ($100\%$)

*(Note: Supplementary non-candidate polar features such as Shackleton crater floor proper or Slater Rim are treated in separate terrain modeling studies, but are strictly excluded from the official 13-region candidate inventory).*

---

## 5. Product 90 Selected Subset Manifest & Acquisition Evidence

The full NASA GSFC PGDA Product 90 archive contains **121 files totaling over 30 GB**. Aurora evaluates a targeted candidate subset for Regional (Tier 2) and Far-Field (Tier 3) terrain modeling:

| Selected File Name | Product Role & Layer | Spatial Resolution | Dimensions (Cols $\times$ Rows) | Declared CRS / Datum | Geographic Footprint (Signed Lat) | Exact Physical Size (Bytes) | Checksum Status (SHA-256) | Download Source URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`LDEM_80S_80MPP_ADJ.TIF`** | Tier 2 Regional Elevation | $80.0\text{ m/pix}$ | $7,600 \times 7,600$ | Polar Stereographic, $R=1,737,400\text{ m}$ | $-90.0^\circ\text{ to } -80.0^\circ$ | $189,158,392\text{ B}$ | locally validated; private only | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_80MPP_ADJ.TIF` |
| **`LDEC_80S_80MPP_ADJ.TIF`** | Tier 2 Observation Support | $80.0\text{ m/pix}$ | $7,600 \times 7,600$ | Polar Stereographic, $R=1,737,400\text{ m}$ | $-90.0^\circ\text{ to } -80.0^\circ$ | $115,657,642\text{ B}$ | locally validated; private only | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEC_80S_80MPP_ADJ.TIF` |
| **`LDEM_80S_80MPP_ADJ_EFFRES.TIF`** | Tier 2 Effective Resolution | $80.0\text{ m/pix}$ | $7,600 \times 7,600$ | Polar Stereographic, $R=1,737,400\text{ m}$ | $-90.0^\circ\text{ to } -80.0^\circ$ | $250,228,467\text{ B}$ | locally validated; private only | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_80MPP_ADJ_EFFRES.TIF` |
| **`LDEM_80S_80MPP_ADJ_ERR.TIF`** | Tier 2 Elevation Error | $80.0\text{ m/pix}$ | $7,600 \times 7,600$ | Polar Stereographic, $R=1,737,400\text{ m}$ | $-90.0^\circ\text{ to } -80.0^\circ$ | $254,808,965\text{ B}$ | locally validated; private only | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_80MPP_ADJ_ERR.TIF` |
| **`LDEM_60S_240MPP_ADJ.TIF`** | Tier 3 Far-Field Elevation | $240.0\text{ m/pix}$ | $7,760 \times 7,760$ | Polar Stereographic, $R=1,737,400\text{ m}$ | $-90.0^\circ\text{ to } -60.0^\circ$ | $218,961,039\text{ B}$ | locally validated; private only | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_60S_240MPP_ADJ.TIF` |
| **`LDEM_60S_240MPP_ADJ_EFFRES.TIF`**| Tier 3 Effective Resolution | $240.0\text{ m/pix}$ | $7,760 \times 7,760$ | Polar Stereographic, $R=1,737,400\text{ m}$ | $-90.0^\circ\text{ to } -60.0^\circ$ | $259,831,703\text{ B}$ | locally validated; private only | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_60S_240MPP_ADJ_EFFRES.TIF` |
| **`LDEM_60S_240MPP_ADJ_ERR.TIF`**| Tier 3 Elevation Error | $240.0\text{ m/pix}$ | $7,760 \times 7,760$ | Polar Stereographic, $R=1,737,400\text{ m}$ | $-90.0^\circ\text{ to } -60.0^\circ$ | $267,005,175\text{ B}$ | locally validated; private only | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_60S_240MPP_ADJ_ERR.TIF` |

### 5.1 Storage Totals and Local Validation Boundary
- **Elevation-only subset:** $189,158,392 + 218,961,039 = \mathbf{408,119,431\text{ bytes}}$.
- **Controlled seven-file bundle:** $\mathbf{1,555,651,383\text{ bytes}}$.
- **Verification status:** The approved local private data root passed byte, signature, header, grid-alignment, and receipt checks on 2026-11-14. PGDA payloads remain private-research-only and are not committed, served, or redistributed by this repository.

---

## 6. Multi-Scale Grid Continuity: Validation Requirements

While the geographic coverage of `LDEM_60S_240M` ($-90^\circ$ to $-60^\circ$) geographically encloses the footprint of `LDEM_80S_80M` ($-90^\circ$ to $-80^\circ$), nested coverage does **not** by itself establish seamless raster integration.

Topographic discontinuities can arise from differing spatial filter bandwidths, resampling phase shifts, differing orbit track adjustments, or half-pixel pixel-center vs pixel-corner registration mismatches.

Before multi-scale blending is declared production-ready, Gate G4 must execute the following 6-step grid continuity validation suite:
1. **Pixel Registration Audit:** Confirm whether both grids use `Area` (pixel-is-area) or `Point` (pixel-is-point) convention and verify grid origin alignment.
2. **Affine Transform Alignment:** Verify that pixel coordinates scale by exact integer multiples ($\Delta s_{\text{T3}} / \Delta s_{\text{T2}} = 240\text{ m} / 80\text{ m} = 3$) without fractional grid phase shifts.
3. **Coordinate Frame & Datum Concordance:** Verify that both rasters share the identical reference sphere ($R_{\text{ref}} = 1,737,400.0\text{ m}$) and projection pole.
4. **Overlap Elevation Difference Residuals:** Extract the mutual overlap zone ($-90^\circ$ to $-80^\circ$), resample `LDEM_60S_240M` to $80\text{ m}$, and compute the residual elevation difference map:
   $$\Delta z(x, y) = z_{\text{80S\_80M}}(x, y) - z_{\text{60S\_240M\_resampled}}(x, y)$$
5. **Discontinuity & Gradient Quantification:** Quantify mean bias, root-mean-square error (RMSE), and maximum vertical step at the transition margin ($r = 25\text{ km}$).
6. **Harmonization Blending Policy:** Implement the annular cosine blending taper across a documented transition margin ($\delta = 200\text{ m}$) to enforce continuous derivatives for horizon ray-marching.

Until these empirical checks are completed in Gate G4, the products are designated as possessing **nested/overlapping geographic coverage**, pending continuity validation.
