"""Safe raster inspection with no interpretation of missing terrain as clear terrain."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import rasterio
from rasterio.errors import RasterioError

from simulator.data_validation.models import PixelRegistration, RasterMetadata


class RasterInspectionError(RuntimeError):
    """Raised when a raster cannot be safely opened or described."""


def _pixel_registration(tags: dict[str, str]) -> PixelRegistration:
    value = tags.get("AREA_OR_POINT", "").strip().lower()
    if value == "area":
        return PixelRegistration.AREA
    if value == "point":
        return PixelRegistration.POINT
    return PixelRegistration.UNKNOWN


def inspect_raster(path: Path, *, inspect_content: bool = True) -> RasterMetadata:
    """Read metadata and finite-value coverage from a local raster.

    The function performs no reprojection, interpolation, gap filling, or terrain
    interpretation. `NaN` designated as nodata remains a coverage gap.
    """
    try:
        with rasterio.open(path) as dataset:
            tags = {str(key): str(value) for key, value in dataset.tags().items()}
            crs_wkt = dataset.crs.to_wkt() if dataset.crs else None
            transform = tuple(float(value) for value in dataset.transform[:6])
            bounds = (
                dataset.bounds.left,
                dataset.bounds.bottom,
                dataset.bounds.right,
                dataset.bounds.top,
            )
            metadata = RasterMetadata(
                path=path,
                driver=dataset.driver,
                width=dataset.width,
                height=dataset.height,
                band_count=dataset.count,
                dtypes=tuple(dataset.dtypes),
                crs_wkt=crs_wkt,
                transform=transform,
                bounds=tuple(float(value) for value in bounds),
                resolution=tuple(float(abs(value)) for value in dataset.res),
                nodata=dataset.nodata,
                pixel_registration=_pixel_registration(tags),
                tags=tags,
                tiled=bool(dataset.is_tiled),
                block_shapes=tuple((int(row), int(column)) for row, column in dataset.block_shapes),
                compression=dataset.compression.value if dataset.compression else None,
                overview_count=len(dataset.overviews(1)) if dataset.count else 0,
            )
            if not inspect_content:
                return metadata

            values = dataset.read(masked=False)
    except (OSError, RasterioError, ValueError) as error:
        raise RasterInspectionError(f"Unable to inspect raster '{path}': {error}") from error

    numeric = np.issubdtype(values.dtype, np.floating)
    nan_mask = np.isnan(values) if numeric else np.zeros(values.shape, dtype=bool)
    positive_infinity = np.isposinf(values) if numeric else np.zeros(values.shape, dtype=bool)
    negative_infinity = np.isneginf(values) if numeric else np.zeros(values.shape, dtype=bool)
    if metadata.nodata is not None and np.isfinite(metadata.nodata):
        nodata_mask = values == metadata.nodata
    else:
        nodata_mask = False
    valid_mask = ~(nodata_mask | nan_mask | positive_infinity | negative_infinity)
    return replace(
        metadata,
        valid_data_fraction=float(np.mean(valid_mask)),
        nan_fraction=float(np.mean(nan_mask)),
        positive_infinity_count=int(np.sum(positive_infinity)),
        negative_infinity_count=int(np.sum(negative_infinity)),
    )
