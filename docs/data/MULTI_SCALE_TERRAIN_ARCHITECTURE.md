# Multi-scale terrain architecture

## Decision

Use a nested, provenance-preserving terrain model. Each sample carries its source, resolution, uncertainty layers, coverage state, and interpolation method. A higher-resolution layer never silently substitutes for missing coverage beyond its edge.

```mermaid
flowchart LR
  N[Site01 5 m LDEM<br/>0–5 km near field] --> H[Per-azimuth skyline merger]
  R[80–90°S 80 m LDEM<br/>5–100 km regional field] --> H
  D[60–90°S 240 m LDEM<br/>>100 km distant field] --> H
  H --> V{Coverage complete for ray?}
  V -- yes --> C[Terrain visibility evaluated]
  V -- partial --> P[Terrain visibility partially evaluated]
  V -- absent/nodata/edge --> U[Unknown visibility — never clear]
```

The distance bands are an initial architecture derived from the [published Site01 methodology](https://ntrs.nasa.gov/api/citations/20205009660/downloads/Mike%20Barker_%20Paper_%20Improved%20Lola.pdf), which uses 5 m below 5 km, 80 m from 5–100 km, and 240 m farther away. They are not an accuracy claim and require a later convergence study.

## Candidate layers

| Role | Proposed official product | Coverage / nominal grid | Published size | Why selected | Status |
|---|---|---|---:|---|---|
| Near | Site01 5 m suite | 16 × 16 km; Site01 | 195.41 MiB for selected six files | aligned elevation, count, Z/slope uncertainty and ROI package | acquisition blocked pending terms |
| Regional | `LDEM_80S_80MPP_ADJ.TIF` | 80–90°S, 80 m | 189,158,392 B verified | directly matches published 5–100 km band and shares `MOON_ME`/DE421 convention | header verified; terms pending |
| Regional diagnostics | `LDEC_80S_80MPP_ADJ.TIF`, `*_EFFRES.TIF`, `*_ERR.TIF` | 80–90°S, 80 m | 620,695,074 B verified combined | return density, effective-resolution and height-error context | header verified; terms pending |
| Distant | `LDEM_60S_240MPP_ADJ.TIF` + `*_EFFRES.TIF` + `*_ERR.TIF` | 60–90°S, 240 m | 745,797,917 B verified combined | matches published beyond-100-km band | header verified; terms pending |
| High-detail comparison | 2025 selected-region SDEMs | 13 selected regions, 5 m | archive size not assessed | resolves short-scale features where imagery permits | not a baseline layer |
| Not selected | 87–90°S 5 m mosaic | 87–90°S, 5 m | 3.3 GB elevation; 4.9 GB slope | broad high-resolution coverage | disproportionate for first slice; no listed per-pixel Z uncertainty |

The [2023 PGDA large-area catalogue](https://pgda.gsfc.nasa.gov/products/90) states these are COGs in south-polar stereographic X/Y metres and `MOON_ME` of DE421; it publishes the sizes above. It also documents LDEC, effective-resolution, height-error and slope-error product families.

## Boundary and reference rules

1. Store raw layers immutable and transform no raw elevation in place.
2. Convert each layer to the same explicitly pinned body/frame convention before merging; reject a layer that cannot prove this compatibility.
3. Evaluate rays from near to far. At each transition, use the source layer only in its declared distance band; compare overlap elevations in a validation report before blending is ever enabled.
4. No vertical offset, resampling, seam correction, or gap filling is permitted without a recorded method, input hashes, uncertainty effect, and independent test.
5. A ray must report which bands were sampled, maximum usable distance, nodata/edge encounter, and whether its terrain visibility is fully evaluated, partially evaluated, or unknown.

The initial Site01 acquisition remains independently useful for near-field validation, slopes, and ingestion work, but full-horizon functionality is blocked until at least the regional/distant source selection and compatibility review are complete.
