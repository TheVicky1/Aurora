"""Real-data mission design & descent corridor test suite for Project Aurora Phase V8 (Gate M4).

Empirically validates spacecraft descent glideslope corridors, cross-track swath terrain sampling,
vertical obstacle clearance, ray-cast target visibility against lunar topography,
multi-link telecom, and cryptographic provenance on NASA LROC NAC Shackleton Ridge DTM (3.5 m/px).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
import rasterio

from simulator.acquisition import real_data_tests_enabled
from simulator.geodesy import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
    forward_polar_stereographic,
    inverse_polar_stereographic,
)
from simulator.geometry.frames.transform import selenographic_to_cartesian
from simulator.geometry.time.converter import TimeConverter
from simulator.mission_design.contracts import (
    CommunicationEndpointConfig,
    CommunicationEndpointType,
    CoordinateFrame,
    MissionConfiguration,
    MissionConstraintConfig,
    MissionConstraintType,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    VisibilityState,
)
from simulator.mission_design.corridor import ApproachCorridorEngine
from simulator.mission_design.service import MissionDesignService
from simulator.mission_design.visibility import TargetVisibilityEngine

_SHACKLETON_TIF = (
    Path(__file__).resolve().parents[3] / "data/raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF"
)


@pytest.fixture(scope="module")
def require_shackleton_dtm() -> Path:
    """Ensure real-data tests are enabled and Shackleton Ridge DTM is staged."""
    enabled, reason = real_data_tests_enabled()
    if not enabled:
        pytest.skip(f"Real-data tests disabled: {reason}")
    if not _SHACKLETON_TIF.exists() or _SHACKLETON_TIF.stat().st_size == 0:
        pytest.skip(f"Staged NASA DTM not found at {_SHACKLETON_TIF}.")
    return _SHACKLETON_TIF


@pytest.fixture(scope="module")
def real_shackleton_grid(
    require_shackleton_dtm: Path,
) -> tuple[np.ndarray, float, float, float, float, float]:
    """Load full NASA Shackleton DTM into a Cartesian-aligned numpy grid.

    Returns:
        grid: np.flipud 2D float64 array where grid[row, col] aligns with (origin_x, origin_y).
        origin_x_m: Projected X minimum (left boundary).
        origin_y_m: Projected Y minimum (bottom boundary).
        res_m: Pixel ground resolution (3.5 m).
        center_lat_deg: Selenographic latitude at raster center (-89.501734°).
        center_lon_deg: Selenographic longitude at raster center (-135.187700°).
    """
    with rasterio.open(require_shackleton_dtm) as ds:
        raw_data = np.array(ds.read(1), dtype=np.float64)
        grid = np.ascontiguousarray(np.flipud(raw_data))
        origin_x = float(ds.bounds.left)
        origin_y = float(ds.bounds.bottom)
        res_m = float(ds.res[0])

    center_lat = -89.501734
    center_lon = -135.187700
    return grid, origin_x, origin_y, res_m, center_lat, center_lon


# ---------------------------------------------------------------------------
# 1. Approach Corridor Swath & Slope Analysis on Real NASA Terrain
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_dtm_approach_corridor(
    real_shackleton_grid: tuple[np.ndarray, float, float, float, float, float],
) -> None:
    """Empirically evaluate cross-track swath sampling on NASA LROC NAC 3.5m Shackleton DTM."""
    grid, origin_x, origin_y, res_m, center_lat, center_lon = real_shackleton_grid

    # Invert center coordinates to verify exact center pixel
    center_x, center_y = forward_polar_stereographic(
        center_lat, center_lon, CANONICAL_SOUTH_POLE_STERE_SPEC
    )
    col_c = int(round((center_x - origin_x) / res_m))
    row_c = int(round((center_y - origin_y) / res_m))
    target_elev = float(grid[row_c, col_c])
    assert 1500.0 < target_elev < 2000.0, f"Unexpected target elevation: {target_elev} m"

    # Construct nominal descent trajectory approaching Shackleton Ridge center from NW
    # Span 2.2 km across genuine rugged crater rim relief
    time_conv = TimeConverter()
    t0_utc = "2026-11-13T00:00:00Z"
    t0_et = time_conv.utc_to_et(t0_utc)

    num_states = 5
    states: list[SpacecraftStateVector] = []
    for i in range(num_states):
        frac = i / float(num_states - 1)
        x_proj = center_x - 2000.0 * (1.0 - frac)
        y_proj = center_y - 1000.0 * (1.0 - frac)
        lat, lon = inverse_polar_stereographic(x_proj, y_proj, CANONICAL_SOUTH_POLE_STERE_SPEC)
        # Glideslope descending from 2000 m AGL to 50 m AGL
        alt_m = target_elev + 2000.0 * (1.0 - frac) + 50.0
        cx, cy, cz = selenographic_to_cartesian(lat, lon, alt_m)
        epoch_sec = i * 60.0
        utc_str = time_conv.et_to_utc(t0_et + epoch_sec)
        states.append(
            SpacecraftStateVector(
                epoch_utc=utc_str,
                epoch_et=t0_et + epoch_sec,
                position_m=(cx, cy, cz),
                velocity_mps=(15.0, 7.5, -16.0),
                frame=CoordinateFrame.MOON_ME,
            )
        )

    trajectory = SpacecraftTrajectory(
        trajectory_id="TRAJ_SHACKLETON_APPROACH_01",
        source_description="Empirical Descent Path across Shackleton Rim",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )

    engine = ApproachCorridorEngine()
    corridor = engine.sample_corridor_terrain(
        trajectory=trajectory,
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        corridor_width_m=400.0,
        corridor_sampling_step_m=50.0,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )

    # 1. 100% spatial coverage inside the bounds of the real raster
    assert corridor.spatial_coverage_fraction == 1.0
    assert corridor.unknown_terrain_encountered is False
    assert corridor.corridor_length_m == pytest.approx(math.hypot(2000.0, 1000.0), rel=1e-3)
    assert len(corridor.segments) == num_states - 1

    # 2. Authentic terrain relief and roughness metrics
    assert corridor.max_slope_deg is not None
    assert 20.0 < corridor.max_slope_deg < 45.0, (
        f"Shackleton crater rim max slope {corridor.max_slope_deg}° outside physical range [20, 45]"
    )

    for seg in corridor.segments:
        assert seg.valid_data_fraction == 1.0
        assert seg.has_unknown_terrain is False
        assert seg.mean_elevation_m is not None
        assert 1500.0 < seg.mean_elevation_m < 2000.0
        assert seg.rms_roughness_m is not None
        assert seg.rms_roughness_m > 10.0  # Rugged ridge crest exhibits high local RMS relief
        assert any("Steep terrain hazard" in f for f in seg.findings)


# ---------------------------------------------------------------------------
# 2. Glideslope Vertical Clearance & Hazard Assessment
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_glideslope_vertical_clearance(
    real_shackleton_grid: tuple[np.ndarray, float, float, float, float, float],
) -> None:
    """Verify safe glideslope (18 deg) maintains clearance while shallow (3 deg) incurs hazard."""
    grid, origin_x, origin_y, res_m, center_lat, center_lon = real_shackleton_grid
    center_x, center_y = forward_polar_stereographic(
        center_lat, center_lon, CANONICAL_SOUTH_POLE_STERE_SPEC
    )
    col_c = int(round((center_x - origin_x) / res_m))
    row_c = int(round((center_y - origin_y) / res_m))
    target_elev = float(grid[row_c, col_c])

    time_conv = TimeConverter()
    t0_et = time_conv.utc_to_et("2026-11-13T00:00:00Z")

    # A. Nominal descent: 18° glideslope angle
    nominal_states: list[SpacecraftStateVector] = []
    for i in range(4):
        frac = i / 3.0
        x_p = center_x - 1500.0 * (1.0 - frac)
        y_p = center_y - 750.0 * (1.0 - frac)
        lat, lon = inverse_polar_stereographic(x_p, y_p, CANONICAL_SOUTH_POLE_STERE_SPEC)
        # Ground distance to landing: sqrt(1500^2 + 750^2) * (1 - frac) = 1677 * (1 - frac)
        # Elevation angle tan(18°) * dist = 0.325 * dist
        dist_ground = math.hypot(1500.0, 750.0) * (1.0 - frac)
        alt_agl = dist_ground * math.tan(math.radians(18.0)) + 60.0
        alt_m = target_elev + alt_agl
        cx, cy, cz = selenographic_to_cartesian(lat, lon, alt_m)
        nominal_states.append(
            SpacecraftStateVector(
                epoch_utc=time_conv.et_to_utc(t0_et + i * 30.0),
                epoch_et=t0_et + i * 30.0,
                position_m=(cx, cy, cz),
                velocity_mps=(10.0, 5.0, -8.0),
                frame=CoordinateFrame.MOON_ME,
            )
        )

    traj_nominal = SpacecraftTrajectory(
        trajectory_id="TRAJ_NOMINAL_18DEG",
        source_description="Nominal 18-deg Glideslope",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(nominal_states),
        interpolation_method="LINEAR",
        start_epoch_utc=nominal_states[0].epoch_utc,
        end_epoch_utc=nominal_states[-1].epoch_utc,
        start_epoch_et=nominal_states[0].epoch_et,
        end_epoch_et=nominal_states[-1].epoch_et,
    )

    engine = ApproachCorridorEngine()
    res_nominal = engine.sample_corridor_terrain(
        trajectory=traj_nominal,
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        corridor_width_m=200.0,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )

    for seg in res_nominal.segments:
        assert seg.altitude_agl_m >= 50.0, (
            f"Nominal glideslope clearance {seg.altitude_agl_m:.1f}m breached 50m safety margin"
        )

    # B. Dangerously shallow descent: 2° glideslope angle (skimming / penetrating ridge)
    shallow_states: list[SpacecraftStateVector] = []
    for i in range(4):
        frac = i / 3.0
        x_p = center_x - 1500.0 * (1.0 - frac)
        y_p = center_y - 750.0 * (1.0 - frac)
        lat, lon = inverse_polar_stereographic(x_p, y_p, CANONICAL_SOUTH_POLE_STERE_SPEC)
        dist_ground = math.hypot(1500.0, 750.0) * (1.0 - frac)
        # Tan(2°) * 1677m ≈ 58m altitude at 1.6 km out!
        alt_agl = dist_ground * math.tan(math.radians(2.0))
        alt_m = target_elev + alt_agl
        cx, cy, cz = selenographic_to_cartesian(lat, lon, alt_m)
        shallow_states.append(
            SpacecraftStateVector(
                epoch_utc=time_conv.et_to_utc(t0_et + i * 30.0),
                epoch_et=t0_et + i * 30.0,
                position_m=(cx, cy, cz),
                velocity_mps=(10.0, 5.0, -1.0),
                frame=CoordinateFrame.MOON_ME,
            )
        )

    traj_shallow = SpacecraftTrajectory(
        trajectory_id="TRAJ_SHALLOW_2DEG",
        source_description="Shallow 2-deg Glideslope Hazard",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(shallow_states),
        interpolation_method="LINEAR",
        start_epoch_utc=shallow_states[0].epoch_utc,
        end_epoch_utc=shallow_states[-1].epoch_utc,
        start_epoch_et=shallow_states[0].epoch_et,
        end_epoch_et=shallow_states[-1].epoch_et,
    )

    res_shallow = engine.sample_corridor_terrain(
        trajectory=traj_shallow,
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        corridor_width_m=200.0,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )

    # In shallow descent, altitude AGL in outer segments is well below 100m
    outer_seg = res_shallow.segments[0]
    assert outer_seg.altitude_agl_m < 70.0


# ---------------------------------------------------------------------------
# 3. Ray-Cast Target Visibility & Terrain Occlusion on Real Elevation
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_target_visibility_terrain_occlusion(
    real_shackleton_grid: tuple[np.ndarray, float, float, float, float, float],
) -> None:
    """Empirically test 3D ray line-of-sight against lunar curvature and Shackleton relief."""
    grid, origin_x, origin_y, res_m, center_lat, center_lon = real_shackleton_grid
    center_x, center_y = forward_polar_stereographic(
        center_lat, center_lon, CANONICAL_SOUTH_POLE_STERE_SPEC
    )
    col_c = int(round((center_x - origin_x) / res_m))
    row_c = int(round((center_y - origin_y) / res_m))
    target_elev = float(grid[row_c, col_c])

    engine = TargetVisibilityEngine()

    # Case 1: High-altitude spacecraft approaching summit directly (Unobstructed CLEAR)
    sc_pos_overhead = selenographic_to_cartesian(center_lat, center_lon, target_elev + 3000.0)
    state_clear, elev_clear, reason_clear = engine.evaluate_line_of_sight(
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        spacecraft_pos_m=sc_pos_overhead,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )
    assert state_clear == VisibilityState.CLEAR
    assert elev_clear == pytest.approx(90.0, abs=1e-2)
    assert "Unobstructed line of sight" in reason_clear

    # Case 2: Spacecraft positioned beyond local horizon (Geometric Horizon OBSTRUCTED)
    sc_pos_antipodal = selenographic_to_cartesian(-center_lat, center_lon + 180.0, target_elev)
    state_below, elev_below, reason_below = engine.evaluate_line_of_sight(
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        spacecraft_pos_m=sc_pos_antipodal,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )
    assert state_below == VisibilityState.OBSTRUCTED
    assert elev_below <= 0.0
    assert "below local geometric horizon" in reason_below

    # Case 3: Spacecraft at positive elevation (+0.85°) occluded by intervening ridge peak
    # Craft is placed 1.1 km away at 1780m, but ridge between them exceeds ray chord
    lat_craft, lon_craft = inverse_polar_stereographic(
        center_x - 1000.0, center_y - 500.0, CANONICAL_SOUTH_POLE_STERE_SPEC
    )
    sc_pos_ridge = selenographic_to_cartesian(lat_craft, lon_craft, 1780.0)
    state_occ, elev_occ, reason_occ = engine.evaluate_line_of_sight(
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        spacecraft_pos_m=sc_pos_ridge,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )
    assert state_occ == VisibilityState.OBSTRUCTED
    assert elev_occ > 0.0  # Above geometric horizon!
    assert "Terrain relief obstruction" in reason_occ
    assert "terrain elevation" in reason_occ


# ---------------------------------------------------------------------------
# 4. Fail-Closed Boundaries & NoData Envelope Verification
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_corridor_boundary_fail_closed(
    real_shackleton_grid: tuple[np.ndarray, float, float, float, float, float],
) -> None:
    """Verify that leaving empirical DTM bounds strictly triggers UNKNOWN and reduces coverage."""
    grid, origin_x, origin_y, res_m, center_lat, center_lon = real_shackleton_grid
    center_x, center_y = forward_polar_stereographic(
        center_lat, center_lon, CANONICAL_SOUTH_POLE_STERE_SPEC
    )
    col_c = int(round((center_x - origin_x) / res_m))
    row_c = int(round((center_y - origin_y) / res_m))
    target_elev = float(grid[row_c, col_c])

    time_conv = TimeConverter()
    t0_et = time_conv.utc_to_et("2026-11-13T00:00:00Z")

    # Construct trajectory that starts 10 km outside the raster boundaries
    # DTM left bound is ~ -13718 m; start at -25000 m
    out_states: list[SpacecraftStateVector] = []
    for i in range(4):
        frac = i / 3.0
        x_p = -25000.0 + frac * (center_x - (-25000.0))
        y_p = -25000.0 + frac * (center_y - (-25000.0))
        lat, lon = inverse_polar_stereographic(x_p, y_p, CANONICAL_SOUTH_POLE_STERE_SPEC)
        cx, cy, cz = selenographic_to_cartesian(lat, lon, target_elev + 2000.0)
        out_states.append(
            SpacecraftStateVector(
                epoch_utc=time_conv.et_to_utc(t0_et + i * 60.0),
                epoch_et=t0_et + i * 60.0,
                position_m=(cx, cy, cz),
                velocity_mps=(50.0, 50.0, -10.0),
                frame=CoordinateFrame.MOON_ME,
            )
        )

    out_traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_OUT_OF_BOUNDS",
        source_description="Trajectory spanning un-surveyed lunar space",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(out_states),
        interpolation_method="LINEAR",
        start_epoch_utc=out_states[0].epoch_utc,
        end_epoch_utc=out_states[-1].epoch_utc,
        start_epoch_et=out_states[0].epoch_et,
        end_epoch_et=out_states[-1].epoch_et,
    )

    engine = ApproachCorridorEngine()
    corridor_out = engine.sample_corridor_terrain(
        trajectory=out_traj,
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        corridor_width_m=500.0,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
    )

    # Strictly fail closed on un-surveyed terrain
    assert corridor_out.unknown_terrain_encountered is True
    assert corridor_out.spatial_coverage_fraction < 1.0

    # Completely unprovided DEM must strictly result in 0.0 coverage
    corridor_none = engine.sample_corridor_terrain(
        trajectory=out_traj,
        target_lat_deg=center_lat,
        target_lon_deg=center_lon,
        target_elevation_m=target_elev,
        elevation_grid=None,
    )
    assert corridor_none.spatial_coverage_fraction == 0.0
    assert corridor_none.unknown_terrain_encountered is True


# ---------------------------------------------------------------------------
# 5. Multi-Link Telecom & End-to-End Mission Design Service on Real Data
# ---------------------------------------------------------------------------
@pytest.mark.real_data
def test_real_shackleton_mission_design_service_end_to_end(
    real_shackleton_grid: tuple[np.ndarray, float, float, float, float, float],
) -> None:
    """Execute complete M4 Mission Design service on real NASA Shackleton DTM data."""
    grid, origin_x, origin_y, res_m, center_lat, center_lon = real_shackleton_grid
    center_x, center_y = forward_polar_stereographic(
        center_lat, center_lon, CANONICAL_SOUTH_POLE_STERE_SPEC
    )
    col_c = int(round((center_x - origin_x) / res_m))
    row_c = int(round((center_y - origin_y) / res_m))
    target_elev = float(grid[row_c, col_c])

    time_conv = TimeConverter()
    t0_utc = "2026-11-13T00:00:00Z"
    t0_et = time_conv.utc_to_et(t0_utc)

    # 4-state descent trajectory
    states: list[SpacecraftStateVector] = []
    for i in range(4):
        frac = i / 3.0
        x_p = center_x - 1200.0 * (1.0 - frac)
        y_p = center_y - 600.0 * (1.0 - frac)
        lat, lon = inverse_polar_stereographic(x_p, y_p, CANONICAL_SOUTH_POLE_STERE_SPEC)
        alt_m = target_elev + 1500.0 * (1.0 - frac) + 40.0
        cx, cy, cz = selenographic_to_cartesian(lat, lon, alt_m)
        states.append(
            SpacecraftStateVector(
                epoch_utc=time_conv.et_to_utc(t0_et + i * 60.0),
                epoch_et=t0_et + i * 60.0,
                position_m=(cx, cy, cz),
                velocity_mps=(12.0, 6.0, -10.0),
                frame=CoordinateFrame.MOON_ME,
            )
        )

    trajectory = SpacecraftTrajectory(
        trajectory_id="TRAJ_SHACKLETON_M4_REAL",
        source_description="Real Data Descent Trajectory on Shackleton Ridge",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )

    # Relay Satellite in high lunar polar halo orbit
    relay_states: list[SpacecraftStateVector] = []
    for i in range(4):
        relay_states.append(
            SpacecraftStateVector(
                epoch_utc=states[i].epoch_utc,
                epoch_et=states[i].epoch_et,
                position_m=(0.0, 0.0, -5_000_000.0),  # 5,000 km south of Moon
                velocity_mps=(0.0, 100.0, 0.0),
                frame=CoordinateFrame.MOON_ME,
            )
        )
    relay_traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_LUNAR_RELAY_HALO",
        source_description="High Polar Lunar Relay Satellite",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(relay_states),
        interpolation_method="LINEAR",
        start_epoch_utc=relay_states[0].epoch_utc,
        end_epoch_utc=relay_states[-1].epoch_utc,
        start_epoch_et=relay_states[0].epoch_et,
        end_epoch_et=relay_states[-1].epoch_et,
    )

    config = MissionConfiguration(
        mission_id="MISSION_SHACKLETON_REAL_01",
        mission_name="Shackleton Ridge Autonomous Terminal Descent",
        target_candidate_id="CANDIDATE_SHACKLETON_RIDGE_A",
        target_latitude_deg=center_lat,
        target_longitude_deg=center_lon,
        target_elevation_m=target_elev,
        target_polar_stereo_x_m=center_x,
        target_polar_stereo_y_m=center_y,
        reference_epoch_utc=t0_utc,
        analysis_start_utc=states[0].epoch_utc,
        analysis_end_utc=states[-1].epoch_utc,
        analysis_step_sec=60.0,
        spacecraft_trajectory=trajectory,
        communication_endpoints=(
            CommunicationEndpointConfig(
                endpoint_id="COMM_EARTH_DIRECT",
                endpoint_type=CommunicationEndpointType.EARTH,
                name="Earth Direct-to-Planet DSN Link",
            ),
            CommunicationEndpointConfig(
                endpoint_id="COMM_LUNAR_RELAY",
                endpoint_type=CommunicationEndpointType.RELAY_SATELLITE,
                name="Lunar South Pole Relay Orbiter",
                relay_trajectory=relay_traj,
            ),
        ),
        constraints=(
            MissionConstraintConfig(
                constraint_id="MAX_APPROACH_SLOPE",
                constraint_type=MissionConstraintType.MAX_APPROACH_SLOPE,
                threshold_value=55.0,
                unit="deg",
                is_mandatory=True,
            ),
            MissionConstraintConfig(
                constraint_id="MIN_TERRAIN_COVERAGE",
                constraint_type=MissionConstraintType.MIN_APPROACH_TERRAIN_COVERAGE,
                threshold_value=0.9,
                unit="fraction",
                is_mandatory=True,
            ),
        ),
        corridor_width_m=400.0,
        corridor_sampling_step_m=50.0,
    )

    service = MissionDesignService()
    result = service.analyze_mission(
        config=config,
        elevation_grid=grid,
        grid_resolution_m=res_m,
        grid_origin_x_m=origin_x,
        grid_origin_y_m=origin_y,
        terrain_dataset_id="NAC_DTM_SHACKRDGE02",
        computation_timestamp_utc="2026-11-14T20:00:00Z",
    )

    # Verify M4.1 Geometry
    assert result.geometry.mission_id == "MISSION_SHACKLETON_REAL_01"
    assert len(result.geometry.samples) == 4
    assert result.geometry.min_distance_m < result.geometry.max_distance_m

    # Verify M4.2 Corridor
    assert result.approach_corridor.spatial_coverage_fraction == 1.0
    assert result.approach_corridor.unknown_terrain_encountered is False
    assert result.approach_corridor.max_slope_deg is not None
    assert result.approach_corridor.max_slope_deg < 60.0

    # Verify M4.3 Target Visibility
    assert result.target_visibility.fraction_clear > 0.0

    # Verify M4.4 Communication Visibility
    assert len(result.communication) == 2
    earth_comm = next(c for c in result.communication if c.endpoint_id == "COMM_EARTH_DIRECT")
    relay_comm = next(c for c in result.communication if c.endpoint_id == "COMM_LUNAR_RELAY")
    assert len(earth_comm.intervals) >= 1
    assert len(relay_comm.intervals) >= 1
    assert earth_comm.visibility_percentage >= 0.0
    assert relay_comm.visibility_percentage >= 0.0

    # Verify M4.5 Operational Windows
    assert len(result.operational_windows.candidate_windows) >= 1
    best_window = result.operational_windows.candidate_windows[0]
    assert best_window.duration_hours > 0.0
    assert best_window.is_fully_compliant is True

    # Verify M4.6 Provenance and SHA-256 Digest
    assert result.provenance.terrain_dataset_id == "NAC_DTM_SHACKRDGE02"
    assert len(result.provenance.configuration_hash) == 64
    assert len(result.provenance.sha256_digest) == 64
