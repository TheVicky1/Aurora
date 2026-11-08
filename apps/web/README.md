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

For local development, the Next.js server proxies same-origin `/api/v1/*`
requests to `http://127.0.0.1:8000`, so the browser does not need a CORS policy.
Set the server-only `SIMULATOR_INTERNAL_ORIGIN` before `pnpm web:dev` if the
local simulator uses another HTTP(S) origin; it must be an origin, not a path or
URL containing credentials.

A deployment that deliberately connects the browser to a different API origin
must set `NEXT_PUBLIC_SIMULATOR_API_BASE_URL` at build time and configure an
explicitly reviewed backend CORS policy. Do not place credentials in either
value or any client-side environment variable.
