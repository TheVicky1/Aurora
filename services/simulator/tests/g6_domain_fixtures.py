"""Synthetic contract cases computed by the existing G6 engines; never live inputs."""

import numpy as np

from simulator.assessment.candidate.models import CandidateSite, LandingFootprint
from simulator.assessment.contracts import FootprintIlluminationStatistics
from simulator.assessment.mission.profile import MissionProfile
from simulator.assessment.scoring.engine import SuitabilityScoringEngine
from simulator.assessment.terrain.evaluator import FootprintTerrainEvaluator


def assessment_domain_fixtures() -> dict:
    footprint = LandingFootprint(
        footprint_id="SYNTHETIC-FOOTPRINT",
        center_latitude_deg=-89.8,
        center_longitude_deg=100.0,
        radius_m=80.0,
        resolution_m=20.0,
    )
    candidate = CandidateSite(
        candidate_id="SYNTHETIC-G6-CONTRACT",
        name="Synthetic contract fixture (not NASA data)",
        latitude_deg=footprint.center_latitude_deg,
        longitude_deg=footprint.center_longitude_deg,
        footprint=footprint,
        terrain_dataset_id="SYNTHETIC-CONTRACT-ONLY",
        created_at_utc="2026-11-14T00:00:00Z",
        updated_at_utc="2026-11-14T00:00:00Z",
    )
    profile = MissionProfile(profile_id="SYNTHETIC-PROFILE", name="Synthetic contract profile")
    illumination = FootprintIlluminationStatistics(
        mean_illumination_fraction=1.0,
        min_illumination_fraction=1.0,
        max_continuous_darkness_seconds=0.0,
        fraction_meeting_illum_threshold=1.0,
        persistent_shadow_cell_fraction=0.0,
        intermittent_cell_fraction=0.0,
        total_temporal_samples=3,
        valid_temporal_samples=3,
        temporal_coverage_fraction=1.0,
    )
    terrain = FootprintTerrainEvaluator()
    flat = terrain.evaluate(np.zeros((11, 11)), 20.0, footprint)
    ramp = terrain.evaluate(np.indices((11, 11))[1] * 20.0, 20.0, footprint)
    gentle_ramp = terrain.evaluate(np.indices((11, 11))[1] * 1.0, 20.0, footprint)
    engine = SuitabilityScoringEngine()
    timestamp = "2026-11-14T00:00:00Z"
    results = {
        "suitable": engine.evaluate_candidate(
            candidate=candidate,
            mission_profile=profile,
            terrain_stats=flat,
            illum_stats=illumination,
            evaluation_timestamp_utc=timestamp,
        ),
        "warning": engine.evaluate_candidate(
            candidate=candidate,
            mission_profile=profile,
            terrain_stats=gentle_ramp,
            illum_stats=illumination,
            evaluation_timestamp_utc=timestamp,
        ),
        "failed": engine.evaluate_candidate(
            candidate=candidate,
            mission_profile=profile,
            terrain_stats=ramp,
            illum_stats=illumination,
            evaluation_timestamp_utc=timestamp,
        ),
        "unknown": engine.evaluate_candidate(
            candidate=candidate,
            mission_profile=profile,
            terrain_stats=None,
            illum_stats=None,
            evaluation_timestamp_utc=timestamp,
        ),
    }
    return {
        "evidence": "SYNTHETIC_CONTRACT_TEST_ONLY; no HTTP, NASA or reference acceptance",
        "candidate": candidate.model_dump(mode="json"),
        "profile": profile.model_dump(mode="json"),
        "results": {name: result.model_dump(mode="json") for name, result in results.items()},
    }
