"""API endpoint integration tests for M4 Mission Design services."""

import pytest
from fastapi.testclient import TestClient

from simulator.api.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def sample_config_dict() -> dict:
    states = [
        {
            "epoch_utc": "2026-11-13T00:00:00Z",
            "epoch_et": 847843200.0,
            "position_m": [-25000.0, 20000.0, -1837400.0],
            "velocity_mps": [40.0, 10.0, 100.0],
            "frame": "MOON_ME",
        },
        {
            "epoch_utc": "2026-11-13T00:15:00Z",
            "epoch_et": 847844100.0,
            "position_m": [-18000.0, 15000.0, -1787400.0],
            "velocity_mps": [30.0, 10.0, 80.0],
            "frame": "MOON_ME",
        },
        {
            "epoch_utc": "2026-11-13T00:30:00Z",
            "epoch_et": 847845000.0,
            "position_m": [-13890.0, 11420.0, -1747400.0],
            "velocity_mps": [15.0, 5.0, 40.0],
            "frame": "MOON_ME",
        },
    ]
    return {
        "mission_id": "API_TEST_MISSION",
        "mission_name": "API Test Mission",
        "target_candidate_id": "CAND_01",
        "target_latitude_deg": -89.54,
        "target_longitude_deg": 129.78,
        "target_elevation_m": 1180.0,
        "target_polar_stereo_x_m": -13890.0,
        "target_polar_stereo_y_m": 11420.0,
        "reference_epoch_utc": "2026-11-13T00:00:00Z",
        "analysis_start_utc": "2026-11-13T00:00:00Z",
        "analysis_end_utc": "2026-11-13T00:30:00Z",
        "analysis_step_sec": 300.0,
        "spacecraft_trajectory": {
            "trajectory_id": "TRAJ_API_TEST",
            "source_description": "API Test Trajectory",
            "frame": "MOON_ME",
            "states": states,
            "interpolation_method": "LINEAR",
            "start_epoch_utc": "2026-11-13T00:00:00Z",
            "end_epoch_utc": "2026-11-13T00:30:00Z",
            "start_epoch_et": 847843200.0,
            "end_epoch_et": 847845000.0,
        },
        "communication_endpoints": [],
        "constraints": [],
        "corridor_width_m": 1000.0,
        "corridor_sampling_step_m": 100.0,
    }


def test_api_mission_capabilities(client: TestClient) -> None:
    res = client.get("/api/v1/missions/capabilities")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ONLINE"
    assert data["capabilities"]["mission_geometry"] is True
    assert data["capabilities"]["approach_corridor"] is True
    assert data["capabilities"]["target_visibility"] is True
    assert data["capabilities"]["communication_visibility"] is True
    assert data["capabilities"]["operational_windows"] is True


def test_api_mission_analyze(client: TestClient, sample_config_dict: dict) -> None:
    res = client.post("/api/v1/missions/analyze", json=sample_config_dict)
    assert res.status_code == 200
    data = res.json()
    assert data["mission_id"] == "API_TEST_MISSION"
    assert "geometry" in data
    assert "approach_corridor" in data
    assert "target_visibility" in data
    assert "communication" in data
    assert "operational_windows" in data
    assert "provenance" in data
    assert len(data["provenance"]["sha256_digest"]) == 64


def test_api_mission_geometry(client: TestClient, sample_config_dict: dict) -> None:
    res = client.post("/api/v1/missions/geometry", json=sample_config_dict)
    assert res.status_code == 200
    data = res.json()
    assert data["mission_id"] == "API_TEST_MISSION"
    assert len(data["samples"]) >= 1


def test_api_mission_approach_corridor(client: TestClient, sample_config_dict: dict) -> None:
    res = client.post("/api/v1/missions/approach-corridor", json=sample_config_dict)
    assert res.status_code == 200
    data = res.json()
    assert data["corridor_width_m"] == 1000.0
    assert len(data["segments"]) == 2


def test_api_mission_operational_windows(client: TestClient, sample_config_dict: dict) -> None:
    res = client.post("/api/v1/missions/operational-windows", json=sample_config_dict)
    assert res.status_code == 200
    data = res.json()
    assert "candidate_windows" in data
    assert "rejected_intervals" in data
    combined = client.post("/api/v1/missions/analyze", json=sample_config_dict)
    assert combined.status_code == 200
    assert data == combined.json()["operational_windows"]


def test_api_mission_rejects_unbounded_corridor_sampling(
    client: TestClient, sample_config_dict: dict
) -> None:
    config = {**sample_config_dict, "corridor_sampling_step_m": 1e-6}
    res = client.post("/api/v1/missions/approach-corridor", json=config)
    assert res.status_code == 422
    assert "sampling budget" in res.json()["detail"]


def test_api_mission_validation_error(client: TestClient, sample_config_dict: dict) -> None:
    bad_dict = dict(sample_config_dict)
    bad_dict["target_latitude_deg"] = -199.0  # Invalid latitude
    res = client.post("/api/v1/missions/analyze", json=bad_dict)
    assert res.status_code in (422, 400)
