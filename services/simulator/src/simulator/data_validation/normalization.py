"""Controlled non-destructive terrain raster normalization into tiled/COG GeoTIFF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from rasterio.shutil import copy as rio_copy
from rasterio.windows import Window

from simulator.data_validation.inspector import inspect_raster, source_nodata_mask
from simulator.data_validation.integrity import sha256_file
from simulator.data_validation.models import BandRole, PixelRegistration


class NormalizationError(ValueError):
    """Raised when raster normalization violates safety, integrity, or immutability bounds."""


@dataclass(frozen=True)
class NormalizedRasterResult:
    """Lineage and structural record for a normalized product written outside raw storage."""

    source_sha256: str
    output_sha256: str
    source_size_bytes: int
    output_size_bytes: int
    width: int
    height: int
    dtype: str
    nodata_value: float | int | None
    pixel_registration: PixelRegistration
    tiled: bool
    block_size: int
    tile_count: int
    is_cog_compatible: bool = False
    overview_count: int = 0
    band_role: BandRole = BandRole.ELEVATION


def normalize_raster_to_cog(
    source_path: Path,
    output_path: Path,
    expected_source_sha256: str,
    *,
    block_size: int = 512,
    compression: str = "DEFLATE",
    vertical_datum_tag: str = "MOON_ME_SPHERE_R1737400M_PROVISIONAL",
    band_role: BandRole = BandRole.ELEVATION,
    preserve_categorical_dtype: bool = True,
) -> NormalizedRasterResult:
    """Create a validated Cloud-Optimized GeoTIFF (`LAYOUT=COG`) without mutating source.

    Continuous terrain layers normalize to `float32` with `NaN` NoData and `AVERAGE`
    COG overviews. Integer/categorical `MASK` and `LDEC` rasters preserve native
    integer/categorical dtypes + explicit NoData with `NEAREST` overview resampling
    when `preserve_categorical_dtype=True`. Pixel registration (`AREA_OR_POINT`) is
    carried verbatim without silent half-pixel shifting, and source SHA-256 verifies
    before and independently after write.
    """
    if source_path.resolve() == output_path.resolve():
        raise NormalizationError("Normalization must be non-destructive (output != source).")
    observed_src_sha = sha256_file(source_path)
    if observed_src_sha.lower() != expected_source_sha256.lower():
        raise NormalizationError("Source SHA-256 verification failed prior to normalization.")

    meta = inspect_raster(source_path, inspect_content=True, band_role=band_role)
    if meta.pixel_registration is PixelRegistration.UNKNOWN:
        raise NormalizationError("Source raster lacks explicit AREA_OR_POINT registration.")
    if meta.band_count < 1:
        raise NormalizationError("Source raster has no bands.")

    src_dtype = np.dtype(meta.dtypes[0])
    keep_integer = (
        preserve_categorical_dtype
        and band_role in {BandRole.MASK, BandRole.LDEC}
        and (np.issubdtype(src_dtype, np.integer) or src_dtype == np.bool_)
    )
    out_dtype = src_dtype.name if keep_integer else "float32"
    out_nodata: float | int | None = meta.nodata if keep_integer else float("nan")
    resampling_mode = "NEAREST" if band_role in {BandRole.MASK, BandRole.LDEC} else "AVERAGE"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    stage_tmp = output_path.with_suffix(".stage.tmp")
    cog_tmp = output_path.with_suffix(".norm.tmp")
    eff_block = max(16, min(block_size, ((meta.width + 15) // 16) * 16))
    # GDAL COG driver expects power-of-2 block sizes >= 16 (and >=16 aligned).
    if eff_block & (eff_block - 1) != 0:
        pow2 = 16
        while pow2 * 2 <= eff_block:
            pow2 *= 2
        eff_block = pow2
    tile_cols = max(1, (meta.width + eff_block - 1) // eff_block)
    tile_rows = max(1, (meta.height + eff_block - 1) // eff_block)
    tile_count = tile_cols * tile_rows

    try:
        with rasterio.open(source_path) as src:
            stage_profile = {
                "driver": "GTiff",
                "width": src.width,
                "height": src.height,
                "count": 1,
                "dtype": out_dtype,
                "crs": src.crs,
                "transform": src.transform,
                "nodata": out_nodata,
                "tiled": True,
                "blockxsize": eff_block,
                "blockysize": eff_block,
                "BIGTIFF": "IF_SAFER",
            }
            with rasterio.open(stage_tmp, "w", **stage_profile) as dst:
                dst.update_tags(
                    AREA_OR_POINT="Area"
                    if meta.pixel_registration is PixelRegistration.AREA
                    else "Point",
                    VERTICAL_REFERENCE=vertical_datum_tag,
                    BAND_ROLE=band_role.value,
                    SOURCE_SHA256=observed_src_sha.lower(),
                    NORMALIZATION_VERSION="aurora-g3-cog-v2",
                )
                for row_off in range(0, src.height, eff_block):
                    row_h = min(eff_block, src.height - row_off)
                    for col_off in range(0, src.width, eff_block):
                        col_w = min(eff_block, src.width - col_off)
                        window = Window(col_off, row_off, col_w, row_h)
                        buf = src.read(1, window=window, masked=False)
                        if keep_integer:
                            out_arr = buf.astype(src_dtype, copy=False)
                        else:
                            nodata_mask = source_nodata_mask(buf, src.nodata)
                            out_arr = buf.astype(np.float32, copy=True)
                            if np.any(nodata_mask):
                                out_arr[nodata_mask] = np.float32(np.nan)
                            out_arr[~np.isfinite(out_arr)] = np.float32(np.nan)
                        dst.write(out_arr, 1, window=window)

        rio_copy(
            stage_tmp,
            cog_tmp,
            driver="COG",
            BLOCKSIZE=eff_block,
            COMPRESS=compression,
            BIGTIFF="IF_SAFER",
            OVERVIEWS="IGNORE_EXISTING",
            RESAMPLING=resampling_mode,
        )
        if sha256_file(source_path).lower() != observed_src_sha.lower():
            raise NormalizationError(
                f"Source raster '{source_path.name}' changed during COG normalization."
            )
        cog_tmp.replace(output_path)
    finally:
        stage_tmp.unlink(missing_ok=True)
        cog_tmp.unlink(missing_ok=True)

    out_sha = sha256_file(output_path)
    out_meta = inspect_raster(output_path, inspect_content=False, band_role=band_role)
    needs_overviews = out_meta.width > eff_block or out_meta.height > eff_block
    if not out_meta.tiled or not out_meta.is_cog_compatible:
        raise NormalizationError(
            f"Normalized output '{output_path.name}' failed independent Cloud-Optimized GeoTIFF "
            f"(LAYOUT=COG) verification (tiled={out_meta.tiled}, cog={out_meta.is_cog_compatible})."
        )
    if needs_overviews and out_meta.overview_count <= 0:
        raise NormalizationError(
            f"Normalized COG '{output_path.name}' missing internal overviews for multi-tile extent."
        )
    if out_meta.dtypes[0] != out_dtype:
        raise NormalizationError(
            f"Normalized COG dtype '{out_meta.dtypes[0]}' != expected '{out_dtype}'."
        )
    return NormalizedRasterResult(
        source_sha256=observed_src_sha.lower(),
        output_sha256=out_sha.lower(),
        source_size_bytes=source_path.stat().st_size,
        output_size_bytes=output_path.stat().st_size,
        width=out_meta.width,
        height=out_meta.height,
        dtype=out_dtype,
        nodata_value=out_nodata,
        pixel_registration=out_meta.pixel_registration,
        tiled=out_meta.tiled,
        block_size=eff_block,
        tile_count=tile_count,
        is_cog_compatible=out_meta.is_cog_compatible,
        overview_count=out_meta.overview_count,
        band_role=band_role,
    )
