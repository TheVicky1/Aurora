"""Unit and integration tests for the FastAPI Gate G7 Surface Mobility API endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from simulator.api.main import app
from simulator.mobility.contracts.models import (
    RouteFeasibilityStatus,
)

client = TestClient(app)


def test_mobility_capabilities_endpoint() -> None:
    """Verify capabilities declaration, supported rover profiles, and physics constraints."""
    response = client.get("/api/v1/mobility/capabilities")
    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "ONLINE"
    assert body["service"] == "AURORA_SURFACE_MOBILITY"
    assert body["version"] == "AURORA-G7-ENGINE-V1.0.0"

    assert "STANDARD_POLAR_ROVER" in body["supported_rover_profile_ids"]
    assert "VIPER_CLASS_ROVER" in body["supported_rover_profile_ids"]
    assert "LIGHT_SCOUT_ROVER" in body["supported_rover_profile_ids"]

    physics = body["physics_model"]
    assert physics["gravitational_acceleration_m_s2"] == 1.62
    assert physics["dissipative_mechanical_braking"] is True
    assert physics["regenerative_braking"] is False
    assert physics["continuous_hotel_load"] is True
    assert physics["diagonal_corner_cutting_prevention"] is True

    assert "CANDIDATE_SHACKLETON_RIDGE_A" in body["supported_candidate_ids"]
    assert "CANDIDATE_HAWORTH_DEEP_PSR_D" in body["supported_candidate_ids"]


def test_mobility_plan_synthetic_benchmark_feasible() -> None:
    """Verify planning a multi-waypoint traverse across gentle ridge crest on benchmark terrain."""
    payload = {
        "mission_id": "MISSION_SHACKLETON_CREST_01",
        "candidate_id": "CANDIDATE_SHACKLETON_RIDGE_A",
        "rover_profile_id": "STANDARD_POLAR_ROVER",
        "waypoints": [
            {
                "waypoint_id": "WP_DEPARTURE",
                "label": "Lander Touchdown Site",
                "row": 30,
                "col": 10,
                "dwell_time_sec": 0.0,
                "scientific_value": 0.0,
                "is_mandatory": True,
            },
            {
                "waypoint_id": "WP_SCIENCE_01",
                "label": "Ridge Crest Sampling Target",
                "row": 30,
                "col": 35,
                "dwell_time_sec": 3600.0,  # 1 hour science dwell
                "scientific_value": 0.9,
                "is_mandatory": True,
            },
        ],
        "elevation_source": "SYNTHETIC_BENCHMARK",
        "solar_flux_w_m2": 1361.0,
        "initial_soc": 1.0,
        "unknown_policy": "FAIL_CLOSED",
        "apply_dilation": False,
        "max_search_seconds": 5.0,
    }

    response = client.post("/api/v1/mobility/plan", json=payload)
    assert response.status_code == 200
    body = response.json()

    assert body["execution_status"] == "COMPUTED_SYNTHETIC_BENCHMARK"
    assert body["candidate_id"] == "CANDIDATE_SHACKLETON_RIDGE_A"

    plan = body["plan"]
    assert plan["plan_id"] == "PLAN_MISSION_SHACKLETON_CREST_01"
    assert plan["rover_profile"]["profile_id"] in ("STANDARD_POLAR_ROVER", "ROVER_POLAR_STD_V1")

    primary = plan["primary_route"]
    assert primary["feasibility_status"] == RouteFeasibilityStatus.FEASIBLE
    assert primary["total_distance_m"] > 0.0
    assert primary["total_duration_sec"] > 0.0
    assert primary["total_energy_consumed_wh"] > 0.0

    schedule = plan["mission_schedule"]
    assert schedule["schedule_feasible"] is True
    assert len(schedule["legs"]) == 1
    assert schedule["final_soc"] > 0.20  # Safe battery reserve maintained

    prov = plan["provenance"]
    assert prov["terrain_dataset_id"] == "AURORA_SYNTHETIC_MOBILITY_BENCHMARK_V1"
    assert len(prov["sha256_digest"]) == 64


def test_mobility_plan_haworth_psr_obstacle_detection() -> None:
    """Verify Haworth Deep PSR candidate features steep walls and obstacle exclusion."""
    payload = {
        "mission_id": "MISSION_HAWORTH_COLD_TRAP",
        "candidate_id": "CANDIDATE_HAWORTH_DEEP_PSR_D",
        "rover_profile_id": "STANDARD_POLAR_ROVER",
        "waypoints": [
            {
                "waypoint_id": "WP_START",
                "label": "Crater Rim Descent Point",
                "row": 5,
                "col": 5,
                "dwell_time_sec": 0.0,
                "scientific_value": 0.0,
                "is_mandatory": True,
            },
            {
                "waypoint_id": "WP_FLOOR",
                "label": "Deep Floor Ice Target",
                "row": 25,
                "col": 25,
                "dwell_time_sec": 1800.0,
                "scientific_value": 1.0,
                "is_mandatory": True,
            },
        ],
        "elevation_source": "SYNTHETIC_BENCHMARK",
        "solar_flux_w_m2": 0.0,  # Zero sunlight inside cold trap
        "initial_soc": 0.5,
    }

    response = client.post("/api/v1/mobility/plan", json=payload)
    assert response.status_code == 200
    body = response.json()

    plan = body["plan"]
    obs = plan["obstacle_mask"]
    # The bowl crater walls exceed 20° slope and are excluded as obstacles
    assert obs["obstacle_cell_count"] > 0
    assert obs["obstacle_fraction"] > 0.0


def test_mobility_plan_rejects_single_waypoint() -> None:
    """At least 2 waypoints are required to form a traverse route."""
    payload = {
        "mission_id": "INVALID_SINGLE_WP",
        "waypoints": [
            {
                "waypoint_id": "WP_ONLY",
                "label": "Lone point",
                "row": 10,
                "col": 10,
            }
        ],
    }
    response = client.post("/api/v1/mobility/plan", json=payload)
    assert response.status_code == 422
    assert "at least 2 waypoints" in response.text


def test_mobility_plan_rejects_out_of_bounds_waypoint() -> None:
    """Waypoints outside the benchmark raster dimensions must fail validation."""
    payload = {
        "mission_id": "OOB_MISSION",
        "waypoints": [
            {"waypoint_id": "WP1", "label": "Origin", "row": 10, "col": 10},
            {"waypoint_id": "WP2", "label": "Out of Bounds", "row": 999, "col": 999},
        ],
        "elevation_source": "SYNTHETIC_BENCHMARK",
    }
    response = client.post("/api/v1/mobility/plan", json=payload)
    assert response.status_code == 422
    assert "exceeds benchmark grid bounds" in response.text


def test_mobility_plan_rejects_unknown_rover_profile() -> None:
    """Unknown rover profile IDs must fail closed with 422."""
    payload = {
        "mission_id": "UNKNOWN_ROVER",
        "rover_profile_id": "FICTIONAL_WARP_ROVER",
        "waypoints": [
            {"waypoint_id": "WP1", "label": "Origin", "row": 10, "col": 10},
            {"waypoint_id": "WP2", "label": "Goal", "row": 20, "col": 20},
        ],
    }
    response = client.post("/api/v1/mobility/plan", json=payload)
    assert response.status_code == 422
    assert "Unknown rover_profile_id" in response.text


def test_mobility_plan_rejects_empty_mission_id() -> None:
    """Empty or whitespace mission identifiers are forbidden."""
    payload = {
        "mission_id": "   ",
        "waypoints": [
            {"waypoint_id": "WP1", "label": "Origin", "row": 10, "col": 10},
            {"waypoint_id": "WP2", "label": "Goal", "row": 20, "col": 20},
        ],
    }
    response = client.post("/api/v1/mobility/plan", json=payload)
    assert response.status_code == 422


def test_mobility_evaluate_route_endpoint() -> None:
    """Verify route evaluation endpoint computes power and battery viability."""
    # First plan a valid route along the gentle ridge crest
    plan_payload = {
        "mission_id": "EVAL_MISSION",
        "waypoints": [
            {"waypoint_id": "WP1", "label": "A", "row": 30, "col": 10},
            {"waypoint_id": "WP2", "label": "B", "row": 30, "col": 30},
        ],
        "elevation_source": "SYNTHETIC_BENCHMARK",
    }
    plan_resp = client.post("/api/v1/mobility/plan", json=plan_payload)
    assert plan_resp.status_code == 200
    route = plan_resp.json()["plan"]["primary_route"]
    assert route["feasibility_status"] == RouteFeasibilityStatus.FEASIBLE

    # Evaluate the route
    eval_payload = {
        "route": route,
        "rover_profile_id": "STANDARD_POLAR_ROVER",
        "initial_soc": 1.0,
        "solar_flux_w_m2": 1361.0,
        "dwell_time_sec": 600.0,
    }
    eval_resp = client.post("/api/v1/mobility/evaluate-route", json=eval_payload)
    assert eval_resp.status_code == 200
    body = eval_resp.json()

    budget = body["energy_budget"]
    assert budget["initial_battery_wh"] == 1000.0
    assert budget["total_energy_consumed_wh"] > 0.0
    assert budget["is_budget_viable"] is True
    assert budget["final_soc"] > 0.20
