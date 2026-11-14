"""M4.2: Landing Approach Corridor Analysis Engine.

Analyzes spacecraft ground track, corridor spatial buffering, terrain elevation,
slope gradient, micro-roughness, and empirical data coverage accounting.
Preserves NoData and unknown regions with explicit scientific provenance.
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
)
from simulator.mission_design import time as mission_time
from simulator.mission_design.contracts import (
    ApproachCorridorResult,
    CoordinateFrame,
    CorridorSegmentAnalysis,
    MissionConfiguration,
    SpacecraftTrajectory,
)
from simulator.mission_design.geometry import MissionGeometryEngine


class ApproachCorridorEngine:
    """Authoritative scientific engine for M4.2 Landing Approach Corridor Analysis."""

    def __init__(
        self,
        reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
        crs_params: PolarStereographicParameters | None = None,
    ) -> None:
        self.reference_radius_m = reference_radius_m
        self.crs_params = crs_params or CANONICAL_SOUTH_POLE_STERE_SPEC

    def sample_corridor_terrain(
        self,
        trajectory: SpacecraftTrajectory,
        target_lat_deg: float,
        target_lon_deg: float,
        target_elevation_m: float = 0.0,
        corridor_width_m: float = 1000.0,
        corridor_sampling_step_m: float = 100.0,
        elevation_grid: np.ndarray | None = None,
        grid_resolution_m: float = 20.0,
        grid_origin_x_m: float = 0.0,
        grid_origin_y_m: float = 0.0,
    ) -> ApproachCorridorResult:
        """Sample terrain, slope, and data coverage along the approach corridor."""
        states = trajectory.states
        if len(states) < 2:
            raise ValueError("Corridor analysis requires a trajectory with at least 2 states.")

        if not math.isfinite(corridor_width_m) or not math.isfinite(corridor_sampling_step_m):
            raise ValueError("Corridor width and sampling step must be finite.")
        if corridor_width_m <= 0 or corridor_sampling_step_m <= 0:
            raise ValueError("Corridor width and sampling step must be positive.")
        samples_per_segment = corridor_width_m / corridor_sampling_step_m
        if samples_per_segment > 4096:
            raise ValueError("Corridor exceeds the cross-track sampling budget.")
        sample_count = max(3, int(samples_per_segment))
        if sample_count * (len(states) - 1) > 1_000_000:
            raise ValueError("Corridor exceeds the total sampling budget.")
        cross_offsets = np.linspace(
            -corridor_width_m / 2.0, corridor_width_m / 2.0, num=sample_count
        )

        segments: list[CorridorSegmentAnalysis] = []
        total_valid_samples = 0
        total_samples = 0
        all_slopes: list[float] = []
        all_roughness: list[float] = []
        unknown_encountered = False

        cumulative_distance = 0.0

        for i in range(len(states) - 1):
            s0 = states[i]
            s1 = states[i + 1]

            # Ground-track selenographic coordinates
            lat0, lon0, elev0 = cartesian_to_selenographic(
                s0.position_m[0],
                s0.position_m[1],
                s0.position_m[2],
                radius_m=self.reference_radius_m,
            )
            lat1, lon1, elev1 = cartesian_to_selenographic(
                s1.position_m[0],
                s1.position_m[1],
                s1.position_m[2],
                radius_m=self.reference_radius_m,
            )

            x0_proj, y0_proj = forward_polar_stereographic(lat0, lon0, self.crs_params)
            x1_proj, y1_proj = forward_polar_stereographic(lat1, lon1, self.crs_params)

            seg_len = math.hypot(x1_proj - x0_proj, y1_proj - y0_proj)
            cumulative_distance += seg_len

            # Distance to target from midpoint
            mid_x = (x0_proj + x1_proj) / 2.0
            mid_y = (y0_proj + y1_proj) / 2.0
            target_x_proj, target_y_proj = forward_polar_stereographic(
                target_lat_deg, target_lon_deg, self.crs_params
            )
            dist_to_target = math.hypot(target_x_proj - mid_x, target_y_proj - mid_y)

            # Altitude AGL (relative to surface datum)
            mean_sc_r = (
                math.sqrt(sum(c * c for c in s0.position_m))
                + math.sqrt(sum(c * c for c in s1.position_m))
            ) / 2.0
            altitude_agl = max(0.0, mean_sc_r - self.reference_radius_m - target_elevation_m)

            # Sample cross-track transects for this segment
            # Direction vector of segment
            dx = x1_proj - x0_proj
            dy = y1_proj - y0_proj
            length = math.hypot(dx, dy)
            if length > 1e-6:
                ux = dx / length
                uy = dy / length
                # Normal vector (cross-track)
                nx = -uy
                ny = ux
            else:
                ux, uy = 1.0, 0.0
                nx, ny = 0.0, 1.0

            segment_elevations: list[float] = []
            segment_valid_count = 0
            segment_total_count = len(cross_offsets)

            for offset in cross_offsets:
                sample_x = mid_x + offset * nx
                sample_y = mid_y + offset * ny
                total_samples += 1

                if elevation_grid is not None:
                    # Raster cell lookup
                    col = int(round((sample_x - grid_origin_x_m) / grid_resolution_m))
                    row = int(round((sample_y - grid_origin_y_m) / grid_resolution_m))
                    grid_h, grid_w = elevation_grid.shape

                    if 0 <= row < grid_h and 0 <= col < grid_w:
                        val = float(elevation_grid[row, col])
                        if math.isfinite(val) and val != -9999.0:
                            segment_elevations.append(val)
                            segment_valid_count += 1
                            total_valid_samples += 1
                        else:
                            unknown_encountered = True
                    else:
                        unknown_encountered = True
                else:
                    # Empirical DEM unprovided: terrain is unknown (fail-closed)
                    unknown_encountered = True

            seg_coverage = segment_valid_count / max(segment_total_count, 1)

            if segment_elevations:
                mean_elev: float | None = float(np.mean(segment_elevations))
                elev_range = float(np.ptp(segment_elevations))
                roughness: float | None = float(np.std(segment_elevations))
                # Segment slope: along-track gradient + cross-track relief
                along_gradient = math.degrees(math.atan2(abs(elev1 - elev0), max(seg_len, 1e-3)))
                cross_gradient = math.degrees(math.atan2(elev_range, max(corridor_width_m, 1e-3)))
                seg_max_slope: float | None = max(along_gradient, cross_gradient)
                all_slopes.append(seg_max_slope)
                all_roughness.append(roughness)
            else:
                mean_elev = None
                roughness = None
                seg_max_slope = None

            findings: list[str] = []
            if elevation_grid is None:
                findings.append(
                    "MISSING_EMPIRICAL_DEM: Empirical terrain elevation raster unprovided; "
                    "corridor terrain unknown."
                )
            elif seg_coverage < 1.0:
                findings.append(f"Incomplete terrain coverage: {seg_coverage:.1%} valid cells")
            if seg_max_slope is not None and seg_max_slope > 15.0:
                findings.append(f"Steep terrain hazard: max slope {seg_max_slope:.1f}°")
            if roughness is not None and roughness > 5.0:
                findings.append(f"High local relief: RMS roughness {roughness:.2f}m")
            if not findings:
                findings.append("Nominal approach terrain conditions")

            segment_analysis = CorridorSegmentAnalysis(
                segment_index=i,
                start_lat_deg=lat0,
                start_lon_deg=lon0,
                end_lat_deg=lat1,
                end_lon_deg=lon1,
                distance_along_path_m=cumulative_distance,
                distance_to_target_m=dist_to_target,
                altitude_agl_m=altitude_agl,
                mean_elevation_m=mean_elev,
                max_slope_deg=seg_max_slope,
                rms_roughness_m=roughness,
                valid_data_fraction=seg_coverage,
                has_unknown_terrain=seg_coverage < 1.0,
                findings=tuple(findings),
            )
            segments.append(segment_analysis)

        overall_coverage = (
            total_valid_samples / max(total_samples, 1) if elevation_grid is not None else 0.0
        )
        mean_slope = float(np.mean(all_slopes)) if all_slopes else None
        max_slope = float(np.max(all_slopes)) if all_slopes else None
        max_rough = float(np.max(all_roughness)) if all_roughness else None

        return ApproachCorridorResult(
            mission_id=trajectory.trajectory_id,
            corridor_length_m=cumulative_distance,
            corridor_width_m=corridor_width_m,
            spatial_coverage_fraction=overall_coverage,
            mean_slope_deg=mean_slope,
            max_slope_deg=max_slope,
            max_roughness_m=max_rough,
            unknown_terrain_encountered=unknown_encountered or (elevation_grid is None),
            segments=tuple(segments),
        )

    def analyze_mission_corridor(
        self,
        config: MissionConfiguration,
        elevation_grid: np.ndarray | None = None,
        grid_resolution_m: float = 20.0,
        grid_origin_x_m: float = 0.0,
        grid_origin_y_m: float = 0.0,
    ) -> ApproachCorridorResult:
        """Analyze configured approach corridor against target site and terrain grid."""
        epochs = mission_time.analysis_epochs(config)
        trajectory = config.spacecraft_trajectory
        geometry = MissionGeometryEngine()
        states = (
            (geometry.interpolate_state(trajectory, epochs[0]),)
            + tuple(state for state in trajectory.states if epochs[0] < state.epoch_et < epochs[-1])
            + (geometry.interpolate_state(trajectory, epochs[-1]),)
        )
        clipped = SpacecraftTrajectory(
            trajectory_id=trajectory.trajectory_id,
            source_description=trajectory.source_description,
            frame=CoordinateFrame.MOON_ME,
            states=tuple(geometry.transform_state_to_moon_me(state) for state in states),
        )
        return self.sample_corridor_terrain(
            trajectory=clipped,
            target_lat_deg=config.target_latitude_deg,
            target_lon_deg=config.target_longitude_deg,
            target_elevation_m=config.target_elevation_m,
            corridor_width_m=config.corridor_width_m,
            corridor_sampling_step_m=config.corridor_sampling_step_m,
            elevation_grid=elevation_grid,
            grid_resolution_m=grid_resolution_m,
            grid_origin_x_m=grid_origin_x_m,
            grid_origin_y_m=grid_origin_y_m,
        )
