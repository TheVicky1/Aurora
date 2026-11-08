# Shared contracts

Python/Pydantic models in `services/simulator/src/simulator/contracts.py` are the
canonical contract. `simulator-api-v1.schema.json` is a deterministic JSON Schema
catalog generated from those models; it is not hand edited.

From `services/simulator`, regenerate it with:

```powershell
uv run python ../../scripts/export_simulator_contract_schema.py
```

`services/simulator/tests/test_contract_export.py` fails if the committed artifact
drifts from the canonical models. The `fixtures/` directory contains synthetic,
validated payload examples for client work. The dependency-free TypeScript fixture
imports and checks the generated schema rather than copying models. Run it with
`npm run contracts:check`; Core CI runs the same Node 24 command. D3-03 generates
its client types from this artifact and validates request and availability payloads
at runtime.

The schema catalog names payload models but is not itself an HTTP payload. Clients
must submit `start_time_utc` as an offset-aware UTC ISO 8601 value (`Z` or `+00:00`)
and must not represent unavailable science as a calculated result.
