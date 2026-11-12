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


# ---------------------------------------------------------------------------
# 9. Review Findings Verification & Mathematical Precision Tests
# ---------------------------------------------------------------------------
def test_candidate_repository_protocol_and_version_separation(circular_footprint: LandingFootprint):
    """Verify CandidateRepository protocol conformance, versioning, and fingerprinting."""
    from simulator.assessment.candidate.repository import CandidateRepository

    manager = CandidateSiteManager()
    assert isinstance(manager, CandidateRepository), (
        "CandidateSiteManager must conform to CandidateRepository"
    )

    site = manager.create(
        candidate_id="SITE-SEPARATION-01",
        name="Original Name",
        description="Original Description",
        latitude_deg=-89.8,
        longitude_deg=100.0,
        footprint=circular_footprint,
        terrain_dataset_id="LOLA-DEM-20M",
    )
    assert site.record_version == 1
    assert site.scientific_version == 1
    orig_fingerprint = site.scientific_fingerprint
    assert orig_fingerprint.startswith("SCI-")

    # 1. Non-scientific update: only name/description changes
    updated_cosmetic = manager.update(
        candidate_id="SITE-SEPARATION-01",
        name="Updated Name",
        description="Updated Description",
    )
    assert updated_cosmetic.record_version == 2
    assert updated_cosmetic.scientific_version == 1
    assert updated_cosmetic.version == 1
    assert updated_cosmetic.scientific_fingerprint == orig_fingerprint
    assert not manager.is_assessment_invalidated("SITE-SEPARATION-01")

    # 2. Scientific update: coordinates change
    updated_sci = manager.update(
        candidate_id="SITE-SEPARATION-01",
        latitude_deg=-89.85,
    )
    assert updated_sci.record_version == 3
    assert updated_sci.scientific_version == 2
    assert updated_sci.version == 2
    assert updated_sci.scientific_fingerprint != orig_fingerprint
    assert manager.is_assessment_invalidated("SITE-SEPARATION-01")


def test_terrain_evaluator_rms_and_mad_roughness(circular_footprint: LandingFootprint):
    """Verify mathematically accurate Residual RMS Roughness and MAD Roughness calculations."""
    from simulator.assessment.terrain.evaluator import FootprintTerrainEvaluator

    evaluator = FootprintTerrainEvaluator()
    # Create 50x50 elevation raster with known residual variation
    grid = np.zeros((50, 50), dtype=np.float64)
    # Add step pattern: center is +2m, outer is -2m
    grid[20:30, 20:30] = 4.0

    stats = evaluator.evaluate(
        elevation_raster=grid,
        pixel_size_m=5.0,
        footprint=circular_footprint,
    )
    assert stats.mean_roughness_m >= stats.mad_roughness_m, (
        "RMS roughness must be >= MAD roughness (Cauchy-Schwarz inequality)"
    )
    assert stats.mean_roughness_m > 0.0
    assert stats.mad_roughness_m > 0.0


def test_spatial_illumination_footprint_correspondence_and_fail_closed(
    circular_footprint: LandingFootprint,
    mock_temporal_illumination: TemporalIlluminationResult,
):
    """Verify spatial correspondence, footprint masking, and fail-closed unknown handling."""
    from simulator.simulation.contracts import (
        RaycastBoundaryPolicy,
        RaycastNoDataPolicy,
        ShadowComputationMethod,
        SimulationProvenance,
        SpatialShadowMapResult,
    )

    evaluator = FootprintIlluminationEvaluator()

    # 1. Temporal point result without spatial map -> is_spatial_footprint_resolved is False
    stats_point = evaluator.evaluate(
        illumination_data=mock_temporal_illumination,
        footprint=circular_footprint,
    )
    assert not stats_point.is_spatial_footprint_resolved
    assert any("unresolved" in n.lower() for n in stats_point.spatial_correspondence_notes)

    # 2. Spatial shadow map provided -> resolved is True and fail-closed on unknown cells
    height, width = 20, 20
    illum_mask = [[True if r < 10 else False for c in range(width)] for r in range(height)]
    shadow_mask = [
        [True if (r >= 10 and c < 15) else False for c in range(width)] for r in range(height)
    ]
    unknown_mask = [
        [True if (r >= 10 and c >= 15) else False for c in range(width)] for r in range(height)
    ]

    spatial_map = SpatialShadowMapResult(
        epoch_utc="2026-07-01T12:00:00Z",
        bounds_m=(-100.0, -100.0, 100.0, 100.0),
        width=width,
        height=height,
        resolution_m=10.0,
        solar_elevation_deg=2.5,
        solar_azimuth_deg=45.0,
        azimuth_defined=True,
        illumination_mask=tuple(tuple(r) for r in illum_mask),
        shadow_mask=tuple(tuple(r) for r in shadow_mask),
        unknown_mask=tuple(tuple(r) for r in unknown_mask),
        illuminated_cell_count=200,
        shadowed_cell_count=150,
        unknown_cell_count=50,
        partial_coverage_cell_count=0,
        boundary_policy=RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN,
        nodata_policy=RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
        method=ShadowComputationMethod.HORIZON_PROFILE,
        provenance=SimulationProvenance(
            terrain_dataset_id="LOLA-DEM-20M",
            terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
            calculation_method="RAYCAST",
        ),
    )

    stats_spatial = evaluator.evaluate_temporal(
        temporal_result=mock_temporal_illumination,
        footprint=circular_footprint,
        spatial_shadow_map=spatial_map,
    )
    assert stats_spatial.is_spatial_footprint_resolved
    assert stats_spatial.persistent_shadow_cell_fraction > 0.0
    assert any("fail-closed" in n.lower() for n in stats_spatial.spatial_correspondence_notes)


def test_continuous_uncertainty_penalty_scaling():
    """Verify continuous scaling of vertical uncertainty penalty in data confidence scoring."""
    from simulator.assessment.scoring.normalizers import normalize_data_confidence_score

    # Low uncertainty (0.05m vs max allowable 3.0m)
    score_low_err = normalize_data_confidence_score(
        terrain_coverage_fraction=1.0,
        illumination_coverage_fraction=1.0,
        has_measured_uncertainty=True,
        vertical_uncertainty_m=0.05,
        max_vertical_uncertainty_m=3.0,
    )

    # High uncertainty (2.8m vs max allowable 3.0m)
    score_high_err = normalize_data_confidence_score(
        terrain_coverage_fraction=1.0,
        illumination_coverage_fraction=1.0,
        has_measured_uncertainty=True,
        vertical_uncertainty_m=2.8,
        max_vertical_uncertainty_m=3.0,
    )

    # Unmeasured uncertainty
    score_unmeasured = normalize_data_confidence_score(
        terrain_coverage_fraction=1.0,
        illumination_coverage_fraction=1.0,
        has_measured_uncertainty=False,
    )

    assert score_low_err > score_high_err > score_unmeasured, (
        f"Expected {score_low_err} > {score_high_err} > {score_unmeasured}"
    )


def test_comparison_profile_compatibility_and_segregated_groups(
    standard_profile: MissionProfile,
):
    """Verify strict profile compatibility checking and segregated candidate output groupings."""
    engine = MultiCandidateComparisonEngine()

    prov = AssessmentProvenance(
        candidate_id="SITE-01",
        candidate_version=1,
        mission_profile_id=standard_profile.profile_id,
        mission_profile_version=standard_profile.version,
        terrain_dataset_id="LOLA-DEM",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
        evaluation_timestamp_utc="2026-07-01T12:00:00Z",
    )

    res_suitable = CandidateAssessmentResult(
        candidate_id="SITE-01",
        candidate_name="Site 1",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.SUITABLE,
        suitability_score=85.0,
        is_evaluable=True,
        hard_constraints_passed=True,
        conditions_and_caveats=(),
        failed_constraints=(),
        constraint_evaluations=(),
        criterion_scores=(),
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Suitable site.",
        provenance=prov,
    )

    res_insufficient = CandidateAssessmentResult(
        candidate_id="SITE-02",
        candidate_name="Site 2",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.INSUFFICIENT_DATA,
        suitability_score=None,
        is_evaluable=False,
        hard_constraints_passed=False,
        conditions_and_caveats=("Missing terrain coverage",),
        failed_constraints=(),
        constraint_evaluations=(),
        criterion_scores=(),
        spatial_coverage_fraction=0.6,
        temporal_coverage_fraction=1.0,
        explanation_summary="Insufficient data.",
        provenance=prov.model_copy(update={"candidate_id": "SITE-02"}),
    )

    res_unsuitable = CandidateAssessmentResult(
        candidate_id="SITE-03",
        candidate_name="Site 3",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.UNSUITABLE,
        suitability_score=None,
        is_evaluable=False,
        hard_constraints_passed=False,
        conditions_and_caveats=(),
        failed_constraints=("MAX_SLOPE",),
        constraint_evaluations=(),
        criterion_scores=(),
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Slope exceeded limit.",
        provenance=prov.model_copy(update={"candidate_id": "SITE-03"}),
    )

    comparison = engine.compare(
        assessments=[res_suitable, res_insufficient, res_unsuitable],
        mission_profile=standard_profile,
    )

    assert len(comparison.evaluable_rankings) == 1
    assert comparison.evaluable_rankings[0].candidate_id == "SITE-01"
    assert len(comparison.insufficient_data_candidates) == 1
    assert comparison.insufficient_data_candidates[0].candidate_id == "SITE-02"
    assert len(comparison.unsuitable_candidates) == 1
    assert comparison.unsuitable_candidates[0].candidate_id == "SITE-03"

    # Profile mismatch must raise ValueError
    with pytest.raises(ValueError, match="mismatch"):
        mismatched_prov = prov.model_copy(update={"mission_profile_id": "DIFFERENT-PROFILE"})
        bad_assessment = res_suitable.model_copy(update={"provenance": mismatched_prov})
        engine.compare(
            assessments=[bad_assessment],
            mission_profile=standard_profile,
        )


def test_shadow_map_georeferencing_and_footprint_alignment(
    circular_footprint: LandingFootprint,
    mock_temporal_illumination: TemporalIlluminationResult,
):
    """Verify shadow map georeferencing, bounds encompassment, and CRS alignment checks."""
    from simulator.simulation.contracts import (
        RaycastBoundaryPolicy,
        RaycastNoDataPolicy,
        ShadowComputationMethod,
        SimulationProvenance,
        SpatialShadowMapResult,
    )

    evaluator = FootprintIlluminationEvaluator()
    height, width = 10, 10
    mask_10x10 = tuple(tuple(True for _ in range(width)) for _ in range(height))

    # 1. Shadow map bounds too small to encompass footprint (radius 100m vs bounds [-20, 20])
    small_map = SpatialShadowMapResult(
        epoch_utc="2026-07-01T12:00:00Z",
        bounds_m=(-20.0, -20.0, 20.0, 20.0),
        width=width,
        height=height,
        resolution_m=4.0,
        solar_elevation_deg=2.5,
        solar_azimuth_deg=45.0,
        azimuth_defined=True,
        illumination_mask=mask_10x10,
        shadow_mask=tuple(tuple(False for _ in range(width)) for _ in range(height)),
        unknown_mask=tuple(tuple(False for _ in range(width)) for _ in range(height)),
        illuminated_cell_count=100,
        shadowed_cell_count=0,
        unknown_cell_count=0,
        partial_coverage_cell_count=0,
        boundary_policy=RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN,
        nodata_policy=RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
        method=ShadowComputationMethod.HORIZON_PROFILE,
        provenance=SimulationProvenance(
            terrain_dataset_id="LOLA-DEM-20M",
            terrain_crs=circular_footprint.crs,
            calculation_method="RAYCAST",
        ),
    )

    stats_small = evaluator.evaluate_temporal(
        temporal_result=mock_temporal_illumination,
        footprint=circular_footprint,
        spatial_shadow_map=small_map,
    )
    assert not stats_small.is_spatial_footprint_resolved
    assert any(
        "alignment incomplete" in n.lower() for n in stats_small.spatial_correspondence_notes
    )

    # 2. CRS mismatch
    mismatched_crs_map = small_map.model_copy(
        update={
            "bounds_m": (-150.0, -150.0, 150.0, 150.0),
            "provenance": SimulationProvenance(
                terrain_dataset_id="LOLA-DEM-20M",
                terrain_crs="MISMATCHED_CRS",
                calculation_method="RAYCAST",
            ),
        }
    )
    stats_crs = evaluator.evaluate_temporal(
        temporal_result=mock_temporal_illumination,
        footprint=circular_footprint,
        spatial_shadow_map=mismatched_crs_map,
    )
    assert not stats_crs.is_spatial_footprint_resolved
    assert any("crs" in n.lower() for n in stats_crs.spatial_correspondence_notes)


def test_rectangular_footprint_orientation_in_spatial_masking(
    mock_temporal_illumination: TemporalIlluminationResult,
):
    """Verify rectangular footprint orientation azimuth rotates spatial footprint body axes."""
    from simulator.assessment.terrain.evaluator import FootprintTerrainEvaluator
    from simulator.simulation.contracts import (
        RaycastBoundaryPolicy,
        RaycastNoDataPolicy,
        ShadowComputationMethod,
        SimulationProvenance,
        SpatialShadowMapResult,
    )

    # 20m width x 100m length
    fp_north = LandingFootprint(
        footprint_id="FP-RECT-N",
        center_latitude_deg=-89.8,
        center_longitude_deg=100.0,
        shape=FootprintShape.RECTANGULAR,
        width_m=20.0,
        length_m=100.0,
        orientation_azimuth_deg=0.0,  # Length along North/Y, Width along East/X
        crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
    )

    fp_east = LandingFootprint(
        footprint_id="FP-RECT-E",
        center_latitude_deg=-89.8,
        center_longitude_deg=100.0,
        shape=FootprintShape.RECTANGULAR,
        width_m=20.0,
        length_m=100.0,
        orientation_azimuth_deg=90.0,  # Rotated 90 deg: Length along East/X, Width along North/Y
        crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
    )

    # In terrain evaluator:
    terrain_eval = FootprintTerrainEvaluator()
    # 21x21 grid at 5m resolution (-50m to +50m)
    # Put a distinct bump at x = +30m, y = 0m (dx = +30, dy = 0)
    # For fp_north (width 20m, half_w 10m): x=+30m is OUTSIDE footprint
    # For fp_east (length 100m, half_l 50m): x=+30m is INSIDE footprint
    grid = np.zeros((21, 21), dtype=np.float64)
    # Center is index (10, 10). Cell at dx=+30m is col 10 + 6 = 16, row 10
    grid[10, 16] = 20.0

    stats_north = terrain_eval.evaluate(grid, pixel_size_m=5.0, footprint=fp_north)
    stats_east = terrain_eval.evaluate(grid, pixel_size_m=5.0, footprint=fp_east)

    # fp_east includes the bump, yielding higher roughness and slope
    assert stats_east.max_slope_deg > stats_north.max_slope_deg
    assert stats_east.mean_roughness_m > stats_north.mean_roughness_m

    # In illumination evaluator:
    illum_eval = FootprintIlluminationEvaluator()
    width_map, height_map = 21, 21
    # Shadow cell exclusively at dx = +30m (col 16, row 10)
    illum_mask = [[True for _ in range(width_map)] for _ in range(height_map)]
    shadow_mask = [[False for _ in range(width_map)] for _ in range(height_map)]
    illum_mask[10][16] = False
    shadow_mask[10][16] = True

    spatial_map = SpatialShadowMapResult(
        epoch_utc="2026-07-01T12:00:00Z",
        bounds_m=(-52.5, -52.5, 52.5, 52.5),
        width=width_map,
        height=height_map,
        resolution_m=5.0,
        solar_elevation_deg=2.5,
        solar_azimuth_deg=45.0,
        azimuth_defined=True,
        illumination_mask=tuple(tuple(r) for r in illum_mask),
        shadow_mask=tuple(tuple(r) for r in shadow_mask),
        unknown_mask=tuple(tuple(False for _ in range(width_map)) for _ in range(height_map)),
        illuminated_cell_count=440,
        shadowed_cell_count=1,
        unknown_cell_count=0,
        partial_coverage_cell_count=0,
        boundary_policy=RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN,
        nodata_policy=RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
        method=ShadowComputationMethod.HORIZON_PROFILE,
        provenance=SimulationProvenance(
            terrain_dataset_id="LOLA-DEM-20M",
            terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
            calculation_method="RAYCAST",
        ),
    )

    stats_illum_n = illum_eval.evaluate_temporal(
        temporal_result=mock_temporal_illumination,
        footprint=fp_north,
        spatial_shadow_map=spatial_map,
    )
    stats_illum_e = illum_eval.evaluate_temporal(
        temporal_result=mock_temporal_illumination,
        footprint=fp_east,
        spatial_shadow_map=spatial_map,
    )

    # fp_north excludes the shadow cell at x=+30m
    assert stats_illum_n.persistent_shadow_cell_fraction == 0.0
    # fp_east includes the shadow cell at x=+30m
    assert stats_illum_e.persistent_shadow_cell_fraction > 0.0


def test_comparison_engine_rejects_crs_and_terrain_dataset_differences(
    standard_profile: MissionProfile,
):
    """Verify comparison engine strictly rejects cross-CRS and cross-dataset evaluations."""
    engine = MultiCandidateComparisonEngine()

    prov_base = AssessmentProvenance(
        candidate_id="SITE-01",
        candidate_version=1,
        mission_profile_id=standard_profile.profile_id,
        mission_profile_version=standard_profile.version,
        terrain_dataset_id="LOLA-DEM",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
        evaluation_timestamp_utc="2026-07-01T12:00:00Z",
    )

    res_1 = CandidateAssessmentResult(
        candidate_id="SITE-01",
        candidate_name="Site 1",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.SUITABLE,
        suitability_score=85.0,
        is_evaluable=True,
        hard_constraints_passed=True,
        conditions_and_caveats=(),
        failed_constraints=(),
        constraint_evaluations=(),
        criterion_scores=(),
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Suitable site.",
        provenance=prov_base,
    )

    # 1. CRS Mismatch
    prov_crs_diff = prov_base.model_copy(
        update={"candidate_id": "SITE-02", "terrain_crs": "DIFFERENT_CRS"}
    )
    res_crs_diff = res_1.model_copy(update={"candidate_id": "SITE-02", "provenance": prov_crs_diff})
    with pytest.raises(ValueError, match="Terrain CRS mismatch"):
        engine.compare(assessments=[res_1, res_crs_diff], mission_profile=standard_profile)

    # 2. Terrain Dataset Mismatch
    prov_dataset_diff = prov_base.model_copy(
        update={"candidate_id": "SITE-03", "terrain_dataset_id": "OTHER_DEM_50M"}
    )
    res_dataset_diff = res_1.model_copy(
        update={"candidate_id": "SITE-03", "provenance": prov_dataset_diff}
    )
    with pytest.raises(ValueError, match="Terrain dataset mismatch"):
        engine.compare(assessments=[res_1, res_dataset_diff], mission_profile=standard_profile)


def test_sensitivity_invariance_across_all_canonical_scenarios(
    standard_profile: MissionProfile,
):
    """Verify hard-constraint invariance: ineligible candidates are NEVER scored in any scenario."""
    engine = MultiCandidateComparisonEngine()

    prov = AssessmentProvenance(
        candidate_id="SITE-A",
        candidate_version=1,
        mission_profile_id=standard_profile.profile_id,
        mission_profile_version=standard_profile.version,
        terrain_dataset_id="LOLA-DEM",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
        evaluation_timestamp_utc="2026-07-01T12:00:00Z",
    )

    res_a = CandidateAssessmentResult(
        candidate_id="SITE-A",
        candidate_name="Site A",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.SUITABLE,
        suitability_score=90.0,
        is_evaluable=True,
        hard_constraints_passed=True,
        conditions_and_caveats=(),
        failed_constraints=(),
        constraint_evaluations=(),
        criterion_scores=(),
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Site A",
        provenance=prov,
    )

    res_b = res_a.model_copy(
        update={
            "candidate_id": "SITE-B",
            "candidate_name": "Site B",
            "suitability_score": 80.0,
            "provenance": prov.model_copy(update={"candidate_id": "SITE-B"}),
        }
    )

    res_unsuitable = res_a.model_copy(
        update={
            "candidate_id": "SITE-UNSUITABLE",
            "candidate_name": "Site Unsuitable",
            "outcome": AssessmentOutcome.UNSUITABLE,
            "suitability_score": None,
            "is_evaluable": False,
            "hard_constraints_passed": False,
            "failed_constraints": ("MAX_SLOPE",),
            "provenance": prov.model_copy(update={"candidate_id": "SITE-UNSUITABLE"}),
        }
    )

    res_insufficient = res_a.model_copy(
        update={
            "candidate_id": "SITE-INSUFFICIENT",
            "candidate_name": "Site Insufficient",
            "outcome": AssessmentOutcome.INSUFFICIENT_DATA,
            "suitability_score": None,
            "is_evaluable": False,
            "hard_constraints_passed": False,
            "provenance": prov.model_copy(update={"candidate_id": "SITE-INSUFFICIENT"}),
        }
    )

    comparison = engine.compare(
        assessments=[res_a, res_b, res_unsuitable, res_insufficient],
        mission_profile=standard_profile,
        enable_sensitivity=True,
    )

    assert comparison.sensitivity_analysis is not None
    scenarios = comparison.sensitivity_analysis.scenarios
    assert len(scenarios) == 5, f"Expected 5 canonical scenarios, got {len(scenarios)}"

    for sc in scenarios:
        # Ineligible candidates must NEVER be ranked
        assert "SITE-UNSUITABLE" not in sc.rankings, (
            f"Hard constraint violation: SITE-UNSUITABLE ranked in '{sc.scenario_name}'"
        )
        assert "SITE-INSUFFICIENT" not in sc.rankings, (
            f"Hard constraint violation: SITE-INSUFFICIENT ranked in '{sc.scenario_name}'"
        )
        # Ineligible candidates must NEVER have scores
        assert "SITE-UNSUITABLE" not in sc.scores
        assert "SITE-INSUFFICIENT" not in sc.scores
        # Only evaluable sites are scored and ranked
        assert sc.rankings == ["SITE-A", "SITE-B"] or sc.rankings == ["SITE-B", "SITE-A"]


def test_g7_handoff_records_full_fingerprints_and_versions(
    standard_profile: MissionProfile,
    circular_footprint: LandingFootprint,
    flat_elevation_raster: np.ndarray,
    mock_temporal_illumination: TemporalIlluminationResult,
):
    """Verify G7HandoffBundle records candidate scientific fingerprints and versions."""
    service = LandingSiteAssessmentService()
    site = service.candidate_manager.create(
        candidate_id="SITE-G7-FP",
        name="G7 Provenance Site",
        latitude_deg=-89.8,
        longitude_deg=100.0,
        footprint=circular_footprint,
        terrain_dataset_id="LOLA-DEM",
    )

    assessment = service.evaluate_candidate(
        candidate=site,
        mission_profile=standard_profile,
        elevation_raster=flat_elevation_raster,
        pixel_size_m=20.0,
        illumination_input=mock_temporal_illumination,
    )

    comparison = service.compare_candidates(
        assessments=[assessment],
        mission_profile=standard_profile,
        enable_sensitivity=False,
    )

    g7_bundle = service.create_g7_handoff(
        assessments=[assessment],
        comparison=comparison,
        mission_profile=standard_profile,
    )

    assert "SITE-G7-FP" in g7_bundle.candidate_fingerprints
    fp = g7_bundle.candidate_fingerprints["SITE-G7-FP"]
    assert fp.startswith("SCI-")
    assert g7_bundle.candidate_versions["SITE-G7-FP"]["scientific_version"] == 1
    assert g7_bundle.candidate_versions["SITE-G7-FP"]["record_version"] == 1


def test_candidate_canonical_fingerprint_mismatch_rejection(
    circular_footprint: LandingFootprint,
):
    """Verify CandidateSite rejects mismatched scientific_fingerprint."""
    with pytest.raises(ValueError, match="does not match canonical fingerprint"):
        CandidateSite(
            candidate_id="SITE-MISMATCH",
            name="Mismatch Site",
            latitude_deg=-89.8,
            longitude_deg=100.0,
            footprint=circular_footprint,
            terrain_dataset_id="LOLA-DEM",
            scientific_fingerprint="SCI-FAKE-HASH",
        )


def test_comparison_rejects_duplicate_candidates_and_mismatched_profile_fingerprints(
    standard_profile: MissionProfile,
):
    """Verify MultiCandidateComparisonEngine rejects duplicates and mismatched profiles."""
    engine = MultiCandidateComparisonEngine()
    prov = AssessmentProvenance(
        candidate_id="SITE-01",
        candidate_version=1,
        mission_profile_id=standard_profile.profile_id,
        mission_profile_version=standard_profile.version,
        mission_profile_fingerprint=standard_profile.fingerprint,
        terrain_dataset_id="LOLA",
        terrain_crs="IAU_2015:30100",
        evaluation_timestamp_utc="2026-11-12T00:00:00Z",
    )
    assessment_1 = CandidateAssessmentResult(
        candidate_id="SITE-01",
        candidate_name="Site 1",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.SUITABLE,
        suitability_score=85.0,
        is_evaluable=True,
        hard_constraints_passed=True,
        conditions_and_caveats=(),
        failed_constraints=(),
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Nominal site",
        provenance=prov,
    )

    # 1. Duplicate candidate IDs
    with pytest.raises(ValueError, match="Duplicate candidate ID"):
        engine.compare(
            assessments=[assessment_1, assessment_1],
            mission_profile=standard_profile,
        )

    # 2. Mismatched profile fingerprint
    mismatched_assessment = assessment_1.model_copy(
        update={
            "provenance": assessment_1.provenance.model_copy(
                update={"mission_profile_fingerprint": "FINGERPRINT_DIFF"}
            )
        }
    )
    with pytest.raises(ValueError, match="Profile parameter mismatch"):
        engine.compare(
            assessments=[mismatched_assessment],
            mission_profile=standard_profile,
        )


def test_contracts_strict_outcome_and_score_consistency(
    standard_profile: MissionProfile,
):
    """Verify contracts strictly reject scores when hard constraints failed or data is
    insufficient.
    """
    prov = AssessmentProvenance(
        candidate_id="SITE-01",
        candidate_version=1,
        mission_profile_id=standard_profile.profile_id,
        mission_profile_version=standard_profile.version,
        mission_profile_fingerprint=standard_profile.fingerprint,
        terrain_dataset_id="LOLA",
        terrain_crs="IAU_2015:30100",
        evaluation_timestamp_utc="2026-11-12T00:00:00Z",
    )
    # Attempting to assign score to UNSUITABLE
    with pytest.raises(ValueError, match="cannot carry a suitability score"):
        CandidateAssessmentResult(
            candidate_id="SITE-01",
            candidate_name="Site 1",
            profile_id=standard_profile.profile_id,
            profile_name=standard_profile.name,
            outcome=AssessmentOutcome.UNSUITABLE,
            suitability_score=50.0,
            is_evaluable=False,
            hard_constraints_passed=False,
            conditions_and_caveats=(),
            failed_constraints=("MAX_SLOPE",),
            spatial_coverage_fraction=1.0,
            temporal_coverage_fraction=1.0,
            explanation_summary="Unsuitable candidate",
            provenance=prov,
        )

    # Attempting to assign score when hard_constraints_passed is False
    with pytest.raises(ValueError, match="cannot carry a suitability score"):
        CandidateAssessmentResult(
            candidate_id="SITE-01",
            candidate_name="Site 1",
            profile_id=standard_profile.profile_id,
            profile_name=standard_profile.name,
            outcome=AssessmentOutcome.INSUFFICIENT_DATA,
            suitability_score=75.0,
            is_evaluable=False,
            hard_constraints_passed=False,
            conditions_and_caveats=("Missing data",),
            failed_constraints=(),
            spatial_coverage_fraction=0.5,
            temporal_coverage_fraction=0.5,
            explanation_summary="Insufficient data",
            provenance=prov,
        )


def test_terrain_evaluator_nominal_area_accounting_on_truncated_raster():
    """Verify terrain evaluator bounds cell count to nominal area when raster is small."""
    evaluator = FootprintTerrainEvaluator()
    # Footprint with radius 200m (area ~ 125,663 m2 -> ~314 cells at 20m res)
    fp = LandingFootprint(
        footprint_id="FP-LARGE",
        center_latitude_deg=-89.5,
        center_longitude_deg=0.0,
        shape=FootprintShape.CIRCULAR,
        radius_m=200.0,
        resolution_m=20.0,
    )
    # Raster only 5x5 cells = 25 cells total (severely truncated relative to footprint)
    small_raster = np.zeros((5, 5), dtype=np.float32)
    stats = evaluator.evaluate(
        elevation_raster=small_raster,
        pixel_size_m=20.0,
        footprint=fp,
    )
    # Coverage fraction must be <= 25 / ~314 (~0.08), NOT 1.0!
    assert stats.terrain_coverage_fraction < 0.20
    assert stats.valid_terrain_cells <= 25


def test_service_g7_handoff_validations_and_ineligible_exclusion(
    standard_profile: MissionProfile,
):
    """Verify create_g7_handoff validates comparisons and excludes ineligible sites from
    preference.
    """
    service = LandingSiteAssessmentService()
    prov_a = AssessmentProvenance(
        candidate_id="SITE-A",
        candidate_version=1,
        candidate_fingerprint="SCI-A1",
        candidate_scientific_version=1,
        candidate_record_version=1,
        mission_profile_id=standard_profile.profile_id,
        mission_profile_version=standard_profile.version,
        mission_profile_fingerprint=standard_profile.fingerprint,
        terrain_dataset_id="LOLA",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
        evaluation_timestamp_utc="2026-11-12T00:00:00Z",
    )
    prov_b = AssessmentProvenance(
        candidate_id="SITE-B",
        candidate_version=1,
        candidate_fingerprint="SCI-B1",
        candidate_scientific_version=1,
        candidate_record_version=1,
        mission_profile_id=standard_profile.profile_id,
        mission_profile_version=standard_profile.version,
        mission_profile_fingerprint=standard_profile.fingerprint,
        terrain_dataset_id="LOLA",
        terrain_crs="IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC",
        evaluation_timestamp_utc="2026-11-12T00:00:00Z",
    )
    res_suitable = CandidateAssessmentResult(
        candidate_id="SITE-A",
        candidate_name="Site A",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.SUITABLE,
        suitability_score=85.0,
        is_evaluable=True,
        hard_constraints_passed=True,
        conditions_and_caveats=(),
        failed_constraints=(),
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Suitable site",
        provenance=prov_a,
    )
    res_unsuitable = CandidateAssessmentResult(
        candidate_id="SITE-B",
        candidate_name="Site B",
        profile_id=standard_profile.profile_id,
        profile_name=standard_profile.name,
        outcome=AssessmentOutcome.UNSUITABLE,
        suitability_score=None,
        is_evaluable=False,
        hard_constraints_passed=False,
        conditions_and_caveats=(),
        failed_constraints=("MAX_SLOPE",),
        spatial_coverage_fraction=1.0,
        temporal_coverage_fraction=1.0,
        explanation_summary="Unsuitable slope",
        provenance=prov_b,
    )

    comparison = service.compare_candidates(
        assessments=[res_suitable, res_unsuitable],
        mission_profile=standard_profile,
        enable_sensitivity=False,
    )

    handoff = service.create_g7_handoff(
        assessments=[res_suitable, res_unsuitable],
        comparison=comparison,
        mission_profile=standard_profile,
    )

    # Ineligible site must NOT be in ranked_candidate_ids preference
    assert res_unsuitable.candidate_id not in handoff.ranked_candidate_ids
    assert res_suitable.candidate_id in handoff.ranked_candidate_ids
    assert handoff.evaluable_count == 1
    assert handoff.ineligible_count == 1

    # But both assessments must remain in candidate_assessments for audit provenance
    assert len(handoff.candidate_assessments) == 2

    # Verification: common CRS derived correctly from assessments
    assert handoff.provenance.terrain_crs == "IAU_LUNAR_SOUTH_POLE_STEREOGRAPHIC"

    # Verification: rejecting mismatched candidate IDs
    with pytest.raises(ValueError, match="Comparison candidate IDs"):
        service.create_g7_handoff(
            assessments=[res_suitable],  # missing res_unsuitable
            comparison=comparison,
            mission_profile=standard_profile,
        )
