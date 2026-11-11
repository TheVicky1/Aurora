# AURORA — LUNAR COORDINATE AND DATUM ARCHITECTURE
## Canonical Spatial Reference Framework, Provisional Custom Lunar CRS, Vertical Datum & SPICE Transformations

### 1. Architectural Scope & Context

Precise environmental modeling at the lunar south pole requires rigorous spatial-reference, coordinate, and datum definitions. A failure to distinguish between coordinate representation frames, reference surfaces, and physical distances introduces severe artifacts into line-of-sight ray-marching, solar illumination angles, and Direct-to-Earth communication vectors.

This document establishes the canonical spatial-reference architecture for Aurora, reconciling NASA cartographic standards (LOLA / LROC) with NASA NAIF SPICE astrodynamics:
- **No Earth EPSG Codes**: Rejects inappropriate terrestrial projections (such as EPSG:3032).
- **Provisional Custom Lunar Projected CRS**: Defines a custom lunar polar stereographic CRS (`Lunar_Polar_Stereographic_South_Pole`) directly traceable to NASA LOLA/LROC parameters, explicitly designated **`PROVISIONAL`** pending Gate G3 control-point verification against authoritative NASA product headers and PDS labels.
- **Datum, Observer-Height Direction & Origin Geometry**: Establishes radial distances from the lunar center of mass via the concentric datum sphere without introducing hard-coded terrain elevation bounds, and explicitly defines the observer mast measurement direction.
- **Source Latitude Conventions**: Preserves declared source product conventions (planetocentric vs. planetographic).

```mermaid
flowchart TD
    subgraph SPICE_Astrodynamics ["SPICE Celestial Reference Frames (Origin: Body 301 CoM)"]
        PA["MOON_PA<br/>(Principal Axes Frame 31007)<br/>Dynamic Libration & Gravity"]
        ME["MOON_ME<br/>(Mean Earth / Polar Axis Frame 31006)<br/>Cartographic Baseline"]
        PA <-->|"pxform Rotation R(t)<br/>Origin Translation = 0 m"| ME
    end
    
    subgraph Canonical_Spatial ["Canonical Geographic Representation"]
        ME <-->|"Source-Verified Lat Convention Mapping<br/>Radial Distance r = R_ref + h_terrain > 0"| GEO["Lunar Geographic Coordinates<br/>(Lat phi, Lon lambda, Radius r)"]
    end
    
    subgraph Map_Projections ["Provisional Custom Lunar Polar Stereographic (R_ref = 1,737,400 m)"]
        GEO <-->|"Lunar_Polar_Stereographic_South_Pole<br/>(Provisional Pending G3 GCP Validation)"| STEREO["Projected Grid Coordinates<br/>(Easting x, Northing y, Height z)"]
        STEREO <-->|"Affine Matrix + Half-Pixel Shift"| RASTER["Raster Image Coordinates<br/>(Column u, Row v)"]
    end
```

---

### 2. Canonical Spatial Reference Definitions

#### 2.1 Latitude Conventions: Planetocentric vs. Planetographic
- **Planetocentric Latitude ($\phi_{\text{pc}}$)**: The angle between the Moon's equatorial plane and a radial vector extending from the lunar center of mass to the surface point:
  $$\phi_{\text{pc}} \in [-90.0^\circ, +90.0^\circ]$$
  Where $-90.0^\circ$ corresponds to the south pole, $0.0^\circ$ to the equator, and $+90.0^\circ$ to the north pole.
- **Planetographic Latitude ($\phi_{\text{pg}}$)**: Defined by the surface normal relative to a reference biaxial ellipsoid. For a spherical reference body ($f = 0$), the surface normal passes through the body center, making $\phi_{\text{pg}}$ mathematically equal to $\phi_{\text{pc}}$:
  $$\phi_{\text{pg}} \equiv \phi_{\text{pc}} \quad (\text{strictly conditional on } f = 0)$$

> [!IMPORTANT]
> **Source-Declared Latitude Convention Governance**:
> Mathematical equivalence under a spherical model ($f = 0$) does **not** permit ignoring a source product's declared coordinate convention. Source datasets in PDS3/PDS4 labels explicitly declare whether their coordinate grid is indexed as `PLANETOCENTRIC` or `PLANETOGRAPHIC`. Aurora's ingestion engine audits each raster label:
> - NASA LOLA products (Products 90, 81, 78) and LROC NAC DTMs declare `PROJECTION_LATITUDE_TYPE = PLANETOCENTRIC`.
> - Any historical or auxiliary product declaring an alternative ellipsoid or planetographic latitude must be transformed under its own declared convention before entering the canonical `MOON_ME` framework.

#### 2.2 Longitude Conventions: Positive-East & Normalization
- **Positive-East Longitude ($\lambda$)**: Longitude increases eastward from the lunar prime meridian (the mean sub-Earth meridian):
  $$\lambda \in [-180.0^\circ, +180.0^\circ] \quad \text{or} \quad \lambda \in [0.0^\circ, 360.0^\circ)$$
- **Normalization Rule**: Aurora enforces the half-open interval:
  $$\lambda \in (-180.0^\circ, +180.0^\circ]$$
  Values outside this range are wrapped deterministically using:
  $$\lambda_{\text{norm}} = ((\lambda + 180.0^\circ) \pmod{360.0^\circ}) - 180.0^\circ$$
  *(If $\lambda_{\text{norm}} = -180.0^\circ$, it is mapped to $+180.0^\circ$ to maintain a unique representation of the antimeridian).*

---

### 3. Vertical Datum, Observer-Height Direction & Radial Geometry

A central requirement of Gate G1 is establishing the exact physical geometry connecting frame origin, reference sphere datum, terrain elevation, and observer mast height without introducing arbitrary global elevation limits:

```mermaid
flowchart TD
    subgraph Lunar_Radial_Geometry ["Radial & Slope Geometry Relative to Lunar Center of Mass (SPICE 301)"]
        CoM((Lunar Center of Mass<br/>Origin: 0, 0, 0 in MOON_ME)) -->|r = R_ref| Datum["Lunar Reference Sphere Datum<br/>(R_ref = 1,737,400.0 m)"]
        Datum -->|"Signed h_terrain (positive, zero, or negative)"| Ground["Local Terrain Surface<br/>r_terrain = R_ref + h_terrain > 0"]
        Ground -->|"h_mast >= 0 along Radial Zenith (u_Zenith)"| Obs["Leveled Observer / Sensor Mast<br/>r_obs = r_terrain + h_mast > 0"]
        Ground -.->|"Local Surface Normal (n_surface)<br/>(Sloped Vehicle Vertical: Deferred to M4)"| Sloped["Tilted Mast (Angle beta)"]
    end
```

#### 3.1 Derivation of Radial Distance from Lunar Center of Mass
In SPICE astrodynamics, the `MOON_ME` (Mean Earth / Polar Axis, Frame ID `31006`) body-fixed reference frame has its coordinate origin placed explicitly at the **Lunar Center of Mass (SPICE body ID 301)**.

1. **The Reference Sphere Datum ($R_{\text{ref}}$)**:
   - The adopted lunar datum is a sphere of constant radius:
     $$R_{\text{ref}} = 1,737,400.0\text{ m} \quad (1,737.4\text{ km})$$
   - This sphere is defined as strictly **concentric with the lunar center of mass** (origin $(0, 0, 0)$ in `MOON_ME`).
2. **Signed Terrain Elevation ($h_{\text{terrain}}$)**:
   - The signed physical height of the bare lunar surface measured radially outward along the position vector relative to the reference sphere:
     $$h_{\text{terrain}} = r_{\text{terrain}} - R_{\text{ref}}, \quad h_{\text{terrain}} \in \mathbb{R}$$
   - Terrain elevation can be positive, zero, or negative relative to $R_{\text{ref}}$.
3. **Non-Negative Observer / Mast Height ($h_{\text{mast}}$) & Direction Definition**:
   - Physically, an instrument mast above sloped lunar ground can be referenced along two distinct vectors:
     - **Local Radial Outward Direction ($\hat{u}_{\text{Zenith}}$)**: Directed radially outward from the lunar center of mass (normal to the reference sphere datum, corresponding to idealized leveled plumb vertical).
     - **Local Terrain Surface Normal ($\hat{n}_{\text{surface}}$)**: Perpendicular to the local sloped terrain surface tilted by local slope angle $\beta$. On sloped terrain ($\beta > 0$), a mast tilted with the terrain normal exhibits a reduced radial component ($h_{\text{mast}}\cos\beta$) and a downslope lateral shift ($h_{\text{mast}}\sin\beta$).
   - **Aurora Milestone M3 Baseline Specification**: `observer_height_m` ($h_{\text{mast}} \ge 0.0\text{ m}$) is explicitly defined along the **local radial outward direction ($\hat{u}_{\text{Zenith}}$)**, representing a leveled lander/rover mast aligned with spherical zenith and maintaining exact geometric consistency with `HorizonEngine.apparent_elevation_deg()`. Modeling tilted spacecraft attitude along $\hat{n}_{\text{surface}}$ on steep slopes is deferred to **Milestone M4 (Vehicle-Specific Landing Safety & Hazard Modeling)**.
4. **Derived Strictly Positive Radial Distance ($r$)**:
   - Both terrain radial distance and observer radial distance are measured directly from the `MOON_ME` origin (lunar center of mass):
     $$r_{\text{terrain}} = R_{\text{ref}} + h_{\text{terrain}} > 0$$
     $$r_{\text{obs}} = R_{\text{ref}} + h_{\text{terrain}} + h_{\text{mast}} > 0$$
   - **No Assumed Universal Elevation Minimum**: Aurora **strictly rejects** any hard-coded global lower or upper elevation limit (such as $-9{,}100\text{ m}$ or $r \ge 1{,}728{,}300\text{ m}$). Positivity ($r_{\text{terrain}} > 0$ and $r_{\text{obs}} > 0$) and physical validity bounds are enforced strictly by checking verified geometry ($h_{\text{mast}} \ge 0$) and actual ingested NASA raster metadata (`VALID_MINIMUM` / `VALID_MAXIMUM` / NoData tags) at ingestion and runtime.

---

### 4. Custom Lunar Projected CRS (**`PROVISIONAL`** Pending Gate G3 Validation)

> [!CAUTION]
> **Rejection of Earth EPSG Identifiers**:
> Previous drafts referenced EPSG:3032 ("WGS 84 / Australian Antarctic Polar Stereographic"). EPSG:3032 is an Earth-specific CRS based on the WGS 84 terrestrial ellipsoid ($a = 6,378,137\text{ m}$). It is completely invalid for lunar cartography and is permanently purged from Aurora's architecture.

> [!IMPORTANT]
> **Provisional Status & Validation Mandate**:
> The WKT2 and PROJ representations defined below are formally classified as **`PROVISIONAL`**. No WKT2 or PROJ string is locked for production until Gate G3 completes numerical forward/inverse tests AND Ground Control Point (GCP) comparisons directly against authoritative NASA raster geotransforms and PDS labels (matching published `MAXIMUM_LATITUDE`, `MINIMUM_LATITUDE`, `EASTERNMOST_LONGITUDE`, and `WESTERNMOST_LONGITUDE` bounds).

#### 4.1 Variant A vs. Variant B Parameterization Analysis
Standard OGC WKT2 and PROJ 9 distinguish two distinct polar stereographic parameterizations:
1. **Polar Stereographic Variant A (`EPSG:9810` parameterization)**:
   - Parameterized directly via **latitude of natural origin** ($\phi_0 = -90.0^\circ$), **longitude of origin** ($\lambda_0 = 0.0^\circ$), and **scale factor at natural origin** ($k_0 = 1.0$).
   - Used mathematically when scale is unified ($k_0 = 1.0$) directly at the South Pole ($\phi_0 = -90.0^\circ$).
   - **Canonical PROJ Representation**: `+proj=stere +lat_0=-90 +lon_0=0 +k=1 +x_0=0 +y_0=0 +R=1737400 +units=m +no_defs` (omitting redundant `+lat_ts` to avoid conflicting PROJ scale overrides).
2. **Polar Stereographic Variant B (`EPSG:9829` parameterization)**:
   - Parameterized via **latitude of standard parallel** ($\phi_{\text{ts}}$) where scale equals $1.0$, rather than specifying $k_0$ directly.
   - Applicable primarily when a polar product is explicitly scaled at an off-pole standard parallel (e.g., $\phi_{\text{ts}} = -75.0^\circ$ in select regional mosaics).
   - *NASA Metadata Observation*: Legacy GDAL/ArcGIS exporters used on GSFC LOLA GDRs and LROC NAC GeoTIFFs frequently emit `Polar Stereographic (variant B)` headers with `Latitude of standard parallel = -90` (where, on a sphere, Variant B mathematically reduces to $k_0 = 1.0$). Aurora's CRS reader must recognize both Variant A ($k_0 = 1.0$ at pole) and legacy NASA Variant B ($\phi_{\text{ts}} = -90^\circ$) headers without corrupting geotransforms.

#### 4.2 Provisional Specification Parameters (`Lunar_Polar_Stereographic_South_Pole`)
- **CRS Identifier / Name**: `Lunar_Polar_Stereographic_South_Pole`
- **Geodetic Datum**: `D_Moon_2000` (Mean Earth / Polar Axis frame reference sphere)
- **Ellipsoid**: Sphere with radius $R = 1,737,400.0\text{ m}$, flattening $f = 0.0$ ($1/f = \infty$)
- **Prime Meridian**: Mean Earth meridian ($0.0^\circ$ longitude)
- **Projection Method**: Polar Stereographic Variant A (scale factor $k_0 = 1.0$ at $\phi_0 = -90.0^\circ$) for pole-scaled LOLA products; Variant B when an off-pole $\phi_{\text{ts}}$ is declared in source headers.
- **Projection Origin**:
  - Latitude of natural origin ($\phi_0$): $-90.0^\circ$ (South Pole)
  - Longitude of origin ($\lambda_0$): $0.0^\circ$ (Prime Meridian aligned with positive $Y$-axis)
- **False Easting / Northing**: $0.0\text{ m} / 0.0\text{ m}$
- **Cartesian Axis Orientation & Units**:
  - In South Polar Stereographic, meridians radiating outward from the south pole advance *northward*.
  - Easting ($X$, `Order 1`): Positive along $+90.0^\circ\text{E}$ meridian (`north`, `MERIDIAN[90]`), linear unit metre ($\text{m}$).
  - Northing ($Y$, `Order 2`): Positive along $0.0^\circ$ meridian (`north`, `MERIDIAN[0]`, facing Earth), linear unit metre ($\text{m}$).

#### 4.3 Provisional WKT2 Definition (Subject to Gate G3 Header/GCP Verification)
```wkt
PROJCRS["Lunar_Polar_Stereographic_South_Pole_Provisional",
    BASEGEOGCRS["GCS_Moon_2000",
        DATUM["D_Moon_2000",
            ELLIPSOID["Moon_2000_Sphere",1737400,0,
                LENGTHUNIT["metre",1]]],
        PRIMEM["Reference_Meridian",0,
            ANGLEUNIT["degree",0.0174532925199433]],
        CS[ellipsoidal,2],
            AXIS["latitude",north,
                ORDER[1],
                ANGLEUNIT["degree",0.0174532925199433]],
            AXIS["longitude",east,
                ORDER[2],
                ANGLEUNIT["degree",0.0174532925199433]]],
    CONVERSION["Polar_Stereographic_South_Pole_Variant_A",
        METHOD["Polar Stereographic (variant A)"],
        PARAMETER["Latitude of natural origin",-90,
            ANGLEUNIT["degree",0.0174532925199433]],
        PARAMETER["Longitude of natural origin",0,
            ANGLEUNIT["degree",0.0174532925199433]],
        PARAMETER["Scale factor at natural origin",1,
            SCALEUNIT["unity",1]],
        PARAMETER["False easting",0,
            LENGTHUNIT["metre",1]],
        PARAMETER["False northing",0,
            LENGTHUNIT["metre",1]]],
    CS[Cartesian,2],
        AXIS["easting (X)",north,
            MERIDIAN[90,
                ANGLEUNIT["degree",0.0174532925199433]],
            ORDER[1],
            LENGTHUNIT["metre",1]],
        AXIS["northing (Y)",north,
            MERIDIAN[0,
                ANGLEUNIT["degree",0.0174532925199433]],
            ORDER[2],
            LENGTHUNIT["metre",1]]]
```

#### 4.4 Provisional PROJ String Representation
```text
+proj=stere +lat_0=-90 +lon_0=0 +k=1 +x_0=0 +y_0=0 +R=1737400 +units=m +no_defs
```
*(Note: When ingesting raw NASA GeoTIFFs in Gate G3, the product's embedded affine geotransform and GeoKeys are read directly as the primary control, and the custom CRS above is verified against those embedded headers).*

---

### 5. Mathematical Projection Equations (Pole-Scaled Formulation, $k_0 = 1.0$)

#### 5.1 Forward Transformation ($(\phi, \lambda) \longrightarrow (x, y)$)
Given planetocentric latitude $\phi < 0$ and Positive-East longitude $\lambda$:
1. Scale factor $m$ for Polar Stereographic centered at $\phi_0 = -90^\circ$ with $k_0 = 1.0$:
   $$m = \frac{2 R_{\text{ref}}}{1 - \sin(\phi)}$$
2. Projected planar coordinates:
   $$x = m \cos(\phi) \sin(\lambda - \lambda_0)$$
   $$y = m \cos(\phi) \cos(\lambda - \lambda_0)$$
   *(Check at $\phi = -85^\circ$: for $\lambda = 0^\circ$, $x = 0$, $y > 0$; for $\lambda = +90^\circ$, $x > 0$, $y = 0$, matching LOLA GDR axis conventions).*

#### 5.2 Inverse Transformation ($(x, y) \longrightarrow (\phi, \lambda)$)
Given projected coordinates $(x, y)$:
1. Planar radius: $\rho = \sqrt{x^2 + y^2}$.
2. If $\rho = 0.0$:
   $$\phi = -90.0^\circ, \quad \lambda = 0.0^\circ$$
3. Otherwise:
   $$c = 2 \arctan\left(\frac{\rho}{2 R_{\text{ref}}}\right)$$
   $$\phi = c - \frac{\pi}{2}$$
   $$\lambda = \lambda_0 + \operatorname{atan2}(x, y)$$
   Normalize $\lambda$ into $(-180.0^\circ, +180.0^\circ]$.

---

### 6. Lunar Astrodynamic Reference Frames: `MOON_ME` vs `MOON_PA`

Aurora interfaces with three standard NAIF SPICE reference frames:

| Frame Name | SPICE Frame ID | Definition / Base Standard | Origin | Primary Scientific Role |
| :--- | :--- | :--- | :--- | :--- |
| **`MOON_ME`** | `31006` (or `IAU_MOON`) | Mean Earth / Polar Axis | Lunar Center of Mass (`301`) | Canonical cartographic frame. Primary frame for LOLA DEMs, LROC DTMs, and terrain ray-marching. |
| **`MOON_PA`** | `31007` | Principal Axes | Lunar Center of Mass (`301`) | Dynamic physical libration frame. Primary frame for GRAIL gravity models and numerical ephemerides. |
| **`IAU_MOON`** | `10020` | IAU Working Group Model | Lunar Center of Mass (`301`) | General IAU cartographic reference model. |

#### 6.1 Frame Origin Coincidence
Both `MOON_ME` and `MOON_PA` are body-fixed frames centered at the **Lunar Center of Mass (SPICE body ID 301)**. There is zero translational displacement between their origins:
$$\vec{T}_{\text{ME} \to \text{PA}} = \begin{bmatrix} 0 \\ 0 \\ 0 \end{bmatrix}\text{ m}$$

#### 6.2 SPICE Frame Rotation: `pxform` vs `sxform`
Transforming vectors between `MOON_ME` and `MOON_PA` is a pure rotation governed by the lunar physical libration matrix $\mathbf{R}(t)$:
- **Position Vector Transformation (`pxform`)**:
  Computes the $3 \times 3$ rotation matrix expressing the same position vector in another frame at epoch $t$:
  $$\vec{r}_{\text{PA}}(t) = \mathbf{R}_{\text{ME} \to \text{PA}}(t) \cdot \vec{r}_{\text{ME}}$$
- **State Vector Transformation (`sxform`)**:
  Computes the $6 \times 6$ state transformation including velocity and rotational derivatives $\dot{\mathbf{R}}(t)$:
  $$\begin{bmatrix} \vec{r}_{\text{PA}} \\ \vec{v}_{\text{PA}} \end{bmatrix} = \begin{bmatrix} \mathbf{R}(t) & \mathbf{0} \\ \dot{\mathbf{R}}(t) & \mathbf{R}(t) \end{bmatrix} \begin{bmatrix} \vec{r}_{\text{ME}} \\ \vec{v}_{\text{ME}} \end{bmatrix}$$

#### 6.3 Physical Nature of Coordinate Differences
The Euclidean norm of the component difference:
$$\Delta d = \left\| \vec{r}_{\text{PA}} - \vec{r}_{\text{ME}} \right\| = \left\| (\mathbf{R}(t) - \mathbf{I}) \vec{r}_{\text{ME}} \right\|$$
represents a **change in coordinate representation components**, NOT a physical displacement of lunar surface features, an origin offset, or a geolocation error. Surface features remain physically stationary on the rigid Moon.

---

### 7. Contract Migration Plan (Project Owner Submission)

The current domain contract `LunarCoordinate` in `simulator.contracts` conflates terrain elevation with observer height:
```python
# CURRENT M1-M2.5 CONTRACT (Unmodified in G1)
class LunarCoordinate(ContractModel):
    latitude_deg: LatitudeDegrees
    longitude_deg: LongitudeDegrees
    height_m: NonNegativeMeters = 0.0  # Enforces ge=0.0
    frame: Literal["MOON_ME"] = "MOON_ME"
```

#### 7.1 Proposed Gate G3 Contract Evolution
To support real lunar terrain without breaking backwards compatibility, Aurora proposes splitting the vertical dimension in Gate G3:
```python
# PROPOSED REVISED CONTRACT (For Owner Approval)
class LunarCoordinate(ContractModel):
    latitude_deg: LatitudeDegrees
    longitude_deg: LongitudeDegrees
    elevation_datum_m: FiniteNumber = 0.0  # Signed height relative to R_ref
    frame: Literal["MOON_ME"] = "MOON_ME"

class SimulationConfiguration(ContractModel):
    observer_height_m: NonNegativeMeters = 2.0  # Radial height above local terrain (along u_Zenith)
```

#### 7.2 Migration Strategy
1. **Gate G1**: Document the migration architecture and provisional CRS; keep contracts strictly untouched.
2. **Gate G2**: Authorize acquisition protocols and verify data schemas.
3. **Gate G3**: Following Project Owner approval and verification of the custom CRS against NASA headers, update `simulator/contracts.py`, regenerate JSON schemas via `scripts/export_simulator_contract_schema.py`, update consumer fixtures, and update web TypeScript types simultaneously.
