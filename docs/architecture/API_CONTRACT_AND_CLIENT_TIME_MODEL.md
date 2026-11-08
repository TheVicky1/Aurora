# API contract and client time model

## Purpose and authority

The canonical public payload models are Pydantic models in
`services/simulator/src/simulator/contracts.py`. The committed
`packages/shared-contracts/simulator-api-v1.schema.json` is generated from those
models and is the reviewable contract artifact for non-Python consumers. It is a
catalog of payload models, not an HTTP payload itself.

Regenerate the artifact from `services/simulator` with:

```powershell
uv run python ../../scripts/export_simulator_contract_schema.py
```

The contract-export test compares the generated object with the committed JSON
artifact. A change to a public Pydantic model therefore requires the artifact,
fixtures, consumer review, and this document to be reviewed together. Do not
hand-maintain a competing TypeScript model. The D3-01 consumer fixture imports and
checks the generated schema with the repository's pinned Node 24 runtime in Core
CI. D3-03 generates its client types from the same catalog, validates API payloads
with that catalog at runtime, and type-checks, tests, and builds the actual Next.js
components in Core CI.

All public contract models reject unknown keys, boolean/string numeric coercion,
and non-finite numeric values. This makes runtime validation match the generated
JSON Schema's object/number semantics and prevents `NaN` or infinity from entering
future JSON results.

## Current HTTP payloads

| Endpoint | Success payload | Failure / availability behavior |
|---|---|---|
| `GET /api/v1/health` | `HealthResponse` | A transport failure is a client service error, not a healthy response. |
| `GET /api/v1/capabilities` | `CapabilityResponse` | `false` means the capability must not be presented as an available scientific result. |
| `POST /api/v1/simulations` | `SimulationResult` is reserved for a future completed simulation. | Currently returns HTTP 503 `CapabilityUnavailableResponse` after request validation. |

The current capabilities endpoint truthfully reports coordinate and UTC validation
as available and SPICE ephemeris/terrain horizon computation as unavailable. The
client must render the supplied reason and must not replace an unavailable result
with a zero, a placeholder chart, or an inferred recommendation.

## Time: human display versus scientific instant

The scientific request field is `start_time_utc`. It accepts an ISO 8601 timestamp
with a UTC offset of exactly zero (`Z` or `+00:00`) and stores it as UTC. A naive
timestamp or another offset is invalid at the API boundary. This makes the
calculation instant reproducible and avoids a hidden civil-time conversion before
future UTC-to-ET/SPICE work.

The D3-03 client provides the human-friendly layer:

1. Default the display timezone to the browser's resolved IANA timezone, if one is
   available.
2. Let the planner search and select the full bundled IANA timezone catalogue;
   browser `Intl.supportedValuesOf("timeZone")` data may assist discovery but must
   not add an identifier that the pinned conversion rules cannot resolve. Do not
   ship a short, regional list or use abbreviations such as `EST` as identifiers.
3. Display choices as an IANA identifier plus a human-readable place label and the
   offset that applies to the selected date, for example `America/New_York — UTC−05:00`.
4. Convert the selected local civil time plus selected IANA zone to one UTC instant
   before forming `SimulationRequest`.
5. Show both the selected local time/zone and canonical UTC in confirmations,
   results, exports, and audit/provenance displays.

The user display timezone is not inferred from lunar coordinates: the Moon has no
Earth civil timezone. It is a planner preference and must not alter the scientific
instant. A saved scenario should retain its chosen display timezone separately from
the UTC request field.

### Daylight-saving and ambiguous-time rules

The client must use timezone-aware platform or library support, not fixed offsets.
It must feature-detect `Intl.supportedValuesOf`; if it is unavailable, it must use
a reviewed, pinned IANA timezone-data fallback rather than silently replacing the
selection with a fixed UTC offset. The frontend must record that fallback's IANA
data version for reproducibility.
If a selected local time is skipped by a daylight-saving transition, it must reject
the input with an explanation. If it occurs twice, it must require the planner to
choose the intended offset/occurrence before converting to UTC. A displayed label
always includes the date-specific UTC offset, even when a friendly abbreviation is
also shown.

D3-03 uses pinned bundled IANA timezone rules for conversion and as the reviewed
zone-list fallback, while using browser `Intl` data when available for discovery.
It displays the bundled IANA release version next to the time controls for
reproducibility and does not silently fall back to a fixed offset if a requested
zone cannot be resolved.

## D3-03 UI state requirements

The first UI may show only API-backed values and must implement these states:

| State | Required client behavior |
|---|---|
| Loading | Identify the operation in progress and prevent accidental duplicate submission. |
| Client validation error | Identify the field, expected unit/format, and preserve entered values. |
| HTTP validation error | Display the API issue without recasting it as a scientific conclusion. |
| Capability unavailable | Present the API reason and explain that no simulation result was calculated. |
| Partial/unknown/invalid evidence | Preserve the backend coverage/uncertainty label prominently; never display it as clear terrain or confidence. |
| Network/service failure | Offer a retry path and clearly distinguish it from a completed simulation. |
| Successful result | Show units, UTC epoch, selected display timezone, provenance, limitations, and unavailable metadata as unavailable. |

Input labels must state planetocentric latitude, positive-east longitude, metres,
degrees, UTC semantics, and `MOON_ME` where applicable. The UI needs accessible
labels, keyboard operation, focusable error messages, sufficient contrast, and
status indicators that do not rely on colour alone.

## Scientific and security boundaries

This contract does not establish real LOLA accuracy, raster conversion accuracy,
SPICE ephemeris correctness, illumination, Earth visibility, communication, landing
safety, Monte Carlo confidence, scoring, or recommendations. It carries synthetic
fixtures only. A client must not calculate those quantities independently, embed
NASA/LOLA data, SPICE kernels, credentials, or claim a capability that the server
reports unavailable.
