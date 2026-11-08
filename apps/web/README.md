# Web application

D3-03 provides the accessible mission-configuration interface. It consumes the
generated simulator contract and presents only API-backed capability and
unavailable states; it does not calculate scientific results in the browser.

## Commands

From the repository root:

```powershell
pnpm install --frozen-lockfile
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

The client calls same-origin `/api/v1/*` endpoints by default. A deployment that
places the simulator behind another origin must set the public
`NEXT_PUBLIC_SIMULATOR_API_BASE_URL` at build time and provide an explicitly
reviewed CORS policy. Do not place credentials in this value or in client-side
environment variables.
