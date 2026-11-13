"""M4.5: Mission Constraints & Operational Windows Synthesis Engine.

Combines illumination, target geometric visibility, communication line-of-sight,
and terrain corridor conditions to synthesize candidate operational windows.
Preserves trade-off rationales, constraint breakdowns, and fail-closed uncertainty.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from simulator.mission_design.contracts import (
    ApproachCorridorResult,
    CommunicationVisibilityResult,
    ConstraintEvaluationDetail,
    ConstraintStatus,
    MissionConfiguration,
    MissionConstraintType,
    OperationalWindow,
    OperationalWindowsResult,
    TargetVisibilityResult,
    VisibilityState,
)
from simulator.simulation.contracts import (
    SunVisibilityStatus,
    TemporalIlluminationResult,
)


class OperationalWindowsEngine:
    """Authoritative scientific engine for M4.5 Operational Windows evaluation."""

    def evaluate_operational_windows(
        self,
        config: MissionConfiguration,
        corridor_result: ApproachCorridorResult,
        target_vis_result: TargetVisibilityResult,
        comm_results: Sequence[CommunicationVisibilityResult],
        illumination_result: TemporalIlluminationResult | None = None,
    ) -> OperationalWindowsResult:
        """Synthesize candidate operational windows meeting all mandatory constraints."""
        traj = config.spacecraft_trajectory
        start_et = max(config.spacecraft_trajectory.start_epoch_et, traj.states[0].epoch_et)
        end_et = min(config.spacecraft_trajectory.end_epoch_et, traj.states[-1].epoch_et)
        step_sec = config.analysis_step_sec

        # Build fast interval lookup helpers preserving tri-state visibility
        def get_target_visibility_state(et: float) -> VisibilityState:
            for iv in target_vis_result.intervals:
                if iv.start_epoch_et <= et <= iv.end_epoch_et:
                    return iv.status
            return VisibilityState.UNKNOWN

        def get_comm_visibility_state(et: float) -> VisibilityState:
            if not comm_results:
                return VisibilityState.CLEAR
            has_unknown = False
            for cr in comm_results:
                endpoint_state = VisibilityState.UNKNOWN
                for iv in cr.intervals:
                    if iv.start_epoch_et <= et <= iv.end_epoch_et:
                        endpoint_state = iv.status
                        break
                if endpoint_state == VisibilityState.OBSTRUCTED:
                    return VisibilityState.OBSTRUCTED
                if endpoint_state == VisibilityState.UNKNOWN:
                    has_unknown = True
            return VisibilityState.UNKNOWN if has_unknown else VisibilityState.CLEAR

        # Evaluate at discrete time steps covering exact bounds [start_et, end_et]
        time_steps: list[tuple[float, str, bool, list[ConstraintEvaluationDetail], list[str]]] = []
        cur_et = start_et
        s0 = traj.states[0]
        try:
            s0_dt = datetime.fromisoformat(s0.epoch_utc.replace("Z", "+00:00"))
        except Exception:
            s0_dt = None

        while True:
            sample_et = min(cur_et, end_et)
            if s0_dt is not None:
                delta_sec = sample_et - s0.epoch_et
                sample_dt = s0_dt + timedelta(seconds=delta_sec)
                utc_str = sample_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                closest_state = min(traj.states, key=lambda s: abs(s.epoch_et - sample_et))
                utc_str = closest_state.epoch_utc

            t_state = get_target_visibility_state(sample_et)
            c_state = get_comm_visibility_state(sample_et)

            step_details: list[ConstraintEvaluationDetail] = []
            reasons_fail: list[str] = []
            all_mandatory_pass = True

            for constraint in config.constraints:
                c_type = constraint.constraint_type
                status = ConstraintStatus.SATISFIED
                observed = 1.0
                thresh = constraint.threshold_value
                unit = constraint.unit
                expl = "Constraint satisfied."

                if c_type == MissionConstraintType.REQUIRE_TARGET_VISIBILITY:
                    if t_state == VisibilityState.CLEAR:
                        observed = 1.0
                        status = ConstraintStatus.SATISFIED
                        expl = "Target landing site is geometrically visible (CLEAR line-of-sight)."
                    elif t_state == VisibilityState.UNKNOWN:
                        observed = 0.0
                        status = ConstraintStatus.UNKNOWN
                        expl = (
                            "Target landing site visibility is INDETERMINATE/UNKNOWN due to "
                            "missing or incomplete terrain elevation data."
                        )
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append("Target visibility indeterminate (UNKNOWN)")
                    else:
                        observed = 0.0
                        status = ConstraintStatus.NOT_SATISFIED
                        expl = "Target site is geometrically OBSTRUCTED by lunar body or terrain."
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append("Target obstructed")

                elif c_type == MissionConstraintType.MIN_COMMUNICATION_DURATION:
                    if c_state == VisibilityState.CLEAR:
                        observed = 1.0
                        status = ConstraintStatus.SATISFIED
                        expl = "Communication link to endpoint is CLEAR."
                    elif c_state == VisibilityState.UNKNOWN:
                        observed = 0.0
                        status = ConstraintStatus.UNKNOWN
                        expl = "Communication link visibility is INDETERMINATE/UNKNOWN."
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append(
                                "Communication link visibility indeterminate (UNKNOWN)"
                            )
                    else:
                        observed = 0.0
                        status = ConstraintStatus.NOT_SATISFIED
                        expl = "Communication link to endpoint is OCCULTED."
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append("Communication link occulted")

                elif c_type == MissionConstraintType.MIN_APPROACH_TERRAIN_COVERAGE:
                    observed = corridor_result.spatial_coverage_fraction
                    if (
                        corridor_result.spatial_coverage_fraction == 0.0
                        and corridor_result.unknown_terrain_encountered
                    ):
                        status = ConstraintStatus.UNKNOWN
                        expl = "Corridor terrain DEM unprovided; coverage cannot be evaluated."
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append("Corridor terrain unprovided (UNKNOWN)")
                    elif observed < thresh:
                        status = ConstraintStatus.NOT_SATISFIED
                        expl = (
                            f"Approach corridor terrain coverage {observed:.1%} "
                            f"below required threshold {thresh:.1%}."
                        )
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append("Incomplete corridor coverage")

                elif c_type == MissionConstraintType.MAX_APPROACH_SLOPE:
                    if corridor_result.max_slope_deg is None:
                        observed = float("nan")
                        status = ConstraintStatus.UNKNOWN
                        expl = (
                            "Approach corridor slope is UNKNOWN because terrain DEM was unprovided."
                        )
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append("Corridor slope unknown (no DEM)")
                    else:
                        observed = corridor_result.max_slope_deg
                        if observed > thresh:
                            status = ConstraintStatus.NOT_SATISFIED
                            expl = (
                                f"Maximum approach corridor slope {observed:.1f}° "
                                f"exceeds limit {thresh:.1f}°."
                            )
                            if constraint.is_mandatory:
                                all_mandatory_pass = False
                                reasons_fail.append(
                                    f"Steep slope ({observed:.1f}° > {thresh:.1f}°)"
                                )

                elif c_type == MissionConstraintType.MIN_ILLUMINATION_DURATION:
                    if illumination_result is None:
                        observed = float("nan")
                        status = ConstraintStatus.UNKNOWN
                        expl = (
                            "G5 temporal illumination time-series unprovided; "
                            "solar illumination duration cannot be evaluated."
                        )
                        if constraint.is_mandatory:
                            all_mandatory_pass = False
                            reasons_fail.append("Solar illumination indeterminate (UNKNOWN)")
                    else:
                        if not illumination_result.samples:
                            observed = float("nan")
                            status = ConstraintStatus.UNKNOWN
                            expl = "G5 illumination result contains no samples."
                            if constraint.is_mandatory:
                                all_mandatory_pass = False
                                reasons_fail.append("Solar illumination empty (UNKNOWN)")
                        else:
                            # Match closest illumination sample by timestamp
                            sample = min(
                                illumination_result.samples,
                                key=lambda s: (
                                    abs(
                                        datetime.fromisoformat(
                                            s.epoch_utc.replace("Z", "+00:00")
                                        ).timestamp()
                                        - datetime.fromisoformat(
                                            utc_str.replace("Z", "+00:00")
                                        ).timestamp()
                                    )
                                    if s0_dt is not None
                                    else 0
                                ),
                            )
                            if sample.status in (
                                SunVisibilityStatus.INVALID_OR_UNKNOWN,
                                SunVisibilityStatus.PARTIAL_COVERAGE,
                            ):
                                observed = float("nan")
                                status = ConstraintStatus.UNKNOWN
                                expl = f"Target site illumination state is {sample.status}."
                                if constraint.is_mandatory:
                                    all_mandatory_pass = False
                                    reasons_fail.append(f"Solar illumination {sample.status}")
                            elif not sample.is_illuminated:
                                observed = 0.0
                                status = ConstraintStatus.NOT_SATISFIED
                                expl = (
                                    f"Target site is in terrain shadow or below horizon "
                                    f"(solar elevation {sample.solar_elevation_deg:.2f}°)."
                                )
                                if constraint.is_mandatory:
                                    all_mandatory_pass = False
                                    reasons_fail.append("Target site in shadow")
                            else:
                                if unit == "hours":
                                    observed = (
                                        (
                                            illumination_result.longest_continuous_daylight.duration_seconds
                                            / 3600.0
                                        )
                                        if illumination_result.longest_continuous_daylight
                                        else (illumination_result.total_duration_seconds / 3600.0)
                                    )
                                elif unit == "fraction":
                                    observed = illumination_result.illumination_percentage / 100.0
                                else:
                                    observed = 1.0

                                if observed >= thresh:
                                    status = ConstraintStatus.SATISFIED
                                    expl = (
                                        f"Illumination met ({observed:.2f} {unit} >= "
                                        f"{thresh:.2f} {unit})."
                                    )
                                else:
                                    status = ConstraintStatus.NOT_SATISFIED
                                    expl = (
                                        f"Illumination {observed:.2f} {unit} below "
                                        f"threshold {thresh:.2f} {unit}."
                                    )
                                    if constraint.is_mandatory:
                                        all_mandatory_pass = False
                                        reasons_fail.append(
                                            f"Low illumination ({observed:.2f} < {thresh:.2f})"
                                        )

                step_details.append(
                    ConstraintEvaluationDetail(
                        constraint_id=constraint.constraint_id,
                        constraint_type=constraint.constraint_type,
                        status=status,
                        observed_value=observed,
                        threshold_value=thresh,
                        unit=unit,
                        is_mandatory=constraint.is_mandatory,
                        explanation=expl,
                    )
                )

            # Fallback if no constraints specified
            if not config.constraints:
                t_clear = t_state == VisibilityState.CLEAR
                c_clear = c_state == VisibilityState.CLEAR
                all_mandatory_pass = t_clear and c_clear
                if not t_clear:
                    reasons_fail.append(
                        "Target obstructed"
                        if t_state == VisibilityState.OBSTRUCTED
                        else "Target site visibility indeterminate (UNKNOWN)"
                    )
                if not c_clear:
                    reasons_fail.append(
                        "Communication link occulted"
                        if c_state == VisibilityState.OBSTRUCTED
                        else "Communication link visibility indeterminate (UNKNOWN)"
                    )

            time_steps.append((sample_et, utc_str, all_mandatory_pass, step_details, reasons_fail))

            if sample_et >= end_et - 1e-6:
                break
            cur_et += step_sec

        if not time_steps:
            return OperationalWindowsResult(
                mission_id=config.mission_id,
                candidate_windows=(),
                rejected_intervals=(),
                total_compliant_duration_hours=0.0,
                analysis_interval_hours=0.0,
            )

        # Synthesize contiguous windows
        candidate_windows: list[OperationalWindow] = []
        rejected_windows: list[OperationalWindow] = []

        if len(time_steps) == 1:
            only_et, only_utc, only_status, only_det, only_reasons = time_steps[0]
            if only_status:
                notes = (
                    f"Compliant operating window (single sample): "
                    f"All {len(only_det)} constraints satisfied."
                )
                candidate_windows.append(
                    OperationalWindow(
                        window_id="OP_WINDOW_01",
                        start_epoch_utc=only_utc,
                        end_epoch_utc=only_utc,
                        duration_hours=0.0,
                        is_fully_compliant=True,
                        evaluated_constraints=tuple(only_det),
                        trade_off_notes=notes,
                    )
                )
            else:
                is_indeterminate = (
                    all(
                        "UNKNOWN" in r or "indeterminate" in r.lower() or "unprovided" in r.lower()
                        for r in only_reasons
                    )
                    if only_reasons
                    else False
                )
                prefix = (
                    "INDETERMINATE_UNKNOWN: Window uncertified due to missing evidence"
                    if is_indeterminate
                    else "CONSTRAINT_VIOLATION: Non-compliant interval"
                )
                reasons_str = (
                    "; ".join(set(only_reasons)) if only_reasons else "Requirements not met"
                )
                rejected_windows.append(
                    OperationalWindow(
                        window_id="REJECT_INTERVAL_01",
                        start_epoch_utc=only_utc,
                        end_epoch_utc=only_utc,
                        duration_hours=0.0,
                        is_fully_compliant=False,
                        evaluated_constraints=tuple(only_det),
                        trade_off_notes=f"{prefix}: {reasons_str}.",
                    )
                )
            return OperationalWindowsResult(
                mission_id=config.mission_id,
                candidate_windows=tuple(candidate_windows),
                rejected_intervals=tuple(rejected_windows),
                total_compliant_duration_hours=0.0,
                analysis_interval_hours=0.0,
            )

        cur_status = time_steps[0][2]
        win_start_et = time_steps[0][0]
        win_start_utc = time_steps[0][1]
        win_details = time_steps[0][3]
        win_reasons = time_steps[0][4]

        window_counter = 1
        reject_counter = 1

        for i in range(1, len(time_steps)):
            step_et, step_utc, step_status, step_det, step_reasons = time_steps[i]
            if step_status != cur_status:
                dur_hrs = (step_et - win_start_et) / 3600.0
                if cur_status:
                    notes = (
                        f"Compliant operating window: All {len(win_details)} constraints "
                        "satisfied. Target and communication links clear."
                    )
                    candidate_windows.append(
                        OperationalWindow(
                            window_id=f"OP_WINDOW_{window_counter:02d}",
                            start_epoch_utc=win_start_utc,
                            end_epoch_utc=step_utc,
                            duration_hours=round(dur_hrs, 2),
                            is_fully_compliant=True,
                            evaluated_constraints=tuple(win_details),
                            trade_off_notes=notes,
                        )
                    )
                    window_counter += 1
                else:
                    is_indeterminate = (
                        all(
                            "UNKNOWN" in r
                            or "indeterminate" in r.lower()
                            or "unprovided" in r.lower()
                            for r in win_reasons
                        )
                        if win_reasons
                        else False
                    )
                    prefix = (
                        "INDETERMINATE_UNKNOWN: Window uncertified due to missing evidence"
                        if is_indeterminate
                        else "CONSTRAINT_VIOLATION: Non-compliant interval"
                    )
                    reasons_str = (
                        "; ".join(set(win_reasons)) if win_reasons else "Requirements not met"
                    )
                    rejected_windows.append(
                        OperationalWindow(
                            window_id=f"REJECT_INTERVAL_{reject_counter:02d}",
                            start_epoch_utc=win_start_utc,
                            end_epoch_utc=step_utc,
                            duration_hours=round(dur_hrs, 2),
                            is_fully_compliant=False,
                            evaluated_constraints=tuple(win_details),
                            trade_off_notes=f"{prefix}: {reasons_str}.",
                        )
                    )
                    reject_counter += 1

                cur_status = step_status
                win_start_et = step_et
                win_start_utc = step_utc
                win_details = step_det
                win_reasons = step_reasons

        # Append final window
        final_et, final_utc, _, _, _ = time_steps[-1]
        final_dur_hrs = (final_et - win_start_et) / 3600.0
        if cur_status:
            notes = (
                f"Compliant operating window: All {len(win_details)} constraints satisfied. "
                f"Target and communication links clear."
            )
            candidate_windows.append(
                OperationalWindow(
                    window_id=f"OP_WINDOW_{window_counter:02d}",
                    start_epoch_utc=win_start_utc,
                    end_epoch_utc=final_utc,
                    duration_hours=round(final_dur_hrs, 2),
                    is_fully_compliant=True,
                    evaluated_constraints=tuple(win_details),
                    trade_off_notes=notes,
                )
            )
        else:
            is_indeterminate = (
                all(
                    "UNKNOWN" in r or "indeterminate" in r.lower() or "unprovided" in r.lower()
                    for r in win_reasons
                )
                if win_reasons
                else False
            )
            prefix = (
                "INDETERMINATE_UNKNOWN: Window uncertified due to missing evidence"
                if is_indeterminate
                else "CONSTRAINT_VIOLATION: Non-compliant interval"
            )
            reasons_str = "; ".join(set(win_reasons)) if win_reasons else "Requirements not met"
            rejected_windows.append(
                OperationalWindow(
                    window_id=f"REJECT_INTERVAL_{reject_counter:02d}",
                    start_epoch_utc=win_start_utc,
                    end_epoch_utc=final_utc,
                    duration_hours=round(final_dur_hrs, 2),
                    is_fully_compliant=False,
                    evaluated_constraints=tuple(win_details),
                    trade_off_notes=f"{prefix}: {reasons_str}.",
                )
            )

        total_compliant_hrs = sum(w.duration_hours for w in candidate_windows)
        total_analysis_hrs = (end_et - start_et) / 3600.0

        return OperationalWindowsResult(
            mission_id=config.mission_id,
            candidate_windows=tuple(candidate_windows),
            rejected_intervals=tuple(rejected_windows),
            total_compliant_duration_hours=round(total_compliant_hrs, 2),
            analysis_interval_hours=round(total_analysis_hrs, 2),
        )
