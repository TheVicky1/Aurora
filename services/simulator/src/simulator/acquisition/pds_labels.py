"""PDS3 .LBL label parser and GeoTIFF cross-validation checks."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import rasterio

from simulator.geodesy import (
    GeodesyError,
    normalize_longitude_east_deg,
    parse_lunar_polar_stereographic_crs,
)

_KV_RE = re.compile(r"^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$")
_NUM_UNIT_RE = re.compile(
    r"^\s*([+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)(?:\s*<([^>]+)>)?\s*$"
)


class PdsLabelError(ValueError):
    """Raised when a PDS3 .LBL file is malformed or conflicts with its raster."""


@dataclass(frozen=True)
class PdsPolarStereographicMetadata:
    """Key PDS3 projection and grid attributes needed for GeoTIFF cross-validation."""

    lines: int
    line_samples: int
    map_projection_type: str
    center_latitude_deg: float
    center_longitude_deg: float
    a_axis_radius_m: float
    b_axis_radius_m: float
    c_axis_radius_m: float
    map_scale_m: float
    positive_longitude_direction: str
    coordinate_system_name: str | None = None
    missing_constant: float | None = None
    data_set_id: str | None = None
    product_id: str | None = None
    line_projection_offset: float | None = None
    sample_projection_offset: float | None = None
    line_first_pixel: int | None = None
    line_last_pixel: int | None = None
    sample_first_pixel: int | None = None
    sample_last_pixel: int | None = None
    map_projection_rotation_deg: float | None = None
    map_resolution_px_per_deg: float | None = None
    projection_latitude_type: str | None = None
    maximum_latitude_deg: float | None = None
    minimum_latitude_deg: float | None = None
    westernmost_longitude_deg: float | None = None
    easternmost_longitude_deg: float | None = None
    corner_latitudes_deg: tuple[float, ...] = ()
    corner_longitudes_deg: tuple[float, ...] = ()
    scaling_factor: float | None = None
    offset_m: float | None = None


def _strip_pds_comments_and_wrap(text: str) -> list[str]:
    """Strip C-style PDS3 comments and unwrap parenthesized multi-line values."""
    cleaned = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    lines: list[str] = []
    paren_buf: list[str] = []
    for raw in cleaned.splitlines():
        s = raw.strip()
        if not s:
            continue
        if paren_buf:
            paren_buf.append(s)
            if ")" in s:
                lines.append(" ".join(paren_buf))
                paren_buf.clear()
            continue
        if "=" in s and "(" in s and ")" not in s:
            paren_buf.append(s)
            continue
        lines.append(s)
    if paren_buf:
        lines.append(" ".join(paren_buf))
    return lines


def _parse_numeric_scalar(raw_val: str, key: str) -> float:
    """Parse a PDS3 numeric scalar string, converting `<km>` and `<km/pixel>` to metres."""
    m = _NUM_UNIT_RE.match(raw_val.strip().strip('"').strip("'"))
    if not m:
        raise PdsLabelError(f"PDS3 key '{key}' has non-numeric value '{raw_val}'.")
    val = float(m.group(1))
    unit = (m.group(2) or "").strip().lower()
    if unit in {"km", "km/pixel", "km/px"} or unit.startswith("km/"):
        val *= 1000.0
    return val


def _parse_numeric_tuple(raw_val: str, key: str) -> tuple[float, ...]:
    """Parse a PDS3 parenthesized coordinate list `(v1, v2, v3, v4)`."""
    stripped = raw_val.strip()
    if stripped.startswith("(") and stripped.endswith(")"):
        stripped = stripped[1:-1]
    parts = [part.strip() for part in stripped.split(",") if part.strip()]
    if not parts:
        raise PdsLabelError(f"PDS3 key '{key}' has empty tuple value '{raw_val}'.")
    return tuple(_parse_numeric_scalar(part, key) for part in parts)


def parse_pds3_label(text: str | Path) -> PdsPolarStereographicMetadata:
    """Parse key PDS3 lunar polar stereographic label fields cleanly."""
    if isinstance(text, Path):
        text = text.read_text(encoding="utf-8", errors="replace")
    kv: dict[str, str] = {}
    image_kv: dict[str, str] = {}
    proj_kv: dict[str, str] = {}
    scope_stack: list[str] = []
    for line in _strip_pds_comments_and_wrap(text):
        match = _KV_RE.match(line)
        if not match:
            continue
        key, val = match.group(1).upper(), match.group(2).strip().strip('"').strip("'")
        if key in {"OBJECT", "GROUP"}:
            scope_stack.append(val.upper())
            continue
        if key in {"END_OBJECT", "END_GROUP"}:
            if scope_stack:
                scope_stack.pop()
            continue
        kv.setdefault(key, val)
        current_scope = scope_stack[-1] if scope_stack else ""
        if current_scope == "IMAGE":
            image_kv[key] = val
        elif current_scope == "IMAGE_MAP_PROJECTION":
            proj_kv[key] = val
        else:
            kv[key] = val

    def _get(k: str, *, scope: str | None = None) -> str | None:
        if scope == "IMAGE" and k in image_kv:
            return image_kv[k]
        if scope == "IMAGE_MAP_PROJECTION" and k in proj_kv:
            return proj_kv[k]
        return proj_kv.get(k) or image_kv.get(k) or kv.get(k)

    required = (
        "LINES",
        "LINE_SAMPLES",
        "MAP_PROJECTION_TYPE",
        "CENTER_LATITUDE",
        "CENTER_LONGITUDE",
        "A_AXIS_RADIUS",
        "MAP_SCALE",
    )
    missing = [req for req in required if _get(req) is None]
    if missing:
        raise PdsLabelError(f"PDS3 label missing required keywords: {', '.join(missing)}.")

    lines = int(round(_parse_numeric_scalar(_get("LINES", scope="IMAGE") or "", "LINES")))
    samples = int(
        round(_parse_numeric_scalar(_get("LINE_SAMPLES", scope="IMAGE") or "", "LINE_SAMPLES"))
    )
    a_m = _parse_numeric_scalar(
        _get("A_AXIS_RADIUS", scope="IMAGE_MAP_PROJECTION") or "", "A_AXIS_RADIUS"
    )
    raw_b = _get("B_AXIS_RADIUS", scope="IMAGE_MAP_PROJECTION")
    raw_c = _get("C_AXIS_RADIUS", scope="IMAGE_MAP_PROJECTION")
    b_m = _parse_numeric_scalar(raw_b, "B_AXIS_RADIUS") if raw_b is not None else a_m
    c_m = _parse_numeric_scalar(raw_c, "C_AXIS_RADIUS") if raw_c is not None else a_m
    map_scale_m = _parse_numeric_scalar(
        _get("MAP_SCALE", scope="IMAGE_MAP_PROJECTION") or "", "MAP_SCALE"
    )
    center_lat = _parse_numeric_scalar(
        _get("CENTER_LATITUDE", scope="IMAGE_MAP_PROJECTION") or "", "CENTER_LATITUDE"
    )
    center_lon = _parse_numeric_scalar(
        _get("CENTER_LONGITUDE", scope="IMAGE_MAP_PROJECTION") or "", "CENTER_LONGITUDE"
    )
    pos_lon = (_get("POSITIVE_LONGITUDE_DIRECTION", scope="IMAGE_MAP_PROJECTION") or "EAST").upper()
    coord_sys = _get("COORDINATE_SYSTEM_NAME", scope="IMAGE_MAP_PROJECTION")
    raw_missing = _get("MISSING_CONSTANT", scope="IMAGE")
    missing_const = _parse_numeric_scalar(raw_missing, "MISSING_CONSTANT") if raw_missing else None

    def _opt_float(k: str, *, scope: str | None = None) -> float | None:
        raw = _get(k, scope=scope)
        return _parse_numeric_scalar(raw, k) if raw is not None else None

    def _opt_int(k: str, *, scope: str | None = None) -> int | None:
        raw = _get(k, scope=scope)
        return int(round(_parse_numeric_scalar(raw, k))) if raw is not None else None

    proj_lat_type = _get("PROJECTION_LATITUDE_TYPE", scope="IMAGE_MAP_PROJECTION") or _get(
        "MAP_PROJECTION_LATITUDE_TYPE", scope="IMAGE_MAP_PROJECTION"
    )
    raw_corner_lat = _get("CORNER_LATITUDE", scope="IMAGE_MAP_PROJECTION")
    raw_corner_lon = _get("CORNER_LONGITUDE", scope="IMAGE_MAP_PROJECTION")

    return PdsPolarStereographicMetadata(
        lines=lines,
        line_samples=samples,
        map_projection_type=(
            _get("MAP_PROJECTION_TYPE", scope="IMAGE_MAP_PROJECTION") or ""
        ).upper(),
        center_latitude_deg=center_lat,
        center_longitude_deg=center_lon,
        a_axis_radius_m=a_m,
        b_axis_radius_m=b_m,
        c_axis_radius_m=c_m,
        map_scale_m=map_scale_m,
        positive_longitude_direction=pos_lon,
        coordinate_system_name=coord_sys.upper() if coord_sys else None,
        missing_constant=missing_const,
        data_set_id=_get("DATA_SET_ID"),
        product_id=_get("PRODUCT_ID"),
        line_projection_offset=_opt_float("LINE_PROJECTION_OFFSET", scope="IMAGE_MAP_PROJECTION"),
        sample_projection_offset=_opt_float(
            "SAMPLE_PROJECTION_OFFSET", scope="IMAGE_MAP_PROJECTION"
        ),
        line_first_pixel=_opt_int("LINE_FIRST_PIXEL", scope="IMAGE_MAP_PROJECTION"),
        line_last_pixel=_opt_int("LINE_LAST_PIXEL", scope="IMAGE_MAP_PROJECTION"),
        sample_first_pixel=_opt_int("SAMPLE_FIRST_PIXEL", scope="IMAGE_MAP_PROJECTION"),
        sample_last_pixel=_opt_int("SAMPLE_LAST_PIXEL", scope="IMAGE_MAP_PROJECTION"),
        map_projection_rotation_deg=_opt_float(
            "MAP_PROJECTION_ROTATION", scope="IMAGE_MAP_PROJECTION"
        ),
        map_resolution_px_per_deg=_opt_float("MAP_RESOLUTION", scope="IMAGE_MAP_PROJECTION"),
        projection_latitude_type=proj_lat_type.upper() if proj_lat_type else None,
        maximum_latitude_deg=_opt_float("MAXIMUM_LATITUDE", scope="IMAGE_MAP_PROJECTION"),
        minimum_latitude_deg=_opt_float("MINIMUM_LATITUDE", scope="IMAGE_MAP_PROJECTION"),
        westernmost_longitude_deg=_opt_float("WESTERNMOST_LONGITUDE", scope="IMAGE_MAP_PROJECTION"),
        easternmost_longitude_deg=_opt_float("EASTERNMOST_LONGITUDE", scope="IMAGE_MAP_PROJECTION"),
        corner_latitudes_deg=(
            _parse_numeric_tuple(raw_corner_lat, "CORNER_LATITUDE")
            if raw_corner_lat is not None
            else ()
        ),
        corner_longitudes_deg=(
            _parse_numeric_tuple(raw_corner_lon, "CORNER_LONGITUDE")
            if raw_corner_lon is not None
            else ()
        ),
        scaling_factor=_opt_float("SCALING_FACTOR", scope="IMAGE"),
        offset_m=_opt_float("OFFSET", scope="IMAGE"),
    )


def cross_validate_pds_label_with_geotiff(
    label_path: Path,
    raster_path: Path,
    *,
    scale_tolerance_m: float = 1e-3,
    offset_tolerance_pixels: float | None = 1.5,
    require_planetocentric_latitude: bool = True,
) -> PdsPolarStereographicMetadata:
    """Verify GeoTIFF dimensions, scale, offsets, radius, and MOON_ME against its PDS3 .LBL."""
    meta = parse_pds3_label(label_path.read_text(encoding="utf-8"))
    if "POLAR" not in meta.map_projection_type or "STEREOGRAPHIC" not in meta.map_projection_type:
        raise PdsLabelError(
            f"Expected POLAR STEREOGRAPHIC projection in label, got '{meta.map_projection_type}'."
        )
    if meta.positive_longitude_direction != "EAST":
        raise PdsLabelError(
            "Expected POSITIVE_LONGITUDE_DIRECTION = EAST, "
            f"got '{meta.positive_longitude_direction}'."
        )
    if meta.coordinate_system_name is not None and (
        "PRINCIPAL_AXIS" in meta.coordinate_system_name or "MOON_PA" in meta.coordinate_system_name
    ):
        raise PdsLabelError(
            f"Label specifies '{meta.coordinate_system_name}' "
            "(MOON_PA cannot be equated with MOON_ME)."
        )
    if (
        meta.projection_latitude_type is not None
        and meta.projection_latitude_type != "PLANETOCENTRIC"
    ):
        raise PdsLabelError(
            f"Label specifies '{meta.projection_latitude_type}'; "
            "lunar grids require PLANETOCENTRIC."
        )
    if require_planetocentric_latitude and meta.projection_latitude_type != "PLANETOCENTRIC":
        raise PdsLabelError("Label omits required PROJECTION_LATITUDE_TYPE = PLANETOCENTRIC.")
    if (
        meta.map_projection_rotation_deg is not None
        and abs(meta.map_projection_rotation_deg) > 1e-6
    ):
        raise PdsLabelError(
            f"Rotated PDS3 grid ({meta.map_projection_rotation_deg} deg) "
            "requires explicit rotation handling."
        )
    if meta.line_first_pixel is not None and meta.line_first_pixel != 1:
        raise PdsLabelError(f"Expected PDS3 LINE_FIRST_PIXEL = 1, got {meta.line_first_pixel}.")
    if meta.sample_first_pixel is not None and meta.sample_first_pixel != 1:
        raise PdsLabelError(f"Expected PDS3 SAMPLE_FIRST_PIXEL = 1, got {meta.sample_first_pixel}.")
    if (
        meta.line_first_pixel is not None
        and meta.line_last_pixel is not None
        and (meta.line_last_pixel - meta.line_first_pixel + 1) != meta.lines
    ):
        raise PdsLabelError(f"PDS3 LINE_FIRST/LAST_PIXEL span does not equal LINES={meta.lines}.")
    if (
        meta.sample_first_pixel is not None
        and meta.sample_last_pixel is not None
        and (meta.sample_last_pixel - meta.sample_first_pixel + 1) != meta.line_samples
    ):
        raise PdsLabelError(
            f"PDS3 SAMPLE_FIRST/LAST_PIXEL span does not equal LINE_SAMPLES={meta.line_samples}."
        )
    if meta.scaling_factor is not None and (
        not math.isfinite(meta.scaling_factor) or meta.scaling_factor <= 0.0
    ):
        raise PdsLabelError(f"Invalid PDS3 SCALING_FACTOR={meta.scaling_factor}; must be > 0.")
    if meta.offset_m is not None and not math.isfinite(meta.offset_m):
        raise PdsLabelError(f"Invalid non-finite PDS3 OFFSET={meta.offset_m}.")
    if meta.minimum_latitude_deg is not None and (
        not math.isfinite(meta.minimum_latitude_deg)
        or not (-90.0 <= meta.minimum_latitude_deg <= 90.0)
    ):
        raise PdsLabelError(f"Invalid PDS3 MINIMUM_LATITUDE={meta.minimum_latitude_deg}.")
    if meta.maximum_latitude_deg is not None and (
        not math.isfinite(meta.maximum_latitude_deg)
        or not (-90.0 <= meta.maximum_latitude_deg <= 90.0)
    ):
        raise PdsLabelError(f"Invalid PDS3 MAXIMUM_LATITUDE={meta.maximum_latitude_deg}.")
    if (
        meta.minimum_latitude_deg is not None
        and meta.maximum_latitude_deg is not None
        and meta.minimum_latitude_deg > meta.maximum_latitude_deg
    ):
        raise PdsLabelError(
            f"PDS3 MINIMUM_LATITUDE ({meta.minimum_latitude_deg}) > "
            f"MAXIMUM_LATITUDE ({meta.maximum_latitude_deg})."
        )
    if meta.corner_latitudes_deg or meta.corner_longitudes_deg:
        if len(meta.corner_latitudes_deg) != 4 or len(meta.corner_longitudes_deg) != 4:
            raise PdsLabelError(
                "PDS3 CORNER_LATITUDE / CORNER_LONGITUDE must specify 4 finite corner coordinates."
            )
        for c_lat, c_lon in zip(meta.corner_latitudes_deg, meta.corner_longitudes_deg):
            if not (math.isfinite(c_lat) and -90.0 <= c_lat <= 90.0):
                raise PdsLabelError(f"Invalid PDS3 CORNER_LATITUDE value: {c_lat}.")
            if not (math.isfinite(c_lon) and -360.0 <= c_lon <= 360.0):
                raise PdsLabelError(f"Invalid PDS3 CORNER_LONGITUDE value: {c_lon}.")
    if (
        abs(meta.a_axis_radius_m - meta.b_axis_radius_m) > 1e-3
        or abs(meta.a_axis_radius_m - meta.c_axis_radius_m) > 1e-3
    ):
        raise PdsLabelError("Label specifies non-spherical lunar axes.")

    with rasterio.open(raster_path) as ds:
        if ds.height != meta.lines or ds.width != meta.line_samples:
            raise PdsLabelError(
                f"Dimension mismatch: GeoTIFF ({ds.width}x{ds.height}) != "
                f"LBL ({meta.line_samples}x{meta.lines})."
            )
        if ds.crs is None:
            raise PdsLabelError("GeoTIFF lacks CRS required for label cross-validation.")
        try:
            crs_params = parse_lunar_polar_stereographic_crs(
                ds.crs, require_moon_me_or_spherical_moon=True
            )
        except GeodesyError as error:
            raise PdsLabelError(f"GeoTIFF CRS validation failed: {error}") from error

        if not math.isclose(crs_params.radius_m, meta.a_axis_radius_m, abs_tol=1.0):
            raise PdsLabelError(
                f"Radius mismatch: GeoTIFF {crs_params.radius_m} m != LBL {meta.a_axis_radius_m} m."
            )
        if not math.isclose(
            crs_params.latitude_of_origin_deg, meta.center_latitude_deg, abs_tol=1e-6
        ):
            raise PdsLabelError(
                f"Hemisphere mismatch: GeoTIFF lat_0={crs_params.latitude_of_origin_deg} != "
                f"LBL CENTER_LATITUDE={meta.center_latitude_deg}."
            )
        crs_lon = normalize_longitude_east_deg(crs_params.central_meridian_deg)
        lbl_lon = normalize_longitude_east_deg(meta.center_longitude_deg)
        lon_delta = abs(((crs_lon - lbl_lon) + 180.0) % 360.0 - 180.0)
        if lon_delta > 1e-6:
            raise PdsLabelError(
                f"Central meridian mismatch: GeoTIFF lon_0={crs_lon} != "
                f"LBL CENTER_LONGITUDE={lbl_lon}."
            )
        pixel_scale = abs(float(ds.transform.a))
        if abs(pixel_scale - meta.map_scale_m) > scale_tolerance_m:
            raise PdsLabelError(
                f"Map scale mismatch: GeoTIFF {pixel_scale} m/px != LBL {meta.map_scale_m} m/px."
            )
        if (
            meta.missing_constant is not None
            and ds.nodata is not None
            and math.isfinite(float(ds.nodata))
            and not math.isclose(
                float(ds.nodata), meta.missing_constant, rel_tol=1e-5, abs_tol=1e-5
            )
        ):
            raise PdsLabelError(
                f"NoData mismatch: GeoTIFF nodata={ds.nodata} "
                f"!= LBL MISSING_CONSTANT={meta.missing_constant}."
            )
        if (
            offset_tolerance_pixels is not None
            and meta.line_projection_offset is not None
            and meta.sample_projection_offset is not None
        ):
            expected_c = -(meta.sample_projection_offset + 0.5) * meta.map_scale_m
            expected_f = (meta.line_projection_offset + 0.5) * meta.map_scale_m
            tol_m = offset_tolerance_pixels * pixel_scale
            if (
                abs(float(ds.transform.c) - expected_c) > tol_m
                or abs(float(ds.transform.f) - expected_f) > tol_m
            ):
                raise PdsLabelError(
                    "PDS3 LINE/SAMPLE_PROJECTION_OFFSET conflicts with GeoTIFF affine origin "
                    f"({ds.transform.c}, {ds.transform.f}) beyond "
                    f"{offset_tolerance_pixels} px tolerance."
                )
    return meta
