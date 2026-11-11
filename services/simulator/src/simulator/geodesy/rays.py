"""Polar-safe and antimeridian-safe spherical great-circle ray stepping on MOON_ME."""

from __future__ import annotations

import math

from simulator.geodesy.datum import (
    LUNAR_REFERENCE_RADIUS_M,
    normalize_longitude_east_deg,
    validate_signed_elevation_datum_m,
)


def ray_point_on_sphere(
    observer_latitude_deg: float,
    observer_longitude_deg: float,
    azimuth_deg: float,
    distance_m: float,
    reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> tuple[float, float]:
    """Return (latitude_deg, east_longitude_deg) reached along a great-circle ray.

    Uses 3D orthonormal East-North-Up tangent stepping on Body 301's unit sphere,
    avoiding divide-by-zero singularities at +/-90 deg poles and +/-180 deg
    antimeridian crossings. Matches `HorizonEngine.initial_bearing_deg` at all
    latitudes including exact +/-90 deg poles.
    """
    if distance_m < 0.0 or not math.isfinite(distance_m):
        raise ValueError("distance_m must be finite and non-negative.")
    validate_signed_elevation_datum_m(0.0, reference_radius_m)
    if distance_m == 0.0:
        return observer_latitude_deg, normalize_longitude_east_deg(observer_longitude_deg)

    lat_rad = math.radians(observer_latitude_deg)
    lon_rad = math.radians(observer_longitude_deg)
    az_rad = math.radians(azimuth_deg)
    delta = distance_m / reference_radius_m

    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    sin_lon = math.sin(lon_rad)
    cos_lon = math.cos(lon_rad)

    ux = cos_lat * cos_lon
    uy = cos_lat * sin_lon
    uz = sin_lat

    ex = -sin_lon
    ey = cos_lon
    ez = 0.0

    nx = -sin_lat * cos_lon
    ny = -sin_lat * sin_lon
    nz = cos_lat

    cos_az = math.cos(az_rad)
    sin_az = math.sin(az_rad)
    tx = cos_az * nx + sin_az * ex
    ty = cos_az * ny + sin_az * ey
    tz = cos_az * nz + sin_az * ez

    cos_d = math.cos(delta)
    sin_d = math.sin(delta)
    px = cos_d * ux + sin_d * tx
    py = cos_d * uy + sin_d * ty
    pz = cos_d * uz + sin_d * tz

    xy = math.hypot(px, py)
    target_lat_deg = math.degrees(math.atan2(pz, xy))
    if xy == 0.0:
        target_lon_deg = normalize_longitude_east_deg(observer_longitude_deg)
    else:
        target_lon_deg = normalize_longitude_east_deg(math.degrees(math.atan2(py, px)))
    return target_lat_deg, target_lon_deg


def spherical_separation_rad(
    first_latitude_deg: float,
    first_longitude_deg: float,
    second_latitude_deg: float,
    second_longitude_deg: float,
) -> float:
    """Return haversine angular separation in radians on the MOON_ME reference sphere."""
    lat_1 = math.radians(first_latitude_deg)
    lat_2 = math.radians(second_latitude_deg)
    delta_lon = math.radians(second_longitude_deg - first_longitude_deg)
    half_lat = math.sin((lat_2 - lat_1) / 2.0)
    half_lon = math.sin(delta_lon / 2.0)
    hav = half_lat * half_lat + math.cos(lat_1) * math.cos(lat_2) * half_lon * half_lon
    return 2.0 * math.asin(min(1.0, math.sqrt(hav)))


def bearing_deg_sphere(
    first_latitude_deg: float,
    first_longitude_deg: float,
    second_latitude_deg: float,
    second_longitude_deg: float,
) -> float:
    """Return clockwise-from-north initial bearing on the MOON_ME sphere."""
    lat_1 = math.radians(first_latitude_deg)
    lat_2 = math.radians(second_latitude_deg)
    delta_lon = math.radians(second_longitude_deg - first_longitude_deg)
    east = math.sin(delta_lon) * math.cos(lat_2)
    north = math.cos(lat_1) * math.sin(lat_2) - (
        math.sin(lat_1) * math.cos(lat_2) * math.cos(delta_lon)
    )
    if math.hypot(east, north) == 0.0:
        raise ValueError("Bearing is undefined at zero separation.")
    return math.degrees(math.atan2(east, north)) % 360.0
