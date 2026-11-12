# AURORA — DE421 vs DE440 Lunar Orientation & Ephemeris Justification

**Document ID:** `AURORA-DOC-G4-DE421-JUSTIFICATION`  
**Milestone:** Gate G4 — NASA SPICE & Lunar Geometry Integration  
**Author:** Aurora Autonomous Engineering Agent (DeepMind)  
**Status:** Approved Architectural Decision Package  
**Reference PR:** #52 (`feat/g4-spice-lunar-geometry`)  
**Date:** November 12, 2026  

---

## 1. Executive Summary & Objective

During the forensic review of Gate G4, an evaluation was requested regarding whether Project Aurora should retain the current **JPL DE421** ephemeris baseline or upgrade to the newer **JPL DE440** ephemeris constellation.

This document presents a rigorous trade study comparing DE421 and DE440 across:
1. Lunar orientation and physical libration coverage.
2. Geodetic frame compatibility with Gate G3 empirical terrain datasets (LOLA DEMs and LROC NAC DTMs).
3. Kernel pairing consistency and mathematical definitions.
4. Mission window applicability (Apollo baselines through Artemis and commercial missions).

**Authoritative Recommendation:**
> **Retain DE421 as the authoritative baseline for Gate G4 and Gate G5.**  
> Swapping to DE440 at this stage is scientifically unadvisable because NASA LOLA and LROC high-resolution cartographic terrain products staged in Gate G3 were generated using the DE421-derived Mean Earth / Polar Axis (`MOON_ME_DE421`) reference frame. Switching to DE440 would introduce sub-meter to meter rotational datum biases between the celestial Sun vector and the physical terrain DEMs, compromising horizon raycasting accuracy. A transition to DE440 should only occur after a dedicated multi-frame empirical cross-registration study.

---

## 2. Kernel Constellation Comparison

| Consideration | DE421 Baseline (Current G4) | DE440 Alternative | Analysis & Scientific Impact |
|:---|:---|:---|:---|
| **SPK Planetary Ephemeris** | `de421.bsp` ($16.79\text{ MB}$) | `de440.bsp` ($114.7\text{ MB}$) | DE421 covers 1899–2053; DE440 covers 1549–2650. DE440 file is ~7x larger. |
| **Binary PCK (Libration)** | `moon_pa_de421_1900-2050.bpc` ($1.77\text{ MB}$) | `moon_pa_de440_200625.bpc` ($16.4\text{ MB}$) | DE421 covers 1900–2051; DE440 covers 1549–2650. Both provide numerical Euler integration. |
| **Lunar Frame Kernel (FK)** | `moon_080317.tf` ($21.4\text{ KB}$) | `moon_de440_200625.tf` ($24.8\text{ KB}$) | Fixed Euler offsets between Principal Axes (`MOON_PA`) and Mean Earth (`MOON_ME`). |
| **Orientation Coverage** | **1900–2051** ($151\text{ years}$) | **1549–2650** ($1,101\text{ years}$) | DE440 provides much broader historical and distant-future coverage. |
| **Existing G3 Compatibility** | **Direct & Native** | **Requires Empirical Validation** | NASA LRO LOLA/LROC products explicitly utilize `MOON_ME_DE421`. |
| **Kernel Pairing** | DE421 SPK + DE421 PCK/FK | DE440 SPK + DE440 PCK/FK | Both constellations maintain strict internal mathematical consistency. |
| **Historical Exploration** | 1900 to present (covers all Apollo missions) | 1549 to present | DE421 fully covers all historical spaceflight and modern observations. |
| **Future Artemis Window** | Valid through 2050 | Valid through 2650 | DE421 fully spans planned Artemis and commercial exploration (2025–2040s). |

---

## 3. Detailed Scientific Analysis

### 3.1 The Cartographic Frame Alignment Problem (Frame Realization Bias)

The Moon's cartographic reference system is the **Mean Earth / Polar Axis (ME)** body-fixed frame. In this frame:
- The z-axis is aligned with the mean lunar rotation axis.
- The x-axis points toward the mean sub-Earth point (mean direction to Earth center at zero libration).
- The y-axis completes the right-handed Cartesian triad ($\hat{y} = \hat{z} \times \hat{x}$).

However, `MOON_ME` is a *realized* frame derived from numerical integration of physical librations fitted to Lunar Laser Ranging (LLR) retroreflector data. Each JPL ephemeris release (DE403, DE421, DE430, DE440) produces slightly refined lunar moments of inertia and libration parameters:
- `moon_080317.tf` defines the rotation from `MOON_PA_DE421` to `MOON_ME_DE421`.
- `moon_de440_200625.tf` defines the rotation from `MOON_PA_DE440` to `MOON_ME_DE440`.

NAIF documentation explicitly warns:
> *"The Mean Earth frame of DE440 is close to, but not identical with, the Mean Earth frame of DE421. Users must not assume that coordinates in MOON_ME_DE421 and MOON_ME_DE440 are interchangeable without rotation."*

### 3.2 Coupling with G3 Multi-Scale Terrain DEMs
In Gate G3, Project Aurora ingested 16 core NASA LRO datasets totaling ~1.65 GiB:
1. `LDEM_60S_240MPP_ADJ.TIF` (240 m Coarse Polar DEM)
2. `LDEM_80S_80MPP_ADJ.TIF` (80 m Circumpolar DEM)
3. `Site01_final_adj_5mpp_surf.tif` (5 m High-Res Connecting Ridge DEM)
4. `NAC_DTM_SHACKRDGE02.TIF` (LROC NAC Stereo DTM)

Every one of these products was produced by the NASA LOLA Science Team (Mazarico et al., Barker et al.) using the **LRO LOLA ground data system tied to DE421**. Their lunar coordinates $(\phi, \lambda, h)$ are defined in `MOON_ME_DE421`.

If Gate G4 were to calculate the Sun direction vector $\hat{\mathbf{s}}$ in `MOON_ME_DE440`, while Gate G5 projects terrain elevation rays in `MOON_ME_DE421`, the raycasting engine would experience a spatial misalignment between the Sun position and the terrain obstacles:
$$\Delta \theta_{\text{offset}} \sim \mathcal{O}(0.1^{\prime\prime}\text{ to }0.5^{\prime\prime}) \implies \Delta x_{\text{surface}} \sim \mathcal{O}(1\text{ to }5\text{ meters})$$

At 5 m grid resolution (Site 01 Connecting Ridge), an uncorrected 1–5 meter horizontal angular shift will cause terrain raycasting to misclassify crater rim shadows, creating artificial illumination errors.

### 3.3 Temporal Adequacy of the 1900–2050 Window
The DE421 baseline supports continuous, gap-free coverage from:
$$\text{Epoch}_{\text{start}} = \text{1900-01-01T00:00:00Z} \quad \text{to} \quad \text{Epoch}_{\text{end}} = \text{2050-12-31T00:00:00Z}$$

This 150-year interval encompasses:
- All historical lunar robotic missions (Luna, Surveyor, Lunar Orbiter).
- All Apollo crewed surface missions (1969–1972).
- The complete Lunar Reconnaissance Orbiter (LRO) baseline mission (2009–present).
- All planned NASA Artemis crewed landings and surface base camps (Artemis III through Artemis VII, 2026–2035).
- Multi-decade commercial lunar payload services (CLPS) and in-situ resource utilization (ISRU) programs through the 2040s.

No near-term operational objective in Project Aurora requires simulation beyond the year 2050.

---

## 4. Formal Recommendation & Architecture Roadmap

1. **Gate G4 & Gate G5 Action:**
   - Retain the DE421 constellation (`de421.bsp`, `moon_pa_de421_1900-2050.bpc`, `moon_080317.tf`, `pck00010.tpc`, `naif0012.tls`).
   - Enforce `MOON_ME_DE421` as the primary cartographic frame for celestial ephemeris to ensure 100% mathematical and geodetic coherence with G3 terrain DEMs.
2. **Future Gate Upgrade Path (Post-G5 / Gate G6):**
   - If future mission analysis requires ephemerides past 2050 (e.g. 2050–2100 mission architectures), author a dedicated `DE440_Frame_Adapter` that explicitly applies the time-dependent rotation between `MOON_ME_DE421` and `MOON_ME_DE440` or reprojects the terrain rasters to the DE440 realization.
