"""Unit tests for M4.2 Landing Approach Corridor Analysis Engine."""

import numpy as np
import pytest

from simulator.mission_design import (
    ApproachCorridorEngine,
    CoordinateFrame,
    SpacecraftStateVector,
    SpacecraftTrajectory,
)


@pytest.fixture
def sample_trajectory() -> SpacecraftTrajectory:
    states = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-20000.0, 15000.0, -1837400.0),
            velocity_mps=(50.0, 20.0, 150.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:10:00Z",
            epoch_et=847843800.0,
            position_m=(-15000.0, 12000.0, -1787400.0),
            velocity_mps=(40.0, 15.0, 120.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:20:00Z",
            epoch_et=847844400.0,
            position_m=(-13890.0, 11420.0, -1747400.0),
            velocity_mps=(20.0, 5.0, 50.0),
            frame=CoordinateFrame.MOON_ME,
        ),
    ]
    return SpacecraftTrajectory(
        trajectory_id="TRAJ_CORRIDOR_TEST",
        source_description="Corridor Test Path",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )


def test_corridor_analysis_nominal(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = ApproachCorridorEngine()
    result = engine.sample_corridor_terrain(
        trajectory=sample_trajectory,
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        target_elevation_m=1180.0,
        corridor_width_m=800.0,
        corridor_sampling_step_m=100.0,
    )
    assert result.mission_id == "TRAJ_CORRIDOR_TEST"
    assert result.corridor_length_m > 0.0
    assert result.corridor_width_m == 800.0
    # Finding 3 remediation: missing empirical DEM strictly results in 0.0 coverage,
    # unknown_terrain_encountered = True, and None for slope/roughness
    assert result.spatial_coverage_fraction == 0.0
    assert result.unknown_terrain_encountered is True
    assert result.mean_slope_deg is None
    assert result.max_slope_deg is None
    assert any("MISSING_EMPIRICAL_DEM" in f for seg in result.segments for f in seg.findings)
    assert len(result.segments) == 2
    assert "Not a flight control" in result.disclaimer


def test_corridor_analysis_with_grid(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = ApproachCorridorEngine()
    # 100x100 elevation grid positioned over trajectory projected coordinates
    grid = np.full((100, 100), 1000.0, dtype=float)
    # Add a slope ramp
    for r in range(100):
        grid[r, :] += r * 5.0

    result = engine.sample_corridor_terrain(
        trajectory=sample_trajectory,
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        target_elevation_m=1000.0,
        corridor_width_m=500.0,
        elevation_grid=grid,
        grid_resolution_m=200.0,
        grid_origin_x_m=10000.0,
        grid_origin_y_m=-20000.0,
    )
    assert result.corridor_length_m > 0.0
    assert result.spatial_coverage_fraction == 1.0
    assert result.max_slope_deg is not None
    assert result.max_slope_deg >= 0.0


def test_corridor_detects_incomplete_coverage(sample_trajectory: SpacecraftTrajectory) -> None:
    engine = ApproachCorridorEngine()
    # Tiny 5x5 grid so that most corridor points fall outside bounds
    grid = np.full((5, 5), 1000.0, dtype=float)

    result = engine.sample_corridor_terrain(
        trajectory=sample_trajectory,
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        target_elevation_m=1000.0,
        elevation_grid=grid,
        grid_resolution_m=20.0,
        grid_origin_x_m=-13890.0,
        grid_origin_y_m=11420.0,
    )
    assert result.unknown_terrain_encountered is True
    assert result.spatial_coverage_fraction < 1.0
