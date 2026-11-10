"""M2.1 candidate identity and independent collection-validation regressions."""

from __future__ import annotations

import json
import math

import pytest
from pydantic import ValidationError

from simulator.candidate_analysis import (
    CandidateCollectionValidationError,
    CandidateSite,
    CandidateValidationStatus,
    validate_candidates,
)
from simulator.contracts import LunarCoordinate


def _candidate(
    candidate_id: object = "SITE-001", label: object = None, coordinate: object | None = None
) -> dict[str, object]:
    return {
        "candidate_id": candidate_id,
        "label": label,
        "coordinate": coordinate
        if coordinate is not None
        else {"latitude_deg": -89.5, "longitude_deg": 45.0, "height_m": 2.0},
    }


def test_candidate_preserves_identity_coordinate_and_meaningful_label() -> None:
    candidate = CandidateSite.model_validate(_candidate("SITE-001", " South Pole A "))
    assert candidate.candidate_id == "SITE-001"
    assert candidate.label == " South Pole A "
    assert candidate.coordinate == LunarCoordinate(
        latitude_deg=-89.5, longitude_deg=45.0, height_m=2.0
    )


@pytest.mark.parametrize(
    "candidate_id", [None, "", "   ", " SITE-001", "SITE-001 ", "SITE\x00-001", 1, True]
)
def test_candidate_rejects_invalid_identity(candidate_id: object) -> None:
    with pytest.raises(ValidationError):
        CandidateSite.model_validate(_candidate(candidate_id))


def test_candidate_accepts_unicode_and_has_no_arbitrary_length_or_ascii_limit() -> None:
    candidate_id = "候補-" + "x" * 1_000
    candidate = CandidateSite.model_validate(_candidate(candidate_id, "候補 地点"))
    assert candidate.candidate_id == candidate_id
    assert candidate.label == "候補 地点"


@pytest.mark.parametrize("label", [None, "", " \t "])
def test_blank_or_missing_label_normalizes_to_none(label: object) -> None:
    assert CandidateSite.model_validate(_candidate(label=label)).label is None


def test_candidate_is_frozen_and_rejects_unknown_fields() -> None:
    candidate = CandidateSite.model_validate(_candidate())
    with pytest.raises(ValidationError):
        candidate.candidate_id = "SITE-002"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        CandidateSite.model_validate({**_candidate(), "unexpected": True})


def test_invalid_coordinate_is_rejected_by_the_existing_coordinate_contract() -> None:
    with pytest.raises(ValidationError):
        CandidateSite.model_validate(
            _candidate(coordinate={"latitude_deg": -91.0, "longitude_deg": 0.0})
        )


@pytest.mark.parametrize("invalid_latitude", [math.nan, math.inf, -math.inf])
def test_candidate_rejects_non_finite_coordinates(
    invalid_latitude: float,
) -> None:
    with pytest.raises(ValidationError):
        CandidateSite.model_validate(
            _candidate(coordinate={"latitude_deg": invalid_latitude, "longitude_deg": 0.0})
        )


def test_candidate_instances_are_revalidated_at_the_collection_boundary() -> None:
    bypassed = CandidateSite.model_construct(
        candidate_id=" SITE-001", coordinate=LunarCoordinate(latitude_deg=0.0, longitude_deg=0.0)
    )
    outcome = validate_candidates((bypassed,))[0]
    assert outcome.status is CandidateValidationStatus.REJECTED
    assert outcome.candidate is None and outcome.candidate_id is None


def test_constructed_coordinate_instances_are_revalidated_at_the_boundary() -> None:
    bypassed_coordinate = LunarCoordinate.model_construct(
        latitude_deg=math.nan, longitude_deg=0.0, height_m=0.0, frame="MOON_ME"
    )
    bypassed_candidate = CandidateSite.model_construct(
        candidate_id="SITE-001", coordinate=bypassed_coordinate
    )
    outcome = validate_candidates((bypassed_candidate,))[0]
    assert outcome.status is CandidateValidationStatus.REJECTED
    assert outcome.candidate is None and outcome.candidate_id == "SITE-001"


def test_empty_collection_has_no_fabricated_outcomes() -> None:
    assert validate_candidates(()) == ()


@pytest.mark.parametrize(
    "raw_candidates",
    [None, "SITE-001", b"SITE-001", bytearray(b"SITE-001"), {"candidate_id": "SITE-001"}],
)
def test_invalid_collection_inputs_raise_a_structured_error(raw_candidates: object) -> None:
    with pytest.raises(CandidateCollectionValidationError) as error:
        validate_candidates(raw_candidates)
    assert error.value.code == "INVALID_CANDIDATE_COLLECTION"


def test_generator_input_is_materialized_once_before_duplicate_validation() -> None:
    candidates = (candidate for candidate in (_candidate("SITE-001"), _candidate("SITE-001")))
    outcomes = validate_candidates(candidates)
    assert len(outcomes) == 2
    assert all(outcome.status is CandidateValidationStatus.REJECTED for outcome in outcomes)
    assert all(
        any(issue.code == "DUPLICATE_CANDIDATE_ID" for issue in outcome.issues)
        for outcome in outcomes
    )


def test_failing_generator_is_rejected_before_partial_candidate_processing() -> None:
    def candidates() -> object:
        yield _candidate("SITE-001")
        raise RuntimeError("source failure")

    with pytest.raises(CandidateCollectionValidationError) as error:
        validate_candidates(candidates())
    assert error.value.code == "INVALID_CANDIDATE_COLLECTION"


def test_collection_validates_each_entry_independently_and_preserves_order() -> None:
    outcomes = validate_candidates(
        (
            _candidate("SITE-001"),
            {"candidate_id": "SITE-002"},
            "not-a-mapping",
            _candidate("SITE-003"),
        )
    )
    assert [outcome.input_index for outcome in outcomes] == [0, 1, 2, 3]
    assert [outcome.status for outcome in outcomes] == [
        CandidateValidationStatus.VALIDATED,
        CandidateValidationStatus.REJECTED,
        CandidateValidationStatus.REJECTED,
        CandidateValidationStatus.VALIDATED,
    ]
    assert outcomes[0].candidate is not None and outcomes[3].candidate is not None
    assert outcomes[1].candidate_id == "SITE-002" and outcomes[2].candidate_id is None


def test_exact_duplicates_reject_every_occurrence_but_not_case_different_ids() -> None:
    outcomes = validate_candidates(
        (_candidate("SITE-001"), _candidate("site-001"), _candidate("SITE-001"))
    )
    assert [outcome.status for outcome in outcomes] == [
        CandidateValidationStatus.REJECTED,
        CandidateValidationStatus.VALIDATED,
        CandidateValidationStatus.REJECTED,
    ]
    assert all(outcome.candidate is None for outcome in (outcomes[0], outcomes[2]))
    assert all(issue.code == "DUPLICATE_CANDIDATE_ID" for issue in outcomes[0].issues)


def test_duplicate_rejection_retains_independent_coordinate_errors() -> None:
    outcomes = validate_candidates(
        (
            _candidate("SITE-001", coordinate={"latitude_deg": -91.0, "longitude_deg": 0.0}),
            _candidate("SITE-001"),
        )
    )
    assert all(outcome.status is CandidateValidationStatus.REJECTED for outcome in outcomes)
    assert {issue.code for issue in outcomes[0].issues} >= {
        "DUPLICATE_CANDIDATE_ID",
        "INVALID_VALUE",
    }
    assert {issue.code for issue in outcomes[1].issues} == {"DUPLICATE_CANDIDATE_ID"}


def test_invalid_ids_are_not_used_for_duplicate_matching() -> None:
    outcomes = validate_candidates((_candidate(" SITE-001"), _candidate(" SITE-001")))
    assert all(outcome.status is CandidateValidationStatus.REJECTED for outcome in outcomes)
    assert all(outcome.candidate_id is None for outcome in outcomes)
    assert all(
        all(issue.code != "DUPLICATE_CANDIDATE_ID" for issue in outcome.issues)
        for outcome in outcomes
    )


def test_validation_outcomes_are_strictly_json_serializable() -> None:
    outcomes = validate_candidates((_candidate("SITE-001"), {"candidate_id": "SITE-002"}))
    encoded = json.dumps([outcome.model_dump(mode="json") for outcome in outcomes], allow_nan=False)
    assert "VALIDATED" in encoded and "REJECTED" in encoded
