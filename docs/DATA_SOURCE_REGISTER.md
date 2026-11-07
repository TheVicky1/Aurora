# Data source register

No scientific dataset has been downloaded in this increment. Sizes must be recorded from the selected product manifest before acquisition; no value below is inferred.

| Dataset | Authoritative source | Purpose | Coverage / format | Resolution / uncertainty | Priority | Status |
|---|---|---|---|---|---|---|
| LOLA Site01 / Connecting Ridge suite | [GSFC PGDA product 78](https://pgda.gsfc.nasa.gov/products/78) | first near-field terrain, slope, coverage and uncertainty slice | X=[−19,000,−3,000] m, Y=[−20,000,−4,000] m in south-polar stereographic `MOON_ME`; GeoTIFF | 5 m nominal grid; product reports regional median Z RMS ~0.30–0.50 m and slope RMS ~1.5–2.5°; effective resolution varies with interpolation | P0 | **Proposed; not acquisition-ready.** Blocking CRS/vertical-reference and redistribution-term evidence; Site01 alone is near-field only. |
| LOLA broader products | [GSFC PGDA product 78](https://pgda.gsfc.nasa.gov/products/78) | site coverage fallback | verify before use | product-specific | P0 | Not yet assessed |
| LOLA 80°S regional LDEM | [GSFC PGDA product 90](https://pgda.gsfc.nasa.gov/products/90) | 5–100 km horizon band | X/Y ±304 km; 80–90°S; BigTIFF COG | 80 m `LDEM_80S_80MPP_ADJ.TIF`, 189,158,392 B; aligned LDEC/effective-resolution/error files header-verified | P0 | Proposed; scientific metadata verified, product terms pending |
| LOLA 60°S distant LDEM | [GSFC PGDA product 90](https://pgda.gsfc.nasa.gov/products/90) | >100 km horizon band | X/Y ±931.2 km; 60–90°S; BigTIFF COG | 240 m `LDEM_60S_240MPP_ADJ.TIF`, 218,961,039 B; aligned effective-resolution/error files header-verified | P1 | Proposed; scientific metadata verified, product terms pending |
| South-pole mosaic | [GSFC PGDA product 81](https://pgda.gsfc.nasa.gov/products/81) | regional candidate search | verify before use | product-specific | P1 | Not yet assessed |
| Enhanced SDEM | [GSFC PGDA product 104](https://pgda.gsfc.nasa.gov/products/104) | higher-detail terrain comparison | verify before use | product-specific | P1 | Not yet assessed |
| SPICE kernels | [NAIF](https://naif.jpl.nasa.gov/naif/) | frames, orientation, Sun/Earth geometry | kernel types/version manifest | kernel-specific | P0 | Investigated; manifest pending |
| Horizons | [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/manual.html) | independent reference ephemerides | API/browser tables | provider/configuration-specific | P0 | Investigated; reference cases pending |
| Lunar Site Analysis catalogue | [NASA catalogue](https://software.nasa.gov/software/LEW-20529-1) | methodology reference | catalogue entry | not a reusable source release | P1 | Investigated; reuse prohibited pending permission |

The selected Site01 suite uses south-polar stereographic X/Y metres in the `MOON_ME` frame of DE421 and includes LDEM, slope, uncertainty, LDEC, and clones. Metadata-only inspection established exact raster dimensions, native projected footprint, `NaN` nodata, source byte sizes, ETag, and modification times. SHA-256, full CRS WKT, vertical datum detail, and redistribution terms remain acquisition/validation gates. Store immutable originals below `data/raw`, derived products separately, and never commit them.
