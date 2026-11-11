"""Synthetic adversarial tests for the D2-04 terrain-statistics boundary."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from simulator.data_validation.models import CoverageState
from simulator.terrain_statistics import (
    TerrainScope,
    TerrainSourceProvenance,
    TerrainStatisticSample,
    TerrainStatisticsAssessmentRequest,
    TerrainStatisticsContractError,
    TerrainStatisticsEngine,
    TerrainStatisticsRequest,
    TerrainStatisticsSerializationError,
    UncertaintyMetadataState,
)


def source(
    source_id: str = "synthetic-near",
    resolution_m: float | None = 5.0,
    **changes: object,
) -> TerrainSourceProvenance:
    values = {
        "source_id": source_id,
        "dataset_version": "test-1.0",
        "validation_reference": "synthetic-validation-run-1",
        "vertical_reference": "synthetic reference sphere",
        "interpolation_rule": "none; discrete synthetic samples",
        "native_resolution_m": resolution_m,
        "metadata": {"generator": "test"},
    }
    values.update(changes)
    return TerrainSourceProvenance(**values)


def sample(
    sample_id: str,
    elevation_m: float | None,
    uncertainty_m: float | None = None,
    **changes: object,
) -> TerrainStatisticSample:
    values = {
        "sample_id": sample_id,
        "elevation_m": elevation_m,
        "vertical_uncertainty_m": uncertainty_m,
    }
    values.update(changes)
    return TerrainStatisticSample(**values)


def request(
    scope: TerrainScope = TerrainScope.FOOTPRINT,
    samples: tuple[TerrainStatisticSample, ...] = (sample("a", 10.0), sample("b", 20.0)),
    coverage: CoverageState = CoverageState.COMPLETE,
    **changes: object,
) -> TerrainStatisticsRequest:
    values = {"scope": scope, "source": source(), "samples": samples, "coverage": coverage}
    values.update(changes)
    return TerrainStatisticsRequest(**values)


@pytest.mark.parametrize(
    ("scope", "expected_mean"),
    [
        (TerrainScope.FOOTPRINT, 15.0),
        (TerrainScope.LANDING_ELLIPSE, 15.0),
        (TerrainScope.CONTEXT, 15.0),
    ],
)
def test_each_scope_has_a_separate_deterministic_summary(
    scope: TerrainScope, expected_mean: float
) -> None:
    result = TerrainStatisticsEngine().calculate(
        request(scope, (sample("b", 20.0), sample("a", 10.0)))
    )

    assert result.scope == scope
    assert result.coverage == CoverageState.COMPLETE
    assert result.minimum_elevation_m == 10.0
    assert result.maximum_elevation_m == 20.0
    assert result.mean_elevation_m == expected_mean
    assert result.elevation_range_m == 10.0
    assert result.source.source_id == "synthetic-near"
    assert "safety" in result.limitations[1]


def test_assessment_requires_all_scopes_and_returns_canonical_order() -> None:
    engine = TerrainStatisticsEngine()
    assessment = TerrainStatisticsAssessmentRequest(
        (
            request(TerrainScope.CONTEXT),
            request(TerrainScope.FOOTPRINT),
            request(TerrainScope.LANDING_ELLIPSE),
        )
    )

    result = engine.calculate_assessment(assessment)

    assert [item.scope for item in result.results] == [
        TerrainScope.FOOTPRINT,
        TerrainScope.LANDING_ELLIPSE,
        TerrainScope.CONTEXT,
    ]
    with pytest.raises(TerrainStatisticsContractError, match="exactly one"):
        TerrainStatisticsAssessmentRequest((request(TerrainScope.FOOTPRINT),))


def test_partial_evidence_remains_provisional_without_becoming_unknown() -> None:
    result = TerrainStatisticsEngine().calculate(
        request(
            samples=(
                sample("valid", 12.0, 0.5),
                sample("missing", None, valid=False, reason="nodata"),
            )
        )
    )

    assert result.coverage == CoverageState.PARTIAL
    assert result.valid_sample_count == 1
    assert result.mean_elevation_m == 12.0
    assert result.maximum_reported_vertical_uncertainty_m == 0.5
    assert "provisional" in result.diagnostic


@pytest.mark.parametrize("coverage", [CoverageState.UNKNOWN, CoverageState.INVALID])
def test_unknown_or_invalid_evidence_never_reports_statistics(coverage: CoverageState) -> None:
    result = TerrainStatisticsEngine().calculate(request(coverage=coverage))

    assert result.coverage == coverage
    assert result.minimum_elevation_m is None
    assert result.maximum_elevation_m is None
    assert result.mean_elevation_m is None
    assert result.maximum_reported_vertical_uncertainty_m is None
    assert result.uncertainty_metadata_state == UncertaintyMetadataState.UNAVAILABLE


def test_empty_claimed_complete_evidence_becomes_unknown() -> None:
    result = TerrainStatisticsEngine().calculate(request(samples=()))

    assert result.coverage == CoverageState.UNKNOWN
    assert result.valid_sample_count == 0
    assert result.mean_elevation_m is None


def test_declared_partial_with_valid_samples_is_explicitly_provisional() -> None:
    result = TerrainStatisticsEngine().calculate(request(coverage=CoverageState.PARTIAL))

    assert result.coverage == CoverageState.PARTIAL
    assert result.mean_elevation_m == 15.0
    assert "partial terrain support" in result.diagnostic


def test_uncertainty_metadata_distinguishes_available_partial_and_unavailable() -> None:
    engine = TerrainStatisticsEngine()
    available = engine.calculate(request(samples=(sample("a", 1.0, 0.0), sample("b", 2.0, 1.5))))
    partial = engine.calculate(request(samples=(sample("a", 1.0, 0.5), sample("b", 2.0))))
    unavailable = engine.calculate(request(samples=(sample("a", 1.0), sample("b", 2.0))))

    assert (
        available.uncertainty_metadata_state,
        available.maximum_reported_vertical_uncertainty_m,
    ) == (UncertaintyMetadataState.AVAILABLE, 1.5)
    assert (
        partial.uncertainty_metadata_state,
        partial.maximum_reported_vertical_uncertainty_m,
    ) == (
        UncertaintyMetadataState.PARTIAL,
        0.5,
    )
    assert (
        unavailable.uncertainty_metadata_state,
        unavailable.maximum_reported_vertical_uncertainty_m,
    ) == (UncertaintyMetadataState.UNAVAILABLE, None)


@pytest.mark.parametrize("resolution", [0.0, -1.0, float("nan"), float("inf")])
def test_source_resolution_requires_finite_positive_value(resolution: float) -> None:
    with pytest.raises(TerrainStatisticsContractError, match="native_resolution_m"):
        source(resolution_m=resolution)


@pytest.mark.parametrize("value", [-1.0, -4200.0, -12_000.0, 0.0, 5000.0])
def test_valid_sample_accepts_signed_datum_elevations_without_global_clamp(value: float) -> None:
    observation = sample("crater", value)
    assert observation.elevation_m == value


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1_737_400.0, -2_000_000.0])
def test_valid_sample_rejects_nonfinite_or_non_positive_radius_elevation(value: float) -> None:
    with pytest.raises(TerrainStatisticsContractError, match="elevation_m"):
        sample("bad", value)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1.0])
def test_sample_rejects_nonfinite_or_negative_uncertainty(value: float) -> None:
    with pytest.raises(TerrainStatisticsContractError, match="vertical_uncertainty_m"):
        sample("bad", 1.0, value)


def test_invalid_samples_cannot_disguise_measurements_and_require_a_reason() -> None:
    with pytest.raises(TerrainStatisticsContractError, match="cannot include"):
        sample("invalid", 1.0, valid=False, reason="nodata")
    with pytest.raises(TerrainStatisticsContractError, match="reason"):
        sample("invalid", None, valid=False)


def test_source_is_synthetic_only_and_request_rejects_duplicate_sample_ids() -> None:
    with pytest.raises(TerrainStatisticsContractError, match="synthetic"):
        source(synthetic=False)
    with pytest.raises(TerrainStatisticsContractError, match="unique"):
        request(samples=(sample("duplicate", 1.0), sample("duplicate", 2.0)))


@pytest.mark.parametrize("value", [True, False])
def test_boolean_values_are_not_accepted_as_physical_measurements(value: bool) -> None:
    with pytest.raises(TerrainStatisticsContractError):
        source(resolution_m=value)
    with pytest.raises(TerrainStatisticsContractError):
        sample("measurement", value)


@pytest.mark.parametrize("field_name", ["vertical_reference", "interpolation_rule"])
def test_source_requires_vertical_reference_and_interpolation_rule(field_name: str) -> None:
    with pytest.raises(TerrainStatisticsContractError, match=field_name):
        source(**{field_name: ""})


def test_different_sources_or_scales_are_retained_as_separate_scope_results() -> None:
    assessment = TerrainStatisticsAssessmentRequest(
        (
            request(TerrainScope.FOOTPRINT, source=source("near", 5.0)),
            request(TerrainScope.LANDING_ELLIPSE, source=source("regional", 80.0)),
            request(TerrainScope.CONTEXT, source=source("distant", 240.0)),
        )
    )

    result = TerrainStatisticsEngine().calculate_assessment(assessment)

    assert [
        (item.source.source_id, item.source.native_resolution_m) for item in result.results
    ] == [
        ("near", 5.0),
        ("regional", 80.0),
        ("distant", 240.0),
    ]
    assert all("cross-scope" not in item.diagnostic for item in result.results)


def test_strict_json_serialization_preserves_null_for_unavailable_uncertainty() -> None:
    result = TerrainStatisticsEngine().calculate(request())
    payload = result.to_dict()

    assert payload["maximum_reported_vertical_uncertainty_m"] is None
    assert json.dumps(payload, allow_nan=False)
    assert "suitability" not in payload


def test_assessment_strict_json_is_deterministic() -> None:
    assessment = TerrainStatisticsAssessmentRequest(
        (
            request(TerrainScope.CONTEXT),
            request(TerrainScope.FOOTPRINT),
            request(TerrainScope.LANDING_ELLIPSE),
        )
    )
    result = TerrainStatisticsEngine().calculate_assessment(assessment)

    assert result.to_dict() == result.to_dict()
    assert json.dumps(result.to_dict(), allow_nan=False)


def test_nonfinite_values_cannot_escape_serialization_through_frozen_object_bypass() -> None:
    provenance = source(metadata={"nested": [{"finite": 1.0}]})
    object.__setattr__(provenance, "metadata", {"nested": [{"bad": float("nan")}]})
    result = TerrainStatisticsEngine().calculate(request(source=provenance))

    with pytest.raises(TerrainStatisticsSerializationError, match="non-finite"):
        result.to_dict()


@pytest.mark.parametrize(
    ("attribute", "value"),
    [("elevation_m", float("nan")), ("vertical_uncertainty_m", float("inf"))],
)
def test_engine_revalidates_bypass_mutated_sample_values(attribute: str, value: float) -> None:
    corrupted = sample("sample", 1.0, 0.1)
    object.__setattr__(corrupted, attribute, value)

    with pytest.raises(TerrainStatisticsContractError):
        TerrainStatisticsEngine().calculate(request(samples=(corrupted,)))


def test_engine_revalidates_bypass_mutated_source_resolution() -> None:
    corrupted = source()
    object.__setattr__(corrupted, "native_resolution_m", float("nan"))

    with pytest.raises(TerrainStatisticsContractError, match="native_resolution_m"):
        TerrainStatisticsEngine().calculate(request(source=corrupted))


def test_engine_revalidates_bypass_mutated_assessment_scope_collection() -> None:
    assessment = TerrainStatisticsAssessmentRequest(
        (
            request(TerrainScope.FOOTPRINT),
            request(TerrainScope.LANDING_ELLIPSE),
            request(TerrainScope.CONTEXT),
        )
    )
    object.__setattr__(assessment, "requests", (request(TerrainScope.FOOTPRINT),))

    with pytest.raises(TerrainStatisticsContractError, match="exactly one"):
        TerrainStatisticsEngine().calculate_assessment(assessment)


def test_nonfinite_result_values_cannot_escape_serialization() -> None:
    result = TerrainStatisticsEngine().calculate(request())
    corrupted = replace(result, mean_elevation_m=float("inf"))

    with pytest.raises(TerrainStatisticsSerializationError, match="non-finite"):
        corrupted.to_dict()
