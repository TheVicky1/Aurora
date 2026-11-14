<div id="top"></div>

<div align="center">

<img src="assets/aurora-full-transparent.svg" alt="Aurora Logo" width="420" />

# Aurora

**Uncertainty-Aware Lunar Landing-Site Environmental Assessment System**<br />
*High-Precision Ephemeris Governance, Multi-Scale Topography & Solar/Earth Line-of-Sight Geometry for the Lunar South Pole.*<br />
*Built by **Team Alice in Orbitland** for the **NASA Space Apps Challenge 2026**.*

<br />

[![Core CI](https://github.com/TheVicky1/Alice-In-Orbitland/actions/workflows/quality.yml/badge.svg)](https://github.com/TheVicky1/Alice-In-Orbitland/actions/workflows/quality.yml)
[![CodeQL](https://github.com/TheVicky1/Alice-In-Orbitland/actions/workflows/codeql.yml/badge.svg)](https://github.com/TheVicky1/Alice-In-Orbitland/actions/workflows/codeql.yml)
[![NASA Space Apps](https://img.shields.io/badge/NASA_Space_Apps-Challenge_2026-0B3D91.svg?style=for-the-badge&logo=nasa&logoColor=white)](https://www.spaceappschallenge.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-d4af37.svg?style=for-the-badge)](#license)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115.6-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-16.4-000000.svg?style=for-the-badge&logo=next.js&logoColor=white)](https://nextjs.org/)
[![React](https://img.shields.io/badge/React-19.3-050505.svg?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![NAIF SPICE](https://img.shields.io/badge/NAIF_SPICE-CSPICE_N0067-1B365D.svg?style=for-the-badge&logo=nasa&logoColor=white)](https://naif.jpl.nasa.gov/naif/)
[![Node.js](https://img.shields.io/badge/Node.js-%3E=22.22.2_%7C%7C_24-339933.svg?style=for-the-badge&logo=node.js&logoColor=white)](https://nodejs.org/)
[![pnpm](https://img.shields.io/badge/pnpm-9.15.4-F69220.svg?style=for-the-badge&logo=pnpm&logoColor=white)](https://pnpm.io/)
[![Data Policy](https://img.shields.io/badge/Data_Policy-Strict_Quarantine-crimson.svg?style=for-the-badge)](docs/data/DATA_DISTRIBUTION_ARCHITECTURE.md)

<br />

> 🌕 **NASA Space Apps Challenge 2026**: **Aurora** is a rigorous scientific decision-support prototype developed by **Team Alice in Orbitland** to evaluate extreme polar terrain hazards, continuous solar illumination windows, and Direct-to-Earth (DTE) communication visibility for lunar south pole landing sites.<br />
> ⚠️ **Scientific Truth Guarantee**: Zero synthetic hallucination. The simulator API operates on a strict **fail-closed** policy (Decision `D-003`), returning explicit `capability_unavailable` errors whenever verified ephemeris kernels or approved digital elevation models (DEMs) are absent. It never invents celestial coordinates or synthetic landing safety scores.

<br />

[About](#about) · [Key Capabilities](#key-capabilities) · [Scientific Foundations](#foundational-scientific-principles) · [System Architecture](#system-architecture) · [Quick Start](#quick-start) · [Validation Matrix](#validation--quality-gates) · [Project Structure](#project-structure) · [Technology Stack](#technology-stack) · [Documentation](#documentation) · [Data Quarantine](#data-governance--quarantine-policy) · [Contributors](#contributors--governance) · [License](#license)

</div>

---

<div align="center">
  <h2>About</h2>
</div>

Navigating and landing in the **Lunar South Pole** region—such as **Connecting Ridge (Site 01)**, Shackleton Crater's rim, and de Gerlache ridge—presents some of the harshest operational conditions in the solar system:

- **Grazing Solar Angles**: The Sun skims the lunar horizon at elevations frequently under $1.5^\circ$, casting deep, dynamic shadows that stretch for tens of kilometers across rugged topography.
- **Extreme Topographic Relief**: Impact crater rims and elevated massifs create sharp, localized horizon mask angles that dramatically restrict solar power availability and direct line-of-sight communications with Earth.
- **Temporal & Geometric Sensitivity**: High-fidelity environmental assessment demands rigorous coordinate transformations across the Moon Mean Earth/Polar Axis (`MOON_ME`), Moon Principal Axes (`MOON_PA`), topocentric South-East-Zenith (`SEZ`), and astronomical Ephemeris Time (ET).

### The Problem With Traditional Approaches

Most existing lunar assessment tools fall into two unsatisfactory extremes:
1. **Opaque, Desktop-Only GIS Monoliths**: Cumbersome tools that cannot be automated, integrated into modern mission pipelines, or independently verified through automated CI.
2. **Simplified Web Calculators**: Lightweight toys that assume an idealized spherical or flat surface, ignore regional crater rim occlusions, substitute low-precision astronomical approximations, or silently fabricate values when data is missing.

### The Aurora Solution

**Aurora** delivers a modern, high-precision, contract-driven architecture unifying:
- A high-performance **Python 3.12 + FastAPI** scientific simulation core (`services/simulator`).
- A responsive, contract-validated **Next.js 16 + React 19** mission configuration web console (`apps/web`).
- A shared **JSON Schema contract system** (`packages/shared-contracts`) enforcing runtime type safety and client-server alignment.
- A **two-person engineering governance model** ensuring rigorous custody and validation for NAIF SPICE ephemeris kernels and NASA LOLA topographic datasets.

---

<div align="center">
  <h2>Foundational Scientific Principles</h2>
</div>

The architecture of Aurora is governed by five non-negotiable scientific and engineering pillars:

### 1. Fail-Closed Scientific Integrity (`D-003`)
The system deliberately rejects the temptation of "graceful fallbacks" that invent science. If a requested operation requires celestial positions from a SPICE kernel that is unverified or an elevation point outside validated terrain bounds, the API returns an unambiguous `capability_unavailable` error with detailed diagnostic metadata. It **never** substitutes synthetic or unverified results for genuine physics.

### 2. Multi-Scale Nested Topography (`D-011`)
Lunar terrain occlusions cannot be accurately modeled with a single raster resolution. Aurora establishes a three-scale nested DEM hierarchy:
- **Near-Field Core ($< 5\text{ km}$)**: 5 m/pixel ultra-high-resolution DEM (Site 01 / Connecting Ridge suite) for local landing hazard evaluation, micro-slope variance, and immediate surface roughness.
- **Regional Mask ($5\text{ to }100\text{ km}$)**: 80 m/pixel regional DEM capturing prominent crater rims, massifs, and intermediate horizon features.
- **Distant Horizon ($> 100\text{ km}$)**: 240 m/pixel large-area DEM extending to the theoretical lunar horizon to capture far-field terrain shadowing.

### 3. Spherical Horizon & Topocentric Curvature
Local elevations are projected over the IAU Moon Reference Sphere ($R_M = 1,737,400\text{ m}$). Raycasting algorithms calculate true spherical horizon profiles across 360° azimuths, computing topocentric elevation angles ($\alpha$) while accounting for lunar curvature drop-off and radial distance.

### 4. Dual Time Geometry & Temporal Truth (`D-023`, `D-024`)
Scientific calculations strictly require **UTC ISO-8601** timestamps converted deterministically into Ephemeris Time (ET seconds past J2000 via CSPICE `str2et`). To eliminate client-side timezone drift and daylight saving ambiguities, the Next.js frontend bundles the complete IANA timezone database (`@js-joda/core` + `@js-joda/timezone`), performing civil-time conversions exclusively for human display while passing canonical UTC across the API boundary.

### 5. Strict Data Quarantine & Two-Person Review (`D-016`, `D-022`)
Public repositories must not redistribute multi-gigabyte or unclarified NASA/PDS raster payloads and SPICE binary kernels. All raw, normalized, and derived scientific data remain strictly quarantined in local storage. Kernel validation and operational reference execution require mutual independent review between distinct Custodian and Verifier identities.

---

<div align="center">
  <h2>Key Capabilities</h2>
</div>

<div align="center">

| Capability | Module | Implementation Status | Scientific Value |
|---|---|:---:|---|
| **Spherical Horizon Raycasting** | `simulator.horizon` | `VERIFIED` | 360° azimuth horizon mask profiling with explicit `COMPLETE`, `PARTIAL`, or `UNKNOWN` coverage semantics and uncertainty bands. |
| **SPICE Ephemeris Governance** | `simulator.ephemeris` | `VERIFIED` | Fail-closed NAIF CSPICE bridge with isolated dormant snapshot namespaces, cryptographic custody tracking, and dual-identity validation. |
| **Multi-Scale Terrain Ingestion** | `simulator.data_validation` | `VERIFIED` | GeoTIFF / BigTIFF metadata inspection, integrity hashing, raster layer alignment, and local dataset manifest registry. |
| **Terrain Statistics & Roughness** | `simulator.terrain_statistics` | `VERIFIED` | Multi-scale slope, aspect, elevation variance, and surface roughness distribution modeling across landing error ellipses. |
| **Contract-Driven API Foundation** | `simulator.api` | `VERIFIED` | Strictly typed FastAPI REST endpoints with Pydantic v2 schemas and JSON Schema exports for third-party consumers. |
| **Mission Configuration Console** | `apps/web` | `VERIFIED` | Next.js 16 App Router UI featuring dynamic coordinate entry, landing site target presets, and IANA civil-time scheduling. |
| **Automated Data Policy Sentinel** | `scripts/check_repository_policy.py` | `VERIFIED` | Automated CI preflight blocking prohibited binary formats, symlinks, LFS leaks, and payloads exceeding 1 MiB. |

</div>

---

<div align="center">
  <h2>System Architecture</h2>
</div>

Aurora is organized as a clean, decoupled monorepo separating presentation, contract definitions, scientific calculation, and data governance.

```mermaid
flowchart TD
    subgraph Presentation ["Presentation Layer (apps/web)"]
        UI["Mission Console UI\n(Next.js 16 + React 19)"]
        TimeEngine["Client Civil Time Engine\n(@js-joda/core + IANA)"]
        Validator["Runtime Contract Validator\n(Ajv + Generated Types)"]
        UI --> TimeEngine
        UI --> Validator
    end

    subgraph ContractBoundary ["Contract Boundary (packages/shared-contracts)"]
        JSONSchema["simulator-api-v1.json\n(Canonical Contract)"]
        TypeGen["Generated TypeScript Types\n(simulator-contract.ts)"]
        JSONSchema --> TypeGen
    end

    subgraph ScientificService ["Scientific Core (services/simulator)"]
        API["FastAPI REST Endpoints\n(/health, /capabilities, /simulate)"]
        PydanticModels["Pydantic v2 Contract Models\n(contracts.py)"]

        subgraph ComputeEngines ["Scientific Compute Engines"]
            HorizonEngine["Spherical Horizon Raycaster\n(simulator.horizon)"]
            TerrainStats["Terrain Statistics Engine\n(simulator.terrain_statistics)"]
            EphemerisBridge["SPICE Ephemeris Bridge\n(simulator.ephemeris)"]
            CoordTransform["Topocentric Coordinate Engine\n(MOON_ME / SEZ / ENU)"]
        end

        subgraph ValidationPipeline ["Data Ingestion & Integrity"]
            RasterInspector["GeoTIFF/BigTIFF Inspector\n(simulator.data_validation)"]
            ManifestRegistry["Local Manifest Registry\n(Dataset Registry)"]
        end

        API --> PydanticModels
        PydanticModels --> ComputeEngines
        ComputeEngines --> ValidationPipeline
    end

    subgraph DataBoundary ["Data Quarantine & Governance (data/)"]
        Quarantine["Quarantined Local Storage\n(Protected Paths: raw, normalized, derived, kernels)"]
        PolicyCheck["Policy Sentinel\n(scripts/check_repository_policy.py)"]
        TwoPerson["Two-Person Engineering Governance\n(Custodian + Verifier Model)"]
    end

    Validator -->|HTTP / JSON - Canonical UTC| API
    PydanticModels -.->|Export Schema| JSONSchema
    ValidationPipeline -.->|Inspect Manifests| Quarantine
    EphemerisBridge -.->|Governed Activation| TwoPerson
    PolicyCheck -.->|Enforce Zero-Leakage| Quarantine
```

### Architectural Highlights

1. **Client Mission Console (`apps/web`)**: Implements Next.js 16 App Router with React 19 and Tailwind CSS. Acts purely as an interactive configuration console: it validates inputs against the canonical contract, renders API-backed capability states, and performs zero scientific guesswork.
2. **Shared Contract Boundary (`packages/shared-contracts`)**: The single source of truth between Python and TypeScript. Generated directly from Pydantic models using deterministic serialization, preventing interface divergence.
3. **Simulator Service (`services/simulator`)**: High-throughput FastAPI application powered by Uvicorn, Pydantic v2, Rasterio, and NAIF CSPICE (`spiceypy`). Encapsulates spherical geometry, coordinate frames, and terrain raycasting.
4. **Data Quarantine Sentinel (`scripts/check_repository_policy.py`)**: A fail-safe pre-commit and CI verification tool that enforces repository data policy, blocking unapproved binary rasters, SPICE kernels, and large blobs before they can enter git history.

---

<div align="center">
  <h2>Quick Start</h2>
</div>

### Prerequisites

| Tool | Version Requirement | Purpose |
|---|---|---|
| **Python** | `3.12.x` | Scientific simulator backend runtime |
| **Node.js** | `>=22.22.2 <25` (Node 24 recommended) | Web client toolchain and TypeScript execution |
| **pnpm** | `9.15.4` | Fast, deterministic monorepo package manager |
| **uv** | `0.5.14` or later | Ultra-fast Python virtual environment and dependency manager |
| **Git** | `2.x+` | Source control with whitespace and branch hygiene |

---

### Step-by-Step Local Setup

#### 1. Clone the Repository
```bash
git clone https://github.com/TheVicky1/Alice-In-Orbitland.git
cd Alice-In-Orbitland
```

#### 2. Setup & Start the Scientific Simulator Backend
```powershell
# Create isolated Python 3.12 virtual environment and sync dependencies
uv venv --python 3.12
uv sync --project services/simulator --extra dev

# Move into simulator service directory
Push-Location services/simulator

# Verify all unit tests (880+ tests)
uv run pytest

# Launch FastAPI development server on port 8000
uv run uvicorn --app-dir src simulator.api.main:app --reload --host 127.0.0.1 --port 8000
```
> [!NOTE]
> The simulator backend is now listening at `http://127.0.0.1:8000`. You can inspect the live endpoints:
> - Health Probe: `http://127.0.0.1:8000/api/v1/health`
> - Capability Matrix: `http://127.0.0.1:8000/api/v1/capabilities`

#### 3. Setup & Start the Mission Console Web Client (Second Terminal)
```powershell
# From repository root, install reproducible web dependencies
pnpm install --frozen-lockfile

# Verify and synchronize shared contract types
pnpm web:contracts

# Start Next.js development server on port 3000
pnpm web:dev
```
> [!TIP]
> Open your browser at `http://localhost:3000`. The Next.js development server automatically proxies same-origin `/api/v1/*` calls to the local simulator at `http://127.0.0.1:8000`.

#### 4. Verify Explorer readiness

On macOS or Linux, `bash scripts/start_explorer.sh` starts the web app and
simulator together on dedicated loopback ports 3100 and 8100. After G6
passes preflight, open the Explorer URL printed in the terminal. Ctrl+C
stops the pair. Install workspace dependencies first.

Run `python scripts/verify_correctness_http.py --preflight-only --web http://127.0.0.1:3000 --backend http://127.0.0.1:8000`
from the repository root. It checks both services, confirms the G6 capability
catalog, and evaluates a deterministic synthetic fixture through Next.js.

If health passes and G6 returns 404, check which checkout the simulator
process was started from. When using different simulator ports, set
`SIMULATOR_INTERNAL_ORIGIN` on the Next.js server before starting it. Refresh
Explorer's synthetic assessment availability after a successful preflight.

The globe's color map comes from [NASA SVS's CGI Moon Kit](https://svs.gsfc.nasa.gov/4720/),
credited to NASA/GSFC and the Lunar Reconnaissance Orbiter Camera team. The
color map provides visual context. Terrain, landing, and simulation results
carry separate evidence and capability labels.

---

<div align="center">
  <h2>Validation & Quality Gates</h2>
</div>

Aurora enforces an exhaustive, multi-tier quality gate across both Python and Node.js ecosystems on every commit and pull request.

<div align="center">

```mermaid
flowchart LR
    Commit["Git Commit / PR"] --> FastCheck["Tier 1: Preflight Policy\n(check_repository_policy.py)"]
    FastCheck --> PyCheck["Tier 2: Python Simulator\n(Ruff Lint + Format + Pytest)"]
    FastCheck --> WebCheck["Tier 3: Web Client\n(Contracts + ESLint + TSC + Vitest)"]
    PyCheck --> Matrix["Tier 4: Dual-OS Matrix\n(Ubuntu 24.04 + Windows 2025)"]
    WebCheck --> Matrix
    Matrix --> CodeQL["Tier 5: Security Scanning\n(GitHub CodeQL + CodeRabbit AI)"]
    CodeQL --> Green["✅ All Quality Checks Pass"]
```

</div>

### Local Verification Commands

Run the full local verification suite before submitting any branch:

```powershell
# 1. Enforce repository data quarantine policy (zero raster/kernel leaks)
uv run python scripts/check_repository_policy.py

# 2. Check Git whitespace compliance
git diff --check

# 3. Simulator backend checks (from services/simulator)
Push-Location services/simulator
uv lock --check
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest -ra
Pop-Location

# 4. Web client checks (from repository root)
pnpm contracts:check
pnpm web:contracts
pnpm web:lint
pnpm web:typecheck
pnpm web:test
pnpm web:build
```

### Continuous Integration (CI) Matrix

Every push and PR to `main` triggers GitHub Actions workflows matching the local quality gates:

| Workflow Job | Environment | Tooling & Versions | Scope |
|---|---|---|---|
| **Web Quality** | `ubuntu-24.04` | Node `24.15.0`, pnpm `9.15.4` | `web:contracts`, `web:lint`, `web:typecheck`, `web:test`, `web:build` |
| **Simulator Quality (Ubuntu)** | `ubuntu-24.04` | Python `3.12`, uv `0.5.14` | Data policy, Ruff lint/format, full Pytest test suite |
| **Simulator Quality (Windows)** | `windows-2025` | Python `3.12`, uv `0.5.14` | Windows cross-platform compatibility, path normalization, Pytest |
| **CodeQL Analysis** | `ubuntu-latest` | GitHub Advanced Security | Automated static analysis for Python and TypeScript/JavaScript |
| **CodeRabbit AI Review** | Cloud Runner | Automated AI Reviewer | Forensic PR audit, contractual compliance, documentation alignment |

---

<div align="center">
  <h2>Project Structure</h2>
</div>

```
Alice-In-Orbitland/
├── .github/
│   └── workflows/
│       ├── codeql.yml                 # Automated security scanning pipeline
│       └── quality.yml                # Dual-OS Core CI quality pipeline
├── apps/
│   └── web/                           # Next.js 16 Mission Configuration Client
│       ├── src/
│       │   ├── app/                   # App Router pages, layout, and test suites
│       │   ├── generated/             # Auto-generated TypeScript types from JSON Schema
│       │   └── lib/                   # IANA civil time engine, API proxy, and validation
│       ├── scripts/                   # Contract generation scripts
│       ├── package.json               # Web dependencies and scripts
│       ├── tsconfig.json              # Strict TypeScript configuration
│       └── vitest.config.ts           # Vitest testing configuration
├── assets/
│   └── aurora-full-transparent.svg    # Project visual identity and branding
├── data/                              # Quarantined local storage (strictly gitignored)
│   ├── raw/                           # Raw NASA LOLA GDR/EDR rasters
│   ├── normalized/                    # Preprocessed and resampled GeoTIFFs
│   ├── derived/                       # Derived slope, roughness, and horizon products
│   └── kernels/                       # Quarantined NAIF SPICE ephemeris kernels
├── docs/                              # Authoritative scientific and engineering specifications
│   ├── architecture/                  # Architectural specs (Horizon, Terrain, Time Model)
│   ├── data/                          # LOLA dataset assessments, multi-scale specs, quarantine
│   ├── engineering/                   # D1 milestone register, acceptance packages, CI/CD audits
│   ├── COORDINATE_AND_TIME_CONVENTIONS.md
│   ├── DECISION_LOG.md                # Authoritative architectural decision log (D-001–D-024)
│   ├── DEVELOPMENT_GUIDE.md           # Engineering guidelines and review workflows
│   ├── LIMITATIONS_AND_ASSUMPTIONS.md # Explicit scientific limitations register
│   └── README.md                      # Engineering documentation master index
├── packages/
│   └── shared-contracts/              # Monorepo shared contract catalog
│       ├── consumer-fixtures/         # Executable contract consumer fixtures
│       ├── schemas/                   # Canonical simulator-api-v1.json schema
│       └── README.md                  # Contract governance documentation
├── scripts/
│   ├── check_repository_policy.py     # Automated data quarantine and binary format sentinel
│   └── export_simulator_contract_schema.py # Pydantic-to-JSON-Schema deterministic exporter
├── services/
│   └── simulator/                     # Python 3.12 FastAPI Scientific Simulator Service
│       ├── src/
│       │   └── simulator/
│       │       ├── api/               # FastAPI routing, app initialization, error handlers
│       │       ├── data_validation/   # GeoTIFF/BigTIFF metadata, integrity, manifest registry
│       │       ├── ephemeris/         # SPICE bridge, custody governance, dormant namespace
│       │       ├── horizon/           # Spherical terrain horizon raycaster & azimuth sampler
│       │       ├── terrain_statistics/# Slope, roughness, and variance distribution engine
│       │       └── contracts.py       # Canonical Pydantic v2 domain & API schemas
│       ├── tests/                     # 880+ unit, integration, and property test suites
│       ├── pyproject.toml             # Pinned simulator dependencies and Ruff config
│       └── uv.lock                    # Cryptographically locked Python dependency tree
├── package.json                       # Monorepo root scripts and pnpm workspace config
├── pnpm-lock.yaml                     # Pinned Node.js dependency lockfile
└── README.md                          # Master project documentation
```

---

<div align="center">
  <h2>Technology Stack</h2>
</div>

<div align="center">

| Subsystem | Technology | Version | Purpose & Rationale |
|---|---|---|---|
| **Mission Console UI** | [Next.js](https://nextjs.org/) | `16.4.5` | React 19 App Router with server-side proxying and fast static compilation |
| **UI Library** | [React](https://react.dev/) | `19.3.1` | Concurrent rendering, reactive mission state management |
| **Type Safety** | [TypeScript](https://www.typescriptlang.org/) | `5.9.3` | End-to-end type safety aligned with JSON Schema contracts |
| **Temporal Engine** | [@js-joda/core](https://js-joda.github.io/js-joda/) | `6.3.2` | Immutable, ISO-compliant civil and UTC time representation |
| **Timezone Database** | [@js-joda/timezone](https://js-joda.github.io/js-joda/) | `3.2.1` | Complete compiled IANA timezone rules for ambiguity-free civil-time display |
| **Web Testing** | [Vitest](https://vitest.dev/) | `5.1.0` | Ultra-fast unit testing with jsdom browser environment simulation |
| **Scientific API** | [FastAPI](https://fastapi.tiangolo.com/) | `0.115.6` | High-throughput asynchronous REST API with automatic OpenAPI generation |
| **Schema Serialization** | [Pydantic](https://docs.pydantic.dev/) | `2.10.4` | Canonical validation, strict typing, and JSON Schema export |
| **ASGI Web Server** | [Uvicorn](https://www.uvicorn.org/) | `0.34.0` | Production-grade asynchronous server implementation |
| **Raster GIS Processing** | [Rasterio](https://rasterio.readthedocs.io/) | `1.4.3` | GDAL-backed GeoTIFF and BigTIFF header inspection, georeferencing |
| **Ephemerides & Geometry** | [SpiceyPy](https://spiceypy.readthedocs.io/) | `8.3.0` | Official Python binding for NASA NAIF CSPICE Toolkit (N0067) |
| **Package Management** | [uv](https://github.com/astral-sh/uv) | `0.5.14+` | Blazing-fast virtualenv creation, locking, and cross-platform resolution |
| **Python Tooling** | [Ruff](https://docs.astral.sh/ruff/) | `0.17.3` | Extremely fast Python linter and code formatter |
| **Backend Testing** | [Pytest](https://docs.pytest.org/) | `8.3.4` | Robust testing framework with parameterized fixture execution |
| **Monorepo Manager** | [pnpm](https://pnpm.io/) | `9.15.4` | Hardlinked workspace packages, zero duplicate dependencies |

</div>

---

<div align="center">
  <h2>Documentation</h2>
</div>

Aurora maintains an extensive, evidence-backed documentation corpus in [`docs/`](docs/README.md). Every architectural decision, data restriction, and mathematical derivation is tracked:

<div align="center">

| Category | Authoritative Document | Focus & Content |
|---|---|---|
| **Core Entrypoint** | [**Documentation Index**](docs/README.md) | Central engineering documentation index and status vocabulary |
| **Engineering Guide** | [**Development Guide**](docs/DEVELOPMENT_GUIDE.md) | Local environment setup, test commands, and contract change procedures |
| **Decision History** | [**Decision Log**](docs/DECISION_LOG.md) | Evidence-backed architectural decisions from D-001 through D-024 |
| **Coordinates & Frames** | [**Coordinate & Time Conventions**](docs/COORDINATE_AND_TIME_CONVENTIONS.md) | Moon Principal Axes (`MOON_PA`), Mean Earth (`MOON_ME`), SEZ, and UTC-to-ET conversions |
| **Limitations & Reality** | [**Limitations & Assumptions**](docs/LIMITATIONS_AND_ASSUMPTIONS.md) | Authoritative register of known limitations, assumptions, and scientific blockers |
| **Mathematics & Physics** | [**Mathematical Methodology**](docs/MATHEMATICAL_METHODOLOGY.md) | Formal derivations for spherical horizon elevation, raycasting, and uncertainty propagation |
| **Scientific Specs** | [**Scientific Specification**](docs/SCIENTIFIC_SPECIFICATION.md) | Functional requirements for solar illumination, Earth visibility, and thermal regimes |
| **Implementation Gaps** | [**Scientific Gaps & Priorities**](docs/SCIENTIFIC_GAPS_AND_IMPLEMENTATION_PRIORITIES.md) | Detailed analysis of scientific gaps and phased implementation roadmap |
| **Milestone Tracking** | [**D1 Milestone Register**](docs/engineering/D1_MILESTONE_REGISTER.md) | Evidence-backed implementation state of D1-01 through D1-05 deliverables |
| **Ephemeris Governance** | [**D1-02 Acceptance Decision Package**](docs/engineering/D1_02_ACCEPTANCE_DECISION_PACKAGE.md) | Two-person review model, reference execution criteria, and custody governance |
| **Operational Boundary** | [**D1-02 Operational Boundary**](docs/engineering/D1_02_OPERATIONAL_BOUNDARY.md) | Fail-closed runtime containment, dormant snapshot namespace, and custody evidence |
| **Terrain Architecture** | [**Multi-Scale Terrain Architecture**](docs/data/MULTI_SCALE_TERRAIN_ARCHITECTURE.md) | Three-scale DEM pyramid: 5 m near-field, 80 m regional, and 240 m distant horizon |
| **Raster Validation** | [**Terrain Validation Architecture**](docs/engineering/TERRAIN_VALIDATION_ARCHITECTURE.md) | GeoTIFF / BigTIFF metadata verification, synthetic fixtures, and local manifest schema |
| **Horizon Raycaster** | [**Terrain Horizon Model**](docs/architecture/TERRAIN_HORIZON_MODEL.md) | Topocentric spherical horizon raycasting model and azimuth sampling contracts |
| **Terrain Statistics** | [**Terrain Statistics Model**](docs/architecture/TERRAIN_STATISTICS_MODEL.md) | Micro-slope, aspect, elevation variance, and roughness mathematical models |
| **Client Time Model** | [**API Contract & Client Time Model**](docs/architecture/API_CONTRACT_AND_CLIENT_TIME_MODEL.md) | Strict UTC compute boundary vs IANA civil client-time presentation |
| **Data Quarantine** | [**Data Distribution Architecture**](docs/data/DATA_DISTRIBUTION_ARCHITECTURE.md) | Strict quarantine policy, NASA LOLA redistribution boundaries, and sentinel guard |
| **CI/CD Quality** | [**CI/CD Architecture**](docs/engineering/CI_CD_ARCHITECTURE.md) | Automated GitHub Actions quality gates, branch protections, and security scans |

</div>

---

<div align="center">
  <h2>Data Governance & Quarantine Policy</h2>
</div>

### Why Are Planetary Rasters and Kernels Quarantined?

The National Aeronautics and Space Administration (NASA) Planetary Data System (PDS) provides open scientific data products, including Lunar Orbiter Laser Altimeter (LOLA) digital elevation models. However, redistributing raw, multi-gigabyte raster archives, derived GeoTIFF mosaics, or binary SPICE kernels via public GitHub repositories creates serious licensing ambiguities, repository bloat, and uncontrolled data provenance risks (Decisions `D-010`, `D-013`, `D-016`).

### The Quarantine Guarantee

1. **Zero Proprietary/NASA Rasters Committed**: The repository contains documentation, manifests, structural schemas, and synthetic test fixtures only—**never** raw or derived NASA/LOLA DEM rasters or binary SPICE kernels (`.bsp`, `.bc`, `.tls`, `.tpc`).
2. **Automated Enforcement**: Every pull request runs [`scripts/check_repository_policy.py`](scripts/check_repository_policy.py). Any commit containing protected directories (`data/raw/`, `data/normalized/`, `data/derived/`, `data/kernels/`), prohibited scientific binary extensions, Git LFS pointers, symlinks, or files exceeding 1 MiB is automatically rejected.
3. **Local Private Staging**: Contributors wishing to run local simulations with real datasets must ingest them into private local storage following the manifest schemas defined in [`docs/engineering/TERRAIN_DATASET_MANIFEST_SCHEMA.md`](docs/engineering/TERRAIN_DATASET_MANIFEST_SCHEMA.md).

---

<div align="center">
  <h2>Contributors & Governance</h2>
</div>

Aurora is developed by **Team Alice in Orbitland** under a **Two-Person Engineering Governance Model** ensuring cross-verification across orbital mechanics, scientific data ingestion, and mission interface engineering.

<div align="center">

### Core Engineering Team

| Contributor | Role & Responsibilities | GitHub Profile |
|---|---|:---:|
| **Vicky Patel** | **Lead Systems Architect & Governance Lead**<br />Monorepo architecture, SPICE custody governance, fail-closed state machines, API contracts, CI/CD hardening, and Next.js mission console. | [@TheVicky1](https://github.com/TheVicky1) |
| **Harshita** | **Scientific Simulation & Terrain Specialist**<br />Topographic horizon raycasting, multi-scale DEM validation, terrain statistics, slope/roughness modeling, and uncertainty propagation. | [@Harshita](https://github.com) |

</div>

### Scientific & Institutional Acknowledgments

- **NASA Space Apps Challenge 2026**: For the inspiring challenge framework focused on lunar environmental characterization.
- **NASA NAIF Team (JPL)**: For the CSPICE Toolkit and planetary ephemeris kernel documentation.
- **LRO LOLA Science Team**: For the groundbreaking lunar topography and South Pole altimetry datasets.

---

<div align="center">
  <h2>License</h2>
</div>

This project is open-source software licensed under the **[MIT License](https://opensource.org/licenses/MIT)**.

```
MIT License

Copyright (c) 2026 Vicky Patel, Harshita, and Team Alice in Orbitland (Aurora Contributors)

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
> **Research & Prototype Disclaimer**: Aurora is an academic and competitive engineering prototype developed by Team Alice in Orbitland for the NASA Space Apps Challenge 2026. It is **not** certified by NASA, ESA, or any aerospace flight authority for operational spaceflight navigation or mission-critical lunar descent operations.

---

<div align="center">

**Precision. Integrity. Scientific Truth.**

[⬆ Back to top](#top)

</div>
