"""Geometric sunrise and sunset detection via bisection root refinement."""

from __future__ import annotations

from simulator.geometry.contracts import (
    AberrationCorrection,
    GeometryError,
    ScientificProvenance,
    SolarEventResult,
    SolarEventType,
)
from simulator.geometry.frames.registry import FRAME_MOON_ME, LUNAR_REFERENCE_RADIUS_M
from simulator.geometry.solar.position import LocalSolarGeometryService
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager
from simulator.geometry.time.converter import TimeConverter

MAX_BISECTION_ITERATIONS = 100


class SolarEventDetector:
    """Detects geometric sunrise, sunset, and grazing events relative to the reference horizon."""

    def __init__(self, manager: KernelManager | None = None) -> None:
        self._manager = manager or KernelManager()
        self._time_conv = TimeConverter(self._manager)
        self._geom_service = LocalSolarGeometryService(self._manager)
        self._client = SpiceClient()

    def _eval_elevation(
        self,
        lat: float,
        lon: float,
        et: float,
        elev_m: float,
        abcorr: AberrationCorrection = "NONE",
    ) -> float:
        """Internal helper to calculate solar elevation angle at epoch ET."""
        res = self._geom_service.calculate_solar_geometry_at_et(
            lat, lon, et, elevation_datum_m=elev_m, abcorr=abcorr
        )
        return res.solar_elevation_deg

    def detect_events(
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
        """Detect all geometric sunrise and sunset events occurring within [start_utc, end_utc]."""
        start_et = self._time_conv.utc_to_et(start_utc)
        end_et = self._time_conv.utc_to_et(end_utc)

        if end_et <= start_et:
            raise GeometryError(
                f"end_utc ({end_utc}) must be after start_utc ({start_utc})",
                error_code="INVALID_TIME_INTERVAL",
            )

        # 1. Coarse scan: sample across complete interval to collect brackets and bounds
        sample_times: list[float] = []
        sample_elevs: list[float] = []

        curr_et = start_et
        while curr_et < end_et:
            elev = self._eval_elevation(
                latitude_deg, longitude_deg, curr_et, elevation_datum_m, abcorr=abcorr
            )
            sample_times.append(curr_et)
            sample_elevs.append(elev)
            curr_et = min(curr_et + coarse_step_seconds, end_et)

        # Ensure final boundary point is sampled
        if not sample_times or sample_times[-1] < end_et:
            elev_end = self._eval_elevation(
                latitude_deg, longitude_deg, end_et, elevation_datum_m, abcorr=abcorr
            )
            sample_times.append(end_et)
            sample_elevs.append(elev_end)

        global_min_elev = min(sample_elevs)
        global_max_elev = max(sample_elevs)

        # 2. Identify crossing and grazing brackets
        events: list[SolarEventResult] = []
        for idx in range(len(sample_times) - 1):
            t0, t1 = sample_times[idx], sample_times[idx + 1]
            e0, e1 = sample_elevs[idx], sample_elevs[idx + 1]

            # Sign-change crossing or grazing contact near horizon
            is_crossing = (e0 <= 0.0 and e1 >= 0.0) or (e0 >= 0.0 and e1 <= 0.0)
            is_grazing = abs(e0) < 1e-4 or abs(e1) < 1e-4

            if is_crossing or is_grazing:
                event = self._refine_event(
                    latitude_deg,
                    longitude_deg,
                    t0,
                    t1,
                    e0,
                    e1,
                    start_utc,
                    end_utc,
                    elevation_datum_m,
                    target_precision_seconds,
                    global_min_elev,
                    global_max_elev,
                    abcorr=abcorr,
                )
                if event is not None:
                    # Avoid duplicate event if boundary coincides with previous
                    is_new = not events or (
                        event.event_time_et is not None
                        and events[-1].event_time_et is not None
                        and abs(event.event_time_et - events[-1].event_time_et)
                        > target_precision_seconds * 2
                    )
                    if is_new:
                        events.append(event)

        if not events:
            # No events detected: return structured no-event record with bounds over full interval
            prov = ScientificProvenance(
                manifest_id=self._manager.manifest.manifest_id,
                manifest_sha256=self._manager.manifest.manifest_sha256,
                calculation_epoch_utc=f"{start_utc} to {end_utc}",
                ephemeris_time_et=start_et,
                reference_frame=FRAME_MOON_ME,
                aberration_correction=abcorr,
                reference_body="MOON",
                reference_radius_m=LUNAR_REFERENCE_RADIUS_M,
                calculation_method="Coarse scan + bisection; no geometric horizon crossing found",
                kernels_used=self._manager.loaded_kernel_names,
            )
            events.append(
                SolarEventResult(
                    event_type=SolarEventType.NO_EVENT_DETECTED,
                    event_detected=False,
                    event_time_utc=None,
                    event_time_et=None,
                    solar_elevation_deg=None,
                    achieved_precision_seconds=None,
                    bisection_iterations=0,
                    start_utc=start_utc,
                    end_utc=end_utc,
                    min_elevation_deg=global_min_elev,
                    max_elevation_deg=global_max_elev,
                    provenance=prov,
                )
            )

        return events

    def _refine_event(
        self,
        lat: float,
        lon: float,
        t_low: float,
        t_high: float,
        elev_low: float,
        elev_high: float,
        start_utc: str,
        end_utc: str,
        elevation_datum_m: float,
        target_precision_seconds: float,
        min_elev: float,
        max_elev: float,
        abcorr: AberrationCorrection = "NONE",
    ) -> SolarEventResult | None:
        """Refine a zero-crossing bracket down to target temporal precision using bisection."""
        # Classify crossing direction
        if elev_low < 0.0 and elev_high > 0.0:
            event_type = SolarEventType.GEOMETRIC_SUNRISE
        elif elev_low > 0.0 and elev_high < 0.0:
            event_type = SolarEventType.GEOMETRIC_SUNSET
        elif abs(elev_low) < 1e-4 or abs(elev_high) < 1e-4:
            event_type = SolarEventType.GRAZING_EVENT
        else:
            return None

        a = t_low
        b = t_high
        f_a = elev_low
        iterations = 0

        while (b - a) > target_precision_seconds and iterations < MAX_BISECTION_ITERATIONS:
            iterations += 1
            m = (a + b) / 2.0
            f_m = self._eval_elevation(lat, lon, m, elevation_datum_m, abcorr=abcorr)

            if abs(f_m) < 1e-9:
                a = m
                b = m
                break

            if (f_a <= 0.0 and f_m >= 0.0) or (f_a >= 0.0 and f_m <= 0.0):
                b = m
            else:
                a = m
                f_a = f_m

        event_et = (a + b) / 2.0
        achieved_prec = b - a
        final_elev = self._eval_elevation(lat, lon, event_et, elevation_datum_m, abcorr=abcorr)

        event_utc = self._client.et2utc(event_et, "ISOC", 3)
        if not event_utc.endswith("Z"):
            event_utc += "Z"

        prov = ScientificProvenance(
            manifest_id=self._manager.manifest.manifest_id,
            manifest_sha256=self._manager.manifest.manifest_sha256,
            calculation_epoch_utc=event_utc,
            ephemeris_time_et=event_et,
            reference_frame=FRAME_MOON_ME,
            aberration_correction=abcorr,
            reference_body="MOON",
            reference_radius_m=LUNAR_REFERENCE_RADIUS_M,
            calculation_method=f"Bisection zero-crossing refinement ({iterations} iterations)",
            kernels_used=self._manager.loaded_kernel_names,
        )

        return SolarEventResult(
            event_type=event_type,
            event_detected=True,
            event_time_utc=event_utc,
            event_time_et=event_et,
            solar_elevation_deg=final_elev,
            achieved_precision_seconds=achieved_prec,
            bisection_iterations=iterations,
            start_utc=start_utc,
            end_utc=end_utc,
            min_elevation_deg=min_elev,
            max_elevation_deg=max_elev,
            provenance=prov,
        )
