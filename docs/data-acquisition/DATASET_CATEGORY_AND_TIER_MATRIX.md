# Dataset Category and Tier Matrix: Multi-Scale Terrain & Science Layers

**Milestone:** M3 Architecture Blueprint  
**Subsystem:** Spatial Ingestion Engine & Environmental Evaluator  
**Classification:** Hierarchical Multi-Scale Data Matrix

---

## 1. Architectural Purpose

Aurora evaluates candidate landing sites across multiple spatial scales simultaneously:
- **Local Landing Footprint ($0\text{--}5\text{ km}$):** Requires micro-topography, topographic slope measurements, surface roughness, boulder hazards, and cryogenic trap detection.
- **Regional Terrain ($5\text{--}25\text{ km}$):** Requires continuous elevation models for surface traverse routing, communications visibility lines, and local ridge shading.
- **Far-Field Occlusion ($25\text{--}120+\text{ km}$):** Requires extended topographic models to accurately trace line-of-sight horizon masks against grazing solar and Earth vectors.

This document establishes the official 5-tier classification matrix for all ingested datasets.

---

## 2. Multi-Scale Classification Matrix

| Tier / Category | Spatial Domain | Nominal Resolution | Primary Datasets | Primary Scientific Function | Ingestion Priority |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1: Near-Field Terrain (Targeted Sites)** | $0\text{--}5\text{ km}$ radius around targeted ROI | $\le 5.0\text{ m/pixel}$ | • LOLA PGDA 78 (5 m site suites)<br>• LROC NAC DTMs (3.5 m targeted)<br>• LROC PGDA 104 (5 m SfS 13 sites) | • Local micro-topography & crater morphology<br>• Surface slope calculation & roughness profiling<br>• Local boulder hazard proximity | **M3 Core Ingestion** |
| **Tier 1: Regional Polar Mosaic** | $87.5^\circ\text{S}\text{--}90.0^\circ\text{S}$ | $5.0\text{ m/pixel}$ | • LOLA PGDA 81 (87.5S mosaic)<br>• LOLA PGDA 81 LDEC (shot count) | • Regional high-resolution polar cap mosaic (97 sub-fields)<br>• Interpolated pixels flagged via zero shot count<br>*(Does not cover sites north of $87.5^\circ\text{S}$)* | **M3 Core Ingestion** |
| **Tier 2: Regional Terrain** | $5\text{--}25\text{ km}$ buffer around site ($80^\circ\text{S}\text{--}90^\circ\text{S}$) | $20.0\text{--}60.0\text{ m/pixel}$ | • LOLA PGDA 90 (20 m, 40 m)<br>• LOLA GDR (60 m) | • Intermediate horizon ray-tracing<br>• Surface mobility / traverse pathways<br>• Direct Earth line-of-sight clearance | **M3 Core Ingestion** |
| **Tier 3: Far-Field Terrain** | $25\text{--}120+\text{ km}$ extended horizon ($60^\circ\text{S}\text{--}90^\circ\text{S}$) | $60.0\text{--}240.0\text{ m/pixel}$ | • LOLA PGDA 90 (120 m, 240 m extending to $60^\circ\text{S}$) | • True celestial horizon elevation profiling<br>• Distant mountain ridge solar occultation<br>• Long-baseline Earth direct link obstruction | **M3 Core Ingestion** |
| **Category 4: Ancillary & Environmental** | Candidate site to regional footprint | $30\text{ m to } 5\text{ km}$ | • LOLA PGDA 69 (Illum / PSR)<br>• Diviner L3 (Temp / Rocks)<br>• LEND L3 (Hydrogen)<br>• Mini-RF (CPR)<br>• GRAIL (GL0900D Gravity)<br>• CRaTER (Radiation) | • Cumulative annual solar illumination<br>• Earth comms visibility duty cycles<br>• Cryogenic surface temperatures ($< 40\text{ K}$)<br>• Regolith rock abundance fraction<br>• Volatile / In-situ resource potential | **M3 Staged Ingestion** (Illumination/PSR Core; others Staged) |
| **Category 5: Ephemeris & Geodesy (Candidate Baseline)** | Solar System / Lunar Body-Fixed | N/A (Mathematical State Vectors) | • NAIF SPICE Generic & Mission Kernels (`.tls`, `.tf`, `.tpc`, `.bpc`, `.bsp`)<br>• NASA JPL Horizons API | • Sun, Earth, Moon position vectors in J2000<br>• High-precision lunar rotation (`MOON_ME` / `MOON_PA`)<br>• Apparent solar and terrestrial topocentric vectors | **M3 Candidate Evaluation** |

---

## 3. Tier Integration & Scientific Handoff Rules

```mermaid
flowchart TD
    Site["Candidate Landing Site (Lat, Lon)"] --> BBox["Spatial Bounding Box Calculator"]
    
    subgraph MultiScaleEngine ["Multi-Scale Geometric Ray-Tracing Engine"]
        BBox --> T1["Tier 1: 0 - 5 km (LOLA 78 / PGDA 104 / NAC DTM / PGDA 81 if >87.5°S)"]
        BBox --> T2["Tier 2: 5 - 25 km (LOLA 90: 20m / 40m)"]
        BBox --> T3["Tier 3: 25 - 120+ km (LOLA 90: 120m / 240m)"]
        
        T1 --> Blend1["Harmonized Blending & Transition Margin"]
        T2 --> Blend1
        Blend1 --> Blend2["Harmonized Horizon Mask Synthesizer"]
        T3 --> Blend2
    end
    
    Blend2 --> Horizon["360° Continuous Topographic Horizon Mask"]
    
    subgraph EphemerisEngine ["NAIF SPICE Core Ephemeris Engine (Candidate Baseline)"]
        Time["Timestamp (UTC / TDB)"] --> SPICE["SpiceyPy (DE421 + MOON_PA to MOON_ME)"]
        SPICE --> SunVec["Apparent Sun Vector (Az, El)"]
        SPICE --> EarthVec["Apparent Earth Vector (Az, El)"]
    end
    
    Horizon --> Comparator{"Line-of-Sight Occlusion Test"}
    SunVec --> Comparator
    EarthVec --> Comparator
    
    Comparator --> IllumStatus["Direct Solar Illumination Status"]
    Comparator --> EarthStatus["Direct Earth Line-of-Sight Status"]
```

### 3.1 Seam Harmonization & Quality Control Protocols
1. **Vertical Datum Concordance:** All elevation rasters must be confirmed relative to the standard lunar reference sphere ($R_{\text{ref}} = 1,737,400\text{ m}$).
2. **Interpolation Quality Auditing (Product 81):** When utilizing Product 81 for sites south of $87.5^\circ\text{S}$, the ingestion pipeline reads `ldec_87s_5mpp.tif` alongside `ldem_87s_5mpp.tif`. Pixels with count $= 0$ are explicitly tagged as interpolated estimates to distinguish them from direct laser altimetry.
3. **Targeted Coverage Strategy (Sites $84^\circ\text{S}\text{--}87.5^\circ\text{S}$):** For candidate regions located north of $87.5^\circ\text{S}$ (e.g., Amundsen Rim, Faustini Rim, Haworth, Leibnitz Beta, Nobile Rim), Product 81 provides zero coverage. Ingestion for these sites utilizes targeted Product 78 site suites, Product 104 SfS SDEMs, or LROC NAC DTMs.
4. **Radial Buffer Transitions:** At the $5\text{ km}$ Tier 1 / Tier 2 boundary, a $200\text{ m}$ linear blend buffer is applied to prevent numerical discontinuity artifacts during horizon ray-marching:
   $$z(r) = w(r) \cdot z_{\text{T1}}(r) + (1 - w(r)) \cdot z_{\text{T2}}(r), \quad \text{where } w(r) = \frac{r_{\text{outer}} - r}{r_{\text{outer}} - r_{\text{inner}}}$$
5. **Slope Evaluation Governance:** Slope layers provide continuous physical gradient angles ($\theta = \arctan \sqrt{(\partial z/\partial x)^2 + (\partial z/\partial y)^2}$). Vehicle-specific landing safety limits (e.g. lander leg span, tip-over thresholds, crushable core dynamics) are not universal and belong in Milestone M4 after vehicle configurations and terrain uncertainty models are established.
