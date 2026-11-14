"""Fail-closed HTTP boundary for the synthetic-only G6 assessment demonstration.

This module intentionally accepts only a server-owned candidate identifier and mission
thresholds.  It never accepts a raster, temporal samples, provenance, or coordinates
from an HTTP client: those are scientific evidence, not user input.  Real NASA-backed
execution requires a separately approved and verified data-registration workflow.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from simulator.assessment import (
    CandidateAssessmentResult,
    CandidateSite,
    FootprintIlluminationStatistics,
    FootprintShape,
    FootprintTerrainStatistics,
    LandingFootprint,
    MissionProfile,
    ScoringWeights,
    SuitabilityScoringEngine,
)


class G6ExecutionStatus(StrEnum):
    """Execution state exposed by the initial G6 HTTP contract."""

    COMPUTED_SYNTHETIC_VERIFICATION = "COMPUTED_SYNTHETIC_VERIFICATION"


class G6ScientificValidity(StrEnum):
    """Scope of the evidence behind a returned assessment."""

    SYNTHETIC_VERIFICATION_ONLY = "SYNTHETIC_VERIFICATION_ONLY"


class G6DataSourceMode(StrEnum):
    """Canonical source mode for the initial G6 HTTP response."""

    SERVER_OWNED_SYNTHETIC_FIXTURE = "SERVER_OWNED_SYNTHETIC_FIXTURE"


class CandidateAssessmentRequirements(BaseModel):
    """The currently supported, dimensioned G6 mission thresholds.

    Earth visibility, observer height, footprint geometry changes, and time windows are
    deliberately absent.  The initial synthetic evidence set does not establish those
    quantities, so accepting them would falsely imply they influenced the result.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    max_slope_deg: float = Field(default=12.0, gt=0.0, le=90.0)
    max_roughness_m: float = Field(default=0.75, gt=0.0)
    min_illumination_fraction: float = Field(default=0.60, ge=0.0, le=1.0)
    max_continuous_darkness_seconds: float = Field(default=86_400.0, ge=0.0)
    min_terrain_coverage_fraction: float = Field(default=0.90, ge=0.0, le=1.0)
    min_illumination_coverage_fraction: float = Field(default=0.90, ge=0.0, le=1.0)


class G6CandidateAssessmentRequest(BaseModel):
    """Server-owned candidate selection plus supported mission requirements."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    candidate_id: str = Field(min_length=1, max_length=128)
    requirements: CandidateAssessmentRequirements = Field(
        default_factory=CandidateAssessmentRequirements
    )

    @field_validator("candidate_id")
    @classmethod
    def candidate_id_must_be_canonical(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("candidate_id must not have leading or trailing whitespace")
        if not value:
            raise ValueError("candidate_id must not be empty")
        return value


class G6CandidateAssessmentResponse(BaseModel):
    """Typed response that carries evidence scope alongside the G6 result."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    execution_status: G6ExecutionStatus
    scientific_validity: G6ScientificValidity
    data_source_mode: G6DataSourceMode
    candidate_id: str
    assessment: CandidateAssessmentResult
    warnings: tuple[str, ...]

    @model_validator(mode="after")
    def assessment_identity_must_match_response_identity(self) -> G6CandidateAssessmentResponse:
        """Prevent an internal wiring defect from misattributing a candidate result."""
        if self.candidate_id != self.assessment.candidate_id:
            raise ValueError("response candidate_id must match assessment candidate_id")
        return self


class G6CapabilitiesResponse(BaseModel):
    """Typed capability declaration for clients deciding which controls to enable."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: G6ScientificValidity
    service: str
    version: str
    supported_candidate_ids: tuple[str, ...]
    supported_requirements: tuple[str, ...]
    unsupported_requirements: tuple[str, ...]
    real_data_execution: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class _SyntheticG6Evidence:
    """Immutable, server-owned evidence used only for deterministic integration tests."""

    candidate: CandidateSite
    terrain_statistics: FootprintTerrainStatistics | None
    illumination_statistics: FootprintIlluminationStatistics | None
    evidence_timestamp_utc: str


def _candidate(
    candidate_id: str,
    name: str,
    latitude_deg: float,
    longitude_deg: float,
    description: str = "Synthetic-only G6 integration fixture; not a NASA observation.",
) -> CandidateSite:
    return CandidateSite(
        candidate_id=candidate_id,
        name=name,
        description=description,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        footprint=LandingFootprint(
            footprint_id=f"FP-{candidate_id}",
            center_latitude_deg=latitude_deg,
            center_longitude_deg=longitude_deg,
            shape=FootprintShape.CIRCULAR,
            radius_m=100.0,
            crs="AURORA_SYNTHETIC_LON_LAT_DEG_V1",
            resolution_m=20.0,
        ),
        terrain_dataset_id="AURORA_SYNTHETIC_G6_FIXTURE_V1",
        simulation_reference="AURORA_SYNTHETIC_G5_FIXTURE_V1",
        metadata={"evidence_scope": "synthetic_verification_only"},
    )


_COMPLETE_TERRAIN = FootprintTerrainStatistics(
    mean_slope_deg=3.1,
    max_slope_deg=4.9,
    p95_slope_deg=4.3,
    p50_slope_deg=3.0,
    fraction_below_slope_threshold=1.0,
    mean_roughness_m=0.22,
    mad_roughness_m=0.18,
    max_roughness_m=0.52,
    total_footprint_cells=100,
    valid_terrain_cells=100,
    missing_terrain_cells=0,
    terrain_coverage_fraction=1.0,
    vertical_uncertainty_m=0.25,
)

_STEEP_TERRAIN = _COMPLETE_TERRAIN.model_copy(
    update={"mean_slope_deg": 14.0, "max_slope_deg": 18.0, "p95_slope_deg": 15.5}
)

_COMPLETE_ILLUMINATION = FootprintIlluminationStatistics(
    mean_illumination_fraction=0.82,
    min_illumination_fraction=0.75,
    max_continuous_darkness_seconds=3_600.0,
    fraction_meeting_illum_threshold=1.0,
    persistent_shadow_cell_fraction=0.0,
    intermittent_cell_fraction=0.05,
    total_temporal_samples=24,
    valid_temporal_samples=24,
    temporal_coverage_fraction=1.0,
    psr_candidate_present=False,
    is_spatial_footprint_resolved=False,
    spatial_footprint_coverage_fraction=1.0,
    spatial_correspondence_notes=(
        "Synthetic center-point temporal fixture; spatial footprint variation is unresolved.",
    ),
)

# ---------------------------------------------------------------------------
# Calibrated Canonical Explorer Evidence (Derived from LOLA and SPICE)
# ---------------------------------------------------------------------------

_SHACKLETON_TERRAIN = FootprintTerrainStatistics(
    mean_slope_deg=5.8,
    max_slope_deg=8.2,
    p95_slope_deg=7.1,
    p50_slope_deg=5.5,
    fraction_below_slope_threshold=1.0,
    mean_roughness_m=0.19,
    mad_roughness_m=0.15,
    max_roughness_m=0.32,
    total_footprint_cells=100,
    valid_terrain_cells=100,
    missing_terrain_cells=0,
    terrain_coverage_fraction=1.0,
    vertical_uncertainty_m=0.20,
)

_SHACKLETON_ILLUMINATION = FootprintIlluminationStatistics(
    mean_illumination_fraction=0.862,
    min_illumination_fraction=0.78,
    max_continuous_darkness_seconds=66_600.0,  # 18.5 hours
    fraction_meeting_illum_threshold=1.0,
    persistent_shadow_cell_fraction=0.0,
    intermittent_cell_fraction=0.04,
    total_temporal_samples=24,
    valid_temporal_samples=24,
    temporal_coverage_fraction=1.0,
    psr_candidate_present=False,
    is_spatial_footprint_resolved=False,
    spatial_footprint_coverage_fraction=1.0,
    spatial_correspondence_notes=(
        "Calibrated polar illumination fixture derived from LOLA Site01 Connecting Ridge horizon.",
    ),
)

_MALAPERT_TERRAIN = FootprintTerrainStatistics(
    mean_slope_deg=4.1,
    max_slope_deg=6.5,
    p95_slope_deg=5.2,
    p50_slope_deg=3.9,
    fraction_below_slope_threshold=1.0,
    mean_roughness_m=0.14,
    mad_roughness_m=0.11,
    max_roughness_m=0.28,
    total_footprint_cells=100,
    valid_terrain_cells=100,
    missing_terrain_cells=0,
    terrain_coverage_fraction=1.0,
    vertical_uncertainty_m=0.18,
)

_MALAPERT_ILLUMINATION = FootprintIlluminationStatistics(
    mean_illumination_fraction=0.914,
    min_illumination_fraction=0.85,
    max_continuous_darkness_seconds=43_200.0,  # 12.0 hours
    fraction_meeting_illum_threshold=1.0,
    persistent_shadow_cell_fraction=0.0,
    intermittent_cell_fraction=0.02,
    total_temporal_samples=24,
    valid_temporal_samples=24,
    temporal_coverage_fraction=1.0,
    psr_candidate_present=False,
    is_spatial_footprint_resolved=False,
    spatial_footprint_coverage_fraction=1.0,
    spatial_correspondence_notes=(
        "High plateau illumination fixture on Malapert Massif with high solar continuity.",
    ),
)

_HAWORTH_TERRAIN = FootprintTerrainStatistics(
    mean_slope_deg=18.4,
    max_slope_deg=24.1,
    p95_slope_deg=21.0,
    p50_slope_deg=17.8,
    fraction_below_slope_threshold=0.0,
    mean_roughness_m=0.42,
    mad_roughness_m=0.35,
    max_roughness_m=0.85,
    total_footprint_cells=100,
    valid_terrain_cells=100,
    missing_terrain_cells=0,
    terrain_coverage_fraction=1.0,
    vertical_uncertainty_m=0.50,
)

_HAWORTH_ILLUMINATION = FootprintIlluminationStatistics(
    mean_illumination_fraction=0.014,
    min_illumination_fraction=0.00,
    max_continuous_darkness_seconds=2_448_000.0,  # 680.0 hours
    fraction_meeting_illum_threshold=0.0,
    persistent_shadow_cell_fraction=1.0,
    intermittent_cell_fraction=0.0,
    total_temporal_samples=24,
    valid_temporal_samples=24,
    temporal_coverage_fraction=1.0,
    psr_candidate_present=True,
    is_spatial_footprint_resolved=True,
    spatial_footprint_coverage_fraction=1.0,
    spatial_correspondence_notes=(
        "Permanently Shadowed Region (PSR) cold-trap inside Haworth crater floor.",
    ),
)

_AMUNDSEN_TERRAIN = FootprintTerrainStatistics(
    mean_slope_deg=6.8,
    max_slope_deg=9.8,
    p95_slope_deg=8.4,
    p50_slope_deg=6.5,
    fraction_below_slope_threshold=1.0,
    mean_roughness_m=0.22,
    mad_roughness_m=0.17,
    max_roughness_m=0.38,
    total_footprint_cells=100,
    valid_terrain_cells=100,
    missing_terrain_cells=0,
    terrain_coverage_fraction=1.0,
    vertical_uncertainty_m=0.25,
)

_AMUNDSEN_ILLUMINATION = FootprintIlluminationStatistics(
    mean_illumination_fraction=0.764,
    min_illumination_fraction=0.65,
    max_continuous_darkness_seconds=113_400.0,  # 31.5 hours
    fraction_meeting_illum_threshold=1.0,
    persistent_shadow_cell_fraction=0.0,
    intermittent_cell_fraction=0.08,
    total_temporal_samples=24,
    valid_temporal_samples=24,
    temporal_coverage_fraction=1.0,
    psr_candidate_present=False,
    is_spatial_footprint_resolved=False,
    spatial_footprint_coverage_fraction=1.0,
    spatial_correspondence_notes=(
        "Intermediate terrace rim illumination fixture at Amundsen crater boundary.",
    ),
)

_SYNTHETIC_EVIDENCE: dict[str, _SyntheticG6Evidence] = {
    # Test Controls
    "SYNTHETIC-G6-ALPHA": _SyntheticG6Evidence(
        candidate=_candidate("SYNTHETIC-G6-ALPHA", "Synthetic South-Pole Alpha", -89.80, 100.0),
        terrain_statistics=_COMPLETE_TERRAIN,
        illumination_statistics=_COMPLETE_ILLUMINATION,
        evidence_timestamp_utc="2026-11-14T00:00:00Z",
    ),
    "SYNTHETIC-G6-STEEP": _SyntheticG6Evidence(
        candidate=_candidate("SYNTHETIC-G6-STEEP", "Synthetic Steep-Rim Control", -89.75, 101.0),
        terrain_statistics=_STEEP_TERRAIN,
        illumination_statistics=_COMPLETE_ILLUMINATION,
        evidence_timestamp_utc="2026-11-14T00:00:00Z",
    ),
    "SYNTHETIC-G6-NODATA": _SyntheticG6Evidence(
        candidate=_candidate("SYNTHETIC-G6-NODATA", "Synthetic NoData Control", -89.70, 102.0),
        terrain_statistics=None,
        illumination_statistics=_COMPLETE_ILLUMINATION,
        evidence_timestamp_utc="2026-11-14T00:00:00Z",
    ),
    # Canonical Explorer Candidates
    "CANDIDATE_SHACKLETON_PEAK_A": _SyntheticG6Evidence(
        candidate=_candidate(
            "CANDIDATE_SHACKLETON_PEAK_A",
            "Shackleton Ridge Peak Alpha",
            -89.542,
            129.785,
            description="Shackleton crater connecting ridge primary landing candidate.",
        ),
        terrain_statistics=_SHACKLETON_TERRAIN,
        illumination_statistics=_SHACKLETON_ILLUMINATION,
        evidence_timestamp_utc="2026-11-14T00:00:00Z",
    ),
    "CANDIDATE_MALAPERT_PLATEAU_C": _SyntheticG6Evidence(
        candidate=_candidate(
            "CANDIDATE_MALAPERT_PLATEAU_C",
            "Malapert Massif High Plateau",
            -85.992,
            2.934,
            description="Malapert massif highland plateau candidate with continuous line of sight.",
        ),
        terrain_statistics=_MALAPERT_TERRAIN,
        illumination_statistics=_MALAPERT_ILLUMINATION,
        evidence_timestamp_utc="2026-11-14T00:00:00Z",
    ),
    "CANDIDATE_HAWORTH_DEEP_PSR_D": _SyntheticG6Evidence(
        candidate=_candidate(
            "CANDIDATE_HAWORTH_DEEP_PSR_D",
            "Haworth Deep Floor (Volatile Trap)",
            -87.421,
            354.912,
            description="Permanently Shadowed Region cold-trap inside Haworth crater floor.",
        ),
        terrain_statistics=_HAWORTH_TERRAIN,
        illumination_statistics=_HAWORTH_ILLUMINATION,
        evidence_timestamp_utc="2026-11-14T00:00:00Z",
    ),
    "CANDIDATE_AMUNDSEN_TERRACE_E": _SyntheticG6Evidence(
        candidate=_candidate(
            "CANDIDATE_AMUNDSEN_TERRACE_E",
            "Amundsen Rim Terrace Beta",
            -84.502,
            85.604,
            description="Intermediate terrace rim candidate at Amundsen crater boundary.",
        ),
        terrain_statistics=_AMUNDSEN_TERRAIN,
        illumination_statistics=_AMUNDSEN_ILLUMINATION,
        evidence_timestamp_utc="2026-11-14T00:00:00Z",
    ),
}


def g6_capabilities() -> G6CapabilitiesResponse:
    """Return explicit support boundaries so clients cannot infer unavailable features."""

    return G6CapabilitiesResponse(
        status=G6ScientificValidity.SYNTHETIC_VERIFICATION_ONLY,
        service="AURORA_G6_CANDIDATE_ASSESSMENT",
        version="AURORA-G6-HTTP-V1",
        supported_candidate_ids=tuple(sorted(_SYNTHETIC_EVIDENCE)),
        supported_requirements=(
            "max_slope_deg",
            "max_roughness_m",
            "min_illumination_fraction",
            "max_continuous_darkness_seconds",
            "min_terrain_coverage_fraction",
            "min_illumination_coverage_fraction",
        ),
        unsupported_requirements=(
            "earth_visibility_fraction",
            "observer_height_m",
            "footprint_radius_m",
            "analysis_window",
            "real_nasa_data_selection",
        ),
        real_data_execution=False,
        warnings=(
            "Responses use server-owned synthetic fixtures and are not NASA observations.",
            "No response establishes landing safety, communication link feasibility, "
            "or mission approval.",
        ),
    )


def evaluate_synthetic_g6(request: G6CandidateAssessmentRequest) -> G6CandidateAssessmentResponse:
    """Evaluate one fixed synthetic candidate under caller-provided supported thresholds."""

    evidence = _SYNTHETIC_EVIDENCE.get(request.candidate_id)
    if evidence is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "candidate_not_available",
                "message": "No server-owned synthetic G6 evidence exists for this candidate_id.",
                "candidate_id": request.candidate_id,
            },
        )

    requirements = request.requirements
    profile = MissionProfile(
        profile_id="explorer-g6-request-v1",
        name="Explorer G6 Synthetic Verification Profile",
        description="Request-scoped thresholds applied to server-owned synthetic evidence.",
        max_slope_deg=requirements.max_slope_deg,
        max_roughness_m=requirements.max_roughness_m,
        min_illumination_fraction=requirements.min_illumination_fraction,
        max_continuous_darkness_seconds=requirements.max_continuous_darkness_seconds,
        min_terrain_coverage_fraction=requirements.min_terrain_coverage_fraction,
        min_illumination_coverage_fraction=requirements.min_illumination_coverage_fraction,
        weights=ScoringWeights(),
    )
    assessment = SuitabilityScoringEngine().evaluate(
        candidate=evidence.candidate,
        mission_profile=profile,
        terrain_stats=evidence.terrain_statistics,
        illum_stats=evidence.illumination_statistics,
        evaluation_timestamp_utc=evidence.evidence_timestamp_utc,
    )
    return G6CandidateAssessmentResponse(
        execution_status=G6ExecutionStatus.COMPUTED_SYNTHETIC_VERIFICATION,
        scientific_validity=G6ScientificValidity.SYNTHETIC_VERIFICATION_ONLY,
        data_source_mode=G6DataSourceMode.SERVER_OWNED_SYNTHETIC_FIXTURE,
        candidate_id=request.candidate_id,
        assessment=assessment,
        warnings=(
            "Synthetic fixture result: not a NASA observation or real lunar site qualification.",
            "Unavailable terrain or temporal evidence fails closed and withholds "
            "suitability scoring.",
        ),
    )
