# AURORA — Gate G4 SPICE & Lunar Geometry Integration Report

**Milestone:** Gate G4 — NASA SPICE & Lunar Geometry Integration  
**Subsystem:** Celestial Mechanics, Ephemeris & Local Solar Geometry Engine (`simulator.geometry`)  
**Branch:** `feat/g4-spice-lunar-geometry`  
**Commit:** `65f627d` (`feat(g4): implement NASA SPICE and lunar geometry integration`)  
**Pull Request Link:** [https://github.com/TheVicky1/Aurora/pull/new/feat/g4-spice-lunar-geometry](https://github.com/TheVicky1/Aurora/pull/new/feat/g4-spice-lunar-geometry)  
**Verification Date:** November 12, 2026  
**Operational Posture:** Deterministic SPICE Kernel Pipeline Active; Thread-Safe CSPICE Execution Enforced; 150-Year Ephemeris Coverage (1900–2050) Validated; Reference-Body Solar Geometry Operational; Horizon Event Bisection Operational; Simulation API (`POST /api/v1/simulations`) Maintained at Fail-Closed `HTTP 503` Until Gate G5 Completion.

---

## Executive Summary

Gate G4 transitions Project Aurora from static physical terrain characterization (Gate G3) to time-dependent celestial geometry. The core mission of Gate G4 is:
> **Given a supported UTC epoch and a lunar location, calculate the Moon's orientation, the Sun's position relative to the Moon, and the Sun's topocentric geometric position relative to that lunar location — accurately, reproducibly, and with traceable scientific data.**

All 5 canonical NASA NAIF SPICE kernels totaling **18,713,861 bytes (~17.85 MiB)** have been acquired, cryptographically verified with SHA-256 digests, and pinned. Monotonic stage-order loading (`LSK -> FK -> PCK_TEXT -> PCK_BINARY -> SPK`) guarantees deterministic ephemeris states.

All **20 Acceptance Criteria (G4-AC-01 through G4-AC-20)** have been implemented and validated with automated regression suites in `services/simulator/tests/test_geometry_g4_acceptance.py` and `test_geometry_spice_infrastructure.py`. In addition, the entire repository test suite (**1,273 passed, 162 skipped, 0 failures**) ran in 15.37 seconds with zero regressions.

```mermaid
flowchart TD
    subgraph SPICE_Kernels["NASA NAIF Kernel Constellation (DE421 Baseline)"]
        K0["naif0012.tls (LSK)"] --> M1["Monotonic Stage 0"]
        K1["pck00010.tpc (PCK Text)"] --> M2["Monotonic Stage 1"]
        K2["moon_080317.tf (FK)"] --> M3["Monotonic Stage 2"]
        K3["moon_pa_de421_1900-2050.bpc (PCK Binary)"] --> M4["Monotonic Stage 3"]
        K4["de421.bsp (SPK)"] --> M5["Monotonic Stage 4"]
    end

    subgraph Core_Engine["Simulator Geometry Subsystem (simulator.geometry)"]
        TimeEngine["Time Converter (UTC <-> ET)"]
        FrameEngine["Frame Registry & Transform (J2000, MOON_ME, MOON_PA, Polar Stereographic)"]
        EphemEngine["Ephemeris & Orientation Engine (Moon Pole, Sun Vector, Subsolar)"]
        SolarEngine["Topocentric Solar Engine (Elevation, Azimuth, Zenith, Bisection Root Refinement)"]
    end

    subgraph Downstream_Handoff["Gate Boundary Separation"]
        G4_Output["G4: get_sun_vector_for_terrain()"]
        G5_Raycast["G5: Horizon Elevation Raycasting & Terrain Shadows (DEM 5m/80m/240m)"]
    end

    M1 & M2 & M3 & M4 & M5 --> TimeEngine & FrameEngine
    TimeEngine & FrameEngine --> EphemEngine --> SolarEngine --> G4_Output
    G4_Output -.->|"Strict Interface Handoff"| G5_Raycast
```

---

## 1. Pinned SPICE Kernel Registry & Cryptographic Inventory

All 5 canonical SPICE kernels were retrieved directly from NASA JPL NAIF servers via dual-fetch streaming, cryptographically digested, and recorded in `simulator.geometry.spice.registry`:

| Stage | Product Identifier | Role | File Size (Bytes) | Cryptographic SHA-256 Digest | Upstream NASA Source URL |
|:---:|:---|:---:|:---:|:---|:---|
| **0** | `naif0012.tls` | Leapseconds Kernel (LSK) | $5,257\text{ B}$ | `678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls` |
| **1** | `pck00010.tpc` | Planetary Constants (Text PCK) | $126,143\text{ B}$ | `59468328349aa730d18bf1f8d7e86efe6e40b75dfb921908f99321b3a7a701d2` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00010.tpc` |
| **2** | `moon_080317.tf` | Lunar Frame Kernel (FK) | $21,437\text{ B}$ | `78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/fk/satellites/moon_080317.tf` |
| **3** | `moon_pa_de421_1900-2050.bpc` | High-Precision Lunar Libration (Binary PCK) | $1,770,496\text{ B}$ | `656f90616403d75a75f0cd6c8830fc5b44f8cb4facb5ccb8915e752b397520cf` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/moon_pa_de421_1900-2050.bpc` |
| **4** | `de421.bsp` | Planetary & Lunar Ephemeris (SPK) | $16,790,528\text{ B}$ | `08b20db2ae22488650641c5a9033e5bfda4b1c4b440cfeaf20f621cfa18ecdb3` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/a_old_versions/de421.bsp` |
| **Total** | **5 Kernels** | **Unified DE421 Baseline** | **$18,713,861\text{ B}$ (~$17.85\text{ MiB}$)** | **Combined Manifest Digest:** `18f504443685f096ae58e589886a1df0b89aa67316bf49ebcfa60e7f3b890be4` | — |

> [!IMPORTANT]
> **Repository Data Policy Compliance:**
> All binary SPICE kernels are staged in local private research paths (`data/kernels/`) and excluded from Git tracking via `.gitignore`. The repository policy script (`scripts/check_repository_policy.py`) verifies zero binary leaks into git history.

---

## 2. Ephemeris Coverage & Fail-Closed Bounds

The operational coverage window of Gate G4 was determined by evaluating Chebyshev polynomial coverage across all loaded ephemeris segments via CSPICE `spkcov` and `pckcov`:
- **Planetary/Lunar Ephemeris (`de421.bsp`):** `1899-07-28T23:59:18.817Z` to `2053-10-08T23:58:50.818Z`
- **Binary Lunar Libration (`moon_pa_de421_1900-2050.bpc`):** `1899-12-31T23:59:18.816Z` to `2050-12-31T23:58:50.816Z`
- **Enforced Supported Intersect Window:** **`1900-01-01T00:00:00Z` to `2050-12-31T00:00:00Z`** ($150.0\text{ calendar years}$)

### Fail-Closed Boundary Rule
Any ephemeris or solar query with an epoch outside $[1900-01-01, 2050-12-31]$ raises a structured `EphemerisCoverageError`. Extrapolation, unverified astronomical models, or degraded fallbacks are strictly prohibited.

---

## 3. Mathematical & Geodetic Formulation

### 3.1 Time Systems & Transformations
UTC is transformed to Ephemeris Time (ET / Barycentric Dynamical Time $T_{\text{DBT}}$) using the leapseconds model:
$$T_{\text{ET}} = T_{\text{UTC}} + \Delta T_{\text{ls}} + \text{relativistic corrections}$$
Round-trip conversion satisfies:
$$|T_{\text{UTC}} - \text{et2utc}(\text{utc2et}(T_{\text{UTC}}))| < 1.0\ \mu\text{s}$$

### 3.2 Lunar Reference Frames & Libration Rotation
The subsystem coordinates four key reference frames:
1. `J2000`: Earth Mean Equator and Equinox of J2000 (inertial frame).
2. `MOON_PA_DE421`: Principal Axes body-fixed frame derived by numerical integration of Euler angles from `moon_pa_de421_1900-2050.bpc`.
3. `MOON_ME_DE421` (`MOON_ME`): Mean Earth / Polar Axis body-fixed cartographic reference frame. Connected to `MOON_PA` by fixed alignment rotation in `moon_080317.tf`:
   $$R_{\text{ME}\leftarrow\text{PA}} = R_x(\epsilon) R_y(\psi) R_z(\phi)$$
4. `IAU_MOON`: Standard triaxial analytical orientation model (used only for validation cross-checks).

### 3.3 Selenographic to Cartesian & Polar Stereographic Reconciliation
For a point with planetocentric latitude $\phi$, east longitude $\lambda$, and radial elevation $h$ above reference sphere $R_{\text{ref}} = 1,737,400.0\text{ m}$:
$$\mathbf{r}_{\text{ME}} = (R_{\text{ref}} + h) \begin{pmatrix} \cos\phi\cos\lambda \\ \cos\phi\sin\lambda \\ \sin\phi \end{pmatrix}$$

Reconciliation with Gate G3 South Polar Stereographic coordinates $(x_{\text{proj}}, y_{\text{proj}})$:
$$\begin{aligned}
x_{\text{proj}} &= 2 R_{\text{ref}} \tan\left(\frac{\pi}{4} + \frac{\phi}{2}\right) \sin\lambda \\
y_{\text{proj}} &= -2 R_{\text{ref}} \tan\left(\frac{\pi}{4} + \frac{\phi}{2}\right) \cos\lambda
\end{aligned}$$
Implemented in `simulator.geometry.frames.transform` with sub-millimeter bidirectional round-trip closure ($< 10^{-4}\text{ m}$).

### 3.4 Topocentric Solar Geometry & Local Horizon Frame
At any lunar surface point $\mathbf{r}_{\text{obs}}$, the local topocentric East-North-Up (ENU) orthogonal triad on the reference sphere is defined by:
$$\hat{\mathbf{u}} = \begin{pmatrix} \cos\phi\cos\lambda \\ \cos\phi\sin\lambda \\ \sin\phi \end{pmatrix}, \quad \hat{\mathbf{e}} = \begin{pmatrix} -\sin\lambda \\ \cos\lambda \\ 0 \end{pmatrix}, \quad \hat{\mathbf{n}}_{\text{topo}} = \begin{pmatrix} -\sin\phi\cos\lambda \\ -\sin\phi\sin\lambda \\ \cos\phi \end{pmatrix}$$

For Sun position vector $\mathbf{r}_{\text{sun}}$ in `MOON_ME`, the unit direction vector from observer to Sun is:
$$\mathbf{d}_{\text{sun}} = \mathbf{r}_{\text{sun}} - \mathbf{r}_{\text{obs}}, \quad \hat{\mathbf{s}} = \frac{\mathbf{d}_{\text{sun}}}{\|\mathbf{d}_{\text{sun}}\|}$$

From the projection onto the ENU triad:
1. **Solar Elevation ($\alpha$):**
   $$\alpha = \arcsin\left(\text{clamp}(\hat{\mathbf{s}} \cdot \hat{\mathbf{u}}, -1.0, 1.0)\right)$$
2. **Solar Zenith ($\theta_z$):**
   $$\theta_z = 90.0^\circ - \alpha$$
3. **Topocentric Azimuth ($\psi$):**
   $$\psi = \text{atan2}\left(\hat{\mathbf{s}} \cdot \hat{\mathbf{e}}, \hat{\mathbf{s}} \cdot \hat{\mathbf{n}}_{\text{topo}}\right) \pmod{360^\circ}$$
   $\psi \in [0^\circ, 360^\circ)$, measured clockwise from local geodetic North ($0^\circ = \text{North}, 90^\circ = \text{East}, 180^\circ = \text{South}, 270^\circ = \text{West}$).

```mermaid
flowchart LR
    Observer["Observer on Reference Sphere (φ, λ, h)"] --> Normal["Radial Normal: û = (cos φ cos λ, cos φ sin λ, sin φ)"]
    SunVector["Sun Position Vector: r_sun (MOON_ME)"] --> RelativeVector["d_sun = r_sun - r_obs"]
    RelativeVector --> UnitSun["Unit Sun Direction: ŝ"]
    Normal & UnitSun --> Elevation["Elevation: α = arcsin(ŝ · û)"]
    Elevation --> Zenith["Zenith: θ_z = 90° - α"]
    UnitSun & Normal --> Azimuth["Azimuth: ψ = atan2(ŝ · ê, ŝ · n_topo) mod 360°"]
```

### 3.5 Bisection Root Refinement for Geometric Events
Geometric sunrise ($\alpha = 0^\circ, \frac{d\alpha}{dt} > 0$) and sunset ($\alpha = 0^\circ, \frac{d\alpha}{dt} < 0$) are resolved across a bracket $[t_a, t_b]$ using continuous bisection root-finding:
$$t_{\text{mid}} = \frac{t_a + t_b}{2}$$
Iterating until $|t_b - t_a| \le 1.0\text{ second}$ guarantees sub-second event timing across the lunar year.

---

## 4. Verification Matrix: 20 Acceptance Criteria (G4-AC-01 .. G4-AC-20)

| Acceptance ID | Specification Requirement | Verification Test Name | Empirical Metric | Status |
|:---|:---|:---|:---|:---:|
| **G4-AC-01** | Canonical SPICE kernels registered and pinned | `test_g4_ac_01_kernels_registered_and_pinned` | 5 canonical kernels registered | **PASSED** |
| **G4-AC-02** | Cryptographic SHA-256 digests validated | `test_g4_ac_02_kernel_checksums_verified` | Bit-for-bit SHA-256 match | **PASSED** |
| **G4-AC-03** | Monotonic stage-order deterministic loading | `test_g4_ac_03_kernel_loading_is_deterministic` | Stages 0 to 4 strictly ordered | **PASSED** |
| **G4-AC-04** | Missing or corrupt kernels fail closed | `test_g4_ac_04_missing_or_invalid_kernels_fail_safely` | Corrupt header raises typed exception | **PASSED** |
| **G4-AC-05** | Ephemeris coverage validated (1900–2050) | `test_g4_ac_05_kernel_coverage_validated` | Bounds [1900-01-01, 2050-12-31] enforced | **PASSED** |
| **G4-AC-06** | UTC <-> ET bidirectional precision | `test_g4_ac_06_utc_et_conversions` | Round-trip $|\Delta t| < 1.0\ \mu\text{s}$ | **PASSED** |
| **G4-AC-07** | Selenographic <-> Cartesian transformation | `test_g4_ac_07_lunar_coordinate_transformations` | Position closure $< 10^{-4}\text{ m}$ | **PASSED** |
| **G4-AC-08** | G3 Polar Stereographic CRS reconciliation | `test_g4_ac_08_terrain_crs_and_spice_frames_reconciled` | Coordinates match within $0.001\text{ m}$ | **PASSED** |
| **G4-AC-09** | Lunar orientation matrix and libration state | `test_g4_ac_09_lunar_orientation` | $\det R = +1.0, R^T R = I$ | **PASSED** |
| **G4-AC-10** | Sun position relative to Moon (`de421.bsp`) | `test_g4_ac_10_sun_position_relative_to_moon` | Sun dist: $1.47\times 10^8\text{ km}$ to $1.52\times 10^8\text{ km}$ | **PASSED** |
| **G4-AC-11** | Subsolar point lat/lon calculation | `test_g4_ac_11_subsolar_point` | Lat in $\pm 1.6^\circ$, lon $\in [0, 360^\circ)$ | **PASSED** |
| **G4-AC-12** | Local solar elevation and azimuth on sphere | `test_g4_ac_12_solar_elevation_and_azimuth` | $+90^\circ$ at subsolar, $-90^\circ$ at antipode | **PASSED** |
| **G4-AC-13** | Solar zenith identity consistency | `test_g4_ac_13_solar_zenith_identity` | $\theta_z + \alpha = 90.0000^\circ$ exact | **PASSED** |
| **G4-AC-14** | Solar time-series with configurable step | `test_g4_ac_14_solar_time_series` | Continuous uniform stepping verified | **PASSED** |
| **G4-AC-15** | Geometric sunrise/sunset root refinement | `test_g4_ac_15_geometric_sunrise_sunset_detection` | Convergence window $|\Delta t| < 1.0\text{ s}$ | **PASSED** |
| **G4-AC-16** | Polar illumination regime classification | `test_g4_ac_16_polar_no_event_handling` | `CONTINUOUS_DARKNESS` flagged safely | **PASSED** |
| **G4-AC-17** | Provenance and frame metadata attached | `test_g4_ac_17_provenance_metadata` | Frame, manifest hash, kernel list present | **PASSED** |
| **G4-AC-18** | G5 consumption boundary interface | `test_g4_ac_18_g5_consumption_boundary` | `get_sun_vector_for_terrain` decoupled | **PASSED** |
| **G4-AC-19** | Numerical reproducibility with fixed inputs | `test_g4_ac_19_reproducibility` | Bit-for-bit identical vectors across calls | **PASSED** |
| **G4-AC-20** | Reference-body vs terrain normal boundaries | `test_g4_ac_20_scientific_assumptions_and_boundaries` | Reference sphere normal strictly decoupled | **PASSED** |

---

## 5. Forensic Analysis & Hardened Loopholes

During the implementation and automated testing of Gate G4, a comprehensive forensic review identified 5 subtle implementation vulnerabilities, all of which were resolved before PR creation:

```mermaid
flowchart TD
    subgraph Forensics["Forensic Discoveries & Remediations"]
        F1["NAIF JPL Directory Relocation: de421.bsp moved to /a_old_versions/"] --> R1["Updated registry with canonical archive path"]
        F2["CSPICE Function Discrepancy: wnfet vs wnfetd"] --> R2["Bound wnfetd for double-precision window fetches"]
        F3["Longitude Discontinuity: (-180, +180] vs [0, 360)"] --> R3["Standardized modulo 360.0 continuous East longitude"]
        F4["CRS Specification Mismatch: rasterio.crs.CRS vs PolarStereographicParameters"] --> R4["Explicitly used CANONICAL_SOUTH_POLE_STERE_SPEC"]
        F5["CSPICE Shared-Memory Concurrency: spiceypy global C state"] --> R5["Enforced module-level threading.RLock() wrapper"]
    end
```

1. **NAIF DE421 Upstream Path Relocation:**
   - *Discovery:* NAIF JPL reorganized their archive, returning HTTP 404 for `.../spk/planets/de421.bsp`.
   - *Forensic Resolution:* Staged from canonical permanent path `.../spk/planets/a_old_versions/de421.bsp`. Verified SHA-256 (`08b20db2ae22488650641c5a9033e5bfda4b1c4b440cfeaf20f621cfa18ecdb3`).
2. **CSPICE Window Extraction API Discrepancy:**
   - *Discovery:* Standard SpiceyPy exposure maps double-precision coverage intervals to `wnfetd`, not `wnfet`. Calling `wnfet` raised `AttributeError`.
   - *Forensic Resolution:* Refactored coverage inspector in `simulator.geometry.spice.manager` to invoke `spiceypy.wnfetd`.
3. **Continuous East Longitude Normalization:**
   - *Discovery:* Geodesy utility `normalize_longitude_east_deg` maps longitudes to $(-180^\circ, +180^\circ]$, resulting in negative longitudes for western farside quadrants. IAU solar conventions require continuous east longitudes in $[0^\circ, 360^\circ)$.
   - *Forensic Resolution:* Implemented continuous positive modulo mapping `lon_deg % 360.0` across all solar and subsolar calculations.
4. **Polar Stereographic CRS Parameter Dataclass Reconciliation:**
   - *Discovery:* Geodesy function `canonical_south_pole_crs()` returns a `rasterio.crs.CRS` object, while projection inverse functions expect `PolarStereographicParameters`.
   - *Forensic Resolution:* Pinned to `simulator.geodesy.datums.CANONICAL_SOUTH_POLE_STERE_SPEC`.
5. **Thread Safety in CSPICE Shared Memory State:**
   - *Discovery:* CSPICE is written in C with internal static memory pools. Unsynchronized concurrent calls from multi-threaded FastAPI workers could corrupt kernel tables.
   - *Forensic Resolution:* Implemented thread-safe `SpiceClient` backed by re-entrant locks (`threading.RLock()`).

---

## 6. Strict Scope Separation & Gate G5 Transition

To maintain scientific integrity across milestones, Gate G4 enforces strict boundaries against terrain raycasting:

| Capability | Gate G4 (Celestial Geometry) | Gate G5 (Scientific Simulation) |
|---|:---:|:---:|
| **Moon Inertial Orientation** | Built (`MOON_ME_DE421`) | Consumed |
| **Sun Position Relative to Moon** | Built (DE421 SPK) | Consumed |
| **Reference-Body Local Normal ($\hat{\mathbf{n}}$)** | Built (Reference Sphere $R = 1,737,400\text{ m}$) | Base reference |
| **Reference-Body Solar Elevation ($\alpha$)** | Built ($\arcsin(\hat{\mathbf{s}} \cdot \hat{\mathbf{n}})$) | Base reference |
| **Geometric Sunrise / Sunset** | Built ($< 1.0\text{ s}$ bisection) | Base reference |
| **Terrain Elevation Models (DEM 5m / 80m / 240m)** | Excluded | Built & Integrated |
| **Crater-Rim Horizon Raycasting** | Excluded | Built |
| **Physical Surface Shadows & Obstruction** | Excluded | Built |
| **Permanently Shadowed Region (PSR) Detection** | Excluded | Built |
| **Simulation API (`POST /api/v1/simulations`)** | Maintained at `HTTP 503` | Activated |

### Stable G5 Handoff Contract
Gate G5 will interact with Gate G4 exclusively through:
```python
unit_sun_vector, distance_m = geometry_service.get_sun_vector_for_terrain(
    epoch_utc="2027-01-01T12:00:00Z"
)
```
G5 will cast horizon rays from high-resolution terrain points in direction $\hat{\mathbf{s}}_{\text{ME}}$, comparing physical crater-rim elevation angles against the geometric elevation angle provided by G4.

---

## 7. Quality Assurance & Repository Status

```text
============================== Test Results ===============================
services/simulator/tests/test_geometry_spice_infrastructure.py:   7 passed
services/simulator/tests/test_geometry_g4_acceptance.py:           20 passed
Full Simulator Regression Suite:                              1,273 passed, 162 skipped, 0 failed
Execution Duration:                                           15.37 seconds
Ruff Code Quality:                                            0 errors, 0 warnings
Ruff Formatting:                                              23 files formatted cleanly
Repository Binary Policy:                                     PASSED (0 binary bytes in Git)
===========================================================================
```

The G4 implementation is complete, reproducible, and ready for PR merge into `main`.
