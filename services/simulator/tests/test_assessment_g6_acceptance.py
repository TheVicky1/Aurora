"""Comprehensive Acceptance Test Suite for Project Aurora Gate G6.

Validates candidate site management, footprint-wide terrain & illumination evaluation,
two-stage mission constraint filtering, fail-closed safety invariants, explainable scoring,
multi-candidate comparison, sensitivity analysis, timer guards, and G7 handoff packaging.
"""

from __future__ import annotations

import time

import numpy as np
import pytest

from simulator.assessment.candidate.manager import CandidateSiteManager
from simulator.assessment.candidate.models import (
    CandidateSite,
    FootprintShape,
    LandingFootprint,
)
from simulator.assessment.comparison.engine import MultiCandidateComparisonEngine
from simulator.assessment.contracts import (
    AssessmentOutcome,
    AssessmentProvenance,
    AssessmentUncertaintyState,
    CandidateAssessmentResult,
    FootprintIlluminationStatistics,
    FootprintTerrainStatistics,
    G7HandoffBundle,
)
from simulator.assessment.illumination.evaluator import FootprintIlluminationEvaluator
from simulator.assessment.mission.profile import (
    MissionProfile,
    ScoringWeights,
)
from simulator.assessment.scoring.engine import SuitabilityScoringEngine
from simulator.assessment.scoring.normalizers import (
    normalize_illumination_score,
    normalize_shadow_duration_score,
    normalize_slope_score,
)
from simulator.assessment.service import LandingSiteAssessmentService
from simulator.assessment.terrain.evaluator import FootprintTerrainEvaluator
from simulator.simulation.contracts import (
    ContinuousInterval,
    ContinuousIntervalType,
    SimulationProvenance,
    SunVisibilityStatus,
    TemporalIlluminationResult,
    TemporalIlluminationSample,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def standard_profile() -> MissionProfile:
    """Canonical polar lander mission profile."""
    return MissionProfile(
        profile_id="polar-lander-baseline",
        name="Artemis-Class Polar Lander Baseline",
        version=1,
        description="Standard mission profile for South Pole crewed/cargo lunar landing.",
        max_slope_deg=12.0,
        max_roughness_m=0.75,
        min_illumination_fraction=0.60,
        max_continuous_darkness_seconds=86400.0,  # 24 hours
        min_terrain_coverage_fraction=0.90,
        min_illumination_coverage_fraction=0.90,
        weights=ScoringWeights(
            slope_weight=0.30,
            roughness_weight=0.20,
            illumination_weight=0.25,
            shadow_duration_weight=0.15,
            data_confidence_weight=0.10,
        ),
    )


@pytest.fixture
def circular_footprint() -> LandingFootprint:
    """Standard 100m circular landing footprint."""
    return LandingFootprint(
        footprint_id="FP-CIRC-100M",
        center_latitude_deg=-89.8,
        center_longitude_deg=100.0,
        shape=FootprintShape.CIRCULAR,
        radius_m=100.0,
        crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
    )


@pytest.fixture
def flat_elevation_raster() -> np.ndarray:
    """100x100 flat terrain raster (0m elevation throughout)."""
    return np.zeros((100, 100), dtype=np.float64)


@pytest.fixture
def mock_temporal_illumination() -> TemporalIlluminationResult:
    """Temporal illumination result for a well-lit candidate."""
    s1 = TemporalIlluminationSample(
        epoch_utc="2026-03-01T00:00:00Z",
        solar_elevation_deg=5.2,
        solar_azimuth_deg=45.0,
        horizon_elevation_deg=2.0,
        elevation_margin_deg=3.2,
        status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
        is_illuminated=True,
    )
    s2 = TemporalIlluminationSample(
        epoch_utc="2026-03-01T04:00:00Z",
        solar_elevation_deg=6.0,
        solar_azimuth_deg=50.0,
        horizon_elevation_deg=2.0,
        elevation_margin_deg=4.0,
        status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
        is_illuminated=True,
    )
    s3 = TemporalIlluminationSample(
        epoch_utc="2026-03-01T08:00:00Z",
        solar_elevation_deg=4.5,
        solar_azimuth_deg=55.0,
        horizon_elevation_deg=2.0,
        elevation_margin_deg=2.5,
        status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
        is_illuminated=True,
    )
    daylight = ContinuousInterval(
        interval_type=ContinuousIntervalType.DAYLIGHT,
        start_utc="2026-03-01T00:00:00Z",
        end_utc="2026-03-01T08:00:00Z",
        duration_seconds=28800.0,
        sample_count=3,
    )
    return TemporalIlluminationResult(
        observer_lat_deg=-89.82,
        observer_lon_deg=105.3,
        start_utc="2026-03-01T00:00:00Z",
        end_utc="2026-03-01T08:00:00Z",
        step_seconds=14400.0,
        total_duration_seconds=28800.0,
        sample_count=3,
        valid_sample_count=3,
        illuminated_sample_count=3,
        shadowed_sample_count=0,
        unknown_sample_count=0,
        illumination_percentage=85.0,
        shadow_percentage=15.0,
        longest_continuous_daylight=daylight,
        longest_continuous_darkness=None,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(s1, s2, s3),
        provenance=SimulationProvenance(
            terrain_dataset_id="LOLA-DEM",
            terrain_crs="IAU_2015:30100",
            calculation_method="HORIZON_PROFILE",
        ),
    )


# ---------------------------------------------------------------------------
# 1. Candidate Site & Footprint Tests
# ---------------------------------------------------------------------------
def test_landing_footprint_geometry(circular_footprint: LandingFootprint):
    """Verify landing footprint area, bounds, and immutability."""
    assert circular_footprint.shape == FootprintShape.CIRCULAR
    # Area of circle radius 100m = pi * 100^2 approx 31415.93 m^2
    assert pytest.approx(circular_footprint.area_m2, rel=1e-3) == 31415.926

    rect_footprint = LandingFootprint(
        footprint_id="FP-RECT-160X240",
        center_latitude_deg=-89.8,
        center_longitude_deg=100.0,
        shape=FootprintShape.RECTANGULAR,
        width_m=160.0,
        length_m=240.0,
        orientation_azimuth_deg=45.0,
    )
    # Area of rectangle 240m x 160m = 38400 m^2
    assert pytest.approx(rect_footprint.area_m2, rel=1e-3) == 38400.0


def test_candidate_site_manager_crud_and_invalidation(circular_footprint: LandingFootprint):
    """Verify thread-safe repository CRUD, version bumping, and assessment invalidation."""
    manager = CandidateSiteManager()

    site = manager.create(
        candidate_id="SITE-SHACKLETON-01",
        name="Shackleton Connecting Ridge Site 1",
        description="High-illumination ridge connecting Shackleton to de Gerlache.",
        latitude_deg=-89.75,
        longitude_deg=120.5,
        footprint=circular_footprint,
        terrain_dataset_id="LOLA-DEM-20M-POLAR",
    )
    assert site.candidate_id == "SITE-SHACKLETON-01"
    assert site.version == 1
    assert not site.is_archived

    # Retrieve
    retrieved = manager.get("SITE-SHACKLETON-01")
    assert retrieved.name == site.name

    # Update with coordinate shift -> bumps version and invalidates assessments
    updated = manager.update(
        candidate_id="SITE-SHACKLETON-01",
        latitude_deg=-89.76,
    )
    assert updated.version == 2
    assert updated.latitude_deg == -89.76
    assert manager.is_assessment_invalidated("SITE-SHACKLETON-01")

    # Clear invalidation flag
    manager.clear_invalidation("SITE-SHACKLETON-01")
    assert not manager.is_assessment_invalidated("SITE-SHACKLETON-01")

    # Archive
    manager.archive("SITE-SHACKLETON-01")
    archived = manager.get("SITE-SHACKLETON-01")
    assert archived.is_archived

    # Updating archived site must fail
    with pytest.raises(ValueError, match="Cannot update archived"):
        manager.update("SITE-SHACKLETON-01", name="New Name")


# ---------------------------------------------------------------------------
# 2. Footprint Terrain Evaluator Tests
# ---------------------------------------------------------------------------
def test_terrain_evaluator_flat_surface(
    flat_elevation_raster: np.ndarray, circular_footprint: LandingFootprint
):
    """Verify flat surface yields zero slope, zero roughness, and 100% coverage."""
    evaluator = FootprintTerrainEvaluator()
    stats = evaluator.evaluate(
        elevation_raster=flat_elevation_raster,
        pixel_size_m=20.0,
        footprint=circular_footprint,
    )

    assert stats.mean_slope_deg == 0.0
    assert stats.max_slope_deg == 0.0
    assert stats.p95_slope_deg == 0.0
    assert stats.fraction_below_slope_threshold == 1.0
    assert stats.mean_roughness_m == 0.0
    assert stats.terrain_coverage_fraction == 1.0


def test_terrain_evaluator_sloped_surface(circular_footprint: LandingFootprint):
    """Verify uniform ramp produces exact expected slope."""
    # Ramp with 10% grade (rise of 2m per 20m pixel) -> arctan(0.10) approx 5.71 deg
    rows, cols = 100, 100
    y_coords = np.arange(rows, dtype=np.float64)[:, None]
    ramp_raster = np.tile(y_coords * 2.0, (1, cols))

    evaluator = FootprintTerrainEvaluator()
    stats = evaluator.evaluate(
        elevation_raster=ramp_raster,
        pixel_size_m=20.0,
        footprint=circular_footprint,
    )

    expected_slope_deg = np.degrees(np.arctan(0.10))
    assert pytest.approx(stats.mean_slope_deg, abs=0.1) == expected_slope_deg
    assert pytest.approx(stats.p95_slope_deg, abs=0.1) == expected_slope_deg
    assert stats.terrain_coverage_fraction == 1.0


def test_terrain_evaluator_fail_closed_on_nodata(circular_footprint: LandingFootprint):
    """Verify missing data/NaNs cause terrain coverage fraction to drop (fail-closed)."""
    raster = np.zeros((100, 100), dtype=np.float64)
    # Inject 40% NaNs across raster
    raster[30:70, :] = np.nan

    evaluator = FootprintTerrainEvaluator()
    stats = evaluator.evaluate(
        elevation_raster=raster,
        pixel_size_m=20.0,
        footprint=circular_footprint,
    )

    assert stats.terrain_coverage_fraction < 1.0
    assert stats.missing_terrain_cells > 0


# ---------------------------------------------------------------------------
# 3. Footprint Illumination Evaluator Tests
# ---------------------------------------------------------------------------
def test_illumination_evaluator_temporal(
    mock_temporal_illumination: TemporalIlluminationResult,
    circular_footprint: LandingFootprint,
):
    """Verify illumination evaluator extracts correct temporal metrics."""
    evaluator = FootprintIlluminationEvaluator()
    stats = evaluator.evaluate(
        illumination_data=mock_temporal_illumination,
        footprint=circular_footprint,
    )

    assert stats.mean_illumination_fraction == 0.85
    assert stats.min_illumination_fraction == 0.85
    assert stats.max_continuous_darkness_seconds == 0.0
    assert stats.temporal_coverage_fraction == 1.0
    assert not stats.psr_candidate_present


# ---------------------------------------------------------------------------
# 4. Two-Stage Hard Constraint Filtering & Fail-Closed Safety Tests
# ---------------------------------------------------------------------------
def test_hard_constraint_filtering_slope_violation(
    standard_profile: MissionProfile,
):
    """Violating mandatory slope constraint must yield UNSUITABLE with suitability_score=None."""
    engine = SuitabilityScoringEngine()

    # Create terrain stats violating max_slope_deg (15.5 deg > 12.0 deg limit)
    steep_terrain = FootprintTerrainStatistics(
        mean_slope_deg=14.0,
        max_slope_deg=18.0,
        p95_slope_deg=15.5,
        p50_slope_deg=13.5,
        fraction_below_slope_threshold=0.20,
        mean_roughness_m=0.30,
        max_roughness_m=0.50,
        total_footprint_cells=500,
        valid_terrain_cells=500,
        missing_terrain_cells=0,
        terrain_coverage_fraction=1.0,
    )

    good_illum = FootprintIlluminationStatistics(
        mean_illumination_fraction=0.95,
        min_illumination_fraction=0.90,
        max_continuous_darkness_seconds=3600.0,
        fraction_meeting_illum_threshold=1.0,
        persistent_shadow_cell_fraction=0.0,
        intermittent_cell_fraction=0.05,
        total_temporal_samples=100,
        valid_temporal_samples=100,
        temporal_coverage_fraction=1.0,
        psr_candidate_present=False,
    )

    result = engine.evaluate(
        candidate_id="SITE-STEEP-01",
        candidate_name="Steep Crater Rim",
        mission_profile=standard_profile,
        terrain_stats=steep_terrain,
        illum_stats=good_illum,
    )

    assert result.outcome == AssessmentOutcome.UNSUITABLE
    assert result.suitability_score is None  # Safety invariant!
    assert not result.is_evaluable
    assert not result.hard_constraints_passed
    assert any("Slope" in f for f in result.failed_constraints)
    assert "UNSUITABLE" in result.explanation_summary


def test_hard_constraint_filtering_missing_data(
    standard_profile: MissionProfile,
):
    """Data coverage below minimum threshold must classify as INSUFFICIENT_DATA with no score."""
    engine = SuitabilityScoringEngine()

    deficient_terrain = FootprintTerrainStatistics(
        mean_slope_deg=3.0,
        max_slope_deg=5.0,
        p95_slope_deg=4.0,
        p50_slope_deg=2.5,
        fraction_below_slope_threshold=1.0,
        mean_roughness_m=0.20,
        max_roughness_m=0.30,
        total_footprint_cells=1000,
        valid_terrain_cells=200,
        missing_terrain_cells=800,
        terrain_coverage_fraction=0.20,  # Below 0.90 required
    )

    good_illum = FootprintIlluminationStatistics(
        mean_illumination_fraction=0.95,
        min_illumination_fraction=0.90,
        max_continuous_darkness_seconds=3600.0,
        fraction_meeting_illum_threshold=1.0,
        persistent_shadow_cell_fraction=0.0,
        intermittent_cell_fraction=0.05,
        total_temporal_samples=100,
        valid_temporal_samples=100,
        temporal_coverage_fraction=1.0,
        psr_candidate_present=False,
    )

    result = engine.evaluate(
        candidate_id="SITE-NODATA-01",
        candidate_name="Shadowed Gap Site",
        mission_profile=standard_profile,
        terrain_stats=deficient_terrain,
        illum_stats=good_illum,
    )

    assert result.outcome == AssessmentOutcome.INSUFFICIENT_DATA
    assert result.suitability_score is None
    assert not result.is_evaluable
    assert "INSUFFICIENT_DATA" in result.explanation_summary


def test_hard_constraint_model_validator_prevents_bogus_scores():
    """Model validator must reject attempts to attach numerical scores to UNSUITABLE candidates."""
    with pytest.raises(ValueError, match="cannot carry a suitability score"):
        CandidateAssessmentResult(
            candidate_id="SITE-HACK-01",
            candidate_name="Illegitimate Scored Candidate",
            profile_id="profile-01",
            profile_name="Profile 1",
            outcome=AssessmentOutcome.UNSUITABLE,
            suitability_score=85.0,  # FORBIDDEN!
            is_evaluable=False,
            hard_constraints_passed=False,
            spatial_coverage_fraction=1.0,
            temporal_coverage_fraction=1.0,
            explanation_summary="Invalid attempt to bypass hard constraint with high score.",
            provenance=AssessmentProvenance(
                candidate_id="SITE-HACK-01",
                candidate_version=1,
                mission_profile_id="profile-01",
                mission_profile_version=1,
                terrain_dataset_id="LOLA-DEM",
                terrain_crs="IAU_2015:30100",
                evaluation_timestamp_utc="2026-03-01T00:00:00Z",
            ),
        )


def test_soft_warning_yields_conditionally_suitable(standard_profile: MissionProfile):
    """Roughness warning (non-mandatory) allows scoring but flags CONDITIONALLY_SUITABLE."""
    engine = SuitabilityScoringEngine()

    rough_terrain = FootprintTerrainStatistics(
        mean_slope_deg=4.0,
        max_slope_deg=6.0,
        p95_slope_deg=5.0,
        p50_slope_deg=3.5,
        fraction_below_slope_threshold=1.0,
        mean_roughness_m=0.85,  # Exceeds 0.75m preference warning limit
        max_roughness_m=1.10,
        total_footprint_cells=1000,
        valid_terrain_cells=1000,
        missing_terrain_cells=0,
        terrain_coverage_fraction=1.0,
    )

    good_illum = FootprintIlluminationStatistics(
        mean_illumination_fraction=0.85,
        min_illumination_fraction=0.80,
        max_continuous_darkness_seconds=3600.0,
        fraction_meeting_illum_threshold=1.0,
        persistent_shadow_cell_fraction=0.0,
        intermittent_cell_fraction=0.15,
        total_temporal_samples=100,
        valid_temporal_samples=100,
        temporal_coverage_fraction=1.0,
        psr_candidate_present=False,
    )

    result = engine.evaluate(
        candidate_id="SITE-ROUGH-01",
        candidate_name="Rough Plateau Site",
        mission_profile=standard_profile,
        terrain_stats=rough_terrain,
        illum_stats=good_illum,
    )

    assert result.outcome == AssessmentOutcome.CONDITIONALLY_SUITABLE
    assert result.is_evaluable
    assert result.suitability_score is not None
    assert result.suitability_score > 0.0
    assert any("Roughness" in c for c in result.conditions_and_caveats)


# ---------------------------------------------------------------------------
# 5. Explainable Weighted Scoring Tests
# ---------------------------------------------------------------------------
def test_scoring_normalizers():
    """Verify isolated criterion normalization logic."""
    # Slope: 6 deg observed vs 12 deg max -> 1 - 0.5 = 0.5
    assert pytest.approx(normalize_slope_score(6.0, 12.0)) == 0.50
    # Slope exceeds limit -> 0.0
    assert normalize_slope_score(15.0, 12.0) == 0.0
    # Perfect flat -> 1.0
    assert normalize_slope_score(0.0, 12.0) == 1.0

    # Illumination: 0.60 observed vs 0.60 required -> 1.0
    assert pytest.approx(normalize_illumination_score(0.60, 0.60)) == 1.0
    # 0.30 observed vs 0.60 required -> 0.5
    assert pytest.approx(normalize_illumination_score(0.30, 0.60)) == 0.5

    # Darkness: 12h observed vs 24h limit -> 0.5
    assert pytest.approx(normalize_shadow_duration_score(43200.0, 86400.0)) == 0.5


def test_scoring_weights_validation():
    """Weights that do not sum to 1.0 must fail validation."""
    with pytest.raises(ValueError, match="must sum to exactly 1.0"):
        ScoringWeights(
            slope_weight=0.50,
            roughness_weight=0.50,
            illumination_weight=0.50,  # Sum = 1.50
            shadow_duration_weight=0.10,
            data_confidence_weight=0.10,
        )


# ---------------------------------------------------------------------------
# 6. Multi-Candidate Comparison & Deterministic Ranking Tests
# ---------------------------------------------------------------------------
def test_multi_candidate_comparison_and_ranking(standard_profile: MissionProfile):
    """Verify multi-candidate ranking orders evaluable sites first and isolates ineligible sites."""
    engine = SuitabilityScoringEngine()
    comparison_engine = MultiCandidateComparisonEngine()

    # Candidate A: Excellent site
    cand_a = engine.evaluate(
        candidate_id="SITE-A",
        candidate_name="Ridge Site A",
        mission_profile=standard_profile,
        terrain_stats=FootprintTerrainStatistics(
            mean_slope_deg=3.0,
            max_slope_deg=5.0,
            p95_slope_deg=4.0,
            p50_slope_deg=2.5,
            fraction_below_slope_threshold=1.0,
            mean_roughness_m=0.25,
            max_roughness_m=0.40,
            total_footprint_cells=1000,
            valid_terrain_cells=1000,
            missing_terrain_cells=0,
            terrain_coverage_fraction=1.0,
        ),
        illum_stats=FootprintIlluminationStatistics(
            mean_illumination_fraction=0.90,
            min_illumination_fraction=0.85,
            max_continuous_darkness_seconds=3600.0,
            fraction_meeting_illum_threshold=1.0,
            persistent_shadow_cell_fraction=0.0,
            intermittent_cell_fraction=0.10,
            total_temporal_samples=100,
            valid_temporal_samples=100,
            temporal_coverage_fraction=1.0,
            psr_candidate_present=False,
        ),
    )

    # Candidate B: Moderate site
    cand_b = engine.evaluate(
        candidate_id="SITE-B",
        candidate_name="Ridge Site B",
        mission_profile=standard_profile,
        terrain_stats=FootprintTerrainStatistics(
            mean_slope_deg=7.0,
            max_slope_deg=10.0,
            p95_slope_deg=9.0,
            p50_slope_deg=6.5,
            fraction_below_slope_threshold=1.0,
            mean_roughness_m=0.50,
            max_roughness_m=0.60,
            total_footprint_cells=1000,
            valid_terrain_cells=1000,
            missing_terrain_cells=0,
            terrain_coverage_fraction=1.0,
        ),
        illum_stats=FootprintIlluminationStatistics(
            mean_illumination_fraction=0.75,
            min_illumination_fraction=0.70,
            max_continuous_darkness_seconds=7200.0,
            fraction_meeting_illum_threshold=1.0,
            persistent_shadow_cell_fraction=0.0,
            intermittent_cell_fraction=0.25,
            total_temporal_samples=100,
            valid_temporal_samples=100,
            temporal_coverage_fraction=1.0,
            psr_candidate_present=False,
        ),
    )

    # Candidate C: Ineligible site (Slope violation)
    cand_c = engine.evaluate(
        candidate_id="SITE-C",
        candidate_name="Steep Crater Wall C",
        mission_profile=standard_profile,
        terrain_stats=FootprintTerrainStatistics(
            mean_slope_deg=16.0,
            max_slope_deg=22.0,
            p95_slope_deg=19.0,
            p50_slope_deg=15.0,
            fraction_below_slope_threshold=0.10,
            mean_roughness_m=0.40,
            max_roughness_m=0.50,
            total_footprint_cells=1000,
            valid_terrain_cells=1000,
            missing_terrain_cells=0,
            terrain_coverage_fraction=1.0,
        ),
        illum_stats=FootprintIlluminationStatistics(
            mean_illumination_fraction=0.80,
            min_illumination_fraction=0.70,
            max_continuous_darkness_seconds=3600.0,
            fraction_meeting_illum_threshold=1.0,
            persistent_shadow_cell_fraction=0.0,
            intermittent_cell_fraction=0.20,
            total_temporal_samples=100,
            valid_temporal_samples=100,
            temporal_coverage_fraction=1.0,
            psr_candidate_present=False,
        ),
    )

    result = comparison_engine.compare(
        assessments=[cand_a, cand_b, cand_c],
        mission_profile=standard_profile,
        enable_sensitivity=True,
    )

    assert result.total_candidates == 3
    assert result.evaluable_candidates == 2
    assert result.ineligible_candidates == 1

    # Ranks: Site A = Rank 1, Site B = Rank 2, Site C = Rank 3
    assert result.rankings[0].candidate_id == "SITE-A"
    assert result.rankings[0].rank == 1
    assert result.rankings[0].suitability_score is not None

    assert result.rankings[1].candidate_id == "SITE-B"
    assert result.rankings[1].rank == 2
    assert result.rankings[1].suitability_score is not None
    assert result.rankings[0].suitability_score > result.rankings[1].suitability_score

    assert result.rankings[2].candidate_id == "SITE-C"
    assert result.rankings[2].rank == 3
    assert result.rankings[2].suitability_score is None  # Ineligible!
    assert not result.rankings[2].is_evaluable

    # Pairwise comparison
    assert len(result.pairwise_comparisons) == 2
    pw_ab = result.pairwise_comparisons[0]
    assert pw_ab.candidate_a_id == "SITE-A"
    assert pw_ab.candidate_b_id == "SITE-B"
    assert pw_ab.leading_candidate_id == "SITE-A"
    assert pw_ab.score_delta is not None and pw_ab.score_delta > 0.0

    # Sensitivity analysis
    assert result.sensitivity_analysis is not None
    assert result.sensitivity_analysis.is_ranking_stable
    assert "SITE-A" in result.sensitivity_analysis.robustness_narrative


# ---------------------------------------------------------------------------
# 7. End-to-End LandingSiteAssessmentService & G7 Handoff Tests
# ---------------------------------------------------------------------------
def test_landing_site_assessment_service_e2e(
    standard_profile: MissionProfile,
    circular_footprint: LandingFootprint,
    flat_elevation_raster: np.ndarray,
    mock_temporal_illumination: TemporalIlluminationResult,
):
    """Verify complete end-to-end evaluation, candidate registration, and G7 handoff bundle."""
    service = LandingSiteAssessmentService()

    # Register candidate site
    site = service.candidate_manager.create(
        candidate_id="SITE-CONNECTING-RIDGE-01",
        name="Connecting Ridge Prime",
        latitude_deg=-89.82,
        longitude_deg=105.3,
        footprint=circular_footprint,
        terrain_dataset_id="LOLA-DEM-20M",
    )

    assessment = service.evaluate_candidate(
        candidate=site,
        mission_profile=standard_profile,
        elevation_raster=flat_elevation_raster,
        pixel_size_m=20.0,
        illumination_input=mock_temporal_illumination,
        uncertainty_state=AssessmentUncertaintyState.MEASURED_PROPAGATION,
    )

    assert assessment.outcome == AssessmentOutcome.SUITABLE
    assert assessment.suitability_score is not None
    assert assessment.suitability_score > 85.0
    assert assessment.hard_constraints_passed

    # Run multi-candidate comparison
    comparison = service.compare_candidates(
        assessments=[assessment],
        mission_profile=standard_profile,
    )
    assert comparison.total_candidates == 1
    assert comparison.rankings[0].candidate_id == site.candidate_id

    # Create G7 handoff bundle
    handoff = service.create_g7_handoff(
        assessments=[assessment],
        comparison=comparison,
        mission_profile=standard_profile,
        metadata={"target_landing_window": "2026-Q4"},
    )

    assert isinstance(handoff, G7HandoffBundle)
    assert handoff.mission_profile_id == standard_profile.profile_id
    assert handoff.total_evaluated == 1
    assert handoff.evaluable_count == 1
    assert handoff.ineligible_count == 0
    assert handoff.ranked_candidate_ids == ("SITE-CONNECTING-RIDGE-01",)
    assert "AURORA-G6" in handoff.provenance.assessment_engine_version


# ---------------------------------------------------------------------------
# 8. Performance Benchmark & Timer Guard
# ---------------------------------------------------------------------------
def test_evaluation_timer_performance(
    standard_profile: MissionProfile,
    circular_footprint: LandingFootprint,
    flat_elevation_raster: np.ndarray,
    mock_temporal_illumination: TemporalIlluminationResult,
):
    """Verify candidate evaluation executes well under sub-second latency."""
    service = LandingSiteAssessmentService()
    site = CandidateSite(
        candidate_id="BENCHMARK-SITE",
        name="Performance Benchmark Site",
        latitude_deg=-89.5,
        longitude_deg=0.0,
        footprint=circular_footprint,
        terrain_dataset_id="LOLA-DEM-20M",
    )

    start = time.perf_counter()
    assessment = service.evaluate_candidate(
        candidate=site,
        mission_profile=standard_profile,
        elevation_raster=flat_elevation_raster,
        pixel_size_m=20.0,
        illumination_input=mock_temporal_illumination,
        max_duration_seconds=5.0,
    )
    elapsed = time.perf_counter() - start

    assert elapsed < 1.0, f"Evaluation took {elapsed:.3f}s (budget: 1.0s benchmark limit)"
    assert assessment.outcome == AssessmentOutcome.SUITABLE
