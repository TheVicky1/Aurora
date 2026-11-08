# Limitations and assumptions register

This is the authoritative register of known engineering and scientific limits. A passing synthetic test does not close an item unless the listed evidence is obtained.

| ID | Limitation | Affected component | Status | Why it matters / resolving evidence | Blocks |
|---|---|---|---|---|---|
| L-01 | No real LOLA terrain accuracy validation | D1-03–D1-05 | OPEN | Synthetic GeoTIFFs and analytical geometry do not establish LOLA elevation, slope, or uncertainty accuracy. Resolve with approved products and independent reference comparisons. | Real scientific claims |
| L-02 | Projected-raster-to-`MOON_ME` conversion is unverified | Future terrain adapter | BLOCKED | Site01 pixel registration/CRS transform and body-frame behavior need a pinned transform and tests. | Real-raster horizon adapter |
| L-03 | No SPICE-integrated validation | Ephemeris and future visibility | NOT VERIFIED | D1-02 adds strict software-only manifest/approval and isolated time-worker boundaries, with no operational kernel loader/converter. Kernel use is deferred by Issue #19; actual independent reference execution/tolerances remain blocked by Issue #20. Software tests do not close this limitation. Resolve with approved custody, pinned kernels/runtime and independent references followed by team acceptance. | D1-02 scientific acceptance, D2-01 and celestial visibility work |
| L-04 | Discrete terrain sampling misses unresolved features | D1-05 horizon | PARTIALLY VALIDATED | `COMPLETE` verifies supplied discrete support only; ridges between samples can be missed. Resolve/quantify with resolution and convergence studies. | Does not block synthetic contract reuse; blocks strong physical claims |
| L-05 | Spherical lunar geometry is an approximation | D1-05 horizon | PARTIALLY VALIDATED | The model uses R = 1,737,400 m rather than a full datum/shape model. Resolve by validating an approved body model against reference cases. | Precision-sensitive real analysis |
| L-06 | Horizon correctness depends on provider evidence | D1-05 provider boundary | OPEN | The engine validates grid/interval/direction evidence but cannot independently inspect a future raster adapter. Resolve by adapter integration and real-data tests. | Real terrain use |
| L-07 | `COMPLETE` is not continuous physical coverage | D1-05 coverage | VALIDATED as contract | It means endpoint-inclusive discrete samples and continuous declared support intervals, not every feature between samples. The documented behavior is intentional. | No; interpretation must be preserved |
| L-08 | Production raster inspection is not scaled | D1-03 inspection | OPEN | Current full-content inspection targets small fixtures. Resolve with reviewed windowed/statistical validation and performance evidence. | Production-scale ingestion |
| L-09 | Registration is not permission or scientific approval | D1-04 registry | VALIDATED as contract | Local structural registration cannot authorize redistribution or establish suitability. Resolve separate governance/scientific gates. | Publication and scientific use claims |
| L-10 | NASA product-specific redistribution permission unresolved | Data architecture | BLOCKED | Product pages/citation requests are not a grant to redistribute raw/derived products. Resolve by product-owner or governing-record clarification. | Acquisition under project workflow, public Git/API/artifacts |
| L-11 | No illumination, Earth visibility, communications, power, or suitability implementation | Planned modules | NOT VERIFIED | These require separate models, inputs, and validation; geometric Earth visibility is not an RF link budget. | Mission recommendations |
| L-12 | DEM resolution cannot establish sub-resolution hazards | Future terrain assessment | OPEN | A DEM cannot prove boulder safety or landing safety below its effective resolution. Resolve with appropriate hazard data/model and validation. | Landing-safety claims |
| L-13 | D2-04 has no spatial uncertainty propagation | D2-04 terrain statistics | PARTIALLY VALIDATED | The implementation preserves supplied per-sample vertical-uncertainty metadata but does not assume independent errors, spatial covariance, datum/interpolation uncertainty, or confidence intervals. Resolve with reviewed source-specific uncertainty and correlation evidence. | Quantitative uncertainty or confidence claims |
| L-14 | D2-04 does not validate scope geometry or sample weighting | D2-04 terrain statistics | OPEN | Scope labels preserve caller intent, but the package does not verify footprint/ellipse/context membership, area coverage, or representative weights. Its mean is unweighted over supplied samples. Resolve with a reviewed geometry-aware terrain adapter and sampling/weighting model. | Area-representative terrain claims |

## Standing assumptions

- Public D1-05 coordinates are planetocentric latitude and positive-east longitude in `MOON_ME`; public angles are degrees and terrain lengths are metres.
- Raw, normalized, and derived unapproved NASA raster products remain private and out of Git, public CI artifacts, API responses, and deployment. Synthetic fixtures are the only repository raster inputs.
- Unknown or missing terrain support is never treated as flat terrain, clear visibility, illumination, or communications availability.
- The current component boundary is intentional: D1-03 validates structure, D1-04 orchestrates local validation/registration, and D1-05 consumes provider evidence rather than opening rasters.
- D2-04 summaries are separate synthetic footprint, landing-ellipse, and context descriptions. They are not cross-scale merges, continuous-coverage proofs, landing-safety results, probabilities, or recommendations.

Future work must cite this register and update an item only with the stated evidence. No owner or deadline is assigned here.
