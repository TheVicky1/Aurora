"""Synthetic raster writer used only by terrain-validation tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin


def write_raster(
    path: Path,
    data: np.ndarray | None = None,
    *,
    crs: str | None = "EPSG:3857",
    transform=None,
    nodata: float | None = np.nan,
    dtype: str = "float32",
    role: str = "elevation",
    tiled: bool = False,
    bigtiff: bool = False,
    vertical_reference: str = "synthetic_test_datum",
) -> Path:
    """Write a tiny, explicitly synthetic GeoTIFF with predictable metadata."""
    values = np.asarray(data if data is not None else np.arange(16).reshape(4, 4), dtype=dtype)
    transform = transform or from_origin(0, 240, 5, 5)
    profile = {
        "driver": "GTiff",
        "height": values.shape[0],
        "width": values.shape[1],
        "count": 1,
        "dtype": dtype,
        "transform": transform,
        "nodata": nodata,
        "tiled": tiled,
    }
    if crs:
        profile["crs"] = crs
    if bigtiff:
        profile["BIGTIFF"] = "YES"
    with rasterio.open(path, "w", **profile) as dataset:
        dataset.write(values, 1)
        dataset.update_tags(
            SYNTHETIC="true",
            SYNTHETIC_COORDINATE_MODEL="AURORA_SYNTHETIC_LON_LAT_DEG_V1",
            GENERATOR_VERSION="d1-03",
            AREA_OR_POINT="Area",
            LAYER_ROLE=role,
            UNITS="m",
            VERTICAL_REFERENCE=vertical_reference,
        )
    return path
