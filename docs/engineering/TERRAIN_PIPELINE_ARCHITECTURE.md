# Terrain pipeline architecture

The D1-04 pipeline implements:

`DISCOVER → IDENTIFY → INSPECT → VALIDATE → REGISTER → REPORT`

`TerrainDataPipeline` resolves a manifest-relative file below a configurable root, validates the manifest, runs the D1-03 integrity and raster validators, conditionally evaluates supplied uncertainty and three-tier relationships, derives coverage, and registers only when fatal findings are absent. Unavailable optional inputs generate explicit `NOT_EVALUATED` findings rather than silent skips.

The pipeline is local-only. It does not acquire files, access the network, merge/resample DEMs, calculate horizons, or expose raw rasters through the API.
