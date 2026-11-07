# GeoTIFF, BigTIFF, and COG support

Rasterio inspection records driver, dimensions, CRS, affine transform, bounds, nodata, dtype, tiling, block dimensions, compression, and overview count. Synthetic tests create and inspect a small tiled BigTIFF when the installed GDAL driver supports `BIGTIFF=YES`; the current environment passed that test.

This establishes readable GTiff/BigTIFF metadata and partial/block-oriented layout information. It does **not** prove Cloud Optimized GeoTIFF conformance: COG ordering, range-read behavior, overview placement, and HTTP-serving semantics need a dedicated COG validator or external tool once real private inputs are authorized.
