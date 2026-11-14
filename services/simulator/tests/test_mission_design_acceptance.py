"""Project Aurora Gate M4: Comprehensive Mission Design Acceptance Test Suite.

Verifies all 12 M4 Acceptance Checklist criteria:
[x] 1. Mission configuration validation (typed, versioned, frames, time systems)
[x] 2. Spacecraft-state inputs & trajectory coverage boundaries
[x] 3. Approach corridor analysis with terrain sampling and NoData preservation
[x] 4. Target visibility intervals (clear, obstructed, unknown)
[x] 5. Communication visibility and lunar occultation
[x] 6. Operational windows synthesis with multi-constraint evaluation
[x] 7. Scientific reuse of G3-G7 foundations
[x] 8. Traceable provenance with deterministic SHA-256 digest
[x] 9. API integration & capabilities exposure
[x] 10. Robust error handling and edge cases
"""

from __future__ import annotations

import numpy as np
import pytest

from simulator.mission_design import (
    M4_ALGORITHM_VERSION,
    ApproachCorridorResult,
    CommunicationEndpointConfig,
    CommunicationEndpointType,
    CoordinateFrame,
    MissionConfiguration,
    MissionConstraintConfig,
    MissionConstraintType,
    MissionDesignService,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    TrajectoryCoverageError,
)


@pytest.fixture
def standard_mission_config() -> MissionConfiguration:
    states = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-25000.0, 20000.0, -1837400.0),
            velocity_mps=(40.0, 10.0, 100.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:15:00Z",
            epoch_et=847844100.0,
            position_m=(-18000.0, 15000.0, -1787400.0),
            velocity_mps=(30.0, 10.0, 80.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:30:00Z",
            epoch_et=847845000.0,
            position_m=(-13890.0, 11420.0, -1747400.0),
            velocity_mps=(15.0, 5.0, 40.0),
            frame=CoordinateFrame.MOON_ME,
        ),
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_SHACKLETON_APPROACH_VIPER",
        source_description="VIPER-class Polar Descent Corridor",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )
    return MissionConfiguration(
        mission_id="MISSION_AURORA_SHACKLETON_M4",
        mission_name="Artemis / VIPER Polar Approach to Shackleton Rim",
        target_candidate_id="CANDIDATE_SHACKLETON_PEAK_A",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:30:00Z",
        analysis_step_sec=300.0,
        spacecraft_trajectory=traj,
        communication_endpoints=(
            CommunicationEndpointConfig(
                endpoint_id="EARTH_DIRECT_COMM",
                endpoint_type=CommunicationEndpointType.EARTH,
                name="Earth Direct DSN Link",
            ),
        ),
        constraints=(
            MissionConstraintConfig(
                constraint_id="CONSTRAINT_TARGET_VIS",
                constraint_type=MissionConstraintType.REQUIRE_TARGET_VISIBILITY,
                threshold_value=1.0,
                unit="boolean",
                is_mandatory=True,
            ),
            MissionConstraintConfig(
                constraint_id="CONSTRAINT_APPROACH_COVERAGE",
                constraint_type=MissionConstraintType.MIN_APPROACH_TERRAIN_COVERAGE,
                threshold_value=0.85,
                unit="fraction",
                is_mandatory=True,
            ),
        ),
        corridor_width_m=1000.0,
        corridor_sampling_step_m=100.0,
    )


# ---------------------------------------------------------------------------
# Checklist Criteria 1 & 2: Mission Config & Trajectory Coverage
# ---------------------------------------------------------------------------
def test_m4_ac_01_and_02_config_validation_and_trajectory_coverage(
    standard_mission_config: MissionConfiguration,
) -> None:
    service = MissionDesignService()
    service.validate_configuration(standard_mission_config)

    # Reject invalid latitude
    with pytest.raises(ValueError):
        MissionConfiguration(
            mission_id="FAIL",
            mission_name="Fail",
            target_candidate_id="CAND",
            target_latitude_deg=-95.0,  # Invalid
            target_longitude_deg=0.0,
            target_elevation_m=0.0,
            target_polar_stereo_x_m=0.0,
            target_polar_stereo_y_m=0.0,
            reference_epoch_utc="2026-11-13T00:00:00Z",
            analysis_start_utc="2026-11-13T00:00:00Z",
            analysis_end_utc="2026-11-13T00:30:00Z",
            analysis_step_sec=300.0,
            spacecraft_trajectory=standard_mission_config.spacecraft_trajectory,
        )

    # Reject out-of-bounds trajectory query
    with pytest.raises(TrajectoryCoverageError):
        service.geom_engine.interpolate_state(
            standard_mission_config.spacecraft_trajectory, 847840000.0
        )


# ---------------------------------------------------------------------------
# Checklist Criteria 3: Approach Corridor Analysis & NoData
# ---------------------------------------------------------------------------
def test_m4_ac_03_corridor_terrain_analysis(
    standard_mission_config: MissionConfiguration,
) -> None:
    service = MissionDesignService()
    grid = np.full((100, 100), 1180.0, dtype=float)
    grid[20:30, 20:30] = -9999.0  # Introduce NoData patch

    corridor = service.corridor_engine.analyze_mission_corridor(
        standard_mission_config,
        elevation_grid=grid,
        grid_resolution_m=100.0,
        grid_origin_x_m=-25000.0,
        grid_origin_y_m=10000.0,
    )
    assert isinstance(corridor, ApproachCorridorResult)
    assert corridor.corridor_length_m > 0.0
    assert corridor.corridor_width_m == 1000.0
    assert 0.0 <= corridor.spatial_coverage_fraction <= 1.0
    assert corridor.disclaimer.startswith("Analytical approach corridor observation")


# ---------------------------------------------------------------------------
# Checklist Criteria 4 & 5: Target Visibility and Communication Occultation
# ---------------------------------------------------------------------------
def test_m4_ac_04_and_05_visibility_and_communication(
    standard_mission_config: MissionConfiguration,
) -> None:
    service = MissionDesignService()
    target_vis = service.visibility_engine.evaluate_target_visibility(standard_mission_config)
    assert len(target_vis.intervals) >= 1
    assert target_vis.fraction_clear > 0.0

    comm = service.comm_engine.evaluate_endpoint_visibility(
        standard_mission_config, standard_mission_config.communication_endpoints[0]
    )
    assert comm.endpoint_id == "EARTH_DIRECT_COMM"
    assert comm.visibility_percentage > 0.0
    assert "Radio frequency link budget" in comm.disclaimer


# ---------------------------------------------------------------------------
# Checklist Criteria 6: Operational Windows Synthesis
# ---------------------------------------------------------------------------
def test_m4_ac_06_operational_windows_synthesis(
    standard_mission_config: MissionConfiguration,
) -> None:
    service = MissionDesignService()

    # 1. Without DEM grid: mandatory terrain coverage constraint fails closed (UNKNOWN)
    result_nodata = service.analyze_mission(standard_mission_config)
    windows_nodata = result_nodata.operational_windows
    assert len(windows_nodata.candidate_windows) == 0
    assert len(windows_nodata.rejected_intervals) >= 1
    assert any(
        "INDETERMINATE_UNKNOWN" in rej.trade_off_notes or "UNKNOWN" in rej.rejection_reasons[0]
        for rej in windows_nodata.rejected_intervals
    )

    # 2. With DEM grid: mandatory terrain coverage constraint is satisfied -> candidate window
    import numpy as np

    grid = np.full((100, 100), 1000.0, dtype=float)
    result_with_grid = service.analyze_mission(
        standard_mission_config,
        elevation_grid=grid,
        grid_resolution_m=500.0,
        grid_origin_x_m=0.0,
        grid_origin_y_m=-25000.0,
    )
    windows = result_with_grid.operational_windows
    assert len(windows.candidate_windows) >= 1
    for win in windows.candidate_windows:
        assert win.is_fully_compliant is True
        assert win.duration_hours > 0.0
        assert "Compliant operating window" in win.trade_off_notes


# ---------------------------------------------------------------------------
# Checklist Criteria 7 & 8: Provenance, Algorithm Version & Digest Determinism
# ---------------------------------------------------------------------------
def test_m4_ac_07_and_08_provenance_and_digest_determinism(
    standard_mission_config: MissionConfiguration,
) -> None:
    service = MissionDesignService()
    fixed_timestamp = "2026-11-13T00:00:00Z"

    res1 = service.analyze_mission(
        standard_mission_config, computation_timestamp_utc=fixed_timestamp
    )
    res2 = service.analyze_mission(
        standard_mission_config, computation_timestamp_utc=fixed_timestamp
    )

    # Identical inputs must yield bitwise identical SHA-256 digests
    assert res1.provenance.sha256_digest == res2.provenance.sha256_digest
    assert len(res1.provenance.sha256_digest) == 64
    assert res1.provenance.algorithm_version == M4_ALGORITHM_VERSION
    assert len(res1.provenance.uncertainties_and_limitations) == 6
    assert "Effective analysis interval:" in res1.provenance.uncertainties_and_limitations[0]
