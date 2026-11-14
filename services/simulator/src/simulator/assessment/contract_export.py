"""Deterministic frontend schemas for the G6 assessment domain and HTTP API."""

from typing import Any

from pydantic.json_schema import models_json_schema

from simulator.api.g6 import (
    G6CandidateAssessmentRequest,
    G6CandidateAssessmentResponse,
    G6CapabilitiesResponse,
)
from simulator.assessment.candidate.models import CandidateSite
from simulator.assessment.contracts import CandidateAssessmentResult
from simulator.assessment.mission.profile import MissionProfile

ASSESSMENT_SCHEMA_ID = "https://aurora.invalid/schemas/assessment-v1.json"
ASSESSMENT_SCHEMA_VERSION = 1
ASSESSMENT_MODELS = (
    ("candidate_site", CandidateSite, "validation"),
    ("mission_profile", MissionProfile, "validation"),
    ("candidate_assessment", CandidateAssessmentResult, "serialization"),
    ("g6_request", G6CandidateAssessmentRequest, "validation"),
    ("g6_response", G6CandidateAssessmentResponse, "serialization"),
    ("g6_capabilities", G6CapabilitiesResponse, "serialization"),
)


def build_assessment_schema() -> dict[str, Any]:
    """Derive the frontend catalog from the canonical domain and HTTP models."""
    schemas, shared = models_json_schema(
        [(model, mode) for _, model, mode in ASSESSMENT_MODELS],
        title="Aurora G6 assessment contracts",
    )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": ASSESSMENT_SCHEMA_ID,
        "x-contract-version": ASSESSMENT_SCHEMA_VERSION,
        "title": "AssessmentContractCatalog",
        "description": ("Canonical G6 assessment models and synthetic verification HTTP payloads."),
        "type": "object",
        "additionalProperties": False,
        "properties": {name: schemas[(model, mode)] for name, model, mode in ASSESSMENT_MODELS},
        "required": [name for name, _, _ in ASSESSMENT_MODELS],
        "$defs": shared["$defs"],
    }
