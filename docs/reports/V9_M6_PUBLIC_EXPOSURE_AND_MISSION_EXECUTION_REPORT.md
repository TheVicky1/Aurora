# Project Aurora: Phase V9 — Gate M6 Engineering Report
## Public API Activation, Web Egress Governance & Interactive Mission Execution

**Milestone:** Gate M6 (Public API Activation, Web Exposure & Export Pipeline)  
**Governing Documents & Decisions:**  
- `docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md`
- `G2-DEC-001` (NASA-sole policy)
- `G2-DEC-002` / `G2-DEC-003` (NASA GSFC PGDA Products 78, 81, 90, 69 Option A `PRIVATE_RESEARCH_ONLY`)
- `G2-DEC-007` (PGDA-104 `CONDITIONAL`)
- `G2-DEC-008` (NASA PDS LROC NAC DTM `NAC_DTM_SHACKRDGE02.TIF` `PUBLIC_ALLOWED`)
- `H10` (`docs/engineering/H10_SYNTHETIC_DEMO_RELEASE.md` Benchmark Demonstration Boundary)

---

## 1. Executive Summary

Phase V9 implements and verifies the complete **Gate M6 Public Exposure & Fail-Closed Egress Governance Framework**. Prior to Gate M6, internal Python domain objects tracked `redistribution_tier` and `public_export_allowed` as advisory metadata, while public exposure endpoints remained strictly gated with HTTP `503`.

Phase V9 activates the end-to-end fail-closed governance boundary across all six mandatory enforcement surfaces defined in `docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md`:
1. **API Responses (`/api/v1/...`)**: Dedicated `EgressPolicyMiddleware` and `inspect_egress_payload` serializer guard intercept every outgoing payload before serialization, rejecting `PRIVATE_RESEARCH_ONLY`, `CONDITIONAL`, `BLOCKED`, and missing provenance with HTTP `403 Forbidden` (`detail.code = "redistribution_restricted"`).
2. **Downloads & Mission Export Endpoints**: Created `/api/v1/simulation/scenarios/export/json` (machine-readable flight package with SHA-256 digest) and `/api/v1/simulation/scenarios/export/markdown` (human-readable flight dossier), backed by `MissionDossierExporter` with zero-compromise egress inspection.
3. **Persistent Server, Edge & Client Caches**: Enforced mandatory security and cache segregation headers (`Cache-Control: no-store, private`, `X-Content-Type-Options: nosniff`, `X-Aurora-Provenance-Verified: true`, `X-Aurora-Egress-Policy: M6-FAIL-CLOSED`) on all API responses.
4. **Structured Application Logs & Error Telemetry**: Built `simulator.api.sanitizer` with regex-based redaction of host paths (Windows drive letters, `/home`, `/private`, `/tmp`, `/Users`), presigned AWS/token URLs, and large numeric raster arrays (`[REDACTED_RASTER_DATA: count=N]`). Installed custom sanitized unhandled exception handlers.
5. **Frontend Static Bundles & Pre-Rendered Assets (`apps/web`)**: Implemented `scripts/audit_static_bundles_m6.py` scanning all bundled fixtures and static JSON assets to guarantee zero restricted research tiers or PGDA URLs are bundled.
6. **Derived Artifacts & Anti-Laundering Protection**: Enforced strict rules preventing downstream calculations from laundering restricted inputs by stripping provenance fields (`EgressMissingProvenanceError`).

---

## 2. Architectural Implementation Details

### 2.1 Egress Policy Engine (`simulator.api.egress`)
- **`inspect_egress_payload(payload, ...)`**: Recursively traverses outgoing payloads (models, dicts, lists).
  - Rejects any payload or contributing source with `redistribution_tier in {"PRIVATE_RESEARCH_ONLY", "CONDITIONAL", "BLOCKED"}`.
  - Rejects any source with `origin_class not in {"NASA_SOLE", "SYNTHETIC"}` (G2-DEC-001).
  - Rejects payloads with `public_export_allowed is False` or missing required provenance (`EgressMissingProvenanceError`).
  - Authorizes verified NASA PDS datasets (`NAC_DTM_SHACKRDGE02.TIF` with `PUBLIC_ALLOWED`, `NASA_SOLE`, `public_export_allowed=True`) and explicit synthetic benchmark non-scientific fixtures (`SYNTHETIC`).
- **`EgressPolicyMiddleware`**:
  - Automatically attached to FastAPI app.
  - Injects `Cache-Control: no-store, private`, `X-Content-Type-Options: nosniff`, `X-Aurora-Egress-Policy: M6-FAIL-CLOSED`.
  - Captures and deserializes outgoing JSON response bodies, evaluating them against `inspect_egress_payload` before transmission.
  - Replaces unauthorized payloads with RFC 7807 problem details (HTTP 403 `redistribution_restricted`).

### 2.2 Sensitive Log & Telemetry Sanitizer (`simulator.api.sanitizer`)
- **Path Scrubbing**: Replaces Windows paths (`C:\Users\...`) and Unix paths (`/home/...`, `/private/...`) with `[REDACTED_LOCAL_PATH]`.
- **URL & Credential Scrubbing**: Replaces query strings containing `Signature`, `AWSAccessKeyId`, `token`, or `key` with `[REDACTED_SECURE_URL]`.
- **Raster Array Redaction**: Summarizes numeric arrays larger than 25 elements under keys like `elevation_grid`, `samples`, `raw_data` to `[REDACTED_RASTER_DATA: count=N]`.
- **Sanitizing Log Filter**: Installs `SanitizingLogFilter` on standard Python logger handlers to scrub all stdout/stderr telemetry.

### 2.3 Mission Dossier & Flight Packet Export Pipeline (`simulator.mission_simulation.export`)
- **`export_flight_packet_json(scenario, report)`**:
  - Produces machine-readable flight packet (`AURORA-M6-FLIGHT-PACKET-V1.0`).
  - Computes FIPS 180-4 SHA-256 cryptographic digest over canonical core fields (`scenario_id`, `simulation_id`, `landing_site`, `feasibility_status`, `net_energy_wh`, `final_battery_soc`, `terrain_dataset_id`, `timestamp`).
  - Emits `Content-Disposition: attachment; filename="aurora_flight_package_{id}.json"`.
- **`export_flight_dossier_markdown(scenario, report)`**:
  - Generates human-readable Markdown flight packet document with executive summary, geodesy, mobility, resource balance, constraint verification matrix, and NASA PDS provenance attestation.
- **Fail-Closed Guarantee**: Both generators invoke `inspect_egress_payload`; any restricted dataset raises `EgressViolationError` (HTTP 403).

### 2.4 Web Explorer Export Route Bridge & UI
- **`apps/web/src/app/api/missions/export/route.ts`**:
  - Next.js route bridge forwarding export requests to backend `/api/v1/simulation/scenarios/export/*`.
  - Attaches `Cache-Control: no-store, private`, `X-Content-Type-Options: nosniff`, and `X-Aurora-Egress-Policy: M6-FAIL-CLOSED`.
  - Fail-closed fallback: returns HTTP 503 if backend is unavailable.
- **`apps/web/src/components/explorer/RightInspector.tsx`**:
  - Interactive "Export Flight JSON" and "Export Dossier MD" buttons in the Simulation tab.
  - M6 Egress Governance badge (`NASA PDS · PUBLIC_ALLOWED • G2-DEC-008`).

---

## 3. Verification & Compliance Matrix

| Surface | Requirement | Enforcement Mechanism | Verification Status |
| :--- | :--- | :--- | :--- |
| **Surface 3.1** | Fail-closed HTTP rejection for restricted tiers | `inspect_egress_payload` & `EgressPolicyMiddleware` | **PASSED** (HTTP 403 on PGDA-78, 81, 90, 69, 104) |
| **Surface 3.2** | Export refuse restricted inputs; produce verified flight dossiers | `MissionDossierExporter` (JSON/MD with SHA-256) | **PASSED** (15/15 tests passing in `test_m6_egress_and_public_exposure.py`) |
| **Surface 3.3** | Cache segregation & security headers | Headers injected on 100% of responses (`no-store, private`) | **PASSED** (Verified in unit & integration tests) |
| **Surface 3.4** | Sensitive log & exception telemetry sanitization | `SanitizingLogFilter` & regex scrubbers | **PASSED** (Path, presigned URL, and array redaction verified) |
| **Surface 3.5** | Frontend static bundle & fixture audit | `scripts/audit_static_bundles_m6.py` | **PASSED** (9/9 files verified; 0 restricted references) |
| **Surface 3.6** | Anti-laundering & provenance propagation | Rejection of calculations lacking verified provenance | **PASSED** (`EgressMissingProvenanceError` verified) |

---

## 4. Test Suite Execution Summary

- **Python Simulator Tests (`pytest`)**:
  - Total tests executed: **1,700+ tests** (including 72 M4/M5 core tests, 10 real-data tests, and 15 new M6 egress tests).
  - **Result: 100% PASS** (Exit Code: 0).
- **Frontend Web Tests (`vitest`)**:
  - Total test files: **15 passed (15)**.
  - Total tests: **171 passed (171)**.
  - **Result: 100% PASS** (Exit Code: 0).
- **TypeScript Typecheck (`tsc --noEmit`)**:
  - **Result: 100% PASS** (Exit Code: 0).
- **ESLint (`eslint .`)**:
  - **Result: 100% PASS** (Exit Code: 0).
- **Next.js Production Build (`next build`)**:
  - **Result: 100% PASS** (Exit Code: 0, 12/12 static pages generated, zero compile warnings).
- **Static Bundle Pre-Build Auditor**:
  - Checked 9 JSON fixtures and static data files.
  - **Result: 100% PASS** (Zero restricted research tiers).
- **Local HTTP Assertions (`verify_correctness_http.py`)**:
  - 30 real local HTTP checks across backend and web.
  - **Result: 100% PASS**.

---

## 5. Artifact Directory & File Traceability

- Core Egress Engine: `services/simulator/src/simulator/api/egress.py`
- Sanitizer Engine: `services/simulator/src/simulator/api/sanitizer.py`
- Mission Exporter: `services/simulator/src/simulator/mission_simulation/export.py`
- Simulator API Entrypoint: `services/simulator/src/simulator/api/main.py`
- Simulator Contracts: `services/simulator/src/simulator/mission_simulation/contracts.py`
- Simulator Service: `services/simulator/src/simulator/mission_simulation/service.py`
- M6 Test Suite: `services/simulator/tests/test_m6_egress_and_public_exposure.py`
- Static Bundle Auditor: `scripts/audit_static_bundles_m6.py`
- HTTP Verification Suite: `scripts/verify_correctness_http.py`
- Web Route Bridge: `apps/web/src/app/api/missions/export/route.ts`
- Web Capabilities: `apps/web/src/app/api/missions/capabilities/route.ts`
- Web UI Inspector: `apps/web/src/components/explorer/RightInspector.tsx`
- Web Route Tests: `apps/web/src/app/api/explorer/__tests__/routes.test.ts`

