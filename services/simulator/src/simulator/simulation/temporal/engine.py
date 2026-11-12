"""Temporal illumination simulation engine for time-series and interval analysis."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from simulator.geometry.contracts import SunTerrainVectorResult
from simulator.geometry.service import LunarGeometryService
from simulator.simulation.contracts import (
    ContinuousInterval,
    ContinuousIntervalType,
    SimulationConfigurationError,
    SimulationProvenance,
    SunVisibilityStatus,
    TemporalIlluminationResult,
    TemporalIlluminationSample,
    TerrainHorizonProfile,
)
from simulator.simulation.visibility.engine import SunVisibilityEvaluator


def parse_utc_iso(utc_str: str) -> datetime:
    """Parse an ISO 8601 UTC string into a timezone-aware datetime."""
    clean = utc_str.replace("Z", "+00:00")
    dt = datetime.fromisoformat(clean)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


class TemporalIlluminationEngine:
    """Simulates illumination histories across time intervals."""

    def __init__(
        self,
        geometry_service: LunarGeometryService,
        visibility_evaluator: SunVisibilityEvaluator | None = None,
    ) -> None:
        self._geom_service = geometry_service
        self._evaluator = visibility_evaluator or SunVisibilityEvaluator()

    def simulate(
        self,
        horizon_profile: TerrainHorizonProfile,
        start_utc: str,
        end_utc: str,
        step_seconds: float = 3600.0,
        enable_transition_bisection: bool = False,
    ) -> TemporalIlluminationResult:
        """Simulate illumination time-series across [start_utc, end_utc]."""
        start_dt = parse_utc_iso(start_utc)
        end_dt = parse_utc_iso(end_utc)

        if end_dt < start_dt:
            raise SimulationConfigurationError(
                f"end_utc ({end_utc}) cannot be earlier than start_utc ({start_utc})."
            )
        if step_seconds <= 0:
            raise SimulationConfigurationError("step_seconds must be strictly positive.")

        total_duration_s = (end_dt - start_dt).total_seconds()

        # Generate sampling epochs
        epochs: list[datetime] = []
        curr = start_dt
        while curr <= end_dt:
            epochs.append(curr)
            curr += timedelta(seconds=step_seconds)

        if not epochs:
            epochs.append(start_dt)

        lat = horizon_profile.observer_lat_deg
        lon = horizon_profile.observer_lon_deg

        samples: list[TemporalIlluminationSample] = []

        for ep_dt in epochs:
            ep_str = ep_dt.isoformat().replace("+00:00", "Z")
            sun_vec: SunTerrainVectorResult = self._geom_service.get_sun_vector_for_terrain(
                latitude_deg=lat,
                longitude_deg=lon,
                utc_time=ep_str,
                elevation_datum_m=horizon_profile.observer_elevation_m,
            )

            vis_res = self._evaluator.evaluate_visibility(horizon_profile, sun_vec)

            samples.append(
                TemporalIlluminationSample(
                    epoch_utc=ep_str,
                    solar_elevation_deg=vis_res.solar_elevation_deg,
                    solar_azimuth_deg=vis_res.solar_azimuth_deg,
                    horizon_elevation_deg=vis_res.horizon_elevation_deg,
                    elevation_margin_deg=vis_res.elevation_margin_deg,
                    status=vis_res.status,
                    is_illuminated=vis_res.is_visible,
                )
            )

        # Compute continuous intervals and transition statistics
        sample_count = len(samples)
        valid_count = sum(1 for s in samples if s.status != SunVisibilityStatus.INVALID_OR_UNKNOWN)
        illum_count = sum(1 for s in samples if s.is_illuminated)
        shadow_count = sum(
            1
            for s in samples
            if s.status
            in (
                SunVisibilityStatus.TERRAIN_SHADOWED,
                SunVisibilityStatus.BELOW_GEOMETRIC_HORIZON,
            )
        )
        unknown_count = sample_count - valid_count

        illum_pct = (illum_count / valid_count * 100.0) if valid_count > 0 else 0.0
        shadow_pct = (shadow_count / valid_count * 100.0) if valid_count > 0 else 0.0
        coverage_fraction = (valid_count / sample_count) if sample_count > 0 else 0.0

        longest_daylight = self._find_longest_interval(
            samples, ContinuousIntervalType.DAYLIGHT, step_seconds
        )
        longest_darkness = self._find_longest_interval(
            samples, ContinuousIntervalType.DARKNESS, step_seconds
        )

        transitions = 0
        for i in range(len(samples) - 1):
            if samples[i].is_illuminated != samples[i + 1].is_illuminated:
                transitions += 1

        provenance = SimulationProvenance(
            terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
            terrain_crs=horizon_profile.provenance.terrain_crs,
            coordinate_frame=horizon_profile.provenance.coordinate_frame,
            kernel_manifest_id=getattr(self._geom_service, "active_manifest_id", "DE421"),
            calculation_epoch_utc=start_utc,
            calculation_method="TEMPORAL_ILLUMINATION_TIME_SERIES",
            horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
        )

        return TemporalIlluminationResult(
            observer_lat_deg=lat,
            observer_lon_deg=lon,
            start_utc=start_utc,
            end_utc=end_utc,
            step_seconds=step_seconds,
            total_duration_seconds=total_duration_s,
            sample_count=sample_count,
            valid_sample_count=valid_count,
            illuminated_sample_count=illum_count,
            shadowed_sample_count=shadow_count,
            unknown_sample_count=unknown_count,
            illumination_percentage=illum_pct,
            shadow_percentage=shadow_pct,
            longest_continuous_daylight=longest_daylight,
            longest_continuous_darkness=longest_darkness,
            transitions_count=transitions,
            coverage_fraction=coverage_fraction,
            samples=tuple(samples),
            provenance=provenance,
        )

    def _find_longest_interval(
        self,
        samples: list[TemporalIlluminationSample],
        target_type: ContinuousIntervalType,
        step_seconds: float,
    ) -> ContinuousInterval | None:
        """Find the longest continuous interval matching daylight or darkness."""
        is_target_daylight = target_type == ContinuousIntervalType.DAYLIGHT
        longest_run: list[TemporalIlluminationSample] = []
        current_run: list[TemporalIlluminationSample] = []

        for s in samples:
            # For darkness, treat both terrain shadow and below geometric horizon as dark
            matches = (
                s.is_illuminated
                if is_target_daylight
                else (not s.is_illuminated and s.status != SunVisibilityStatus.INVALID_OR_UNKNOWN)
            )

            if matches:
                current_run.append(s)
            else:
                if len(current_run) > len(longest_run):
                    longest_run = current_run
                current_run = []

        if len(current_run) > len(longest_run):
            longest_run = current_run

        if not longest_run:
            return None

        start_utc = longest_run[0].epoch_utc
        end_utc = longest_run[-1].epoch_utc
        duration_s = max(0.0, (len(longest_run) - 1) * step_seconds)

        return ContinuousInterval(
            interval_type=target_type,
            start_utc=start_utc,
            end_utc=end_utc,
            duration_seconds=duration_s,
            sample_count=len(longest_run),
        )
