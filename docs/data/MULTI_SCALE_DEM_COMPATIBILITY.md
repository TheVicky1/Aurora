# Multi-scale DEM compatibility assessment

## Evidence classification

| Claim | Source / verification | Confidence | Remaining limit |
|---|---|---|---|
| 80 m and 240 m COG grids share their CRS metadata | 64 KiB BigTIFF-header reads: identical GeoKey/GeoDouble SHA-256 blocks and `Moon (2015) - Sphere / Ocentric / South Polar` citation | independently verified metadata | Site01 retains legacy unnamed CRS citation |
| Regional/distant grids have compatible numeric projection parameters with Site01 | Site01 and large-area GeoDouble blocks have identical SHA-256; all use 1,737,400 m sphere values | independently verified metadata | ingest must validate transform and half-pixel handling |
| Large-area products are suitable exact bands | published nested-grid methodology: 5 m <5 km, 80 m 5–100 km, 240 m farther | published method | needs source-specific convergence experiment |
| Vertical zero is compatible | Site01 paper states height above reference sphere; large-area metadata carries same numeric sphere/projection parameters and Z metres | strong engineering evidence | large-area vertical datum is not explicit in inspected product text |

## Comparison

| Property | Site01 LDEM | `LDEM_80S_80MPP_ADJ.TIF` | `LDEM_60S_240MPP_ADJ.TIF` |
|---|---|---|---|
| Role | near field | regional | distant |
| Format | classic GeoTIFF | BigTIFF COG | BigTIFF COG |
| Grid / scale | 3,200²; 5 m | 7,600²; 80 m | 7,760²; 240 m |
| Projected bounds | X −19 to −3 km; Y −20 to −4 km | X/Y −304 to 304 km | X/Y −931.2 to 931.2 km |
| Coverage label | Site01 / Connecting Ridge | 80–90°S | 60–90°S |
| Values | 32-bit float Z, `NaN` nodata | 32-bit float Z, `NaN` nodata | 32-bit float Z, `NaN` nodata |
| Frame / projection | `MOON_ME` DE421; legacy header citation | `MOON_ME` DE421; Moon 2015 sphere/ocentric south-polar citation | same as regional |
| Elevation uncertainty | Site-specific total-Z RMS | `*_ADJ_ERR` available | `*_ADJ_ERR` available |
| Effective resolution / coverage | LDEC | LDEC and `*_EFFRES` available | `*_EFFRES` available; LDEC decision deferred |

Exact file dimensions, scales, tiepoints, data types, nodata, byte sizes, and modification timestamps were inspected by HTTP header/range metadata reads on 2026-11-07; no pixels or large payloads were downloaded. The official [PGDA large-area catalogue](https://pgda.gsfc.nasa.gov/products/90) confirms the COG format, `MOON_ME`/DE421 context, products, and approximate coverage.

## Integration strategy

1. Ingest each raw file unchanged and verify its own affine/grid/CRS/nodata metadata.
2. Define band ownership as 0–5 km Site01, 5–100 km 80 m, and >100 km 240 m. A band is only a starting hypothesis, not a seam blend.
3. Before any skyline merging, compute overlap-only elevation-difference diagnostics on valid common locations. Report offset distribution, nodata mismatch, and angular impact; reject unexplained systematic offsets.
4. Sample native grids. Do not upsample coarse terrain to create detail or downsample Site01 into the source of truth.
5. Carry each layer's uncertainty/effective-resolution provenance to every ray segment. Maintain numerical ray discretization error separately.
6. At a band boundary, select the specified source and record it. Never introduce a seam correction until independently validated.
7. Return `fully_evaluated` only when every requested band is valid to the configured maximum search distance; otherwise return `partially_evaluated` or `unknown`.

The datasets are **conditionally combinable** for a future, validation-gated terrain model. They are not yet proven continuous or scientifically interchangeable at boundaries.
