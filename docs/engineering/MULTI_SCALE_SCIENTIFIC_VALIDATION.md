# Multi-scale scientific validation

Implemented checks distinguish four levels: metadata declarations, geometric compatibility, numerical overlap comparison, and scientific suitability. D1-04 checks CRS declarations, pixel registration, affine/grid origin, bounds overlap, nominal resolution ordering, elevation/uncertainty alignment, units/role tags, nodata/infinity behavior, and configurable numerical-difference thresholds.

No arbitrary elevation tolerance is supplied. Callers must provide a threshold and its units/rationale before a numerical comparison can pass or fail. CRS comparison uses Rasterio/GDAL CRS equivalence rather than raw WKT text. A future real-data adapter still needs authoritative frame, axis-order, horizontal-datum, and vertical-reference evidence before scientific approval.

No checks certify vertical-datum equivalence, resampling seams, coverage suitability for a requested horizon radius, or terrain accuracy.
