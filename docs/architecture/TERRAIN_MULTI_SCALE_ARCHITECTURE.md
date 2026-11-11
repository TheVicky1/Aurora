# AURORA — TERRAIN MULTI-SCALE ARCHITECTURE
## Three-Tier Topography Engine, Allocation of Products 104 & 78, Effective Resolving Power & Seam Harmonization

### 1. Architectural Scope & Context

Topographic modeling at the lunar south pole presents a fundamental multi-scale dilemma:
1. **Near-field micro-relief ($< 5\text{ km}$)**: Boulder hazards, localized slopes, and crater rim crests require ultra-high spatial detail ($0.5\text{--}5.0\text{ m/pixel}$) to evaluate lander footpad stability and localized antenna clearance.
2. **Regional terrain ($5\text{--}25\text{ km}$)**: Broad crater walls, ridges, and mounds dominate solar grazing shadow patterns at $20\text{--}40\text{ m/pixel}$.
3. **Far-field horizons ($25\text{--}120\text{ km}$)**: Distant massifs (e.g., Malapert Massif, Leibnitz Beta, Mons Mouton) rise $5\text{--}7\text{ km}$ above the reference sphere, casting long-range line-of-sight shadows across the pole at $120\text{ m/pixel}$.

Attempting to model the entire $120\text{ km}$ horizon radius at $0.5\text{--}5\text{ m}$ resolution requires handling over $5.7 \times 10^8$ grid cells per site—an intractable computational burden. Conversely, using a uniform $120\text{ m}$ grid obliterates local micro-topography.

Aurora resolves this by architecting a **Concentric Three-Tier Multi-Scale Terrain Engine** integrating all G0-approved NASA datasets: LROC NAC Stereo DTMs, **Product 104**, **Product 78**, Product 81, and Product 90.

```mermaid
flowchart TD
    subgraph Tier_1 ["Tier 1: Near-Field Micro-Relief (0 - 5 km)"]
        NAC["LROC NAC Stereo DTMs (3.5 m)<br/>Stereo-Photogrammetry"]
        P104["Product 104: LOLA/LROC SDEM (5 m)<br/>Shape-from-Shading for Artemis Regions"]
        P81["Product 81: LOLA South Pole Mosaic (5 m)<br/>Laser Altimetry (strictly 87.5°S - 90°S)"]
    end

    subgraph Tier_2 ["Tier 2: Regional Topography (5 - 25 km)"]
        P90_40["Product 90: LDEM_80S_40M (40 m)<br/>Continuous Regional DEM (-90° to -80°S)"]
        P78["Product 78: LOLA Targeted Site DEMs (20 m)<br/>High-Density Targeted Site Suites"]
    end

    subgraph Tier_3 ["Tier 3: Far-Field Horizons (25 - 120 km)"]
        P90_120["Product 90: LDEM_60S_120M (120 m)<br/>Far-Field Topography (-90° to -60°S)"]
    end

    Tier_1 -->|Annular Cosine Taper delta = 200m| Tier_2
    Tier_2 -->|Annular Cosine Taper delta = 200m| Tier_3
```

---

### 2. Comprehensive Source-to-Tier Allocation Matrix

The table below allocates all G0-approved NASA terrain products to their respective tiers, explicitly documenting their spatial coverage, nominal raster resolution, physical resolving power, and fallback behaviors:

| Tier | Dataset / Product ID | Nominal Resolution | Physical Resolving Power | Spatial Coverage Bounds | Scientific Role & Allocation Rationale | Fallback Precedence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1** | **LROC NAC Stereo DTMs** | $3.5\text{ m/pix}$ | $5\text{--}10\text{ m}$ in sunlit zones; degraded in deep shadow ($< 2^\circ$). | Targeted coverage for high-priority landing sites (e.g., Shackleton ridge). | Primary near-field micro-relief source where available. Geodetically tied to LOLA. | Fallback to **Product 104** or **Product 81**. |
| **Tier 1** | **Product 104 (LOLA/LROC SDEM)** | $5.0\text{ m/pix}$ | Effective $5\text{--}15\text{ m}$ through shape-from-shading (SfS) optical refinement. | Specific candidate regions (e.g., Connecting Ridge, Shackleton, de Gerlache). | High-resolution hybrid terrain combining LOLA active altimetry with LROC multi-illumination SfS. | Fallback to **Product 81** (if south of $-87.5^\circ$) or **Tier 2 Product 90**. |
| **Tier 1** | **Product 81 (LOLA 5m Mosaic)** | $5.0\text{ m/pix}$ | $10\text{--}50\text{ m}$ depending on cross-track laser shot density. | Restricted to $87.5^\circ\text{S}\text{--}90.0^\circ\text{S}$ (5 of 13 regions full, 1 partial, 7 zero). | Laser-only elevation model; penetrates deep polar shadows and PSRs where photogrammetry fails. | Fallback to **Tier 2 Product 90 (`80S_40M`)**. |
| **Tier 2** | **Product 78 (LOLA Site DEMs)** | $20.0\text{ m/pix}$ | $20\text{--}60\text{ m}$ along track; high-density site-specific orbits. | Targeted candidate sites (Shackleton, Faustini, Malapert, etc.). | High-resolution regional topography for specific candidate sites; superior track density to Product 90. | Fallback to **Product 90 (`80S_40M`)**. |
| **Tier 2** | **Product 90 (`LDEM_80S_40M`)** | $40.0\text{ m/pix}$ | $40\text{--}100\text{ m}$; continuous adjusted orbit tracks. | Continuous from $-90.0^\circ$ to $-80.0^\circ\text{S}$ ($360^\circ$ azimuth). | Primary baseline regional DEM covering all 13 Artemis 2022 regions and all 9 Artemis 2024 candidate sites. | Mandatory regional baseline. |
| **Tier 3** | **Product 90 (`LDEM_60S_120M`)** | $120.0\text{ m/pix}$ | $120\text{ m}$ at pole to $\approx 2\text{ km}$ at $-60^\circ\text{S}$ (see `EFFRES`). | Continuous from $-90.0^\circ$ to $-60.0^\circ\text{S}$ ($360^\circ$ azimuth). | Primary far-field horizon-casting layer for distant massifs out to $120\text{ km}$ radius. | Mandatory far-field baseline. |

---

### 3. Nominal Pixel Spacing vs. Physical Resolving Power

> [!WARNING]
> **Nominal Pixel Size Does Not Equal Ground Truth Resolution**:
> A critical engineering principle of Aurora is that a raster's nominal pixel spacing (e.g., $5\text{ m/pixel}$) does **not** imply independent $5\text{ m}$ physical terrain information:

1. **LOLA Laser Altimetry (Products 81 & 90)**:
   - The LOLA instrument fires a 5-beam diffractive optical element with a surface footprint of $\approx 5\text{ m}$ diameter per spot.
   - Along-track shot spacing is $\approx 56\text{ m}$ per detector; cross-track spacing between orbit tracks varies from $< 100\text{ m}$ at the pole to $> 1\text{--}2\text{ km}$ at lower polar latitudes ($-80^\circ\text{S}$).
   - Gridding LOLA shots into a $5\text{ m}$ or $40\text{ m}$ raster requires spatial interpolation over cross-track voids. Therefore, pixel values between orbit tracks reflect spline/kriging interpolation, not direct laser returns.
2. **Shape-from-Shading (Product 104)**:
   - Product 104 uses photoclinometry (Shape-from-Shading) to refine LOLA topography using multiple LROC NAC images under varying solar azimuths.
   - While it resolves fine-scale slopes ($5\text{--}10\text{ m}$), long-wavelength vertical accuracy is tied to LOLA altimetry, and photometric artifacts can emerge near low-albedo or shadow boundaries.
3. **Stereo Photogrammetry (LROC NAC DTMs)**:
   - Derived from automated stereo image cross-correlation.
   - In areas of low surface texture, extreme shadows ($< 2^\circ$ solar incidence), or severe glare, stereo matching fails, resulting in smoothed or interpolated patches within the nominal $3.5\text{ m}$ grid.

---

### 4. Observation Support, Effective Resolution & Uncertainty Layers

#### 4.1 LOLA `LDEC` Observation Support Semantics
- `LDEC_80S_40MPP_ADJ.TIF` and companion `LDEC` rasters are **observation-support / return count indicators**, NOT definitive interpolation masks.
- **Physical Meaning**: Each cell records the cumulative count of valid LOLA laser returns falling within that cell's spatial bounds.
- **Feathering Artifacts**: Overlapping sub-fields in mosaics introduce non-integer values (e.g., $3.42$) due to weighted distance feathering across tile borders.
- **Correct Interpretation**:
  - `LDEC` is a quantitative support indicator indicating local measurement density.
  - An `LDEC` value of $0.0$ indicates that no direct laser returns fell within the cell boundary, meaning the elevation in `LDEM` was populated via spatial interpolation.
  - However, **LDEC must not be used alone as a binary classification of validity**. Aurora maintains `LDEC` as an observation support metric. Distinct quality classifications are applied only when corroborated by product metadata or explicit error rasters.

#### 4.2 LOLA `EFFRES` Effective Resolution Layer
- For Tier 3 (`LDEM_60S_120MPP_ADJ_EFFRES.TIF`), the GSFC LOLA team provides an explicit spatial resolving power raster.
- Because polar orbit tracks converge at the pole and spread out at lower latitudes, the actual resolving power varies continuously from $120\text{ m}$ near $-90^\circ\text{S}$ to $> 1.5\text{ km}$ near $-60^\circ\text{S}$. Aurora logs the effective resolution of controlling horizon obstacles.

#### 4.3 Inherited Gate G0 Constraint: Product 78 Clone Files
- In accordance with Gate G0 governance, the 100 clone files associated with Product 78 are **excluded from current ingestion and uncertainty propagation**.
- Their generation methodology remains unresolved.
- Reconsideration is deferred pending authoritative methodology evidence and documentation.

---

### 5. Multi-Scale Seam Harmonization: The Gate G3 Validation Protocol

Merging rasters of differing spatial resolutions ($5\text{ m} \to 40\text{ m} \to 120\text{ m}$) can create artificial cliff steps ($\Delta z > 10\text{ m}$) at transition perimeters ($r = 5\text{ km}$ and $r = 25\text{ km}$), generating spurious horizon spikes during ray-marching.

Before multi-scale blending is authorized for production in Gate G3, it must satisfy the **6-step validation protocol**:

```mermaid
flowchart TD
    S1["1. Pixel Registration Audit<br/>(Verify PixelIsArea vs PixelIsPoint)"] --> S2
    S2["2. Affine Transform Concordance<br/>(Confirm exact integer scale ratios: 120/40 = 3)"] --> S3
    S3["3. Datum Concordance Verification<br/>(Confirm shared datum R_ref = 1,737,400.0 m)"] --> S4
    S4["4. Overlap Residual Difference Map<br/>(Delta z = z_fine - z_coarse in mutual overlap)"] --> S5
    S5["5. Gradient & Discontinuity Metrics<br/>(Quantify mean bias, RMSE, max vertical step <= 5.0 m)"] --> S6
    S6["6. Annular Cosine Transition Blending<br/>(Apply smooth blending window across delta = 200 m)"]
```

1. **Pixel Registration Audit**: Inspect GeoTIFF tags (`GTRasterTypeGeoKey`). Both rasters must adhere to `PixelIsArea` (corner-registered) convention. If one is `PixelIsPoint`, apply a half-pixel phase offset:
   $$\Delta x = +0.5 \Delta s, \quad \Delta y = -0.5 \Delta s$$
2. **Affine Transform Concordance**: Verify that spatial grid pixel sizes scale by exact integer multiples:
   $$\frac{\Delta s_{\text{T3}}}{\Delta s_{\text{T2}}} = \frac{120.0\text{ m}}{40.0\text{ m}} = 3.000$$
3. **Datum Concordance**: Confirm both rasters reference the identical lunar sphere ($R_{\text{ref}} = 1,737,400.0\text{ m}$) and polar stereographic projection origin.
4. **Overlap Elevation Difference Residuals ($\Delta z$)**: Resample coarse grids to fine grid resolution across mutual overlap zones (e.g., $-90^\circ$ to $-80^\circ$) and generate residual difference surfaces:
   $$\Delta z(x, y) = z_{\text{fine}}(x, y) - z_{\text{coarse\_resampled}}(x, y)$$
5. **Discontinuity & Gradient Metrics**: Compute the mean elevation bias ($\mu_{\Delta z}$), standard deviation ($\sigma_{\Delta z}$), and maximum vertical step at the transition boundary ($r = 25\text{ km}$). The maximum unblended vertical step must be $\le 5.0\text{ m}$.
6. **Annular Cosine Transition Blending**:
   Apply an annular cosine weighting taper across a transition margin of width $\delta = 200\text{ m}$ centered at boundary radius $r_b$ ($5\text{ km}$ or $25\text{ km}$):
   $$w(r) = \begin{cases} 
   1.0 & r < r_b - \frac{\delta}{2} \\
   \frac{1}{2} \left[ 1 + \cos\left( \pi \frac{r - (r_b - \delta/2)}{\delta} \right) \right] & r_b - \frac{\delta}{2} \le r \le r_b + \frac{\delta}{2} \\
   0.0 & r > r_b + \frac{\delta}{2}
   \end{cases}$$
   The blended elevation is:
   $$z_{\text{blended}}(r) = w(r) z_{\text{fine}}(r) + (1 - w(r)) z_{\text{coarse}}(r)$$

---

### 6. Integration with `TerrainRayProvider` Protocol

The multi-scale terrain engine implements Aurora's established `TerrainRayProvider` protocol:

```python
class MultiScaleTerrainRayProvider:
    """Production provider managing concentric Tier 1, Tier 2, and Tier 3 rasters."""

    def __init__(
        self,
        tier1_binding: RasterBinding | None,  # NAC DTM, Product 104, or Product 81
        tier2_binding: RasterBinding,         # Product 90 (40m) or Product 78 (20m)
        tier3_binding: RasterBinding,         # Product 90 (120m)
        blending_margin_m: float = 200.0,
    ) -> None:
        self._t1 = tier1_binding
        self._t2 = tier2_binding
        self._t3 = tier3_binding
        self._delta = blending_margin_m

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
    ) -> TerrainRaySupport:
        """Sample concentric terrain tiers along directional ray with seam blending."""
        # 1. Distances: d in (0, maximum_distance_m]
        # 2. d in [0, 5 km]: sample Tier 1 (if available) else Tier 2
        # 3. d in [5 km, 25 km]: sample Tier 2
        # 4. d in [25 km, 120 km]: sample Tier 3
        # 5. Apply cosine blending at tier boundaries (r=5km, r=25km)
        # 6. Return typed TerrainRaySupport with support intervals and observation quality
        ...
```

This guarantees seamless compatibility with Aurora's existing `HorizonEngine` while incorporating all approved NASA polar terrain products.
