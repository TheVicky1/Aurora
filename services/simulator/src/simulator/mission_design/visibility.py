"""M4.3: Spacecraft-to-Site Geometry & Visibility Engine.

Calculates geometric line-of-sight separation, local topocentric viewing angles,
ray-casting obstruction against lunar sphere curvature and local terrain elevation,
and temporal visibility intervals.
"""

from __future__ import annotations

import math

import numpy as np

from simulator.geodesy import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
    PolarStereographicParameters,
    forward_polar_stereographic,
)
from simulator.geodesy.datum import (
    LUNAR_REFERENCE_RADIUS_M,
)
from simulator.geometry.frames.transform import (
    cartesian_to_selenographic,
    selenographic_to_cartesian,
)
from simulator.mission_design.contracts import (
    MissionConfiguration,
    TargetVisibilityResult,
    VisibilityInterval,
    VisibilityState,
)
from simulator.mission_design.geometry import MissionGeometryEngine


class TargetVisibilityEngine:
    """Authoritative scientific engine for M4.3 Spacecraft-to-Site Line-of-Sight Visibility."""

    def __init__(
        self,
        reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
        crs_params: PolarStereographicParameters | None = None,
    ) -> None:
        self.reference_radius_m = reference_radius_m
        self.crs_params = crs_params or CANONICAL_SOUTH_POLE_STERE_SPEC
        self.geom_engine = MissionGeometryEngine(reference_radius_m=reference_radius_m)

    def evaluate_line_of_sight(
        self,
        target_lat_deg: float,
        target_lon_deg: float,
        target_elevation_m: float,
        spacecraft_pos_m: tuple[float, float, float],
        elevation_grid: np.ndarray | None = None,
        grid_resolution_m: float = 20.0,
        grid_origin_x_m: float = 0.0,
        grid_origin_y_m: float = 0.0,
    ) -> tuple[VisibilityState, float, str]:
        """Evaluate geometric line of sight from target site to spacecraft at a single instant.

        Returns (visibility_state, elevation_angle_deg, reason).
        """
        # 1. Target Cartesian in MOON_ME
        tx, ty, tz = selenographic_to_cartesian(
            target_lat_deg, target_lon_deg, target_elevation_m, radius_m=self.reference_radius_m
        )

        sc_x, sc_y, sc_z = spacecraft_pos_m

        # Relative vector from target to spacecraft
        rx = sc_x - tx
        ry = sc_y - ty
        rz = sc_z - tz
        dist = math.sqrt(rx * rx + ry * ry + rz * rz)

        if dist < 1.0:
            return VisibilityState.CLEAR, 90.0, "Spacecraft located directly at target site."

        # Local topocentric normal at target
        lat_rad = math.radians(target_lat_deg)
        lon_rad = math.radians(target_lon_deg)
        ux = math.cos(lat_rad) * math.cos(lon_rad)
        uy = math.cos(lat_rad) * math.sin(lon_rad)
        uz = math.sin(lat_rad)

        r_up = rx * ux + ry * uy + rz * uz
        elev_deg = math.degrees(math.asin(max(-1.0, min(1.0, r_up / dist))))

        # 2. Geometric horizon check: if elevation <= 0.0 deg, it is below local horizontal plane
        if elev_deg <= 0.0:
            return (
                VisibilityState.OBSTRUCTED,
                elev_deg,
                f"Spacecraft below local geometric horizon (elevation {elev_deg:.2f}° <= 0°).",
            )

        # 3. Ray-sphere clearance check along line connecting target to spacecraft
        # Ray: P(s) = Target + s * (SC - Target), s in [0, 1]
        v_dot_v = dist * dist
        p_dot_v = tx * rx + ty * ry + tz * rz
        s_min = -p_dot_v / v_dot_v

        # Check if the closest point to Moon center falls along the intermediate chord
        if 0.0 < s_min < 1.0:
            cx = tx + s_min * rx
            cy = ty + s_min * ry
            cz = tz + s_min * rz
            min_chord_radius = math.sqrt(cx * cx + cy * cy + cz * cz)
            if min_chord_radius < self.reference_radius_m:
                return (
                    VisibilityState.OBSTRUCTED,
                    elev_deg,
                    f"Line of sight intersects lunar curvature "
                    f"({min_chord_radius:.1f}m < {self.reference_radius_m:.1f}m).",
                )

        # 4. Geometrically consistent terrain elevation grid clearance check
        MAX_PLAUSIBLE_LUNAR_TOPOGRAPHY_M = 6_500.0

        if elevation_grid is not None:
            # Derive adaptive sampling density from ground distance and terrain resolution
            r_target_norm = math.sqrt(tx * tx + ty * ty + tz * tz)
            r_sc_norm = math.sqrt(sc_x * sc_x + sc_y * sc_y + sc_z * sc_z)
            cos_ang = (tx * sc_x + ty * sc_y + tz * sc_z) / max(r_target_norm * r_sc_norm, 1e-9)
            central_angle_rad = math.acos(max(-1.0, min(1.0, cos_ang)))
            ground_dist_m = self.reference_radius_m * central_angle_rad

            num_steps = max(50, min(500, int(ground_dist_m / max(grid_resolution_m, 20.0))))
            grid_h, grid_w = elevation_grid.shape
            has_indeterminate_nodata = False

            for step in range(1, num_steps):
                s = step / float(num_steps)
                # Exact 3D point along ray
                curr_x = tx + s * rx
                curr_y = ty + s * ry
                curr_z = tz + s * rz
                curr_radius = math.sqrt(curr_x * curr_x + curr_y * curr_y + curr_z * curr_z)
                ray_alt_m = curr_radius - self.reference_radius_m

                if ray_alt_m <= 0.0:
                    return (
                        VisibilityState.OBSTRUCTED,
                        elev_deg,
                        f"Ray chord dips below lunar datum (altitude {ray_alt_m:.1f}m <= 0m).",
                    )

                # Convert 3D point to Selenographic and Polar Stereographic
                lat_k, lon_k, _ = cartesian_to_selenographic(
                    curr_x, curr_y, curr_z, radius_m=self.reference_radius_m
                )
                curr_x_proj, curr_y_proj = forward_polar_stereographic(
                    lat_k, lon_k, self.crs_params
                )

                col = int(round((curr_x_proj - grid_origin_x_m) / grid_resolution_m))
                row = int(round((curr_y_proj - grid_origin_y_m) / grid_resolution_m))

                if 0 <= row < grid_h and 0 <= col < grid_w:
                    terrain_elev = float(elevation_grid[row, col])
                    if math.isfinite(terrain_elev) and terrain_elev != -9999.0:
                        if terrain_elev > ray_alt_m + 0.5:
                            return (
                                VisibilityState.OBSTRUCTED,
                                elev_deg,
                                f"Terrain relief obstruction at step {step}/{num_steps} "
                                f"({s * dist / 1000.0:.2f}km from target): terrain elevation "
                                f"{terrain_elev:.1f}m exceeds ray altitude {ray_alt_m:.1f}m.",
                            )
                    else:
                        if ray_alt_m <= MAX_PLAUSIBLE_LUNAR_TOPOGRAPHY_M:
                            has_indeterminate_nodata = True
                else:
                    if ray_alt_m <= MAX_PLAUSIBLE_LUNAR_TOPOGRAPHY_M:
                        has_indeterminate_nodata = True

            if has_indeterminate_nodata:
                return (
                    VisibilityState.UNKNOWN,
                    elev_deg,
                    "Ray path passes through incomplete/NoData terrain coverage where "
                    "topography could obstruct line of sight.",
                )
        else:
            # Empirical DEM unprovided: grazing rays (< 10.0 deg) cannot verify terrain clearance
            if elev_deg < 10.0:
                return (
                    VisibilityState.UNKNOWN,
                    elev_deg,
                    f"Terrain elevation raster unprovided; local terrain clearance at grazing "
                    f"elevation ({elev_deg:.1f}° < 10.0°) cannot be certified without DEM.",
                )

        return (
            VisibilityState.CLEAR,
            elev_deg,
            "Unobstructed line of sight above local horizon and terrain.",
        )

    def evaluate_target_visibility(
        self,
        config: MissionConfiguration,
        elevation_grid: np.ndarray | None = None,
        grid_resolution_m: float = 20.0,
        grid_origin_x_m: float = 0.0,
        grid_origin_y_m: float = 0.0,
    ) -> TargetVisibilityResult:
        """Evaluate continuous visibility intervals across the entire analysis timeline."""
        traj = config.spacecraft_trajectory
        start_et = max(config.spacecraft_trajectory.start_epoch_et, traj.states[0].epoch_et)
        end_et = min(config.spacecraft_trajectory.end_epoch_et, traj.states[-1].epoch_et)
        step_sec = config.analysis_step_sec

        # Collect epoch assessments
        epoch_records: list[tuple[float, str, VisibilityState, float, str]] = []
        cur_et = start_et

        while cur_et <= end_et + 1e-6:
            sc_state = self.geom_engine.interpolate_state(traj, cur_et)
            state, elev, reason = self.evaluate_line_of_sight(
                config.target_latitude_deg,
                config.target_longitude_deg,
                config.target_elevation_m,
                sc_state.position_m,
                elevation_grid=elevation_grid,
                grid_resolution_m=grid_resolution_m,
                grid_origin_x_m=grid_origin_x_m,
                grid_origin_y_m=grid_origin_y_m,
            )
            epoch_records.append((cur_et, sc_state.epoch_utc, state, elev, reason))
            cur_et += step_sec

        if not epoch_records:
            return TargetVisibilityResult(
                mission_id=config.mission_id,
                target_candidate_id=config.target_candidate_id,
                intervals=(),
                total_clear_duration_sec=0.0,
                total_obstructed_duration_sec=0.0,
                total_unknown_duration_sec=0.0,
                fraction_clear=0.0,
            )

        # Synthesize contiguous intervals
        intervals: list[VisibilityInterval] = []
        cur_state = epoch_records[0][2]
        int_start_et = epoch_records[0][0]
        int_start_utc = epoch_records[0][1]
        int_elevations = [epoch_records[0][3]]
        int_reason = epoch_records[0][4]

        for i in range(1, len(epoch_records)):
            rec_et, rec_utc, rec_state, rec_elev, rec_reason = epoch_records[i]
            if rec_state == cur_state:
                int_elevations.append(rec_elev)
            else:
                dur = rec_et - int_start_et
                intervals.append(
                    VisibilityInterval(
                        status=cur_state,
                        start_epoch_utc=int_start_utc,
                        end_epoch_utc=rec_utc,
                        duration_seconds=dur,
                        start_epoch_et=int_start_et,
                        end_epoch_et=rec_et,
                        min_elevation_deg=min(int_elevations),
                        max_elevation_deg=max(int_elevations),
                        reason=int_reason,
                    )
                )
                cur_state = rec_state
                int_start_et = rec_et
                int_start_utc = rec_utc
                int_elevations = [rec_elev]
                int_reason = rec_reason

        # Append final interval
        final_et, final_utc, _, _, _ = epoch_records[-1]
        intervals.append(
            VisibilityInterval(
                status=cur_state,
                start_epoch_utc=int_start_utc,
                end_epoch_utc=final_utc,
                duration_seconds=final_et - int_start_et,
                start_epoch_et=int_start_et,
                end_epoch_et=final_et,
                min_elevation_deg=min(int_elevations),
                max_elevation_deg=max(int_elevations),
                reason=int_reason,
            )
        )

        total_clear = sum(
            iv.duration_seconds for iv in intervals if iv.status == VisibilityState.CLEAR
        )
        total_obstr = sum(
            iv.duration_seconds for iv in intervals if iv.status == VisibilityState.OBSTRUCTED
        )
        total_unkn = sum(
            iv.duration_seconds for iv in intervals if iv.status == VisibilityState.UNKNOWN
        )
        total_dur = total_clear + total_obstr + total_unkn
        fraction_clear = total_clear / max(total_dur, 1e-6)

        return TargetVisibilityResult(
            mission_id=config.mission_id,
            target_candidate_id=config.target_candidate_id,
            intervals=tuple(intervals),
            total_clear_duration_sec=total_clear,
            total_obstructed_duration_sec=total_obstr,
            total_unknown_duration_sec=total_unkn,
            fraction_clear=fraction_clear,
        )
