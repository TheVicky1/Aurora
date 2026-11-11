# GeoTIFF, BigTIFF, and COG support

`inspector.py` records GDAL driver, dimensions, CRS, affine transform, bounds, nodata, dtype, tiling, block dimensions, compression, overview count, base-IFD selection (`OVERVIEW_LEVEL is None`), `IMAGE_STRUCTURE.LAYOUT=COG` detection, and raw TIFF/BigTIFF IFD-0 GeoTIFF keys (`ModelPixelScaleTag` `33550`, `ModelTiepointTag` `33922`, `ModelTransformationTag` `34264`, `GeoKeyDirectoryTag` `34735` including `GTRasterTypeGeoKey` `1025`, `GeoDoubleParamsTag` `34736`, and `GeoAsciiParamsTag` `34737`), rejecting contradictions between `AREA_OR_POINT` and `GTRasterTypeGeoKey`.

`normalize_raster_to_cog()` in `services/simulator/src/simulator/data_validation/normalization.py` produces validated Cloud-Optimized GeoTIFF outputs (`LAYOUT=COG` via GDAL's `COG` driver) with internal power-of-two tiling and internal overviews without mutating source files (`source != output` + independent pre/post SHA-256 verification):
- Continuous terrain bands (`BandRole.ELEVATION`, `BandRole.SLOPE`, `BandRole.EFFRES`, `BandRole.UNCERTAINTY`) normalize to `float32` (`nodata=NaN`) with `AVERAGE` overview resampling.
- Categorical/mask bands (`BandRole.MASK`, `BandRole.LDEC`) preserve native integer/boolean sample dtypes and explicit `nodata` values when `preserve_categorical_dtype=True` and enforce `NEAREST` overview resampling so discrete classes/counts are never corrupted.
- Pixel registration (`AREA_OR_POINT`) is preserved verbatim without silent half-pixel shifting.
- Note: Local `LAYOUT=COG` generation and inspection do **not** validate remote HTTP `/vsicurl/` range-read serving behavior or external upstream COG byte ordering prior to Step 11–13 local inspection of real NASA downloads.
