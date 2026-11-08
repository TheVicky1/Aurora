# Three-person implementation breakdown

| ID | Owner area | Task | Dependencies | Acceptance / tests |
|---|---|---|---|---|
| D1-01 | Data & ephemeris | Select P0 LOLA subset and complete register fields | D-004 | Complete: Site01 suite selected; metadata, manifest, and ingestion plan recorded; no raster downloaded. |
| D1-02 | Data & ephemeris | Pre-acquisition acceptance review | D1-01 | Complete: 6 km restricted to near field; clone and CRS/usage evidence reviewed. **Acquisition blocked** pending listed reference/usage resolutions. |
| D1-02B | Data & ephemeris + engineering | Finalize nested terrain strategy and CI foundation | D1-02 | Complete: vertical/reference-sphere evidence and DE421 frame rules documented; Site01/local-use evidence strengthened; redistribution clarification remains blocked. Core CI/governance added. |
| D1-03 | Data & ephemeris | Build synthetic terrain data validation foundation | D1-02D | Complete: Rasterio inspection, integrity, metadata/content, aligned-layer and multi-scale validators run in CI using generated synthetic fixtures only. |
| D1-04 | Data & ephemeris + engineering | Integrate manifest, registry, and local terrain validation pipeline | D1-03 | Complete: synthetic-only discovery-to-registration orchestration, JSON reports, BigTIFF metadata inspection, and registry tests; acquisition remains blocked. |
| D1-02C | Data & ephemeris + engineering | Final acquisition evidence and CI verification | D1-02B | Complete: 80 m/240 m actual headers and staged sizes verified; multi-scale compatibility/CI strategy documented. Acquisition remains blocked on product terms. |
| D1-02D | Data & ephemeris + engineering | Formal data-usage decision and distribution architecture | D1-02C | Complete: evidence matrix and curator-ready request finalized; all product acquisition is **BLOCKED** until product-specific permission is obtained. |
| D1-02 — Kernel/Time Bridge | Data & ephemeris | Software-only manifest/approval and UTC-to-ET session boundary | D1-01, contracts | Implemented fail-closed records, UTC/session/protocol controls, and platform boundary. Kernel custody, runtime conversion, independent references, scientific acceptance, and D2-01 remain blocked. |
| D2-01 | Scientific simulation | ENU transforms and analytic geometry tests | D1-02 | Axis/pole/wrap tests and documented tolerances. |
| D2-02 | Scientific simulation | Curvature-aware terrain skyline prototype | D1-03, D2-01 | Synthetic terrain test cases; sampling/convergence evidence. |
| D2-03 | Scientific simulation | Disk visibility and time-window aggregation | D2-01, D2-02 | Partial-disk edge cases; timestep sensitivity test. |
| D2-04 | Scientific simulation | Terrain-scale statistics and uncertainty propagation | D1-03 | Implemented synthetic/provider-driven per-scope summaries with explicit coverage, provenance, native scale, and uncertainty-metadata limits; no-data/partial/unknown/invalid behavior and strict JSON tests. No source merging, real-data claim, safety, or probability result. |
| D3-01 | App & mission intelligence | Review/lock JSON Schema contract export | D-002 | Implemented: deterministic Pydantic-derived schema catalog, synthetic client fixtures, canonical health/capability/unavailable payloads, UTC-only API instant, and executable TypeScript schema consumer in Core CI. D3-03 adds compiler checks for its actual client types and components. |
| D3-02 | App & mission intelligence | Mission configuration and hard-constraint evaluator | D3-01, D2-03/D2-04 | Exclusion explanations; no score means probability. |
| D3-03 | App & mission intelligence | Basic input/configuration UI | D3-01 | Accessible validation, UTC/coordinate/unit labels, unavailable-capability states. |
| D3-04 | App & mission intelligence | Comparison/recommendation design | D3-02 | Candidate generation is geographic/data-backed; Pareto trade-offs visible. |

Parallel now: D1-01, D3-01, and D2-01’s analytic test design. D2 terrain work waits for metadata/adapter, except synthetic D2-04 terrain statistics and uncertainty work, which may proceed from the accepted D1-03 validation foundation. Real terrain data and raster adapters remain blocked; all UI consuming simulation output waits for contract review.
