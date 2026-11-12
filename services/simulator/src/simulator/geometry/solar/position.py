"""Local solar geometry (elevation, azimuth, zenith) relative to lunar reference body."""

from __future__ import annotations

import math
from collections.abc import Sequence

from simulator.geodesy import normalize_longitude_east_deg
from simulator.geometry.contracts import (
    AberrationCorrection,
    CoordinateTransformError,
    ScientificProvenance,
    SolarGeometryResult,
)
from simulator.geometry.ephemeris.sun import SolarEphemerisService
from simulator.geometry.frames.registry import (
    FRAME_MOON_ME,
    LUNAR_REFERENCE_RADIUS_M,
)
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager
from simulator.geometry.time.converter import TimeConverter


def compute_reference_body_normal(lat_deg: float, lon_deg: float) -> tuple[float, float, float]:
    """Calculate the outward unit normal of the spherical lunar reference body in MOON_ME."""
    if not -90.0 <= lat_deg <= 90.0:
        raise CoordinateTransformError(f"Latitude {lat_deg} out of range [-90, +90].")

    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(normalize_longitude_east_deg(lon_deg))

    nx = math.cos(lat_rad) * math.cos(lon_rad)
    ny = math.cos(lat_rad) * math.sin(lon_rad)
    nz = math.sin(lat_rad)
    return (nx, ny, nz)


def compute_topocentric_basis(
    lat_deg: float, lon_deg: float
) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    """Construct local East, North, Up (ENU) orthonormal basis unit vectors in MOON_ME.

    At true geographic poles (+90 or -90), East is defined along +90 deg meridian,
    and North is defined along 0 deg meridian to prevent coordinate singularities.
    """
    up = compute_reference_body_normal(lat_deg, lon_deg)

    if abs(lat_deg) >= 89.999999:
        if lat_deg < 0:
            # South pole: Up is [0, 0, -1]. North points toward 0 deg lon: [1, 0, 0]
            north = (1.0, 0.0, 0.0)
            east = (0.0, 1.0, 0.0)
        else:
            # North pole: Up is [0, 0, 1]. North points toward 180 deg lon: [-1, 0, 0]
            north = (-1.0, 0.0, 0.0)
            east = (0.0, 1.0, 0.0)
        return east, north, up

    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(normalize_longitude_east_deg(lon_deg))

    # East unit vector: [-sin(lon), cos(lon), 0]
    east = (-math.sin(lon_rad), math.cos(lon_rad), 0.0)

    # North unit vector: Up x East = [-sin(lat)*cos(lon), -sin(lat)*sin(lon), cos(lat)]
    north = (
        -math.sin(lat_rad) * math.cos(lon_rad),
        -math.sin(lat_rad) * math.sin(lon_rad),
        math.cos(lat_rad),
    )
    return east, north, up


class LocalSolarGeometryService:
    """Calculates single-point and batch solar angles using the lunar reference-body normal."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._time_conv = TimeConverter(self._manager)
        self._sun_service = SolarEphemerisService(self._manager)
        self._client = SpiceClient()

    def calculate_solar_geometry(
        self,
        latitude_deg: float,
        longitude_deg: float,
        utc_time: str,
        *,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> SolarGeometryResult:
        """Calculate geometric solar elevation, azimuth, and zenith at a single lunar location."""
        et = self._time_conv.utc_to_et(utc_time)
        return self.calculate_solar_geometry_at_et(
            latitude_deg,
            longitude_deg,
            et,
            elevation_datum_m=elevation_datum_m,
            abcorr=abcorr,
        )

    def calculate_solar_geometry_at_et(
        self,
        latitude_deg: float,
        longitude_deg: float,
        et: float,
        *,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> SolarGeometryResult:
        """Calculate solar geometry directly from ephemeris time ET."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        self._manager.validate_epoch_coverage(et)

        # 1. Local reference normal and observer position in MOON_ME (meters)
        norm = compute_reference_body_normal(latitude_deg, longitude_deg)
        r_obs_m = LUNAR_REFERENCE_RADIUS_M + elevation_datum_m
        obs_pos_m = (norm[0] * r_obs_m, norm[1] * r_obs_m, norm[2] * r_obs_m)

        # 2. Sun position from Moon center (meters)
        sun_res = self._sun_service.get_sun_position(et, frame=FRAME_MOON_ME, abcorr=abcorr)
        sun_pos_m = (
            sun_res.position_km[0] * 1000.0,
            sun_res.position_km[1] * 1000.0,
            sun_res.position_km[2] * 1000.0,
        )

        # 3. Vector from observer to Sun
        rel_x = sun_pos_m[0] - obs_pos_m[0]
        rel_y = sun_pos_m[1] - obs_pos_m[1]
        rel_z = sun_pos_m[2] - obs_pos_m[2]
        rel_dist_m = math.sqrt(rel_x * rel_x + rel_y * rel_y + rel_z * rel_z)

        s_hat = (rel_x / rel_dist_m, rel_y / rel_dist_m, rel_z / rel_dist_m)

        # 4. Solar elevation: alpha = arcsin(s_hat . n_hat)
        dot_up = s_hat[0] * norm[0] + s_hat[1] * norm[1] + s_hat[2] * norm[2]
        dot_clamped = max(-1.0, min(1.0, dot_up))
        elevation_rad = math.asin(dot_clamped)
        elevation_deg = math.degrees(elevation_rad)

        # 5. Solar zenith: theta_z = 90.0 - elevation
        zenith_deg = 90.0 - elevation_deg

        # 6. Local ENU coordinate basis & solar azimuth
        east, north, up = compute_topocentric_basis(latitude_deg, longitude_deg)
        s_east = s_hat[0] * east[0] + s_hat[1] * east[1] + s_hat[2] * east[2]
        s_north = s_hat[0] * north[0] + s_hat[1] * north[1] + s_hat[2] * north[2]
        s_up = dot_up

        # Azimuth: clockwise from North (0 to 360 deg)
        # When Sun is directly overhead (zenith) or directly below (nadir),
        # horizontal projection is zero and azimuth is mathematically undefined.
        horiz_mag = math.sqrt(s_east * s_east + s_north * s_north)
        if horiz_mag < 1e-12:
            azimuth_deg = None
            azimuth_defined = False
        else:
            az_rad = math.atan2(s_east, s_north)
            azimuth_deg = math.degrees(az_rad) % 360.0
            azimuth_defined = True

        # Subsolar point
        sub_res = self._sun_service.get_subsolar_point(et, frame=FRAME_MOON_ME, abcorr=abcorr)

        epoch_utc = self._client.et2utc(et, "ISOC", 3)
        if not epoch_utc.endswith("Z"):
            epoch_utc += "Z"

        prov = ScientificProvenance(
            manifest_id=self._manager.manifest.manifest_id,
            manifest_sha256=self._manager.manifest.manifest_sha256,
            calculation_epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=FRAME_MOON_ME,
            aberration_correction=abcorr,
            reference_body="MOON",
            reference_radius_m=LUNAR_REFERENCE_RADIUS_M,
            calculation_method="Reference-body normal dot Sun vector; ENU topocentric azimuth",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return SolarGeometryResult(
            latitude_deg=latitude_deg,
            longitude_deg=normalize_longitude_east_deg(longitude_deg),
            elevation_datum_m=elevation_datum_m,
            epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=FRAME_MOON_ME,
            solar_elevation_deg=elevation_deg,
            solar_azimuth_deg=azimuth_deg,
            azimuth_defined=azimuth_defined,
            solar_zenith_deg=zenith_deg,
            sun_direction_local=(s_east, s_north, s_up),
            sun_direction_moon_me=s_hat,
            reference_body_normal=norm,
            is_above_reference_horizon=(elevation_deg > 0.0),
            subsolar_latitude_deg=sub_res.latitude_deg,
            subsolar_longitude_deg=sub_res.longitude_deg,
            sun_distance_km=sun_res.distance_km,
            provenance=prov,
        )

    def calculate_batch_solar_geometry(
        self,
        coordinates: Sequence[tuple[float, float, float]],  # (lat, lon, elev)
        utc_time: str,
        *,
        abcorr: AberrationCorrection = "NONE",
    ) -> list[SolarGeometryResult]:
        """Compute solar geometry for a collection of lunar coordinates at the same epoch."""
        et = self._time_conv.utc_to_et(utc_time)
        return [
            self.calculate_solar_geometry_at_et(lat, lon, et, elevation_datum_m=elev, abcorr=abcorr)
            for lat, lon, elev in coordinates
        ]
