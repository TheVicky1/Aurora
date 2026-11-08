"""Deterministic JSON Schema export for non-Python simulator consumers."""

from typing import Any

from pydantic.json_schema import models_json_schema

from simulator.contracts import (
    CapabilityResponse,
    CapabilityUnavailableResponse,
    HealthResponse,
    SimulationRequest,
    SimulationResult,
)

CONTRACT_SCHEMA_ID = "https://alice-in-orbitland.dev/schemas/simulator-api-v1.json"
CONTRACT_SCHEMA_VERSION = 1

PUBLIC_API_CONTRACTS = (
    ("simulation_request", SimulationRequest, "validation"),
    ("simulation_result", SimulationResult, "serialization"),
    ("health_response", HealthResponse, "serialization"),
    ("capability_response", CapabilityResponse, "serialization"),
    ("capability_unavailable_response", CapabilityUnavailableResponse, "serialization"),
)


def build_public_api_contract_schema() -> dict[str, Any]:
    """Build the versioned schema bundle from canonical Pydantic models only."""
    model_schemas, shared_schema = models_json_schema(
        [(model, mode) for _, model, mode in PUBLIC_API_CONTRACTS],
        title="Alice In Orbitland Simulator API contract catalog",
        description=(
            "Catalog of canonical request and response contracts. Each top-level field names "
            "one HTTP payload model; the catalog itself is not sent over HTTP."
        ),
    )
    properties = {name: model_schemas[(model, mode)] for name, model, mode in PUBLIC_API_CONTRACTS}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": CONTRACT_SCHEMA_ID,
        "x-contract-version": CONTRACT_SCHEMA_VERSION,
        "title": "Alice In Orbitland Simulator API contract catalog",
        "description": (
            "Catalog of canonical request and response contracts. Each top-level field names "
            "one HTTP payload model; the catalog itself is not sent over HTTP."
        ),
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties),
        "$defs": shared_schema["$defs"],
    }
