"""Unit tests for M4.4 Communication Visibility & Line of Sight Engine."""

import pytest

from simulator.mission_design import (
    CommunicationEndpointConfig,
    CommunicationEndpointType,
    CommunicationVisibilityEngine,
    CoordinateFrame,
    MissionConfiguration,
    SpacecraftStateVector,
    SpacecraftTrajectory,
    VisibilityState,
)


@pytest.fixture
def comm_engine() -> CommunicationVisibilityEngine:
    return CommunicationVisibilityEngine()


@pytest.fixture
def earth_endpoint() -> CommunicationEndpointConfig:
    return CommunicationEndpointConfig(
        endpoint_id="EARTH_DIRECT",
        endpoint_type=CommunicationEndpointType.EARTH,
        name="Earth Direct",
    )


def test_earth_position_resolution(
    comm_engine: CommunicationVisibilityEngine, earth_endpoint: CommunicationEndpointConfig
) -> None:
    # Epoch J2000
    pos = comm_engine.get_endpoint_position_m(earth_endpoint, 0.0)
    # Earth should be at +X in MOON_ME, distance ~384,400 km
    dist = (pos[0] ** 2 + pos[1] ** 2 + pos[2] ** 2) ** 0.5
    assert 350_000_000.0 <= dist <= 420_000_000.0
    assert pos[0] > 300_000_000.0  # Dominantly along +X axis towards Earth


def test_earth_facing_spacecraft_is_visible(
    comm_engine: CommunicationVisibilityEngine, earth_endpoint: CommunicationEndpointConfig
) -> None:
    # Spacecraft on near side (+X = +1800 km)
    sc_pos = (1_800_000.0, 0.0, 0.0)
    earth_pos = comm_engine.get_endpoint_position_m(earth_endpoint, 0.0)
    state, elev, reason = comm_engine.evaluate_link_visibility(sc_pos, earth_pos)
    assert state == VisibilityState.CLEAR


def test_far_side_spacecraft_is_occulted(
    comm_engine: CommunicationVisibilityEngine, earth_endpoint: CommunicationEndpointConfig
) -> None:
    # Spacecraft on far side (-X = -1800 km)
    sc_pos = (-1_800_000.0, 0.0, 0.0)
    earth_pos = comm_engine.get_endpoint_position_m(earth_endpoint, 0.0)
    state, elev, reason = comm_engine.evaluate_link_visibility(sc_pos, earth_pos)
    assert state == VisibilityState.OBSTRUCTED
    assert "occulted" in reason or "below local horizon" in reason


def test_communication_visibility_result(
    comm_engine: CommunicationVisibilityEngine, earth_endpoint: CommunicationEndpointConfig
) -> None:
    states = [
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:00:00Z",
            epoch_et=847843200.0,
            position_m=(1_800_000.0, 0.0, 0.0),  # Near side
            velocity_mps=(0.0, 100.0, 0.0),
            frame=CoordinateFrame.MOON_ME,
        ),
        SpacecraftStateVector(
            epoch_utc="2026-11-13T00:10:00Z",
            epoch_et=847843800.0,
            position_m=(1_800_000.0, 60_000.0, 0.0),
            velocity_mps=(0.0, 100.0, 0.0),
            frame=CoordinateFrame.MOON_ME,
        ),
    ]
    traj = SpacecraftTrajectory(
        trajectory_id="TRAJ_COMM_TEST",
        source_description="Comm Test",
        frame=CoordinateFrame.MOON_ME,
        states=tuple(states),
        interpolation_method="LINEAR",
        start_epoch_utc=states[0].epoch_utc,
        end_epoch_utc=states[-1].epoch_utc,
        start_epoch_et=states[0].epoch_et,
        end_epoch_et=states[-1].epoch_et,
    )
    config = MissionConfiguration(
        mission_id="MISSION_COMM_TEST",
        mission_name="Comm Test",
        target_candidate_id="CAND_01",
        target_latitude_deg=-85.0,
        target_longitude_deg=0.0,
        target_elevation_m=0.0,
        target_polar_stereo_x_m=0.0,
        target_polar_stereo_y_m=0.0,
        reference_epoch_utc="2026-11-13T00:00:00Z",
        analysis_start_utc="2026-11-13T00:00:00Z",
        analysis_end_utc="2026-11-13T00:10:00Z",
        analysis_step_sec=120.0,
        spacecraft_trajectory=traj,
        communication_endpoints=(earth_endpoint,),
    )
    result = comm_engine.evaluate_endpoint_visibility(config, earth_endpoint)
    assert result.endpoint_id == "EARTH_DIRECT"
    assert result.visibility_percentage == 100.0
    assert "Geometric line-of-sight analysis only" in result.disclaimer
