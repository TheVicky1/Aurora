# SPICE Kernel Manifest & Geodesy Research: Core Lunar Ephemeris

**Milestone:** M3 Architecture Blueprint (Gate G0 Research Specification)  
**Subsystem:** Celestial Mechanics & Astrodynamics Engine  
**Classification:** NAIF SPICE Geometry & Coordinate Frame Specification  
**Review Status:** Gate G0 Technical Rectification Pass

---

## 1. Role of SPICE in Aurora

Aurora evaluates **NAIF SPICE** (via `SpiceyPy` / CSPICE N0067 in Python) to model apparent solar and terrestrial elevation and azimuth angles, physical librations, and coordinate transformations between celestial, inertial, and lunar body-fixed reference frames.

---

## 2. Candidate Baseline Kernel Set for Evaluation

The preliminary kernel set acquired during feasibility probing consists of:

| Kernel Type | File Name | Canonical Size | NAIF Archive Location | Candidate Evaluation Role |
| :--- | :--- | :--- | :--- | :--- |
| **LSK (Leapseconds)** | `naif0012.tls` | $5,257\text{ bytes}$ | `/generic_kernels/lsk/` | Maps UTC timestamps to continuous Ephemeris Time (ET / Barycentric Dynamical Time TDB). |
| **FK (Frame Kernel)** | `moon_080317.tf` | $21,437\text{ bytes}$ | `/generic_kernels/fk/satellites/` | Defines lunar body-fixed reference frames (`MOON_ME`, `MOON_PA`, `IAU_MOON`). |
| **PCK (Text Constants)** | `pck00010.tpc` | $126,143\text{ bytes}$ | `/generic_kernels/pck/` | Provides IAU standard reference radii, triaxial axes, and secular orientation parameters for the Moon, Earth, and Sun. |
| **PCK (Binary High-Precision)**| `moon_pa_de421_1900-2050.bpc` | $1,770,496\text{ bytes}$ | `/generic_kernels/pck/` | Contains numerically integrated high-precision lunar physical libration angles consistent with JPL DE421 ephemeris. |
| **SPK (Planetary Ephemeris)** | `de421.bsp` (or `de440.bsp`) | $16,846,848\text{ bytes}$ ($114\text{ MB}$ for DE440) | `/generic_kernels/spk/planets/` | High-precision Chebyshev polynomials providing position and velocity vectors for Sun (10), Earth (399), and Moon (301) relative to Solar System Barycenter (0). |

---

## 3. Engineering Requirements for Production SPICE Approval

Downloading candidate kernels demonstrates transfer capability only; it does not constitute architectural approval. Before Gate G2 implementation, the following engineering requirements must be satisfied:

1. **Kernel Compatibility Matching:**
   - Planetary ephemeris and lunar physical libration models must pair strictly:
     * `de421.bsp` must be paired with `moon_pa_de421_*.bpc`.
     * `de440.bsp` must be paired with `moon_pa_de440_*.bpc` or `moon_pa_de442_*.bpc`.
     * Mixing DE421 orientation with DE440 ephemeris introduces unmodeled libration residuals.
2. **Leapseconds Kernel Currency:**
   - Confirm whether `naif0012.tls` is the current official release or if a successor kernel covers the target simulation epoch.
3. **Time Coverage Windows:**
   - Validate that Chebyshev polynomial expansion intervals in the selected SPK and binary PCK cover the entire intended mission planning horizon (e.g., 2026–2035).
4. **Frame Kernel ID Validation:**
   - Confirm frame IDs in `moon_080317.tf`:
     * Frame `MOON_PA` (Principal Axes) = `31000` (aliased to `MOON_PA_DE421` = `31006`)
     * Frame `MOON_ME` (Mean Earth / Polar Axis) = `31001` (aliased to `MOON_ME_DE421` = `31007`)
     * Both frames share the same center: NAIF ID `301` (Lunar Center of Mass).

---

## 4. Lunar Coordinate Frame Distinctions: `MOON_ME` vs `MOON_PA`

```mermaid
flowchart TD
    Inertial["J2000 / ICRF Inertial Frame"] -->|SPK ephemeris| Bary["Planetary Positions"]
    Inertial -->|Binary PCK moon_pa_de421| PA["MOON_PA: Principal Axes Frame (Center ID 301)"]
    PA -->|Frame Kernel moon_080317.tf Euler rotation| ME["MOON_ME: Mean Earth / Polar Axis Frame (Center ID 301)"]
    Inertial -->|Text PCK pck00010.tpc| IAU["IAU_MOON: IAU/IAG Analytical Cartographic Frame"]
```

### 4.1 Frame Definitions & Physical Origin of Difference
1. **`MOON_PA` (Principal Axes Frame, NAIF ID 31000 / 31006):**
   - Frame axes coincide with the principal axes of inertia of the Moon.
   - The primary dynamical frame in which numerical integration of lunar physical libration is conducted by JPL.
2. **`MOON_ME` (Mean Earth / Polar Axis Frame, NAIF ID 31001 / 31007):**
   - The $z$-axis coincides with the mean rotational pole of the Moon.
   - The $x$-axis points toward the mean direction of the center of the Earth (the sub-Earth point at $0^\circ\text{N}, 0^\circ\text{E}$).
   - **Cartographic Standard:** Modern lunar topographic datasets (LOLA GDR, LROC NAC DTMs) are referenced to the Mean Earth / Polar Axis system.
3. **Euler Angle Relation in `moon_080317.tf`:**
   `MOON_ME_DE421` is defined as a fixed-rotation Text Kernel Frame (TKFRAME - Class 4) relative to `MOON_PA_DE421` (Class 2 PCK frame) using a 3-2-1 Euler sequence:
   $$\text{Angles: } (67.92'', 78.56'', 0.30'') \quad \text{around axes } (3, 2, 1)$$

---

## 5. SPICE Transformation Specification & Interpretation: `pxform` vs `sxform`

### 5.1 Function Distinctions & Scope
- **`pxform(from_frame, to_frame, et)`:** Returns the $3 \times 3$ coordinate rotation matrix $\mathbf{R}(t)$ mapping position vectors between two frames that share a common origin:
  $$\vec{r}_{\text{to}} = \mathbf{R}(t) \cdot \vec{r}_{\text{from}}$$
  *Scope:* Valid for position vectors when both frames share the same origin. It is **not** a complete transformation if the coordinate systems have different origins.
- **`sxform(from_frame, to_frame, et)`:** Returns the $6 \times 6$ state transformation matrix $\mathbf{S}(t)$ mapping position and velocity state vectors:
  $$\begin{bmatrix} \vec{r}_{\text{to}} \\ \vec{v}_{\text{to}} \end{bmatrix} = \begin{bmatrix} \mathbf{R}(t) & \mathbf{0} \\ \dot{\mathbf{R}}(t) & \mathbf{R}(t) \end{bmatrix} \begin{bmatrix} \vec{r}_{\text{from}} \\ \vec{v}_{\text{from}} \end{bmatrix}$$
  *Scope:* Required when transforming moving vehicles or velocity vectors where frame rotation rates induce Coriolis and centrifugal velocity components ($\dot{\mathbf{R}}(t) \ne \mathbf{0}$).
  *Note:* Between `MOON_ME` and `MOON_PA`, because the relative transformation is a fixed angular rotation defined in `moon_080317.tf`, $\dot{\mathbf{R}}(t) \equiv \mathbf{0}$. However, between an inertial frame (`J2000`) and either lunar body-fixed frame, $\dot{\mathbf{R}}(t) \ne \mathbf{0}$.

### 5.2 Correct Interpretation of Frame Vector Differences

When $\vec{r}_{\text{ME}}$ is rotated into `MOON_PA` via $\vec{r}_{\text{PA}} = \mathbf{R} \cdot \vec{r}_{\text{ME}}$, both $\vec{r}_{\text{ME}}$ and $\vec{r}_{\text{PA}}$ represent the **exact same physical point and vector**, expressed with respect to different coordinate axes.

The numerical vector difference:
$$\vec{d} = \vec{r}_{\text{PA}} - \vec{r}_{\text{ME}} = (\mathbf{R}_{\text{ME}\to\text{PA}} - \mathbf{I}) \vec{r}_{\text{ME}}$$
is a **coordinate-component / vector difference** between the two representations.

> [!IMPORTANT]
> **What this vector difference is NOT:**
> - It is **NOT** a physical surface displacement of lunar terrain.
> - It is **NOT** a translation between frame origins.
> - It is **NOT** a geolocation or measurement error on the lunar surface.
> - It must **NOT** be used to quantify Center of Mass (CoM) to Center of Figure (CoF) offset.
>
> It represents the numerical error that would occur if an algorithm mistakenly treated coordinates generated in `MOON_PA` as if they were in `MOON_ME` without applying the rotation matrix.

### 5.3 Reproducible Empirical Test Benchmark

A reproducible test was executed using `spiceypy` (CSPICE N0067) loading `moon_080317.tf` and `moon_pa_de421_1900-2050.bpc` at epoch $\text{ET} = 0.0\text{ s}$ ($\text{J2000} = \text{2000-01-01T12:00:00.000 TDB}$):

* **Matrix Transformation (`pxform('MOON_ME', 'MOON_PA', 0.0)`):**
  $$\mathbf{R}_{\text{ME}\to\text{PA}} = \begin{bmatrix} 0.999999873 & 0.000329286 & -0.000380869 \\ -0.000329285 & 0.999999946 & 0.000001580 \\ 0.000380870 & -0.000001454 & 0.999999927 \end{bmatrix}$$

#### Coordinate-Component Differences on Test Vectors ($R = 1,737,400.0\text{ m}$):
1. **Lunar South Pole ($\phi = -90.0^\circ, \lambda = 0.0^\circ$):**
   - $\vec{r}_{\text{ME}} = [0.000, 0.000, -1,737,400.000]\text{ m}$
   - $\vec{r}_{\text{PA}} = [+661.722, -2.745, -1,737,399.874]\text{ m}$
   - **Coordinate-Component Difference ($\|\vec{d}\|$):** **$661.73\text{ meters}$**
   - **Angular Axis Rotation:** **$78.56\text{ arcseconds}$**
2. **Shackleton Crater Rim ($\phi = -89.9^\circ, \lambda = 0.0^\circ$):**
   - $\vec{r}_{\text{ME}} = [+3,032.334, 0.000, -1,737,397.354]\text{ m}$
   - $\vec{r}_{\text{PA}} = [+3,694.054, -3.743, -1,737,396.072]\text{ m}$
   - **Coordinate-Component Difference ($\|\vec{d}\|$):** **$661.73\text{ meters}$**
   - **Angular Axis Rotation:** **$78.56\text{ arcseconds}$**
3. **Lunar Equator at Prime Meridian ($\phi = 0.0^\circ, \lambda = 0.0^\circ$):**
   - $\vec{r}_{\text{ME}} = [+1,737,400.000, 0.000, 0.000]\text{ m}$
   - $\vec{r}_{\text{PA}} = [+1,737,399.780, -572.100, +661.723]\text{ m}$
   - **Coordinate-Component Difference ($\|\vec{d}\|$):** **$874.74\text{ meters}$**
   - **Angular Axis Rotation:** **$103.85\text{ arcseconds}$**

### 5.4 Common-Frame Comparison Test for Physical Position Agreement

If comparing positions across different coordinate frames or datasets, a rotation matrix alone is insufficient if the frames possess distinct origins.

The rigorous physical position agreement test requires transforming both coordinates into a **single, common inertial or body-fixed reference frame** $C$ (such as ICRF/J2000 or `MOON_ME`), including origin translations:
$$\vec{r}_{1}^C(t) = \mathbf{R}_{A\to C}(t) \cdot \vec{r}_{1}^A + \vec{T}_{A\to C}(t)$$
$$\vec{r}_{2}^C(t) = \mathbf{R}_{B\to C}(t) \cdot \vec{r}_{2}^B + \vec{T}_{B\to C}(t)$$
$$\Delta \vec{p}_{\text{physical}}(t) = \vec{r}_{1}^C(t) - \vec{r}_{2}^C(t)$$

Physical coincidence is established if and only if $\|\Delta \vec{p}_{\text{physical}}(t)\| < \epsilon_{\text{tolerance}}$.
