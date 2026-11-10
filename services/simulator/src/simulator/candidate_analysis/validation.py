"""Independent, order-preserving validation of internal M2 candidate inputs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

from pydantic import ValidationError

from simulator.candidate_analysis.models import (
    CandidateSite,
    CandidateValidationIssue,
    CandidateValidationOutcome,
    CandidateValidationStatus,
    candidate_id_error,
)

_ERROR_CODES = {
    "missing": "FIELD_REQUIRED",
    "extra_forbidden": "UNKNOWN_FIELD",
    "finite_number": "NON_FINITE_NUMBER",
    "string_type": "INVALID_TYPE",
    "model_type": "INVALID_CANDIDATE",
}


class CandidateCollectionValidationError(ValueError):
    """Raised when the candidate collection cannot be safely validated."""

    code = "INVALID_CANDIDATE_COLLECTION"


def _materialize_candidates(raw_candidates: object) -> tuple[object, ...]:
    """Validate the collection boundary and consume a one-shot iterable once."""
    if raw_candidates is None:
        raise CandidateCollectionValidationError("candidate collection must not be None")
    if isinstance(raw_candidates, (str, bytes, bytearray)):
        raise CandidateCollectionValidationError(
            "candidate collection must not be a string or byte sequence"
        )
    if isinstance(raw_candidates, Mapping):
        raise CandidateCollectionValidationError("candidate collection must not be a mapping")
    if not isinstance(raw_candidates, Iterable):
        raise CandidateCollectionValidationError("candidate collection must be an iterable")
    try:
        return tuple(raw_candidates)
    except Exception:
        raise CandidateCollectionValidationError(
            "candidate collection could not be fully iterated"
        ) from None


def _recover_candidate_id(value: object) -> str | None:
    """Recover only an ID that independently satisfies M2.1 identity rules."""
    if isinstance(value, Mapping):
        candidate_id = value.get("candidate_id")
    elif isinstance(value, CandidateSite):
        candidate_id = value.candidate_id
    else:
        return None
    return candidate_id if candidate_id_error(candidate_id) is None else None


def _location(value: object) -> tuple[str | int, ...]:
    """Convert a Pydantic location to the public-safe outcome representation."""
    if not isinstance(value, tuple):
        return ()
    return tuple(item if isinstance(item, str | int) else str(item) for item in value)


def _issues(error: ValidationError) -> list[CandidateValidationIssue]:
    """Map Pydantic failures to stable, serializable validation issues."""
    return [
        CandidateValidationIssue(
            code=_ERROR_CODES.get(str(item["type"]), "INVALID_VALUE"),
            location=_location(item["loc"]),
            message=str(item["msg"]),
        )
        for item in error.errors(include_url=False)
    ]


def _duplicate_issue() -> CandidateValidationIssue:
    """Describe an exact duplicate without exposing unrelated candidate contents."""
    return CandidateValidationIssue(
        code="DUPLICATE_CANDIDATE_ID",
        location=("candidate_id",),
        message="candidate_id occurs more than once in this collection",
    )


def validate_candidates(raw_candidates: object) -> tuple[CandidateValidationOutcome, ...]:
    """Validate every entry independently and reject every exact duplicate ID occurrence."""
    candidates = _materialize_candidates(raw_candidates)
    recovered_ids = tuple(_recover_candidate_id(item) for item in candidates)
    duplicate_ids = {
        candidate_id
        for candidate_id, count in Counter(item for item in recovered_ids if item).items()
        if count > 1
    }
    outcomes: list[CandidateValidationOutcome] = []
    for index, raw_candidate in enumerate(candidates):
        candidate_id = recovered_ids[index]
        candidate: CandidateSite | None = None
        issues: list[CandidateValidationIssue] = []
        try:
            candidate = CandidateSite.model_validate(raw_candidate)
            candidate_id = candidate.candidate_id
        except ValidationError as error:
            issues.extend(_issues(error))
        if candidate_id in duplicate_ids:
            issues.append(_duplicate_issue())
            candidate = None
        if candidate is not None and not issues:
            outcomes.append(
                CandidateValidationOutcome(
                    input_index=index,
                    candidate_id=candidate.candidate_id,
                    status=CandidateValidationStatus.VALIDATED,
                    issues=(),
                    candidate=candidate,
                )
            )
        else:
            outcomes.append(
                CandidateValidationOutcome(
                    input_index=index,
                    candidate_id=candidate_id,
                    status=CandidateValidationStatus.REJECTED,
                    issues=tuple(issues),
                )
            )
    return tuple(outcomes)
