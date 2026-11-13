"""Unit tests for M4.5 Mission Constraints & Operational Windows Engine."""

import pytest

from simulator.mission_design import (
    ApproachCorridorResult,
    CommunicationVisibilityResult,
    CoordinateFrame,
    MissionConfiguration,
    MissionConstraintConfig,
    MissionConstraintType,
    OperationalWindowsEngine,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    TargetVisibilityResult,
    VisibilityInterval,
    VisibilityState,
)


@pytest.fixture
def sample_config() -> MissionConfiguration:
    states = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-13890.0, 11420.0, -1837400.0),
            velocity_mps=(0.0, 0.0, 50.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T01:00:00Z",
            epoch_et=847846800.0,
            position_m=(-13890.0, 11420.0, -1747400.0),
            velocity_mps=(0.0, 0.0, 50.0),
            frame=CoordinateFrame.MOON_ME,
        ),
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_WIN_TEST",
        source_description="Win Test",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )
    return MissionConfiguration(
        mission_id="MISSION_WIN_TEST",
        mission_name="Windows Test",
        target_candidate_id="CAND_01",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1000.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T01:00:00Z",
        analysis_step_sec=600.0,
        spacecraft_trajectory=traj,
        constraints=(
            MissionConstraintConfig(
                constraint_id="REQ_TARGET_VIS",
                constraint_type=MissionConstraintType.REQUIRE_TARGET_VISIBILITY,
                threshold_value=1.0,
                unit="boolean",
                is_mandatory=True,
            ),
            MissionConstraintConfig(
                constraint_id="REQ_MIN_COVERAGE",
                constraint_type=MissionConstraintType.MIN_APPROACH_TERRAIN_COVERAGE,
                threshold_value=0.90,
                unit="fraction",
                is_mandatory=True,
            ),
        ),
    )


def test_operational_windows_compliant(sample_config: MissionConfiguration) -> None:
    engine = OperationalWindowsEngine()
    corridor_res = ApproachCorridorResult(
        mission_id="TRAJ_WIN_TEST",
        corridor_length_m=5000.0,
        corridor_width_m=1000.0,
        spatial_coverage_fraction=1.0,
        mean_slope_deg=5.0,
        max_slope_deg=8.0,
        max_roughness_m=0.2,
        unknown_terrain_encountered=False,
        segments=(),
    )
    target_vis_res = TargetVisibilityResult(
        mission_id="MISSION_WIN_TEST",
        target_candidate_id="CAND_01",
        intervals=(
            VisibilityInterval(
                status=VisibilityState.CLEAR,
                start_epoch_utc="2026-11-13T00:00:00Z",
                end_epoch_utc="2026-11-13T01:00:00Z",
                duration_seconds=3600.0,
                start_epoch_et=847843200.0,
                end_epoch_et=847846800.0,
                min_elevation_deg=45.0,
                max_elevation_deg=85.0,
                reason="Unobstructed line of sight",
            ),
        ),
        total_clear_duration_sec=3600.0,
        total_obstructed_duration_sec=0.0,
        total_unknown_duration_sec=0.0,
        fraction_clear=1.0,
    )
    comm_res = CommunicationVisibilityResult(
        mission_id="MISSION_WIN_TEST",
        endpoint_id="EARTH",
        endpoint_name="Earth",
        intervals=(),
        total_visible_duration_sec=3600.0,
        total_occulted_duration_sec=0.0,
        visibility_percentage=100.0,
        longest_continuous_window_sec=3600.0,
    )

    result = engine.evaluate_operational_windows(
        config=sample_config,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=[comm_res],
    )
    assert len(result.candidate_windows) >= 1
    assert result.candidate_windows[0].is_fully_compliant is True
    assert result.total_compliant_duration_hours > 0.0


def test_operational_windows_rejected_on_coverage_failure(
    sample_config: MissionConfiguration,
) -> None:
    engine = OperationalWindowsEngine()
    # Corridor coverage fails requirement (0.50 < 0.90)
    corridor_res = ApproachCorridorResult(
        mission_id="TRAJ_WIN_TEST",
        corridor_length_m=5000.0,
        corridor_width_m=1000.0,
        spatial_coverage_fraction=0.50,
        mean_slope_deg=5.0,
        max_slope_deg=8.0,
        max_roughness_m=0.2,
        unknown_terrain_encountered=True,
        segments=(),
    )
    target_vis_res = TargetVisibilityResult(
        mission_id="MISSION_WIN_TEST",
        target_candidate_id="CAND_01",
        intervals=(
            VisibilityInterval(
                status=VisibilityState.CLEAR,
                start_epoch_utc="2026-11-13T00:00:00Z",
                end_epoch_utc="2026-11-13T01:00:00Z",
                duration_seconds=3600.0,
                start_epoch_et=847843200.0,
                end_epoch_et=847846800.0,
                min_elevation_deg=45.0,
                max_elevation_deg=85.0,
                reason="Unobstructed line of sight",
            ),
        ),
        total_clear_duration_sec=3600.0,
        total_obstructed_duration_sec=0.0,
        total_unknown_duration_sec=0.0,
        fraction_clear=1.0,
    )

    result = engine.evaluate_operational_windows(
        config=sample_config,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=[],
    )
    # Coverage failure invalidates compliant windows
    assert len(result.candidate_windows) == 0
    assert len(result.rejected_intervals) >= 1
    assert "Incomplete corridor coverage" in result.rejected_intervals[0].trade_off_notes
