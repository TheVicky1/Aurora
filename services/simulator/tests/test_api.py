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
