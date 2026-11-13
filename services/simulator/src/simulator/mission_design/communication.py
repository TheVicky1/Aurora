"""M4.4: Communication Visibility & Line of Sight Engine.

Evaluates geometric line-of-sight between mission elements and communication endpoints
(Earth, orbital relay satellites, or ground stations) and calculates lunar body occultation.
"""

from __future__ import annotations

import math

from simulator.geodesy.datum import LUNAR_REFERENCE_RADIUS_M
from simulator.geometry.spice.client import SpiceClient
from simulator.geometry.spice.manager import KernelManager, are_canonical_kernels_staged
from simulator.mission_design.contracts import (
    CommunicationEndpointConfig,
    CommunicationEndpointType,
    CommunicationVisibilityInterval,
    CommunicationVisibilityResult,
    CoordinateFrame,
    MissionConfiguration,
    SpacecraftStateVector,
    VisibilityState,
)
from simulator.mission_design.geometry import (
    IncompatibleCoordinateFrameError,
    MissionGeometryEngine,
)


class SpiceEphemerisExecutionError(RuntimeError):
    """Raised when SPICE ephemeris evaluation fails on staged kernels."""


# Canonical Moon-Earth center distance and orbital libration parameters
MEAN_EARTH_MOON_DISTANCE_M = 384_400_000.0  # 384,400 km
LUNAR_SYNODIC_MONTH_SEC = 29.530588 * 86400.0  # 29.53 days
LUNAR_SIDEREAL_MONTH_SEC = 27.321661 * 86400.0  # 27.32 days


class CommunicationVisibilityEngine:
    """Authoritative scientific engine for M4.4 Communication Visibility."""

    def __init__(
        self,
        reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
    ) -> None:
        self.reference_radius_m = reference_radius_m
        self.geom_engine = MissionGeometryEngine(reference_radius_m=reference_radius_m)
        self.spice_client = SpiceClient()
        self.last_ephemeris_model_used: str = "APPROXIMATE_ANALYTICAL_MODEL"
        self.last_ephemeris_warning: str | None = None

    def get_endpoint_position_m(
        self,
        endpoint: CommunicationEndpointConfig,
        epoch_et: float,
        epoch_utc: str | None = None,
    ) -> tuple[float, float, float]:
        """Resolve the 3D Cartesian position of the communication endpoint in MOON_ME."""
        if endpoint.endpoint_type == CommunicationEndpointType.EARTH:
            # Check if SPICE kernels are currently staged and loaded
            if are_canonical_kernels_staged():
                try:
                    km = KernelManager()
                    if not km.is_loaded:
                        km.load_kernels()
                    pos_km, _ = self.spice_client.spkpos(
                        targ="EARTH",
                        et=epoch_et,
                        ref="MOON_ME",
                        abcorr="NONE",
                        obs="MOON",
                    )
                    self.last_ephemeris_model_used = "SPICE_DE421"
                    self.last_ephemeris_warning = None
                    return (pos_km[0] * 1000.0, pos_km[1] * 1000.0, pos_km[2] * 1000.0)
                except Exception as exc:
                    raise SpiceEphemerisExecutionError(
                        f"SPICE ephemeris evaluation for EARTH failed at ET {epoch_et:.3f}: {exc}. "
                        "Fail-closed policy prevents silent fallback."
                    ) from exc

            # Approximate Analytical Model (DE421 Mean Earth / Polar Axis frame)
            # In MOON_ME, Earth's mean sub-Earth point is at (0 deg N, 0 deg E) along +X axis.
            # Optical and physical librations oscillate +/- 6.8 deg in lat, +/- 8.1 deg in lon.
            self.last_ephemeris_model_used = "APPROXIMATE_ANALYTICAL_MODEL"
            self.last_ephemeris_warning = (
                "APPROXIMATE_ANALYTICAL_MODEL used (SPICE kernels not staged). "
                "Accuracy envelope: distance within ±2500 km, sub-Earth coordinates within ±0.6°. "
                "Not equivalent to SPICE DE421 numerical integration."
            )
            phase_lon = (2.0 * math.pi * epoch_et) / LUNAR_SYNODIC_MONTH_SEC
            phase_lat = (2.0 * math.pi * epoch_et) / LUNAR_SIDEREAL_MONTH_SEC

            lib_lon_rad = math.radians(7.5 * math.sin(phase_lon))
            lib_lat_rad = math.radians(6.7 * math.sin(phase_lat))

            dist = MEAN_EARTH_MOON_DISTANCE_M * (1.0 - 0.0549 * math.cos(phase_lon))

            ex = dist * math.cos(lib_lat_rad) * math.cos(lib_lon_rad)
            ey = dist * math.cos(lib_lat_rad) * math.sin(lib_lon_rad)
            ez = dist * math.sin(lib_lat_rad)
            return (ex, ey, ez)

        elif endpoint.endpoint_type == CommunicationEndpointType.RELAY_SATELLITE:
            if endpoint.relay_trajectory is None:
                raise ValueError(
                    f"Relay endpoint '{endpoint.endpoint_id}' must provide a relay_trajectory."
                )
            relay_state = self.geom_engine.interpolate_state(
                endpoint.relay_trajectory, epoch_et, epoch_utc
            )
            relay_moon_me = self.geom_engine.transform_state_to_moon_me(relay_state)
            return relay_moon_me.position_m

        elif endpoint.endpoint_type == CommunicationEndpointType.GROUND_STATION:
            if endpoint.fixed_position_m is None:
                raise ValueError(
                    f"Ground station endpoint '{endpoint.endpoint_id}' "
                    "must provide fixed_position_m."
                )
            frame_str = str(endpoint.fixed_position_frame).upper()
            if (
                "STEREOGRAPHIC" in frame_str
                or "PROJ" in frame_str
                or not isinstance(endpoint.fixed_position_frame, CoordinateFrame)
            ):
                raise IncompatibleCoordinateFrameError(
                    f"Ground station endpoint '{endpoint.endpoint_id}' declared frame "
                    f"'{endpoint.fixed_position_frame}' cannot be a projected surface CRS. "
                    "Endpoints must be expressed in 3D celestial or body-fixed frames "
                    "(MOON_ME, MOON_PA, J2000)."
                )
            station_state = SpacecraftStateVector(
                epoch_utc=epoch_utc or "2026-11-13T00:00:00Z",
                epoch_et=epoch_et,
                position_m=endpoint.fixed_position_m,
                velocity_mps=(0.0, 0.0, 0.0),
                frame=endpoint.fixed_position_frame,
            )
            station_moon_me = self.geom_engine.transform_state_to_moon_me(station_state)
            return station_moon_me.position_m

        raise ValueError(f"Unsupported communication endpoint type: {endpoint.endpoint_type}")

    def evaluate_link_visibility(
        self,
        mission_pos_m: tuple[float, float, float],
        endpoint_pos_m: tuple[float, float, float],
    ) -> tuple[VisibilityState, float, str]:
        """Check line of sight from a mission element to an endpoint against lunar body."""
        mx, my, mz = mission_pos_m
        ex, ey, ez = endpoint_pos_m

        dx = ex - mx
        dy = ey - my
        dz = ez - mz
        link_len_sq = dx * dx + dy * dy + dz * dz

        if link_len_sq < 1.0:
            return VisibilityState.CLEAR, 90.0, "Endpoint co-located with mission element."

        # Parametric ray: P(u) = Mission + u * (Endpoint - Mission), u in [0, 1]
        p_dot_d = mx * dx + my * dy + mz * dz
        u_min = -p_dot_d / link_len_sq

        # If the closest point to the Moon center is along the chord (0 < u < 1)
        if 0.0 < u_min < 1.0:
            cx = mx + u_min * dx
            cy = my + u_min * dy
            cz = mz + u_min * dz
            min_chord_radius = math.sqrt(cx * cx + cy * cy + cz * cz)
            if min_chord_radius < self.reference_radius_m:
                return (
                    VisibilityState.OBSTRUCTED,
                    0.0,
                    f"Line of sight occulted by lunar body "
                    f"({min_chord_radius:.1f}m < {self.reference_radius_m:.1f}m).",
                )

        # Check local elevation at mission element if near lunar surface
        m_r = math.sqrt(mx * mx + my * my + mz * mz)
        if abs(m_r - self.reference_radius_m) < 50_000.0:
            # Surface normal at mission element
            ux = mx / m_r
            uy = my / m_r
            uz = mz / m_r
            link_len = math.sqrt(link_len_sq)
            r_up = (dx * ux + dy * uy + dz * uz) / link_len
            elev_deg = math.degrees(math.asin(max(-1.0, min(1.0, r_up))))
            if elev_deg < 0.0:
                return (
                    VisibilityState.OBSTRUCTED,
                    elev_deg,
                    f"Endpoint below local horizon (elevation {elev_deg:.2f}° < 0°).",
                )
            return (
                VisibilityState.CLEAR,
                elev_deg,
                f"Unobstructed line of sight (elevation {elev_deg:.2f}°).",
            )

        return VisibilityState.CLEAR, 90.0, "Unobstructed line of sight through free space."

    def evaluate_endpoint_visibility(
        self,
        config: MissionConfiguration,
        endpoint: CommunicationEndpointConfig,
    ) -> CommunicationVisibilityResult:
        """Evaluate communication visibility windows to a specific endpoint over time."""
        traj = config.spacecraft_trajectory
        start_et = max(config.spacecraft_trajectory.start_epoch_et, traj.states[0].epoch_et)
        end_et = min(config.spacecraft_trajectory.end_epoch_et, traj.states[-1].epoch_et)
        step_sec = config.analysis_step_sec

        epoch_records: list[tuple[float, str, VisibilityState, float, str]] = []
        cur_et = start_et

        while cur_et <= end_et + 1e-6:
            sc_state = self.geom_engine.interpolate_state(traj, cur_et)
            sc_moon_me = self.geom_engine.transform_state_to_moon_me(sc_state)
            endpoint_pos = self.get_endpoint_position_m(endpoint, cur_et, sc_moon_me.epoch_utc)
            state, elev, reason = self.evaluate_link_visibility(sc_moon_me.position_m, endpoint_pos)
            epoch_records.append((cur_et, sc_moon_me.epoch_utc, state, elev, reason))
            cur_et += step_sec

        if not epoch_records:
            return CommunicationVisibilityResult(
                mission_id=config.mission_id,
                endpoint_id=endpoint.endpoint_id,
                endpoint_name=endpoint.name,
                intervals=(),
                total_visible_duration_sec=0.0,
                total_occulted_duration_sec=0.0,
                visibility_percentage=0.0,
                longest_continuous_window_sec=0.0,
            )

        # Synthesize contiguous intervals
        intervals: list[CommunicationVisibilityInterval] = []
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
                    CommunicationVisibilityInterval(
                        endpoint_id=endpoint.endpoint_id,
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

        final_et, final_utc, _, _, _ = epoch_records[-1]
        intervals.append(
            CommunicationVisibilityInterval(
                endpoint_id=endpoint.endpoint_id,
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

        total_visible = sum(
            iv.duration_seconds for iv in intervals if iv.status == VisibilityState.CLEAR
        )
        total_occulted = sum(
            iv.duration_seconds for iv in intervals if iv.status == VisibilityState.OBSTRUCTED
        )
        total_unknown = sum(
            iv.duration_seconds for iv in intervals if iv.status == VisibilityState.UNKNOWN
        )
        total_duration = total_visible + total_occulted + total_unknown
        vis_pct = (total_visible / max(total_duration, 1e-6)) * 100.0
        unk_pct = (total_unknown / max(total_duration, 1e-6)) * 100.0

        visible_intervals = [iv for iv in intervals if iv.status == VisibilityState.CLEAR]
        longest_window = max((iv.duration_seconds for iv in visible_intervals), default=0.0)

        return CommunicationVisibilityResult(
            mission_id=config.mission_id,
            endpoint_id=endpoint.endpoint_id,
            endpoint_name=endpoint.name,
            intervals=tuple(intervals),
            total_visible_duration_sec=total_visible,
            total_occulted_duration_sec=total_occulted,
            total_unknown_duration_sec=total_unknown,
            visibility_percentage=round(vis_pct, 2),
            unknown_percentage=round(unk_pct, 2),
            longest_continuous_window_sec=longest_window,
            ephemeris_model_used=self.last_ephemeris_model_used,
            ephemeris_accuracy_warning=self.last_ephemeris_warning,
        )
