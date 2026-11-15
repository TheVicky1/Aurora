<div id="top"></div>

<div align="center">

<img src="assets/aurora-full-transparent.svg" alt="Aurora Logo" width="460" />

# AURORA

### Uncertainty-Aware Lunar Landing-Site Environmental Assessment & Mission Synthesis System
**High-Precision Ephemeris Governance • Multi-Scale Topography • Topocentric Shadow Raycasting • Pareto Trade Studies**

*Developed by **Team Alice in Orbitland** for the **NASA Space Apps Challenge 2026***

<br />

[![Core CI](https://github.com/TheVicky1/Aurora/actions/workflows/quality.yml/badge.svg)](https://github.com/TheVicky1/Aurora/actions/workflows/quality.yml)
[![CodeQL Security](https://img.shields.io/badge/Security-CodeQL_Archived-blue.svg?style=for-the-badge&logo=github)](.github/workflows/codeql.yml)
[![NASA Space Apps](https://img.shields.io/badge/NASA_Space_Apps-Challenge_2026-0B3D91.svg?style=for-the-badge&logo=nasa&logoColor=white)](https://www.spaceappschallenge.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-d4af37.svg?style=for-the-badge)](#license)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115.6-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-16.4.5-000000.svg?style=for-the-badge&logo=next.js&logoColor=white)](https://nextjs.org/)
[![React 19](https://img.shields.io/badge/React-19.3-050505.svg?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev/)
[![TypeScript 5.9](https://img.shields.io/badge/TypeScript-5.9-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![NAIF SPICE](https://img.shields.io/badge/NAIF_SPICE-DE421_Ephemeris-1B365D.svg?style=for-the-badge&logo=nasa&logoColor=white)](https://naif.jpl.nasa.gov/naif/)
[![Pytest](https://img.shields.io/badge/Pytest-1%2C425+_Passed-4B8BBE.svg?style=for-the-badge&logo=pytest&logoColor=white)](services/simulator/tests/)
[![Vitest](https://img.shields.io/badge/Vitest-176_Passed-729B1B.svg?style=for-the-badge&logo=vitest&logoColor=white)](apps/web/)

<br />

> 🌕 **Mission Mandate**: NASA's Artemis program and commercial CLPS missions target the **Lunar South Pole**—a hostile region dominated by grazing solar elevation angles ($< 1.5^\circ$), towering crater rim shadows, severe terrain slopes ($> 20^\circ$), and cryogenic cold traps ($< 40\text{ K}$).<br />
> ⚠️ **Scientific Truth Guarantee**: Zero hallucination, zero cosmetic physics. Aurora operates on an uncompromising **fail-closed** architecture: if authoritative NASA SPICE ephemerides, LOLA digital elevation models, or LROC DTMs are unverified or missing for a coordinate, the platform explicitly returns typed unavailability diagnostics rather than fabricating optimistic green checkmarks.

<br />

[Executive Summary](#executive-summary) • [Judging Parameters](#judging-parameters-alignment) • [Key Capabilities](#core-scientific-capabilities) • [System Architecture](#system-architecture) • [Lunar Regions](#canonical-lunar-south-pole-regions) • [Mission Categories](#mission-categories--constraint-envelopes) • [Security & Egress](#security-resilience--fail-closed-egress) • [Quick Start](#quick-start) • [Verification Suite](#verification--quality-gates) • [Team & License](#team--license)

</div>

---

## Executive Summary

Landing humans or autonomous rovers at the Lunar South Pole is fraught with existential operational hazards:
* **Grazing Solar Angles**: The Sun skims the horizon, casting 50-kilometer-long shadows that plunge solar-powered landers into thermal and power starvation within minutes.
* **Topographic Occultation**: Deep impact craters create sharp horizon masks that block Direct-to-Earth (DTE) communication lines with the Deep Space Network (DSN).
* **Lander Tip-Over Risk**: Landers such as Starship HLS or Blue Moon are tall and top-heavy; touching down on uncharacterized slopes exceeding $12^\circ$ or boulder fields causes structural failure and loss of crew.

Traditional aerospace evaluation tools are siloed desktop GIS monoliths that cannot be automated or cross-validated. Conversely, web tools often rely on low-precision flat-surface approximations.

**Aurora** bridges this divide by delivering an aerospace-grade, contract-driven mission evaluation suite:
1. **Mathematical Truth**: Moon 2000 IAU Geodesy, NAIF SPICE DE421 ephemerides cross-validated against NASA JPL Horizons to sub-arcsecond accuracy ($0.119\text{ arcseconds}$).
2. **Multi-Scale Topography**: Real NASA LOLA laser altimetry and LROC NAC 3.5 m/pixel DTMs calculating slope distributions, RMS roughness, and ray-traced horizon masks.
3. **Mission Synthesis & Optimization**: Multi-objective Pareto optimization (Goldberg's fast non-dominated sorting) evaluating landing safety, rover mobility reach, battery survival, and scientific return.
4. **Cinematic Aerospace Cockpit**: A responsive Next.js 16 + React 19 web console with WebGL Three.js Level-of-Detail (LOD) lunar surface shaders.

---

## Judging Parameters Alignment

| Criteria | NASA Challenge Alignment & Implementation in Aurora | Verifiable Evidence |
| :--- | :--- | :--- |
| **1. Impact** | **Quantifiable Mission Risk Reduction for Artemis & CLPS**: Solves the critical hazard of lunar polar landing failures (power loss, tip-over, comms loss). Synthesizes descent glideslopes (M4), surface operational timelines (M5), and rover A* traversal corridors (G7). | [V10 Pareto Report](docs/reports/V10_M7_PARETO_TRADE_STUDY_AND_MISSION_DECISION_REPORT.md)<br>[V8 Mission Report](docs/reports/V8_M4_M5_REAL_DATA_VALIDATION_REPORT.md) |
| **2. Creativity** | **Cinematic Visuals Unified With Aerospace Rigor**: Merges high-framerate Three.js 3D WebGL orbital dynamics with a deterministic Python scientific core. Implements a dual-layer architecture synchronized via auto-generated JSON Schema contracts. | [LOD Lunar Shader](apps/web/public/marketing/lunar-lod-shader.js)<br>[Contract Types](apps/web/src/generated/) |
| **3. Validity** | **Peer-Reviewed Geodesy & Benchmark Testing**: Adheres to the IAU Moon 2000 reference frame ($R_{\text{Moon}} = 1,737.4\text{ km}$), topocentric East-North-Up (ENU) horizons, Barycentric Dynamical Time (TDB), and verified SPICE DE421 kernels. | [V5 JPL Horizons Cross-Val](docs/astronomy/V5_JPL_HORIZONS_GEOMETRY_VERIFICATION.md)<br>**1,425+ Pytest Tests** |
| **4. Relevance** | **Authentic NASA Dataset Integration**: Directly utilizes NASA LRO LOLA DEMs, LROC NAC stereo DTMs (`NAC_DTM_SHACKRDGE02.TIF`), NAIF SPICE kernels (`de421.bsp`, `moon_pa_de421`), and JPL Horizons ephemeris benchmarks. | [V4 Forensic Review](docs/engineering/V4_REAL_DATA_FORENSIC_REVIEW.md)<br>[V3 LOLA Decision](docs/data-acquisition/V3_NASA_LOLA_PRODUCT_DECISION.md) |
| **5. Presentation** | **Intuitive Multi-Pane Mission Control Cockpit**: Interactive 3D Lunar Explorer (`/explorer`), trajectory glideslope planner (`/planner`), dynamic epoch scrubbing bar, multi-candidate comparison, and cryptographically signed flight export dossiers. | [Next.js App](apps/web/src/app/explorer/)<br>[176 Vitest Suites](apps/web/) |

---

## System Architecture

Aurora employs a decoupled, contract-governed monorepo topology separating presentation, security gateways, scientific computation, and data governance:

```mermaid
flowchart TD
    subgraph Browser ["User Client Browser"]
        Marketing["Cinematic Marketing Portal\n(Three.js 3D WebGL Globe & LOD Shaders)"]
        Explorer["Lunar Explorer Cockpit (/explorer)\n(Header, Left Tree, 3D Canvas, Right Inspector, Bottom Bar)"]
        Planner["Mission Design Planner (/planner)\n(Descent Glideslope & Approach Corridors)"]
    end

    subgraph Gateway ["Next.js 16 Security & API Gateway (apps/web)"]
        AppRouter["App Router Route Handlers\n(/api/explorer/*, /api/missions/*)"]
        ProxyGateway["Hardened Reverse Proxy Gateway\n(/api/v1/[...path]/route.ts)"]
        BoundedStream["Bounded JSON Stream Reader\n(readBoundedJson <= 8 KB, 7s Timeout)"]
        CSRF["Fetch Metadata CSRF Defense\n(sec-fetch-site check)"]

        ProxyGateway --> BoundedStream
        ProxyGateway --> CSRF
    end

    subgraph Contracts ["Shared Contract Boundary (packages/shared-contracts)"]
        PydanticSchemas["Canonical Pydantic v2 Models\n(contracts.py, trade_study.py)"]
        JSONSchemas["Exported JSON Schemas\n(assessment-v1, simulator-api-v1)"]
        TypeGen["Generated TypeScript Contracts\n(assessment-contracts.ts)"]

        PydanticSchemas -->|export_schema.py| JSONSchemas
        JSONSchemas -->|generate-types.mjs| TypeGen
    end

    subgraph Simulator ["Scientific Simulation Engine (services/simulator - Python 3.12)"]
        EgressMiddleware["EgressPolicyMiddleware (Gate M6)\n(Fail-Closed Public License Enforcement)"]
        LogSanitizer["SanitizingLogFilter\n(Host Path, Token & Raster Redaction)"]

        subgraph PhysicsEngines ["Core Aerospace Engines"]
            Geodesy["IAU Moon 2000 Geodesy Engine\n(Planetocentric Lat/Lon, Topocentric ENU)"]
            SPICEBridge["NAIF SPICE DE421 Ephemeris Engine\n(UTC -> TDB Conversion, JPL Horizons Validation)"]
            HorizonRaycaster["Spherical Horizon Raycaster\n(360° Azimuth Topographic Occlusion)"]
            MultiScaleTerrain["Multi-Scale DEM Terrain Adapter\n(LOLA 20m & LROC NAC 3.5m DTMs)"]
            GlideslopeM4["M4 Approach Corridor Engine\n(Descent Obstacle Clearance)"]
            SimulationM5["M5 Surface Operations Engine\n(Battery, Thermal & Solar Budgeting)"]
            MobilityG7["G7 Rover Mobility Engine\n(Slope Exclusion, Multi-Waypoint A* Routing)"]
            TradeStudyM7["M7 Pareto Trade Study Engine\n(Goldberg's Fast Non-Dominated Sorting)"]
        end

        EgressMiddleware --> PhysicsEngines
    end

    subgraph Governance ["Data Quarantine & Repository Policy (scripts/)"]
        PolicyCheck["Policy Sentinel (check_repository_policy.py)\n(Zero Raw Rasters or Kernels in Git)"]
        StaticAudit["Static Bundle Auditor (audit_static_bundles_m6.py)\n(Zero Restricted Research Tiers in Web Bundles)"]
    end

    Browser --> AppRouter
    AppRouter --> ProxyGateway
    ProxyGateway -->|HTTP Localhost IPC| EgressMiddleware
    TypeGen -.-> Browser
    PolicyCheck -.-> Simulator
    StaticAudit -.-> Gateway
```

---

## Core Scientific Capabilities

### 1. Astronomical Accuracy: NASA JPL Horizons Cross-Validation (Task V5)
Aurora cross-validates its G4 topocentric celestial geometry against the **NASA JPL Horizons Ephemeris System** across 60 multi-epoch comparison samples at Shackleton, Malapert, and Connecting Ridge:
* **NASA Mission Requirement**: Total angular separation $\Delta\theta < 0.05^\circ$ ($180\text{ arcseconds}$).
* **Observed Maximum Error**: **$0.000033^\circ$ ($0.119\text{ arcseconds}$)**.
* **Observed Mean Error**: **$0.000016^\circ$ ($0.058\text{ arcseconds}$)**.
* **Compliance Margin**: Empirical precision is **over 1,500 times finer** than NASA's operational tolerance.

$$\Delta\theta = \arccos\left(\mathbf{u}_{\text{Aurora}} \cdot \mathbf{u}_{\text{Horizons}}\right) \le 0.119'' \ll 180''$$

### 2. Multi-Scale Topography & Horizon Raycasting (Gate G3 / Gate G5)
* Evaluates 360 individual azimuth rays ($1^\circ$ resolution) over radial distances up to 100 km.
* Projects digital elevation models onto the IAU Moon Reference Sphere ($R_M = 1,737,400\text{ m}$), calculating the elevation angle $\alpha(\theta)$ above local tangent plane:

$$\tan \alpha(\theta) = \max_{d \le d_{\max}} \left[ \frac{z(d, \theta) - z_{\text{obs}} - \frac{d^2}{2 R_M}}{d} \right]$$

* Directly flags terrain support states as `COMPLETE`, `PARTIAL`, or `UNKNOWN`. Unknown terrain is never assumed to be flat.

### 3. Surface Rover Mobility & Multi-Waypoint A* Routing (Gate G7)
* Analyzes local digital terrain models to compute slope matrices and micro-roughness.
* Generates binary exclusion masks based on rover mechanical limits (e.g., maximum traversable slope $\le 15^\circ$, clearance $\ge 0.25\text{ m}$).
* Computes optimal, energy-minimized traversal paths across lunar craters with per-meter power expenditure metrics ($\text{Wh/m}$).

### 4. Multi-Objective Pareto Trade Study Engine (Gate M7)
Implements **Goldberg’s fast non-dominated sorting algorithm** ($\mathcal{O}(M \cdot N^2)$ complexity) across 4 orthogonal mission dimensions:
1. **$S_{\text{landing}}$ (Landing Safety Margin)**: Derived from local slope variance, 95th percentile slopes, and descent corridor clearance.
2. **$S_{\text{mobility}}$ (Surface Mobility Reach)**: Derived from traversability index, maximum driving distance, and terramechanic obstacle density.
3. **$S_{\text{survival}}$ (Thermal & Energy Survival)**: Derived from solar illumination persistence and battery State-of-Charge (SoC) reserves.
4. **$S_{\text{science}}$ (Scientific Return Potential)**: Derived from proximity and dwell duration inside Permanently Shadowed Region (PSR) cold traps.

#### Stakeholder Prioritization Postures

$$\text{Score}(c) = w_{\text{landing}} S_{\text{landing}}(c) + w_{\text{mobility}} S_{\text{mobility}}(c) + w_{\text{survival}} S_{\text{survival}}(c) + w_{\text{science}} S_{\text{science}}(c)$$

* **`BALANCED_BASELINE`**: Equal 25% distribution across all four axes.
* **`SAFETY_CONSERVATIVE`**: 45% landing safety + 30% battery survival (Human crew profile).
* **`SCIENCE_MAXIMIZED`**: 55% weight on PSR cold-trap dwell and sampling return.
* **`MOBILITY_FOCUSED`**: 45% weight on rover traversability, distance reach, and terramechanics.
* **Marginal Trade-Off Ratio ($\rho$)**: Quantifies exact science gained per unit of safety compromised:

$$\rho(c) = \frac{\Delta S_{\text{science}}(c)}{-\Delta S_{\text{safety}}(c)}$$

---

## Canonical Lunar South Pole Regions

Aurora models four foundational lunar regions representing the operational archetypes of NASA Artemis exploration:

```
                            LUNAR SOUTH POLE TRADE SPACE
                                         ▲
                                         │
                          [Malapert Mountain]
                          (Max Earth Comms & Safety)
                                         │
             [Amundsen Plateau]          │          [Shackleton Rim]
             (Max Rover Mobility) ───────┼────────► (Max Solar Power & Cold-Trap Edge)
                                         │
                                         │
                           [Haworth Interior]
                           (Max Water Ice & ISRU)
                                         ▼
```

| Region Name | Coordinates | Elevation | Mean Slope | Annual Sun | Strategic Significance |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Shackleton Crater Rim** | $89.54^\circ\text{ S}, 129.78^\circ\text{ E}$ | $+1,180\text{ m}$ | $6.4^\circ$ | $>85\%$ | **Solar Promontory & PSR Edge**: Sits $<10\text{ km}$ from South Pole. Towers 4.2 km above pitch-black volatile cold traps. Verified against NASA LROC NAC 3.5m DTM. |
| **Malapert Mountain (Massif)** | $85.99^\circ\text{ S}, 2.93^\circ\text{ E}$ | $+5,040\text{ m}$ | $4.8^\circ$ | $\sim 92\%$ | **Artemis Basecamp Candidate**: Colossal 5,000m peak providing uninterrupted Direct-to-Earth line-of-sight and broad, benign landing terraces ($<5^\circ$). |
| **Haworth Crater Interior** | $87.42^\circ\text{ S}, 354.90^\circ\text{ W}$ | $-3,420\text{ m}$ | $14.2^\circ$ | $0.0\%$ | **Cryogenic Cold Trap (<40 K)**: Perpetual darkness reservoir harboring massive water-ice signatures. Serves as our fail-closed stress test for non-solar vehicles. |
| **Amundsen Rim Plateau** | $84.50^\circ\text{ S}, 85.60^\circ\text{ E}$ | $-420\text{ m}$ | $5.6^\circ$ | $78\%$ | **Long-Range Rover Highway**: Smooth basaltic regolith corridors with low micro-roughness ($<0.15\text{ m}$), optimal for multi-kilometer rover traverse planning. |

---

## Mission Categories & Constraint Envelopes

Aurora provides four mission category presets that automatically configure safety thresholds and drive the Pareto optimization engine:

| Parameter | Permanent Lunar Base | Crewed Polar Outpost | Robotic Prospecting | Agile Science Scout |
| :--- | :---: | :---: | :---: | :---: |
| **Target Vehicle** | Surface Habitat / Power Grid | Human Landing System (Starship HLS) | VIPER-Class Rover | Autonomous Hopper / Probe |
| **Max Incline Allowed** | **$\le 10.0^\circ$** | **$\le 12.0^\circ$** | **$\le 15.0^\circ$** | **$\le 20.0^\circ$** |
| **Max Surface Roughness** | $\le 0.60\text{ m}$ | $\le 0.80\text{ m}$ | $\le 1.00\text{ m}$ | $\le 1.50\text{ m}$ |
| **Min Solar Illumination** | **$\ge 80\%$** | $\ge 65\%$ | $\ge 40\%$ | $\ge 30\%$ |
| **Max Continuous Darkness** | $\le 36\text{ hours}$ | $\le 48\text{ hours}$ | $\le 72\text{ hours}$ | **$\le 120\text{ hours}$ (5 days)** |
| **Pareto Posture Default** | `SAFETY_CONSERVATIVE` | `SAFETY_CONSERVATIVE` | `MOBILITY_FOCUSED` | `SCIENCE_MAXIMIZED` |

---

## Security Resilience & Fail-Closed Egress

Aurora incorporates comprehensive application security and data governance guardrails:

```
[Incoming Request]
       │
       ▼
[Next.js Gateway: /api/v1/[...path]/route.ts]
       ├─► 1. Exact Whitelist (Only 5 routes allowed; rest return 404)
       ├─► 2. Method Enforcement (Invalid verbs return 405)
       ├─► 3. Cross-Site Protection (sec-fetch-site === "cross-site" returns 403)
       ├─► 4. Query Injection Defense (Rejects search parameters with 400)
       ├─► 5. Bounded JSON Streaming (readBoundedJson limits body to <= 8 KB)
       ├─► 6. Strict Timeout Guard (AbortSignal.timeout(7000) cancels after 7s)
       └─► 7. Security Headers (Cache-Control: no-store, X-Content-Type-Options: nosniff)
       │
       ▼
[FastAPI Simulator Engine]
       │
       ▼
[simulator.api.egress.EgressPolicyMiddleware]
       ├─► Intercepts outgoing response bodies before serialization
       ├─► Rejects PRIVATE_RESEARCH_ONLY, CONDITIONAL, or BLOCKED tiers with HTTP 403
       └─► Anti-Laundering: Rejects derived payloads missing provenance metadata
       │
       ▼
[simulator.api.sanitizer.SanitizingLogFilter]
       ├─► Scrubs host paths (/Users/..., /home/..., C:\...)
       ├─► Scrubs presigned URLs, AWS credentials, and tokens
       └─► Redacts raw elevation/raster arrays ([REDACTED_RASTER_DATA: count=N])
```

* **Data Quarantine Policy**: Raw NASA GeoTIFF rasters and binary SPICE kernels are strictly prohibited from entering git history. Enforced automatically in CI via `scripts/check_repository_policy.py`.
* **Static Bundle Auditor**: `scripts/audit_static_bundles_m6.py` verifies zero unlicensed research URLs or credentials leak into public client web bundles.
* **Deterministic Flight Packets**: The `/api/missions/export` endpoint outputs cryptographically hashed (SHA-256) JSON flight packets alongside human-readable Markdown mission dossiers.

---

## Quick Start

### System Prerequisites
* **Python**: `3.12.x`
* **Node.js**: `>=22.22.2 <25` (Node 24 recommended)
* **pnpm**: `9.15.4` or later
* **uv**: `0.5.14` or later (ultra-fast Python toolchain)

### 1. Clone & Install Dependencies
```bash
# Clone the repository
git clone https://github.com/TheVicky1/Aurora.git
cd Aurora

# Install web workspace dependencies
pnpm install --frozen-lockfile

# Sync simulator Python virtual environment
uv sync --project services/simulator --extra dev
```

### 2. Launch Development Servers

#### Option A: One-Command Startup (macOS / Linux)
```bash
bash scripts/start_explorer.sh
```
*Launches the FastAPI backend on port `8100` and Next.js frontend on port `3100`.*

#### Option B: Dedicated Terminals

**Terminal 1 — Scientific Simulator Backend:**
```bash
cd services/simulator
PYTHONPATH=src uv run uvicorn simulator.api.main:app --reload --host 127.0.0.1 --port 8000
```
*Health Probe: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)*

**Terminal 2 — Mission Console Web Client:**
```bash
pnpm web:contracts  # Verify shared schema contracts
pnpm web:dev        # Start Next.js on port 3000
```
*Web Console: [http://localhost:3000](http://localhost:3000)*
*Lunar Explorer: [http://localhost:3000/explorer](http://localhost:3000/explorer)*
*Mission Planner: [http://localhost:3000/planner](http://localhost:3000/planner)*

---

## Verification & Quality Gates

Aurora enforces multi-tier quality gates across both Python and Node.js environments:

```
[Git Commit / PR]
       │
       ├─► Tier 1: Repository Policy Sentinel (check_repository_policy.py)
       ├─► Tier 2: Static Bundle Auditor (audit_static_bundles_m6.py)
       ├─► Tier 3: Python Quality (Ruff Lint/Format + 1,425+ Pytest Tests)
       ├─► Tier 4: Web Quality (pnpm web:contracts + ESLint + TypeScript + 176 Vitest Tests)
       ├─► Tier 5: Dual-OS Matrix (Ubuntu 24.04 & Windows 2025 in GitHub Actions)
       └─► Tier 6: Next.js Turbopack Production Compilation (13/13 static & dynamic routes)
```

### Run Full Local Verification
```bash
# 1. Enforce repository quarantine policy (zero binary leaks)
python3 scripts/check_repository_policy.py

# 2. Audit frontend static bundles for restricted data
python3 scripts/audit_static_bundles_m6.py

# 3. Execute Python simulator test suite (1,425+ tests)
cd services/simulator && uv run pytest -q && cd ../..

# 4. Web client verification (TypeScript, Lint, 176 Vitest tests, Build)
pnpm web:contracts
pnpm web:lint
pnpm web:typecheck
pnpm web:test
pnpm web:build
```

---

## Project Structure

```
Aurora/
├── .github/workflows/                 # CI/CD workflows (quality.yml, codeql.yml)
├── apps/web/                          # Next.js 16.4.5 + React 19 Web Client
│   ├── public/marketing/              # Cinematic marketing site (Three.js WebGL globe & shaders)
│   ├── src/app/
│   │   ├── explorer/                  # Interactive Lunar Explorer Cockpit
│   │   ├── planner/                   # Descent Glideslope & Trajectory Planner
│   │   └── api/                       # Next.js Route Handlers (/api/explorer/*, /api/missions/*)
│   │       └── v1/[...path]/          # Hardened Reverse Proxy Gateway with bounded JSON streaming
│   ├── src/components/explorer/       # Workspace UI components (Inspector, Trade Study, Mobility)
│   ├── src/generated/                 # Auto-generated TypeScript types from JSON Schemas
│   └── src/lib/                       # Bounded JSON reader, time normalizer, G6/G7 domain models
├── assets/                            # Brand assets (aurora-full-transparent.svg)
├── data/                              # Quarantined local storage (strictly gitignored)
├── docs/                              # Authoritative documentation repository
│   ├── architecture/                  # Architectural specs (G1 ADRs, G6 Candidate API, Geodesy)
│   ├── astronomy/                     # V5 NASA JPL Horizons cross-validation report
│   ├── data-acquisition/              # V3 LOLA decisions and V4 Shackleton Ridge provenance
│   ├── engineering/                   # Gate registers, forensic reviews, and CI/CD audit logs
│   ├── mobility/                      # V7 Gate G7 surface mobility & A* routing report
│   ├── reports/                       # V8-V10 milestone reports (Pareto trade study, M6 egress)
│   └── simulation/                    # V6 Gate G5 solar illumination & Earth line-of-sight report
├── packages/shared-contracts/         # Monorepo JSON Schema repository
│   ├── assessment-v1.schema.json      # G6 Candidate landing assessment schema
│   └── simulator-api-v1.schema.json   # Simulation engine API contract schema
├── scripts/                           # Engineering automation and policy sentinels
│   ├── check_repository_policy.py     # Data quarantine and zero-leakage preflight check
│   ├── audit_static_bundles_m6.py     # Gate M6 frontend bundle static auditor
│   ├── verify_correctness_http.py     # End-to-end integration and preflight test runner
│   └── start_explorer.sh              # Unified dual-service development launcher
└── services/simulator/                # Python 3.12 FastAPI Scientific Simulator Service
    ├── src/simulator/
    │   ├── api/                       # REST endpoints (main, g6, mobility, trade_study, egress)
    │   ├── geodesy/                   # Moon 2000 IAU datum, topocentric ENU frames
    │   ├── geometry/                  # SPICE ephemerides, JPL Horizons validation, raycasting
    │   ├── terrain_adapter/           # LOLA multiscale DEM and LROC NAC DTM adapters
    │   ├── mission_design/            # M4 descent corridors and landing hazard envelopes
    │   ├── mission_simulation/        # M5 surface timeline simulation & M7 Pareto trade studies
    │   └── mobility/                  # G7 obstacle detection, terrain costs & A* routing
    ├── tests/                         # 1,425+ unit, forensic, and acceptance pytest suites
    └── pyproject.toml                 # Pinned Python dependencies and Ruff configuration
```

---

## Technology Stack

| Domain | Technology | Version | Justification & Architectural Role |
| :--- | :--- | :---: | :--- |
| **Frontend Framework** | [Next.js](https://nextjs.org/) | `16.4.5` | React 19 App Router with Turbopack, fast server-side execution, and dynamic API route handlers. |
| **UI Library** | [React](https://react.dev/) | `19.3.1` | Concurrent rendering, declarative hooks, and reactive telemetry state management. |
| **3D WebGL Graphics** | [Three.js](https://threejs.org/) | `0.180.0` | Custom Level-of-Detail (LOD) GLSL lunar shaders, starfields, and real-time topocentric lighting. |
| **Type System** | [TypeScript](https://www.typescriptlang.org/) | `5.9.3` | End-to-end compile-time contract safety synchronized with Python Pydantic schemas. |
| **Frontend Testing** | [Vitest](https://vitest.dev/) | `5.1.0` | Fast jsdom testing environment with 176 automated component and contract test suites. |
| **Backend Framework** | [FastAPI](https://fastapi.tiangolo.com/) | `0.115.6` | Asynchronous high-throughput scientific REST API with automatic OpenAPI validation. |
| **Contract Validation**| [Pydantic](https://docs.pydantic.dev/) | `2.10.4` | Canonical domain models, strict boundary validation, and deterministic JSON Schema generation. |
| **Geospatial Processing**| [Rasterio](https://rasterio.readthedocs.io/) | `1.4.3` | GDAL-backed polar-stereographic GeoTIFF/BigTIFF reading, coordinate transformations, and windowing. |
| **Planetary Ephemeris** | [SpiceyPy](https://spiceypy.readthedocs.io/) | `8.3.0` | Official Python binding for NASA NAIF CSPICE Toolkit (N0067) utilizing DE421 planetary ephemerides. |
| **Backend Testing** | [Pytest](https://docs.pytest.org/) | `8.3.4` | Comprehensive testing suite with 1,425+ unit, forensic, and scientific benchmark tests. |
| **Python Toolchain** | [uv](https://github.com/astral-sh/uv) | `0.5.14+` | Deterministic, ultra-fast Python virtual environment and dependency manager. |
| **Monorepo Manager** | [pnpm](https://pnpm.io/) | `9.15.4` | Monorepo workspace linking, zero duplicate dependencies, and reproducible lockfiles. |

---

## Team & License

### Core Engineering Team (Team Alice in Orbitland)
* **Vicky Patel** ([@TheVicky1](https://github.com/TheVicky1)): Lead Systems Architect, SPICE Ephemeris Governance, API Gateways, CI/CD Hardening & Next.js Cockpit.
* **Harshita Gupta** ([@starsxcodes](https://github.com/starsxcodes)): Scientific Simulation Specialist, Topographic Horizon Raycasting, Multi-Scale DEM Validation, M7 Pareto Trade Studies & Quality Engineering.

### Institutional Acknowledgments
* **NASA Space Apps Challenge 2026**: For the global challenge framework inspiring open-source lunar environmental characterization.
* **NASA NAIF Team (JPL)**: For the CSPICE toolkit, DE421 ephemerides, and planetary frame documentation.
* **NASA LRO LOLA & LROC Science Teams**: For groundbreaking lunar topography and South Pole altimetry datasets.

### License
This project is open-source software licensed under the **[MIT License](LICENSE)**.

```
MIT License

Copyright (c) 2026 Vicky Patel, Harshita Gupta, and Team Alice in Orbitland (Aurora Contributors)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

> [!CAUTION]
> **Research & Prototype Notice**: Aurora is an engineering decision-support prototype developed for the NASA Space Apps Challenge 2026. It is not officially certified by NASA, ESA, or any aerospace flight authority for operational spacecraft descent guidance.

---

<div align="center">

**Precision • Integrity • Scientific Truth**

[⬆ Back to top](#top)

</div>
