"""Overarching Landing-Site Assessment Service for Project Aurora Gate G6."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

import numpy as np

from simulator.assessment.candidate.manager import CandidateSiteManager
from simulator.assessment.candidate.models import CandidateSite
from simulator.assessment.comparison.engine import MultiCandidateComparisonEngine
from simulator.assessment.comparison.models import MultiCandidateComparisonResult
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
from simulator.assessment.mission.profile import MissionProfile
from simulator.assessment.scoring.engine import SuitabilityScoringEngine
from simulator.assessment.terrain.evaluator import FootprintTerrainEvaluator
from simulator.simulation.contracts import (
    G6HandoffBundle,
    SpatialShadowMapResult,
    TemporalIlluminationResult,
)


class LandingSiteAssessmentService:
    """Facade coordinating mission-specific landing site evaluation, scoring, and comparison."""

    def __init__(
        self,
        candidate_manager: CandidateSiteManager | None = None,
        terrain_evaluator: FootprintTerrainEvaluator | None = None,
        illumination_evaluator: FootprintIlluminationEvaluator | None = None,
        scoring_engine: SuitabilityScoringEngine | None = None,
        comparison_engine: MultiCandidateComparisonEngine | None = None,
    ) -> None:
        self._candidate_manager = candidate_manager or CandidateSiteManager()
        self._terrain_evaluator = terrain_evaluator or FootprintTerrainEvaluator()
        self._illum_evaluator = illumination_evaluator or FootprintIlluminationEvaluator()
        self._scoring_engine = scoring_engine or SuitabilityScoringEngine()
        self._comparison_engine = comparison_engine or MultiCandidateComparisonEngine()

    @property
    def candidate_manager(self) -> CandidateSiteManager:
        """Access the thread-safe candidate repository."""
        return self._candidate_manager

    def evaluate_candidate(
        self,
        candidate: CandidateSite,
        mission_profile: MissionProfile,
        elevation_raster: np.ndarray | None = None,
        pixel_size_m: float = 20.0,
        illumination_input: G6HandoffBundle | TemporalIlluminationResult | None = None,
        spatial_shadow_map: SpatialShadowMapResult | None = None,
        uncertainty_state: AssessmentUncertaintyState = AssessmentUncertaintyState.UNMODELLED,
        max_duration_seconds: float = 5.0,
    ) -> CandidateAssessmentResult:
        """Evaluate a single candidate site across footprint terrain, illumination, and profile."""
        start_time = time.perf_counter()

        # 1. Evaluate Footprint Terrain
        terrain_stats: FootprintTerrainStatistics | None = None
        if elevation_raster is not None:
            terrain_stats = self._terrain_evaluator.evaluate(
                elevation_raster=elevation_raster,
                pixel_size_m=pixel_size_m,
                footprint=candidate.footprint,
            )

        # 2. Evaluate Footprint Illumination
        illum_stats: FootprintIlluminationStatistics | None = None
        if illumination_input is not None:
            illum_stats = self._illum_evaluator.evaluate(
                illumination_data=illumination_input,
                footprint=candidate.footprint,
                spatial_shadow_map=spatial_shadow_map,
            )

        # 3. Two-Stage Hard Constraint Filtering and Weighted Scoring
        assessment = self._scoring_engine.evaluate(
            candidate=candidate,
            mission_profile=mission_profile,
            terrain_stats=terrain_stats,
            illum_stats=illum_stats,
            uncertainty_state=uncertainty_state,
        )

        elapsed = time.perf_counter() - start_time
        if elapsed > max_duration_seconds:
            # Append timing caveat if exceeded
            caveats = list(assessment.conditions_and_caveats)
            caveats.append(
                f"Timing warning: Elapsed {elapsed:.3f}s exceeded {max_duration_seconds:.1f}s."
            )
            assessment = assessment.model_copy(update={"conditions_and_caveats": tuple(caveats)})

        return assessment

    def compare_candidates(
        self,
        assessments: list[CandidateAssessmentResult],
        mission_profile: MissionProfile,
        enable_sensitivity: bool = True,
        max_duration_seconds: float = 5.0,
    ) -> MultiCandidateComparisonResult:
        """Rank and differentiate multiple evaluated candidate sites under a mission profile."""
        return self._comparison_engine.compare(
            assessments=assessments,
            mission_profile=mission_profile,
            enable_sensitivity=enable_sensitivity,
            max_duration_seconds=max_duration_seconds,
        )

    def create_g7_handoff(
        self,
        assessments: list[CandidateAssessmentResult],
        comparison: MultiCandidateComparisonResult,
        mission_profile: MissionProfile,
        metadata: dict[str, Any] | None = None,
    ) -> G7HandoffBundle:
        """Package verified G6 assessment results into a traceable Gate G7 handoff bundle."""
        if not assessments:
            raise ValueError("Cannot create G7 handoff bundle with empty assessments.")

        # Validate comparison against mission profile
        if comparison.mission_profile_id != mission_profile.profile_id:
            raise ValueError(
                f"Comparison profile ID '{comparison.mission_profile_id}' does not match "
                f"mission profile ID '{mission_profile.profile_id}'."
            )
        if str(comparison.profile_version) != str(mission_profile.version):
            raise ValueError(
                f"Comparison profile version '{comparison.profile_version}' does not match "
                f"mission profile version '{mission_profile.version}'."
            )

        # Validate comparison candidate IDs and counts match supplied assessments
        comparison_ids = {r.candidate_id for r in comparison.rankings}
        assessment_ids = {a.candidate_id for a in assessments}
        if comparison_ids != assessment_ids:
            raise ValueError(
                f"Comparison candidate IDs {comparison_ids} do not match assessment IDs "
                f"{assessment_ids}."
            )
        if comparison.total_candidates != len(assessments):
            raise ValueError(
                f"Comparison total candidates ({comparison.total_candidates}) does not match "
                f"assessment count ({len(assessments)})."
            )

        for a in assessments:
            if a.provenance.mission_profile_id != mission_profile.profile_id:
                raise ValueError(
                    f"Assessment for candidate '{a.candidate_id}' evaluated under profile "
                    f"'{a.provenance.mission_profile_id}', expected '{mission_profile.profile_id}'."
                )

        now_utc = datetime.now(UTC).isoformat()
        # Build preference IDs strictly from evaluable rankings
        # (ineligible excluded from preference)
        ranked_ids = tuple(r.candidate_id for r in comparison.evaluable_rankings)

        evaluable_count = sum(
            1
            for a in assessments
            if a.outcome
            in (
                AssessmentOutcome.SUITABLE,
                AssessmentOutcome.CONDITIONALLY_SUITABLE,
            )
        )
        ineligible_count = len(assessments) - evaluable_count

        # Derive common CRS from validated assessments rather than hardcoding
        terrain_crss = {a.provenance.terrain_crs for a in assessments if a.provenance.terrain_crs}
        if len(terrain_crss) > 1:
            raise ValueError(f"Assessments use multiple conflicting terrain CRSs: {terrain_crss}")
        suite_crs = next(iter(terrain_crss)) if terrain_crss else "IAU_2015:30100"

        combined_provenance = AssessmentProvenance(
            candidate_id="MULTI_CANDIDATE_SUITE",
            candidate_version=1,
            mission_profile_id=mission_profile.profile_id,
            mission_profile_version=mission_profile.version,
            mission_profile_fingerprint=mission_profile.fingerprint,
            terrain_dataset_id="COMPOSITE_TERRAIN_SUITE",
            terrain_crs=suite_crs,
            evaluation_timestamp_utc=now_utc,
            metadata={
                "candidate_count": str(len(assessments)),
                "evaluable_count": str(evaluable_count),
                "ineligible_count": str(ineligible_count),
            },
        )

        fps: dict[str, str] = {}
        vers: dict[str, dict[str, int]] = {}
        for a in assessments:
            if a.provenance.candidate_fingerprint:
                fps[a.candidate_id] = a.provenance.candidate_fingerprint
            vers[a.candidate_id] = {
                "scientific_version": a.provenance.candidate_scientific_version,
                "record_version": a.provenance.candidate_record_version,
            }

        return G7HandoffBundle(
            mission_profile_id=mission_profile.profile_id,
            mission_profile_name=mission_profile.name,
            profile_version=mission_profile.version,
            candidate_assessments=tuple(assessments),
            ranked_candidate_ids=ranked_ids,
            candidate_fingerprints=fps,
            candidate_versions=vers,
            total_evaluated=len(assessments),
            evaluable_count=evaluable_count,
            ineligible_count=ineligible_count,
            handoff_timestamp_utc=now_utc,
            provenance=combined_provenance,
            metadata=metadata or {},
        )
