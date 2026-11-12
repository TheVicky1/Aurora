"""Solar geometry time-series generation across configurable temporal intervals."""

from __future__ import annotations

import math

from simulator.geodesy import normalize_longitude_east_deg
from simulator.geometry.contracts import (
    AberrationCorrection,
    GeometricSolarRegime,
    GeometryError,
    ScientificProvenance,
    SolarTimeSeriesResult,
    SolarTimeSeriesSample,
)
from simulator.geometry.frames.registry import FRAME_MOON_ME, LUNAR_REFERENCE_RADIUS_M
from simulator.geometry.solar.position import LocalSolarGeometryService
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager
from simulator.geometry.time.converter import TimeConverter

MAX_SERIES_SAMPLES = 50_000


class SolarTimeSeriesService:
    """Generates continuous time-series of solar geometry across specified epochs."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._time_conv = TimeConverter(self._manager)
        self._geom_service = LocalSolarGeometryService(self._manager)
        self._client = SpiceClient()

    def generate_time_series(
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
        """Generate a sequential time-series of solar geometry samples."""
        if step_seconds <= 0.0:
            raise GeometryError(
                f"step_seconds must be positive, got {step_seconds}",
                error_code="INVALID_STEP_SIZE",
            )

        start_et = self._time_conv.utc_to_et(start_utc)
        end_et = self._time_conv.utc_to_et(end_utc)

        if end_et <= start_et:
            raise GeometryError(
                f"end_utc ({end_utc}) must be strictly after start_utc ({start_utc})",
                error_code="INVALID_TIME_INTERVAL",
            )

        total_span = end_et - start_et
        estimated_samples = int(math.ceil(total_span / step_seconds)) + 1
        if estimated_samples > MAX_SERIES_SAMPLES:
            raise GeometryError(
                f"Requested time-series would generate {estimated_samples} samples, "
                f"exceeding safety limit of {MAX_SERIES_SAMPLES}.",
                error_code="SERIES_LIMIT_EXCEEDED",
            )

        samples: list[SolarTimeSeriesSample] = []
        curr_et = start_et
        min_elev = 999.0
        max_elev = -999.0
        elev_sum = 0.0

        while curr_et <= end_et + 1e-6:
            res = self._geom_service.calculate_solar_geometry_at_et(
                latitude_deg,
                longitude_deg,
                curr_et,
                elevation_datum_m=elevation_datum_m,
                abcorr=abcorr,
            )
            samples.append(
                SolarTimeSeriesSample(
                    epoch_utc=res.epoch_utc,
                    ephemeris_time_et=curr_et,
                    solar_elevation_deg=res.solar_elevation_deg,
                    solar_azimuth_deg=res.solar_azimuth_deg,
                    azimuth_defined=res.azimuth_defined,
                    solar_zenith_deg=res.solar_zenith_deg,
                    is_above_reference_horizon=res.is_above_reference_horizon,
                    sun_distance_km=res.sun_distance_km,
                )
            )
            min_elev = min(min_elev, res.solar_elevation_deg)
            max_elev = max(max_elev, res.solar_elevation_deg)
            elev_sum += res.solar_elevation_deg
            curr_et += step_seconds

        mean_elev = elev_sum / len(samples) if samples else 0.0

        # Classify polar geometric solar regime over the window
        if min_elev > 0.0:
            regime = GeometricSolarRegime.CONTINUOUS_DAYLIGHT
        elif max_elev < 0.0:
            regime = GeometricSolarRegime.CONTINUOUS_DARKNESS
        else:
            regime = GeometricSolarRegime.DIURNAL_CROSSINGS

        prov = ScientificProvenance(
            manifest_id=self._manager.manifest.manifest_id,
            manifest_sha256=self._manager.manifest.manifest_sha256,
            calculation_epoch_utc=f"{start_utc} to {end_utc}",
            ephemeris_time_et=start_et,
            reference_frame=FRAME_MOON_ME,
            aberration_correction=abcorr,
            reference_body="MOON",
            reference_radius_m=LUNAR_REFERENCE_RADIUS_M,
            calculation_method="Uniform temporal stepping; reference-body normal geometry",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return SolarTimeSeriesResult(
            latitude_deg=latitude_deg,
            longitude_deg=normalize_longitude_east_deg(longitude_deg),
            elevation_datum_m=elevation_datum_m,
            start_utc=start_utc,
            end_utc=end_utc,
            step_seconds=step_seconds,
            sample_count=len(samples),
            samples=tuple(samples),
            min_solar_elevation_deg=min_elev,
            max_solar_elevation_deg=max_elev,
            mean_solar_elevation_deg=mean_elev,
            solar_regime=regime,
            illumination_regime=regime,
            provenance=prov,
        )
