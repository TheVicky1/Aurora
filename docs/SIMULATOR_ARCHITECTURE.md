# Simulator architecture

The design is a modular monolith: a TypeScript web application calls a Python FastAPI service; the service contains explicit scientific-domain adapters. It does not claim a deployed database, cache, or asynchronous job system yet.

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

```mermaid
flowchart LR
  Q[SimulationRequest] --> C[Contracts]
  C --> P[Physical modules]
  P --> U[Uncertainty / provenance]
  U --> S[Mission assessment]
  S --> O[SimulationResult]
```
