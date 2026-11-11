# AURORA — GATE G1 ARCHITECTURE OVERVIEW
## High-Precision Lunar Coordinate, Vertical Datum, NASA Data Ingestion & SPICE Subsystem Architecture

### Executive Summary

Aurora is a high-precision lunar landing site environmental assessment system designed to evaluate extreme polar terrain hazards, horizon mask angles, continuous solar illumination windows, and Direct-to-Earth (DTE) communication visibility for the Moon's south polar region.

Following the formal approval of **Gate G0** (NASA Dataset Selection and Provenance Research) by the Project Owner, this document defines the overarching **Gate G1 System Architecture**. The objective of G1 is to establish the architectural, spatial-reference, astrodynamic, and data-engineering foundations required to transition Aurora from synthetic-only engineering (M1–M2.5) to controlled real NASA data integration (M3).

This document serves as the master architectural index and system specification, governing seven specialized architecture subsystems:
1. **[`DATA_ACQUISITION_ARCHITECTURE.md`](./DATA_ACQUISITION_ARCHITECTURE.md)** (Subsystem A)
2. **[`DATA_STORAGE_AND_VERSIONING_DESIGN.md`](./DATA_STORAGE_AND_VERSIONING_DESIGN.md)** (Subsystem B)
3. **[`LUNAR_COORDINATE_AND_DATUM_ARCHITECTURE.md`](./LUNAR_COORDINATE_AND_DATUM_ARCHITECTURE.md)** (Subsystem C)
4. **[`SPICE_INTEGRATION_ARCHITECTURE.md`](./SPICE_INTEGRATION_ARCHITECTURE.md)** (Subsystem D)
5. **[`TERRAIN_MULTI_SCALE_ARCHITECTURE.md`](./TERRAIN_MULTI_SCALE_ARCHITECTURE.md)** (Subsystem E)
6. **[`DATA_PROVENANCE_AND_VALIDATION_ARCHITECTURE.md`](./DATA_PROVENANCE_AND_VALIDATION_ARCHITECTURE.md)** (Subsystem F)
7. **[`G1_ARCHITECTURE_DECISION_REGISTER.md`](./G1_ARCHITECTURE_DECISION_REGISTER.md)** (Decision Register)

```mermaid
flowchart TD
    subgraph Gate_G1 ["Gate G1: System Architecture Blueprint"]
        G1_OV["G1 Architecture Overview<br/>(Master Blueprint)"]
        
        G1_OV --> A["A: Data Acquisition Architecture<br/>(NASA PDS / PGDA / ODE / NAIF)"]
        G1_OV --> B["B: Data Storage & Versioning Design<br/>(Raw / Snapshot / Normalized / Derived)"]
        G1_OV --> C["C: Lunar Coordinate & Datum Architecture<br/>(MOON_ME / MOON_PA / Tangent Plane)"]
        G1_OV --> D["D: SPICE Subsystem Architecture<br/>(Candidate Kernels / Ephemeris Time)"]
        G1_OV --> E["E: Multi-Scale Terrain Architecture<br/>(T1 NAC & P104 & P81 / T2 P90 & P78 / T3 P90)"]
        G1_OV --> F["F: Provenance & Validation Architecture<br/>(Lineage Graph / 5-Tier Verification)"]
        G1_OV --> R["G1 Architecture Decision Register<br/>(Owner Approval Interface)"]
    end
    
    subgraph Approved_Roadmap ["Authoritative Milestone M3 Gate Sequence"]
        G0["Gate G0: NASA Dataset Selection & Provenance (APPROVED)"]
        G1["Gate G1: Coordinate, Datum & Ingestion Architecture (ACTIVE)"]
        G2["Gate G2: Data Governance & Acquisition Approval"]
        G3["Gate G3: Real Terrain Provider & Multi-Scale Integration"]
        G4["Gate G4: SPICE & Geometry Correctness"]
        G5["Gate G5: Secondary Dataset & Feature Definitions"]
        G6["Gate G6: Scientific Validation"]
        G7["Gate G7: Public API / Application Activation"]
        
        G0 --> G1 --> G2 --> G3 --> G4 --> G5 --> G6 --> G7
    end
```

---

### 1. Mandatory Operational Boundaries

In strict compliance with project governance and engineering protocol:
1. **Architecture Only**: This package defines design specifications, interfaces, schemas, and mathematical foundations. It contains zero production code implementations.
2. **Contract Preservation**: Shared contracts in `packages/shared-contracts` and `services/simulator/src/simulator/contracts.py` remain **unmodified** throughout Gate G1. Contract migrations are formally proposed for future Project Owner sign-off.
3. **Fail-Closed API Governance**: Public simulation APIs remain fail-closed (`HTTP 503 CapabilityUnavailableResponse`) until Gate G7 activation.
4. **Data Quarantine**: Large NASA raster payloads (>1 MB) are strictly forbidden from Git tracking. Local development relies on quarantined staging directories governed by `scripts/check_repository_policy.py`.
5. **NASA-Only Provenance**: Data inputs are strictly restricted to official NASA missions (LRO LOLA, LRO LROC, NAIF SPICE). Foreign and unverified third-party datasets are excluded.
6. **Authoritative Roadmap Preservation**: Gate definitions and responsibilities conform strictly to the project owner's approved baseline (G0 through G7). No gate titles or scopes are reassigned.

---

### 2. Authoritative Milestone M3 Roadmap (G0–G7)

The official sequence of gates governing the real-data transition is formally defined as follows:

| Gate | Title | Core Responsibility | Status |
| :--- | :--- | :--- | :--- |
| **Gate G0** | NASA Dataset Selection & Provenance | Forensic research, dataset selection, candidate coverage audit, clone deferral. | **APPROVED** |
| **Gate G1** | Coordinate, Datum & Ingestion Architecture | Canonical spatial reference, vertical datum, custom lunar projection, SPICE & multi-scale design. | **ACTIVE (Under Review)** |
| **Gate G2** | Data Governance & Acquisition Approval | Formal acquisition authorization, crawler policy verification, and payload staging governance. | Pending G1 Approval |
| **Gate G3** | Real Terrain Provider & Multi-Scale Integration | Implementation of multi-tier terrain engine, Polar Stereographic raster reader, and seam validation suite. | Scheduled |
| **Gate G4** | SPICE & Geometry Correctness | Implementation of cross-platform SPICE engine, Horizons ephemeris validation, and SEZ vector math. | Scheduled |
| **Gate G5** | Secondary Dataset & Feature Definitions | Illumination context (Product 69), Diviner thermal layers, and PSR feature mapping. | Scheduled |
| **Gate G6** | Scientific Validation | Empirical validation against published NASA benchmarks (Mazarico et al. 2011, GSFC polar maps). | Scheduled |
| **Gate G7** | Public API / Application Activation | Opening public simulation endpoints, client integration, and candidate comparison UI delivery. | Scheduled |

---

### 3. Existing System Inspection (M1–M2.5 Baseline)

An exhaustive forensic inspection of the active repository (`main` branch) establishes the current state of Aurora:

#### 3.1 Services & Packages
- **`services/simulator`**: Python 3.12 / FastAPI service hosting core computation.
  - `simulator.contracts`: Strict Pydantic domain models enforcing finite numerics, explicit UTC ISO 8601 timestamps, and `MOON_ME` coordinates.
  - `simulator.horizon`: Spherical horizon engine implementing small-angle stable haversine angular separation, spherical bearing, and apparent elevation angles over an idealized $1,737,400\text{ m}$ reference sphere.
  - `simulator.terrain_adapter`: Synthetic terrain provider (`RegisteredRasterTerrainProvider`) reading verified, request-local synthetic GeoTIFF snapshots (`SYNTHETIC_COORDINATE_MODEL`) with lease management and SHA-256 verification.
  - `simulator.candidate_analysis`: M2 multi-candidate batch orchestration, statistical aggregation, and $O(N^2)$ pairwise comparison matrices with deterministic tie-breaking and directional filtering.
  - `simulator.ephemeris`: Dormant POSIX-only SPICE runner infrastructure (D1-02), isolated from runtime execution.
- **`packages/shared-contracts`**: JSON Schema catalog (`simulator-api-v1.schema.json`) automatically exported from Pydantic models. Non-Python consumers validate against this schema.
- **`apps/web`**: Next.js 16.4 / React 19 UI with `@js-joda/core` client-side time conversion and Ajv contract validation.

#### 3.2 Reusable Components
1. **`TerrainRayProvider` Protocol**: The clean abstract interface in [`services/simulator/src/simulator/horizon/models.py`](file:///c:/Users/Vicky%20Patel/Desktop/1st%20Year/Alice-In-Orbitland/services/simulator/src/simulator/horizon/models.py#L98-L108) decouples terrain retrieval from ray-marching. This permits drop-in replacement of the synthetic adapter with the real multi-scale terrain engine without refactoring ray-marching logic.
2. **Snapshot & Lease Verification Pattern**: The request-scoped lease and checksum verification lifecycle in [`services/simulator/src/simulator/terrain_adapter/snapshot.py`](file:///c:/Users/Vicky%20Patel/Desktop/1st%20Year/Alice-In-Orbitland/services/simulator/src/simulator/terrain_adapter/snapshot.py) provides a thread-safe, verifiable template for leasing real NASA raster windows.
3. **Multi-Candidate Batch Orchestration & Comparison Matrix**: The candidate validation, aggregation, and comparison engine built in M2.1–M2.5 operates independently of terrain provenance and is fully reusable for real lunar landing sites.
4. **Fail-Closed Capability Protocol**: The structured `CapabilityUnavailableResponse` envelope enables safe, incremental backend deployment while preventing misleading or unvalidated scientific conclusions from reaching end users.

#### 3.3 Existing System Limitations & Architectural Scope
| System Component | Current Baseline (M1–M2.5) | Proposed G1 Architecture | Target Gate |
| :--- | :--- | :--- | :--- |
| **Spatial Projection** | Planar degree-to-pixel mapping | Provisional Custom Lunar Polar Stereographic (`Lunar_Polar_Stereographic_South_Pole`) | Gate G3 |
| **Vertical Reference** | Non-negative height above sphere ($h \ge 0$) | Decoupled signed terrain ($h_{\text{terrain}} \in \mathbb{R}$) & mast ($h_{\text{mast}} \ge 0$) | Gate G1 (Design), G3 (Code) |
| **Terrain Provider** | Single synthetic equirectangular GeoTIFF | Concentric 3-Tier Multi-Scale Engine (T1 NAC/P104/P81, T2 P90/P78, T3 P90) | Gate G3 |
| **Ephemeris Engine** | Dormant POSIX runner (inactive) | Cross-platform CSPICE / SpiceyPy engine with candidate DE421 kernel pool | Gate G4 |
| **Data Ingestion** | Local static fixtures | Automated multi-source streaming adapters (PGDA, PDS, ODE) | Gate G2 / G3 |
| **Horizon Solver** | Spherical tangent ray-marcher | Topographic line-of-sight ray-marcher with cosine seam blending | Gate G3 |
| **API Boundary** | HTTP 503 fail-closed | Retained fail-closed until Gate G6 scientific validation passes | Gate G7 |

---

### 4. Subsystem Architectural Summaries

#### Subsystem A: NASA Data Acquisition (`DATA_ACQUISITION_ARCHITECTURE.md`)
Defines the client adapter architecture for interacting with heterogeneous NASA archives. It establishes source-specific discovery, metadata parsing, chunked HTTP Range streaming, exponential backoff, rate limiting, atomic staging, and SHA-256 verification across NASA PDS, Lunar ODE, GSFC PGDA, LROC archive, and NAIF SPICE servers. Supports all G0-approved datasets including Products 104, 78, 81, 90, 69, and LROC NAC DTMs.

#### Subsystem B: Data Storage & Lifecycle (`DATA_STORAGE_AND_VERSIONING_DESIGN.md`)
Establishes a seven-layer immutable storage hierarchy (`raw`, `snapshots`, `normalized`, `derived`, `runtime`, `manifests`, `scratch`). Implements content-addressable storage (CAS), strict version pinning, LRU memory-mapped tile caching, automatic garbage collection, and complete cryptographic provenance tracing from raw bytes to derived rays.

#### Subsystem C: Lunar Coordinate & Datum Architecture (`LUNAR_COORDINATE_AND_DATUM_ARCHITECTURE.md`)
Formulates the mathematical foundation of lunar spatial references:
- Rejects inappropriate Earth EPSG codes (such as EPSG:3032).
- Defines a **provisional custom Lunar Polar Stereographic Projected CRS** (`Lunar_Polar_Stereographic_South_Pole`, $R_{\text{ref}} = 1,737,400.0\text{ m}$, $\phi_0 = -90^\circ$, $\lambda_0 = 0^\circ$, Variant A pole-scaled $k_0 = 1.0$, or Variant B off-pole $\phi_{\text{ts}}$), pending Gate G3 control-point verification against NASA product labels and geotransforms.
- Audits source-declared latitude conventions (planetocentric vs planetographic), noting that while mathematically equal under a spherical model ($f=0$), source declarations must be explicitly preserved.
- Establishes the lunar center of mass (SPICE body 301) as the physical origin concentric with the reference sphere datum, without asserting hard-coded global lower/upper elevation bounds.
- Decouples signed terrain elevation ($h_{\text{terrain}} \in \mathbb{R}$) from non-negative observer mast height ($h_{\text{mast}} \ge 0$ measured along local radial outward zenith).
- Specifies rigorous SPICE frame rotations between `MOON_ME` and `MOON_PA`.

#### Subsystem D: SPICE Astrodynamics Subsystem (`SPICE_INTEGRATION_ARCHITECTURE.md`)
Architects a cross-platform (Windows, Linux, macOS) CSPICE/SpiceyPy astrodynamics subsystem:
- Evaluates the **candidate DE421 kernel baseline** (`naif0012.tls`, `moon_080317.tf`, `moon_pa_de421_1900-2050.bpc`, `de421.bsp`) across the 2026–2035 mission window, noting that production approval is deferred to Gate G4 validation.
- Defines frame associations (`31006` MOON_ME, `31007` MOON_PA, `301` Moon CoM).
- Replaces fixed arbitrary Horizons tolerances with **output-specific, application-justified validation tolerances** (e.g. $\le 0.005^\circ$ for solar elevation, $\le 0.01^\circ$ for azimuth and Earth angles, $\le 10\text{ m}$ for range).
- Specifies thread-safe process-isolated execution and UTC-to-ET time conversion.

#### Subsystem E: Multi-Scale Terrain Subsystem (`TERRAIN_MULTI_SCALE_ARCHITECTURE.md`)
Designs the concentric three-tier topography engine, properly allocating all G0-approved sources:
- **Tier 1 (Near-Field, $0\text{--}5\text{ km}$)**: LROC NAC Stereo DTMs ($3.5\text{ m}$), LOLA/LROC Shape-from-Shading SDEMs (**Product 104**, $5\text{ m}$ for selected Artemis regions), and LOLA South Pole Mosaic (Product 81, $5\text{ m}$, strictly south of $-87.5^\circ$).
- **Tier 2 (Regional, $5\text{--}25\text{ km}$)**: LOLA Regional Polar DEM (Product 90 `80S_40M`, $40\text{ m}$) and LOLA Targeted Site DEMs (**Product 78**, $20\text{ m}$).
- **Tier 3 (Far-Field, $25\text{--}120\text{ km}$)**: LOLA Polar DEM (Product 90 `60S_120M`, $120\text{ m}$).
- **Nominal Spacing vs. Resolving Power**: Explicitly distinguishes grid cell spacing from independent physical resolution.
- **LDEC Semantics**: Retains LDEC strictly as an observation-support indicator (laser return count), never as a standalone binary interpolation flag.
- **Continuity Protocol**: Governs multi-scale grid transitions via the 6-step Gate G3 seam validation suite.

#### Subsystem F: Provenance & Scientific Validation (`DATA_PROVENANCE_AND_VALIDATION_ARCHITECTURE.md`)
Specifies an end-to-end provenance graph linking every horizon calculation to its constituent NASA files, processing parameters, and SPICE kernels via immutable JSON receipts. Defines a strict five-tier verification hierarchy separating software correctness and data integrity from genuine scientific validation against independent NASA benchmarks in Gate G6.

#### Architecture Decision Register (`G1_ARCHITECTURE_DECISION_REGISTER.md`)
Formally documents fourteen critical architectural decisions (G1-01 through G1-14) covering custom CRS definitions, datum decoupling, candidate kernel evaluation, storage hierarchies, multi-scale blending, Product 78 clone deferral constraints, and API governance.

---

### 5. Architectural Readiness Statement

This revised Gate G1 Architecture package incorporates all forensic rectifications, restores the agreed roadmap, correctly models lunar map projections, allocates all approved NASA products, and refines quality indicators.

**GATE G1 ARCHITECTURE DESIGN IS READY FOR PROJECT OWNER REVIEW.**
