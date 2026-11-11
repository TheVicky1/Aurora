# Coordinate & Datum Compatibility Audit: Resolving Blocker B1 for M3

**Milestone:** M3 Architecture Blueprint (Gate G0 Research Specification)  
**Subsystem:** Shared Coordinate Contracts & Spatial Transforms  
**Classification:** Forensic Geodetic & Mathematical Audit  
**Review Status:** Gate G0 Technical Rectification Pass

---

## 1. Executive Summary & Problem Analysis

In Milestone M2.5, Blocker B1 identified a fundamental geodetic conflict between Aurora's software contracts and real lunar physics:
- **Existing Contract (`contracts.py`):** `LunarCoordinate.height_m` uses the `NonNegativeMeters` constrained type, enforcing $h \ge 0.0\text{ m}$.
- **Physical Reality of the Moon:** Lunar terrain elevation is defined relative to a reference datum (typically an IAU reference sphere of radius $R_{\text{ref}} = 1,737,400.0\text{ m}$). Real lunar elevations relative to this sphere span from approximately **$-9,100\text{ m}$** (South Pole-Aitken Basin) to **$+10,780\text{ m}$** (Engel'gardt crater rim).
- At the lunar south pole, candidate landing sites routinely exhibit negative elevations relative to the datum (e.g., Shackleton crater floor $\approx -3,000\text{ m}$; de Gerlache crater floor $\approx -2,000\text{ m}$; Connecting Ridge $\approx -1,000\text{ m}$).

If real lunar DEMs are ingested into the existing M2.5 pipeline, every candidate site located below the $1,737,400\text{ m}$ reference sphere will raise a runtime `ValidationError` and abort the simulation.

---

## 2. Conceptual Separation of Vertical Quantities

Before modifying software contracts, Aurora establishes the formal definitions, reference frames, and units of every vertical quantity:

```
                            Observer Mast Top
                                    ▲
                                    │  h_mast >= 0.0 m (Non-negative)
                                    │  [Local Sensor Mast Height above Ground]
                                    ▼
Terrain Surface ─────────────────── ■ ───
                                    ▲
                                    │  h_terrain (Signed elevation relative to reference sphere datum)
                                    │  [Elevation relative to R_ref = 1,737,400 m]
                                    ▼
Reference Sphere Datum ════════════ ═══════ (R_ref = 1,737,400.0 m)
                                    ▲
                                    │
                                    │  R = R_ref + h_terrain + h_mast > 0.0 m (Strictly positive)
                                    │  [Radial Distance from Body-Fixed Frame Origin]
                                    │
                                    ▼
                      Body-Fixed Frame Origin (0, 0, 0)
```

### 2.1 Physical Quantity Definitions & Geodetic Clarifications

1. **Local Sensor Mast Height ($h_{\text{mast}}$):**
   - *Physical Meaning:* Distance of the optical sensor, solar panel, or communication antenna above the local ground surface.
   - *Unit:* Meters ($\text{m}$).
   - *Constraint:* Non-negative ($h_{\text{mast}} \ge 0.0\text{ m}$).
2. **Terrain Elevation Relative to Datum ($h_{\text{terrain}}$):**
   - *Physical Meaning:* Signed vertical displacement of the local ground surface above or below the lunar mean reference sphere datum defined in the dataset's metadata.
   - *Reference Datum:* Spherical datum of radius $R_{\text{ref}} = 1,737,400.0\text{ m}$ (as used in LOLA and LROC cartographic products).
   - *Unit:* Meters ($\text{m}$).
   - *Constraint:* Signed continuous float.
3. **Radial Distance ($R$):**
   - *Physical Meaning:* Absolute radial distance from the **origin of the selected lunar body-fixed frame** to the observer point:
     $$R = R_{\text{ref}} + h_{\text{terrain}} + h_{\text{mast}}$$
   - *Unit:* Meters ($\text{m}$).
   - *Constraint:* Strictly positive ($R > 0.0\text{ m}$).

### 2.2 Geodetic Frame Origins: Center of Mass vs Center of Figure
- In SPICE high-precision frames (`MOON_ME_DE421` / `MOON_PA_DE421`), the frame origin is defined at the **Lunar Center of Mass (CoM)** (NAIF ID 301).
- In lunar geodesy, the Center of Figure (CoF, center of the best-fit lunar shape sphere) is displaced from the Center of Mass by approximately **$1.9\text{ to } 2.0\text{ km}$** toward $(25^\circ\text{N}, 160^\circ\text{E})$ due to crustal thickness asymmetry (Wieczorek et al., 2013; Smith et al., 1997).
- **Architectural Rule:** Aurora does not automatically equate the reference sphere origin with the lunar Center of Mass without verifying the relevant frame definition. In LOLA GDR and LROC products, the geodetic reference sphere ($R_{\text{ref}} = 1,737,400\text{ m}$) is centered at the Center of Mass derived from LRO and GRAIL radio science tracking.

---

## 3. Product-Specific Coordinate Verification Table

Every candidate terrain product is evaluated against its official PDS labels, GeoTIFF tags, and archive documentation. Where an explicit SPICE frame ID is not declared in the product metadata, it is recorded as `UNRESOLVED` pending formal geodetic alignment:

| Product Identifier | Horizontal Projection | Projection Latitude Type | Reference Radius ($R_{\text{ref}}$) | Declared Datum Name | SPICE Frame Alignment Status | Vertical Units |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`NAC_DTM_SHACKRDGE02`** | Polar Stereographic ($\phi_{ts}=-90^\circ, \lambda_0=0^\circ$) | Planetocentric | $1,737,400.0\text{ m}$ | `D_Moon` (SPHEROID 1737400) | **UNRESOLVED** (Tied to LOLA profiles; label declares `PLANETOCENTRIC`, no SPICE frame ID) | Meters (float32) |
| **`LPSR_85S_060M_201608`** | Polar Stereographic ($\phi_{ts}=-90^\circ, \lambda_0=0^\circ$) | Planetocentric | $1,737,400.0\text{ m}$ | `D_Moon_2000` (`Moon_2000_IAU_IAG`) | **UNRESOLVED** (GeoTIFF tags cite IAU 2000 Moon, not SPICE `MOON_ME` ID 31001 directly) | Binary flag (int16) |
| **`ldem_87s_5mpp` (Prod 81)** | Polar Stereographic ($\phi_{ts}=-90^\circ, \lambda_0=0^\circ$) | Planetocentric | $1,737,400.0\text{ m}$ | `D_Moon` (LOLA Datum) | **UNRESOLVED** (Orbit tracks in ME frame; GeoTIFF lacks explicit SPICE frame tag) | Meters (float32) |
| **`LDEM_80S_20MPP_ADJ` (Prod 90)** | Polar Stereographic ($\phi_{ts}=-90^\circ, \lambda_0=0^\circ$) | Planetocentric | $1,737,400.0\text{ m}$ | `D_Moon` (LOLA Datum) | **UNRESOLVED** (GEODYN tracking in ME frame; GeoTIFF tags lack explicit SPICE frame tag) | Meters (int16 / float32) |
| **`Site01_ldem_5mpp` (Prod 78)** | Polar Stereographic ($\phi_{ts}=-90^\circ, \lambda_0=0^\circ$) | Planetocentric | $1,737,400.0\text{ m}$ | `D_Moon` (LOLA Datum) | **UNRESOLVED** (Local ROI bounds; requires verification against master PDS3 label) | Meters (float32) |

---

## 4. Policy for Milestone M3 Contract Migration

- **Policy for M2.5:** Shared contracts (`contracts.py`) **remain completely unchanged** during Milestone M2.5. Synthetic pipeline tests and aggregation engines continue operating on non-negative synthetic models.
- **Policy for M3 Gate G1:** Specific validation bounds for $h_{\text{terrain}}$ will be derived directly from the verified spatial bounds and elevation ranges of the ingested datasets, rather than hard-coding an unverified universal constant.
