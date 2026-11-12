"""Solar ephemeris and subsolar point calculations relative to the Moon."""

from __future__ import annotations

import math

from simulator.geometry.contracts import (
    AberrationCorrection,
    ScientificProvenance,
    SubsolarPointResult,
    SunPositionResult,
)
from simulator.geometry.frames.registry import FRAME_MOON_ME, LUNAR_REFERENCE_RADIUS_M
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager


class SolarEphemerisService:
    """Calculates high-precision Sun position relative to the Moon and subsolar point."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._client = SpiceClient()

    def get_sun_position(
        self,
        et: float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> SunPositionResult:
        """Compute the position vector of the Sun relative to the Moon's center in `frame`."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        self._manager.validate_epoch_coverage(et)

        # Vector from Moon (center 301) to Sun (10)
        pos_km, lt_s = self._client.spkpos("SUN", et, frame, abcorr, "MOON")
        dist_km = math.sqrt(pos_km[0] ** 2 + pos_km[1] ** 2 + pos_km[2] ** 2)
        if dist_km < 1.0:
            raise ValueError(f"Unphysical Sun-Moon distance: {dist_km} km")

        unit_dir = (pos_km[0] / dist_km, pos_km[1] / dist_km, pos_km[2] / dist_km)

        epoch_utc = self._client.et2utc(et, "ISOC", 3)
        if not epoch_utc.endswith("Z"):
            epoch_utc += "Z"

        prov = ScientificProvenance(
            manifest_id=self._manager.manifest.manifest_id,
            manifest_sha256=self._manager.manifest.manifest_sha256,
            calculation_epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=frame,
            aberration_correction=abcorr,
            reference_body="MOON",
            reference_radius_m=LUNAR_REFERENCE_RADIUS_M,
            calculation_method="SPICE spkpos (target=SUN, obs=MOON)",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return SunPositionResult(
            epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=frame,
            position_km=pos_km,
            distance_km=dist_km,
            direction_unit_vector=unit_dir,
            light_time_seconds=lt_s,
            provenance=prov,
        )

    def get_subsolar_point(
        self,
        et: float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> SubsolarPointResult:
        """Calculate the subsolar point coordinates on the lunar reference surface."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        self._manager.validate_epoch_coverage(et)

        # subslr returns point on surface where Sun is at zenith
        sub_pt_km, trgepc, srfvec_km = self._client.subslr(
            "NEAR POINT: ELLIPSOID", "MOON", et, frame, abcorr, "MOON"
        )
        r_km, lon_rad, lat_rad = self._client.reclat(sub_pt_km)

        lat_deg = math.degrees(lat_rad)
        lon_deg = math.degrees(lon_rad) % 360.0

        epoch_utc = self._client.et2utc(et, "ISOC", 3)
        if not epoch_utc.endswith("Z"):
            epoch_utc += "Z"

        prov = ScientificProvenance(
            manifest_id=self._manager.manifest.manifest_id,
            manifest_sha256=self._manager.manifest.manifest_sha256,
            calculation_epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=frame,
            aberration_correction=abcorr,
            reference_body="MOON",
            reference_radius_m=LUNAR_REFERENCE_RADIUS_M,
            calculation_method="SPICE subslr (method=NEAR POINT: ELLIPSOID, target=MOON)",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return SubsolarPointResult(
            epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=frame,
            latitude_deg=lat_deg,
            longitude_deg=lon_deg,
            subsolar_distance_km=r_km,
            subsolar_vector_km=sub_pt_km,
            provenance=prov,
        )
