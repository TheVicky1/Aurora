# Web application

D3-03 provides the accessible mission-configuration interface. It consumes the
generated simulator contract and presents only API-backed capability and
unavailable states; it does not calculate scientific results in the browser.

## Commands

From the repository root:

```powershell
pnpm install --frozen-lockfile
# In a separate terminal: Push-Location services/simulator; uv run uvicorn --app-dir src simulator.api.main:app --reload
pnpm web:dev
pnpm web:lint
pnpm web:typecheck
pnpm web:test
pnpm web:contracts
pnpm web:build
```

The generated types in `src/generated/` are derived from
`packages/shared-contracts/simulator-api-v1.schema.json`. Regenerate and verify
them with `pnpm web:contracts`; never hand-edit that directory.

## API origin

The browser uses same-origin API routes. Next.js exposes only health,
capabilities, and the synthetic G6 capability and evaluation endpoints.
The Planner simulation route validates inputs and returns typed unavailable.
`SIMULATOR_INTERNAL_ORIGIN` is a server-only HTTP(S) origin and defaults to
`http://127.0.0.1:8000`. The simulator must remain on a private network or
loopback in the demo topology. Apply rate and request limits at ingress
before exposing the demo publicly.
