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
    CoordinateFrame,
    IncompatibleCoordinateFrameError,
    MissionConfiguration,
    MissionConstraintConfig,
    MissionConstraintType,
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
