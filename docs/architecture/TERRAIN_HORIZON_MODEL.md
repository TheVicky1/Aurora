# Terrain horizon model

```mermaid
flowchart TD
 O[Observer and height] --> E[MOON_ME Cartesian / local ENU]
 D[DEM pixels + source CRS] --> E
 E --> R[Sample rays by azimuth and distance]
 R --> K[Account for lunar curvature]
 K --> H[Maximum apparent elevation H(azimuth)]
 S[Sun disk] --> V[Compare disk against skyline]
 X[Earth disk] --> V
 H --> V
 V --> Z[Visible fraction and event windows]
```

Sampling distance, azimuth step, nodata behavior, observer datum, and interpolation must be stored with each result.
