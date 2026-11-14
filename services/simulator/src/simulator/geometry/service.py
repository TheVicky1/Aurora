"""High-level unified LunarGeometryService providing the authoritative G4 scientific interface."""

from __future__ import annotations

from collections.abc import Sequence

from simulator.geometry.contracts import (
    AberrationCorrection,
    EarthGeometryResult,
    EarthPositionResult,
    EphemerisCoverage,
    KernelManifest,
    SolarEventResult,
    SolarGeometryResult,
    SolarTimeSeriesResult,
    SubearthPointResult,
    SubsolarPointResult,
    SunPositionResult,
    SunTerrainVectorResult,
)
from simulator.geometry.earth import LocalEarthGeometryService
from simulator.geometry.ephemeris.earth import EarthEphemerisService
from simulator.geometry.ephemeris.orientation import LunarOrientationResult, LunarOrientationService
from simulator.geometry.ephemeris.sun import SolarEphemerisService
from simulator.geometry.frames.registry import FRAME_J2000, FRAME_MOON_ME
from simulator.geometry.frames.transform import (
    cartesian_to_polar_stereographic,
    cartesian_to_selenographic,
    polar_stereographic_to_cartesian,
    selenographic_to_cartesian,
)
from simulator.geometry.solar.events import SolarEventDetector
from simulator.geometry.solar.position import LocalSolarGeometryService
from simulator.geometry.solar.time_series import SolarTimeSeriesService
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager
from simulator.geometry.time.converter import TimeConverter


class LunarGeometryService:
    """Authoritative scientific entry point for celestial geometry and lunar ephemeris.

    This service encapsulates all SPICE kernel management, coordinate transformations,
    and ephemeris calculations behind stable Pydantic contracts consumable by G5.
    """

    def __init__(
        self,
        manager: KernelManager | None = None,
    ) -> None:
        self._manager = manager or KernelManager()
        self._client = SpiceClient()
        self._time_conv = TimeConverter(self._manager)
        self._orientation_svc = LunarOrientationService(self._manager)
        self._sun_svc = SolarEphemerisService(self._manager)
        self._solar_geom_svc = LocalSolarGeometryService(self._manager)
        self._earth_svc = EarthEphemerisService(self._manager)
        self._earth_geom_svc = LocalEarthGeometryService(self._manager)
        self._time_series_svc = SolarTimeSeriesService(self._manager)
        self._events_svc = SolarEventDetector(self._manager)

    @property
    def manifest(self) -> KernelManifest:
        """The active, cryptographically pinned KernelManifest."""
        return self._manager.manifest

    @property
    def is_loaded(self) -> bool:
        """Whether the SPICE kernels are currently loaded."""
        return self._manager.is_loaded

    def load_kernels(self) -> None:
        """Explicitly validate and load all pinned kernels into the SPICE pool."""
        self._manager.load_kernels()

    def unload_kernels(self) -> None:
        """Unload kernels and clear the SPICE pool."""
        self._manager.unload_kernels()

    def __enter__(self) -> LunarGeometryService:
        self.load_kernels()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.unload_kernels()

    # --- Ephemeris Coverage ---

    def get_ephemeris_coverage(self) -> EphemerisCoverage:
        """Return the verified intersection of temporal coverage across active kernels."""
        return self._manager.get_coverage()

    # --- Time Conversions ---

    def utc_to_et(self, utc_str: str) -> float:
        """Convert a UTC ISO timestamp to Ephemeris Time ET (TDB seconds past J2000)."""
        return self._time_conv.utc_to_et(utc_str)

    def et_to_utc(self, et: float, *, precision: int = 3) -> str:
        """Convert Ephemeris Time ET to a UTC ISO timestamp string."""
        return self._time_conv.et_to_utc(et, precision=precision)

    # --- Lunar Orientation ---

    def get_lunar_orientation(
        self,
        utc_or_et: str | float,
        *,
        target_frame: str = FRAME_MOON_ME,
        base_frame: str = FRAME_J2000,
    ) -> LunarOrientationResult:
        """Calculate the Moon's orientation and rotation matrix at the specified epoch."""
        et = self._resolve_et(utc_or_et)
        return self._orientation_svc.get_orientation(
            et, target_frame=target_frame, base_frame=base_frame
        )

    # --- Sun Position & Subsolar Point ---

    def get_sun_position(
        self,
        utc_or_et: str | float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> SunPositionResult:
        """Compute Sun position vector and distance relative to the Moon."""
        et = self._resolve_et(utc_or_et)
        return self._sun_svc.get_sun_position(et, frame=frame, abcorr=abcorr)

    def get_subsolar_point(
        self,
        utc_or_et: str | float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> SubsolarPointResult:
        """Compute the lunar subsolar point on the reference surface."""
        et = self._resolve_et(utc_or_et)
        return self._sun_svc.get_subsolar_point(et, frame=frame, abcorr=abcorr)

    # --- Local Solar Geometry ---

    def get_solar_geometry(
        self,
        latitude_deg: float,
        longitude_deg: float,
        utc_time: str,
        *,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> SolarGeometryResult:
        """Calculate local solar elevation, azimuth, and zenith at a single lunar location."""
        return self._solar_geom_svc.calculate_solar_geometry(
            latitude_deg,
            longitude_deg,
            utc_time,
            elevation_datum_m=elevation_datum_m,
            abcorr=abcorr,
        )

    def get_batch_solar_geometry(
        self,
        coordinates: Sequence[tuple[float, float, float]],  # (lat, lon, elev)
        utc_time: str,
        *,
        abcorr: AberrationCorrection = "NONE",
    ) -> list[SolarGeometryResult]:
        """Compute solar geometry for multiple lunar locations at the same epoch."""
        return self._solar_geom_svc.calculate_batch_solar_geometry(
            coordinates, utc_time, abcorr=abcorr
        )

    # --- Earth Position & Sub-Earth Libration ---

    def get_earth_position(
        self,
        utc_or_et: str | float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> EarthPositionResult:
        """Compute Earth position vector and distance relative to the Moon."""
        et = self._resolve_et(utc_or_et)
        return self._earth_svc.get_earth_position(et, frame=frame, abcorr=abcorr)

    def get_subearth_point(
        self,
        utc_or_et: str | float,
        *,
        frame: str = FRAME_MOON_ME,
        abcorr: AberrationCorrection = "NONE",
    ) -> SubearthPointResult:
        """Compute the lunar sub-Earth point (optical and physical libration coordinates)."""
        et = self._resolve_et(utc_or_et)
        return self._earth_svc.get_subearth_point(et, frame=frame, abcorr=abcorr)

    # --- Local Earth Geometry (Direct-to-Earth Communication) ---

    def get_earth_geometry(
        self,
        latitude_deg: float,
        longitude_deg: float,
        utc_time: str,
        *,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> EarthGeometryResult:
        """Calculate local Earth elevation, azimuth, and zenith at a single lunar location."""
        return self._earth_geom_svc.calculate_earth_geometry(
            latitude_deg,
            longitude_deg,
            utc_time,
            elevation_datum_m=elevation_datum_m,
            abcorr=abcorr,
        )

    def get_batch_earth_geometry(
        self,
        coordinates: Sequence[tuple[float, float, float]],  # (lat, lon, elev)
        utc_time: str,
        *,
        abcorr: AberrationCorrection = "NONE",
    ) -> list[EarthGeometryResult]:
        """Compute Earth geometry for multiple lunar locations at the same epoch."""
        return self._earth_geom_svc.calculate_batch_earth_geometry(
            coordinates, utc_time, abcorr=abcorr
        )

    # --- Solar Time-Series & Events ---

    def get_solar_time_series(
        self,
        latitude_deg: float,
        longitude_deg: float,
        start_utc: str,
        end_utc: str,
        *,
        step_seconds: float = 3600.0,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> SolarTimeSeriesResult:
        """Generate a sequential time-series of solar geometry across an interval."""
        return self._time_series_svc.generate_time_series(
            latitude_deg,
            longitude_deg,
            start_utc,
            end_utc,
            step_seconds=step_seconds,
            elevation_datum_m=elevation_datum_m,
            abcorr=abcorr,
        )

    def get_solar_events(
        self,
        latitude_deg: float,
        longitude_deg: float,
        start_utc: str,
        end_utc: str,
        *,
        elevation_datum_m: float = 0.0,
        target_precision_seconds: float = 1.0,
        coarse_step_seconds: float = 1800.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> list[SolarEventResult]:
        """Detect geometric sunrise, sunset, and grazing events with bisection root refinement."""
        return self._events_svc.detect_events(
            latitude_deg,
            longitude_deg,
            start_utc,
            end_utc,
            elevation_datum_m=elevation_datum_m,
            target_precision_seconds=target_precision_seconds,
            coarse_step_seconds=coarse_step_seconds,
            abcorr=abcorr,
        )

    # --- G5 Simulation Handoff Interface ---

    def get_sun_vector_for_terrain(
        self,
        latitude_deg: float,
        longitude_deg: float,
        utc_time: str,
        *,
        elevation_datum_m: float = 0.0,
        abcorr: AberrationCorrection = "NONE",
    ) -> SunTerrainVectorResult:
        """Primary G5 handoff method: returns structured SunTerrainVectorResult.

        Provides G5 scientific simulation with Sun direction vectors in MOON_ME Cartesian frame
        (for raycasting through terrain DEMs) as well as local ENU, elevation, azimuth, distance,
        and provenance without requiring G5 to directly import or invoke CSPICE.
        """
        geom = self.get_solar_geometry(
            latitude_deg,
            longitude_deg,
            utc_time,
            elevation_datum_m=elevation_datum_m,
            abcorr=abcorr,
        )
        return SunTerrainVectorResult(
            sun_direction_moon_me=geom.sun_direction_moon_me,
            sun_direction_local_enu=geom.sun_direction_local,
            solar_elevation_deg=geom.solar_elevation_deg,
            solar_azimuth_deg=geom.solar_azimuth_deg,
            azimuth_defined=geom.azimuth_defined,
            reference_frame=geom.reference_frame,
            epoch_utc=geom.epoch_utc,
            epoch_et=geom.ephemeris_time_et,
            sun_distance_km=geom.sun_distance_km,
            kernel_manifest_id=geom.provenance.manifest_id,
            aberration_correction=geom.provenance.aberration_correction,
            provenance=geom.provenance,
        )

    # --- Coordinate Transformations ---

    def selenographic_to_cartesian(
        self, lat_deg: float, lon_deg: float, elevation_m: float = 0.0
    ) -> tuple[float, float, float]:
        """Convert Selenographic (lat, lon, elev) to Cartesian (X, Y, Z in MOON_ME) in meters."""
        return selenographic_to_cartesian(lat_deg, lon_deg, elevation_datum_m=elevation_m)

    def cartesian_to_selenographic(
        self, x_m: float, y_m: float, z_m: float
    ) -> tuple[float, float, float]:
        """Convert Cartesian (X, Y, Z in MOON_ME) to Selenographic (lat, lon, elev)."""
        return cartesian_to_selenographic(x_m, y_m, z_m)

    def polar_stereographic_to_cartesian(
        self, x_proj_m: float, y_proj_m: float, elevation_m: float = 0.0
    ) -> tuple[float, float, float]:
        """Convert G3 Polar Stereographic projected coords to Cartesian (X, Y, Z in MOON_ME)."""
        return polar_stereographic_to_cartesian(x_proj_m, y_proj_m, elevation_datum_m=elevation_m)

    def cartesian_to_polar_stereographic(
        self, x_m: float, y_m: float, z_m: float
    ) -> tuple[float, float, float]:
        """Convert Cartesian (X, Y, Z in MOON_ME) to G3 Polar Stereographic projected coords."""
        return cartesian_to_polar_stereographic(x_m, y_m, z_m)

    def _resolve_et(self, utc_or_et: str | float) -> float:
        if isinstance(utc_or_et, str):
            return self.utc_to_et(utc_or_et)
        return float(utc_or_et)
