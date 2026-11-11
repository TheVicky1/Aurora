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
_NUM_UNIT_RE = re.compile(r"^\s*([+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)(?:\s*<[^>]+>)?\s*$")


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


def _strip_pds_comments_and_wrap(text: str) -> list[str]:
    """Strip C-style PDS3 comments and return trimmed non-empty label lines."""
    cleaned = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    lines: list[str] = []
    for raw in cleaned.splitlines():
        s = raw.strip()
        if s:
            lines.append(s)
    return lines


def _parse_numeric_scalar(raw_val: str, key: str) -> float:
    """Parse a PDS3 numeric scalar string, converting explicit `<km>` units to metres."""
    m = _NUM_UNIT_RE.match(raw_val.strip().strip('"').strip("'"))
    if not m:
        raise PdsLabelError(f"PDS3 key '{key}' has non-numeric value '{raw_val}'.")
    val = float(m.group(1))
    if "<km>" in raw_val.lower():
        val *= 1000.0
    return val


def parse_pds3_label(text: str) -> PdsPolarStereographicMetadata:
    """Parse key PDS3 lunar polar stereographic label fields cleanly."""
    kv: dict[str, str] = {}
    for line in _strip_pds_comments_and_wrap(text):
        match = _KV_RE.match(line)
        if not match:
            continue
        key, val = match.group(1).upper(), match.group(2).strip().strip('"').strip("'")
        if key not in {"OBJECT", "END_OBJECT", "GROUP", "END_GROUP"}:
            kv[key] = val

    required = (
        "LINES",
        "LINE_SAMPLES",
        "MAP_PROJECTION_TYPE",
        "CENTER_LATITUDE",
        "CENTER_LONGITUDE",
        "A_AXIS_RADIUS",
        "MAP_SCALE",
    )
    missing = [req for req in required if req not in kv]
    if missing:
        raise PdsLabelError(f"PDS3 label missing required keywords: {', '.join(missing)}.")

    lines = int(round(_parse_numeric_scalar(kv["LINES"], "LINES")))
    samples = int(round(_parse_numeric_scalar(kv["LINE_SAMPLES"], "LINE_SAMPLES")))
    a_m = _parse_numeric_scalar(kv["A_AXIS_RADIUS"], "A_AXIS_RADIUS")
    b_m = (
        _parse_numeric_scalar(kv["B_AXIS_RADIUS"], "B_AXIS_RADIUS")
        if "B_AXIS_RADIUS" in kv
        else a_m
    )
    c_m = (
        _parse_numeric_scalar(kv["C_AXIS_RADIUS"], "C_AXIS_RADIUS")
        if "C_AXIS_RADIUS" in kv
        else a_m
    )
    map_scale_m = _parse_numeric_scalar(kv["MAP_SCALE"], "MAP_SCALE")
    center_lat = _parse_numeric_scalar(kv["CENTER_LATITUDE"], "CENTER_LATITUDE")
    center_lon = _parse_numeric_scalar(kv["CENTER_LONGITUDE"], "CENTER_LONGITUDE")
    pos_lon = kv.get("POSITIVE_LONGITUDE_DIRECTION", "EAST").upper()
    coord_sys = kv.get("COORDINATE_SYSTEM_NAME")
    missing_const = (
        _parse_numeric_scalar(kv["MISSING_CONSTANT"], "MISSING_CONSTANT")
        if "MISSING_CONSTANT" in kv
        else None
    )

    return PdsPolarStereographicMetadata(
        lines=lines,
        line_samples=samples,
        map_projection_type=kv["MAP_PROJECTION_TYPE"].upper(),
        center_latitude_deg=center_lat,
        center_longitude_deg=center_lon,
        a_axis_radius_m=a_m,
        b_axis_radius_m=b_m,
        c_axis_radius_m=c_m,
        map_scale_m=map_scale_m,
        positive_longitude_direction=pos_lon,
        coordinate_system_name=coord_sys.upper() if coord_sys else None,
        missing_constant=missing_const,
    )


def cross_validate_pds_label_with_geotiff(
    label_path: Path,
    raster_path: Path,
    *,
    scale_tolerance_m: float = 1e-3,
) -> PdsPolarStereographicMetadata:
    """Verify a GeoTIFF's dimensions, pixel scale, radius, and MOON_ME frame match its PDS3 .LBL."""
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
    return meta
