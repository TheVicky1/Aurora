# Aurora G4 — SPICE & Lunar Geometry Integration Report

**Milestone:** Gate G4 Implementation & Verification  
**Subsystem:** Celestial Mechanics, Ephemeris & Local Solar Geometry Engine (`simulator.geometry`)  
**Target Branch:** `feat/g4-spice-lunar-geometry`  
**Review Status:** Verified & Ready for Acceptance  

---

## 1. Executive Summary & Objective

Gate G4 transitions Aurora from static physical terrain modeling (Gate G3) to time-dependent celestial geometry. The central objective of Gate G4 is:
> **Given a supported UTC time and a lunar location, calculate the Moon's orientation, the Sun's position relative to the Moon, and the Sun's geometric position relative to that lunar location — accurately, reproducibly, and with traceable scientific data.**

### Strict Phase Separation: G4 Geometry vs G5 Simulation

| Milestone | Responsibility | Central Question Answered |
|---|---|---|
| **Gate G3** | Empirical terrain foundation | *What does the lunar surface look like?* (5 m, 80 m, 240 m DEMs) |
| **Gate G4** | SPICE and lunar geometry | *Where is the Sun, and what is its geometric position relative to a lunar location at a given time?* |
| **Gate G5** | Scientific simulation | *Does the terrain block sunlight? Where are the physical shadows?* |
| **Gate G6** | Landing-site assessment | *How suitable is a location for a specific mission profile?* |
| **Gate G7** | Mission intelligence UI | *How do we visualize and explore these multi-dimensional results?* |

> [!IMPORTANT]
> **Geometric Elevation vs Terrain Illumination:**
> A positive solar elevation ($\alpha > 0^\circ$) in G4 certifies that the Sun is geometrically above the **reference-body horizon** at that location. It does **not** prove that sunlight reaches the physical terrain surface. Elevated crater rims, massifs, or local slopes may occlude the Sun. Terrain occlusion and shadow raycasting are deferred strictly to Gate G5.

---

## 2. Architecture of the Geometry Subsystem (`simulator.geometry`)

The G4 geometry engine is implemented in `services/simulator/src/simulator/geometry/` with strict separation of concerns:

```text
services/simulator/src/simulator/geometry/
├── contracts.py                 # Core Pydantic models, error hierarchy, enums
├── service.py                   # High-level unified LunarGeometryService (G5 handoff)
├── spice/                       # G4.1: SPICE infrastructure
│   ├── manifest.py              # Cryptographically pinned manifest models & hash
│   ├── registry.py              # Canonical kernel registry (DE421 baseline)
│   ├── validator.py             # SHA-256 integrity, size, magic header checks
│   ├── client.py                # Thread-safe CSPICE/SpiceyPy wrapper with global lock
│   └── manager.py               # Monotonic stage loader (0..4) & coverage inspector
├── time/                        # G4.2: Time conversions
│   └── converter.py             # High-precision UTC <-> ET transformations
├── frames/                      # G4.2: Frames & coordinate transformations
│   ├── registry.py              # J2000, MOON_ME, MOON_PA, IAU_MOON definitions
│   └── transform.py             # Selenographic <-> Cartesian <-> Polar Stereographic
├── ephemeris/                   # G4.3: Lunar orientation & solar ephemeris
│   ├── orientation.py           # 3x3 rotation matrices, libration pole vectors
│   └── sun.py                   # Moon-Sun position vector, distance, subsolar point
└── solar/                       # G4.4 & G4.5: Local solar geometry & events
    ├── position.py              # Reference-body normal, elevation, azimuth, zenith
    ├── time_series.py           # Uniform temporal sampling & polar regime classification
    └── events.py                # Bisection zero-crossing root refinement (< 1s)
```

---

## 3. Pinned SPICE Kernel Constellation (DE421 Baseline)

All 5 SPICE kernels were acquired from NASA NAIF JPL, cryptographically validated, and pinned:

| Stage | Kernel Name | Role | File Size | Cryptographic SHA-256 Hash | Source URL |
|---|---|---|---|---|---|
| **0** | `naif0012.tls` | **LSK** | $5,257\text{ B}$ | `678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls` |
| **1** | `pck00010.tpc` | **PCK (text)** | $126,143\text{ B}$ | `59468328349aa730d18bf1f8d7e86efe6e40b75dfb921908f99321b3a7a701d2` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00010.tpc` |
| **2** | `moon_080317.tf` | **FK** | $21,437\text{ B}$ | `78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/fk/satellites/moon_080317.tf` |
| **3** | `moon_pa_de421_1900-2050.bpc` | **PCK (binary)** | $1,770,496\text{ B}$ | `656f90616403d75a75f0cd6c8830fc5b44f8cb4facb5ccb8915e752b397520cf` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/moon_pa_de421_1900-2050.bpc` |
| **4** | `de421.bsp` | **SPK** | $16,790,528\text{ B}$ | `08b20db2ae22488650641c5a9033e5bfda4b1c4b440cfeaf20f621cfa18ecdb3` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/a_old_versions/de421.bsp` |
| **Total** | **5 Kernels** | — | **$18,713,861\text{ B}$** ($17.85\text{ MiB}$) | Manifest SHA-256: `18f504443685f096ae58e589886a1df0b89aa67316bf49ebcfa60e7f3b890be4` | — |

### Scientific Pairing & Ephemeris Consistency
- `de421.bsp` provides planetary ephemeris for Earth, Moon (301), and Sun (10).
- `moon_pa_de421_1900-2050.bpc` provides numerically integrated lunar physical librations specifically fitted to the DE421 ephemeris.
- `moon_080317.tf` defines the fixed Euler rotation mapping `MOON_PA_DE421` (Principal Axes) to `MOON_ME_DE421` (Mean Earth / Polar Axis), which serves as the cartographic reference frame for all LOLA and LROC terrain products.

---

## 4. Ephemeris Coverage Bounds & Fail-Closed Policy

SPICE kernel coverage was inspected across Chebyshev polynomial expansion intervals:
- **SPK Moon (`de421.bsp`):** `1899-07-28T23:59:18.817Z` to `2053-10-08T23:58:50.818Z`
- **Binary PCK (`moon_pa_de421_1900-2050.bpc`):** `1899-12-31T23:59:18.816Z` to `2050-12-31T23:58:50.816Z`
- **Intersection Coverage Window:** **`1900-01-01T00:00:00Z` to `2050-12-31T00:00:00Z`**

### Fail-Closed Boundary Rule
Any calculation requested for an epoch outside this 150-year interval raises `EphemerisCoverageError` immediately. Synthetic fallback, unvalidated extrapolation, or approximate Sun positioning is strictly prohibited.

---

## 5. Geodetic & Coordinate Frame Reconciliation

### Reference Surface & Datum
- Reference Body: Moon (NAIF ID 301) modeled as a sphere with $R_{\text{ref}} = 1,737,400.0\text{ m}$.
- Elevation Datum: Radial height $h = R - R_{\text{ref}}$ above the reference sphere.

### Reconciliation with G3 Polar Stereographic Terrain CRS
1. **Planar to Cartesian Transformation:**
   Projected coordinates $(x_{\text{proj}}, y_{\text{proj}})$ in IAU Moon South Polar Stereographic ($k_0 = 1.0, \lambda_0 = 0^\circ, \phi_0 = -90^\circ$) are inverse-projected to planetocentric latitude $\phi$ and longitude $\lambda$ via analytical ellipsoidal/spherical equations.
2. **Cartesian Mapping in `MOON_ME`:**
   $$\vec{r} = (R_{\text{ref}} + h) \begin{bmatrix} \cos(\phi)\cos(\lambda) \\ \cos(\phi)\sin(\lambda) \\ \sin(\phi) \end{bmatrix}$$
3. **Round-Trip Precision:** Evaluated across the Site 01 Connecting Ridge control points; numerical round-trip precision is sub-millimeter ($< 10^{-4}\text{ m}$).

---

## 6. Local Solar Geometry & Horizon Formulation

For an observer at latitude $\phi$, longitude $\lambda$, and elevation $h$:

1. **Local Reference-Body Normal:**
   $$\hat{n} = \begin{bmatrix} \cos(\phi)\cos(\lambda) \\ \cos(\phi)\sin(\lambda) \\ \sin(\phi) \end{bmatrix}$$
2. **Sun Position & Direction:**
   Sun position $\vec{r}_{\text{sun}}$ is retrieved in `MOON_ME` using `spkpos("SUN", et, "MOON_ME", "LT+S", "MOON")`.
   Relative vector from observer to Sun:
   $$\vec{r}_{\text{rel}} = \vec{r}_{\text{sun}} - (R_{\text{ref}} + h)\hat{n}, \quad \hat{s} = \frac{\vec{r}_{\text{rel}}}{\|\vec{r}_{\text{rel}}\|}$$
3. **Solar Elevation ($\alpha$):**
   $$\alpha = \arcsin\left(\text{clamp}(\hat{s} \cdot \hat{n}, -1.0, 1.0)\right)$$
4. **Solar Zenith ($\theta_z$):**
   $$\theta_z = 90.0^\circ - \alpha$$
5. **Topocentric Azimuth ($\phi_{\text{az}}$):**
   Construct orthonormal East ($\hat{e}$) and North ($\hat{n}_{\text{topo}}$) unit vectors.
   $$\phi_{\text{az}} = \text{atan2}(\hat{s} \cdot \hat{e}, \hat{s} \cdot \hat{n}_{\text{topo}}) \pmod{360^\circ}$$
   Clockwise angle from North ($0^\circ$ = North, $90^\circ$ = East, $180^\circ$ = South, $270^\circ$ = West).

---

## 7. Geometric Solar Events & Root Refinement

Geometric sunrise and sunset occur when solar elevation crosses zero relative to the reference-body horizon:
- **Sunrise:** $\alpha$ crosses from negative to positive.
- **Sunset:** $\alpha$ crosses from positive to negative.

### Bisection Root Refinement
1. Brackets are identified during a coarse temporal scan.
2. Robust bisection root refinement converges on the exact zero-crossing timestamp until $|t_{\text{high}} - t_{\text{low}}| \le 1.0\text{ second}$.
3. Achieved precision and iteration counts are recorded in `SolarEventResult`.

### Polar No-Event Handling
At lunar polar latitudes (such as Connecting Ridge at $-89.46^\circ$), the Sun can remain continuously above the horizon during southern summer (continuous daylight) or continuously below during southern winter (continuous darkness). In these cases:
- `event_detected = False`
- `event_type = NO_EVENT_DETECTED`
- Accurate `min_elevation_deg` and `max_elevation_deg` are reported.
- The location is **not** incorrectly flagged as an error or a permanently shadowed region (PSR).

---

## 8. Verification Matrix for the 20 Acceptance Criteria

Every criterion defined in the G4 specification is validated by `test_geometry_g4_acceptance.py`:

| ID | Acceptance Requirement | Test Reference | Empirical Verdict |
|---|---|---|---|
| **G4-AC-01** | Required SPICE kernels registered and pinned | `test_g4_ac_01_kernels_registered_and_pinned` | **PASSED** (5 kernels pinned) |
| **G4-AC-02** | Kernel checksums verified | `test_g4_ac_02_kernel_checksums_verified` | **PASSED** (SHA-256 verified) |
| **G4-AC-03** | Kernel loading is deterministic | `test_g4_ac_03_kernel_loading_is_deterministic` | **PASSED** (Monotonic stages 0..4) |
| **G4-AC-04** | Missing or invalid kernels fail safely | `test_g4_ac_04_missing_or_invalid_kernels_fail_safely` | **PASSED** (Structured fail-closed) |
| **G4-AC-05** | Kernel coverage is validated | `test_g4_ac_05_kernel_coverage_validated` | **PASSED** (1900 to 2050 window) |
| **G4-AC-06** | UTC and ET conversions work correctly | `test_g4_ac_06_utc_et_conversions` | **PASSED** (Sub-microsecond round-trip) |
| **G4-AC-07** | Lunar coordinate transformations correct | `test_g4_ac_07_lunar_coordinate_transformations` | **PASSED** (Sub-millimeter Cartesian) |
| **G4-AC-08** | Terrain CRS and SPICE frames reconciled | `test_g4_ac_08_terrain_crs_and_spice_frames_reconciled` | **PASSED** (Polar stereographic match) |
| **G4-AC-09** | Lunar orientation available at supported epochs | `test_g4_ac_09_lunar_orientation` | **PASSED** (Orthogonal $R$, $\det R = +1$) |
| **G4-AC-10** | Sun position relative to Moon available | `test_g4_ac_10_sun_position_relative_to_moon` | **PASSED** (Valid 1 AU distance & unit vector) |
| **G4-AC-11** | Subsolar point calculated correctly | `test_g4_ac_11_subsolar_point` | **PASSED** (Latitude within $\pm 1.6^\circ$) |
| **G4-AC-12** | Solar elevation and azimuth correct | `test_g4_ac_12_solar_elevation_and_azimuth` | **PASSED** ($+90^\circ$ at subsolar, $-90^\circ$ at antipode) |
| **G4-AC-13** | Solar zenith consistent with elevation | `test_g4_ac_13_solar_zenith_identity` | **PASSED** ($\theta_z + \alpha = 90.0^\circ$ exact) |
| **G4-AC-14** | Solar time-series with configurable intervals | `test_g4_ac_14_solar_time_series` | **PASSED** (Continuous uniform stepping) |
| **G4-AC-15** | Geometric sunrise/sunset detected correctly | `test_g4_ac_15_geometric_sunrise_sunset_detection` | **PASSED** (Bisection refined to $< 1.0\text{ s}$) |
| **G4-AC-16** | Polar no-event conditions handled correctly | `test_g4_ac_16_polar_no_event_handling` | **PASSED** (Continuous darkness identified) |
| **G4-AC-17** | Results contain provenance and frame metadata | `test_g4_ac_17_provenance_metadata` | **PASSED** (Complete provenance attached) |
| **G4-AC-18** | G5 consumes geometry without direct SPICE calls | `test_g4_ac_18_g5_consumption_boundary` | **PASSED** (`get_sun_vector_for_terrain`) |
| **G4-AC-19** | Results reproducible with same inputs/kernels | `test_g4_ac_19_reproducibility` | **PASSED** (Bit-for-bit identical outputs) |
| **G4-AC-20** | Scientific assumptions/limitations documented | `test_g4_ac_20_scientific_assumptions_and_boundaries` | **PASSED** (Reference-body normal verified) |

---

## 9. Quality Assurance Summary

- **Total Test Suite:** **1,273 passed, 162 skipped, 0 failed** (`uv run --directory services/simulator pytest -ra`)
- **Linting:** `ruff check src tests` passed with 0 errors.
- **Formatting:** `ruff format --check src tests` clean across 121 files.
- **Data Policy:** `scripts/check_repository_policy.py` passed (zero binary payloads tracked in Git).

