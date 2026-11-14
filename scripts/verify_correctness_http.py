"""Local-only real HTTP smoke checks; no mocks, datasets, or production calls.

Run web on 127.0.0.1:3100 and simulator on 127.0.0.1:8100. The simulator
must have no approved kernel runtime for the expected fail-closed 503 check.
"""

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def request(origin, path, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    req = Request(
        origin + path, data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as error:
        response = error
    return response.status, json.load(response)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--web", default="http://127.0.0.1:3100")
    cli.add_argument("--backend", default="http://127.0.0.1:8100")
    cli.add_argument("--preflight-only", action="store_true", help="Verify simulator health and public G6 readiness.")
    args = cli.parse_args()
    web, backend = args.web, args.backend
    for origin in (web, backend):
        url = urlsplit(origin)
        if (
            url.scheme != "http"
            or url.hostname != "127.0.0.1"
            or url.username
            or url.password
            or url.path
            or url.query
            or url.fragment
            or not url.port
        ):
            cli.error("Use a loopback HTTP origin with an explicit port.")

    alpha = json.loads(
        (ROOT / "apps/web/src/lib/explorer/fixtures/synthetic-g6-http.json").read_text()
    )["cases"]["SYNTHETIC-G6-ALPHA"]
    try:
        assert request(backend, "/api/v1/health")[0] == 200, "FastAPI health"
        assert request(web, "/api/v1/health")[0] == 200, "Next.js proxy health"
        capability = "/api/v1/assessments/g6/capabilities"
        for origin in (backend, web):
            status, body = request(origin, capability)
            assert status == 200, f"{origin} G6 capabilities returned HTTP {status}"
            assert "SYNTHETIC-G6-ALPHA" in body["supported_candidate_ids"], f"{origin} fixture catalog"
        status, body = request(web, "/api/v1/assessments/g6/candidates/evaluate", alpha["request"])
        assert status == 200 and body == alpha["response"], "Next.js → FastAPI G6 fixture parity"
        status, preview = request(web, "/api/explorer/preview/SYNTHETIC-G6-ALPHA")
        assert status == 200, f"Alpha terrain preview returned HTTP {status}"
        assert preview["candidate_id"] == "SYNTHETIC-G6-ALPHA" and len(preview["terrain"]) == 20, "Alpha terrain grid"
    except (AssertionError, OSError, ValueError, KeyError, TypeError) as error:
        cli.exit(1, f"Preflight failed: {error}. Check the loaded revision, listening ports, and SIMULATOR_INTERNAL_ORIGIN.\n")
    if args.preflight_only:
        print("PASS: both services reachable, G6 capability available, deterministic assessment and Alpha terrain preview verified.")
        return

    fixture = json.loads(
        (
            ROOT / "apps/web/src/lib/explorer/fixtures/synthetic-m4-request.json"
        ).read_text()
    )
    for endpoint in ["analyze", "simulate"]:
        status, body = request(
            web, f"/api/missions/{endpoint}?candidateId=CANDIDATE_MALAPERT_PLATEAU_C"
        )
        assert status == 404 and "result" not in body, (status, body)
        status, body = request(
            web, f"/api/missions/{endpoint}?candidateId=CANDIDATE_SHACKLETON_PEAK_A"
        )
        assert status == 200 and body["capability_status"] == "BENCHMARK_ONLY"
        provenance = body["result"]["provenance"]
        assert (
            provenance.get("targetCandidateId") or provenance.get("g6CandidateId")
        ) == "CANDIDATE_SHACKLETON_PEAK_A"
    status, body = request(web, "/api/missions/analyze", fixture)
    assert status == 503 and body["error"] == "CAPABILITY_UNAVAILABLE" and "result" not in body
    status, body = request(backend, "/api/v1/missions/analyze", fixture)
    assert (
        status == 503 and body["detail"]["capability"] == "verified_utc_et_conversion"
    )
    invalid = {**fixture, "analysis_start_utc": "not-a-time"}
    assert request(backend, "/api/v1/missions/analyze", invalid)[0] == 422
    assert request(web, "/api/missions/analyze", invalid)[0] == 503
    assert (
        request(
            web,
            "/api/missions/simulate",
            {"landing_site": {"candidate_id": "CANDIDATE_MALAPERT_PLATEAU_C"}},
        )[0]
        == 503
    )
    # Existing M5 unit fixture, explicitly synthetic. A 200 UNKNOWN result is
    # contract/integration evidence, never proof of scientific feasibility.
    scenario = json.loads(
        (
            ROOT / "apps/web/src/lib/explorer/fixtures/synthetic-m5-scenario.json"
        ).read_text()
    )
    status, validation = request(
        backend, "/api/v1/simulation/scenarios/validate", scenario
    )
    assert status == 200 and validation["is_valid"] is True
    status, simulation = request(
        backend, "/api/v1/simulation/scenarios/simulate", scenario
    )
    assert status == 200 and simulation["feasibility_status"] == "UNKNOWN"
    assert (
        simulation["provenance"]["g6_candidate_id"]
        == scenario["landing_site"]["candidate_id"]
    )
    assert request(backend, "/api/v1/simulation/scenarios/validate", {})[0] == 422
    status, body = request(web, "/api/missions/simulate", scenario)
    assert status == 503 and body["error"] == "CAPABILITY_UNAVAILABLE" and "result" not in body
    for internal in (
        "/api/v1/missions/analyze",
        "/api/v1/simulation/scenarios/simulate",
        "/api/v1/simulation/scenarios/export/json",
        "/api/v1/simulation/scenarios/export/markdown",
        "/api/v1/assessments/g7/plan",
        "/api/v1/mobility/plan",
        "/api/v1/mobility/evaluate-route",
    ):
        assert request(web, internal, {})[0] == 404
    assert request(web, "/api/v1/health")[0] == 200
    assert request(web, "/api/v1/capabilities")[1]["terrain_horizon"] is False
    assert (
        request(web, "/api/missions/capabilities")[1]["m6_public_exposure_enforced"]
        is True
    )
    assert request(web, "/api/missions/export", {})[0] == 422
    planner = json.loads(
        (
            ROOT / "packages/shared-contracts/fixtures/simulation-request.valid.json"
        ).read_text()
    )
    status, response = request(web, "/api/v1/simulations", planner)
    assert status == 503 and response["detail"]["code"] == "capability_unavailable"
    assert request(backend, "/api/v1/mobility/capabilities")[0] == 200
    assert request(web, "/api/v1/mobility/capabilities")[0] == 404
    status, catalog = request(web, "/api/explorer/mobility")
    assert status == 200 and catalog["capability_status"] == "BENCHMARK_ONLY"
    assert "simulator_capabilities" not in catalog
    status, denial = request(web, "/api/explorer/mobility", {})
    assert status == 503 and denial["error"] == "CAPABILITY_UNAVAILABLE"
    print(
        "PASS: local HTTP checks; M6 egress governance, benchmark attribution, "
        "canonical validation and explicit unavailability; synthetic M5 remains UNKNOWN."
    )


if __name__ == "__main__":
    main()
