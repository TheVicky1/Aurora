"""Controlled non-destructive terrain raster normalization into tiled/COG GeoTIFF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

from simulator.data_validation.inspector import inspect_raster, source_nodata_mask
from simulator.data_validation.integrity import sha256_file
from simulator.data_validation.models import PixelRegistration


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
    nodata_value: float
    pixel_registration: PixelRegistration
    tiled: bool
    block_size: int
    tile_count: int


def normalize_raster_to_cog(
    source_path: Path,
    output_path: Path,
    expected_source_sha256: str,
    *,
    block_size: int = 512,
    compression: str = "DEFLATE",
    vertical_datum_tag: str = "MOON_ME_SPHERE_R1737400M_PROVISIONAL",
) -> NormalizedRasterResult:
    """Create a normalized float32 tiled GeoTIFF derivative without mutating the source raster.

    NoData cells and non-finite sentinels are preserved strictly as `NaN` (never
    converted to zero), pixel registration (`AREA_OR_POINT`) is carried verbatim
    without silent half-pixel shifting, and source SHA-256 must verify first.
    """
    if source_path.resolve() == output_path.resolve():
        raise NormalizationError("Normalization must be non-destructive (output != source).")
    observed_src_sha = sha256_file(source_path)
    if observed_src_sha.lower() != expected_source_sha256.lower():
        raise NormalizationError("Source SHA-256 verification failed prior to normalization.")

    meta = inspect_raster(source_path, inspect_content=True)
    if meta.pixel_registration is PixelRegistration.UNKNOWN:
        raise NormalizationError("Source raster lacks explicit AREA_OR_POINT registration.")
    if meta.band_count < 1:
        raise NormalizationError("Source raster has no bands.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".norm.tmp")
    eff_block = max(16, min(block_size, ((meta.width + 15) // 16) * 16))
    try:
        with rasterio.open(source_path) as src:
            src_dtype = np.dtype(src.dtypes[0])
            profile = {
                "driver": "GTiff",
                "width": src.width,
                "height": src.height,
                "count": 1,
                "dtype": "float32",
                "crs": src.crs,
                "transform": src.transform,
                "nodata": float("nan"),
                "tiled": True,
                "blockxsize": eff_block,
                "blockysize": eff_block,
                "compress": compression,
                "BIGTIFF": "IF_SAFER",
            }
            tile_count = 0
            with rasterio.open(tmp_path, "w", **profile) as dst:
                dst.update_tags(
                    AREA_OR_POINT="Area"
                    if meta.pixel_registration is PixelRegistration.AREA
                    else "Point",
                    VERTICAL_REFERENCE=vertical_datum_tag,
                    SOURCE_SHA256=observed_src_sha.lower(),
                    NORMALIZATION_VERSION="aurora-g3-v1",
                )
                for row_off in range(0, src.height, eff_block):
                    row_h = min(eff_block, src.height - row_off)
                    for col_off in range(0, src.width, eff_block):
                        col_w = min(eff_block, src.width - col_off)
                        window = Window(col_off, row_off, col_w, row_h)
                        buf = np.empty((window.height, window.width), dtype=src_dtype)
                        src.read(1, window=window, out=buf, masked=False)
                        nodata_mask = source_nodata_mask(buf, src.nodata)
                        out_arr = buf.astype(np.float32, copy=True)
                        if np.any(nodata_mask):
                            out_arr[nodata_mask] = np.float32(np.nan)
                        out_arr[~np.isfinite(out_arr)] = np.float32(np.nan)
                        dst.write(out_arr, 1, window=window)
                        tile_count += 1
        tmp_path.replace(output_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    out_sha = sha256_file(output_path)
    out_meta = inspect_raster(output_path, inspect_content=False)
    return NormalizedRasterResult(
        source_sha256=observed_src_sha.lower(),
        output_sha256=out_sha.lower(),
        source_size_bytes=source_path.stat().st_size,
        output_size_bytes=output_path.stat().st_size,
        width=out_meta.width,
        height=out_meta.height,
        dtype="float32",
        nodata_value=float("nan"),
        pixel_registration=meta.pixel_registration,
        tiled=out_meta.tiled,
        block_size=eff_block,
        tile_count=tile_count,
    )
