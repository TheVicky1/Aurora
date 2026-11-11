"""Safe bounded-memory raster inspection with no interpretation of missing terrain as zero."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import rasterio
from rasterio.errors import RasterioError

from simulator.data_validation.integrity import inspect_file_signature
from simulator.data_validation.models import PixelRegistration, RasterMetadata
from simulator.geodesy.datum import LUNAR_REFERENCE_RADIUS_M


class RasterInspectionError(RuntimeError):
    """Raised when a raster cannot be safely opened, decoded, or described."""


def _pixel_registration(tags: dict[str, str]) -> PixelRegistration:
    """Resolve GDAL `AREA_OR_POINT` tag to an explicit pixel registration enum."""
    value = tags.get("AREA_OR_POINT", "").strip().lower()
    if value == "area":
        return PixelRegistration.AREA
    if value == "point":
        return PixelRegistration.POINT
    return PixelRegistration.UNKNOWN


def source_nodata_mask(buffer: np.ndarray, nodata: float | int | None) -> np.ndarray:
    """Compute a boolean NoData mask in `buffer`'s source dtype prior to numeric widening."""
    if nodata is None or not bool(np.isfinite(nodata)):
        return np.zeros(buffer.shape, dtype=bool)
    dtype = buffer.dtype
    if np.issubdtype(dtype, np.floating):
        return buffer == dtype.type(nodata)
    if np.issubdtype(dtype, np.integer):
        if isinstance(nodata, float) and not nodata.is_integer():
            return np.zeros(buffer.shape, dtype=bool)
        int_nodata = int(nodata)
        info = np.iinfo(dtype)
        if int_nodata < info.min or int_nodata > info.max:
            return np.zeros(buffer.shape, dtype=bool)
        return buffer == dtype.type(int_nodata)
    try:
        return buffer == dtype.type(nodata)
    except (OverflowError, TypeError, ValueError):
        return np.zeros(buffer.shape, dtype=bool)


def _scan_raster_blocks(
    dataset: rasterio.DatasetReader, nodata: float | int | None
) -> dict[str, float | int | None]:
    """Decode every band/block incrementally to bound RAM and catch truncated tiles."""
    total_cells = 0
    valid_cells = 0
    nan_cells = 0
    pos_inf_cells = 0
    neg_inf_cells = 0
    min_elevation: float | None = None
    max_elevation: float | None = None

    has_finite_nodata = nodata is not None and bool(np.isfinite(nodata))
    for band_idx in range(1, dataset.count + 1):
        dtype = np.dtype(dataset.dtypes[band_idx - 1])
        is_float = np.issubdtype(dtype, np.floating)
        for _, window in dataset.block_windows(band_idx):
            buffer = np.empty((window.height, window.width), dtype=dtype)
            dataset.read(band_idx, window=window, out=buffer, masked=False)
            total_cells += int(buffer.size)
            if is_float:
                nan_mask = np.isnan(buffer)
                pos_inf_mask = np.isposinf(buffer)
                neg_inf_mask = np.isneginf(buffer)
            else:
                nan_mask = np.zeros(buffer.shape, dtype=bool)
                pos_inf_mask = nan_mask
                neg_inf_mask = nan_mask
            if has_finite_nodata:
                nodata_mask = source_nodata_mask(buffer, nodata)
            else:
                nodata_mask = np.zeros(buffer.shape, dtype=bool)
            valid_mask = ~(nodata_mask | nan_mask | pos_inf_mask | neg_inf_mask)

            nan_cells += int(np.sum(nan_mask))
            pos_inf_cells += int(np.sum(pos_inf_mask))
            neg_inf_cells += int(np.sum(neg_inf_mask))
            valid_here = int(np.sum(valid_mask))
            valid_cells += valid_here
            if band_idx == 1 and valid_here > 0:
                valid_vals = buffer[valid_mask]
                block_min = float(np.min(valid_vals))
                block_max = float(np.max(valid_vals))
                min_elevation = (
                    block_min if min_elevation is None else min(min_elevation, block_min)
                )
                max_elevation = (
                    block_max if max_elevation is None else max(max_elevation, block_max)
                )

    valid_fraction = valid_cells / total_cells if total_cells > 0 else 0.0
    nan_fraction = nan_cells / total_cells if total_cells > 0 else 0.0
    min_radius = LUNAR_REFERENCE_RADIUS_M + min_elevation if min_elevation is not None else None
    return {
        "valid_data_fraction": float(valid_fraction),
        "nan_fraction": float(nan_fraction),
        "positive_infinity_count": pos_inf_cells,
        "negative_infinity_count": neg_inf_cells,
        "min_elevation_m": min_elevation,
        "max_elevation_m": max_elevation,
        "min_physical_radius_m": min_radius,
    }


def inspect_raster(path: Path, *, inspect_content: bool = True) -> RasterMetadata:
    """Read metadata and bounded-RAM finite-value coverage from a local raster.

    The function performs no reprojection, interpolation, gap filling, or
    overview downsampling. Reading blocks directly verifies full-resolution IFD 0
    readability and catches truncated/corrupt compressed tiles.
    """
    try:
        signature = inspect_file_signature(path)
        if path.suffix.lower() in {".tif", ".tiff", ".geotiff"} and signature not in {
            "TIFF",
            "BIGTIFF",
        }:
            raise RasterInspectionError(
                f"Invalid binary signature '{signature}' for raster '{path.name}'."
            )
        if signature in {"HTML_OR_XML_ERROR_PAGE", "GIT_LFS_POINTER"}:
            raise RasterInspectionError(
                f"Deceptive payload signature '{signature}' rejected for '{path.name}'."
            )
    except OSError as error:
        raise RasterInspectionError(f"Unable to inspect raster '{path}': {error}") from error

    try:
        with rasterio.open(path) as dataset:
            tags = {str(key): str(value) for key, value in dataset.tags().items()}
            img_tags = {
                str(key): str(value) for key, value in dataset.tags(ns="IMAGE_STRUCTURE").items()
            }
            crs_wkt = dataset.crs.to_wkt() if dataset.crs else None
            transform = tuple(float(value) for value in dataset.transform[:6])
            bounds = (
                dataset.bounds.left,
                dataset.bounds.bottom,
                dataset.bounds.right,
                dataset.bounds.top,
            )
            tiled = bool(dataset.profile.get("tiled", False))
            overview_count = len(dataset.overviews(1)) if dataset.count else 0
            is_cog_compatible = tiled and (
                img_tags.get("LAYOUT", "").upper() == "COG" or overview_count > 0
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
                tiled=tiled,
                block_shapes=tuple((int(row), int(col)) for row, col in dataset.block_shapes),
                compression=dataset.compression.value if dataset.compression else None,
                overview_count=overview_count,
                is_cog_compatible=is_cog_compatible,
                base_ifd_selected=True,
                file_signature=signature,
            )
            if not inspect_content:
                return metadata

            stats = _scan_raster_blocks(dataset, metadata.nodata)
    except (OSError, RasterioError, ValueError) as error:
        raise RasterInspectionError(f"Unable to inspect raster '{path}': {error}") from error

    return replace(
        metadata,
        valid_data_fraction=stats["valid_data_fraction"],  # type: ignore[arg-type]
        nan_fraction=stats["nan_fraction"],  # type: ignore[arg-type]
        positive_infinity_count=stats["positive_infinity_count"],  # type: ignore[arg-type]
        negative_infinity_count=stats["negative_infinity_count"],  # type: ignore[arg-type]
        min_elevation_m=stats["min_elevation_m"],
        max_elevation_m=stats["max_elevation_m"],
        min_physical_radius_m=stats["min_physical_radius_m"],
    )
