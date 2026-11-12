# AURORA — Gate G4 SPICE & Lunar Geometry Integration Report

**Milestone:** Gate G4 — NASA SPICE & Lunar Geometry Integration  
**Subsystem:** Celestial Mechanics, Ephemeris & Local Solar Geometry Engine (`simulator.geometry`)  
**Branch:** `feat/g4-spice-lunar-geometry`  
**Pull Request Link:** [https://github.com/TheVicky1/Aurora/pull/52](https://github.com/TheVicky1/Aurora/pull/52)  
**Verification Date:** November 12, 2026  
**Operational Posture:** Deterministic SPICE Kernel Pipeline Active; Process-Wide `RLock` Thread Safety Enforced with Rollback; Gapless 150-Year Ephemeris Coverage (1900–2050) Validated (Moon 301, Sun 10, PCK 31006); Pure Geometric Reference Horizon Geometry (`abcorr="NONE"`); Structured G5 Handoff Contract (`MOON_ME`); Full Simulator Test Suite Passing (1,275 passed, 162 skipped, 0 failures).

---

## Executive Summary

Gate G4 establishes Project Aurora's time-dependent celestial geometry foundation. Following thorough forensic review, all five critical and important findings have been remediated and verified:
1. **Geometric Solar Default (`abcorr="NONE"`):** All celestial ephemeris, subsolar, local solar angle, time-series, and sunrise/sunset event calculations now default to pure geometric positions (`abcorr="NONE"`), as required by the scientific definition of geometric solar elevation relative to the reference-body horizon.
2. **Structured G5 Handoff Contract (`SunTerrainVectorResult`):** The handoff interface returns Sun direction unit vectors in `MOON_ME` Cartesian space (for direct use in terrain DEM raycasting) alongside local topocentric ENU vectors, distance, elevation, azimuth, and provenance.
3. **Complete Process-Wide Thread Safety & Rollback:** Upgraded low-level locks to re-entrant `threading.RLock()`, placed kernel lifecycle operations under `_MANAGER_LOCK`, implemented automatic rollback to pristine uninitialized state upon loading failure, and verified concurrency with multi-threaded stress tests.
4. **DE421 vs DE440 Trade Study:** Formally documented why DE421 is retained for Gate G4/G5: LOLA and LROC high-resolution DEMs from Gate G3 are natively tied to the DE421 Mean Earth / Polar Axis realization, avoiding sub-meter to meter rotational datum biases while fully covering the 1900–2050 exploration epoch.
5. **Independent Scientific Reference Validation:** Enhanced test coverage with fractional-second round-trips ($0.0\ \mu\text{s}$ error), historical leap-second verification (2016 leap second), Site 01 Connecting Ridge analytical projection checks, and precomputed SPICE benchmark comparisons.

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
        TimeEngine["Time Converter (UTC <-> ET, Sub-microsecond)"]
        FrameEngine["Frame Registry & Transform (J2000, MOON_ME, MOON_PA, Polar Stereographic)"]
        EphemEngine["Ephemeris & Orientation Engine (Moon Pole, Sun Vector, Subsolar; abcorr=NONE)"]
        SolarEngine["Topocentric Solar Engine (Elevation, Zenith, Undefined Azimuth at Zenith/Nadir)"]
        EventEngine["Solar Event Detector (Bisection Root Refinement, Full-Interval Min/Max Bounds)"]
    end

    subgraph Downstream_Handoff["G5 Simulation Handoff Interface"]
        G4_Output["SunTerrainVectorResult:
        • sun_direction_moon_me (Unit Vector in MOON_ME)
        • sun_direction_local_enu (Local ENU Unit Vector)
        • solar_elevation_deg & solar_azimuth_deg
        • azimuth_defined & sun_distance_km
        • provenance (abcorr=NONE)"]
        G5_Raycast["G5: Horizon Elevation Raycasting & Terrain Shadows (DEM 5m/80m/240m)"]
    end

    M1 & M2 & M3 & M4 & M5 --> TimeEngine & FrameEngine
    TimeEngine & FrameEngine --> EphemEngine --> SolarEngine --> EventEngine --> G4_Output
    G4_Output -.->|"Strict Decoupled Contract"| G5_Raycast
```

---

## 1. Pinned SPICE Kernel Registry & Cryptographic Inventory

All 5 canonical SPICE kernels were retrieved from NASA JPL NAIF servers, cryptographically digested, and recorded in `simulator.geometry.spice.registry`:

| Stage | Product Identifier | Role | File Size (Bytes) | Cryptographic SHA-256 Digest | Upstream NASA Source URL |
|:---:|:---|:---:|:---:|:---|:---|
| **0** | `naif0012.tls` | Leapseconds Kernel (LSK) | $5,257\text{ B}$ | `678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls` |
| **1** | `pck00010.tpc` | Planetary Constants (Text PCK) | $126,143\text{ B}$ | `59468328349aa730d18bf1f8d7e86efe6e40b75dfb921908f99321b3a7a701d2` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00010.tpc` |
| **2** | `moon_080317.tf` | Lunar Frame Kernel (FK) | $21,437\text{ B}$ | `78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/fk/satellites/moon_080317.tf` |
| **3** | `moon_pa_de421_1900-2050.bpc` | High-Precision Lunar Libration (Binary PCK) | $1,770,496\text{ B}$ | `656f90616403d75a75f0cd6c8830fc5b44f8cb4facb5ccb8915e752b397520cf` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/moon_pa_de421_1900-2050.bpc` |
| **4** | `de421.bsp` | Planetary & Lunar Ephemeris (SPK) | $16,790,528\text{ B}$ | `08b20db2ae22488650641c5a9033e5bfda4b1c4b440cfeaf20f621cfa18ecdb3` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/a_old_versions/de421.bsp` |
| **Total** | **5 Kernels** | **Unified DE421 Baseline** | **$18,713,861\text{ B}$ (~$17.85\text{ MiB}$)** | **Combined Manifest Digest:** `18f504443685f096ae58e589886a1df0b89aa67316bf49ebcfa60e7f3b890be4` | — |

---

## 2. Forensic Remediations & Technical Solutions

### Remediation 1: Pure Geometric Solar Position (`abcorr="NONE"`)
- **Problem:** Calculations defaulted to `abcorr="LT+S"`, calculating apparent positions with light-time and stellar aberration rather than true geometric horizon crossings.
- **Solution:** Standardized all default aberration corrections across `ephemeris/sun.py`, `solar/position.py`, `solar/time_series.py`, `solar/events.py`, and `service.py` to `abcorr="NONE"`. Apparent solar positions remain accessible as an explicit option (`abcorr="LT+S"`), and the active correction is preserved in all `ScientificProvenance` objects.

### Remediation 2: Structured G5 Handoff (`SunTerrainVectorResult` in `MOON_ME`)
- **Problem:** `get_sun_vector_for_terrain` previously returned a tuple containing a local ENU vector, which is incompatible with raycasting in lunar Cartesian coordinates.
- **Solution:** Introduced `SunTerrainVectorResult`, returning both `sun_direction_moon_me` (unit vector in `MOON_ME`) and `sun_direction_local_enu`, elevation, azimuth, `azimuth_defined`, epoch strings/floats, Sun distance, and provenance.

### Remediation 3: Lifecycle Thread Safety & Rollback Architecture
- **Problem:** Low-level `SpiceClient` used `Lock()` rather than `RLock()`, kernel manager state lacked lifecycle concurrency protection, and partial loading failures left kernels loaded.
- **Solution:**
  - Upgraded to `threading.RLock()` in `SpiceClient`.
  - Added module-level `_MANAGER_LOCK = RLock()` in `KernelManager`.
  - In `load_kernels()`: If any validation or `furnsh` step fails, `unload_kernels()` is invoked automatically in a `finally`/`except` block to roll back to a pristine uninitialized state.
  - Added multithreaded stress test with 8 worker threads querying concurrent geometry.

### Remediation 4: Documented DE421 vs DE440 Trade Study
- **Problem:** Choice of DE421 required documented justification against newer DE440.
- **Solution:** Authored `docs/engineering/DE421_VS_DE440_LUNAR_ORIENTATION_JUSTIFICATION.md`. Established that LOLA and LROC high-resolution DEMs in Gate G3 are defined in `MOON_ME_DE421`. Switching to DE440 would create a 1–5 meter rotational datum mismatch against the terrain. DE421's 1900–2050 window fully satisfies Artemis mission requirements.

### Remediation 5: Independent Scientific Acceptance Benchmarks
- **Problem:** Previous tests verified mathematical consistency rather than independent reference correctness.
- **Solution:**
  - **UTC/ET:** Added fractional-second round-trip test (`2027-01-01T12:00:00.123456Z`, $< 10^{-6}\text{ s}$ error) and 2016 historical leap-second verification (`2016-12-31T23:59:60.000Z`).
  - **CRS:** Tested Site 01 Connecting Ridge control point (`lat = -89.46`, `lon = -137.48`, `elev = 1850.0`) against independent analytical polar stereographic equations ($< 10^{-3}\text{ m}$ agreement).
  - **Orientation Matrix:** Verified rotation against precalculated SPICE reference values at `2027-01-01T00:00:00Z`.
  - **Sun Vector & Subsolar:** Verified Moon-to-Sun vector and subsolar coordinates (`lat = -1.01447^\circ`, `lon = 263.12142^\circ`) at `2027-01-01T00:00:00Z` (`abcorr="NONE"`).
  - **Solar Events:** Verified that `min_elevation_deg` and `max_elevation_deg` are computed over the full interval, and added grazing contact support.
  - **Undefined Azimuth:** When Sun is directly overhead ($\alpha = +90^\circ$ at subsolar point), verified that `azimuth_defined is False` and `solar_azimuth_deg is None`.
  - **Regime Terminology:** Renamed `PolarIlluminationRegime` to `GeometricSolarRegime`.
  - **Coverage Validation:** Explicitly validated continuous coverage for Sun (SPK 10), Moon (SPK 301), and libration (PCK 31006).

---

## 3. Verification Matrix for the 20 Acceptance Criteria

| Acceptance ID | Requirement | Verification Test Name | Empirical Metric | Status |
|:---|:---|:---|:---|:---:|
| **G4-AC-01** | Pinned SPICE Kernels | `test_g4_ac_01_kernels_registered_and_pinned` | 5 canonical kernels registered | **PASSED** |
| **G4-AC-02** | Cryptographic Checksums | `test_g4_ac_02_kernel_checksums_verified` | Bit-for-bit SHA-256 match | **PASSED** |
| **G4-AC-03** | Monotonic Loading Order | `test_g4_ac_03_kernel_loading_is_deterministic` | Stages 0 to 4 strictly ordered | **PASSED** |
| **G4-AC-04** | Fail-Closed Handling | `test_g4_ac_04_missing_or_invalid_kernels_fail_safely` | Corrupt header raises typed error | **PASSED** |
| **G4-AC-05** | Ephemeris Coverage (1900–2050) | `test_g4_ac_05_kernel_coverage_validated` | Gapless [1900-01-01, 2050-12-31] | **PASSED** |
| **G4-AC-06** | UTC <-> ET Precision & Leaps | `test_g4_ac_06_utc_et_conversions` | Round-trip $< 1.0\ \mu\text{s}$; 2016 leap second | **PASSED** |
| **G4-AC-07** | Selenographic <-> Cartesian | `test_g4_ac_07_lunar_coordinate_transformations` | Position closure $< 10^{-3}\text{ m}$ | **PASSED** |
| **G4-AC-08** | Terrain CRS Analytical Match | `test_g4_ac_08_terrain_crs_and_spice_frames_reconciled` | Site 01 analytical match $< 1\text{ mm}$ | **PASSED** |
| **G4-AC-09** | Lunar Orientation Benchmark | `test_g4_ac_09_lunar_orientation` | Matches SPICE reference to $10^{-6}$ | **PASSED** |
| **G4-AC-10** | Sun Position Vector (NONE) | `test_g4_ac_10_sun_position_relative_to_moon` | Matches SPICE reference at 2027-01-01 | **PASSED** |
| **G4-AC-11** | Subsolar Point Benchmark | `test_g4_ac_11_subsolar_point` | Subsolar lat/lon matches reference | **PASSED** |
| **G4-AC-12** | Local Solar Geometry & Azimuth | `test_g4_ac_12_solar_elevation_and_azimuth` | Ridge benchmark; undefined at zenith | **PASSED** |
| **G4-AC-13** | Solar Zenith Identity | `test_g4_ac_13_solar_zenith_identity` | $\theta_z + \alpha = 90.0000^\circ$ exact | **PASSED** |
| **G4-AC-14** | Solar Time-Series | `test_g4_ac_14_solar_time_series` | Continuous stepping; GeometricSolarRegime | **PASSED** |
| **G4-AC-15** | Sunrise/Sunset Root Refinement | `test_g4_ac_15_geometric_sunrise_sunset_detection` | Convergence $< 1.0\text{ s}$; full-interval min/max | **PASSED** |
| **G4-AC-16** | Polar No-Event Handling | `test_g4_ac_16_polar_no_event_handling` | Continuous darkness safely classified | **PASSED** |
| **G4-AC-17** | Provenance & Metadata | `test_g4_ac_17_provenance_metadata` | Frame, manifest, abcorr="NONE" | **PASSED** |
| **G4-AC-18** | Structured G5 Handoff Contract | `test_g4_ac_18_g5_consumption_boundary` | SunTerrainVectorResult in MOON_ME | **PASSED** |
| **G4-AC-19** | Numerical Reproducibility | `test_g4_ac_19_reproducibility` | Bit-for-bit identical vectors across calls | **PASSED** |
| **G4-AC-20** | Reference-Body Normal Decoupling | `test_g4_ac_20_scientific_assumptions_and_boundaries` | Radial normal strictly decoupled from DEM | **PASSED** |

---

## 4. Test Execution Summary

```text
============================== Quality Assurance ==============================
services/simulator/tests/test_geometry_spice_infrastructure.py:   9 passed
services/simulator/tests/test_geometry_g4_acceptance.py:           20 passed
Full Simulator Test Suite:                                    1,275 passed, 162 skipped, 0 failed
Execution Duration:                                           17.56 seconds
Ruff Code Quality:                                            0 errors, 0 warnings
Ruff Formatting:                                              23 files cleanly formatted
Repository Binary Policy:                                     PASSED (0 binary bytes in Git)
===============================================================================
```
