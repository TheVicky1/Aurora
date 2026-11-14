"""M4.1: Mission Geometry & Reference Configuration Engine.

Handles spacecraft trajectory validation, temporal interpolation,
selenographic-to-Cartesian frame transformation, relative vector calculations,
and topocentric East-North-Up (ENU) viewing geometry.
"""

from __future__ import annotations

import math

from simulator.geodesy.datum import LUNAR_REFERENCE_RADIUS_M
from simulator.geometry.frames.transform import selenographic_to_cartesian
from simulator.mission_design import time as mission_time
from simulator.mission_design.contracts import (
    CoordinateFrame,
    MissionConfiguration,
    MissionGeometryResult,
    RelativeGeometrySample,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    TimeSystem,
)


class TrajectoryCoverageError(ValueError):
    """Raised when an epoch query falls outside the trajectory temporal bounds."""


class IncompatibleCoordinateFrameError(ValueError):
    """Raised when trajectory state frame cannot be reconciled with common physical frame."""


class MissionGeometryEngine:
    """Authoritative scientific engine for M4.1 Mission Geometry calculations."""

    def __init__(self, reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M) -> None:
        self.reference_radius_m = reference_radius_m

    def interpolate_state(
        self,
        trajectory: SpacecraftTrajectory,
        epoch_et: float,
        epoch_utc: str | None = None,
    ) -> SpacecraftStateVector:
        """Interpolate spacecraft position and velocity at the specified Ephemeris Time.

        Raises TrajectoryCoverageError if epoch_et is outside [start_epoch_et, end_epoch_et].
        """
        if epoch_et < trajectory.start_epoch_et - 1e-6 or epoch_et > trajectory.end_epoch_et + 1e-6:
            raise TrajectoryCoverageError(
                f"Requested ET {epoch_et:.3f} is outside trajectory bounds "
                f"[{trajectory.start_epoch_et:.3f}, {trajectory.end_epoch_et:.3f}]."
            )

        converter = mission_time.verified_converter(trajectory)
        if epoch_utc is not None and abs(converter.utc_to_et(epoch_utc) - epoch_et) > 1e-3:
            raise mission_time.MissionTimeUnavailable("Requested UTC and ET do not match")
        states = trajectory.states
        if len(states) == 1 or abs(epoch_et - states[0].epoch_et) < 1e-9:
            return states[0]
        if abs(epoch_et - states[-1].epoch_et) < 1e-9:
            return states[-1]

        # Locate interval [s_i, s_{i+1}]
        idx = 0
        for i in range(len(states) - 1):
            if states[i].epoch_et <= epoch_et <= states[i + 1].epoch_et:
                idx = i
                break

        s0 = states[idx]
        s1 = states[idx + 1]
        dt = s1.epoch_et - s0.epoch_et
        if dt <= 1e-9:
            return s0

        # Linear interpolation factor
        fraction = (epoch_et - s0.epoch_et) / dt

        pos = (
            s0.position_m[0] + fraction * (s1.position_m[0] - s0.position_m[0]),
            s0.position_m[1] + fraction * (s1.position_m[1] - s0.position_m[1]),
            s0.position_m[2] + fraction * (s1.position_m[2] - s0.position_m[2]),
        )
        vel = (
            s0.velocity_mps[0] + fraction * (s1.velocity_mps[0] - s0.velocity_mps[0]),
            s0.velocity_mps[1] + fraction * (s1.velocity_mps[1] - s0.velocity_mps[1]),
            s0.velocity_mps[2] + fraction * (s1.velocity_mps[2] - s0.velocity_mps[2]),
        )

        try:
            resolved_utc = converter.et_to_utc(epoch_et, precision=6)
        except Exception as exc:
            raise mission_time.MissionTimeUnavailable("Verified ET/UTC conversion failed") from exc

        return SpacecraftStateVector(
            epoch_utc=resolved_utc,
            epoch_et=epoch_et,
            position_m=pos,
            velocity_mps=vel,
            frame=trajectory.frame,
        )

    def transform_state_to_moon_me(self, state: SpacecraftStateVector) -> SpacecraftStateVector:
        """Transform spacecraft state vector into canonical physical frame MOON_ME.

        Rejects projected surface CRS (such as Polar Stereographic) and transforms
        MOON_PA / J2000 using SPICE frame rotations when kernels are staged.
        Raises IncompatibleCoordinateFrameError fail-closed if conversion is unsupported.
        """
        frame_str = str(state.frame)
        if "STEREOGRAPHIC" in frame_str.upper() or "PROJ" in frame_str.upper():
            raise IncompatibleCoordinateFrameError(
                f"Projected surface coordinate system '{state.frame}' cannot be used as a "
                f"3D Cartesian trajectory reference frame. Trajectories must be specified in "
                f"3D frames (MOON_ME, MOON_PA, or J2000)."
            )

        if state.frame == CoordinateFrame.MOON_ME:
            return state

        if state.frame in (CoordinateFrame.MOON_PA, CoordinateFrame.J2000):
            from simulator.geometry.spice.manager import (
                KernelManager,
                are_canonical_kernels_staged,
            )

            if not are_canonical_kernels_staged():
                raise IncompatibleCoordinateFrameError(
                    f"Cannot transform trajectory state from '{state.frame}' to 'MOON_ME' "
                    f"without active SPICE frame kernels staged."
                )
            try:
                km = KernelManager()
                if not km.is_loaded:
                    km.load_kernels()

                from simulator.geometry.frames.transform import transform_position_vector

                pos_me = transform_position_vector(
                    state.position_m,
                    from_frame=str(state.frame),
                    to_frame="MOON_ME",
                    et=state.epoch_et,
                )
                vel_me = transform_position_vector(
                    state.velocity_mps,
                    from_frame=str(state.frame),
                    to_frame="MOON_ME",
                    et=state.epoch_et,
                )
                return SpacecraftStateVector(
                    epoch_utc=state.epoch_utc,
                    epoch_et=state.epoch_et,
                    position_m=pos_me,
                    velocity_mps=vel_me,
                    frame=CoordinateFrame.MOON_ME,
                )
            except Exception as exc:
                raise IncompatibleCoordinateFrameError(
                    f"SPICE rotation from '{state.frame}' to 'MOON_ME' failed: {exc}"
                ) from exc

        raise IncompatibleCoordinateFrameError(
            f"Unsupported reference frame '{state.frame}' for relative geometry calculations."
        )

    def calculate_relative_geometry(
        self,
        spacecraft_state: SpacecraftStateVector,
        target_lat_deg: float,
        target_lon_deg: float,
        target_elevation_m: float = 0.0,
    ) -> RelativeGeometrySample:
        """Compute relative geometric relationship from target site to spacecraft in MOON_ME."""
        # 1. Transform spacecraft state into common physical frame MOON_ME
        sc_me = self.transform_state_to_moon_me(spacecraft_state)

        # 2. Target Cartesian in MOON_ME
        target_x, target_y, target_z = selenographic_to_cartesian(
            target_lat_deg,
            target_lon_deg,
            target_elevation_m,
            radius_m=self.reference_radius_m,
        )

        sc_x, sc_y, sc_z = sc_me.position_m
        vx, vy, vz = sc_me.velocity_mps

        # Relative vector from target site to spacecraft
        rx = sc_x - target_x
        ry = sc_y - target_y
        rz = sc_z - target_z
        dist = math.sqrt(rx * rx + ry * ry + rz * rz)

        # Range rate
        range_rate = (rx * vx + ry * vy + rz * vz) / max(dist, 1e-9)

        # Local topocentric ENU frame basis at target site
        lat_rad = math.radians(target_lat_deg)
        lon_rad = math.radians(target_lon_deg)

        # Up (local vertical)
        ux = math.cos(lat_rad) * math.cos(lon_rad)
        uy = math.cos(lat_rad) * math.sin(lon_rad)
        uz = math.sin(lat_rad)

        # East
        ex = -math.sin(lon_rad)
        ey = math.cos(lon_rad)
        ez = 0.0

        # North
        nx = -math.sin(lat_rad) * math.cos(lon_rad)
        ny = -math.sin(lat_rad) * math.sin(lon_rad)
        nz = math.cos(lat_rad)

        r_up = rx * ux + ry * uy + rz * uz
        r_east = rx * ex + ry * ey + rz * ez
        r_north = rx * nx + ry * ny + rz * nz

        # Elevation angle: -90 to +90 degrees
        elevation_deg = math.degrees(math.asin(max(-1.0, min(1.0, r_up / max(dist, 1e-9)))))

        # Azimuth angle: clockwise from North in [0, 360)
        azimuth_deg = math.degrees(math.atan2(r_east, r_north)) % 360.0

        # Spacecraft altitude above lunar reference sphere
        sc_radius = math.sqrt(sc_x * sc_x + sc_y * sc_y + sc_z * sc_z)
        altitude_m = sc_radius - self.reference_radius_m

        return RelativeGeometrySample(
            epoch_utc=sc_me.epoch_utc,
            epoch_et=sc_me.epoch_et,
            spacecraft_position_m=sc_me.position_m,
            spacecraft_velocity_mps=sc_me.velocity_mps,
            distance_to_target_m=dist,
            range_rate_mps=range_rate,
            relative_position_vector_m=(rx, ry, rz),
            elevation_angle_deg=elevation_deg,
            azimuth_deg=azimuth_deg,
            altitude_above_reference_sphere_m=altitude_m,
        )

    def evaluate_mission_geometry(
        self,
        config: MissionConfiguration,
    ) -> MissionGeometryResult:
        """Sample and evaluate spacecraft-to-site geometry across analysis interval."""
        traj = config.spacecraft_trajectory

        # Determine time bounds from trajectory and config
        epochs = mission_time.analysis_epochs(config)
        samples: list[RelativeGeometrySample] = []

        for cur_et in epochs:
            state = self.interpolate_state(traj, cur_et)
            sample = self.calculate_relative_geometry(
                state,
                config.target_latitude_deg,
                config.target_longitude_deg,
                config.target_elevation_m,
            )
            samples.append(sample)

        if not samples:
            state0 = traj.states[0]
            samples.append(
                self.calculate_relative_geometry(
                    state0,
                    config.target_latitude_deg,
                    config.target_longitude_deg,
                    config.target_elevation_m,
                )
            )

        distances = [s.distance_to_target_m for s in samples]
        min_dist = min(distances)
        max_dist = max(distances)

        closest_sample = min(samples, key=lambda s: s.distance_to_target_m)

        return MissionGeometryResult(
            mission_id=config.mission_id,
            reference_frame=CoordinateFrame.MOON_ME,
            time_system=TimeSystem.UTC,
            samples=tuple(samples),
            min_distance_m=min_dist,
            max_distance_m=max_dist,
            closest_approach_epoch_utc=closest_sample.epoch_utc,
            closest_approach_distance_m=closest_sample.distance_to_target_m,
        )
