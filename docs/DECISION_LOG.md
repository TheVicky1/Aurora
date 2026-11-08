# Decision log

| ID | Date | Decision | Evidence / rationale | Status |
|---|---|---|---|---|
| D-001 | 2026-11-07 | Use modular monolith: Next.js client + FastAPI science API. | Fits three contributors and avoids premature infrastructure; specified stack is compatible in principle. | Accepted |
| D-002 | 2026-11-07 | Make Pydantic models the canonical first contract. | Stable typed boundary before independent modules/frontend. JSON Schema export is deferred until client work. | Accepted |
| D-003 | 2026-11-07 | Fail closed without kernel manifest or terrain data. | Prevents fabricated celestial/terrain results. | Accepted |
| D-004 | 2026-11-07 | Use `MOON_ME`, planetocentric/positive-east inputs, and UTC input. | LOLA south-pole page identifies MOON_ME/DE421; all transformations will be recorded and independently tested. | Provisional pending kernel/DEM choice |
| D-023 | 2026-11-08 | Export a deterministic Pydantic-derived D3-01 schema catalog and require `start_time_utc` in UTC. | Non-Python clients need a reviewable boundary without duplicate hand-maintained types. Human-local time belongs in a selected IANA display timezone and is converted before the scientific API boundary. | Accepted; the executable schema consumer is in Core CI. D3-03 must type-check its actual client types and components when its frontend toolchain is added. |
| D-005 | 2026-11-07 | Investigate LOLA 5m south-pole products before any download. | Official page advertises 5m GeoTIFFs plus uncertainty and clones; exact subset/size/coverage still require selection. | Accepted |
| D-006 | 2026-11-07 | Treat Horizons as reference/verification, SPICE as reproducible runtime adapter. | Horizons supports programmatic ephemerides; versioned local kernels avoid undocumented live dependency. | Accepted |
| D-007 | 2026-11-07 | Do not reuse LEW-20529-1 source. | NASA catalogue lists U.S.-release-only; only public methodology may inform independent work. | Accepted |
| D-008 | 2026-11-07 | Select the Site01/Connecting Ridge LOLA suite as the first proposed terrain acquisition. | Header-only inspection establishes a compact 16 × 16 km, 5 m, uncertainty-aware suite. It supports a 4 × 4 km analysis core with 6 km **near-field** coverage only. | Superseded by D-010 |
| D-009 | 2026-11-07 | Defer the 87–90°S mosaic, SDEM archive, and 100 uncertainty clones. | The regional mosaic is multi-GB; SDEM/site intersection and archive size need assessment; clones need a validated propagation design. | Accepted |
| D-010 | 2026-11-07 | Do not approve Site01 acquisition yet. | NASA's published method uses a separate far-field DEM; embedded CRS metadata is custom/unnamed with unresolved vertical reference; product-specific redistribution terms were not located. | Accepted — blocking issues recorded |
| D-011 | 2026-11-07 | Adopt a three-scale terrain architecture. | Published Site01 method uses 5 m below 5 km, 80 m to 100 km and 240 m beyond; current PGDA product 90 offers same-frame large-area candidates. | Accepted as architecture; products not approved/downloaded |
| D-012 | 2026-11-07 | Resolve Site01 vertical reference to height above a 1,737,400 m reference sphere; retain pinned-DE421 kernel requirement. | Barker et al. explicitly states elevation above reference sphere; NAIF states ME frames are ephemeris-specific. | Accepted |
| D-013 | 2026-11-07 | Keep Site01 acquisition blocked on product-specific redistribution clarification. | General SMD policy supports open scientific data, but no inspected Site01-specific licence or redistribution statement governs raw/derived raster hosting. | Accepted — blocking issue |
| D-014 | 2026-11-07 | Accept 80 m and 240 m products as conditional regional/distant candidates. | Header-only reads verify actual files, dimensions, bounds, `NaN`, and shared Moon 2015 sphere/ocentric CRS metadata; integration still awaits terms and cross-scale validation. | Accepted as candidates only |
| D-015 | 2026-11-07 | Stage multi-scale acquisition rather than download all products together. | Site01 can prove local ingestion first; regional/distant layers add 1.48 GiB raw and need independent acceptance checks. | Accepted |
| D-016 | 2026-11-07 | Formally block all three proposed product groups pending product-specific usage clarification. | PGDA pages request citation but do not state terms for public raster/derivative redistribution, GitHub hosting, APIs, or mirrors. General SMD policy is not a product-specific grant. | Accepted — no acquisition/download |
| D-017 | 2026-11-07 | Use private configurable storage and synthetic CI fixtures until permissions resolve. | Preserves reproducibility via manifests/provenance without distributing unapproved raster payloads. | Accepted |
| D-018 | 2026-11-07 | Establish synthetic terrain validation before any data acquisition. | Deterministic, temporary GeoTIFF fixtures exercise inspection, integrity, layer alignment, and multi-scale metadata checks without NASA data. | Accepted |
| D-019 | 2026-11-07 | Use a local manifest-based terrain pipeline and registry. | Separates storage-independent identity, structural validation, governance, and registration without introducing a database or network dependency. | Accepted |
| D-020 | 2026-11-08 | Adopt north-clockwise terrain-horizon azimuths: 0° north, 90° east, in public degrees. | Matches the established local ENU interpretation and standard navigation convention. Counter-clockwise mathematical angles remain internal-only where required. Future consumers must serialize the convention with horizon results. | Accepted |
| D-021 | 2026-11-08 | Pin `spiceypy==8.3.0` as a simulator runtime dependency in a separate runtime-prerequisite PR, outside Sara's D1-02 implementation track. | [TheVicky1's explicit approval](https://github.com/TheVicky1/Aurora/issues/16#issuecomment-6719058417) authorizes the dependency/lockfile exception, minimal documentation, and engineering runtime verification using Python 3.12 and CI-pinned uv 0.5.14. | Approved prerequisite scope; implementation remains subject to PR review |
| D-022 | 2026-11-08 | Implement D1-02 Contract v1.0 as an internal software-only boundary, preserving unavailable production kernel/conversion behavior. | [Vicky's #18 approval](https://github.com/TheVicky1/Aurora/issues/18#issuecomment-6719733795) permits strict records, trust/identity checks and isolated protocol/lifecycle tests. [#19](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6719734386) defers all kernel use; [#20](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6719734999) leaves reference execution and tolerances unapproved. | Contract approved; software PR requires review; scientific acceptance blocked |

The runtime prerequisite does not implement or accept the **D1-02 Kernel/Time Bridge**
(kernel-manifest loader and UTC-to-ET adapter), and does not alter the historical
D1-02 pre-acquisition review. Installing the binding or reporting its CSPICE toolkit
identity is engineering evidence only, not scientific time-conversion verification.
No kernels are downloaded or loaded by this prerequisite. Approved local kernel
custody, pinned checksums/provenance, reviewed manifest/adapter boundaries, and
successful independent reference cases remain required for bridge acceptance.
L-03 remains unverified; all other scientific/data-governance limitation statuses are unchanged;
simulation operations remain fail-closed with `capability_unavailable`, and the
existing `MOON_ME` and public contracts remain unchanged.
