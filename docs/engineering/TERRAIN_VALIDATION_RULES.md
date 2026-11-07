# Terrain validation rules

Fatal errors include unreadable rasters, missing required CRS or nodata, invalid transforms/bounds, infinite values, no valid cells, manifest size/hash mismatches, and incompatible elevation/uncertainty grids. Missing checksum is `NOT_EVALUATED`, never a claim of integrity.

Warnings and `NOT_EVALUATED` findings are retained rather than converted into passes. A missing declared expectation, an unknown pixel registration, or a missing scientific comparison threshold remains explicitly unresolved.

Multi-scale checks establish only compatible metadata: common CRS, increasing nominal resolution, overlapping bounds, and aligned grid origins. They do not validate a resampling kernel, seam behavior, vertical datum equivalence, slope accuracy, or horizon suitability. Those require accepted real data and dedicated scientific tests.

No validator infers missing metadata. No validator changes values, reprojects data, fills nodata, or silently aligns grids.
