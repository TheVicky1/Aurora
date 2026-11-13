"""Unit tests for M4.3 Spacecraft-to-Site Geometry & Visibility Engine."""

import numpy as np
import pytest

from simulator.mission_design import (
    CoordinateFrame,
    MissionConfiguration,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    TargetVisibilityEngine,
    VisibilityState,
)


@pytest.fixture
def visibility_engine() -> TargetVisibilityEngine:
    return TargetVisibilityEngine()


def test_overhead_visibility_is_clear(visibility_engine: TargetVisibilityEngine) -> None:
    # Spacecraft 100 km directly above Shackleton rim (-89.54 deg lat, 129.78 deg lon)
    # Target Cartesian
    r_sc = (-13890.0, 11420.0, -1837400.0)
    state, elev, reason = visibility_engine.evaluate_line_of_sight(
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        target_elevation_m=1000.0,
        spacecraft_pos_m=r_sc,
    )
    assert state == VisibilityState.CLEAR
    assert elev > 75.0
    assert "Unobstructed" in reason


def test_antipodal_spacecraft_is_obstructed(visibility_engine: TargetVisibilityEngine) -> None:
    # Spacecraft over the lunar north pole (+90 deg lat, Z = +1837400 m)
    r_sc = (0.0, 0.0, 1837400.0)
    state, elev, reason = visibility_engine.evaluate_line_of_sight(
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        target_elevation_m=1000.0,
        spacecraft_pos_m=r_sc,
    )
    assert state == VisibilityState.OBSTRUCTED
    assert elev < 0.0
    assert "below local geometric horizon" in reason


def test_chord_intercepting_lunar_body(visibility_engine: TargetVisibilityEngine) -> None:
    # Spacecraft on opposite side of equator
    r_sc = (1750000.0, 0.0, 0.0)
    state, elev, reason = visibility_engine.evaluate_line_of_sight(
        target_lat_deg=-89.54,
        target_lon_deg=0.0,
        target_elevation_m=0.0,
        spacecraft_pos_m=r_sc,
    )
    assert state == VisibilityState.OBSTRUCTED


def test_terrain_relief_obstruction(visibility_engine: TargetVisibilityEngine) -> None:
    # Target at (-89.54, 129.78), projected ~ (10720, -8925)
    # Spacecraft downrange ~ (16325, -8839)
    # 100x100 grid spanning [10000, 20000] in x and [-9500, 500] in y
    grid = np.zeros((100, 100), dtype=float)
    # High ridge between columns 10 and 30 intersecting line of sight
    grid[:, 10:30] = 5000.0  # 5 km high ridge

    # Spacecraft slightly downrange
    r_sc = (-13890.0 + 5000.0, 11420.0 + 5000.0, -1747400.0)
    state, elev, reason = visibility_engine.evaluate_line_of_sight(
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        target_elevation_m=100.0,
        spacecraft_pos_m=r_sc,
        elevation_grid=grid,
        grid_resolution_m=100.0,
        grid_origin_x_m=10000.0,
        grid_origin_y_m=-9500.0,
    )
    # The high mountain ridge blocks line of sight
    assert state == VisibilityState.OBSTRUCTED
    assert "Terrain relief obstruction" in reason


def test_evaluate_target_visibility_timeline(visibility_engine: TargetVisibilityEngine) -> None:
    states = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-13890.0, 11420.0, -1837400.0),
            velocity_mps=(0.0, 0.0, 50.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:10:00Z",
            epoch_et=847843800.0,
            position_m=(-13890.0, 11420.0, -1787400.0),
            velocity_mps=(0.0, 0.0, 50.0),
            frame=CoordinateFrame.MOON_ME,
        ),
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_VIS_TEST",
        source_description="Vis Test",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )
    config = MissionConfiguration(
        mission_id="MISSION_VIS_TEST",
        mission_name="Vis Test",
        target_candidate_id="CAND_01",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1000.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:10:00Z",
        analysis_step_sec=120.0,
        spacecraft_trajectory=traj,
    )
    result = visibility_engine.evaluate_target_visibility(config)
    assert result.mission_id == "MISSION_VIS_TEST"
    assert len(result.intervals) >= 1
    assert result.fraction_clear == 1.0
