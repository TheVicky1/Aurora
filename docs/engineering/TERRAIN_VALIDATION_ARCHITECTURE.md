# Terrain validation architecture

The `simulator.data_validation` package validates local raster inputs before they can be used by a future terrain pipeline. It is deliberately independent of the API and of any horizon/illumination algorithm.

| Layer | Responsibility | Explicit non-goal |
|---|---|---|
| `inspector` | Read GeoTIFF metadata and finite-value coverage with Rasterio | Reprojecting or filling gaps |
| `integrity` | Check local existence, size, SHA-256, source URL and version | Authorizing a download or redistribution |
| `validators` | Validate declared metadata/content expectations | Inventing scientific thresholds |
| `compatibility` | Require exact paired grids and evaluate tier CRS/resolution/overlap | Merging/resampling tiers or approving a seam |

Validation emits `ValidationFinding` records with a check id, dataset id, status, severity, observed/expected values, and source reference. Callers retain reports for audit; this foundation does not publish raster payloads or expose them through the API.

Current full-content inspection is intended for small synthetic fixtures. Production-scale rasters need a separately reviewed windowed/statistical implementation before ingestion is enabled.

## Integration boundary

Validation must pass before a future terrain adapter is allowed to register a local private path. It does not grant permission to use data, establish terrain scientific accuracy, calculate a horizon, or turn missing coverage into a clear line of sight.
