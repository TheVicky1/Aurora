# M6 Public-Exposure & Redistribution Enforcement Requirement

**Status:** HANDOFF REQUIREMENT (Not Implemented in G3; Mandatory Gate Before M6 Public Activation)  
**Governing Decisions:** `G2-DEC-001` (NASA-sole policy), `G2-DEC-002` / `G2-DEC-003` (PGDA Option A `PRIVATE_RESEARCH_ONLY`), `G2-DEC-007` (PGDA-104 `CONDITIONAL`), `G2-DEC-008` (PDS `/data/` only for LROC)  
**Target Milestone:** M6 — Public API Activation, Web Exposure & Export Pipeline

---

## 1. Architectural Gap & Purpose

During M3/G3, Aurora computes restricted-research provenance metadata (`redistribution_tier` and `public_export_allowed`) across:

- `services/simulator/src/simulator/terrain_adapter/real_service.py` (`RealTerrainProvenanceReceipt`, `OrderedSourceProvenance`, `aggregate_redistribution_tier`)
- `services/simulator/src/simulator/candidate_analysis/orchestration.py` (`CandidateExecutionProvenance`)
- `services/simulator/src/simulator/candidate_analysis/aggregation.py` (`BatchProvenanceSummary`)
- `services/simulator/src/simulator/candidate_analysis/comparison.py` (aggregated batch provenance propagated through pairwise comparisons)

Meanwhile, `services/simulator/src/simulator/api/main.py` keeps `POST /api/v1/simulations` fail-closed with HTTP `503`.  
In G3, carrying `public_export_allowed = False` on internal Python objects is **advisory metadata only**—it does not yet enforce HTTP response rejection, cache segregation, download filtering, log redaction, or bundle exclusion once public endpoints or export workflows are enabled.

**Requirement:** Before M6 enables any public endpoint, downloadable report, persistent server cache, or static asset publishing workflow, Aurora MUST enforce fail-closed public-exposure gating across every surface below.

---

## 2. Fail-Closed Dissemination Policy Rule

A result, artifact, response payload, cache entry, or static asset MUST be **rejected (fail-closed)** from public exposure whenever **any** contributing terrain source (directly or transitively through multi-scale fallback, seam blending, batch aggregation, or pairwise comparison) has:

- `redistribution_tier == "PRIVATE_RESEARCH_ONLY"` (e.g., NASA GSFC PGDA Products `78`, `81`, `90`, `69` under `G2-DEC-002` Option A),
- `redistribution_tier == "CONDITIONAL"` (e.g., `PGDA-104` under `G2-DEC-007`),
- `redistribution_tier == "BLOCKED"`,
- missing / `None` `redistribution_tier`, or
- `public_export_allowed is not True`,

**unless** a separately approved governance decision explicitly authorizes public release for that specific product identifier and configuration.

Only results strictly backed end-to-end by `OriginClass.NASA_SOLE` sources with `RedistributionTier.PUBLIC_ALLOWED` and verified `public_export_allowed == True` may cross a public dissemination boundary.

---

## 3. Mandatory Enforcement Surfaces in M6

### 3.1 API Responses (`/api/v1/...`)
- A dedicated serialization/egress policy middleware or serializer guard MUST inspect `public_export_allowed` and `redistribution_tier` on every outgoing simulation, horizon, terrain-statistics, batch-summary, and comparison payload before HTTP serialization.
- Any payload with `public_export_allowed is not True` or non-`PUBLIC_ALLOWED` provenance MUST fail closed with HTTP `403` or `503` (never degraded by stripping provenance fields or omitting `provenance` to look publishable).

### 3.2 Downloads & Export Endpoints (JSON, CSV, GeoTIFF, Reports)
- Export generators MUST refuse to generate or serve downloadable artifacts containing terrain-derived profiles, statistics, contours, horizon masks, or candidate rankings built from `PRIVATE_RESEARCH_ONLY`, `CONDITIONAL`, or `BLOCKED` inputs.
- Derived outputs cannot launder restricted inputs (e.g., exporting "summary metrics only" derived from PGDA-78/81/90/69 remains restricted under `G2-DEC-002` Option A unless explicitly re-authorized).

### 3.3 Persistent Server, Edge & Client Caches
- Any Redis/filesystem/CDN result cache MUST partition storage and keys by `(exposure_scope, redistribution_tier, public_export_allowed, bundle_digest_sha256)`.
- Restricted private-research results MUST NEVER enter public/shared HTTP caches (`Cache-Control: no-store, private`) and MUST be excluded from cache warming or public replay stores.

### 3.4 Application Logs & Error Telemetry
- Structured logs and exception handlers MUST NEVER emit raw raster values, horizon elevation profiles, filesystem paths, presigned URLs, or restricted source URLs tied to `PRIVATE_RESEARCH_ONLY`, `CONDITIONAL`, or `BLOCKED` datasets into publicly accessible log sinks.
- Telemetry may record anonymized failure categories and non-sensitive source counts without leaking proprietary or unreleased terrain values.

### 3.5 Frontend Static Bundles & Pre-Rendered Assets (`apps/web`)
- Next.js build scripts, `apps/web/public/`, static JSON fixtures, and React Server Component (`RSC`) payloads MUST undergo an automated pre-build/CI check rejecting any bundled terrain asset, JSON fixture, or precomputed dataset carrying `PRIVATE_RESEARCH_ONLY`, `CONDITIONAL`, `BLOCKED`, or PGDA-derived sample values unless separately approved.

### 3.6 Derived Offline Artifacts (Comparisons, Batch Summaries, ML/Stats Tables)
- Any offline artifact serializer writing derived horizon profiles, horizon-derived PSR/illumination tables, candidate comparisons, or summary reports MUST propagate the strictest contributor tier via `aggregate_redistribution_tier` / `BatchProvenanceSummary` and mark restricted outputs `PRIVATE_RESEARCH_ONLY` / `public_export_allowed = false`, blocking placement into public release directories or CI artifacts.

---

## 4. M6 Acceptance Criteria
Before removing HTTP `503` fail-closed protection on public simulation endpoints or enabling public downloads:
1. Automated negative integration tests verify fail-closed rejection on HTTP responses, file downloads, persistent caches, structured log output, static bundle checks, and derived artifact writers for `PRIVATE_RESEARCH_ONLY`, `CONDITIONAL`, `BLOCKED`, and `None` provenance states.
2. Public workflows execute end-to-end exclusively against verified `PUBLIC_ALLOWED` NASA PDS sources (or explicit synthetic fixtures flagged clearly as synthetic non-scientific fixtures where permitted).

