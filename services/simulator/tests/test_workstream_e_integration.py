"""Workstream E tests: M2 batch/comparison/G2-DEC-003 integration and G4 handoff."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from simulator.candidate_analysis import (
    BatchCalculationConfiguration,
    BatchExecutionStatus,
    CandidateBatchOrchestrator,
    CandidateExecutionStatus,
    CandidateSite,
    ComparisonEligibility,
    ExecutionMode,
    IncompatibilityReason,
    ProvenanceUniformityState,
    compare_candidate_batch,
    compare_candidate_pair,
)
from simulator.contracts import LunarCoordinate
from simulator.data_validation import RedistributionTier, sha256_file
from simulator.geodesy import MOON_ME_NAIF_FRAME_ID, NAIF_MOON_BODY_ID, canonical_south_pole_crs
from simulator.horizon.models import HorizonRequest
from simulator.terrain_adapter import (
    MultiScaleLayerConfig,
    MultiScaleSeamPolicy,
    RealBundleBatchServiceAdapter,
    RealRasterSourceSpec,
    SeamBlendMode,
    TerrainTier,
    build_g4_observer_handoff,
)


def _write_polar_dem(path: Path, val: float, *, pixel_size_m: float = 100.0) -> Path:
    arr = np.full((32, 32), val, dtype=np.float32)
    profile = {
        "driver": "GTiff",
        "width": 32,
        "height": 32,
        "count": 1,
        "dtype": "float32",
        "crs": canonical_south_pole_crs(),
        "transform": from_origin(-1600.0, 1600.0, pixel_size_m, pixel_size_m),
        "nodata": -9999.0,
        "tiled": False,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT="Area")
        dst.write(arr, 1)
    return path


def test_m2_batch_and_comparison_over_multiscale_real_bundle_with_path_redaction(
    tmp_path: Path,
) -> None:
    t1_path = _write_polar_dem(tmp_path / "secret_site_nac.tif", -2000.0, pixel_size_m=100.0)
    t2_path = _write_polar_dem(tmp_path / "secret_pgda90.tif", -2001.0, pixel_size_m=100.0)
    t3_path = _write_polar_dem(tmp_path / "secret_lola_pure.tif", -2001.0, pixel_size_m=100.0)

    ms_bundle = [
        MultiScaleLayerConfig(
            RealRasterSourceSpec(
                source_id="nac-tier1",
                raster_path=t1_path,
                expected_sha256=sha256_file(t1_path),
                product_identifier="NAC_DTM",
                redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
                native_resolution_m=5.0,
            ),
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            max_distance_m=400.0,
        ),
        MultiScaleLayerConfig(
            RealRasterSourceSpec(
                source_id="pgda-tier2",
                raster_path=t2_path,
                expected_sha256=sha256_file(t2_path),
                product_identifier="PGDA-90-40M",
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                native_resolution_m=40.0,
            ),
            tier=TerrainTier.TIER_2_MID_FIELD,
            max_distance_m=1200.0,
        ),
    ]
    public_bundle = [
        ms_bundle[0],
        MultiScaleLayerConfig(
            RealRasterSourceSpec(
                source_id="lola-tier3",
                raster_path=t3_path,
                expected_sha256=sha256_file(t3_path),
                product_identifier="LOLA-4-GDR-PURE",
                redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
                native_resolution_m=240.0,
            ),
            tier=TerrainTier.TIER_3_FAR_FIELD,
            max_distance_m=1200.0,
        ),
    ]

    policy = MultiScaleSeamPolicy(
        tier1_max_distance_m=400.0,
        tier2_max_distance_m=1200.0,
        tier3_max_distance_m=1200.0,
        seam_blend_mode=SeamBlendMode.UNBLENDED_EXPLICIT,
    )
    adapter = RealBundleBatchServiceAdapter(
        {
            "pgda-multiscale": ms_bundle,
            "public-multiscale": public_bundle,
        },
        policy=policy,
    )
    orchestrator = CandidateBatchOrchestrator(adapter)
    candidates = [
        CandidateSite(
            candidate_id="site-alpha",
            coordinate=LunarCoordinate(
                latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-2000.0
            ),
        ),
        CandidateSite(
            candidate_id="site-beta",
            coordinate=LunarCoordinate(
                latitude_deg=-89.99, longitude_deg=45.0, elevation_datum_m=-2000.0
            ),
        ),
    ]
    config_pgda = BatchCalculationConfiguration(
        manifest_id="pgda-multiscale",
        observer_height_m=2.0,
        azimuths_deg=(0.0, 90.0, 180.0, 270.0),
        maximum_distance_m=800.0,
        sampling_interval_m=200.0,
        execution_mode=ExecutionMode.CONCURRENT,
        max_concurrent_calculations=2,
    )

    batch_pgda = orchestrator.calculate(candidates, configuration=config_pgda)
    assert batch_pgda.status is BatchExecutionStatus.COMPLETED
    assert batch_pgda.summary.provenance.uniformity_state is ProvenanceUniformityState.UNIFORM
    assert batch_pgda.summary.provenance.redistribution_tier == "PRIVATE_RESEARCH_ONLY"
    assert batch_pgda.summary.provenance.public_export_allowed is False
    assert len(batch_pgda.outcomes[0].provenance.ordered_sources) == 2

    comp_pgda = compare_candidate_batch(batch_pgda)
    assert len(comp_pgda.pairs) == 1
    assert comp_pgda.pairs[0].eligibility is ComparisonEligibility.ELIGIBLE_MUTUAL_COMPLETE

    # Serialize ALL batch/summary/comparison outputs and verify ZERO local filesystem paths leak.
    for payload in (
        batch_pgda.to_dict(),
        batch_pgda.summary.to_dict(),
        comp_pgda.to_dict(),
    ):
        dumped = json.dumps(payload)
        assert str(tmp_path) not in dumped
        assert tmp_path.name not in dumped
        assert "secret_site_nac" not in dumped

    # Pure public PDS bundle enables public export, and M2.4 blocks cross-bundle comparison.
    config_public = BatchCalculationConfiguration(
        manifest_id="public-multiscale",
        observer_height_m=2.0,
        azimuths_deg=(0.0, 90.0, 180.0, 270.0),
        maximum_distance_m=800.0,
        sampling_interval_m=200.0,
    )
    batch_public = orchestrator.calculate(candidates, configuration=config_public)
    assert batch_public.summary.provenance.redistribution_tier == "PUBLIC_ALLOWED"
    assert batch_public.summary.provenance.public_export_allowed is True

    cross_pair = compare_candidate_pair(
        batch_pgda.outcomes[0], batch_public.outcomes[1], configuration=config_pgda
    )
    assert cross_pair.eligibility is ComparisonEligibility.INCOMPATIBLE
    assert IncompatibilityReason.DATASET_CHECKSUM_MISMATCH in cross_pair.incompatibility_reasons


def test_shared_integrity_failure_blocks_remaining_candidates_and_g4_handoff(
    tmp_path: Path,
) -> None:
    bad_path = _write_polar_dem(tmp_path / "tampered.tif", -1000.0)
    bad_spec = RealRasterSourceSpec(
        source_id="tampered-dem",
        raster_path=bad_path,
        expected_sha256="0" * 64,  # Intentional checksum mismatch
        product_identifier="PGDA-78-20M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        native_resolution_m=20.0,
    )
    adapter = RealBundleBatchServiceAdapter({"broken-bundle": bad_spec})
    orchestrator = CandidateBatchOrchestrator(adapter)
    candidates = [
        CandidateSite(
            candidate_id="cand-1",
            coordinate=LunarCoordinate(
                latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1000.0
            ),
        ),
        CandidateSite(
            candidate_id="cand-2",
            coordinate=LunarCoordinate(
                latitude_deg=-89.99, longitude_deg=90.0, elevation_datum_m=-1000.0
            ),
        ),
    ]
    config = BatchCalculationConfiguration(
        manifest_id="broken-bundle",
        observer_height_m=2.0,
        azimuths_deg=(0.0,),
        maximum_distance_m=400.0,
        sampling_interval_m=200.0,
    )
    batch = orchestrator.calculate(candidates, configuration=config)
    assert batch.status is BatchExecutionStatus.ABORTED
    assert batch.outcomes[0].status is CandidateExecutionStatus.FAILED
    assert batch.outcomes[1].status is CandidateExecutionStatus.BLOCKED

    # Clean G3 -> G4 observer body-fixed handoff contract check
    req = HorizonRequest(
        observer=LunarCoordinate(
            latitude_deg=-89.5, longitude_deg=120.0, elevation_datum_m=-2100.0
        ),
        observer_height_m=2.5,
        azimuths_deg=(0.0,),
        maximum_distance_m=400.0,
        sampling_interval_m=200.0,
    )
    handoff = build_g4_observer_handoff(req)
    assert handoff.naif_body_id == NAIF_MOON_BODY_ID
    assert handoff.naif_frame_id == MOON_ME_NAIF_FRAME_ID
    assert handoff.frame == "MOON_ME"
