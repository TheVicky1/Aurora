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
and `pnpm web:dev`. The Next.js development server serves an explicit allowlist of same-origin
`/api/v1/` routes and forwards supported calls to `http://127.0.0.1:8000` by default. Set the server-only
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

## Correctness-hardening checkpoint and session recovery

Read the owner-authorized implementation entry in
[scientific gaps and priorities](SCIENTIFIC_GAPS_AND_IMPLEMENTATION_PRIORITIES.md#owner-authorized-correctness-hardening--2026-11-13-implementation-record)
for the separate main/M5 and Explorer PR #62 checkpoints. Preserve both worktrees;
do not silently merge them or claim combined acceptance from isolated tests.

Before changing a milestone, read applicable AGENTS.md and accepted scientific
contracts/decisions, inspect branch/HEAD/status/remotes, fetch metadata when
allowed, and define the approved scope and evidence level. Implement root-cause
fixes with deterministic negative-path coverage. Keep unknown, benchmark,
approximate analytical, real-data and independently validated results distinct.

Regenerate the M4 boundary after model changes (from repository root):

```sh
PYTHONPATH=services/simulator/src services/simulator/.venv/bin/python services/simulator/scripts/export_m4_contract.py
node apps/web/scripts/generate-m4-contract.mjs
```

Run web lint/typecheck/tests/build, Python tests, Ruff, contract drift tests and
`git diff --check`. For local HTTP verification, run Next on port 3100 and
FastAPI on port 8100, then `python3 scripts/verify_correctness_http.py`. This smoke
check expects no approved kernel runtime and verifies fail-closed responses.
Optional browser verification uses `AURORA_PLAYWRIGHT_MODULE` (ES module path)
and `AURORA_CHROME_PATH` with `node apps/web/scripts/verify-correctness-browser.mjs`.
Do not install browser dependencies or acquire restricted data implicitly.

Record exact pass/skip/failure results and scientific limitations in the existing
implementation record. Review the diff and governance boundary. Commit, push,
open a PR and merge only when explicitly authorized; review CI separately from
scientific acceptance. This session authorizes none of those publication actions.

### Combined integration checkpoint (2026-11-14)

The Explorer design and correctness work are now integrated, uncommitted, in the
hardening worktree. Read the latest entry in the existing implementation record
before continuing; the earlier independent-worktree acceptance limitation has
been superseded by combined software verification, not scientific acceptance.
PR #62 is still unmodified. The pre-integration 44-file snapshot and hashes live
at `/private/tmp/aurora-hardening-before-integration/`; preserve it until review.

`verify-correctness-browser.mjs` now covers the integrated responsive shell,
shared assessments, M5, fault injection and real DST stepping at four sizes.
`verify-renderer-lifecycle.mjs` adds observed resource/frame/listener/context
cleanup across six client unmount/remount cycles. Both use the same optional
Playwright/Chrome environment variables. Their default artifacts are under
`/private/tmp/aurora-integration-verification/`. The HTTP script additionally
uses the existing synthetic M5 API fixture and expects UNKNOWN, never validated
mission feasibility. None of these scripts acquires scientific data or kernels.

### Explorer G6 synthetic verification

Start FastAPI and the web app with the same-origin simulator rewrite configured
as above. Set `SIMULATOR_INTERNAL_ORIGIN` when starting a production
web build that uses a nondefault simulator port. In Explorer, select an advertised G6 fixture through Mission controls,
search, or Guided Mode's Landing Sites step. An advertised ID that also belongs
to a benchmark site can be opened explicitly from its benchmark Inspector. Review the applied requirements and
run the assessment. The Inspector and Guided Mode show the same current result.
The comparison dialog shows that assessment outside its benchmark ranking.
Only the six applied mission requirements affect the G6 thresholds. The fixture evidence
timestamp is independent of the Explorer epoch.

With the local servers up and the Playwright and Chrome environment variables
described above, run `node apps/web/scripts/verify-g6-browser.mjs`. This checks
the actual FastAPI request via the web app, the three fixture outcomes, a
threshold change, shared views, focus containment, and mobile selection.

### Apply mission requirements

The Mission Controls and Guided Mode editors share a draft. Apply the full
draft, discard edits, or reset requirements without changing the selected
candidate. Category changes only select recommendations. Applying a category
template replaces the four slope, roughness, mean illumination, and darkness
settings and preserves the applied coverage thresholds.

Explorer starts with 10° slope, 0.35 m mean roughness, 70% mean illumination,
36 h continuous darkness, and 90% minimum coverage for terrain and temporal
illumination. All six are sent explicitly when running G6. The browser
verification exercises each threshold through FastAPI and checks its returned
constraint row. Fixture evidence and its UTC timestamp are fixed by the server.

### Inspect terrain evidence

Select a benchmark candidate or a G6 fixture, then open Terrain in the Site
Inspector or use the terrain link in any viewport. Evaluate the fixture in the
Assessment view first to populate its terrain evidence. The Terrain view keeps
benchmark and synthetic results separate, even when the candidate IDs match.
Synthetic terrain shows valid/missing/total cells, observed and required
coverage, supported slope and roughness, uncertainty, and provenance. The
current response provides no elevation summary, vertical datum, terrain
product version, or DEM resolution.

The Globe, 2D Projection, and procedural Terrain Cutout remain illustrative.
NASA-backed summaries and real visual products require candidate-bound
backend evidence and the relevant data-governance approvals. The browser
verification exercises terrain source labels and the no-data transition.

### Preview UTC and check visibility availability

Open **UTC preview settings** to enter an explicit UTC timestamp ending in
`Z`. The preview accepts calendar dates from years 0001 through 9999 with
optional milliseconds. Stepping and playback advance elapsed UTC within
that range. They do not send a scientific request or change the G6 fixture
timestamp. The Inspector identifies Sun and Earth visibility availability
separately from benchmark values.

The public simulation route currently returns `capability_unavailable`.
Candidate timelines and active interval controls await a backend-owned
candidate visibility contract and an approved evidence mode. The Explorer
browser regression covers invalid UTC, year rollover, playback, navigation,
and the absence of scientific POSTs from preview interactions.

### Compare G6 candidates

Open **Compare**, choose **G6 comparison**, and select two to seven advertised
fixtures. Apply or discard any mission requirement edits before running the
batch. Every candidate receives the same six applied thresholds. Explorer
runs at most two evaluations concurrently and preserves individual failures
and insufficient-data results.

The comparison ranks eligible fixtures by backend score only when every
request completes and their evidence and scoring provenance match. Equal
scores share a position. The current API uses fixed synthetic evidence.
Earth visibility, mission intervals, and DEM resolution remain unavailable.

### Rover mobility availability

The Rover tab and Guided Mode preview registered rover specifications. The
Inspector's Traverse view checks explicit candidate ownership and withholds
unattributed or ambiguous benchmark records. The viewport has no route
overlay while a validated candidate-owned geometry is unavailable.
`GET /api/explorer/mobility` remains a benchmark catalog.

G7 planning requires a backend-owned HTTP contract for candidate, rover,
endpoints and terrain identity, with bounded route geometry, feasibility and
coverage. General simulator flags do not enable G7. The Chrome regression
checks consistent unavailable states and verifies that preview interactions
send no scientific POST.


### H9 synthetic demo boundary

The web service forwards GET health, capabilities and G6 capabilities, and
POST G6 evaluation. POST simulations validates the Planner request and returns
typed unavailable locally. The M4 and M5 browser routes expose benchmark
presets and gated execution responses. The internal FastAPI M4, M5 and
documentation surfaces must stay private. Verify that the deployed ingress
cannot reach the simulator directly, and confirm TLS, request and rate limits,
and logging and cache policies against the final release topology.

Public scientific release remains blocked on the M6 egress and redistribution
requirements, including APIs, export, caches, logs and derived artifacts.
Local bare FastAPI tests exercise internal synthetic results and do not grant
public exposure. Marketing pages package external fonts and a FormSubmit
contact flow. Verify those destinations and consent in H10 before publication.

The H9 npm production audit reported no known vulnerabilities. The full
web dependency audit reported
[GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249)
in minimatch 10.2.6 through the development lint toolchain. Track remediation
with a compatible toolchain update. Python dependency advisory scanning and
verification of deployed ingress remain separate release checks.
