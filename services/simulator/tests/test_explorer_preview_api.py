from fastapi.testclient import TestClient

from simulator.api.main import app


def test_preview_keeps_terrain_visibility_and_traverse_bound_to_candidate() -> None:
    with TestClient(app) as client:
        base = "/api/v1/explorer/previews/"
        candidate = "CANDIDATE_SHACKLETON_PEAK_A"
        response = client.get(base + candidate)
        assert response.status_code == 200
        preview = response.json()
        assert preview["candidate_id"] == candidate
        assert preview["source"] == "SYNTHETIC_EXPLORER_PREVIEW"
        assert len(preview["terrain"]) == 20
        assert all(len(row) == 20 for row in preview["terrain"])
        assert preview["visibility"]["sun_fraction"] == 0.862
        assert preview["visibility"]["spatially_resolved"] is False
        route = preview["traverse"]
        assert route["status"] == "FEASIBLE"
        assert [route["path"][0], route["path"][-1]] == route["waypoints"]
        assert route["distance_m"] > 0
        assert route["energy_wh"] > 0

        haworth = client.get(base + "CANDIDATE_HAWORTH_DEEP_PSR_D").json()
        assert haworth["visibility"]["psr_candidate"] is True
        assert haworth["traverse"]["status"] == "INFEASIBLE_OBSTACLE"
        assert haworth["traverse"]["path"] == []

        alpha = client.get(base + "SYNTHETIC-G6-ALPHA").json()
        steep = client.get(base + "SYNTHETIC-G6-STEEP").json()
        assert len(alpha["terrain"]) == len(steep["terrain"]) == 20
        assert 0 < alpha["terrain"][0][-1] < steep["terrain"][0][-1]
        assert alpha["traverse"] is None

        no_data = client.get(base + "SYNTHETIC-G6-NODATA").json()
        assert no_data["terrain"] is None
        assert no_data["traverse"] is None
        assert client.get(base + "NOT_REGISTERED").status_code == 404
