"""Safe bounded-memory raster inspection with no interpretation of missing terrain as zero."""

from __future__ import annotations

import struct
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.errors import RasterioError

from simulator.data_validation.integrity import inspect_file_signature
from simulator.data_validation.models import BandRole, PixelRegistration, RasterMetadata
from simulator.geodesy.datum import LUNAR_REFERENCE_RADIUS_M

_TIFF_TYPE_SIZES: dict[int, tuple[int, str]] = {
    1: (1, "B"),  # BYTE
    2: (1, "B"),  # ASCII
    3: (2, "H"),  # SHORT
    4: (4, "I"),  # LONG
    5: (8, "II"),  # RATIONAL
    7: (1, "B"),  # UNDEFINED
    11: (4, "f"),  # FLOAT
    12: (8, "d"),  # DOUBLE
    16: (8, "Q"),  # LONG8 (BigTIFF)
}
_GEOTIFF_TAG_NAMES: dict[int, str] = {
    33550: "ModelPixelScaleTag",
    33922: "ModelTiepointTag",
    34264: "ModelTransformationTag",
    34735: "GeoKeyDirectoryTag",
    34736: "GeoDoubleParamsTag",
    34737: "GeoAsciiParamsTag",
}
_GEOKEY_NAMES: dict[int, str] = {
    1024: "GTModelTypeGeoKey",
    1025: "GTRasterTypeGeoKey",
    2048: "GeographicTypeGeoKey",
    2054: "GeogAngularUnitsGeoKey",
    2057: "GeogSemiMajorAxisGeoKey",
    2058: "GeogSemiMinorAxisGeoKey",
    3072: "ProjectedCSTypeGeoKey",
    3074: "ProjectionGeoKey",
    3075: "ProjCoordTransGeoKey",
    3076: "ProjLinearUnitsGeoKey",
    3080: "ProjNatOriginLongGeoKey",
    3081: "ProjNatOriginLatGeoKey",
    3092: "ProjScaleAtNatOriginGeoKey",
}
_RASTER_TYPE_LABELS = {1: "PixelIsArea", 2: "PixelIsPoint"}


def _read_tiff_tag_values(
    handle: Any,
    endian: str,
    field_type: int,
    count: int,
    value_offset_bytes: bytes,
    inline_limit: int,
) -> list[Any] | str | None:
    if field_type not in _TIFF_TYPE_SIZES or count < 0 or count > 4096:
        return None
    elem_size, fmt_char = _TIFF_TYPE_SIZES[field_type]
    total_bytes = elem_size * count
    if total_bytes <= inline_limit:
        raw = value_offset_bytes[:total_bytes]
    else:
        offset_fmt = f"{endian}Q" if inline_limit == 8 else f"{endian}I"
        offset = struct.unpack(offset_fmt, value_offset_bytes)[0]
        handle.seek(offset)
        raw = handle.read(total_bytes)
        if len(raw) < total_bytes:
            return None
    if field_type == 2:
        return raw.decode("ascii", errors="replace")
    fmt = (
        f"{endian}{count * len(fmt_char) // len(fmt_char)}{fmt_char}" if fmt_char != "II" else None
    )
    if field_type == 5:
        out: list[float] = []
        for idx in range(count):
            num, den = struct.unpack_from(f"{endian}II", raw, idx * 8)
            out.append(float(num / den) if den != 0 else 0.0)
        return out
    assert fmt is not None
    return list(struct.unpack(f"{endian}{count}{fmt_char}", raw))


def _extract_geotiff_ifd0_keys(path: Path) -> dict[str, Any]:
    """Read raw TIFF/BigTIFF IFD-0 GeoTIFF tags (33550/33922/34264/34735-34737)."""
    try:
        with path.open("rb") as handle:
            hdr = handle.read(16)
            if len(hdr) < 8:
                return {}
            if hdr[:2] == b"II":
                endian = "<"
            elif hdr[:2] == b"MM":
                endian = ">"
            else:
                return {}
            magic = struct.unpack(f"{endian}H", hdr[2:4])[0]
            parsed_tags: dict[str, Any] = {
                "tiff_variant": "BigTIFF" if magic == 43 else "ClassicTIFF"
            }
            raw_tags: dict[int, Any] = {}
            if magic == 42:
                ifd_offset = struct.unpack(f"{endian}I", hdr[4:8])[0]
                handle.seek(ifd_offset)
                count_bytes = handle.read(2)
                if len(count_bytes) < 2:
                    return parsed_tags
                entry_count = struct.unpack(f"{endian}H", count_bytes)[0]
                entries = handle.read(min(entry_count, 512) * 12)
                for idx in range(len(entries) // 12):
                    tag_id, ftype, cnt = struct.unpack_from(f"{endian}HHI", entries, idx * 12)
                    if tag_id in _GEOTIFF_TAG_NAMES:
                        val_bytes = entries[idx * 12 + 8 : idx * 12 + 12]
                        raw_tags[tag_id] = _read_tiff_tag_values(
                            handle, endian, ftype, cnt, val_bytes, 4
                        )
            elif magic == 43:
                if len(hdr) < 16:
                    return parsed_tags
                ifd_offset = struct.unpack(f"{endian}Q", hdr[8:16])[0]
                handle.seek(ifd_offset)
                count_bytes = handle.read(8)
                if len(count_bytes) < 8:
                    return parsed_tags
                entry_count = struct.unpack(f"{endian}Q", count_bytes)[0]
                entries = handle.read(min(entry_count, 512) * 20)
                for idx in range(len(entries) // 20):
                    tag_id, ftype, cnt = struct.unpack_from(f"{endian}HHQ", entries, idx * 20)
                    if tag_id in _GEOTIFF_TAG_NAMES:
                        val_bytes = entries[idx * 20 + 12 : idx * 20 + 20]
                        raw_tags[tag_id] = _read_tiff_tag_values(
                            handle, endian, ftype, cnt, val_bytes, 8
                        )
            else:
                return {}

            for tag_id, tag_name in _GEOTIFF_TAG_NAMES.items():
                if tag_id in raw_tags and raw_tags[tag_id] is not None:
                    parsed_tags[tag_name] = raw_tags[tag_id]

            geo_dir = raw_tags.get(34735)
            double_params = raw_tags.get(34736) or []
            ascii_params = raw_tags.get(34737) or ""
            decoded_geokeys: dict[str, Any] = {}
            if isinstance(geo_dir, list) and len(geo_dir) >= 4:
                num_keys = int(geo_dir[3])
                for k_idx in range(num_keys):
                    base = 4 + k_idx * 4
                    if base + 3 >= len(geo_dir):
                        break
                    key_id, tiff_tag_loc, count, val_or_offset = (
                        int(geo_dir[base]),
                        int(geo_dir[base + 1]),
                        int(geo_dir[base + 2]),
                        int(geo_dir[base + 3]),
                    )
                    key_name = _GEOKEY_NAMES.get(key_id, f"GeoKey_{key_id}")
                    if tiff_tag_loc == 0:
                        val: Any = (
                            _RASTER_TYPE_LABELS.get(val_or_offset, val_or_offset)
                            if key_id == 1025
                            else val_or_offset
                        )
                    elif tiff_tag_loc == 34736 and isinstance(double_params, list):
                        slice_vals = double_params[val_or_offset : val_or_offset + count]
                        val = slice_vals[0] if len(slice_vals) == 1 else slice_vals
                    elif tiff_tag_loc == 34737 and isinstance(ascii_params, str):
                        val = ascii_params[val_or_offset : val_or_offset + count].rstrip("|\x00")
                    else:
                        val = None
                    decoded_geokeys[key_name] = val
            if decoded_geokeys:
                parsed_tags["decoded_geokeys"] = decoded_geokeys
            return parsed_tags
    except (OSError, struct.error, ValueError):
        return {}


class RasterInspectionError(RuntimeError):
    """Raised when a raster cannot be safely opened, decoded, or described."""


def _pixel_registration(
    tags: dict[str, str], geotiff_keys: dict[str, Any] | None = None
) -> PixelRegistration:
    """Resolve GDAL `AREA_OR_POINT` tag and reconcile against `GTRasterTypeGeoKey` (1025)."""
    value = tags.get("AREA_OR_POINT", "").strip().lower()
    decoded = (geotiff_keys or {}).get("decoded_geokeys", {})
    raster_type = str(decoded.get("GTRasterTypeGeoKey", "")).strip()
    if value == "area":
        if raster_type == "PixelIsPoint":
            raise RasterInspectionError(
                "Conflicting pixel registration: AREA_OR_POINT='Area' contradicts "
                "GeoTIFF GTRasterTypeGeoKey=PixelIsPoint."
            )
        return PixelRegistration.AREA
    if value == "point":
        if raster_type == "PixelIsArea":
            raise RasterInspectionError(
                "Conflicting pixel registration: AREA_OR_POINT='Point' contradicts "
                "GeoTIFF GTRasterTypeGeoKey=PixelIsArea."
            )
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
    dataset: rasterio.DatasetReader,
    nodata: float | int | None,
    *,
    band_role: BandRole = BandRole.ELEVATION,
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
            buffer = dataset.read(band_idx, window=window, masked=False)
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
    min_radius = (
        LUNAR_REFERENCE_RADIUS_M + min_elevation
        if band_role is BandRole.ELEVATION and min_elevation is not None
        else None
    )
    return {
        "valid_data_fraction": float(valid_fraction),
        "nan_fraction": float(nan_fraction),
        "positive_infinity_count": pos_inf_cells,
        "negative_infinity_count": neg_inf_cells,
        "min_elevation_m": min_elevation,
        "max_elevation_m": max_elevation,
        "min_physical_radius_m": min_radius,
    }


def inspect_raster(
    path: Path,
    *,
    inspect_content: bool = True,
    band_role: BandRole = BandRole.ELEVATION,
) -> RasterMetadata:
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
            tiled_flag = bool(dataset.profile.get("tiled", False))
            overview_count = len(dataset.overviews(1)) if dataset.count else 0
            block_shapes = tuple((int(row), int(col)) for row, col in dataset.block_shapes)
            # GDAL's COG driver emits a single-block stripped IFD (tiled=False)
            # with LAYOUT=COG when the entire raster fits inside one block (e.g. 512x512).
            single_block_cog = bool(
                img_tags.get("LAYOUT", "").upper() == "COG"
                and block_shapes
                and dataset.width <= block_shapes[0][1]
                and dataset.height <= block_shapes[0][0]
            )
            tiled = tiled_flag or single_block_cog
            needs_overviews = bool(
                block_shapes
                and (dataset.width > block_shapes[0][1] or dataset.height > block_shapes[0][0])
            )
            is_cog_compatible = (
                tiled
                and img_tags.get("LAYOUT", "").upper() == "COG"
                and (not needs_overviews or overview_count > 0)
            )
            base_ifd_selected = (
                dataset.options.get("OVERVIEW_LEVEL") is None
                and img_tags.get("RESAMPLED", "").upper() != "TRUE"
                and not str(path).startswith(("GTIFF_DIR:", "SUBDATASET:"))
            )
            geotiff_keys = (
                _extract_geotiff_ifd0_keys(path) if signature in {"TIFF", "BIGTIFF"} else {}
            )
            registration = _pixel_registration(tags, geotiff_keys)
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
                pixel_registration=registration,
                tags=tags,
                tiled=tiled,
                block_shapes=block_shapes,
                compression=dataset.compression.value if dataset.compression else None,
                overview_count=overview_count,
                is_cog_compatible=is_cog_compatible,
                base_ifd_selected=base_ifd_selected,
                file_signature=signature,
                band_role=band_role,
                geotiff_key_metadata=geotiff_keys,
            )
            if not inspect_content:
                return metadata

            stats = _scan_raster_blocks(dataset, metadata.nodata, band_role=band_role)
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
