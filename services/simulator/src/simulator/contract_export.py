"""Deterministic JSON Schema export for non-Python simulator consumers."""

from typing import Any

from pydantic import ConfigDict

from simulator.contracts import (
    CapabilityResponse,
    CapabilityUnavailableResponse,
    ContractModel,
    HealthResponse,
    SimulationRequest,
    SimulationResult,
)

CONTRACT_SCHEMA_ID = "https://alice-in-orbitland.dev/schemas/simulator-api-v1.json"
CONTRACT_SCHEMA_VERSION = 1


class PublicApiContractCatalog(ContractModel):
    """Schema-only catalog; its fields are not a runtime API payload."""

    model_config = ConfigDict(
        title="Alice In Orbitland Simulator API contract catalog",
        extra="forbid",
        json_schema_extra={
            "description": (
                "Catalog of canonical request and response contracts. Each top-level field "
                "names one HTTP payload model; the catalog itself is not sent over HTTP."
            )
        },
    )

    simulation_request: SimulationRequest
    simulation_result: SimulationResult
    health_response: HealthResponse
    capability_response: CapabilityResponse
    capability_unavailable_response: CapabilityUnavailableResponse


def build_public_api_contract_schema() -> dict[str, Any]:
    """Build the versioned schema bundle from canonical Pydantic models only."""
    schema = PublicApiContractCatalog.model_json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": CONTRACT_SCHEMA_ID,
        "x-contract-version": CONTRACT_SCHEMA_VERSION,
        **schema,
    }
