"""Integration tests for the fail-closed synthetic-only G6 HTTP boundary."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from simulator.api.g6 import (
    _SYNTHETIC_EVIDENCE,
    G6CandidateAssessmentRequest,
    G6CandidateAssessmentResponse,
    G6DataSourceMode,
    G6ExecutionStatus,
    G6ScientificValidity,
    evaluate_synthetic_g6,
)
from simulator.api.main import app

client = TestClient(app)


def _request(candidate_id: str = "SYNTHETIC-G6-ALPHA") -> dict[str, object]:
    return {
        "candidate_id": candidate_id,
        "requirements": {
            "max_slope_deg": 12.0,
            "max_roughness_m": 0.75,
            "min_illumination_fraction": 0.60,
            "max_continuous_darkness_seconds": 86_400.0,
            "min_terrain_coverage_fraction": 0.90,
            "min_illumination_coverage_fraction": 0.90,
        },
    }


def test_g6_capabilities_are_explicitly_synthetic_and_bounded() -> None:
    response = client.get("/api/v1/assessments/g6/capabilities")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "SYNTHETIC_VERIFICATION_ONLY"
    assert body["real_data_execution"] is False
    assert "earth_visibility_fraction" in body["unsupported_requirements"]
    assert "SYNTHETIC-G6-ALPHA" in body["supported_candidate_ids"]
    assert "CANDIDATE_SHACKLETON_PEAK_A" in body["supported_candidate_ids"]
    assert "CANDIDATE_MALAPERT_PLATEAU_C" in body["supported_candidate_ids"]
    assert "CANDIDATE_HAWORTH_DEEP_PSR_D" in body["supported_candidate_ids"]
    assert "CANDIDATE_AMUNDSEN_TERRACE_E" in body["supported_candidate_ids"]


def test_g6_evaluates_only_server_owned_candidate_evidence() -> None:
    response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=_request())

    assert response.status_code == 200
    body = response.json()
    assert body["candidate_id"] == "SYNTHETIC-G6-ALPHA"
    assert body["assessment"]["candidate_id"] == "SYNTHETIC-G6-ALPHA"
    assert body["execution_status"] == "COMPUTED_SYNTHETIC_VERIFICATION"
    assert body["scientific_validity"] == "SYNTHETIC_VERIFICATION_ONLY"
    dataset_id = body["assessment"]["provenance"]["terrain_dataset_id"]
    assert dataset_id == "AURORA_SYNTHETIC_G6_FIXTURE_V1"


def test_g6_request_threshold_changes_recompute_the_hard_constraint() -> None:
    payload = _request()
    payload["requirements"] = {**payload["requirements"], "max_slope_deg": 4.0}

    response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["assessment"]["outcome"] == "UNSUITABLE"
    assert body["assessment"]["suitability_score"] is None
    assert body["assessment"]["hard_constraints_passed"] is False


def test_g6_missing_terrain_is_insufficient_data_not_favorable() -> None:
    response = client.post(
        "/api/v1/assessments/g6/candidates/evaluate",
        json=_request("SYNTHETIC-G6-NODATA"),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["assessment"]["outcome"] == "INSUFFICIENT_DATA"
    assert body["assessment"]["suitability_score"] is None
    assert body["assessment"]["hard_constraints_passed"] is False


def test_g6_rejects_unknown_candidate_without_fallback() -> None:
    response = client.post(
        "/api/v1/assessments/g6/candidates/evaluate",
        json=_request("NOT-A-SERVER-OWNED-CANDIDATE"),
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "candidate_not_available"


def test_g6_rejects_unsupported_client_supplied_scientific_evidence() -> None:
    payload = _request()
    payload["location"] = {"latitude_deg": -89.8, "longitude_deg_east": 100.0}

    response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=payload)

    assert response.status_code == 422


def test_g6_rejects_invalid_thresholds() -> None:
    payload = _request()
    payload["requirements"] = {**payload["requirements"], "max_slope_deg": 0.0}

    response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=payload)

    assert response.status_code == 422


def test_g6_is_deterministic_for_identical_requests() -> None:
    first = client.post("/api/v1/assessments/g6/candidates/evaluate", json=_request())
    second = client.post("/api/v1/assessments/g6/candidates/evaluate", json=_request())

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


def test_g6_response_contract_rejects_candidate_identity_mismatch() -> None:
    response = evaluate_synthetic_g6(G6CandidateAssessmentRequest.model_validate(_request()))

    with pytest.raises(ValidationError, match="response candidate_id must match"):
        G6CandidateAssessmentResponse(
            execution_status=G6ExecutionStatus.COMPUTED_SYNTHETIC_VERIFICATION,
            scientific_validity=G6ScientificValidity.SYNTHETIC_VERIFICATION_ONLY,
            data_source_mode=G6DataSourceMode.SERVER_OWNED_SYNTHETIC_FIXTURE,
            candidate_id="SYNTHETIC-G6-STEEP",
            assessment=response.assessment,
            warnings=(),
        )


def test_g6_evaluates_canonical_shackleton_peak_a_passes_nominal_constraints() -> None:
    payload = {
        "candidate_id": "CANDIDATE_SHACKLETON_PEAK_A",
        "requirements": {
            "max_slope_deg": 10.0,
            "max_roughness_m": 0.50,
            "min_illumination_fraction": 0.70,
            "max_continuous_darkness_seconds": 86_400.0,
            "min_terrain_coverage_fraction": 0.90,
            "min_illumination_coverage_fraction": 0.90,
        },
    }
    response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["candidate_id"] == "CANDIDATE_SHACKLETON_PEAK_A"
    assert body["assessment"]["candidate_id"] == "CANDIDATE_SHACKLETON_PEAK_A"
    assert body["assessment"]["outcome"] == "SUITABLE"
    assert body["assessment"]["hard_constraints_passed"] is True
    assert body["assessment"]["suitability_score"] is not None
    assert body["assessment"]["suitability_score"] > 0.0


def test_g6_evaluates_canonical_haworth_psr_fails_hard_constraints_fail_closed() -> None:
    payload = {
        "candidate_id": "CANDIDATE_HAWORTH_DEEP_PSR_D",
        "requirements": {
            "max_slope_deg": 10.0,
            "max_roughness_m": 0.50,
            "min_illumination_fraction": 0.50,
            "max_continuous_darkness_seconds": 86_400.0,
            "min_terrain_coverage_fraction": 0.90,
            "min_illumination_coverage_fraction": 0.90,
        },
    }
    response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["candidate_id"] == "CANDIDATE_HAWORTH_DEEP_PSR_D"
    assert body["assessment"]["outcome"] == "UNSUITABLE"
    assert body["assessment"]["hard_constraints_passed"] is False
    assert body["assessment"]["suitability_score"] is None
    # Verify failed constraints include slope, illumination, and darkness
    failed_names = body["assessment"]["failed_constraints"]
    assert any("Slope" in msg for msg in failed_names)
    assert any("Illumination" in msg for msg in failed_names)


def test_g6_evaluates_canonical_amundsen_is_sensitive_to_slope_slider() -> None:
    # Passes at 12 deg slope
    pass_payload = {
        "candidate_id": "CANDIDATE_AMUNDSEN_TERRACE_E",
        "requirements": {
            "max_slope_deg": 12.0,
            "max_roughness_m": 0.50,
            "min_illumination_fraction": 0.60,
            "max_continuous_darkness_seconds": 150_000.0,
            "min_terrain_coverage_fraction": 0.90,
            "min_illumination_coverage_fraction": 0.90,
        },
    }
    resp_pass = client.post("/api/v1/assessments/g6/candidates/evaluate", json=pass_payload)
    assert resp_pass.status_code == 200
    assert resp_pass.json()["assessment"]["outcome"] == "SUITABLE"
    assert resp_pass.json()["assessment"]["hard_constraints_passed"] is True

    # Fails when slope is tightened to 5.0 deg (since Amundsen slope is 6.8 deg)
    fail_payload = {
        "candidate_id": "CANDIDATE_AMUNDSEN_TERRACE_E",
        "requirements": {
            "max_slope_deg": 5.0,
            "max_roughness_m": 0.50,
            "min_illumination_fraction": 0.60,
            "max_continuous_darkness_seconds": 150_000.0,
            "min_terrain_coverage_fraction": 0.90,
            "min_illumination_coverage_fraction": 0.90,
        },
    }
    resp_fail = client.post("/api/v1/assessments/g6/candidates/evaluate", json=fail_payload)
    assert resp_fail.status_code == 200
    assert resp_fail.json()["assessment"]["outcome"] == "UNSUITABLE"
    assert resp_fail.json()["assessment"]["hard_constraints_passed"] is False
    assert resp_fail.json()["assessment"]["suitability_score"] is None


def test_g6_evaluates_canonical_malapert_plateau_yields_high_suitability() -> None:
    payload = {
        "candidate_id": "CANDIDATE_MALAPERT_PLATEAU_C",
        "requirements": {
            "max_slope_deg": 10.0,
            "max_roughness_m": 0.50,
            "min_illumination_fraction": 0.70,
            "max_continuous_darkness_seconds": 86_400.0,
            "min_terrain_coverage_fraction": 0.90,
            "min_illumination_coverage_fraction": 0.90,
        },
    }
    response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["assessment"]["outcome"] == "SUITABLE"
    assert body["assessment"]["hard_constraints_passed"] is True
    assert body["assessment"]["suitability_score"] is not None
    assert body["assessment"]["suitability_score"] > 0.80


def test_g6_spatial_coverage_threshold_gates_scoring_without_changing_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    candidate_id = "SYNTHETIC-G6-ALPHA"
    evidence = _SYNTHETIC_EVIDENCE[candidate_id]
    assert evidence.terrain_statistics is not None
    terrain = evidence.terrain_statistics.model_copy(
        update={
            "valid_terrain_cells": 95,
            "missing_terrain_cells": 5,
            "terrain_coverage_fraction": 0.95,
        }
    )
    monkeypatch.setitem(
        _SYNTHETIC_EVIDENCE, candidate_id, replace(evidence, terrain_statistics=terrain)
    )
    for threshold in (0.95, 0.96):
        payload = _request()
        requirements = payload["requirements"]
        assert isinstance(requirements, dict)
        requirements["min_terrain_coverage_fraction"] = threshold
        response = client.post("/api/v1/assessments/g6/candidates/evaluate", json=payload)
        assert response.status_code == 200
        assessment = response.json()["assessment"]
        assert assessment["spatial_coverage_fraction"] == 0.95
        assert assessment["terrain_statistics"]["valid_terrain_cells"] == 95
        coverage = next(
            row
            for row in assessment["constraint_evaluations"]
            if row["constraint_id"] == "C_MIN_TERRAIN_COVERAGE"
        )
        assert coverage["threshold_value"] == threshold
        if threshold == 0.95:
            assert coverage["status"] == "PASSED"
            assert assessment["suitability_score"] is not None
        else:
            assert coverage["status"] == "UNKNOWN"
            assert assessment["outcome"] == "INSUFFICIENT_DATA"
            assert assessment["suitability_score"] is None
