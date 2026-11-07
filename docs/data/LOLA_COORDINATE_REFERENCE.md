# Site01 coordinate-reference specification

## Verified from source metadata

The [PGDA product page](https://pgda.gsfc.nasa.gov/products/78) describes Site01 as 5 m/pixel GeoTIFFs in south-polar stereographic X/Y metres, `MOON_ME` reference frame of DE421, and says its coordinates follow GMT's pixel-registered convention. Header-only inspection of `Site01_final_adj_5mpp_surf.tif` confirmed:

| Property | Verified value |
|---|---|
| Grid | 3,200 columns × 3,200 rows; 5 m X/Y scale |
| Raster extent metadata | X = −19,000 to −3,000 m; Y = −20,000 to −4,000 m |
| Geographic model | custom GeoTIFF geographic/projected CRS keys, spherical semi-major/semi-minor radii 1,737,400 m |
| Projection method key | 15 (custom projection definition; source page calls it south-polar stereographic) |
| Linear unit | metre (GeoTIFF unit code 9001) |
| Pixel coordinates | grid is documented as pixel-centred/pixel-registered by PGDA |
| Values | height Z in metres; `NaN` fill/no-data |

The [Barker et al. 2021 manuscript](https://ntrs.nasa.gov/api/citations/20205009660/downloads/Mike%20Barker_%20Paper_%20Improved%20Lola.pdf) verifies that the work uses the Mean Earth/Polar Axis (`MOON_ME`) coordinate frame of DE421 and identifies elevation as height above the reference sphere. The [2023 PGDA large-area documentation](https://pgda.gsfc.nasa.gov/products/90) and associated publication describe south-polar stereographic projection centred at the pole, true scale at the pole, with reference-sphere radius 1,737.4 km. NAIF documents that ME frames are ephemeris-specific (`MOON_ME_DExxx`) and are supplied through a lunar frame kernel plus high-accuracy lunar orientation kernels.

## Authoritative equivalent specification

| Element | Specification | Status |
|---|---|---|
| Horizontal projection | south-polar stereographic, origin at south pole | verified |
| Scale / body | true scale at pole; sphere radius 1,737,400 m | verified |
| Horizontal frame | `MOON_ME` associated with JPL DE421 | verified |
| Map units | metres; X/Y projected coordinates | verified |
| Vertical value | surface height above the 1,737,400 m reference sphere, metres | verified from manuscript |
| Pixel registration | PGDA/GMT pixel-registered centres; raw GeoTIFF carries `RasterPixelIsArea` metadata | verified source/header; readback must apply/verify half-pixel convention |
| Row direction | infer only from the acquired file affine transform; no independent public declaration found | unresolved |

## SPICE compatibility rule

Do not use a generic `MOON_ME` alias without recording what it resolves to. A simulation must pin: (a) the DE421-compatible lunar FK; (b) its matching lunar orientation/binary PCK; (c) the planetary ephemeris and leap-seconds kernels; and (d) their checksums. The adapter must assert the loaded frame identity before transforming raster-derived body-fixed positions. Mixing `IAU_MOON`, a current generic `MOON_ME` alias, or a later ephemeris without a documented transform is rejected.

## Mandatory implementation interpretation

Use source X/Y metres directly when sampling the raster. Record column/row-to-X/Y transform from the file actually acquired; do not reconstruct it from this document. Then transform X/Y to body-fixed coordinates using a transformation proven compatible with the acquired CRS and the SPICE frame/kernel set. Keep height units as metres and preserve `NaN`.

## Remaining reference limits

The embedded GeoTIFF citation string identifies the geographic coordinate system, datum, and ellipsoid as `unnamed/unknown`; no authority WKT/EPSG-style identifier was found in the inspected header. The public sources above supply an authoritative equivalent projection/frame/vertical definition, but the exact historical DE421 FK/PCK file set and raster row orientation must be verified at kernel/ingest acceptance. Additionally, GeoTIFF raster-type metadata and the PGDA wording need readback reconciliation to prevent a half-pixel convention error.

The 2023 80 m and 240 m COG headers instead cite `Moon (2015) - Sphere / Ocentric / South Polar`; their numeric GeoTIFF projection-parameter block matches Site01's. This is strong compatibility evidence but not a waiver of the readback/kernel gate; see [MULTI_SCALE_DEM_COMPATIBILITY.md](MULTI_SCALE_DEM_COMPATIBILITY.md).

**Do not implement SPICE/local-ENU conversion until the manifest pins and verifies the historical DE421-compatible kernel set and the ingest test confirms pixel transform behaviour. These are implementation gates, not a reason to fabricate a conversion.**
