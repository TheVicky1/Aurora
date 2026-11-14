"""Temporal illumination simulation engine for time-series and interval analysis."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from simulator.geometry.contracts import SunTerrainVectorResult
from simulator.geometry.service import LunarGeometryService
from simulator.simulation.contracts import (
    ContinuousInterval,
    ContinuousIntervalType,
    IntervalDurationType,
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
        enable_transition_bisection: bool = False,
        bisection_precision_seconds: float = 1.0,
    ) -> None:
        self._geom_service = geometry_service
        self._evaluator = visibility_evaluator or SunVisibilityEvaluator()
        self._enable_bisection = enable_transition_bisection
        self._bisection_precision = bisection_precision_seconds

    def simulate(
        self,
        horizon_profile: TerrainHorizonProfile,
        start_utc: str,
        end_utc: str,
        step_seconds: float = 3600.0,
        enable_transition_bisection: bool | None = None,
        bisection_precision_seconds: float | None = None,
    ) -> TemporalIlluminationResult:
        """Simulate illumination time-series across [start_utc, end_utc]."""
        use_bisection = (
            self._enable_bisection
            if enable_transition_bisection is None
            else enable_transition_bisection
        )
        prec_seconds = (
            self._bisection_precision
            if bisection_precision_seconds is None
            else bisection_precision_seconds
        )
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
            samples=samples,
            target_type=ContinuousIntervalType.DAYLIGHT,
            step_seconds=step_seconds,
            horizon_profile=horizon_profile,
            enable_bisection=use_bisection,
            target_precision_s=prec_seconds,
        )
        longest_darkness = self._find_longest_interval(
            samples=samples,
            target_type=ContinuousIntervalType.DARKNESS,
            step_seconds=step_seconds,
            horizon_profile=horizon_profile,
            enable_bisection=use_bisection,
            target_precision_s=prec_seconds,
        )

        transitions = 0
        for i in range(len(samples) - 1):
            if samples[i].is_illuminated != samples[i + 1].is_illuminated:
                transitions += 1

        refinement_applied = any(
            interval is not None and interval.duration_type == IntervalDurationType.EVENT_REFINED
            for interval in (longest_daylight, longest_darkness)
        )
        dur_type = (
            IntervalDurationType.EVENT_REFINED
            if refinement_applied
            else IntervalDurationType.SAMPLED_ESTIMATE
        )

        provenance = SimulationProvenance(
            terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
            terrain_crs=horizon_profile.provenance.terrain_crs,
            coordinate_frame=horizon_profile.provenance.coordinate_frame,
            kernel_manifest_id=getattr(self._geom_service, "active_manifest_id", "DE421"),
            calculation_epoch_utc=start_utc,
            calculation_method=(
                "EVENT_REFINED_TEMPORAL_SIMULATION"
                if use_bisection
                else "SAMPLED_TEMPORAL_SIMULATION"
            ),
            horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            uncertainty_model=(
                f"BISECTION_TRANSITION_PRECISION_{prec_seconds}S"
                if use_bisection
                else "SAMPLED_STEP_UNCERTAINTY"
            ),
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
            duration_type=dur_type,
            transition_refinement_applied=refinement_applied,
            samples=tuple(samples),
            provenance=provenance,
        )

    def _bisect_transition(
        self,
        horizon_profile: TerrainHorizonProfile,
        t_before_dt: datetime,
        t_after_dt: datetime,
        vis_before: bool,
        tolerance_seconds: float = 1.0,
        max_iterations: int = 24,
    ) -> tuple[datetime, float] | None:
        """Bisect between t_before and t_after to locate exact terrain horizon crossing."""
        t_low = t_before_dt
        t_high = t_after_dt
        lat = horizon_profile.observer_lat_deg
        lon = horizon_profile.observer_lon_deg
        elev_m = horizon_profile.observer_elevation_m

        for _ in range(max_iterations):
            dt_diff = (t_high - t_low).total_seconds()
            if dt_diff <= tolerance_seconds:
                break

            t_mid = t_low + timedelta(seconds=dt_diff / 2.0)
            ep_mid = t_mid.isoformat().replace("+00:00", "Z")
            sun_mid = self._geom_service.get_sun_vector_for_terrain(
                latitude_deg=lat,
                longitude_deg=lon,
                utc_time=ep_mid,
                elevation_datum_m=elev_m,
            )
            res_mid = self._evaluator.evaluate_visibility(horizon_profile, sun_mid)
            if res_mid.status == SunVisibilityStatus.INVALID_OR_UNKNOWN:
                return None
            if res_mid.is_visible == vis_before:
                t_low = t_mid
            else:
                t_high = t_mid

        t_event = t_low + (t_high - t_low) / 2
        achieved_prec = (t_high - t_low).total_seconds()
        return t_event, achieved_prec

    def _find_longest_interval(
        self,
        samples: list[TemporalIlluminationSample],
        target_type: ContinuousIntervalType,
        step_seconds: float,
        horizon_profile: TerrainHorizonProfile | None = None,
        enable_bisection: bool = False,
        target_precision_s: float = 1.0,
    ) -> ContinuousInterval | None:
        """Find the longest continuous interval matching daylight or darkness."""
        is_target_daylight = target_type == ContinuousIntervalType.DAYLIGHT
        longest_indices: list[int] = []
        current_indices: list[int] = []

        for idx, s in enumerate(samples):
            matches = (
                s.is_illuminated
                if is_target_daylight
                else (not s.is_illuminated and s.status != SunVisibilityStatus.INVALID_OR_UNKNOWN)
            )

            if matches:
                current_indices.append(idx)
            else:
                if len(current_indices) > len(longest_indices):
                    longest_indices = current_indices
                current_indices = []

        if len(current_indices) > len(longest_indices):
            longest_indices = current_indices

        if not longest_indices:
            return None

        first_idx = longest_indices[0]
        last_idx = longest_indices[-1]

        start_dt = parse_utc_iso(samples[first_idx].epoch_utc)
        end_dt = parse_utc_iso(samples[last_idx].epoch_utc)
        duration_s = max(0.0, (len(longest_indices) - 1) * step_seconds)
        dur_type = IntervalDurationType.SAMPLED_ESTIMATE
        achieved_precision: float | None = None

        # Refine interval start/end if requested and adjacent samples exist
        if enable_bisection and horizon_profile is not None and self._geom_service is not None:
            # Refine onset if prior sample exists with opposite state
            if (
                first_idx > 0
                and samples[first_idx - 1].status != SunVisibilityStatus.INVALID_OR_UNKNOWN
            ):
                t_prev = parse_utc_iso(samples[first_idx - 1].epoch_utc)
                vis_prev = samples[first_idx - 1].is_illuminated
                refined_start = self._bisect_transition(
                    horizon_profile=horizon_profile,
                    t_before_dt=t_prev,
                    t_after_dt=start_dt,
                    vis_before=vis_prev,
                    tolerance_seconds=target_precision_s,
                )
                if refined_start is not None:
                    start_dt, achieved_precision = refined_start

            # Refine end if subsequent sample exists with opposite state
            if (
                last_idx < len(samples) - 1
                and samples[last_idx + 1].status != SunVisibilityStatus.INVALID_OR_UNKNOWN
            ):
                t_next = parse_utc_iso(samples[last_idx + 1].epoch_utc)
                vis_last = samples[last_idx].is_illuminated
                refined_end = self._bisect_transition(
                    horizon_profile=horizon_profile,
                    t_before_dt=end_dt,
                    t_after_dt=t_next,
                    vis_before=vis_last,
                    tolerance_seconds=target_precision_s,
                )
                if refined_end is not None:
                    end_dt, prec_end = refined_end
                    achieved_precision = max(achieved_precision or 0.0, prec_end)

            duration_s = max(0.0, (end_dt - start_dt).total_seconds())
            if achieved_precision is not None:
                dur_type = IntervalDurationType.EVENT_REFINED

        return ContinuousInterval(
            interval_type=target_type,
            start_utc=start_dt.isoformat().replace("+00:00", "Z"),
            end_utc=end_dt.isoformat().replace("+00:00", "Z"),
            duration_seconds=duration_s,
            sample_count=len(longest_indices),
            duration_type=dur_type,
            transition_precision_seconds=achieved_precision,
        )
