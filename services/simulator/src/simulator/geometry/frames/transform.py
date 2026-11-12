"""High-precision coordinate transformations between Selenographic, Cartesian, and Projected CRS."""

from __future__ import annotations

import math

from simulator.geodesy import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
    PolarStereographicParameters,
    forward_polar_stereographic,
    inverse_polar_stereographic,
)
from simulator.geometry.contracts import CoordinateTransformError
from simulator.geometry.frames.registry import (
    LUNAR_REFERENCE_RADIUS_M,
    validate_supported_frame,
)
from simulator.geometry.spice.client import SpiceClient


def normalize_longitude_360_deg(lon_deg: float) -> float:
    """Normalize longitude into canonical [0, 360) range."""
    return lon_deg % 360.0


def selenographic_to_cartesian(
    lat_deg: float,
    lon_deg: float,
    elevation_datum_m: float = 0.0,
    *,
    radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> tuple[float, float, float]:
    """Convert Selenographic coordinates (lat, lon, elevation) to 3D Cartesian (X, Y, Z) in meters.

    Reference frame is Mean Earth / Polar Axis (MOON_ME).
    """
    if not -90.0 <= lat_deg <= 90.0:
        raise CoordinateTransformError(f"Latitude {lat_deg} out of range [-90, +90].")

    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(lon_deg)
    r = radius_m + elevation_datum_m

    x = r * math.cos(lat_rad) * math.cos(lon_rad)
    y = r * math.cos(lat_rad) * math.sin(lon_rad)
    z = r * math.sin(lat_rad)
    return (x, y, z)


def cartesian_to_selenographic(
    x_m: float,
    y_m: float,
    z_m: float,
    *,
    radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> tuple[float, float, float]:
    """Convert 3D Cartesian (X, Y, Z) in meters (MOON_ME) to Selenographic (lat, lon, elevation).

    Returns (latitude_deg, longitude_deg in [0, 360), elevation_datum_m).
    """
    r = math.sqrt(x_m * x_m + y_m * y_m + z_m * z_m)
    if r < 1e-6:
        raise CoordinateTransformError("Cartesian coordinate is too close to origin for lat/lon.")

    elevation_m = r - radius_m
    lat_rad = math.asin(max(-1.0, min(1.0, z_m / r)))
    lon_rad = math.atan2(y_m, x_m)

    lat_deg = math.degrees(lat_rad)
    lon_deg = normalize_longitude_360_deg(math.degrees(lon_rad))
    return (lat_deg, lon_deg, elevation_m)


def polar_stereographic_to_cartesian(
    x_proj_m: float,
    y_proj_m: float,
    elevation_datum_m: float = 0.0,
    *,
    crs_params: PolarStereographicParameters | None = None,
) -> tuple[float, float, float]:
    """Reconcile G3 Polar Stereographic raster coords to 3D Cartesian (X, Y, Z in MOON_ME)."""
    params = crs_params or CANONICAL_SOUTH_POLE_STERE_SPEC
    lat_deg, lon_deg = inverse_polar_stereographic(x_proj_m, y_proj_m, params)
    return selenographic_to_cartesian(lat_deg, lon_deg, elevation_datum_m, radius_m=params.radius_m)


def cartesian_to_polar_stereographic(
    x_m: float,
    y_m: float,
    z_m: float,
    *,
    crs_params: PolarStereographicParameters | None = None,
) -> tuple[float, float, float]:
    """Convert 3D Cartesian (X,Y,Z in MOON_ME) to G3 Polar Stereographic projected (x, y, elev)."""
    params = crs_params or CANONICAL_SOUTH_POLE_STERE_SPEC
    lat_deg, lon_deg, elev_m = cartesian_to_selenographic(x_m, y_m, z_m, radius_m=params.radius_m)
    x_proj, y_proj = forward_polar_stereographic(lat_deg, lon_deg, params)
    return (x_proj, y_proj, elev_m)


def transform_position_vector(
    vec: tuple[float, float, float],
    from_frame: str,
    to_frame: str,
    et: float,
    client: SpiceClient | None = None,
) -> tuple[float, float, float]:
    """Rotate a 3D position vector between supported frames using SPICE pxform."""
    src = validate_supported_frame(from_frame)
    dst = validate_supported_frame(to_frame)
    if src == dst:
        return vec

    sp_client = client or SpiceClient()
    rot = sp_client.pxform(src, dst, et)

    x = rot[0][0] * vec[0] + rot[0][1] * vec[1] + rot[0][2] * vec[2]
    y = rot[1][0] * vec[0] + rot[1][1] * vec[1] + rot[1][2] * vec[2]
    z = rot[2][0] * vec[0] + rot[2][1] * vec[1] + rot[2][2] * vec[2]
    return (x, y, z)
