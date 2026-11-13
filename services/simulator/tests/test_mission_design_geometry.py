"""Unit tests for M4.1 Mission Geometry & Reference Configuration Engine."""

import pytest

from simulator.mission_design import (
    CoordinateFrame,
    MissionConfiguration,
    MissionGeometryEngine,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    TrajectoryCoverageError,
)


@pytest.fixture
def sample_trajectory() -> SpacecraftTrajectory:
    """Create a realistic lunar south polar approach trajectory."""
    # Approaching from 100 km altitude down to 10 km over Shackleton Crater
    states = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-13890.0, 11420.0, -1837400.0),  # 100 km above south pole
            velocity_mps=(50.0, 20.0, 150.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:15:00Z",
            epoch_et=847844100.0,
            position_m=(-13890.0, 11420.0, -1787400.0),  # 50 km altitude
            velocity_mps=(40.0, 15.0, 120.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:30:00Z",
            epoch_et=847845000.0,
            position_m=(-13890.0, 11420.0, -1747400.0),  # 10 km altitude
            velocity_mps=(20.0, 5.0, 50.0),
            frame=CoordinateFrame.MOON_ME,
        ),
    ]
    return SpacecraftTrajectory(
        trajectory_id="TRAJ_SHACKLETON_APPROACH_01",
        source_description="Reference Polar Descent Arc",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )


def test_trajectory_interpolation_at_nodes(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = MissionGeometryEngine()
    s0 = engine.interpolate_state(sample_trajectory, 847843200.0)
    assert s0.position_m == sample_trajectory.states[0].position_m
    assert s0.velocity_mps == sample_trajectory.states[0].velocity_mps

    s2 = engine.interpolate_state(sample_trajectory, 847845000.0)
    assert s2.position_m == sample_trajectory.states[-1].position_m


def test_trajectory_interpolation_midpoint(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = MissionGeometryEngine()
    mid_et = 847843650.0  # Exactly between state 0 and state 1
    s_mid = engine.interpolate_state(sample_trajectory, mid_et)
    assert s_mid.epoch_et == mid_et
    # Z coordinate should be midpoint between -1837400 and -1787400
    expected_z = (-1837400.0 + -1787400.0) / 2.0
    assert abs(s_mid.position_m[2] - expected_z) < 1e-3


def test_trajectory_coverage_rejection(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = MissionGeometryEngine()
    with pytest.raises(TrajectoryCoverageError, match="outside trajectory bounds"):
        engine.interpolate_state(sample_trajectory, 847840000.0)  # Prior to start

    with pytest.raises(TrajectoryCoverageError, match="outside trajectory bounds"):
        engine.interpolate_state(sample_trajectory, 847850000.0)  # After end


def test_relative_geometry_angles(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = MissionGeometryEngine()
    # Target directly at South Pole (-90 deg lat)
    sample = engine.calculate_relative_geometry(
        spacecraft_state=sample_trajectory.states[0],
        target_lat_deg=-90.0,
        target_lon_deg=0.0,
        target_elevation_m=0.0,
    )
    assert sample.distance_to_target_m > 0.0
    assert sample.altitude_above_reference_sphere_m > 0.0
    # Viewing elevation from south pole toward a spacecraft over pole should be high (~90 deg)
    assert sample.elevation_angle_deg > 70.0
    assert 0.0 <= sample.azimuth_deg < 360.0


def test_evaluate_mission_geometry(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = MissionGeometryEngine()
    config = MissionConfiguration(
        mission_id="TEST_MISSION_GEOM",
        mission_name="Test Mission",
        target_candidate_id="CAND_01",
        target_latitude_deg=-89.5,
        target_longitude_deg=120.0,
        target_elevation_m=1000.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:30:00Z",
        analysis_step_sec=300.0,
        spacecraft_trajectory=sample_trajectory,
    )
    result = engine.evaluate_mission_geometry(config)
    assert result.mission_id == "TEST_MISSION_GEOM"
    assert len(result.samples) >= 6
    assert result.min_distance_m <= result.max_distance_m
    assert result.closest_approach_distance_m == result.min_distance_m
