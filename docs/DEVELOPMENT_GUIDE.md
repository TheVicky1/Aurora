# Development guide

## Toolchain

- Python 3.12.x managed by `uv`; application dependencies are pinned in `services/simulator/pyproject.toml`.
- Node 22–24 with pnpm 9 for the future web client. The current host has Node 24.15.0 but pnpm could not resolve the registry during inspection.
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
uv run uvicorn simulator.api.main:app --reload
```

Use a feature branch. Do not force-push or reset shared work. Each PR states affected contracts, data dependencies, scientific assumptions, test commands/results, limitations, and follow-ups. Commit no raw data, generated products, kernels, `.env`, or credentials.

Use branch names such as `data/site01-ingestion`, `science/horizon-fixtures`, `app/mission-inputs`, `docs/crs-spec`, or `chore/ci-foundation`. Use conventional, descriptive commit prefixes: `feat:`, `fix:`, `docs:`, `test:`, `ci:`, `data:`, or `chore:`. GitHub-side required review/status checks are recommendations until configured as described in `docs/engineering/GITHUB_BRANCH_PROTECTION.md`.

## Contract change procedure

1. Update the scientific specification and parameter catalogue.
2. Add a decision-log entry describing compatibility and migration impact.
3. Update canonical Pydantic models and tests.
4. Obtain review from each owner whose module consumes the contract.

Mock fixtures must be labelled synthetic and may never be represented as scientific output.
