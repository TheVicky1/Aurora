"""Earth ephemeris and sub-Earth libration calculations relative to the Moon."""

from __future__ import annotations

import math

from simulator.geometry.contracts import (
    AberrationCorrection,
    EarthPositionResult,
    ScientificProvenance,
    SubearthPointResult,
)
from simulator.geometry.frames.registry import FRAME_MOON_ME, LUNAR_REFERENCE_RADIUS_M
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager


class EarthEphemerisService:
    """Calculates high-precision Earth position and sub-Earth libration point."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._client = SpiceClient()

    def get_earth_position(
        self,
        et: float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> EarthPositionResult:
        """Compute the position vector of the Earth relative to the Moon's center in `frame`."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        self._manager.validate_epoch_coverage(et)

        # Vector from Moon (center 301) to Earth (399)
        pos_km, lt_s = self._client.spkpos("EARTH", et, frame, abcorr, "MOON")
        dist_km = math.sqrt(pos_km[0] ** 2 + pos_km[1] ** 2 + pos_km[2] ** 2)
        if dist_km < 1.0:
            raise ValueError(f"Unphysical Earth-Moon distance: {dist_km} km")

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
            calculation_method="SPICE spkpos (target=EARTH, obs=MOON)",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return EarthPositionResult(
            epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=frame,
            position_km=pos_km,
            distance_km=dist_km,
            direction_unit_vector=unit_dir,
            light_time_seconds=lt_s,
            provenance=prov,
        )

    def get_subearth_point(
        self,
        et: float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> SubearthPointResult:
        """Calculate the sub-Earth point coordinates on the lunar reference surface (libration)."""
        if not self._manager.is_loaded:
            self._manager.load_kernels()

        self._manager.validate_epoch_coverage(et)

        # subpnt returns point on lunar surface closest to Earth
        sub_pt_km, trgepc, srfvec_km = self._client.subpnt(
            "NEAR POINT: ELLIPSOID", "MOON", et, frame, abcorr, "EARTH"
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
            calculation_method="SPICE subpnt (target=MOON, fixref=frame, obs=EARTH)",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return SubearthPointResult(
            epoch_utc=epoch_utc,
            ephemeris_time_et=et,
            reference_frame=frame,
            latitude_deg=lat_deg,
            longitude_deg=lon_deg,
            subearth_distance_km=r_km,
            subearth_vector_km=sub_pt_km,
            provenance=prov,
        )
