# Regional and distant LOLA DEM assessment

## Independently verified product metadata

| Product | Exact official URL basename | Size (HTTP verified) | Last modified | Grid / extent | Native metadata |
|---|---|---:|---|---|---|
| regional elevation | `LDEM_80S_80MPP_ADJ.TIF` | 189,158,392 B | 2023-07-07 | 7,600², 80 m, X/Y ±304 km | BigTIFF COG; float32 Z; `NaN`; `Mean value per bin` |
| regional counts | `LDEC_80S_80MPP_ADJ.TIF` | 115,657,642 B | 2023-06-07 | 7,600², 80 m | BigTIFF COG; float32; `NaN` |
| regional effective res. | `LDEM_80S_80MPP_ADJ_EFFRES.TIF` | 250,228,467 B | 2023-06-03 | 7,600², 80 m | BigTIFF COG; float32; `NaN` |
| regional height error | `LDEM_80S_80MPP_ADJ_ERR.TIF` | 254,808,965 B | 2023-06-03 | 7,600², 80 m | BigTIFF COG; float32; `NaN` |
| distant elevation | `LDEM_60S_240MPP_ADJ.TIF` | 218,961,039 B | 2023-07-07 | 7,760², 240 m, X/Y ±931.2 km | BigTIFF COG; float32 Z; `NaN`; `Mean value per bin` |
| distant effective res. | `LDEM_60S_240MPP_ADJ_EFFRES.TIF` | 259,831,703 B | 2023-06-03 | 7,760², 240 m | BigTIFF COG; float32; `NaN` |
| distant height error | `LDEM_60S_240MPP_ADJ_ERR.TIF` | 267,005,175 B | 2023-06-08 | 7,760², 240 m | BigTIFF COG; float32; `NaN` |

The official source directory is `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/`; files are listed by the [PGDA product 90 catalogue](https://pgda.gsfc.nasa.gov/products/90). The header metadata cites `Moon (2015) - Sphere / Ocentric / South Polar`, while the catalogue identifies `MOON_ME` of DE421. Full product semantics, processing method, and product-specific usage terms still need acceptance review.

## Suitability

The 80 m elevation, count, effective-resolution, and error group supports the proposed intermediate band more defensibly than elevation alone. The 240 m elevation/effective-resolution/error group supports a distant contribution but must not be expected to represent short-wavelength obstacles. At distance `s`, an unresolved height `delta_h` has small-angle angular effect approximately `delta_h / s`; acceptance must be based on a later horizon convergence test, not this heuristic alone.

All large-area products remain **not approved for acquisition**. No semantic version identifier was found beyond names, published metadata, and modification times.
