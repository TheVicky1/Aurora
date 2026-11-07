# Synthetic terrain fixtures

All terrain fixtures are generated during pytest in a temporary directory by `tests/terrain_factory.py`. They are tiny GeoTIFFs with a synthetic projected CRS (`EPSG:3857`), a synthetic vertical tag, and no lunar coordinates, elevations, or NASA payload bytes.

The suite covers valid rasters; elevation/uncertainty pairs; `NaN` nodata; absent CRS/nodata; dimension and datatype mismatches; positive infinity; an empty raster; shifted and disjoint grids; checksum/size mismatches; and deliberately corrupt bytes. The fixtures are deterministic and are never committed as binary assets.

The test factory is not a scientific terrain generator. It is only a controlled input generator for parser and validation behavior.
