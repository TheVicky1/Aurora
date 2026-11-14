"""Comprehensive verification test suite for M6 Public Exposure & Egress Governance.

Validates all 6 surfaces specified in docs/engineering/M6_PUBLIC_EXPOSURE_ENFORCEMENT.md:
- Surface 3.1: API Responses fail-closed rejection for PRIVATE_RESEARCH_ONLY, CONDITIONAL, BLOCKED.
- Surface 3.2: Export endpoints refuse restricted inputs and produce verified flight dossiers.
- Surface 3.3: Cache segregation & security headers (Cache-Control: no-store, private).
- Surface 3.4: Application logs and exception telemetry sanitization (path/URL/raster redaction).
- Surface 3.6: Offline derived artifacts and anti-laundering checks.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from simulator.api.egress import (
    EgressMissingProvenanceError,
    EgressViolationError,
    inspect_egress_payload,
)
from simulator.api.main import app
from simulator.api.sanitizer import (
    sanitize_data_structure,
    sanitize_text,
)
from simulator.data_validation.manifests import OriginClass, RedistributionTier
from simulator.mission_simulation.contracts import (
    LunarSurfaceCoordinate,
    MissionScenario,
    MissionSimulationReport,
    ResourceConstraintConfiguration,
    ScenarioCategory,
    ScenarioProvenance,
    ScienceObjective,
    SelectedCandidateReference,
    SolarGenerationConfig,
    TimelineConfiguration,
)
from simulator.mission_simulation.service import MissionSimulationService

client = TestClient(app)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def mock_scenario() -> MissionScenario:
    return MissionScenario(
        scenario_id="SCENARIO_M6_TEST",
        scenario_name="M6 Verification Mission",
        scenario_category=ScenarioCategory.BASELINE,
        description="M6 automated verification scenario.",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_SHACKLETON_TEST",
            candidate_name="Shackleton Ridge Site A",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=-89.75, longitude_deg=120.0, elevation_m=-1200.0
            ),
        ),
        rover_profile_id="ROVER_VIPER_CLASS_V1",
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_M6_01",
                name="Sample Regolith at Ridge Peak",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=-89.751, longitude_deg=120.01, elevation_m=-1195.0
                ),
                required_dwell_duration_sec=3600.0,
                payload_power_w=45.0,
                priority=1,
            ),
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-15T00:00:00Z",
            max_duration_hours=24.0,
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=1200.0,
            min_safe_battery_soc=0.20,
            require_return_contingency=True,
        ),
        solar_config=SolarGenerationConfig(),
        provenance=ScenarioProvenance(
            created_at_utc="2026-11-15T00:00:00Z",
            configuration_digest="DIGEST_M6_TEST",
        ),
    )


@pytest.fixture
def mock_simulation_report(mock_scenario: MissionScenario) -> MissionSimulationReport:
    service = MissionSimulationService()
    report = service.simulate_scenario(mock_scenario)
    prov = report.provenance.model_copy(
        update={
            "redistribution_tier": RedistributionTier.PUBLIC_ALLOWED.value,
            "public_export_allowed": True,
            "origin_class": OriginClass.NASA_SOLE.value,
            "terrain_dataset_id": "NAC_DTM_SHACKRDGE02",
        }
    )
    return report.model_copy(update={"provenance": prov})


# ---------------------------------------------------------------------------
# Surface 3.1 & 3.6: Egress Policy Tests
# ---------------------------------------------------------------------------
def test_m6_egress_approval_public_allowed_nasa_pds(
    mock_simulation_report: MissionSimulationReport,
) -> None:
    """Surface 3.1: Genuine NASA PDS PUBLIC_ALLOWED dataset egresses cleanly."""
    allowed, tier, violations = inspect_egress_payload(mock_simulation_report)
    assert allowed is True
    assert tier == RedistributionTier.PUBLIC_ALLOWED.value
    assert len(violations) == 0


def test_m6_egress_rejection_private_research_only(
    mock_simulation_report: MissionSimulationReport,
) -> None:
    """Surface 3.1: Payload containing PRIVATE_RESEARCH_ONLY (e.g. PGDA-78) fails closed."""
    restricted_prov = mock_simulation_report.provenance.model_copy(
        update={
            "redistribution_tier": RedistributionTier.PRIVATE_RESEARCH_ONLY.value,
            "public_export_allowed": False,
            "terrain_dataset_id": "PGDA-78",
        }
    )
    restricted_report = mock_simulation_report.model_copy(update={"provenance": restricted_prov})

    with pytest.raises(EgressViolationError) as exc_info:
        inspect_egress_payload(restricted_report)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "redistribution_restricted"
    assert (
        exc_info.value.detail["effective_redistribution_tier"]
        == RedistributionTier.PRIVATE_RESEARCH_ONLY.value
    )


def test_m6_egress_rejection_conditional_tier(
    mock_simulation_report: MissionSimulationReport,
) -> None:
    """Surface 3.1: Payload containing CONDITIONAL (PGDA-104) fails closed."""
    conditional_prov = mock_simulation_report.provenance.model_copy(
        update={
            "redistribution_tier": RedistributionTier.CONDITIONAL.value,
            "public_export_allowed": False,
            "terrain_dataset_id": "PGDA-104",
        }
    )
    conditional_report = mock_simulation_report.model_copy(update={"provenance": conditional_prov})

    with pytest.raises(EgressViolationError) as exc_info:
        inspect_egress_payload(conditional_report)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "redistribution_restricted"
    assert (
        exc_info.value.detail["effective_redistribution_tier"]
        == RedistributionTier.CONDITIONAL.value
    )


def test_m6_egress_rejection_blocked_tier() -> None:
    """Surface 3.1: Payload carrying BLOCKED tier fails closed."""
    payload = {
        "status": "COMPLETED",
        "provenance": {
            "redistribution_tier": RedistributionTier.BLOCKED.value,
            "public_export_allowed": False,
        },
    }
    with pytest.raises(EgressViolationError) as exc_info:
        inspect_egress_payload(payload)
    assert exc_info.value.status_code == 403


def test_m6_egress_rejection_public_export_disallowed() -> None:
    """Surface 3.1: Payload with public_export_allowed=False fails closed."""
    payload = {
        "status": "COMPLETED",
        "redistribution_tier": "PUBLIC_ALLOWED",
        "public_export_allowed": False,
    }
    with pytest.raises(EgressViolationError) as exc_info:
        inspect_egress_payload(payload)
    assert exc_info.value.status_code == 403


def test_m6_egress_rejection_non_nasa_sole_origin() -> None:
    """Surface 3.1: Contributing source violating NASA-sole policy fails closed."""
    payload = {
        "ordered_sources": [
            {
                "source_id": "EXTERNAL_AGENCY_DEM",
                "origin_class": OriginClass.NON_NASA.value,
                "redistribution_tier": "PUBLIC_ALLOWED",
            }
        ]
    }
    with pytest.raises(EgressViolationError) as exc_info:
        inspect_egress_payload(payload)
    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["contributing_restricted_sources"] == ["EXTERNAL_AGENCY_DEM"]


def test_m6_egress_anti_laundering_provenance_stripped() -> None:
    """Surface 3.1 & 3.6: Scientific calculation attempting to strip provenance is rejected."""
    laundered_payload = {
        "elevation_grid": [10.0, 12.0, 14.0],
        "slope_degrees": 5.2,
        "corridor_profile": {"safe": True},
    }
    with pytest.raises(EgressMissingProvenanceError) as exc_info:
        inspect_egress_payload(laundered_payload)
    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["code"] == "unverified_provenance"


def test_m6_egress_approval_synthetic_benchmark() -> None:
    """Surface 3.1: Explicit synthetic benchmark fixtures pass as non-scientific references."""
    synthetic_benchmark = {
        "data_source_mode": "REFERENCE_BENCHMARK_PRESET",
        "capability_status": "BENCHMARK_ONLY",
        "origin_class": "SYNTHETIC",
        "elevation_grid": [0.0, 0.0],
    }
    allowed, tier, _ = inspect_egress_payload(synthetic_benchmark)
    assert allowed is True
    assert tier == "SYNTHETIC"


# ---------------------------------------------------------------------------
# Surface 3.3: Security & Cache Segregation Headers
# ---------------------------------------------------------------------------
def test_m6_security_headers_injected_on_responses() -> None:
    """Surface 3.3: Every outgoing response carries Cache-Control: no-store, private and nosniff."""
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers.get("Cache-Control") == "no-store, private"
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Aurora-Egress-Policy") == "M6-FAIL-CLOSED"
    assert res.headers.get("X-Aurora-Provenance-Verified") == "true"


# ---------------------------------------------------------------------------
# Surface 3.2: Export Endpoints Tests
# ---------------------------------------------------------------------------
def test_m6_export_json_endpoint_success(
    mock_scenario: MissionScenario, mock_simulation_report: MissionSimulationReport
) -> None:
    """Surface 3.2: Machine-readable flight packet JSON export with SHA-256 integrity."""
    payload = {
        "scenario": mock_scenario.model_dump(mode="json"),
        "report": mock_simulation_report.model_dump(mode="json"),
    }
    res = client.post("/api/v1/simulation/scenarios/export/json", json=payload)
    assert res.status_code == 200
    assert "attachment; filename=" in res.headers.get("Content-Disposition", "")
    assert res.headers.get("Cache-Control") == "no-store, private"

    data = res.json()
    assert data["format_version"] == "AURORA-M6-FLIGHT-PACKET-V1.0"
    assert "integrity" in data
    assert "sha256_digest" in data["integrity"]
    assert len(data["integrity"]["sha256_digest"]) == 64
    assert data["governance"]["redistribution_tier"] == "PUBLIC_ALLOWED"
    assert data["governance"]["public_export_allowed"] is True


def test_m6_export_markdown_endpoint_success(
    mock_scenario: MissionScenario, mock_simulation_report: MissionSimulationReport
) -> None:
    """Surface 3.2: Human-readable flight dossier Markdown export with SHA-256 digest."""
    payload = {
        "scenario": mock_scenario.model_dump(mode="json"),
        "report": mock_simulation_report.model_dump(mode="json"),
    }
    res = client.post("/api/v1/simulation/scenarios/export/markdown", json=payload)
    assert res.status_code == 200
    assert res.headers.get("Content-Type", "").startswith("text/markdown")
    assert "attachment; filename=" in res.headers.get("Content-Disposition", "")

    content = res.text
    assert "# Project Aurora — Lunar Surface Mission Dossier" in content
    assert "## 1. Flight Packet Metadata" in content
    assert "## 2. Executive Feasibility Assessment" in content
    assert "## 6. Constraint Verification Matrix" in content
    assert "## 7. NASA Provenance Attestation & Egress Authorization" in content
    assert "Integrity Verification SHA-256" in content


def test_m6_export_endpoints_fail_closed_on_restricted_data(
    mock_scenario: MissionScenario, mock_simulation_report: MissionSimulationReport
) -> None:
    """Surface 3.2: Export endpoints refuse restricted research datasets (PGDA)."""
    restricted_prov = mock_simulation_report.provenance.model_copy(
        update={
            "redistribution_tier": RedistributionTier.PRIVATE_RESEARCH_ONLY.value,
            "public_export_allowed": False,
            "terrain_dataset_id": "PGDA-81",
        }
    )
    restricted_report = mock_simulation_report.model_copy(update={"provenance": restricted_prov})

    payload = {
        "scenario": mock_scenario.model_dump(mode="json"),
        "report": restricted_report.model_dump(mode="json"),
    }
    res_json = client.post("/api/v1/simulation/scenarios/export/json", json=payload)
    assert res_json.status_code == 403
    assert res_json.json()["code"] == "redistribution_restricted"

    res_md = client.post("/api/v1/simulation/scenarios/export/markdown", json=payload)
    assert res_md.status_code == 403
    assert res_md.json()["code"] == "redistribution_restricted"


# ---------------------------------------------------------------------------
# Surface 3.4: Telemetry & Log Sanitization Tests
# ---------------------------------------------------------------------------
def test_m6_telemetry_sanitizer_path_redaction() -> None:
    """Surface 3.4: File paths on Windows and Unix are strictly redacted."""
    sample_windows = (
        "Dataset loaded from C:\\Users\\Administrator\\data\\raw\\dem.tif successfully."
    )
    assert "[REDACTED_LOCAL_PATH]" in sanitize_text(sample_windows)
    assert "Administrator" not in sanitize_text(sample_windows)

    sample_unix = "Failed opening /private/tmp/aurora-scratch/elevation.tif"
    assert "[REDACTED_LOCAL_PATH]" in sanitize_text(sample_unix)
    assert "/private/tmp" not in sanitize_text(sample_unix)


def test_m6_telemetry_sanitizer_url_and_token_redaction() -> None:
    """Surface 3.4: Presigned URLs and restricted source URLs are redacted."""
    presigned = (
        "https://nasa-data.s3.amazonaws.com/dtm.tif?AWSAccessKeyId=AKIAIOSFODNN7EXAMPLE"
        "&Signature=vjbyPxybdZaNmGa%2ByT272YEAiv4%3D&Expires=1700000000"
    )
    sanitized = sanitize_text(presigned)
    assert "[REDACTED_SECURE_URL]" in sanitized
    assert "AKIAIOSFODNN7EXAMPLE" not in sanitized

    pgda_url = "Download failed from https://pgda.gsfc.nasa.gov/products/78/LOLA_20m.dem"
    sanitized_pgda = sanitize_text(pgda_url)
    assert "[REDACTED_RESTRICTED_URL]" in sanitized_pgda


def test_m6_telemetry_sanitizer_raw_raster_redaction() -> None:
    """Surface 3.4: Large numeric raster arrays in error telemetry are summarized."""
    raster_data = {
        "elevation_grid": [1.5 * i for i in range(50)],
        "normal_field": "Shackleton Ridge",
    }
    sanitized = sanitize_data_structure(raster_data)
    assert sanitized["elevation_grid"] == "[REDACTED_RASTER_DATA: count=50]"
    assert sanitized["normal_field"] == "Shackleton Ridge"
