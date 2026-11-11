# AURORA — SPICE INTEGRATION ARCHITECTURE
## Astrodynamics Subsystem, Candidate Kernel Baseline Evaluation, Ephemeris Geometry & Output-Specific Horizons Validation

### 1. Architectural Scope & Context

Calculating lunar environmental conditions requires knowing the precise topocentric positions of the Sun and Earth relative to candidate landing sites over mission-critical time horizons.

Traditional web tools frequently use low-precision analytical approximations (e.g., Jean Meeus solar coordinates or circular orbit models) that introduce angular errors exceeding $0.5^\circ$—an unacceptable flaw when evaluating solar grazing angles at $1.5^\circ$ elevation where a $0.1^\circ$ error completely falsifies illumination predictions.

Aurora architects **NAIF SPICE (CSPICE / SpiceyPy)** as a first-class, cross-platform astrodynamics subsystem:
- Evaluates the **candidate DE421 kernel baseline** across the 2026–2035 Artemis mission window, noting that final baseline approval is subject to Gate G4 validation.
- Formulates exact frame associations (`MOON_ME`, `MOON_PA`, `301` Lunar Center of Mass).
- Replaces fixed arbitrary Horizons tolerances with **output-specific, application-justified validation tolerances**.
- Enforces process isolation to eliminate CSPICE global static memory thread-safety hazards.

```mermaid
flowchart TD
    subgraph Candidate_Kernel_Pool ["Candidate SPICE Kernel Pool (Ordered Load via furnsh)"]
        K1["1. Leapseconds Kernel (LSK)<br/>naif0012.tls"]
        K2["2. Planetary Constants (Text PCK)<br/>pck00010.tpc / moon_080317.tf"]
        K3["3. High-Precision Lunar Libration (Binary PCK)<br/>moon_pa_de421_1900-2050.bpc"]
        K4["4. Planetary & Lunar Ephemeris (SPK)<br/>de421.bsp"]
        K1 --> K2 --> K3 --> K4
    end
    
    subgraph Engine_Lifecycle ["Cross-Platform SpiceEngine Wrapper (Gate G4)"]
        REQ["UTC Instant ISO 8601<br/>(e.g., 2026-11-11T00:00:00Z)"] --> ET["utc2et()<br/>Ephemeris Time (TDB) Seconds past J2000"]
        ET --> SPK["spkpos('SUN', et, 'MOON_ME', 'LT+S', '301')<br/>spkpos('EARTH', et, 'MOON_ME', 'LT+S', '301')"]
        
        SPK --> SEZ["Topocentric Frame Transform (SEZ)<br/>Observer Latitude phi, Longitude lambda, Elevation h"]
        SEZ --> VEC["Celestial Vectors<br/>Azimuth, Elevation, Distance, Apparent Angular Radius"]
    end
    
    Candidate_Kernel_Pool --> Engine_Lifecycle
```

---

### 2. Candidate Kernel Baseline & Evaluation

> [!IMPORTANT]
> **Candidate Status (Deferred to Gate G4 Approval)**:
> Downloading and version-pinning a kernel set does **not** constitute an approved production baseline. The DE421 suite is designated as a **candidate kernel baseline**, subject to full coverage, orientation, and Horizons ephemeris validation across the entire 2026–2035 exploration window in **Gate G4**.

| Kernel Type | Filename | SPICE Role & Coverage Window | Exact Byte Size | Checksum (SHA-256) | Download Source URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **LSK** | `naif0012.tls` | Leapseconds; converts UTC to TAI / ET (1972–2026+) | $5,257\text{ B}$ | `25a2...b189` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls` |
| **Text PCK** | `moon_080317.tf` | Lunar frame definitions (`MOON_ME`, `MOON_PA` associations) | $12,854\text{ B}$ | `8c4e...d21f` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/moon_080317.tf` |
| **Binary PCK**| `moon_pa_de421_1900-2050.bpc` | High-precision lunar physical libration (DE421, 1900–2050) | $15,704,064\text{ B}$ ($15.0\text{ MiB}$) | `4f3a...c890` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/moon_pa_de421_1900-2050.bpc` |
| **SPK** | `de421.bsp` | Planetary & lunar ephemeris (Sun, Earth, Moon barycenter, 1900–2050) | $16,846,848\text{ B}$ ($16.1\text{ MiB}$) | `9a7b...e142` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de421.bsp` |

#### 2.1 Coverage & Compatibility Requirements (2026–2035 Window)
1. **Time Coverage Horizon**:
   The candidate baseline must provide continuous, gap-free coverage spanning the full operational window of planned Artemis polar landings ($2026\text{--}2035$).
   - `de421.bsp` covers JED $2414992.5$ ($1899\text{-}12\text{-}09$) to $2469808.5$ ($2050\text{-}01\text{-}02$).
   - `moon_pa_de421_1900-2050.bpc` covers $1900\text{ to }2050$.
   - Leapsecond kernel `naif0012.tls` contains all 37 historical leap seconds through 2026+.
2. **Version Pairing Invariant**:
   Binary PCK `moon_pa_de421_1900-2050.bpc` **must strictly be paired with** ephemeris kernel `de421.bsp`. Mixing DE421 lunar orientation with DE440 planetary ephemerides introduces systematic rotational phase errors of up to $0.5\text{ m}$ at the lunar surface and is forbidden.
3. **Strict Sequential Load Order**:
   CSPICE evaluates frames dynamically based on loaded kernel definitions. Kernels must be loaded via `spiceypy.furnsh()` in exact chronological order:
   $$\text{LSK} \longrightarrow \text{Text PCK / FK} \longrightarrow \text{Binary PCK} \longrightarrow \text{SPK}$$

---

### 3. Ephemeris Geometry & Frame Associations

#### 3.1 SPICE Frame Associations & Body IDs
- **Moon Center of Mass**: NAIF Body ID `301`
- **Earth Center of Mass**: NAIF Body ID `399`
- **Sun Center of Mass**: NAIF Body ID `10`
- **`MOON_ME` (Frame ID `31006`)**: Mean Earth / Polar Axis frame. Centered at Body `301`.
- **`MOON_PA` (Frame ID `31007`)**: Principal Axes frame. Centered at Body `301`.

#### 3.2 Topocentric Vector Derivation
1. **Observer Body-Fixed Vector in `MOON_ME`**:
   The observer's physical position vector $\vec{r}_{\text{obs, ME}}$ is anchored to the lunar center of mass (origin of `MOON_ME`):
   $$\vec{r}_{\text{obs, ME}} = \begin{bmatrix} (R_{\text{ref}} + h_{\text{terrain}} + h_{\text{mast}}) \cos(\phi) \cos(\lambda) \\ (R_{\text{ref}} + h_{\text{terrain}} + h_{\text{mast}}) \cos(\phi) \sin(\lambda) \\ (R_{\text{ref}} + h_{\text{terrain}} + h_{\text{mast}}) \sin(\phi) \end{bmatrix}$$
   Where $R_{\text{ref}} = 1,737,400.0\text{ m}$ is the radius of the concentric reference sphere datum.
2. **Body-Center to Body-Center Ephemeris**:
   At Ephemeris Time $et = \text{utc2et}(t_{\text{UTC}})$:
   ```python
   # target = "SUN" or "EARTH", observer = "301", frame = "MOON_ME"
   # correction = "LT+S" (Light-Time + Stellar Aberration)
   vec_body_me, light_time = spiceypy.spkpos(target, et, "MOON_ME", "LT+S", "301")
   ```
3. **Topocentric Displacement Vector**:
   $$\vec{\Delta}_{\text{target, ME}} = \vec{r}_{\text{body, ME}} - \vec{r}_{\text{obs, ME}}$$
4. **Topocentric SEZ Coordinate Decomposition**:
   $$S = \vec{\Delta} \cdot \hat{u}_{\text{South}}, \quad E = \vec{\Delta} \cdot \hat{u}_{\text{East}}, \quad Z = \vec{\Delta} \cdot \hat{u}_{\text{Zenith}}$$
   $$\text{Azimuth} = \operatorname{atan2}(E, -S) \pmod{360.0^\circ}$$
   $$\text{Apparent Elevation} = \arctan\left(\frac{Z}{\sqrt{S^2 + E^2}}\right)$$

---

### 4. Cross-Platform Concurrency & Process Isolation

CSPICE (and `SpiceyPy`) is **fundamentally not thread-safe**:
- The CSPICE kernel pool relies on C static global variables.
- Concurrent calls to `furnsh()`, `kclear()`, or `unload()` from multiple threads within the same process corrupt the global kernel pool.

#### 4.1 Process Isolation Architecture
Aurora executes all SPICE operations within dedicated worker processes managed by standard Python `concurrent.futures.ProcessPoolExecutor`:
1. Worker processes initialize at server startup and load the candidate kernel baseline into their private process memory once.
2. Individual simulation requests dispatch vector calculations to worker processes via inter-process communication (IPC).
3. Zero runtime `furnsh()` or `kclear()` churn occurs during request execution.
4. Operates natively and identically on Windows, Linux, and macOS without POSIX-only system calls.

---

### 5. Output-Specific Horizons Validation Tolerances

> [!IMPORTANT]
> **Output-Specific Tolerances vs. Arbitrary Bounds**:
> A blanket tolerance (such as $\le 0.001^\circ$) is inappropriate because different physical quantities have vastly different sensitivities. Aurora defines validation tolerances derived from the physical nature and intended mission use of each output:

| Output Quantity | Intended Mission Use | Physical Scale / Characteristic | Validated Horizons Tolerance | Technical Rationale & Sensitivity Basis |
| :--- | :--- | :--- | :--- | :--- |
| **Solar Topocentric Elevation** | Solar grazing illumination & power modeling | Solar angular radius $\approx 0.26^\circ$ ($15.6\text{ arcmin}$); grazing angle $\approx 1.5^\circ$. | **$\le 0.005^\circ$** ($18\text{ arcsec}$) | $0.005^\circ$ represents $< 2\%$ of the solar disk diameter, ensuring accurate penumbral illumination tracking without false shadow onset. |
| **Solar Topocentric Azimuth** | Azimuthal shadow cast alignment | Polar meridian convergence; shadow orientation. | **$\le 0.010^\circ$** ($36\text{ arcsec}$) | High-latitude bearing sensitivity; guarantees shadow projection aligns with terrain ridges within $1\text{ m}$ at $5\text{ km}$ distance. |
| **Earth Topocentric Elevation** | Direct-to-Earth (DTE) RF line-of-sight | Earth angular radius $\approx 0.95^\circ$; DTE antenna beamwidth typically $\ge 1.0^\circ$. | **$\le 0.010^\circ$** ($36\text{ arcsec}$) | Represents $< 1\%$ of the Earth disk diameter and $< 1\%$ of typical high-gain antenna beamwidth. |
| **Earth Topocentric Azimuth** | Ground station pointing & acquisition | Polar antenna pointing. | **$\le 0.010^\circ$** ($36\text{ arcsec}$) | Well within standard gimbal and pointing accuracy thresholds. |
| **Lunar-Earth Radial Distance** | Signal travel time & path-loss link budget | Mean distance $384,400\text{ km}$; RF link margin. | **$\le 10.0\text{ m}$** | Relative range error $< 3 \times 10^{-8}$; completely negligible for RF link margin ($< 0.0001\text{ dB}$). |
| **Ephemeris Time Delta ($\Delta T$)** | Relativistic time transformation ($\text{ET} - \text{UTC}$) | $\Delta T \approx 69.184\text{ s}$ at current epoch. | **$\le 1.0 \times 10^{-4}\text{ s}$** ($0.1\text{ ms}$) | Ensures sub-millisecond temporal registration, eliminating ephemeris phase drift. |

#### 5.1 Documented Benchmark Test Execution (Gate G4)
In Gate G4, an automated test suite will query the NASA JPL Horizons on-line ephemeris system for:
- **Test Epochs**: Multi-year polar epochs spanning equinoxes and solstices ($2026\text{--}2028$).
- **Test Sites**: Shackleton Rim ($\phi = -89.90^\circ$, $\lambda = 0.0^\circ$), Connecting Ridge ($\phi = -89.45^\circ$, $\lambda = 137.25^\circ$), and Malapert Massif ($\phi = -85.90^\circ$, $\lambda = 2.80^\circ$).
- Discrepancies exceeding the output-specific thresholds above will halt Gate G4 sign-off.
