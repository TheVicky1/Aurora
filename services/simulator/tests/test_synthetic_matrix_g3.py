"""Workstream F 23-scenario G3 synthetic validation matrix (S01..S23)."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.enums import Resampling
from rasterio.transform import Affine, from_origin

from simulator.acquisition import (
    AcquisitionGovernanceError,
    cross_validate_pds_label_with_geotiff,
    validate_acquisition_url,
    validate_safe_archive_member,
)
from simulator.api.main import app
from simulator.candidate_analysis import (
    BatchCalculationConfiguration,
    BatchExecutionStatus,
    CandidateBatchOrchestrator,
    CandidateSite,
    ComparisonEligibility,
    compare_candidate_batch,
)
from simulator.contracts import LunarCoordinate
from simulator.data_validation import (
    MultiscaleOverlapStatus,
    RedistributionTier,
    inspect_file_signature,
    normalize_raster_to_cog,
    sha256_file,
    validate_multiscale_overlap,
)
from simulator.data_validation.models import PixelRegistration
from simulator.geodesy import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
    GeodesyError,
    PixelGridGeometry,
    canonical_south_pole_crs,
    compare_analytical_vs_proj,
    forward_polar_stereographic,
    observer_body_fixed_state,
    parse_lunar_polar_stereographic_crs,
    ray_point_on_sphere,
    validate_signed_elevation_datum_m,
)
from simulator.horizon.models import CoverageState, HorizonRequest
from simulator.terrain_adapter import (
    LdecSupportPolicy,
    MultiScaleHorizonApplicationService,
    MultiScaleLayerConfig,
    MultiScaleSeamPolicy,
    MultiScaleTerrainRayProvider,
    RealBundleBatchServiceAdapter,
    RealHorizonApplicationService,
    RealHorizonCancellationError,
    RealRasterSnapshotMode,
    RealRasterSourceSpec,
    RealRasterTerrainProvider,
    RealTerrainIntegrityError,
    SamplingMode,
    SeamBlendMode,
    TerrainTier,
    VerifiedRealRasterSession,
)


def _tif(
    path: Path,
    arr: np.ndarray,
    *,
    ox: float = -1600.0,
    oy: float = 1600.0,
    res: float = 100.0,
    nodata: float | None = -9999.0,
    reg: str = "Area",
    crs=None,
    overviews: bool = False,
) -> Path:
    profile = {
        "driver": "GTiff",
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "count": 1,
        "dtype": "float64" if arr.dtype == np.float64 else "float32",
        "crs": canonical_south_pole_crs() if crs is None else crs,
        "transform": from_origin(ox, oy, res, res),
        "nodata": nodata,
        "tiled": False,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT=reg)
        dst.write(arr.astype(profile["dtype"]), 1)
    if overviews:
        with rasterio.open(path, "r+") as ds:
            ds.build_overviews([2], Resampling.average)
    return path


@pytest.mark.parametrize(
    "scenario",
    [
        "S01_variant_a_proj_parity",
        "S02_legacy_variant_b_and_conflict",
        "S03_reject_earth_moon_pa_ellipsoid",
        "S04_signed_elevation_physical_radius",
        "S05_observer_radial_mast_separation",
        "S06_area_point_tiepoint_registration",
        "S07_south_pole_singularity_safety",
        "S08_antimeridian_continuity",
        "S09_bilinear_tilted_plane_accuracy",
        "S10_nearest_cell_exactness",
        "S11_base_ifd0_ignores_overviews",
        "S12_bounded_lru_single_open_single_hash",
        "S13_nodata_nan_never_zero",
        "S14_oob_partial_missing_intervals",
        "S15_nondestructive_cog_normalization",
        "S16_tamper_and_cancel_cleanup",
        "S17_concurrent_two_worker_isolation",
        "S18_multiscale_tiers_and_g2_inheritance",
        "S19_catalog_clones_sldem_pgda81_gates",
        "S20_conditional_cosine_blend_vs_refusal",
        "S21_ldec_effres_companion_layers",
        "S22_m2_batch_comparison_path_redaction",
        "S23_acquisition_guards_lbl_and_api_503",
    ],
)
def test_g3_synthetic_validation_matrix_23_scenarios(scenario: str, tmp_path: Path) -> None:
    """Execute each G3 23-scenario validation check deterministically."""
    if scenario == "S01_variant_a_proj_parity":
        summary = compare_analytical_vs_proj(((-89.0, 0.0), (-85.5, 90.0), (-88.0, -135.0)))
        assert summary.provisional is True
        assert summary.max_forward_error_m < 1e-6

    elif scenario == "S02_legacy_variant_b_and_conflict":
        vb = parse_lunar_polar_stereographic_crs(
            "+proj=stere +lat_0=-90 +lat_ts=-90 +lon_0=0 +R=1737400 +units=m +no_defs"
        )
        assert vb.scale_factor_k0 == pytest.approx(1.0)
        with pytest.raises(GeodesyError):
            parse_lunar_polar_stereographic_crs(
                "+proj=stere +lat_0=-90 +lat_ts=-80 +k=1.0 +R=1737400 +units=m +no_defs"
            )

    elif scenario == "S03_reject_earth_moon_pa_ellipsoid":
        for bad in ("EPSG:3032", "+proj=stere +lat_0=-90 +a=1738000 +b=1736000 +units=m +no_defs"):
            with pytest.raises(GeodesyError):
                parse_lunar_polar_stereographic_crs(bad)

    elif scenario == "S04_signed_elevation_physical_radius":
        assert validate_signed_elevation_datum_m(-9500.0) == -9500.0
        assert validate_signed_elevation_datum_m(10800.0) == 10800.0
        with pytest.raises(ValueError):
            validate_signed_elevation_datum_m(-1_737_400.0)

    elif scenario == "S05_observer_radial_mast_separation":
        state = observer_body_fixed_state(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-2500.0),
            observer_height_m=3.0,
        )
        assert state.position_me_m[2] == pytest.approx(-(1_737_400.0 - 2500.0 + 3.0))

    elif scenario == "S06_area_point_tiepoint_registration":
        grid_area = PixelGridGeometry(
            Affine.translation(0.0, 100.0) * Affine.scale(10.0, -10.0),
            10,
            10,
            PixelRegistration.AREA,
        )
        grid_over = PixelGridGeometry(
            Affine.translation(0.0, 100.0) * Affine.scale(10.0, -10.0),
            10,
            10,
            PixelRegistration.POINT,
            declared_center_tiepoint_override=True,
        )
        assert grid_area.projected_to_bilinear_grid(5.0, 95.0) == pytest.approx((0.0, 0.0))
        assert grid_over.projected_to_bilinear_grid(0.0, 100.0) == pytest.approx((0.0, 0.0))

    elif scenario == "S07_south_pole_singularity_safety":
        for az in (0.0, 90.0, 180.0, 270.0):
            lat, _ = ray_point_on_sphere(-90.0, 0.0, az, 1000.0)
            assert lat > -90.0

    elif scenario == "S08_antimeridian_continuity":
        p_e = ray_point_on_sphere(-89.5, 179.9, 90.0, 2000.0)
        x0, y0 = forward_polar_stereographic(-89.5, 179.9, CANONICAL_SOUTH_POLE_STERE_SPEC)
        x1, y1 = forward_polar_stereographic(p_e[0], p_e[1], CANONICAL_SOUTH_POLE_STERE_SPEC)
        assert abs(x1 - x0) + abs(y1 - y0) < 3000.0

    elif scenario == "S09_bilinear_tilted_plane_accuracy":
        c = -800.0 + (np.arange(16) + 0.5) * 100.0
        r = 800.0 - (np.arange(16) + 0.5) * 100.0
        xx, yy = np.meshgrid(c, r)
        p = _tif(
            tmp_path / "s09.tif",
            (-1500.0 + 0.01 * xx + 0.02 * yy).astype(np.float64),
            ox=-800.0,
            oy=800.0,
        )
        with VerifiedRealRasterSession(
            RealRasterSourceSpec("s09", p, sha256_file(p), product_identifier="PGDA-78-5M")
        ) as s:
            prov = RealRasterTerrainProvider(s, sampling_mode=SamplingMode.BILINEAR)
            assert prov.sample_projected(137.0, -214.0).elevation_m == pytest.approx(
                -1500.0 + 1.37 - 4.28, abs=1e-9
            )

    elif scenario == "S10_nearest_cell_exactness":
        arr = np.array([[10.0, 20.0], [30.0, 40.0]], dtype=np.float32)
        p = _tif(tmp_path / "s10.tif", arr, ox=0.0, oy=200.0, res=100.0)
        with VerifiedRealRasterSession(
            RealRasterSourceSpec("s10", p, sha256_file(p), product_identifier="PGDA-78-5M")
        ) as s:
            prov = RealRasterTerrainProvider(s, sampling_mode=SamplingMode.NEAREST)
            assert prov.sample_projected(10.0, 190.0).elevation_m == pytest.approx(10.0)

    elif scenario == "S11_base_ifd0_ignores_overviews":
        arr = np.tile(np.array([[-10.0, 10.0]], dtype=np.float32), (32, 16))
        p = _tif(tmp_path / "s11.tif", arr, overviews=True)
        with VerifiedRealRasterSession(
            RealRasterSourceSpec("s11", p, sha256_file(p), product_identifier="PGDA-78-5M")
        ) as s:
            prov = RealRasterTerrainProvider(s, sampling_mode=SamplingMode.NEAREST)
            assert prov.sample_projected(-1550.0, 1550.0).elevation_m == pytest.approx(-10.0)

    elif scenario == "S12_bounded_lru_single_open_single_hash":
        p = _tif(tmp_path / "s12.tif", np.full((32, 32), -500.0, dtype=np.float32))
        spec = RealRasterSourceSpec("s12", p, sha256_file(p), product_identifier="PGDA-78-5M")
        res = RealHorizonApplicationService(max_cached_tiles=2).calculate(
            HorizonRequest(
                LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-500.0),
                2.0,
                (0.0, 90.0, 180.0),
                600.0,
                200.0,
            ),
            spec,
        )
        assert res.provenance.open_count == 1
        assert res.provenance.sha256_check_count == 1

    elif scenario == "S13_nodata_nan_never_zero":
        arr = np.full((32, 32), -800.0, dtype=np.float32)
        arr[:, :] = -9999.0
        p = _tif(tmp_path / "s13.tif", arr)
        with VerifiedRealRasterSession(
            RealRasterSourceSpec("s13", p, sha256_file(p), product_identifier="PGDA-78-5M")
        ) as s:
            sup = RealRasterTerrainProvider(s).samples_for_ray(
                LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-800.0),
                0.0,
                400.0,
                200.0,
            )
            assert sup.coverage is CoverageState.UNKNOWN

    elif scenario == "S14_oob_partial_missing_intervals":
        p = _tif(
            tmp_path / "s14.tif",
            np.full((8, 8), -800.0, dtype=np.float32),
            ox=-200.0,
            oy=200.0,
            res=50.0,
        )
        with VerifiedRealRasterSession(
            RealRasterSourceSpec("s14", p, sha256_file(p), product_identifier="PGDA-78-5M")
        ) as s:
            sup = RealRasterTerrainProvider(s).samples_for_ray(
                LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-800.0),
                0.0,
                600.0,
                100.0,
            )
            assert sup.coverage is CoverageState.PARTIAL
            assert len(sup.missing_intervals) >= 1

    elif scenario == "S15_nondestructive_cog_normalization":
        raw = np.full((32, 32), -400.0, dtype=np.float32)
        raw[0, 0] = -9999.0
        p = _tif(tmp_path / "s15.tif", raw)
        sha = sha256_file(p)
        norm = normalize_raster_to_cog(p, tmp_path / "s15_norm.tif", sha, block_size=16)
        assert sha256_file(p) == sha and norm.tile_count == 4

    elif scenario == "S16_tamper_and_cancel_cleanup":
        p = _tif(tmp_path / "s16.tif", np.full((16, 16), -400.0, dtype=np.float32))
        tdir = tmp_path / "snaps"
        svc = RealHorizonApplicationService(
            snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY, temporary_parent=tdir
        )

        class CancelEng:
            def __init__(self, _):
                pass

            def calculate(self, _):
                raise RealHorizonCancellationError("stop")

        with pytest.raises(RealHorizonCancellationError):
            svc.calculate(
                HorizonRequest(
                    LunarCoordinate(
                        latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-400.0
                    ),
                    1.0,
                    (0.0,),
                    200.0,
                    100.0,
                ),
                RealRasterSourceSpec("s16", p, sha256_file(p), product_identifier="PGDA-78-5M"),
                engine_factory=CancelEng,
            )
        assert list(tdir.glob("*")) == []

    elif scenario == "S17_concurrent_two_worker_isolation":
        p = _tif(tmp_path / "s17.tif", np.full((32, 32), -400.0, dtype=np.float32))
        spec = RealRasterSourceSpec("s17", p, sha256_file(p), product_identifier="PGDA-78-5M")
        svc = RealHorizonApplicationService()
        req1 = HorizonRequest(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-400.0),
            1.0,
            (0.0, 90.0),
            400.0,
            200.0,
        )
        req2 = HorizonRequest(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-398.0),
            1.0,
            (0.0, 90.0),
            400.0,
            200.0,
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(svc.calculate, req1, spec)
            f2 = pool.submit(svc.calculate, req2, spec)
            res1 = f1.result()
            res2 = f2.result()
        assert len(res1.profile.directions) == 2
        assert len(res2.profile.directions) == 2
        assert res1.provenance.open_count == 1
        assert res2.provenance.open_count == 1
        assert res1.profile.directions[0].horizon_angle_deg != pytest.approx(
            res2.profile.directions[0].horizon_angle_deg
        )

    elif scenario == "S18_multiscale_tiers_and_g2_inheritance":
        p1 = _tif(tmp_path / "s18a.tif", np.full((32, 32), -1000.0, dtype=np.float32))
        p2 = _tif(tmp_path / "s18b.tif", np.full((32, 32), -1001.0, dtype=np.float32))
        layers = [
            MultiScaleLayerConfig(
                RealRasterSourceSpec(
                    "a",
                    p1,
                    sha256_file(p1),
                    product_identifier="NAC_DTM",
                    redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
                    native_resolution_m=5.0,
                ),
                TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=200.0,
            ),
            MultiScaleLayerConfig(
                RealRasterSourceSpec(
                    "b",
                    p2,
                    sha256_file(p2),
                    product_identifier="PGDA-90-40M",
                    redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                    native_resolution_m=40.0,
                ),
                TerrainTier.TIER_2_MID_FIELD,
                max_distance_m=600.0,
            ),
        ]
        res = MultiScaleHorizonApplicationService(
            policy=MultiScaleSeamPolicy(200.0, 600.0, 600.0)
        ).calculate(
            HorizonRequest(
                LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1000.0),
                1.0,
                (0.0,),
                400.0,
                200.0,
            ),
            layers,
        )
        assert res.provenance.public_export_allowed is False

    elif scenario == "S19_catalog_clones_sldem_pgda81_gates":
        p = _tif(tmp_path / "s19.tif", np.full((16, 16), -400.0, dtype=np.float32))
        with pytest.raises(RealTerrainIntegrityError):
            MultiScaleLayerConfig(
                RealRasterSourceSpec("bad", p, sha256_file(p), product_identifier="PGDA-78-CLONES"),
                TerrainTier.TIER_1_NEAR_FIELD,
            )

    elif scenario == "S20_conditional_cosine_blend_vs_refusal":
        p1 = _tif(tmp_path / "s20a.tif", np.full((16, 16), -500.0, dtype=np.float32))
        p2 = _tif(tmp_path / "s20b.tif", np.full((16, 16), -525.0, dtype=np.float32))
        assert (
            validate_multiscale_overlap(p1, p2, max_blend_step_m=5.0).status
            is MultiscaleOverlapStatus.INCOMPATIBLE_STEP_DISCONTINUITY
        )
        l1 = MultiScaleLayerConfig(
            RealRasterSourceSpec("f", p1, sha256_file(p1), product_identifier="PGDA-78-5M"),
            TerrainTier.TIER_1_NEAR_FIELD,
            max_distance_m=400.0,
        )
        l2 = MultiScaleLayerConfig(
            RealRasterSourceSpec("c", p2, sha256_file(p2), product_identifier="PGDA-90-40M"),
            TerrainTier.TIER_2_MID_FIELD,
            max_distance_m=800.0,
        )
        with pytest.raises(RealTerrainIntegrityError):
            with MultiScaleTerrainRayProvider(
                [l1, l2],
                policy=MultiScaleSeamPolicy(
                    400.0, 800.0, 800.0, seam_blend_mode=SeamBlendMode.CONDITIONAL_COSINE_ANNULUS
                ),
            ):
                pass

    elif scenario == "S21_ldec_effres_companion_layers":
        p = _tif(
            tmp_path / "s21.tif", np.full((16, 16), -400.0, dtype=np.float32), ox=-800.0, oy=800.0
        )
        ldec = _tif(
            tmp_path / "s21l.tif", np.zeros((16, 16), dtype=np.float32), ox=-800.0, oy=800.0
        )
        layer = MultiScaleLayerConfig(
            RealRasterSourceSpec("l1", p, sha256_file(p), product_identifier="PGDA-78-5M"),
            TerrainTier.TIER_1_NEAR_FIELD,
            ldec_spec=RealRasterSourceSpec(
                "ld", ldec, sha256_file(ldec), product_identifier="PGDA-78-5M"
            ),
            ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
        )
        with MultiScaleTerrainRayProvider([layer]) as ms:
            assert (
                ms.samples_for_ray(
                    LunarCoordinate(
                        latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-400.0
                    ),
                    0.0,
                    200.0,
                    100.0,
                ).coverage
                is CoverageState.UNKNOWN
            )

    elif scenario == "S22_m2_batch_comparison_path_redaction":
        p = _tif(tmp_path / "s22_hidden.tif", np.full((32, 32), -1000.0, dtype=np.float32))
        adapter = RealBundleBatchServiceAdapter(
            {
                "s22": RealRasterSourceSpec(
                    "s22-src", p, sha256_file(p), product_identifier="PGDA-90-40M"
                )
            }
        )
        batch = CandidateBatchOrchestrator(adapter).calculate(
            [
                CandidateSite(
                    candidate_id="A",
                    coordinate=LunarCoordinate(
                        latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1000.0
                    ),
                ),
                CandidateSite(
                    candidate_id="B",
                    coordinate=LunarCoordinate(
                        latitude_deg=-89.99, longitude_deg=0.0, elevation_datum_m=-1000.0
                    ),
                ),
            ],
            configuration=BatchCalculationConfiguration(
                manifest_id="s22",
                observer_height_m=2.0,
                azimuths_deg=(0.0,),
                maximum_distance_m=400.0,
                sampling_interval_m=200.0,
            ),
        )
        assert batch.status is BatchExecutionStatus.COMPLETED
        assert (
            compare_candidate_batch(batch).pairs[0].eligibility
            is ComparisonEligibility.ELIGIBLE_MUTUAL_COMPLETE
        )
        assert "s22_hidden" not in str(batch.to_dict())

    elif scenario == "S23_acquisition_guards_lbl_and_api_503":
        with pytest.raises(AcquisitionGovernanceError):
            validate_acquisition_url("https://pgda.gsfc.nasa.gov/products/78/Clones/x.tif")
        with pytest.raises(AcquisitionGovernanceError):
            validate_safe_archive_member(tmp_path, "../escape.tif")
        fake = tmp_path / "soft.tif"
        fake.write_text("<html>404</html>", encoding="utf-8")
        assert inspect_file_signature(fake) == "HTML_OR_XML_ERROR_PAGE"
        p = _tif(tmp_path / "s23.tif", np.full((16, 16), -400.0, dtype=np.float32), res=100.0)
        lbl = tmp_path / "s23.lbl"
        lbl.write_text(
            "\n".join(
                [
                    "LINES = 16",
                    "LINE_SAMPLES = 16",
                    'MAP_PROJECTION_TYPE = "POLAR STEREOGRAPHIC"',
                    "A_AXIS_RADIUS = 1737.4 <km>",
                    "CENTER_LATITUDE = -90.0",
                    "CENTER_LONGITUDE = 0.0",
                    "MAP_SCALE = 100.0 <m/pixel>",
                    'PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"',
                    "",
                ]
            ),
            encoding="utf-8",
        )
        assert cross_validate_pds_label_with_geotiff(lbl, p).lines == 16
        fixture_path = (
            Path(__file__).resolve().parents[3]
            / "packages"
            / "shared-contracts"
            / "fixtures"
            / "simulation-request.valid.json"
        )
        valid_payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        client = TestClient(app)
        resp = client.post("/api/v1/simulations", json=valid_payload)
        assert resp.status_code == 503
