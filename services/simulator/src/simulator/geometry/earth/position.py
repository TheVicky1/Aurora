"""Local Earth geometry (elevation, azimuth, zenith) relative to lunar reference body."""

from __future__ import annotations

import math
from collections.abc import Sequence

from simulator.geodesy import normalize_longitude_east_deg
from simulator.geometry.contracts import (
    AberrationCorrection,
    EarthGeometryResult,
    ScientificProvenance,
)
from simulator.geometry.ephemeris.earth import EarthEphemerisService
from simulator.geometry.frames.registry import (
    FRAME_MOON_ME,
    LUNAR_REFERENCE_RADIUS_M,
)
from simulator.geometry.solar.position import (
    compute_reference_body_normal,
    compute_topocentric_basis,
)
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager
from simulator.geometry.time.converter import TimeConverter


class LocalEarthGeometryService:
    """Calculates single-point and batch Earth angles (elevation, azimuth, zenith) from the Moon."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._time_conv = TimeConverter(self._manager)
        self._earth_service = EarthEphemerisService(self._manager)
        self._client = SpiceClient()

    def calculate_earth_geometry(
        self,
        latitude_deg: float,
        longitude_deg: float,
        utc_time: str,
        *,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> EarthGeometryResult:
        """Calculate geometric Earth elevation, azimuth, and zenith at a single lunar location."""
        et = self._time_conv.utc_to_et(utc_time)
        return self.calculate_earth_geometry_at_et(
            latitude_deg,
            longitude_deg,
            et,
            elevation_datum_m=elevation_datum_m,
            abcorr=abcorr,
        )

    def calculate_earth_geometry_at_et(
        self,
        latitude_deg: float,
        longitude_deg: float,
        et: float,
        *,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> EarthGeometryResult:
        """Calculate Earth geometry directly from ephemeris time ET."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        self._manager.validate_epoch_coverage(et)

        # 1. Local reference normal and observer position in MOON_ME (meters)
        norm = compute_reference_body_normal(latitude_deg, longitude_deg)
        r_obs_m = LUNAR_REFERENCE_RADIUS_M + elevation_datum_m
        obs_pos_m = (norm[0] * r_obs_m, norm[1] * r_obs_m, norm[2] * r_obs_m)

        # 2. Earth position from Moon center (meters)
        earth_res = self._earth_service.get_earth_position(et, frame=FRAME_MOON_ME, abcorr=abcorr)
        earth_pos_m = (
            earth_res.position_km[0] * 1000.0,
            earth_res.position_km[1] * 1000.0,
            earth_res.position_km[2] * 1000.0,
        )

        # 3. Vector from observer to Earth
        rel_x = earth_pos_m[0] - obs_pos_m[0]
        rel_y = earth_pos_m[1] - obs_pos_m[1]
        rel_z = earth_pos_m[2] - obs_pos_m[2]
        rel_dist_m = math.sqrt(rel_x * rel_x + rel_y * rel_y + rel_z * rel_z)

        e_hat = (rel_x / rel_dist_m, rel_y / rel_dist_m, rel_z / rel_dist_m)

        # 4. Earth elevation: alpha = arcsin(e_hat . n_hat)
        dot_up = e_hat[0] * norm[0] + e_hat[1] * norm[1] + e_hat[2] * norm[2]
        dot_clamped = max(-1.0, min(1.0, dot_up))
        elevation_rad = math.asin(dot_clamped)
        elevation_deg = math.degrees(elevation_rad)

        # 5. Earth zenith: theta_z = 90.0 - elevation
        zenith_deg = 90.0 - elevation_deg

        # 6. Local ENU coordinate basis & Earth azimuth
        east, north, up = compute_topocentric_basis(latitude_deg, longitude_deg)
        e_east = e_hat[0] * east[0] + e_hat[1] * east[1] + e_hat[2] * east[2]
        e_north = e_hat[0] * north[0] + e_hat[1] * north[1] + e_hat[2] * north[2]

        horiz_mag = math.sqrt(e_east * e_east + e_north * e_north)
        if horiz_mag < 1e-12:
            azimuth_deg = None
            azimuth_defined = False
        else:
            az_rad = math.atan2(e_east, e_north)
            azimuth_deg = math.degrees(az_rad) % 360.0
            azimuth_defined = True

        # 7. Sub-Earth libration point
        sub_res = self._earth_service.get_subearth_point(et, frame=FRAME_MOON_ME, abcorr=abcorr)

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
            calculation_method="Reference-body normal dot Earth vector; ENU topocentric azimuth",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return EarthGeometryResult(
            latitude_deg=latitude_deg,
            longitude_deg=normalize_longitude_east_deg(longitude_deg),
            elevation_datum_m=elevation_datum_m,
            epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=FRAME_MOON_ME,
            earth_elevation_deg=elevation_deg,
            earth_azimuth_deg=azimuth_deg,
            azimuth_defined=azimuth_defined,
            earth_zenith_deg=zenith_deg,
            earth_direction_local=(e_east, e_north, dot_up),
            earth_direction_moon_me=e_hat,
            reference_body_normal=norm,
            is_above_reference_horizon=(elevation_deg > 0.0),
            subearth_latitude_deg=sub_res.latitude_deg,
            subearth_longitude_deg=sub_res.longitude_deg,
            earth_distance_km=earth_res.distance_km,
            provenance=prov,
        )

    def calculate_batch_earth_geometry(
        self,
        coordinates: Sequence[tuple[float, float, float]],  # (lat, lon, elev)
        utc_time: str,
        *,
        abcorr: AberrationCorrection = "NONE",
    ) -> list[EarthGeometryResult]:
        """Compute Earth geometry for a collection of lunar coordinates at the same epoch."""
        et = self._time_conv.utc_to_et(utc_time)
        return [
            self.calculate_earth_geometry_at_et(lat, lon, et, elevation_datum_m=elev, abcorr=abcorr)
            for lat, lon, elev in coordinates
        ]
