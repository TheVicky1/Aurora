# Simulator architecture

The design is a modular monolith: a TypeScript web configuration client calls a Python FastAPI service; the service contains explicit scientific-domain adapters. It does not claim a deployed database, cache, asynchronous job system, or a completed scientific-results frontend.

## Current implementation versus planned flow

Implemented today: canonical Pydantic contracts/API availability responses, `data_validation` structural raster validation plus a local in-memory registry, and a separate `horizon` package that computes a sampled spherical horizon from a caller-provided terrain-ray provider. The provider/raster bridge is deliberately not implemented.

The following diagram is an intended architecture, not a claim that ephemeris, illumination, communication, power, mission ranking, or a scientific-results interface are implemented. D3-03 implements only the validated configuration-input boundary and API-backed unavailable states.

```mermaid
flowchart TD
  U[Mission planner] --> W[Next.js web client]
  W --> A[FastAPI simulation API]
  A --> V[Input and contract validation]
  V --> E[Ephemeris adapter]
  V --> T[Terrain data adapter]
  E --> G[Sun/Earth local geometry]
  T --> H[Terrain horizon]
  G --> I[Illumination and communication]
  H --> I
  I --> M[Mission constraints and ranking]
  M --> R[Explainable result + provenance + uncertainty]
  D[(Versioned local data store)] --> E
  D --> T
  X[Reference validation] --> E
  X --> H
```

## Module boundary

`contracts` defines public inputs/outputs; `time`, `frames`, `ephemeris`, `terrain`, `horizon`, `illumination`, `communication`, `power`, `mission`, `uncertainty`, and `provenance` must consume/produce typed values only. The frontend never calls internal scientific code. Any new dataset enters through a metadata + adapter layer.

`data_validation` owns discovery-to-registration structural checks and must remain separate from `horizon`, which owns only geometric evaluation of already supplied ray evidence. See [terrain pipeline architecture](engineering/TERRAIN_PIPELINE_ARCHITECTURE.md) and [terrain horizon model](architecture/TERRAIN_HORIZON_MODEL.md).

```mermaid
flowchart LR
  Q[SimulationRequest] --> C[Contracts]
  C --> P[Physical modules]
  P --> U[Uncertainty / provenance]
  U --> S[Mission assessment]
  S --> O[SimulationResult]
```
