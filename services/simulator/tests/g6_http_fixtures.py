"""Capture synthetic G6 payloads through the public FastAPI contract."""

from fastapi.testclient import TestClient

from simulator.api.g6 import CandidateAssessmentRequirements
from simulator.api.main import app


def assessment_http_fixtures() -> dict:
    with TestClient(app) as client:
        capabilities = client.get("/api/v1/assessments/g6/capabilities")
        capabilities.raise_for_status()
        cases = {}
        for candidate_id in capabilities.json()["supported_candidate_ids"]:
            request = {
                "candidate_id": candidate_id,
                "requirements": CandidateAssessmentRequirements().model_dump(mode="json"),
            }
            response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=request)
            response.raise_for_status()
            cases[candidate_id] = {"request": request, "response": response.json()}
        return {"capabilities": capabilities.json(), "cases": cases}
