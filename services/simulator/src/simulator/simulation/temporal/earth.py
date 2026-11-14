"""Temporal Direct-to-Earth (DTE) visibility simulation engine for comm window analysis."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from simulator.geometry.contracts import EarthGeometryResult
from simulator.geometry.service import LunarGeometryService
from simulator.simulation.contracts import (
    ContinuousInterval,
    ContinuousIntervalType,
    EarthVisibilityStatus,
    IntervalDurationType,
    SimulationConfigurationError,
    SimulationProvenance,
    TemporalEarthVisibilityResult,
    TemporalEarthVisibilitySample,
    TerrainHorizonProfile,
)
from simulator.simulation.visibility.earth import EarthVisibilityEvaluator


def parse_utc_iso(utc_str: str) -> datetime:
    """Parse an ISO 8601 UTC string into a timezone-aware datetime."""
    clean = utc_str.replace("Z", "+00:00")
    dt = datetime.fromisoformat(clean)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


class TemporalEarthVisibilityEngine:
    """Simulates Direct-to-Earth (DTE) visibility and comm blackout histories over intervals."""

    def __init__(
        self,
        geometry_service: LunarGeometryService,
        visibility_evaluator: EarthVisibilityEvaluator | None = None,
    ) -> None:
        self._geom_service = geometry_service
        self._evaluator = visibility_evaluator or EarthVisibilityEvaluator()

    def simulate(
        self,
        horizon_profile: TerrainHorizonProfile,
        start_utc: str,
        end_utc: str,
        step_seconds: float = 3600.0,
    ) -> TemporalEarthVisibilityResult:
        """Simulate Direct-to-Earth visibility time-series across [start_utc, end_utc]."""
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
        elev_m = horizon_profile.observer_elevation_m

        samples: list[TemporalEarthVisibilitySample] = []

        for ep_dt in epochs:
            ep_str = ep_dt.isoformat().replace("+00:00", "Z")
            earth_geom: EarthGeometryResult = self._geom_service.get_earth_geometry(
                latitude_deg=lat,
                longitude_deg=lon,
                utc_time=ep_str,
                elevation_datum_m=elev_m,
            )

            vis_res = self._evaluator.evaluate_visibility(horizon_profile, earth_geom)

            samples.append(
                TemporalEarthVisibilitySample(
                    epoch_utc=ep_str,
                    earth_elevation_deg=vis_res.earth_elevation_deg,
                    earth_azimuth_deg=vis_res.earth_azimuth_deg,
                    horizon_elevation_deg=vis_res.horizon_elevation_deg,
                    elevation_margin_deg=vis_res.elevation_margin_deg,
                    status=vis_res.status,
                    is_visible=vis_res.is_visible,
                )
            )

        # Compute continuous intervals and transition statistics
        sample_count = len(samples)
        valid_count = sum(
            1 for s in samples if s.status != EarthVisibilityStatus.INVALID_OR_UNKNOWN
        )
        vis_count = sum(1 for s in samples if s.is_visible)
        occult_count = sum(
            1
            for s in samples
            if s.status
            in (
                EarthVisibilityStatus.TERRAIN_OCCULTED,
                EarthVisibilityStatus.BELOW_GEOMETRIC_HORIZON,
            )
        )
        unknown_count = sample_count - valid_count

        vis_pct = (vis_count / valid_count * 100.0) if valid_count > 0 else 0.0
        occult_pct = (occult_count / valid_count * 100.0) if valid_count > 0 else 0.0
        coverage_fraction = (valid_count / sample_count) if sample_count > 0 else 0.0

        longest_visibility = self._find_longest_interval(
            samples=samples,
            target_type=ContinuousIntervalType.DAYLIGHT,  # Represents open LOS
            step_seconds=step_seconds,
        )
        longest_blackout = self._find_longest_interval(
            samples=samples,
            target_type=ContinuousIntervalType.DARKNESS,  # Represents blackout
            step_seconds=step_seconds,
        )

        transitions = 0
        for i in range(len(samples) - 1):
            if samples[i].is_visible != samples[i + 1].is_visible:
                transitions += 1

        provenance = SimulationProvenance(
            terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
            terrain_crs=horizon_profile.provenance.terrain_crs,
            coordinate_frame=horizon_profile.provenance.coordinate_frame,
            kernel_manifest_id=getattr(self._geom_service, "active_manifest_id", "DE421"),
            calculation_epoch_utc=start_utc,
            calculation_method="SAMPLED_EARTH_TEMPORAL_SIMULATION",
            horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            uncertainty_model="SAMPLED_STEP_UNCERTAINTY",
        )

        return TemporalEarthVisibilityResult(
            observer_lat_deg=lat,
            observer_lon_deg=lon,
            start_utc=start_utc,
            end_utc=end_utc,
            step_seconds=step_seconds,
            total_duration_seconds=total_duration_s,
            sample_count=sample_count,
            valid_sample_count=valid_count,
            visible_sample_count=vis_count,
            occulted_sample_count=occult_count,
            unknown_sample_count=unknown_count,
            visibility_percentage=vis_pct,
            occulted_percentage=occult_pct,
            longest_continuous_visibility=longest_visibility,
            longest_continuous_blackout=longest_blackout,
            transitions_count=transitions,
            coverage_fraction=coverage_fraction,
            duration_type=IntervalDurationType.SAMPLED_ESTIMATE,
            samples=tuple(samples),
            provenance=provenance,
        )

    def _find_longest_interval(
        self,
        samples: list[TemporalEarthVisibilitySample],
        target_type: ContinuousIntervalType,
        step_seconds: float,
    ) -> ContinuousInterval | None:
        """Scan samples and identify the longest continuous block matching target_type."""
        want_visible = target_type == ContinuousIntervalType.DAYLIGHT

        best_interval: ContinuousInterval | None = None
        current_start: str | None = None
        current_samples = 0
        last_valid_epoch = ""

        for s in samples:
            # Skip invalid/unknown samples
            if s.status == EarthVisibilityStatus.INVALID_OR_UNKNOWN:
                if current_start is not None:
                    duration = max(0.0, (current_samples - 1) * step_seconds)
                    if best_interval is None or duration > best_interval.duration_seconds:
                        best_interval = ContinuousInterval(
                            interval_type=target_type,
                            start_utc=current_start,
                            end_utc=last_valid_epoch,
                            duration_seconds=duration,
                            sample_count=current_samples,
                            duration_type=IntervalDurationType.SAMPLED_ESTIMATE,
                        )
                    current_start = None
                    current_samples = 0
                continue

            matches = s.is_visible == want_visible
            if matches:
                if current_start is None:
                    current_start = s.epoch_utc
                current_samples += 1
                last_valid_epoch = s.epoch_utc
            else:
                if current_start is not None:
                    duration = max(0.0, (current_samples - 1) * step_seconds)
                    if best_interval is None or duration > best_interval.duration_seconds:
                        best_interval = ContinuousInterval(
                            interval_type=target_type,
                            start_utc=current_start,
                            end_utc=last_valid_epoch,
                            duration_seconds=duration,
                            sample_count=current_samples,
                            duration_type=IntervalDurationType.SAMPLED_ESTIMATE,
                        )
                    current_start = None
                    current_samples = 0

        # Handle interval reaching the end of the simulation window
        if current_start is not None:
            duration = max(0.0, (current_samples - 1) * step_seconds)
            if best_interval is None or duration > best_interval.duration_seconds:
                best_interval = ContinuousInterval(
                    interval_type=target_type,
                    start_utc=current_start,
                    end_utc=last_valid_epoch,
                    duration_seconds=duration,
                    sample_count=current_samples,
                    duration_type=IntervalDurationType.SAMPLED_ESTIMATE,
                )

        return best_interval
