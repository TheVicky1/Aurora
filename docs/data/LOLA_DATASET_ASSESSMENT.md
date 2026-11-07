# LOLA south-polar dataset assessment — D1-01

**Decision:** propose the **Site01 / Connecting Ridge 5 m/pixel LOLA product suite** as the first, smallest terrain dataset. It is an initial engineering test region, not a recommendation of Site01 as a landing site.

## Source evidence

The [NASA PGDA product 78 page](https://pgda.gsfc.nasa.gov/products/78) identifies the original observations as LRO Lunar Orbiter Laser Altimeter (LOLA) data and says the high-priority-region LDEMs were created by iterative self-consistent track adjustment. It reports approximately 10–20 cm horizontal and 2–4 cm vertical *track geolocation* uncertainty, but also says around 90% of polar 5 m pixels are interpolated. These track figures must not be used as per-pixel DEM accuracy.

The same source states median within-ROI RMS height error of roughly 0.30–0.50 m and median RMS slope error of roughly 1.5–2.5 degrees. Those are regional summary observations, not universal bounds.

## Product facts verified without raster download

Header-only HTTP range reads on 2026-11-07 confirmed the selected LDEM has the following properties. Full raster cells were not downloaded.

| Field | Value | Evidence |
|---|---|---|
| Product ID | `Site01_final_adj_5mpp_surf.tif` | NASA product page / URL |
| Site | Site01, Connecting Ridge | NASA product page |
| Source file | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_surf.tif` | NASA PGDA |
| Format / sample | GeoTIFF, 32-bit floating point, uncompressed | GeoTIFF header |
| Grid | 3,200 × 3,200 pixel, 5 m × 5 m | GeoTIFF header |
| Native extent | 16 km × 16 km | derived directly from header grid × scale |
| Native projected bounds | X = [−19,000, −3,000] m; Y = [−20,000, −4,000] m | embedded source metadata; pixel-registration interpretation remains a gate |
| CRS/frame | south-polar stereographic X/Y metres; `MOON_ME` / DE421; custom GeoTIFF keys and a 1,737,400 m spherical body | [NASA product page](https://pgda.gsfc.nasa.gov/products/78) and header |
| Surface value | height Z, metres, with interpolation filling empty pixels | NASA README/product page |
| No-data | `NaN` (`GDAL_NODATA`) | GeoTIFF header |
| Raster modification time | 2020-06-05 18:39:35 UTC | HTTP header |
| Published source size | 40,980,810 bytes (39.08 MiB) | HTTP `Content-Length` |

The same 64 KiB metadata-only inspection was performed for every proposed GeoTIFF. All five have 3,200 × 3,200, one 32-bit floating-point band, 5 m X/Y scale, tiepoint X = −19,000 m/Y = −4,000 m, and embedded `nan` nodata. This verifies that the manifest layers are geometrically aligned at header level. File readability, interior coverage, full metadata integrity, and value/unit plausibility remain post-download acceptance checks.

### D1-02 discrepancy register

| Previous statement | Review result | Action |
|---|---|---|
| 6 km can support horizon calculations | Incomplete: source methodology uses 5 m below 5 km plus far-field terrain to 100 km and beyond | restrict Site01 to near-field support; full visibility needs regional data |
| Pixel-centre convention | PGDA says pixel-registered while embedded GeoTIFF raster-type metadata needs readback reconciliation | hold coordinate implementation until ingest review resolves transform convention |
| Version | `final_adj` filename and HTTP modification date exist, but no semantic product version/release identifier was found | record source metadata; issue warning, not an invented version |

The exact vertical datum/zero reference, full authoritative WKT-equivalent CRS definition, horizontal-to-SPICE transform, semantic product version, and legal redistribution terms are not explicitly established by the inspected product page/header. They are acquisition blockers documented in [the coordinate review](LOLA_COORDINATE_REFERENCE.md) and [usage review](LOLA_DATA_USAGE_AND_ATTRIBUTION.md).

## Required ancillary files

| File | Role | Bytes (verified HTTP metadata) |
|---|---|---:|
| `Site01_final_adj_5mpp_surf.tif` | height and horizon input | 40,980,810 |
| `Site01_final_adj_5mpp_ldec.tif` | LOLA-return count; interpolation/coverage diagnostic | 40,980,744 |
| `Site01_final_adj_5mpp_toterr.tif` | total Z RMS uncertainty | 40,980,810 |
| `Site01_final_adj_5mpp_slp.tif` | supplied slope comparison layer | 40,980,776 |
| `Site01_final_adj_5mpp_slperr.tif` | slope RMS uncertainty | 40,980,810 |
| `Site01_ROIs.tgz` | published GIS ROI geometry | 2,934 |

The source also offers 100 LDEM clones; they are deliberately **not** part of the first acquisition. A clone-ensemble sensitivity study is a later, separately budgeted task.

## Horizon suitability and limitations

Site01 is appropriate for a first vertical slice because it provides height, observation-density, uncertainty, slope, slope-uncertainty, and ROI products in one compact suite. It is not sufficient evidence for globally unobstructed line of sight. The 16 km square only supports an analysis point with a complete 6 km **near-field** terrain neighborhood when that point is inside the central 4 km × 4 km core. A complete horizon requires the separate far-field data described in [the terrain-support analysis](LOLA_TERRAIN_SUPPORT_ANALYSIS.md).

Do not replace `NaN` with elevation zero or “clear sky.” A ray entering nodata, an edge, or insufficient return-density terrain becomes an unknown/horizon-coverage failure. A result can be withheld or labelled incomplete; it cannot infer visibility from the gap.

Five-metre grid spacing does not resolve every ridge or rock because effective resolution varies with LOLA track density and interpolation. Use the LDEC and total-error rasters as quality inputs, run horizon step/radius sensitivity tests, and later compare against selected shape-from-shading products. The [2025 SDEM product](https://pgda.gsfc.nasa.gov/products/104) specifically addresses sparse-track smoothing but introduces image/illumination-dependent modelling considerations.

## Alternatives

| Product | Resolution / coverage | Strength | Limitation / decision |
|---|---|---|---|
| **Site01 suite (selected)** | 5 m grid, 16 × 16 km, Site01 | smallest verified complete uncertainty suite; manageable ~195.4 MiB core download | large interpolated fraction; limited horizon reach |
| [87–90°S LOLA mosaic](https://pgda.gsfc.nasa.gov/products/81) | 5 m, 87–90°S | broad candidate search and terrain context; LDEM + count + slope | LDEM alone is 3.3 GB; slope 4.9 GB; mosaic is unsuitable as first download and no per-pixel total-Z product is listed |
| [Selected-region SDEM](https://pgda.gsfc.nasa.gov/products/104) | 5 m grids across 13 Artemis III candidate regions, >4,500 km² total | better short-scale detail, multiple slope/roughness products | region/archive size and selected-site intersection not yet verified; imagery/SfS assumptions need separate validation; defer |
| Other Site01 clones | 100 LDEM realizations | uncertainty propagation aligned with source methodology | substantial unmeasured storage/compute; defer until baseline horizon calculation validates |

The selected Site01 near-field product is now paired architecturally with independently header-verified 80 m and 240 m candidates. Their exact metadata, compatibility limits, and staged sizes are documented in [LOLA_REGIONAL_DEM_ASSESSMENT.md](LOLA_REGIONAL_DEM_ASSESSMENT.md) and [MULTI_SCALE_DEM_COMPATIBILITY.md](MULTI_SCALE_DEM_COMPATIBILITY.md); this does not approve any download.

The current formal acquisition status is **BLOCKED** solely because product-specific distribution/derivative terms have not been located or confirmed. See the canonical [usage decision](LOLA_DATA_USAGE_AND_ATTRIBUTION.md); no scientific suitability or file-metadata finding should be read as permission to acquire or host payloads.

## Attribution

Use the citation requested by PGDA: Barker et al. (2021), *Improved LOLA Elevation Maps for South Pole Landing Sites: Error Estimates and Their Impact on Illumination Conditions*, Planetary & Space Science 203, 105119, doi:10.1016/j.pss.2020.105119. Confirm product redistribution conditions before publishing derivative raster data.
