"""Forensic validation tests verifying remediations for Findings 1-6 in Gate M4.

Validates:
- Finding 1: Coordinate frame separation, rejection of projected CRS, common MOON_ME physical frame.
- Finding 2: Earth ephemeris model labeling, error envelope, SPICE fail-closed.
- Finding 3: Approach corridor missing DEM returns 0.0 coverage, unknown terrain, None for slopes.
- Finding 4: Visibility 3D radial altitude, adaptive sampling, fail-closed unknown for relief.
- Finding 5: Operational windows multi-state preservation, indeterminate vs violation, comm denom.
- Finding 6: API capabilities separation of installed engines from live data/kernel readiness.
"""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from simulator.mission_design import (
    ApproachCorridorEngine,
    CommunicationEndpointConfig,
    CommunicationEndpointType,
    CommunicationVisibilityEngine,
    ConstraintStatus,
    CoordinateFrame,
    IncompatibleCoordinateFrameError,
    MissionConfiguration,
    MissionConstraintConfig,
    MissionConstraintType,
    MissionDesignService,
    OperationalWindowsEngine,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    SpiceEphemerisExecutionError,
    TargetVisibilityEngine,
    VisibilityState,
)
from simulator.mission_design.geometry import (
    MissionGeometryEngine,
)


# ---------------------------------------------------------------------------
# Finding 1: Coordinate Frame Separation & Common Physical Frame Enforcement
# ---------------------------------------------------------------------------
def test_forensic_finding_1_projected_crs_rejection() -> None:
    """Projected surface CRS cannot be treated as a 3D Cartesian celestial reference frame."""
    engine = MissionGeometryEngine()

    # Transforming a state with projected surface CRS must raise IncompatibleCoordinateFrameError
    # We construct a state whose frame is a string or invalid non-3D CRS
    state_projected = SpacecraftStateVector.model_construct(
        epoch_utc="2026-11-13T00:00:00Z",
        epoch_et=847843200.0,
        position_m=(1000.0, 2000.0, 500.0),
        velocity_mps=(0.0, 0.0, 0.0),
        frame="IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC",
    )

    with pytest.raises(IncompatibleCoordinateFrameError) as exc_info:
        engine.transform_state_to_moon_me(state_projected)
    assert "Projected surface coordinate system" in str(exc_info.value)

    # MOON_ME passes through directly
    state_moon_me = SpacecraftStateVector(
        epoch_utc="2026-11-13T00:00:00Z",
        epoch_et=847843200.0,
        position_m=(1000.0, 2000.0, 500.0),
        velocity_mps=(0.0, 0.0, 0.0),
        frame=CoordinateFrame.MOON_ME,
    )
    transformed = engine.transform_state_to_moon_me(state_moon_me)
    assert transformed.frame == CoordinateFrame.MOON_ME
    assert transformed.position_m == state_moon_me.position_m


# ---------------------------------------------------------------------------
# Finding 2: Earth Ephemeris Model Labeling & Fail-Closed Behavior
# ---------------------------------------------------------------------------
def test_forensic_finding_2_ephemeris_model_and_fail_closed() -> None:
    """Ephemeris fallback is explicitly labeled, and SPICE errors fail closed."""
    comm_engine = CommunicationVisibilityEngine()
    endpoint = CommunicationEndpointConfig(
        endpoint_id="EARTH_DSN",
        endpoint_type=CommunicationEndpointType.EARTH,
        name="Goldstone DSN",
    )

    # When canonical SPICE kernels are not available or not loaded,
    # analytical approximation is explicitly labeled
    with patch(
        "simulator.mission_design.communication.are_canonical_kernels_staged", return_value=False
    ):
        pos = comm_engine.get_endpoint_position_m(endpoint, 847843200.0)
        assert len(pos) == 3
        assert comm_engine.last_ephemeris_model_used == "APPROXIMATE_ANALYTICAL_MODEL"
        assert comm_engine.last_ephemeris_warning is not None
        assert "APPROXIMATE_ANALYTICAL_MODEL" in comm_engine.last_ephemeris_warning
        assert "±0.6°" in comm_engine.last_ephemeris_warning

    # When SPICE is active, SPICE runtime error must raise SpiceEphemerisExecutionError fail-closed
    with (
        patch(
            "simulator.mission_design.communication.are_canonical_kernels_staged", return_value=True
        ),
        patch.object(
            comm_engine.spice_client, "spkpos", side_effect=RuntimeError("SPICE read error")
        ),
    ):
        with pytest.raises(SpiceEphemerisExecutionError) as exc_info:
            comm_engine.get_endpoint_position_m(endpoint, 847843200.0)
        assert "Fail-closed policy prevents silent fallback" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Finding 3: Approach Corridor Has No Synthetic Elevation Fallback
# ---------------------------------------------------------------------------
def test_forensic_finding_3_no_synthetic_corridor_elevation() -> None:
    """When empirical DEM is unprovided, corridor analysis must strictly report 0.0 coverage."""
    engine = ApproachCorridorEngine()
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
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_FORENSIC_3",
        source_description="Test path",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[1].epoch_et,
    )

    result = engine.sample_corridor_terrain(
        trajectory=traj,
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        elevation_grid=None,  # No DEM provided
    )

    assert result.spatial_coverage_fraction == 0.0
    assert result.unknown_terrain_encountered is True
    assert result.mean_slope_deg is None
    assert result.max_slope_deg is None
    assert result.max_roughness_m is None
    for seg in result.segments:
        assert seg.valid_data_fraction == 0.0
        assert seg.has_unknown_terrain is True
        assert seg.mean_elevation_m is None
        assert any("MISSING_EMPIRICAL_DEM" in f for f in seg.findings)


# ---------------------------------------------------------------------------
# Finding 4: Visibility 3D Ray Altitude & Fail-Closed Un-surveyed Relief
# ---------------------------------------------------------------------------
def test_forensic_finding_4_visibility_fail_closed_on_missing_dem_relief() -> None:
    """Ray traversing un-surveyed region at low radial altitude must evaluate to UNKNOWN."""
    engine = TargetVisibilityEngine()
    # Tiny 5x5 grid that does not cover the full ray path
    grid = np.zeros((5, 5), dtype=float)

    # Spacecraft low on horizon relative to target
    r_sc = (-13890.0 + 5000.0, 11420.0 + 5000.0, -1747400.0)
    state, elev, reason = engine.evaluate_line_of_sight(
        target_lat_deg=-89.54,
        target_lon_deg=129.78,
        target_elevation_m=100.0,
        spacecraft_pos_m=r_sc,
        elevation_grid=grid,
        grid_resolution_m=10.0,  # 50m total size; ray immediately leaves grid
        grid_origin_x_m=0.0,
        grid_origin_y_m=0.0,
    )
    # Even though elevation angle > 2 deg, traverses un-surveyed relief -> UNKNOWN
    assert state == VisibilityState.UNKNOWN
    assert "terrain coverage" in reason or "incomplete" in reason or "NoData" in reason


# ---------------------------------------------------------------------------
# Finding 5: Operational Windows Tri-State Preservation & Denominator Integrity
# ---------------------------------------------------------------------------
def test_forensic_finding_5_operational_windows_preserves_indeterminate() -> None:
    """Preserves UNKNOWN states and distinguishes INDETERMINATE from VIOLATION."""
    windows_engine = OperationalWindowsEngine()

    traj_states = [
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
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_FORENSIC_5",
        source_description="Test path",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(traj_states),
        start_epoch_utc=traj_states[0].epoch_utc,
        end_epoch_utc=traj_states[1].epoch_utc,
        start_epoch_et=traj_states[0].epoch_et,
        end_epoch_et=traj_states[1].epoch_et,
    )
    config = MissionConfiguration(
        mission_id="MISSION_FORENSIC_5",
        mission_name="Forensic 5 Test",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:15:00Z",
        analysis_step_sec=900.0,
        spacecraft_trajectory=traj,
        constraints=(
            MissionConstraintConfig(
                constraint_id="MANDATORY_TARGET_VIS",
                constraint_type=MissionConstraintType.REQUIRE_TARGET_VISIBILITY,
                threshold_value=1.0,
                unit="boolean",
                is_mandatory=True,
            ),
        ),
    )

    # When visibility is UNKNOWN, verify that rejected intervals are marked INDETERMINATE_UNKNOWN
    from simulator.mission_design.contracts import (
        ApproachCorridorResult,
        CommunicationVisibilityResult,
        TargetVisibilityResult,
        VisibilityInterval,
    )

    corridor_res = ApproachCorridorResult(
        mission_id="MISSION_FORENSIC_5",
        corridor_length_m=5000.0,
        corridor_width_m=1000.0,
        spatial_coverage_fraction=1.0,
        unknown_terrain_encountered=False,
        segments=(),
    )
    target_vis_res = TargetVisibilityResult(
        mission_id="MISSION_FORENSIC_5",
        target_candidate_id="CAND",
        intervals=(
            VisibilityInterval(
                status=VisibilityState.UNKNOWN,
                start_epoch_utc="2026-11-13T00:00:00Z",
                end_epoch_utc="2026-11-13T00:15:00Z",
                duration_seconds=900.0,
                start_epoch_et=847843200.0,
                end_epoch_et=847844100.0,
                min_elevation_deg=15.0,
                max_elevation_deg=15.0,
                reason="Missing terrain relief coverage",
            ),
        ),
        total_clear_duration_sec=0.0,
        total_obstructed_duration_sec=0.0,
        total_unknown_duration_sec=900.0,
        fraction_clear=0.0,
    )
    comm_vis_res = (
        CommunicationVisibilityResult(
            mission_id="MISSION_FORENSIC_5",
            endpoint_id="EARTH",
            endpoint_name="Earth DSN",
            intervals=(),
            total_visible_duration_sec=900.0,
            total_occulted_duration_sec=0.0,
            total_unknown_duration_sec=0.0,
            visibility_percentage=100.0,
            unknown_percentage=0.0,
            longest_continuous_window_sec=900.0,
            ephemeris_model_used="SPICE_DE421",
        ),
    )

    windows_result = windows_engine.evaluate_operational_windows(
        config=config,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=comm_vis_res,
    )

    assert len(windows_result.candidate_windows) == 0
    assert len(windows_result.rejected_intervals) == 1
    rej = windows_result.rejected_intervals[0]
    assert "INDETERMINATE_UNKNOWN" in rej.trade_off_notes


# ---------------------------------------------------------------------------
# Finding 6: API Capabilities & Live Data Readiness Separation
# ---------------------------------------------------------------------------
def test_forensic_finding_6_api_capabilities_separation() -> None:
    """FastAPI capabilities endpoint separates installed code engines from live data readiness."""
    from fastapi.testclient import TestClient

    from simulator.api.main import app

    client = TestClient(app)
    response = client.get("/api/v1/missions/capabilities")
    assert response.status_code == 200
    data = response.json()

    assert "engines_installed" in data
    assert "live_data_readiness" in data
    assert "operational_capability_status" in data
    assert "ephemeris_model_default" in data

    # Verify engines are detected as installed
    assert data["engines_installed"]["mission_geometry"] is True
    assert data["engines_installed"]["approach_corridor"] is True
    assert data["engines_installed"]["target_visibility"] is True
    assert data["engines_installed"]["communication_visibility"] is True
    assert data["engines_installed"]["operational_windows"] is True

    # Verify live data readiness properties are reported
    readiness = data["live_data_readiness"]
    assert "spice_de421_staged" in readiness
    assert "lola_20m_dem_staged" in readiness


# ---------------------------------------------------------------------------
# Finding A: Illumination Constraint Consumes G5 Results & Fails Closed
# ---------------------------------------------------------------------------
def test_forensic_finding_a_illumination_constraint_handling() -> None:
    """Illumination constraint must consume G5 time-series and fail closed if unprovided."""
    from simulator.simulation.contracts import (
        ContinuousInterval,
        ContinuousIntervalType,
        SimulationProvenance,
        SunVisibilityStatus,
        TemporalIlluminationResult,
        TemporalIlluminationSample,
    )

    windows_engine = OperationalWindowsEngine()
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
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_ILLUM_TEST",
        source_description="Test path",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[1].epoch_et,
    )
    config = MissionConfiguration(
        mission_id="MISSION_ILLUM_TEST",
        mission_name="Illumination Test",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:15:00Z",
        analysis_step_sec=900.0,
        spacecraft_trajectory=traj,
        constraints=(
            MissionConstraintConfig(
                constraint_id="MANDATORY_ILLUM",
                constraint_type=MissionConstraintType.MIN_ILLUMINATION_DURATION,
                threshold_value=1.0,
                unit="boolean",
                is_mandatory=True,
            ),
        ),
    )

    from simulator.mission_design.contracts import (
        ApproachCorridorResult,
        CommunicationVisibilityResult,
        TargetVisibilityResult,
        VisibilityInterval,
    )

    corridor_res = ApproachCorridorResult(
        mission_id="MISSION_ILLUM_TEST",
        corridor_length_m=5000.0,
        corridor_width_m=1000.0,
        spatial_coverage_fraction=1.0,
        unknown_terrain_encountered=False,
        segments=(),
    )
    target_vis_res = TargetVisibilityResult(
        mission_id="MISSION_ILLUM_TEST",
        target_candidate_id="CAND",
        intervals=(
            VisibilityInterval(
                status=VisibilityState.CLEAR,
                start_epoch_utc="2026-11-13T00:00:00Z",
                end_epoch_utc="2026-11-13T00:15:00Z",
                duration_seconds=900.0,
                start_epoch_et=847843200.0,
                end_epoch_et=847844100.0,
                min_elevation_deg=20.0,
                max_elevation_deg=20.0,
                reason="Clear",
            ),
        ),
        total_clear_duration_sec=900.0,
        total_obstructed_duration_sec=0.0,
        total_unknown_duration_sec=0.0,
        fraction_clear=1.0,
    )
    comm_vis_res = (
        CommunicationVisibilityResult(
            mission_id="MISSION_ILLUM_TEST",
            endpoint_id="EARTH",
            endpoint_name="Earth DSN",
            intervals=(),
            total_visible_duration_sec=900.0,
            total_occulted_duration_sec=0.0,
            total_unknown_duration_sec=0.0,
            visibility_percentage=100.0,
            unknown_percentage=0.0,
            longest_continuous_window_sec=900.0,
            ephemeris_model_used="SPICE_DE421",
        ),
    )

    # 1. Unprovided G5 illumination: must fail closed as UNKNOWN
    res_unprovided = windows_engine.evaluate_operational_windows(
        config=config,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=comm_vis_res,
        illumination_result=None,
    )
    assert len(res_unprovided.candidate_windows) == 0
    assert len(res_unprovided.rejected_intervals) == 1
    assert "INDETERMINATE_UNKNOWN" in res_unprovided.rejected_intervals[0].trade_off_notes
    assert (
        res_unprovided.rejected_intervals[0].evaluated_constraints[0].status
        == ConstraintStatus.UNKNOWN
    )

    # 2. Shadowed G5 illumination: must fail as NOT_SATISFIED
    sim_prov = SimulationProvenance(
        terrain_dataset_id="LOLA_20M",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC",
        calculation_method="HORIZON_PROFILE",
    )
    illum_shadowed = TemporalIlluminationResult(
        observer_lat_deg=-89.54,
        observer_lon_deg=129.78,
        start_utc="2026-11-13T00:00:00Z",
        end_utc="2026-11-13T00:15:00Z",
        step_seconds=900.0,
        total_duration_seconds=900.0,
        sample_count=2,
        valid_sample_count=2,
        illuminated_sample_count=0,
        shadowed_sample_count=2,
        unknown_sample_count=0,
        illumination_percentage=0.0,
        shadow_percentage=100.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(
            TemporalIlluminationSample(
                epoch_utc="2026-11-13T00:00:00Z",
                solar_elevation_deg=0.5,
                solar_azimuth_deg=45.0,
                horizon_elevation_deg=1.2,
                elevation_margin_deg=-0.7,
                status=SunVisibilityStatus.TERRAIN_SHADOWED,
                is_illuminated=False,
            ),
            TemporalIlluminationSample(
                epoch_utc="2026-11-13T00:15:00Z",
                solar_elevation_deg=0.5,
                solar_azimuth_deg=45.0,
                horizon_elevation_deg=1.2,
                elevation_margin_deg=-0.7,
                status=SunVisibilityStatus.TERRAIN_SHADOWED,
                is_illuminated=False,
            ),
        ),
        provenance=sim_prov,
    )
    res_shadowed = windows_engine.evaluate_operational_windows(
        config=config,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=comm_vis_res,
        illumination_result=illum_shadowed,
    )
    assert len(res_shadowed.candidate_windows) == 0
    assert len(res_shadowed.rejected_intervals) == 1
    assert "CONSTRAINT_VIOLATION" in res_shadowed.rejected_intervals[0].trade_off_notes
    assert (
        res_shadowed.rejected_intervals[0].evaluated_constraints[0].status
        == ConstraintStatus.NOT_SATISFIED
    )

    # 3. Illuminated G5 illumination: candidate window synthesized
    illum_lit = TemporalIlluminationResult(
        observer_lat_deg=-89.54,
        observer_lon_deg=129.78,
        start_utc="2026-11-13T00:00:00Z",
        end_utc="2026-11-13T00:15:00Z",
        step_seconds=900.0,
        total_duration_seconds=900.0,
        sample_count=2,
        valid_sample_count=2,
        illuminated_sample_count=2,
        shadowed_sample_count=0,
        unknown_sample_count=0,
        illumination_percentage=100.0,
        shadow_percentage=0.0,
        longest_continuous_daylight=ContinuousInterval(
            interval_type=ContinuousIntervalType.DAYLIGHT,
            start_utc="2026-11-13T00:00:00Z",
            end_utc="2026-11-13T00:15:00Z",
            duration_seconds=900.0,
            sample_count=2,
        ),
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(
            TemporalIlluminationSample(
                epoch_utc="2026-11-13T00:00:00Z",
                solar_elevation_deg=1.5,
                solar_azimuth_deg=45.0,
                horizon_elevation_deg=0.5,
                elevation_margin_deg=1.0,
                status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
                is_illuminated=True,
            ),
            TemporalIlluminationSample(
                epoch_utc="2026-11-13T00:15:00Z",
                solar_elevation_deg=1.5,
                solar_azimuth_deg=45.0,
                horizon_elevation_deg=0.5,
                elevation_margin_deg=1.0,
                status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
                is_illuminated=True,
            ),
        ),
        provenance=sim_prov,
    )
    res_lit = windows_engine.evaluate_operational_windows(
        config=config,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=comm_vis_res,
        illumination_result=illum_lit,
    )
    assert len(res_lit.candidate_windows) == 1
    assert res_lit.candidate_windows[0].is_fully_compliant is True


# ---------------------------------------------------------------------------
# Finding B: Frame Normalization Across Communication Geometry
# ---------------------------------------------------------------------------
def test_forensic_finding_b_communication_frame_normalization() -> None:
    """Spacecraft and endpoints in MOON_PA and J2000 are normalized to MOON_ME."""
    comm_engine = CommunicationVisibilityEngine()

    # Ground station declared with projected CRS must raise IncompatibleCoordinateFrameError
    gs_projected = CommunicationEndpointConfig(
        endpoint_id="GS_INVALID_PROJ",
        endpoint_type=CommunicationEndpointType.GROUND_STATION,
        name="Invalid Ground Station",
        fixed_position_m=(1000.0, 2000.0, 300.0),
        fixed_position_frame="IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC",  # type: ignore[arg-type]
    )
    with pytest.raises(IncompatibleCoordinateFrameError):
        comm_engine.get_endpoint_position_m(gs_projected, 847843200.0)

    # Ground station in MOON_ME returns directly
    gs_moon_me = CommunicationEndpointConfig(
        endpoint_id="GS_VALID_ME",
        endpoint_type=CommunicationEndpointType.GROUND_STATION,
        name="Valid Ground Station",
        fixed_position_m=(-13890.0, 11420.0, -1737400.0),
        fixed_position_frame=CoordinateFrame.MOON_ME,
    )
    pos = comm_engine.get_endpoint_position_m(gs_moon_me, 847843200.0)
    assert pos == (-13890.0, 11420.0, -1737400.0)

    # Trajectory in MOON_ME vs MOON_PA evaluates through evaluate_endpoint_visibility
    states_me = [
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
    ]
    traj_me = SpacecraftTrajectory(
        trajectory_id="TRAJ_ME",
        source_description="MOON_ME test",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states_me),
        start_epoch_utc=states_me[0].epoch_utc,
        end_epoch_utc=states_me[1].epoch_utc,
        start_epoch_et=states_me[0].epoch_et,
        end_epoch_et=states_me[1].epoch_et,
    )
    config_me = MissionConfiguration(
        mission_id="MISSION_ME",
        mission_name="MOON_ME Mission",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:15:00Z",
        analysis_step_sec=900.0,
        spacecraft_trajectory=traj_me,
    )
    res_me = comm_engine.evaluate_endpoint_visibility(config_me, gs_moon_me)
    assert res_me.endpoint_id == "GS_VALID_ME"
    assert len(res_me.intervals) >= 1

    # Trajectory in MOON_PA
    states_pa = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-25000.0, 20000.0, -1837400.0),
            velocity_mps=(40.0, 10.0, 100.0),
            frame=CoordinateFrame.MOON_PA,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:15:00Z",
            epoch_et=847844100.0,
            position_m=(-18000.0, 15000.0, -1787400.0),
            velocity_mps=(30.0, 10.0, 80.0),
            frame=CoordinateFrame.MOON_PA,
        ),
    ]
    traj_pa = SpacecraftTrajectory(
        trajectory_id="TRAJ_PA",
        source_description="MOON_PA test",
        frame=CoordinateFrame.MOON_PA,
        states=tuple(states_pa),
        start_epoch_utc=states_pa[0].epoch_utc,
        end_epoch_utc=states_pa[1].epoch_utc,
        start_epoch_et=states_pa[0].epoch_et,
        end_epoch_et=states_pa[1].epoch_et,
    )
    config_pa = MissionConfiguration(
        mission_id="MISSION_PA",
        mission_name="MOON_PA Mission",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:15:00Z",
        analysis_step_sec=900.0,
        spacecraft_trajectory=traj_pa,
    )

    # Trajectory in J2000
    states_j2000 = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-25000.0, 20000.0, -1837400.0),
            velocity_mps=(40.0, 10.0, 100.0),
            frame=CoordinateFrame.J2000,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:15:00Z",
            epoch_et=847844100.0,
            position_m=(-18000.0, 15000.0, -1787400.0),
            velocity_mps=(30.0, 10.0, 80.0),
            frame=CoordinateFrame.J2000,
        ),
    ]
    traj_j2000 = SpacecraftTrajectory(
        trajectory_id="TRAJ_J2000",
        source_description="J2000 test",
        frame=CoordinateFrame.J2000,
        states=tuple(states_j2000),
        start_epoch_utc=states_j2000[0].epoch_utc,
        end_epoch_utc=states_j2000[1].epoch_utc,
        start_epoch_et=states_j2000[0].epoch_et,
        end_epoch_et=states_j2000[1].epoch_et,
    )
    config_j2000 = MissionConfiguration(
        mission_id="MISSION_J2000",
        mission_name="J2000 Mission",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:15:00Z",
        analysis_step_sec=900.0,
        spacecraft_trajectory=traj_j2000,
    )

    # Ground station in MOON_PA
    gs_pa = CommunicationEndpointConfig(
        endpoint_id="GS_VALID_PA",
        endpoint_type=CommunicationEndpointType.GROUND_STATION,
        name="Valid PA Ground Station",
        fixed_position_m=(-13890.0, 11420.0, -1737400.0),
        fixed_position_frame=CoordinateFrame.MOON_PA,
    )

    # 1. When SPICE frame kernels are unstaged, non-MOON_ME frames fail closed
    with patch("simulator.geometry.spice.manager.are_canonical_kernels_staged", return_value=False):
        with pytest.raises(IncompatibleCoordinateFrameError) as exc_info:
            comm_engine.evaluate_endpoint_visibility(config_pa, gs_moon_me)
        assert "without active SPICE frame kernels staged" in str(exc_info.value)

        with pytest.raises(IncompatibleCoordinateFrameError) as exc_info:
            comm_engine.get_endpoint_position_m(gs_pa, 847843200.0)
        assert "without active SPICE frame kernels staged" in str(exc_info.value)

    # 2. When SPICE frame kernels are staged, MOON_PA and J2000 are normalized to MOON_ME
    with (
        patch("simulator.geometry.spice.manager.are_canonical_kernels_staged", return_value=True),
        patch("simulator.geometry.spice.manager.KernelManager.load_kernels"),
        patch(
            "simulator.geometry.frames.transform.transform_position_vector",
            side_effect=lambda vec, **kw: vec,
        ),
    ):
        res_pa = comm_engine.evaluate_endpoint_visibility(config_pa, gs_moon_me)
        assert res_pa.endpoint_id == "GS_VALID_ME"
        assert len(res_pa.intervals) >= 1

        res_j2000 = comm_engine.evaluate_endpoint_visibility(config_j2000, gs_moon_me)
        assert res_j2000.endpoint_id == "GS_VALID_ME"
        assert len(res_j2000.intervals) >= 1

        pos_pa = comm_engine.get_endpoint_position_m(gs_pa, 847843200.0)
        assert len(pos_pa) == 3


# ---------------------------------------------------------------------------
# Finding C: Comprehensive Provenance Input Binding & Digest Invariants
# ---------------------------------------------------------------------------
def test_forensic_finding_c_provenance_digest_completeness() -> None:
    """Digest must bind all scientific inputs; changing inputs alters digest, timestamp does not."""
    service = MissionDesignService()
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
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_BASE",
        source_description="Baseline path",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[1].epoch_et,
    )
    base_config = MissionConfiguration(
        mission_id="MISSION_BASE",
        mission_name="Baseline Mission",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:15:00Z",
        analysis_step_sec=900.0,
        spacecraft_trajectory=traj,
        corridor_width_m=1000.0,
        corridor_sampling_step_m=100.0,
    )

    grid1 = np.full((50, 50), 1000.0, dtype=float)
    res_base = service.analyze_mission(
        base_config,
        elevation_grid=grid1,
        grid_resolution_m=20.0,
        grid_origin_x_m=0.0,
        grid_origin_y_m=0.0,
        computation_timestamp_utc="2026-11-13T00:00:00Z",
    )

    # 1. Changing ONLY the computation timestamp must yield identical bitwise digest
    res_time_diff = service.analyze_mission(
        base_config,
        elevation_grid=grid1,
        grid_resolution_m=20.0,
        grid_origin_x_m=0.0,
        grid_origin_y_m=0.0,
        computation_timestamp_utc="2026-11-13T12:34:56Z",
    )
    assert res_base.provenance.sha256_digest == res_time_diff.provenance.sha256_digest

    # 2. Changing grid resolution must alter digest
    res_res_diff = service.analyze_mission(
        base_config,
        elevation_grid=grid1,
        grid_resolution_m=40.0,
        grid_origin_x_m=0.0,
        grid_origin_y_m=0.0,
        computation_timestamp_utc="2026-11-13T00:00:00Z",
    )
    assert res_base.provenance.sha256_digest != res_res_diff.provenance.sha256_digest

    # 3. Changing grid origin must alter digest
    res_orig_diff = service.analyze_mission(
        base_config,
        elevation_grid=grid1,
        grid_resolution_m=20.0,
        grid_origin_x_m=500.0,
        grid_origin_y_m=0.0,
        computation_timestamp_utc="2026-11-13T00:00:00Z",
    )
    assert res_base.provenance.sha256_digest != res_orig_diff.provenance.sha256_digest

    # 4. Missing DEM must produce MISSING_EMPIRICAL_DEM_FAIL_CLOSED marker and alter digest
    res_no_dem = service.analyze_mission(
        base_config,
        elevation_grid=None,
        computation_timestamp_utc="2026-11-13T00:00:00Z",
    )
    assert res_base.provenance.sha256_digest != res_no_dem.provenance.sha256_digest
    assert res_no_dem.provenance.terrain_source_used == "NONE_UNPROVIDED"


# ---------------------------------------------------------------------------
# Additional Verification: Temporal Sampling & Boundary Invariants
# ---------------------------------------------------------------------------
def test_forensic_temporal_sampling_boundary_invariants() -> None:
    """Verifies exact interval coverage, partial steps, and single-sample window invariants."""
    windows_engine = OperationalWindowsEngine()
    states = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(-25000.0, 20000.0, -1837400.0),
            velocity_mps=(40.0, 10.0, 100.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:16:40Z",
            epoch_et=847844200.0,  # 1000 seconds total interval
            position_m=(-18000.0, 15000.0, -1787400.0),
            velocity_mps=(30.0, 10.0, 80.0),
            frame=CoordinateFrame.MOON_ME,
        ),
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_BOUNDS",
        source_description="Boundary test",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[1].epoch_et,
    )

    from simulator.mission_design.contracts import (
        ApproachCorridorResult,
        CommunicationVisibilityInterval,
        CommunicationVisibilityResult,
        TargetVisibilityResult,
        VisibilityInterval,
    )

    corridor_res = ApproachCorridorResult(
        mission_id="MISSION_BOUNDS",
        corridor_length_m=5000.0,
        corridor_width_m=1000.0,
        spatial_coverage_fraction=1.0,
        unknown_terrain_encountered=False,
        segments=(),
    )
    target_vis_res = TargetVisibilityResult(
        mission_id="MISSION_BOUNDS",
        target_candidate_id="CAND",
        intervals=(
            VisibilityInterval(
                status=VisibilityState.CLEAR,
                start_epoch_utc=states[0].epoch_utc,
                end_epoch_utc=states[1].epoch_utc,
                duration_seconds=1000.0,
                start_epoch_et=states[0].epoch_et,
                end_epoch_et=states[1].epoch_et,
                min_elevation_deg=20.0,
                max_elevation_deg=20.0,
                reason="Clear",
            ),
        ),
        total_clear_duration_sec=1000.0,
        total_obstructed_duration_sec=0.0,
        total_unknown_duration_sec=0.0,
        fraction_clear=1.0,
    )
    comm_vis_res = (
        CommunicationVisibilityResult(
            mission_id="MISSION_BOUNDS",
            endpoint_id="EARTH",
            endpoint_name="Earth DSN",
            intervals=(
                CommunicationVisibilityInterval(
                    endpoint_id="EARTH",
                    status=VisibilityState.CLEAR,
                    start_epoch_utc=states[0].epoch_utc,
                    end_epoch_utc=states[1].epoch_utc,
                    duration_seconds=1000.0,
                    start_epoch_et=states[0].epoch_et,
                    end_epoch_et=states[1].epoch_et,
                    min_elevation_deg=45.0,
                    max_elevation_deg=45.0,
                    reason="Clear link",
                ),
            ),
            total_visible_duration_sec=1000.0,
            total_occulted_duration_sec=0.0,
            total_unknown_duration_sec=0.0,
            visibility_percentage=100.0,
            unknown_percentage=0.0,
            longest_continuous_window_sec=1000.0,
            ephemeris_model_used="SPICE_DE421",
        ),
    )

    # 1. Partial sampling step: step_sec = 300s, total = 1000s
    # Samples: 0, 300, 600, 900, 1000s (final step covers remainder exactly)
    config_partial = MissionConfiguration(
        mission_id="MISSION_BOUNDS",
        mission_name="Partial Step Mission",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc=states[0].epoch_utc,
        analysis_start_utc=states[0].epoch_utc,
        analysis_end_utc=states[1].epoch_utc,
        analysis_step_sec=300.0,
        spacecraft_trajectory=traj,
    )
    res_partial = windows_engine.evaluate_operational_windows(
        config=config_partial,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=comm_vis_res,
    )
    assert len(res_partial.candidate_windows) == 1
    win = res_partial.candidate_windows[0]
    # Exact start and end bounds must be preserved
    assert win.start_epoch_utc == states[0].epoch_utc
    assert win.end_epoch_utc == states[1].epoch_utc
    assert win.duration_hours == round(1000.0 / 3600.0, 2)
    assert res_partial.analysis_interval_hours == round(1000.0 / 3600.0, 2)

    # 2. Single-sample interval: start_et == end_et
    states_single = [states[0], states[0]]
    traj_single = SpacecraftTrajectory(
        trajectory_id="TRAJ_SINGLE",
        source_description="Single-sample",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states_single),
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[0].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[0].epoch_et,
    )
    config_single = MissionConfiguration(
        mission_id="MISSION_SINGLE",
        mission_name="Single Sample Mission",
        target_candidate_id="CAND",
        target_latitude_deg=-89.54,
        target_longitude_deg=129.78,
        target_elevation_m=1180.0,
        target_polar_stereo_x_m=-13890.0,
        target_polar_stereo_y_m=11420.0,
        reference_epoch_utc=states[0].epoch_utc,
        analysis_start_utc=states[0].epoch_utc,
        analysis_end_utc=states[0].epoch_utc,
        analysis_step_sec=60.0,
        spacecraft_trajectory=traj_single,
    )
    res_single = windows_engine.evaluate_operational_windows(
        config=config_single,
        corridor_result=corridor_res,
        target_vis_result=target_vis_res,
        comm_results=comm_vis_res,
    )
    assert len(res_single.candidate_windows) == 1
    assert res_single.candidate_windows[0].duration_hours == 0.0
    assert res_single.candidate_windows[0].start_epoch_utc == states[0].epoch_utc
    assert res_single.candidate_windows[0].end_epoch_utc == states[0].epoch_utc
