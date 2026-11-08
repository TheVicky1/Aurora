<p align="center">
  <img src="assets/aurora-full-transparent.svg" alt="Aurora Logo" width="450">
</p>

# Alice In Orbitland

An uncertainty-aware lunar landing-site environmental assessment prototype for the NASA Space Apps Challenge 2026. It evaluates inputs and exposes a small scientific API foundation; it is **not** flight-certified or NASA-endorsed mission-planning software.

## Status

Implemented: typed FastAPI contracts and health/capability endpoints; a contract-validated mission-configuration client with global IANA civil-time handling; scientific and data-governance documentation; locked Python and web quality workflows; a synthetic-only terrain validation pipeline with typed manifests, a local registry, integrity checks, GeoTIFF/BigTIFF metadata inspection, and JSON reports; and a synthetic/provider-driven spherical terrain-horizon engine with explicit coverage, direction, provenance, uncertainty, and strict serialization contracts.

Planned: authorized real-data adapter integration, SPICE ephemerides, solar illumination, Earth/communication visibility, and landing-site suitability scoring. The horizon engine is not connected to real lunar rasters and must not be represented as real-LOLA validation.

## Layout

- `apps/web` — Next.js mission-configuration client. It sends validated inputs and renders only API-backed availability states; it performs no scientific calculation.
- `services/simulator` — FastAPI scientific API and domain code.
- `packages/shared-contracts` — JSON Schema contract exports for non-Python clients.
- `data` — ignored raw/normalized/derived products and kernels.
- `docs` — scientific source of truth, architecture, task breakdown, and decision log.

Start with the [documentation index](docs/README.md), then read the [D1 milestone register](docs/engineering/D1_MILESTONE_REGISTER.md) and [limitations register](docs/LIMITATIONS_AND_ASSUMPTIONS.md).

## Local setup

Requires Python 3.12.x and Node.js 22.22.2–24. The current development host did not have Python on `PATH` when this foundation was created.

```powershell
uv venv --python 3.12
uv sync --project services/simulator --extra dev
Push-Location services/simulator
uv run pytest
uv run uvicorn --app-dir src simulator.api.main:app --reload
```

Visit `http://127.0.0.1:8000/api/v1/health` and `/api/v1/capabilities`.

For simulator quality checks:

```powershell
Push-Location services/simulator
uv run ruff format --check .
uv run ruff check .
uv run pytest
```

## Terrain-data status

NASA/LOLA acquisition and redistribution remain **blocked** pending product-specific clarification. The repository contains documentation, manifests, and generated synthetic tests only—never NASA raster payloads, kernels, or derived DEMs. See [the data distribution architecture](docs/data/DATA_DISTRIBUTION_ARCHITECTURE.md) and [terrain pipeline documentation](docs/engineering/TERRAIN_PIPELINE_ARCHITECTURE.md).

## Safety of outputs

The API deliberately returns controlled `capability_unavailable` errors for any operation needing unloaded kernels or terrain data. It never substitutes a fabricated celestial position or terrain result.
