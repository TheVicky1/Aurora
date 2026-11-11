"""Tests for the generated client contract boundary."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from simulator.contract_export import (
    CONTRACT_SCHEMA_ID,
    CONTRACT_SCHEMA_VERSION,
    build_public_api_contract_schema,
)
from simulator.contracts import (
    CapabilityResponse,
    CapabilityUnavailableResponse,
    CelestialPosition,
    HealthResponse,
    HorizonProfile,
    LunarCoordinate,
    SimulationConfiguration,
    SimulationRequest,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = REPOSITORY_ROOT / "packages" / "shared-contracts" / "simulator-api-v1.schema.json"
FIXTURE_DIRECTORY = REPOSITORY_ROOT / "packages" / "shared-contracts" / "fixtures"
TYPESCRIPT_FIXTURE_PATH = (
    REPOSITORY_ROOT
    / "packages"
    / "shared-contracts"
    / "consumer-fixtures"
    / "simulator-contract.fixture.ts"
)


def test_committed_schema_matches_canonical_contract_models() -> None:
    assert json.loads(SCHEMA_PATH.read_text(encoding="utf-8")) == build_public_api_contract_schema()


def test_schema_has_a_stable_identity_version_and_public_models() -> None:
    schema = build_public_api_contract_schema()
    assert schema["$id"] == CONTRACT_SCHEMA_ID
    assert schema["x-contract-version"] == CONTRACT_SCHEMA_VERSION
    assert set(schema["properties"]) == {
        "capability_response",
        "capability_unavailable_response",
        "health_response",
        "simulation_request",
        "simulation_result",
    }
    assert schema["$defs"]["SimulationRequest-Input"]["additionalProperties"] is False
    assert schema["$defs"]["LunarCoordinate-Input"]["additionalProperties"] is False


def test_schema_distinguishes_optional_request_defaults_from_required_response_defaults() -> None:
    schema = build_public_api_contract_schema()
    definitions = schema["$defs"]

    assert "configuration" not in definitions["SimulationRequest-Input"]["required"]
    assert "height_m" not in definitions["LunarCoordinate-Input"].get("required", [])
    assert "elevation_datum_m" not in definitions["LunarCoordinate-Input"].get("required", [])
    assert {"status", "service", "version"} <= set(definitions["HealthResponse"]["required"])
    assert {"simulation_id", "status"} <= set(definitions["SimulationResult"]["required"])
    assert {"elevation_datum_m", "height_m", "frame"} <= set(
        definitions["LunarCoordinate-Output"]["required"]
    )


def test_schema_restricts_client_timestamp_strings_to_utc_suffixes() -> None:
    schema = build_public_api_contract_schema()
    timestamp = schema["$defs"]["SimulationRequest-Input"]["properties"]["start_time_utc"]
    assert timestamp["pattern"] == r"(?:Z|\+00:00)$"


def test_consumer_fixtures_validate_against_the_canonical_models() -> None:
    request = json.loads((FIXTURE_DIRECTORY / "simulation-request.valid.json").read_text())
    capabilities = json.loads((FIXTURE_DIRECTORY / "capabilities.current.json").read_text())
    unavailable = json.loads(
        (FIXTURE_DIRECTORY / "simulation-capability-unavailable.json").read_text()
    )

    assert SimulationRequest.model_validate(request).start_time_utc.tzinfo is not None
    assert CapabilityResponse.model_validate(capabilities).terrain_horizon is False
    assert (
        CapabilityUnavailableResponse.model_validate(unavailable).detail.code
        == "capability_unavailable"
    )


def test_typescript_fixture_references_the_generated_schema_without_copying_models() -> None:
    fixture = TYPESCRIPT_FIXTURE_PATH.read_text(encoding="utf-8")
    assert 'from "../simulator-api-v1.schema.json"' in fixture
    assert "interface " not in fixture
    assert "type " not in fixture


def test_utc_field_rejects_a_non_utc_offset() -> None:
    request = json.loads((FIXTURE_DIRECTORY / "simulation-request.valid.json").read_text())
    request["start_time_utc"] = "2026-11-12T20:30:00-05:00"
    with pytest.raises(ValidationError, match="must be expressed in UTC"):
        SimulationRequest.model_validate(request)


def test_utc_field_rejects_a_numeric_timestamp_string_before_availability_checks() -> None:
    request = json.loads((FIXTURE_DIRECTORY / "simulation-request.valid.json").read_text())
    request["start_time_utc"] = "1654646400"
    with pytest.raises(ValidationError, match="must be an ISO 8601 UTC timestamp"):
        SimulationRequest.model_validate(request)


def test_step_seconds_accepts_an_integral_json_number_without_coercing_other_types() -> None:
    assert SimulationConfiguration(step_seconds=300.0).step_seconds == 300
    for invalid_value in (True, "300", 300.5):
        with pytest.raises(ValidationError):
            SimulationConfiguration(step_seconds=invalid_value)


@pytest.mark.parametrize("invalid_value", [True, "-89.5", float("nan"), float("inf")])
def test_numeric_contract_fields_reject_coercion_and_non_finite_values(
    invalid_value: object,
) -> None:
    with pytest.raises(ValidationError):
        LunarCoordinate(latitude_deg=invalid_value, longitude_deg=45.0)


def test_contract_models_reject_unknown_fields() -> None:
    request = json.loads((FIXTURE_DIRECTORY / "simulation-request.valid.json").read_text())
    request["unreviewed_client_value"] = "must not be ignored"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        SimulationRequest.model_validate(request)


@pytest.mark.parametrize("invalid_value", [float("nan"), float("inf"), float("-inf")])
def test_future_numeric_result_models_reject_non_finite_values(invalid_value: float) -> None:
    with pytest.raises(ValidationError):
        CelestialPosition(
            body="SUN",
            azimuth_deg=invalid_value,
            elevation_deg=0.0,
            distance_km=149_600_000.0,
            epoch_utc=datetime(2026, 11, 13, 1, 30, tzinfo=UTC),
        )
    with pytest.raises(ValidationError):
        HorizonProfile(
            azimuth_step_deg=1.0,
            elevations_deg=[invalid_value],
            terrain_dataset_id="synthetic-only",
        )


def test_utc_field_preserves_a_utc_instant() -> None:
    request = json.loads((FIXTURE_DIRECTORY / "simulation-request.valid.json").read_text())
    parsed = SimulationRequest.model_validate(request)
    assert parsed.start_time_utc == datetime(2026, 11, 13, 1, 30, tzinfo=UTC)


def test_current_api_responses_have_canonical_models() -> None:
    assert HealthResponse(version="0.1.0").status == "ok"
    assert (
        CapabilityResponse(
            coordinate_validation=True,
            utc_validation=True,
            spice_ephemeris=False,
            terrain_horizon=False,
            reason="Not configured.",
        ).model_dump()["spice_ephemeris"]
        is False
    )
