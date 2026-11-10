"""Immutable internal candidate and validation-outcome contracts for M2.1."""

from __future__ import annotations

import unicodedata
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from simulator.contracts import LunarCoordinate


class _InternalModel(BaseModel):
    """Strict, immutable internal model base for non-public M2 contracts."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, revalidate_instances="always", strict=True
    )


def candidate_id_error(value: object) -> str | None:
    """Return a safe validation message when an ID violates M2.1 identity rules."""
    if not isinstance(value, str):
        return "candidate_id must be a string"
    if not value or not value.strip():
        return "candidate_id must not be empty or whitespace-only"
    if value != value.strip():
        return "candidate_id must not have leading or trailing whitespace"
    if any(unicodedata.category(character) == "Cc" for character in value):
        return "candidate_id must not contain control characters"
    return None


class CandidateSite(_InternalModel):
    """One caller-identified candidate using the established lunar coordinate contract."""

    candidate_id: str
    label: str | None = None
    coordinate: LunarCoordinate

    @field_validator("candidate_id")
    @classmethod
    def candidate_id_must_be_stable(cls, value: str) -> str:
        """Reject only the approved unsafe or ambiguous identity forms."""
        message = candidate_id_error(value)
        if message is not None:
            raise ValueError(message)
        return value

    @field_validator("label", mode="before")
    @classmethod
    def normalize_blank_label(cls, value: object) -> object:
        """Represent omitted or blank display labels consistently as unavailable."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("coordinate", mode="before")
    @classmethod
    def revalidate_coordinate_instance(cls, value: object) -> object:
        """Apply the shared coordinate constraints even to incoming model instances."""
        if isinstance(value, LunarCoordinate):
            return LunarCoordinate.model_validate(value.model_dump())
        return value


class CandidateValidationStatus(str, Enum):
    """Validation-only status; it is not an M2 execution status."""

    VALIDATED = "VALIDATED"
    REJECTED = "REJECTED"


class CandidateValidationIssue(_InternalModel):
    """A safe, structured explanation of one candidate validation failure."""

    code: str
    location: tuple[str | int, ...]
    message: str


class CandidateValidationOutcome(_InternalModel):
    """One deterministic validation result in the source collection's order."""

    input_index: int = Field(ge=0)
    candidate_id: str | None = None
    status: CandidateValidationStatus
    issues: tuple[CandidateValidationIssue, ...]
    candidate: CandidateSite | None = None

    @model_validator(mode="after")
    def status_must_match_candidate_and_issues(self) -> CandidateValidationOutcome:
        """Prevent rejected outcomes from exposing an executable candidate."""
        if self.status is CandidateValidationStatus.VALIDATED:
            if self.candidate is None or self.issues:
                raise ValueError("validated outcomes require a candidate and no validation issues")
            if self.candidate_id != self.candidate.candidate_id:
                raise ValueError("validated outcome candidate_id must match its candidate")
        elif self.candidate is not None or not self.issues:
            raise ValueError("rejected outcomes require issues and no candidate")
        return self
