# Development guide

Read [the documentation index](README.md), [D1 milestone register](engineering/D1_MILESTONE_REGISTER.md), and [limitations register](LIMITATIONS_AND_ASSUMPTIONS.md) before changing scientific or data code.

## Toolchain

- Python 3.12.x managed by `uv`; application dependencies are pinned in `services/simulator/pyproject.toml`.
- Node 22.22.2–24 with pnpm 9 for the web client and TypeScript contract check. The minimum reflects the locked lint, test, and browser-simulation toolchain; the current host has Node 24.15.0.
- Ruff and pytest are the service checks. GitHub Actions reproduces those checks on Python 3.12.

## Commands

```powershell
uv venv --python 3.12
uv sync --project services/simulator --extra dev
Push-Location services/simulator
uv lock --check
uv run python ../../scripts/check_repository_policy.py
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest
uv run uvicorn --app-dir src simulator.api.main:app --reload
```

The CI-pinned tool uses `uv 0.5.14`; CI itself runs `uv sync --locked --extra dev` from `services/simulator`. Run the same locked command before dependency-related changes.

The D3-03 web client is a pnpm workspace package. Start the simulator with the
command above, then from the repository root use `pnpm install --frozen-lockfile`
and `pnpm web:dev`. The Next.js development server proxies same-origin
`/api/v1/*` requests to `http://127.0.0.1:8000` by default. Set the server-only
`SIMULATOR_INTERNAL_ORIGIN` when the local simulator uses a different origin.
Then run `pnpm web:contracts`, `pnpm web:lint`, `pnpm web:typecheck`,
`pnpm web:test`, and `pnpm web:build`. Never hand-edit the generated client
types; regenerate them from the canonical schema instead.

Use a feature branch. Do not force-push or reset shared work. Each PR states affected contracts, data dependencies, scientific assumptions, test commands/results, limitations, and follow-ups. Commit no raw data, generated products, kernels, `.env`, or credentials.

Use branch names such as `data/site01-ingestion`, `science/horizon-fixtures`, `app/mission-inputs`, `docs/crs-spec`, or `chore/ci-foundation`. Use conventional, descriptive commit prefixes: `feat:`, `fix:`, `docs:`, `test:`, `ci:`, `data:`, or `chore:`. GitHub-side required review/status checks are recommendations until configured as described in `docs/engineering/GITHUB_BRANCH_PROTECTION.md`.

## Contract change procedure

1. Update the scientific specification and parameter catalogue.
2. Add a decision-log entry describing compatibility and migration impact.
3. Update canonical Pydantic models and tests.
4. Obtain review from each owner whose module consumes the contract.

Mock fixtures must be labelled synthetic and may never be represented as scientific output.

## Component boundaries

- `data_validation` owns structural raster inspection, manifests, reports, and local registration. It does not authorize data use, acquire files, transform coordinates, or calculate horizons.
- `horizon` owns spherical sampled-horizon geometry over `TerrainRayProvider` evidence. It does not discover, open, merge, or resample rasters. Preserve its coverage, direction, provenance, and strict serialization contracts.
- `contracts` and `api` own public request/response behavior. Do not expose an unavailable scientific capability by inventing output.

For a terrain change, inspect the relevant architecture document first, add synthetic tests for a changed public contract, and update the authoritative document rather than duplicating a rule in several places. Treat `UNKNOWN`/`PARTIAL` coverage as a limitation, never as clear terrain.

## Data-governance boundary

Unapproved NASA/LOLA payloads must not be committed, uploaded to public CI artifacts, served by the API, or placed in public deployment. A successful manifest validation or registry entry is not permission to redistribute and is not scientific approval. See [data distribution architecture](data/DATA_DISTRIBUTION_ARCHITECTURE.md) and the [limitations register](LIMITATIONS_AND_ASSUMPTIONS.md).

## Intended responsibility map

These are future collaboration boundaries, not evidence that every capability is implemented:

| Area | Intended responsibility |
|---|---|
| Developer 1 | NASA data, ephemeris, coordinate transformations, and DEM pipeline |
| Developer 2 | Scientific simulation, terrain horizons, illumination, Earth visibility, communications, power, and uncertainty |
| Developer 3 | API/application, mission profiles, scoring, recommendations, scenario comparison, and frontend integration |
