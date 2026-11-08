"""Deterministic aggregation of synthetic terrain evidence for D2-04."""

from __future__ import annotations

import math

from simulator.data_validation.models import CoverageState
from simulator.terrain_statistics.models import (
    TerrainScope,
    TerrainSourceProvenance,
    TerrainStatisticSample,
    TerrainStatisticsAssessmentRequest,
    TerrainStatisticsAssessmentResult,
    TerrainStatisticsContractError,
    TerrainStatisticsRequest,
    TerrainStatisticsResult,
    UncertaintyMetadataState,
)

_SCOPE_ORDER = {
    TerrainScope.FOOTPRINT: 0,
    TerrainScope.LANDING_ELLIPSE: 1,
    TerrainScope.CONTEXT: 2,
}
_LIMITATIONS = (
    "synthetic provider evidence only; no real LOLA or raster accuracy is established",
    "statistics do not establish landing safety, probability, suitability, or a recommendation",
    "reported vertical uncertainty is metadata only; no spatial-correlation or confidence model is "
    "applied",
)


class TerrainStatisticsEngine:
    """Calculate scope-preserving statistics without merging terrain sources or scales."""

    def calculate(self, request: TerrainStatisticsRequest) -> TerrainStatisticsResult:
        """Summarize one scope while preserving its declared and observed coverage limits."""
        request = _defensively_validate_request(request)
        valid_samples = tuple(
            sorted((sample for sample in request.samples if sample.valid), key=_id)
        )
        effective_coverage, diagnostic = _effective_coverage(request, valid_samples)
        uncertainty_state, uncertainty_envelope = _uncertainty_summary(valid_samples)

        if effective_coverage in {CoverageState.UNKNOWN, CoverageState.INVALID}:
            return TerrainStatisticsResult(
                scope=request.scope,
                coverage=effective_coverage,
                source=request.source,
                evidence_sample_count=len(request.samples),
                valid_sample_count=len(valid_samples),
                minimum_elevation_m=None,
                maximum_elevation_m=None,
                mean_elevation_m=None,
                elevation_range_m=None,
                maximum_reported_vertical_uncertainty_m=None,
                uncertainty_metadata_state=UncertaintyMetadataState.UNAVAILABLE,
                diagnostic=diagnostic,
                limitations=_LIMITATIONS,
            )

        elevations = tuple(sample.elevation_m for sample in valid_samples)
        # The model contract guarantees an elevation for every valid sample.
        minimum = min(elevations)  # type: ignore[arg-type]
        maximum = max(elevations)  # type: ignore[arg-type]
        return TerrainStatisticsResult(
            scope=request.scope,
            coverage=effective_coverage,
            source=request.source,
            evidence_sample_count=len(request.samples),
            valid_sample_count=len(valid_samples),
            minimum_elevation_m=minimum,
            maximum_elevation_m=maximum,
            mean_elevation_m=math.fsum(elevations) / len(elevations),  # type: ignore[arg-type]
            elevation_range_m=maximum - minimum,
            maximum_reported_vertical_uncertainty_m=uncertainty_envelope,
            uncertainty_metadata_state=uncertainty_state,
            diagnostic=diagnostic,
            limitations=_LIMITATIONS,
        )

    def calculate_assessment(
        self, request: TerrainStatisticsAssessmentRequest
    ) -> TerrainStatisticsAssessmentResult:
        """Calculate all required scopes in a fixed order without cross-scope aggregation."""
        request = _defensively_validate_assessment(request)
        ordered_requests = sorted(request.requests, key=lambda item: _SCOPE_ORDER[item.scope])
        return TerrainStatisticsAssessmentResult(
            results=tuple(self.calculate(item) for item in ordered_requests)
        )


def _defensively_validate_request(request: TerrainStatisticsRequest) -> TerrainStatisticsRequest:
    """Re-run immutable-contract checks after callers could have bypass-mutated dataclasses."""
    if not isinstance(request, TerrainStatisticsRequest):
        raise TerrainStatisticsContractError("request must be a TerrainStatisticsRequest.")
    source = request.source
    samples = request.samples
    if not isinstance(source, TerrainSourceProvenance):
        raise TerrainStatisticsContractError("source must be TerrainSourceProvenance.")
    if not isinstance(samples, tuple):
        raise TerrainStatisticsContractError("samples must be a tuple of TerrainStatisticSample.")
    try:
        checked_source = TerrainSourceProvenance(
            source_id=source.source_id,
            dataset_version=source.dataset_version,
            validation_reference=source.validation_reference,
            vertical_reference=source.vertical_reference,
            interpolation_rule=source.interpolation_rule,
            native_resolution_m=source.native_resolution_m,
            synthetic=source.synthetic,
            metadata=source.metadata,
        )
        checked_samples = tuple(
            TerrainStatisticSample(
                sample_id=sample.sample_id,
                elevation_m=sample.elevation_m,
                vertical_uncertainty_m=sample.vertical_uncertainty_m,
                valid=sample.valid,
                reason=sample.reason,
            )
            for sample in samples
        )
        return TerrainStatisticsRequest(
            scope=request.scope,
            source=checked_source,
            samples=checked_samples,
            coverage=request.coverage,
        )
    except (AttributeError, TypeError) as error:
        raise TerrainStatisticsContractError(
            "terrain-statistics request is structurally invalid."
        ) from error


def _defensively_validate_assessment(
    request: TerrainStatisticsAssessmentRequest,
) -> TerrainStatisticsAssessmentRequest:
    """Reject bypass-mutated assessment scope collections before calculating any scope."""
    if not isinstance(request, TerrainStatisticsAssessmentRequest):
        raise TerrainStatisticsContractError(
            "request must be a TerrainStatisticsAssessmentRequest."
        )
    if not isinstance(request.requests, tuple):
        raise TerrainStatisticsContractError(
            "assessment requests must be a tuple of TerrainStatisticsRequest."
        )
    try:
        return TerrainStatisticsAssessmentRequest(
            tuple(_defensively_validate_request(item) for item in request.requests)
        )
    except (AttributeError, TypeError) as error:
        raise TerrainStatisticsContractError(
            "terrain-statistics assessment is structurally invalid."
        ) from error


def _id(sample: TerrainStatisticSample) -> str:
    """Provide explicit stable ordering for floating-point aggregation."""
    return sample.sample_id


def _effective_coverage(
    request: TerrainStatisticsRequest, valid_samples: tuple[TerrainStatisticSample, ...]
) -> tuple[CoverageState, str]:
    """Fail closed for invalid/unknown evidence and downgrade incomplete complete claims."""
    if request.coverage == CoverageState.INVALID:
        return (
            CoverageState.INVALID,
            "source evidence is declared invalid; no statistic is reported",
        )
    if request.coverage == CoverageState.UNKNOWN:
        return CoverageState.UNKNOWN, "source coverage is unknown; no statistic is reported"
    if not valid_samples:
        return (
            CoverageState.UNKNOWN,
            "no valid terrain evidence is available; no statistic is reported",
        )
    if len(valid_samples) != len(request.samples):
        return CoverageState.PARTIAL, "invalid terrain samples make the statistic provisional"
    if request.coverage == CoverageState.PARTIAL:
        return CoverageState.PARTIAL, "partial terrain support; statistic is provisional"
    return (
        CoverageState.COMPLETE,
        "complete declared synthetic support for this discrete evidence set",
    )


def _uncertainty_summary(
    samples: tuple[TerrainStatisticSample, ...],
) -> tuple[UncertaintyMetadataState, float | None]:
    """Describe supplied vertical-error metadata without inventing aggregate confidence."""
    values = tuple(
        sample.vertical_uncertainty_m
        for sample in samples
        if sample.vertical_uncertainty_m is not None
    )
    if not values:
        return UncertaintyMetadataState.UNAVAILABLE, None
    if len(values) != len(samples):
        return UncertaintyMetadataState.PARTIAL, max(values)
    return UncertaintyMetadataState.AVAILABLE, max(values)
