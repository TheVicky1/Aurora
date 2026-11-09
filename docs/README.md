# Engineering documentation index

Start here when joining the project. This index links to the authoritative record for each subject; it does not replace those records.

## What exists now

Aurora is a lunar environmental decision-support prototype developed by Team Alice in Orbitland. The implemented Python service has typed API contracts, a synthetic terrain-data validation and local registration foundation, and a synthetic/provider-driven terrain-horizon engine. It is not a flight system, a real-LOLA-validated terrain system, or a landing recommendation service.

Read [the D1 milestone register](engineering/D1_MILESTONE_REGISTER.md) for the evidence-backed implementation state of D1-01 through D1-05 and [the limitations register](LIMITATIONS_AND_ASSUMPTIONS.md) before planning work.

## Authoritative documents

| Need | Authoritative document |
|---|---|
| Project entry point and local commands | [root README](../README.md) and [development guide](DEVELOPMENT_GUIDE.md) |
| Current implementation milestones | [D1 milestone register](engineering/D1_MILESTONE_REGISTER.md) |
| Next contributor handoff: coordinate-to-visibility track | [Sara Day 01](Sara%20Day%2001.md) |
| Parallel contributor handoff: terrain statistics/uncertainty | [Harshita Day 01](Harshita%20Day%2001.md) |
| Decisions and their evidence | [decision log](DECISION_LOG.md) |
| Public simulator models and API boundary | [simulator architecture](SIMULATOR_ARCHITECTURE.md), `services/simulator/src/simulator/contracts.py`, and `services/simulator/src/simulator/api/main.py` |
| Coordinate, time, and frame conventions | [coordinate and time conventions](COORDINATE_AND_TIME_CONVENTIONS.md) |
| D1-02 remaining custody/reference decisions | [acceptance decision package](engineering/D1_02_ACCEPTANCE_DECISION_PACKAGE.md) — proposed; real use and scientific acceptance remain blocked |
| Mathematical assumptions | [mathematical methodology](MATHEMATICAL_METHODOLOGY.md), [scientific specification](SCIENTIFIC_SPECIFICATION.md), and [terrain horizon model](architecture/TERRAIN_HORIZON_MODEL.md) |
| D1-03 raster validation | [terrain validation architecture](engineering/TERRAIN_VALIDATION_ARCHITECTURE.md), [validation rules](engineering/TERRAIN_VALIDATION_RULES.md), and [synthetic fixtures](engineering/SYNTHETIC_TERRAIN_FIXTURES.md) |
| D1-04 local ingestion/registration | [terrain pipeline architecture](engineering/TERRAIN_PIPELINE_ARCHITECTURE.md), [manifest schema](engineering/TERRAIN_DATASET_MANIFEST_SCHEMA.md), and [registry](engineering/TERRAIN_DATASET_REGISTRY.md) |
| D3-01 client contract and time model | [API contract and client time model](architecture/API_CONTRACT_AND_CLIENT_TIME_MODEL.md) and [`packages/shared-contracts`](../packages/shared-contracts/README.md) |
| D1-05 horizon contract | [terrain horizon model](architecture/TERRAIN_HORIZON_MODEL.md) and `services/simulator/src/simulator/horizon/` |
| D2-04 synthetic terrain statistics | [terrain statistics model](architecture/TERRAIN_STATISTICS_MODEL.md) and `services/simulator/src/simulator/terrain_statistics/` |
| Data acquisition, provenance, and distribution | [data distribution architecture](data/DATA_DISTRIBUTION_ARCHITECTURE.md), [usage decision](data/LOLA_DATA_USAGE_AND_ATTRIBUTION.md), and [data source register](DATA_SOURCE_REGISTER.md) |
| Known limitations and blockers | [limitations register](LIMITATIONS_AND_ASSUMPTIONS.md) |
| CI/repository policy | [CI/CD architecture](engineering/CI_CD_ARCHITECTURE.md) and [development guide](DEVELOPMENT_GUIDE.md) |

## Architecture map

```text
FastAPI/API contracts
        │
        ├── planned integration → data_validation: inspect → validate → register local terrain manifests
        └── planned integration → horizon: request a validated terrain-ray provider → sampled horizon profile
```

`data_validation` does not open or serve public NASA data, and `horizon` does not discover rasters or infer coverage. A future adapter must bridge those components only after coordinate, data-permission, and scientific-acceptance gates are satisfied.

## Documentation status vocabulary

- **VERIFIED** — supported by current source, tests, or retained repository evidence.
- **PARTIALLY VERIFIED** — supported in part; stated gaps remain.
- **DOCUMENTATION GAP** — a claim or history cannot be established from repository evidence.
- **NOT VERIFIED** — no repository evidence supports implementation or validation.

Do not turn a synthetic test, a structurally valid manifest, or a public download page into a claim of real lunar accuracy, approval, or redistribution permission.
