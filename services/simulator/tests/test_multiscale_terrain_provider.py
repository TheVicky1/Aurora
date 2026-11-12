"""Workstream D tests: Multi-scale tiers, PGDA envelopes, companion layers, conditional seams."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from simulator.contracts import LunarCoordinate
from simulator.data_validation import RedistributionTier, sha256_file
from simulator.geodesy import canonical_south_pole_crs, forward_polar_stereographic
from simulator.horizon.models import CoverageState, HorizonRequest
from simulator.terrain_adapter import (
    LdecSupportPolicy,
    MultiScaleHorizonApplicationService,
    MultiScaleLayerConfig,
    MultiScaleSeamPolicy,
    MultiScaleTerrainRayProvider,
    RealRasterSourceSpec,
    RealRasterTerrainProvider,
    RealTerrainIntegrityError,
    SeamBlendMode,
    TerrainProvider,
    TerrainTier,
)


def _write_polar_dem(
    path: Path,
    arr: np.ndarray,
    *,
    origin_x: float = -2000.0,
    origin_y: float = 2000.0,
    pixel_size_m: float = 50.0,
    nodata: float = -9999.0,
) -> Path:
    profile = {
        "driver": "GTiff",
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "count": 1,
        "dtype": "float32",
        "crs": canonical_south_pole_crs(),
        "transform": from_origin(origin_x, origin_y, pixel_size_m, pixel_size_m),
        "nodata": nodata,
        "tiled": False,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT="Area")
        dst.write(arr.astype(np.float32), 1)
    return path


def _make_spec(
    source_id: str,
    path: Path,
    *,
    product_id: str,
    redistribution_tier: RedistributionTier,
    res_m: float,
) -> RealRasterSourceSpec:
    return RealRasterSourceSpec(
        source_id=source_id,
        raster_path=path,
        expected_sha256=sha256_file(path),
        product_identifier=product_id,
        redistribution_tier=redistribution_tier,
        native_resolution_m=res_m,
    )


def test_multiscale_tier_switching_fallback_and_g2_redistribution_inheritance(
    tmp_path: Path,
) -> None:
    # Tier 1 covers [-1500, 1500] at 50m (val -1000), EXCEPT row 0..5 right hole = NoData
    arr1 = np.full((60, 60), -1000.0, dtype=np.float32)
    arr1[10:20, 28:32] = -9999.0  # North ray around ~500-1000m hits NoData if inside cutoff
    t1_path = _write_polar_dem(
        tmp_path / "t1.tif", arr1, origin_x=-1500.0, origin_y=1500.0, pixel_size_m=50.0
    )
    # Tier 2 covers [-2000, 2000] at 100m (val -1050)
    t2_path = _write_polar_dem(
        tmp_path / "t2.tif",
        np.full((40, 40), -1050.0, dtype=np.float32),
        origin_x=-2000.0,
        origin_y=2000.0,
        pixel_size_m=100.0,
    )
    # Tier 3 covers [-3000, 3000] at 200m (val -1100)
    t3_path = _write_polar_dem(
        tmp_path / "t3.tif",
        np.full((30, 30), -1100.0, dtype=np.float32),
        origin_x=-3000.0,
        origin_y=3000.0,
        pixel_size_m=200.0,
    )

    layers = [
        MultiScaleLayerConfig(
            _make_spec(
                "nac-t1",
                t1_path,
                product_id="NAC_DTM",
                redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
                res_m=5.0,
            ),
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            max_distance_m=400.0,
        ),
        MultiScaleLayerConfig(
            _make_spec(
                "pgda-78-t2",
                t2_path,
                product_id="PGDA-78-20M",
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                res_m=20.0,
            ),
            tier=TerrainTier.TIER_2_MID_FIELD,
            max_distance_m=800.0,
        ),
        MultiScaleLayerConfig(
            _make_spec(
                "lola-t3",
                t3_path,
                product_id="LOLA-4-GDR-PURE",
                redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
                res_m=240.0,
            ),
            tier=TerrainTier.TIER_3_FAR_FIELD,
            max_distance_m=1500.0,
        ),
    ]
    policy = MultiScaleSeamPolicy(
        tier1_max_distance_m=400.0,
        tier2_max_distance_m=800.0,
        tier3_max_distance_m=1500.0,
        seam_blend_mode=SeamBlendMode.UNBLENDED_EXPLICIT,
    )
    req = HorizonRequest(
        observer=LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1000.0),
        observer_height_m=2.0,
        azimuths_deg=(90.0,),
        maximum_distance_m=1200.0,
        sampling_interval_m=200.0,
    )
    res = MultiScaleHorizonApplicationService(policy=policy).calculate(req, layers)
    assert res.provenance.public_export_allowed is False
    assert res.provenance.redistribution_tier is RedistributionTier.PRIVATE_RESEARCH_ONLY
    assert len(res.provenance.ordered_sources) == 3
    assert res.provenance.multiscale_transitions >= 2

    # When only pure public PDS layers (NAC_DTM + LOLA-4-GDR-PURE) are bundled, export IS allowed.
    public_res = MultiScaleHorizonApplicationService(policy=policy).calculate(
        req, [layers[0], layers[2]]
    )
    assert public_res.provenance.public_export_allowed is True
    assert public_res.provenance.redistribution_tier is RedistributionTier.PUBLIC_ALLOWED


def test_multiscale_catalog_blocks_clones_and_pgda81_latitude_envelope(tmp_path: Path) -> None:
    t_path = _write_polar_dem(
        tmp_path / "dem.tif", np.full((16, 16), -500.0, dtype=np.float32), pixel_size_m=50.0
    )
    for blocked_id in ("PGDA-78-CLONES", "SLDEM2015", "WAC_GLD100"):
        with pytest.raises(RealTerrainIntegrityError, match="excluded/blocked|blocked G2-DEC-005"):
            MultiScaleLayerConfig(
                _make_spec(
                    "bad",
                    t_path,
                    product_id=blocked_id,
                    redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                    res_m=20.0,
                ),
                tier=TerrainTier.TIER_2_MID_FIELD,
            )

    # PGDA-81 strictly 87.5S-90S: disqualified at -86.0S, causing missing interval if no fallback.
    cx, cy = forward_polar_stereographic(-86.0, 0.0)
    pgda81_path = _write_polar_dem(
        tmp_path / "p81.tif",
        np.full((32, 32), -500.0, dtype=np.float32),
        origin_x=cx - 800.0,
        origin_y=cy + 800.0,
        pixel_size_m=50.0,
    )
    layer81 = MultiScaleLayerConfig(
        _make_spec(
            "p81",
            pgda81_path,
            product_id="PGDA-81-5M",
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            res_m=5.0,
        ),
        tier=TerrainTier.TIER_1_NEAR_FIELD,
    )
    with MultiScaleTerrainRayProvider([layer81]) as ms:
        sup = ms.samples_for_ray(
            LunarCoordinate(latitude_deg=-86.0, longitude_deg=0.0, elevation_datum_m=-500.0),
            azimuth_deg=0.0,
            maximum_distance_m=300.0,
            sampling_interval_m=100.0,
        )
        assert sup.coverage is CoverageState.UNKNOWN
        assert len(sup.missing_intervals) == 1


def test_conditional_cosine_blend_accepts_small_step_and_refuses_large_cliff(
    tmp_path: Path,
) -> None:
    fine_path = _write_polar_dem(
        tmp_path / "fine.tif",
        np.full((40, 40), -1000.0, dtype=np.float32),
        origin_x=-1000.0,
        origin_y=1000.0,
        pixel_size_m=50.0,
    )
    coarse_ok_path = _write_polar_dem(
        tmp_path / "coarse_ok.tif",
        np.full((20, 20), -1002.0, dtype=np.float32),
        origin_x=-1000.0,
        origin_y=1000.0,
        pixel_size_m=100.0,
    )
    coarse_cliff_path = _write_polar_dem(
        tmp_path / "coarse_cliff.tif",
        np.full((20, 20), -1020.0, dtype=np.float32),
        origin_x=-1000.0,
        origin_y=1000.0,
        pixel_size_m=100.0,
    )
    fine_layer = MultiScaleLayerConfig(
        _make_spec(
            "fine",
            fine_path,
            product_id="PGDA-78-5M",
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            res_m=5.0,
        ),
        tier=TerrainTier.TIER_1_NEAR_FIELD,
        max_distance_m=500.0,
    )
    ok_layer = MultiScaleLayerConfig(
        _make_spec(
            "coarse-ok",
            coarse_ok_path,
            product_id="PGDA-90-40M",
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            res_m=40.0,
        ),
        tier=TerrainTier.TIER_2_MID_FIELD,
        max_distance_m=1000.0,
    )
    cliff_layer = MultiScaleLayerConfig(
        _make_spec(
            "coarse-cliff",
            coarse_cliff_path,
            product_id="PGDA-90-40M",
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            res_m=40.0,
        ),
        tier=TerrainTier.TIER_2_MID_FIELD,
        max_distance_m=1000.0,
    )

    blend_policy = MultiScaleSeamPolicy(
        tier1_max_distance_m=500.0,
        tier2_max_distance_m=1000.0,
        seam_blend_mode=SeamBlendMode.CONDITIONAL_COSINE_ANNULUS,
        blend_annulus_width_m=200.0,
        max_blend_step_m=5.0,
    )
    with MultiScaleTerrainRayProvider([fine_layer, ok_layer], policy=blend_policy) as ms:
        sup = ms.samples_for_ray(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1000.0),
            azimuth_deg=0.0,
            maximum_distance_m=700.0,
            sampling_interval_m=100.0,
        )
        # At d=400m (center of [300, 500] annulus): cosine weight w = 0.5 -> elevation = -1001.0 m!
        sample_400 = [s for s in sup.samples if s.distance_m == pytest.approx(400.0)][0]
        assert sample_400.coordinate.resolved_elevation_datum_m() == pytest.approx(
            -1001.0, abs=1e-4
        )
        assert sample_400.source_id == "fine+coarse-ok"

    # Discontinuous 20m step (> 5m) must REFUSE conditional seam blending cleanly.
    with pytest.raises(RealTerrainIntegrityError, match="Conditional seam blending refused"):
        with MultiScaleTerrainRayProvider([fine_layer, cliff_layer], policy=blend_policy):
            pass


def test_ldec_zero_support_fallback_and_effres_propagation(tmp_path: Path) -> None:
    fine_path = _write_polar_dem(
        tmp_path / "fine_ldec.tif",
        np.full((32, 32), -900.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    # Mark LDEC == 0 everywhere beyond y > 150m to force coarse fallback on North ray d >= 200m
    ldec_arr = np.full((32, 32), 4.0, dtype=np.float32)
    ldec_arr[0:13, :] = 0.0
    ldec_path = _write_polar_dem(
        tmp_path / "ldec.tif",
        ldec_arr,
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    eff_path = _write_polar_dem(
        tmp_path / "effres.tif",
        np.full((32, 32), 12.5, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    fallback_path = _write_polar_dem(
        tmp_path / "fallback.tif",
        np.full((32, 32), -950.0, dtype=np.float32),
        origin_x=-1600.0,
        origin_y=1600.0,
        pixel_size_m=100.0,
    )

    layers = [
        MultiScaleLayerConfig(
            _make_spec(
                "fine-with-ldec",
                fine_path,
                product_id="PGDA-78-5M",
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                res_m=5.0,
            ),
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            ldec_spec=RealRasterSourceSpec(
                "ldec", ldec_path, sha256_file(ldec_path), product_identifier="PGDA-78-5M"
            ),
            effres_spec=RealRasterSourceSpec(
                "eff", eff_path, sha256_file(eff_path), product_identifier="PGDA-78-5M"
            ),
            ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
        ),
        MultiScaleLayerConfig(
            _make_spec(
                "coarse-fallback",
                fallback_path,
                product_id="PGDA-90-40M",
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                res_m=40.0,
            ),
            tier=TerrainTier.TIER_2_MID_FIELD,
        ),
    ]
    with MultiScaleTerrainRayProvider(layers) as ms:
        sup = ms.samples_for_ray(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0),
            azimuth_deg=0.0,
            maximum_distance_m=400.0,
            sampling_interval_m=100.0,
        )
        assert sup.samples[0].source_id == "fine-with-ldec"
        assert sup.samples[0].native_resolution_m == pytest.approx(5.0)
        assert sup.samples[0].effective_resolution_m == pytest.approx(12.5)
        # Beyond 150m LDEC==0 rejects fine layer -> switches deterministically to coarse-fallback
        assert any(s.source_id == "coarse-fallback" for s in sup.samples[1:])
        receipt = ms.build_provenance_receipt()
        assert receipt.ldec_zero_support_samples > 0
        assert receipt.ldec_nodata_samples == 0
        # NEAREST sampling preserves integer LDEC counts without bilinear artifacts.
        assert receipt.ldec_feathered_samples == 0
        assert receipt.to_dict()["ldec_zero_support_samples"] == receipt.ldec_zero_support_samples


def test_multiscale_open_cleans_up_primary_when_companion_fails_and_digest_tracks_composition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from simulator.terrain_adapter import BoundaryEdgePolicy, VerifiedRealRasterSession

    fine_path = _write_polar_dem(
        tmp_path / "fine_comp.tif",
        np.full((32, 32), -900.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    ldec_path = _write_polar_dem(
        tmp_path / "ldec_comp.tif",
        np.full((32, 32), 2.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    eff_path = _write_polar_dem(
        tmp_path / "eff_comp.tif",
        np.full((32, 32), 10.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    eff_alt_path = _write_polar_dem(
        tmp_path / "eff_comp_alt.tif",
        np.full((32, 32), 15.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )

    # Finding #5: failing companion open closes already-opened primary/LDEC sessions on that layer.
    closed_sources: list[str] = []
    real_close = VerifiedRealRasterSession.close

    def tracked_close(self_sess: VerifiedRealRasterSession) -> None:
        closed_sources.append(self_sess.spec.source_id)
        real_close(self_sess)

    monkeypatch.setattr(VerifiedRealRasterSession, "close", tracked_close)
    bad_eff_path = tmp_path / "missing_eff.tif"
    bad_eff_spec = RealRasterSourceSpec(
        "eff-missing", bad_eff_path, product_identifier="PGDA-78-5M"
    )
    broken_provider = MultiScaleTerrainRayProvider(
        [
            MultiScaleLayerConfig(
                _make_spec(
                    "fine-cleanup",
                    fine_path,
                    product_id="PGDA-78-5M",
                    redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                    res_m=5.0,
                ),
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                ldec_spec=RealRasterSourceSpec(
                    "ldec-cleanup",
                    ldec_path,
                    sha256_file(ldec_path),
                    product_identifier="PGDA-78-5M",
                ),
                effres_spec=bad_eff_spec,
            )
        ]
    )
    with pytest.raises(RealTerrainIntegrityError):
        broken_provider.open()
    assert "fine-cleanup" in closed_sources
    assert "ldec-cleanup" in closed_sources

    monkeypatch.undo()

    # Finding #6: bundle digest changes with composition params or companion checksums.
    req = HorizonRequest(
        observer=LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0),
        observer_height_m=2.0,
        azimuths_deg=(0.0,),
        maximum_distance_m=500.0,
        sampling_interval_m=100.0,
    )
    fine_spec = _make_spec(
        "fine-dig",
        fine_path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    ldec_spec = RealRasterSourceSpec(
        "ldec-dig", ldec_path, sha256_file(ldec_path), product_identifier="PGDA-78-5M"
    )
    eff_spec = RealRasterSourceSpec(
        "eff-dig", eff_path, sha256_file(eff_path), product_identifier="PGDA-78-5M"
    )

    base_res = MultiScaleHorizonApplicationService().calculate(
        req,
        [
            MultiScaleLayerConfig(
                fine_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=400.0,
                ldec_spec=ldec_spec,
                effres_spec=eff_spec,
                ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
            )
        ],
    )
    diff_cutoff = MultiScaleHorizonApplicationService().calculate(
        req,
        [
            MultiScaleLayerConfig(
                fine_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=450.0,
                ldec_spec=ldec_spec,
                effres_spec=eff_spec,
                ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
            )
        ],
    )
    diff_policy = MultiScaleHorizonApplicationService().calculate(
        req,
        [
            MultiScaleLayerConfig(
                fine_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=400.0,
                ldec_spec=ldec_spec,
                effres_spec=eff_spec,
                ldec_policy=LdecSupportPolicy.FLAG_INTERPOLATED_ONLY,
            )
        ],
    )
    diff_eff = MultiScaleHorizonApplicationService().calculate(
        req,
        [
            MultiScaleLayerConfig(
                fine_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=400.0,
                ldec_spec=ldec_spec,
                effres_spec=RealRasterSourceSpec(
                    "eff-dig",
                    eff_alt_path,
                    sha256_file(eff_alt_path),
                    product_identifier="PGDA-78-5M",
                ),
                ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
            )
        ],
    )
    diff_edge = MultiScaleHorizonApplicationService(
        boundary_edge_policy=BoundaryEdgePolicy.STRICT_CENTER_HULL
    ).calculate(
        req,
        [
            MultiScaleLayerConfig(
                fine_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=400.0,
                ldec_spec=ldec_spec,
                effres_spec=eff_spec,
                ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
            )
        ],
    )
    diff_annulus = MultiScaleHorizonApplicationService(
        policy=MultiScaleSeamPolicy(blend_annulus_width_m=250.0)
    ).calculate(
        req,
        [
            MultiScaleLayerConfig(
                fine_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=400.0,
                ldec_spec=ldec_spec,
                effres_spec=eff_spec,
                ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
            )
        ],
    )

    digests = {
        base_res.provenance.bundle_digest_sha256,
        diff_cutoff.provenance.bundle_digest_sha256,
        diff_policy.provenance.bundle_digest_sha256,
        diff_eff.provenance.bundle_digest_sha256,
        diff_edge.provenance.bundle_digest_sha256,
        diff_annulus.provenance.bundle_digest_sha256,
    }
    assert len(digests) == 6


def test_uncertainty_companion_propagation_blending_and_companion_clones_rejection(
    tmp_path: Path,
) -> None:
    import math

    fine_path = _write_polar_dem(
        tmp_path / "fine_unc.tif",
        np.full((32, 32), -1000.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    unc_fine_path = _write_polar_dem(
        tmp_path / "unc_fine.tif",
        np.full((32, 32), 1.2, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    coarse_path = _write_polar_dem(
        tmp_path / "coarse_unc.tif",
        np.full((32, 32), -1002.0, dtype=np.float32),
        origin_x=-1600.0,
        origin_y=1600.0,
        pixel_size_m=100.0,
    )
    unc_coarse_path = _write_polar_dem(
        tmp_path / "unc_coarse.tif",
        np.full((32, 32), 2.8, dtype=np.float32),
        origin_x=-1600.0,
        origin_y=1600.0,
        pixel_size_m=100.0,
    )

    fine_spec = _make_spec(
        "fine-unc",
        fine_path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    coarse_spec = _make_spec(
        "coarse-unc",
        coarse_path,
        product_id="PGDA-90-40M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=40.0,
    )
    unc_fine_spec = _make_spec(
        "fine-toterr",
        unc_fine_path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    unc_coarse_spec = _make_spec(
        "coarse-toterr",
        unc_coarse_path,
        product_id="PGDA-90-40M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=40.0,
    )

    # Blocked/non-NASA companion product (e.g. PGDA-78-CLONES) must fail at spec construction.
    with pytest.raises(RealTerrainIntegrityError):
        _make_spec(
            "bad-clones",
            unc_fine_path,
            product_id="PGDA-78-CLONES",
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            res_m=5.0,
        )

    blend_policy = MultiScaleSeamPolicy(
        tier1_max_distance_m=500.0,
        tier2_max_distance_m=1000.0,
        seam_blend_mode=SeamBlendMode.CONDITIONAL_COSINE_ANNULUS,
        blend_annulus_width_m=200.0,
        max_blend_step_m=5.0,
    )
    layers = [
        MultiScaleLayerConfig(
            fine_spec,
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            max_distance_m=500.0,
            uncertainty_spec=unc_fine_spec,
        ),
        MultiScaleLayerConfig(
            coarse_spec,
            tier=TerrainTier.TIER_2_MID_FIELD,
            max_distance_m=1000.0,
            uncertainty_spec=unc_coarse_spec,
        ),
    ]
    with MultiScaleTerrainRayProvider(layers, policy=blend_policy) as ms:
        sup = ms.samples_for_ray(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1000.0),
            azimuth_deg=0.0,
            maximum_distance_m=700.0,
            sampling_interval_m=100.0,
        )
        # Pure fine sample at d=100m
        assert sup.samples[0].elevation_uncertainty_m == pytest.approx(1.2)
        assert sup.samples[0].native_resolution_m == pytest.approx(5.0)
        assert sup.samples[0].effective_resolution_m is None
        # Blended sample at d=400m (w = 0.5) propagates conservative RSS uncertainty
        sample_400 = [s for s in sup.samples if s.distance_m == pytest.approx(400.0)][0]
        assert sample_400.elevation_uncertainty_m == pytest.approx(math.hypot(0.5 * 1.2, 0.5 * 2.8))
        # Pure coarse sample at d=600m
        sample_600 = [s for s in sup.samples if s.distance_m == pytest.approx(600.0)][0]
        assert sample_600.elevation_uncertainty_m == pytest.approx(2.8)
        receipt = ms.build_provenance_receipt()
        assert receipt.ordered_sources[0].uncertainty_checksum_sha256 == sha256_file(unc_fine_path)
        assert receipt.ordered_sources[0].to_dict()["uncertainty_checksum_sha256"] == sha256_file(
            unc_fine_path
        )


def test_ldec_nodata_distinct_from_zero_support_and_feathered_zone(tmp_path: Path) -> None:
    fine_path = _write_polar_dem(
        tmp_path / "fine_mix.tif",
        np.full((32, 32), -900.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    # Row mapping at 50m pixels, origin_y=800 (centers at 775 - 50*r):
    # y=100 falls across rows 13..14 (feathered 1.5), y=200 across rows 11..12 (zero 0.0),
    # y=300 across rows 9..10 (NoData -9999.0).
    ldec_arr = np.full((32, 32), 4.0, dtype=np.float32)
    ldec_arr[13:15, :] = 1.5
    ldec_arr[11:13, :] = 0.0
    ldec_arr[9:11, :] = -9999.0
    ldec_path = _write_polar_dem(
        tmp_path / "ldec_mix.tif",
        ldec_arr,
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    fallback_path = _write_polar_dem(
        tmp_path / "fallback_mix.tif",
        np.full((32, 32), -950.0, dtype=np.float32),
        origin_x=-1600.0,
        origin_y=1600.0,
        pixel_size_m=100.0,
    )

    layers = [
        MultiScaleLayerConfig(
            _make_spec(
                "fine-mix",
                fine_path,
                product_id="PGDA-78-5M",
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                res_m=5.0,
            ),
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            ldec_spec=RealRasterSourceSpec(
                "ldec-mix", ldec_path, sha256_file(ldec_path), product_identifier="PGDA-78-5M"
            ),
            ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
        ),
        MultiScaleLayerConfig(
            _make_spec(
                "coarse-mix",
                fallback_path,
                product_id="PGDA-90-40M",
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                res_m=40.0,
            ),
            tier=TerrainTier.TIER_2_MID_FIELD,
        ),
    ]
    with MultiScaleTerrainRayProvider(layers) as ms:
        sup = ms.samples_for_ray(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0),
            azimuth_deg=0.0,
            maximum_distance_m=300.0,
            sampling_interval_m=100.0,
        )
        # d=100m hits LDEC=1.5 (feathered), d=200m (0) and d=300m (NoData) fallback
        assert sup.samples[0].source_id == "fine-mix"
        assert sup.samples[1].source_id == "coarse-mix"
        assert sup.samples[2].source_id == "coarse-mix"
        receipt = ms.build_provenance_receipt()
        assert receipt.ldec_feathered_samples >= 1
        assert receipt.ldec_zero_support_samples >= 1
        assert receipt.ldec_nodata_samples >= 1
        assert receipt.to_dict()["ldec_nodata_samples"] == receipt.ldec_nodata_samples


def test_real_bundle_batch_adapter_calculate_many_single_open_lease(tmp_path: Path) -> None:
    from simulator.terrain_adapter import RealBundleBatchServiceAdapter

    fine_path = _write_polar_dem(
        tmp_path / "batch_fine.tif",
        np.full((32, 32), -900.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    coarse_path = _write_polar_dem(
        tmp_path / "batch_coarse.tif",
        np.full((32, 32), -910.0, dtype=np.float32),
        origin_x=-1600.0,
        origin_y=1600.0,
        pixel_size_m=100.0,
    )
    fine_spec = _make_spec(
        "batch-fine",
        fine_path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    coarse_spec = _make_spec(
        "batch-coarse",
        coarse_path,
        product_id="PGDA-90-40M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=40.0,
    )
    adapter = RealBundleBatchServiceAdapter(
        {
            "single-bundle": fine_spec,
            "multi-bundle": [
                MultiScaleLayerConfig(
                    fine_spec, tier=TerrainTier.TIER_1_NEAR_FIELD, max_distance_m=300.0
                ),
                MultiScaleLayerConfig(
                    coarse_spec, tier=TerrainTier.TIER_2_MID_FIELD, max_distance_m=600.0
                ),
            ],
        }
    )
    reqs = tuple(
        HorizonRequest(
            observer=LunarCoordinate(
                latitude_deg=-89.99, longitude_deg=float(i * 45), elevation_datum_m=-900.0
            ),
            observer_height_m=2.0,
            azimuths_deg=(0.0, 90.0),
            maximum_distance_m=500.0,
            sampling_interval_m=100.0,
        )
        for i in range(3)
    )
    single_batch = adapter.calculate_many(manifest_id="single-bundle", requests=reqs)
    assert len(single_batch) == 3
    assert all(item.provenance.open_count == 1 for item in single_batch)
    assert adapter.calculate_many(manifest_id="single-bundle", requests=()) == ()

    ms_batch = adapter.calculate_many(manifest_id="multi-bundle", requests=reqs)
    assert len(ms_batch) == 3
    assert all(item.provenance.open_count == 2 for item in ms_batch)
    single_ms = adapter.calculate_with_receipt(manifest_id="multi-bundle", request=reqs[0])
    assert ms_batch[0].provenance.bundle_digest_sha256 == single_ms.provenance.bundle_digest_sha256
    assert ms_batch[0].profile.directions[0].horizon_angle_deg == pytest.approx(
        single_ms.profile.directions[0].horizon_angle_deg
    )


def test_terrain_provider_protocol_conformance(tmp_path: Path) -> None:
    """Verify RealRasterTerrainProvider and MultiScaleTerrainRayProvider satisfy TerrainProvider."""
    arr = np.full((16, 16), -500.0, dtype=np.float32)
    path = _write_polar_dem(tmp_path / "test_dem.tif", arr, origin_x=-400.0, origin_y=400.0)
    spec = _make_spec(
        "test-single",
        path,
        product_id="PGDA-90-240M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=240.0,
    )

    from simulator.terrain_adapter.real_store import VerifiedRealRasterSession

    session = VerifiedRealRasterSession(spec)
    session.open()
    try:
        single_provider = RealRasterTerrainProvider(session)
        assert isinstance(single_provider, TerrainProvider)
        assert single_provider.source_id == "test-single"
        assert single_provider.native_resolution_m == 240.0
        meta = single_provider.get_metadata()
        assert meta["source_id"] == "test-single"
        assert "crs_wkt" in meta
        elev_arr = single_provider.get_elevation()
        assert elev_arr.shape == (16, 16)
    finally:
        session.close()

    cfg = MultiScaleLayerConfig(spec, tier=TerrainTier.TIER_3_FAR_FIELD)
    ms_provider = MultiScaleTerrainRayProvider([cfg])
    assert isinstance(ms_provider, TerrainProvider)
    with ms_provider:
        assert ms_provider.source_id == "test-single"
        assert ms_provider.native_resolution_m == 240.0
        meta = ms_provider.get_metadata()
        assert meta["source_id"] == "test-single"
        assert len(meta["tiers"]) == 1
        pt = ms_provider.sample_lat_lon(-90.0, 0.0)
        assert pt.in_bounds
        elev_ms = ms_provider.get_elevation()
        assert elev_ms.shape == (16, 16)


def test_seam_policy_discontinuity_detection_and_uncertainty_propagation(tmp_path: Path) -> None:
    """Finding 4: Verify boundary crossing, residual calculation, and uncertainty propagation."""
    import math

    from simulator.data_validation import BandRole
    from simulator.terrain_adapter.multiscale import (
        MultiScaleSeamPolicy,
        SeamBlendMode,
    )

    # Create Tier 1 fine raster at -500.0m with 1.0m uncertainty
    fine_arr = np.full((32, 32), -500.0, dtype=np.float32)
    fine_path = _write_polar_dem(
        tmp_path / "fine_dem.tif", fine_arr, pixel_size_m=5.0, origin_x=-80.0, origin_y=80.0
    )
    fine_unc_arr = np.full((32, 32), 1.0, dtype=np.float32)
    fine_unc_path = _write_polar_dem(
        tmp_path / "fine_unc.tif", fine_unc_arr, pixel_size_m=5.0, origin_x=-80.0, origin_y=80.0
    )

    # Create Tier 2 coarse raster at -480.0m (20.0m step > 5.0m limit) with 2.0m uncertainty
    coarse_arr = np.full((16, 16), -480.0, dtype=np.float32)
    coarse_path = _write_polar_dem(
        tmp_path / "coarse_dem.tif", coarse_arr, pixel_size_m=80.0, origin_x=-640.0, origin_y=640.0
    )
    coarse_unc_arr = np.full((16, 16), 2.0, dtype=np.float32)
    coarse_unc_path = _write_polar_dem(
        tmp_path / "coarse_unc.tif",
        coarse_unc_arr,
        pixel_size_m=80.0,
        origin_x=-640.0,
        origin_y=640.0,
    )

    fine_spec = _make_spec(
        "fine-5m",
        fine_path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    fine_unc_spec = RealRasterSourceSpec(
        source_id="fine-unc",
        raster_path=fine_unc_path,
        expected_sha256=sha256_file(fine_unc_path),
        product_identifier="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        band_role=BandRole.UNCERTAINTY,
        native_resolution_m=5.0,
    )
    coarse_spec = _make_spec(
        "coarse-80m",
        coarse_path,
        product_id="PGDA-90-80M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=80.0,
    )
    coarse_unc_spec = RealRasterSourceSpec(
        source_id="coarse-unc",
        raster_path=coarse_unc_path,
        expected_sha256=sha256_file(coarse_unc_path),
        product_identifier="PGDA-90-80M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        band_role=BandRole.UNCERTAINTY,
        native_resolution_m=80.0,
    )

    layers = [
        MultiScaleLayerConfig(
            fine_spec,
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            max_distance_m=50.0,
            uncertainty_spec=fine_unc_spec,
        ),
        MultiScaleLayerConfig(
            coarse_spec,
            tier=TerrainTier.TIER_2_MID_FIELD,
            max_distance_m=500.0,
            uncertainty_spec=coarse_unc_spec,
        ),
    ]

    policy = MultiScaleSeamPolicy(
        tier1_max_distance_m=50.0,
        tier2_max_distance_m=500.0,
        seam_blend_mode=SeamBlendMode.UNBLENDED_EXPLICIT,
        blend_annulus_width_m=20.0,
        max_blend_step_m=5.0,
        propagate_seam_uncertainty=True,
    )

    ms = MultiScaleTerrainRayProvider(layers, policy=policy)
    with ms:
        obs = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-500.0)
        sup = ms.samples_for_ray(
            obs, azimuth_deg=0.0, maximum_distance_m=100.0, sampling_interval_m=10.0
        )

        # 1. Native elevation preserved without silent averaging:
        # Near field points (<= 50m) must retain fine -500.0m native elevation
        sample_40 = next(s for s in sup.samples if abs(s.distance_m - 40.0) < 1e-3)
        assert sample_40.coordinate is not None
        assert sample_40.coordinate.elevation_datum_m == pytest.approx(-500.0)

        # In annulus (d=40m is in [30m, 50m]): step is 20m > 5m threshold!
        # Blending must NOT occur; uncertainty must be propagated in quadrature.
        assert sample_40.elevation_uncertainty_m is not None
        assert sample_40.elevation_uncertainty_m == pytest.approx(math.hypot(1.0, 20.0), rel=1e-3)

        # Check recorded transitions:
        trans = ms.transitions
        disc_trans = [t for t in trans if t.is_discontinuity]
        assert len(disc_trans) > 0
        assert disc_trans[0].local_elevation_residual_m == pytest.approx(20.0, abs=0.5)
        assert disc_trans[0].blended is False


def test_adaptive_ray_sampling_and_steep_terrain_refinement(tmp_path: Path) -> None:
    """Finding 5: Verify adaptive step generation, narrow ridge refinement, and convergence."""
    from simulator.terrain_adapter.multiscale import (
        AdaptiveRaySamplingPolicy,
        MultiScaleSeamPolicy,
        generate_adaptive_sample_distances,
    )

    # 1. Test distance generation
    policy = AdaptiveRaySamplingPolicy(
        tier1_step_m=5.0,
        tier2_step_m=25.0,
        tier3_step_m=80.0,
        seam_refinement_margin_m=50.0,
        seam_refinement_step_m=5.0,
    )
    seam_pol = MultiScaleSeamPolicy(tier1_max_distance_m=100.0, tier2_max_distance_m=500.0)
    dists = generate_adaptive_sample_distances(1000.0, policy, seam_pol)

    # Verify monotonicity
    assert all(dists[i] < dists[i + 1] for i in range(len(dists) - 1))
    assert dists[-1] == 1000.0

    # Near-field (d <= 100m) should step by 5.0m
    near_field_steps = [dists[i + 1] - dists[i] for i in range(15)]
    assert all(step == pytest.approx(5.0) for step in near_field_steps)

    # 2. Test steep terrain refinement and convergence on synthetic provider
    arr = np.full((80, 80), -500.0, dtype=np.float32)
    # Create sharp ridge at y = 80m to 110m (rows 18 to 24 in Tier 2, step=25m)
    arr[18:24, :] = -450.0
    path = _write_polar_dem(
        tmp_path / "ridge_dem.tif", arr, pixel_size_m=5.0, origin_x=-200.0, origin_y=200.0
    )
    spec = _make_spec(
        "ridge-5m",
        path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    seam_pol2 = MultiScaleSeamPolicy(tier1_max_distance_m=50.0, tier2_max_distance_m=300.0)
    cfg = MultiScaleLayerConfig(spec, tier=TerrainTier.TIER_1_NEAR_FIELD, max_distance_m=300.0)
    ms = MultiScaleTerrainRayProvider([cfg], policy=seam_pol2, adaptive_policy=policy)
    with ms:
        obs = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-500.0 + 2.0)
        # Verify steep terrain refinement dynamically inserts midpoint samples across ridge
        ray = ms.samples_for_ray(
            obs, azimuth_deg=0.0, maximum_distance_m=150.0, sampling_interval_m=5.0
        )
        steep_samples = [s for s in ray.samples if ":steep_refined" in str(s.source_id)]
        assert len(steep_samples) > 0

        # Verify convergence evaluation against uniform reference step
        conv = ms.evaluate_horizon_convergence(
            obs, azimuth_deg=90.0, maximum_distance_m=50.0, reference_step_m=2.5
        )
        assert conv["converged"] == 1.0
        assert conv["horizon_angle_error_deg"] < 0.05
        assert conv["adaptive_sample_count"] > 0


def test_observation_support_classification_propagation(tmp_path: Path) -> None:
    """Verify observation support classification (DIRECT, MULTI, INTERPOLATED) propagation."""
    from simulator.data_validation import BandRole
    from simulator.horizon.models import ObservationSupportClass

    dem_path = _write_polar_dem(
        tmp_path / "obs_dem.tif",
        np.full((32, 32), -800.0, dtype=np.float32),
        origin_x=-80.0,
        origin_y=80.0,
    )
    ldec_arr = np.full((32, 32), 1.0, dtype=np.float32)
    ldec_arr[0:8, :] = 0.0  # INTERPOLATED_ONLY
    ldec_arr[8:16, :] = 1.0  # DIRECTLY_OBSERVED
    ldec_arr[16:24, :] = 5.0  # MULTI_OBSERVATION
    ldec_arr[24:32, :] = 1.5  # FEATHERED_OR_TRANSITIONAL
    ldec_path = _write_polar_dem(tmp_path / "obs_ldec.tif", ldec_arr, origin_x=-80.0, origin_y=80.0)

    spec = _make_spec(
        "obs-layer",
        dem_path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    ldec_spec = RealRasterSourceSpec(
        "obs-ldec",
        ldec_path,
        sha256_file(ldec_path),
        product_identifier="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        band_role=BandRole.LDEC,
    )
    cfg = MultiScaleLayerConfig(
        spec,
        tier=TerrainTier.TIER_1_NEAR_FIELD,
        ldec_spec=ldec_spec,
        ldec_policy=LdecSupportPolicy.FLAG_INTERPOLATED_ONLY,
    )
    with MultiScaleTerrainRayProvider([cfg]) as ms:
        obs = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-800.0)
        sup = ms.samples_for_ray(
            obs, azimuth_deg=0.0, maximum_distance_m=60.0, sampling_interval_m=5.0
        )
        assert len(sup.samples) > 0
        for s in sup.samples:
            assert s.observation_support in {
                ObservationSupportClass.DIRECTLY_OBSERVED,
                ObservationSupportClass.MULTI_OBSERVATION,
                ObservationSupportClass.INTERPOLATED_ONLY,
                ObservationSupportClass.FEATHERED_OR_TRANSITIONAL,
            }


def test_multiscale_routing_policy_boundaries_and_fallback(tmp_path: Path) -> None:
    """Verify MultiScaleRoutingPolicy cutoffs, distance origin, and fallback."""
    from simulator.terrain_adapter.multiscale import MultiScaleRoutingPolicy

    # Monotonicity validation
    routing = MultiScaleRoutingPolicy(
        tier1_max_distance_m=100.0, tier2_max_distance_m=500.0, tier3_max_distance_m=2000.0
    )
    assert routing.distance_reference == "OBSERVER_RAY_ORIGIN"
    with pytest.raises(RealTerrainIntegrityError, match="must be strictly positive and monotonic"):
        MultiScaleRoutingPolicy(
            tier1_max_distance_m=500.0, tier2_max_distance_m=100.0, tier3_max_distance_m=2000.0
        )

    # Test integration into seam policy
    seam_pol = MultiScaleSeamPolicy(routing=routing)
    assert seam_pol.tier1_max_distance_m == 100.0
    assert seam_pol.tier2_max_distance_m == 500.0
    assert seam_pol.tier3_max_distance_m == 2000.0
    assert seam_pol.routing_policy.tier1_max_distance_m == 100.0


def test_tile_cache_stats_hit_miss_and_clear(tmp_path: Path) -> None:
    """Verify tile cache hit/miss counting, eviction tracking, memory bytes, and cache clearance."""
    dem_path = _write_polar_dem(
        tmp_path / "cache_dem.tif",
        np.full((32, 32), -500.0, dtype=np.float32),
        origin_x=-80.0,
        origin_y=80.0,
    )
    spec = _make_spec(
        "cache-layer",
        dem_path,
        product_id="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        res_m=5.0,
    )
    cfg = MultiScaleLayerConfig(spec, tier=TerrainTier.TIER_1_NEAR_FIELD)

    with MultiScaleTerrainRayProvider([cfg]) as ms:
        obs = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-500.0)
        # Cold pass: cache starts empty
        ms.clear_cache()
        stats_cold = ms.cache_stats()
        assert stats_cold["hits"] == 0
        assert stats_cold["misses"] == 0
        assert stats_cold["memory_bytes"] == 0

        # First raycast (cold execution)
        sup1 = ms.samples_for_ray(
            obs, azimuth_deg=0.0, maximum_distance_m=50.0, sampling_interval_m=5.0
        )
        assert len(sup1.samples) > 0
        stats_warm = ms.cache_stats()
        assert stats_warm["misses"] > 0
        assert stats_warm["cached_tiles"] > 0
        assert stats_warm["memory_bytes"] > 0

        # Second raycast over same ray (warm execution)
        prev_hits = stats_warm["hits"]
        sup2 = ms.samples_for_ray(
            obs, azimuth_deg=0.0, maximum_distance_m=50.0, sampling_interval_m=5.0
        )
        assert len(sup2.samples) > 0
        stats_warmer = ms.cache_stats()
        assert stats_warmer["hits"] > prev_hits

        # Clear cache resets metrics
        ms.clear_cache()
        stats_reset = ms.cache_stats()
        assert stats_reset["hits"] == 0
        assert stats_reset["misses"] == 0
