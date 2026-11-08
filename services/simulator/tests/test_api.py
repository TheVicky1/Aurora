import pytest
from fastapi.testclient import TestClient

from simulator.api.main import app


def test_health_is_available() -> None:
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_capabilities_do_not_claim_unavailable_science() -> None:
    response = TestClient(app).get("/api/v1/capabilities")
    assert response.status_code == 200
    assert response.json()["spice_ephemeris"] is False


def test_simulation_returns_typed_capability_unavailable_response() -> None:
    response = TestClient(app).post(
        "/api/v1/simulations",
        json={
            "coordinate": {
                "latitude_deg": -89.5,
                "longitude_deg": 45.0,
                "height_m": 2.0,
                "frame": "MOON_ME",
            },
            "start_time_utc": "2026-11-13T01:30:00Z",
            "mission": {"id": "short_lander", "duration_hours": 24.0},
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "capability_unavailable"


def test_simulation_rejects_non_utc_timestamp_before_availability_check() -> None:
    response = TestClient(app).post(
        "/api/v1/simulations",
        json={
            "coordinate": {"latitude_deg": -89.5, "longitude_deg": 45.0},
            "start_time_utc": "2026-11-12T20:30:00-05:00",
            "mission": {"id": "short_lander", "duration_hours": 24.0},
        },
    )

    assert response.status_code == 422
    assert "must be expressed in UTC" in response.text


def test_simulation_rejects_a_numeric_timestamp_string_before_availability_check() -> None:
    response = TestClient(app).post(
        "/api/v1/simulations",
        json={
            "coordinate": {"latitude_deg": -89.5, "longitude_deg": 45.0},
            "start_time_utc": "1654646400",
            "mission": {"id": "short_lander", "duration_hours": 24.0},
        },
    )

    assert response.status_code == 422
    assert "must be an ISO 8601 UTC timestamp" in response.text


@pytest.mark.parametrize("latitude", [True, "-89.5"])
def test_simulation_rejects_json_values_outside_the_public_schema(latitude: object) -> None:
    response = TestClient(app).post(
        "/api/v1/simulations",
        json={
            "coordinate": {"latitude_deg": latitude, "longitude_deg": 45.0},
            "start_time_utc": "2026-11-13T01:30:00Z",
            "mission": {"id": "short_lander", "duration_hours": 24.0},
        },
    )

    assert response.status_code == 422


def test_simulation_rejects_unknown_request_keys() -> None:
    response = TestClient(app).post(
        "/api/v1/simulations",
        json={
            "coordinate": {"latitude_deg": -89.5, "longitude_deg": 45.0},
            "start_time_utc": "2026-11-13T01:30:00Z",
            "mission": {"id": "short_lander", "duration_hours": 24.0},
            "unreviewed_client_value": True,
        },
    )

    assert response.status_code == 422


def test_openapi_documents_the_capability_unavailable_payload() -> None:
    schema = TestClient(app).get("/openapi.json").json()
    response_schema = schema["paths"]["/api/v1/simulations"]["post"]["responses"]["503"]

    assert response_schema["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/CapabilityUnavailableResponse"
    }
