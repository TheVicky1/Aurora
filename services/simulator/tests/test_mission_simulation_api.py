"""Test suite for Gate M5 Mission Simulation FastAPI HTTP endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from simulator.api.main import app
from simulator.mission_simulation import (
    LunarSurfaceCoordinate,
    MissionScenario,
    ResourceConstraintConfiguration,
    ScenarioCategory,
    ScenarioProvenance,
    ScienceObjective,
    SelectedCandidateReference,
    SolarGenerationConfig,
    TimelineConfiguration,
)

client = TestClient(app)


@pytest.fixture
def api_test_scenario() -> MissionScenario:
    return MissionScenario(
        scenario_id="SCENARIO_API_TEST",
        scenario_name="API Test Exploration Scenario",
        scenario_category=ScenarioCategory.BASELINE,
        description="Scenario tested via HTTP API.",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_SHACKLETON",
            candidate_name="Shackleton Peak A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=-89.75,
                longitude_deg=120.0,
                elevation_m=1200.0,
            ),
        ),
        rover_profile_id="ROVER_VIPER_CLASS_V1",
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_API_01",
                name="Target 1",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=-89.755,
                    longitude_deg=120.05,
                    elevation_m=1210.0,
                ),
                required_dwell_duration_sec=1800.0,
                priority=1,
                require_illumination=True,
                require_communication=False,
                payload_power_w=30.0,
            ),
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T12:00:00Z",
            max_duration_hours=48.0,
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=2000.0,
            min_safe_battery_soc=0.20,
            require_return_contingency=True,
        ),
        solar_config=SolarGenerationConfig(),
        provenance=ScenarioProvenance(
            created_at_utc="2026-11-13T12:00:00Z",
            configuration_digest="DIGEST_API",
        ),
    )


def test_api_simulation_capabilities():
    """Verify GET /api/v1/simulation/scenarios/capabilities returns online status."""
    res = client.get("/api/v1/simulation/scenarios/capabilities")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ONLINE"
    assert data["service"] == "AURORA_MISSION_SIMULATION_SCENARIO_EVALUATION"
    assert "BASELINE" in data["supported_categories"]


def test_api_scenario_validation(api_test_scenario: MissionScenario):
    """Verify POST /api/v1/simulation/scenarios/validate."""
    payload = api_test_scenario.model_dump(mode="json")
    res = client.post("/api/v1/simulation/scenarios/validate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["is_valid"] is True
    assert len(data["errors"]) == 0


def test_api_scenario_simulate(api_test_scenario: MissionScenario):
    """Verify POST /api/v1/simulation/scenarios/simulate."""
    payload = api_test_scenario.model_dump(mode="json")
    res = client.post("/api/v1/simulation/scenarios/simulate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["simulation_id"].startswith("SIM_")
    # Unverified routes and unverified illumination conditions evaluate to UNKNOWN (fail-closed)
    assert data["feasibility_status"] == "UNKNOWN"
    assert len(data["timeline"]) >= 5
    assert data["resource_budget"]["initial_battery_wh"] == 2000.0
    assert len(data["provenance"]["sha256_digest"]) == 64


def test_api_scenario_compare(api_test_scenario: MissionScenario):
    """Verify POST /api/v1/simulation/scenarios/compare."""
    alt_scenario = api_test_scenario.model_copy(
        update={
            "scenario_id": "SCENARIO_API_ALT",
            "scenario_name": "API Alt Scenario",
            "scenario_category": ScenarioCategory.ALTERNATIVE_ROVER,
            "rover_profile_id": "ROVER_LIGHT_SCOUT_V1",
        }
    )
    payload = {
        "baseline": api_test_scenario.model_dump(mode="json"),
        "alternatives": [alt_scenario.model_dump(mode="json")],
    }
    res = client.post("/api/v1/simulation/scenarios/compare", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["baseline_scenario_id"] == "SCENARIO_API_TEST"
    assert len(data["scenarios"]) == 2
    assert "SCENARIO_API_ALT" in data["comparison_matrix"]["comparisons"]


def test_api_scenario_sensitivity(api_test_scenario: MissionScenario):
    """Verify POST /api/v1/simulation/scenarios/sensitivity."""
    payload = api_test_scenario.model_dump(mode="json")
    res = client.post("/api/v1/simulation/scenarios/sensitivity", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["scenario_id"] == "SCENARIO_API_TEST"
    assert len(data["tested_parameters"]) == 2
