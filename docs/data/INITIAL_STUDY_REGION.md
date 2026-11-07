# Initial Site01 study region

## Selected data footprint

The initial geographic dataset subset is the complete, original **Site01 / Connecting Ridge** 16 km × 16 km GeoTIFF suite—not an invented crop. Its source-derived projected bounds (south-polar stereographic `MOON_ME` coordinates in metres) are:

| Axis | Bounds |
|---|---:|
| X | −19,000 to −3,000 m |
| Y | −20,000 to −4,000 m |
| Grid | 3,200 × 3,200 pixels at 5 m |

These values are directly derived from GeoTIFF header scale, tiepoint, dimensions, and embedded source metadata. The selected input coordinate convention remains planetocentric latitude / positive-east longitude, but an exact geographic-latitude/longitude footprint will be produced only after the authoritative raster CRS/vertical convention has been resolved—not approximated manually in documentation.

## Initial analysis eligibility region

For first horizon experiments, only points with a full 6 km radial terrain buffer shall be eligible:

| Axis | Eligibility core |
|---|---:|
| X | −13,000 to −9,000 m |
| Y | −14,000 to −10,000 m |
| Area | 4 km × 4 km |

This is a coverage rule, not a claim that the core contains the safest or most scientifically valuable landing location. The supplied `Site01_ROIs.tgz` geometry will be examined after authorization as a small metadata acquisition; it may refine candidate-site masks but will not change the source raster boundary.

```mermaid
flowchart TB
  A[Site01 source raster: 16 km × 16 km] --> B[6 km coverage buffer]
  B --> C[4 km × 4 km initial eligibility core]
  C --> D[Horizon rays limited to 6 km]
  A --> E[Requests near edge or NaN]
  E --> F[Unknown / incomplete coverage — no visibility inference]
```

Six kilometres is a geometry-constrained initial **near-field** support radius, not a claim that terrain beyond 6 km cannot obstruct low-elevation Sun or Earth. The API must expose missing far-field coverage and cannot return unqualified visibility. The full rationale and required regional layer are in [the terrain-support analysis](LOLA_TERRAIN_SUPPORT_ANALYSIS.md).
