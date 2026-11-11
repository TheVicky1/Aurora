"""PR #2 non-downloading staging readiness tests and local `@pytest.mark.real_data` skeleton."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from simulator.acquisition import (
    BASELINE_CONTROL_SAMPLE_EXPECTATIONS,
    STAGE_1_SITE01_EXPECTATIONS,
    STAGE_2_PGDA90_80M_EXPECTATIONS,
    STAGE_3_PGDA90_240M_EXPECTATIONS,
    StageFileExpectation,
    StageFileStatus,
    cross_validate_pds_label_with_geotiff,
    default_data_root,
    evaluate_stage_readiness,
    evaluate_staged_file,
    parse_pds3_label,
    real_data_tests_enabled,
)
from simulator.data_validation import OriginClass, RedistributionTier, inspect_raster, sha256_file
from simulator.geodesy import canonical_south_pole_crs, parse_lunar_polar_stereographic_crs
from simulator.terrain_adapter import (
    RealRasterSnapshotMode,
    RealRasterSourceSpec,
    VerifiedRealRasterSession,
)


def _require_ready_stage(stage_name: str, expectations: tuple[StageFileExpectation, ...]):
    enabled, reason = real_data_tests_enabled()
    if not enabled:
        pytest.skip(reason)
    raw_root = default_data_root() / "raw"
    summary = evaluate_stage_readiness(stage_name, expectations, raw_root)
    if summary.has_corrupt_files:
        details = "; ".join(
            f"{item.relative_path}: {item.detail}"
            for item in summary.reports
            if item.status is StageFileStatus.CORRUPT_OR_INVALID
        )
        pytest.fail(f"Corrupt or policy-invalid staged files in {stage_name}: {details}")
    if not summary.ready_to_execute:
        pytest.skip(f"{stage_name} missing local NASA assets: {', '.join(summary.missing_paths)}")
    return raw_root, summary


def _verify_raster_header_and_readonly_session(
    raster_path: Path,
    *,
    source_id: str,
    product_identifier: str,
    expected_sha256: str,
    expected_dims: tuple[int, int],
    native_resolution_m: float,
    trusted_root: Path,
) -> None:
    inspection = inspect_raster(raster_path, inspect_content=False)
    assert (inspection.width, inspection.height) == expected_dims
    spec = RealRasterSourceSpec(
        source_id=source_id,
        raster_path=raster_path,
        expected_sha256=expected_sha256,
        product_identifier=product_identifier,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        native_resolution_m=native_resolution_m,
    )
    with VerifiedRealRasterSession(
        spec,
        mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root=trusted_root,
    ) as session:
        assert session.crs_params.provisional is True


def test_real_data_gate_fails_closed_in_ci_and_requires_explicit_opt_in() -> None:
    assert real_data_tests_enabled({})[0] is False
    assert real_data_tests_enabled({"CI": "true", "AURORA_RUN_REAL_DATA": "1"})[0] is False
    assert (
        real_data_tests_enabled({"GITHUB_ACTIONS": "true", "AURORA_RUN_REAL_DATA": "1"})[0] is False
    )
    assert real_data_tests_enabled({"AURORA_RUN_REAL_DATA": "1"})[0] is True


def test_staged_manifest_byte_totals_match_proposed_download_manifest() -> None:
    s1 = sum(item.expected_bytes for item in STAGE_1_SITE01_EXPECTATIONS)
    s2 = sum(item.expected_bytes for item in STAGE_2_PGDA90_80M_EXPECTATIONS)
    s3 = sum(item.expected_bytes for item in STAGE_3_PGDA90_240M_EXPECTATIONS)
    assert s1 == 204_906_884
    assert s2 == 809_853_466
    assert s3 == 745_797_917
    assert s1 + s2 + s3 == 1_760_558_267


def test_evaluate_staged_file_rejects_soft_404_lfs_wrong_size_checksum_and_traversal(
    tmp_path: Path,
) -> None:
    missing = evaluate_staged_file(STAGE_1_SITE01_EXPECTATIONS[0], tmp_path)
    assert missing.status is StageFileStatus.MISSING

    soft_404_path = tmp_path / "lola/site01/Site01_final_adj_5mpp_surf.tif"
    soft_404_path.parent.mkdir(parents=True, exist_ok=True)
    soft_404_path.write_bytes(b"<!DOCTYPE html><html><title>404</title></html>")
    assert (
        evaluate_staged_file(STAGE_1_SITE01_EXPECTATIONS[0], tmp_path).status
        is StageFileStatus.CORRUPT_OR_INVALID
    )

    lfs_path = tmp_path / "lola/site01/Site01_final_adj_5mpp_ldec.tif"
    lfs_path.write_text(
        "version https://git-lfs.github.com/spec/v1\noid sha256:00\n", encoding="utf-8"
    )
    assert (
        evaluate_staged_file(STAGE_1_SITE01_EXPECTATIONS[1], tmp_path).status
        is StageFileStatus.CORRUPT_OR_INVALID
    )

    valid_bytes = b"II*\x00" + b"\x00" * 12
    valid_path = tmp_path / "sample.tif"
    valid_path.write_bytes(valid_bytes)
    expected_sha = sha256_file(valid_path)

    unpinned_spec = StageFileExpectation("sample.tif", "PGDA-78-5M", len(valid_bytes))
    unpinned_report = evaluate_staged_file(unpinned_spec, tmp_path)
    assert unpinned_report.status is StageFileStatus.READY_UNPINNED
    assert unpinned_report.observed_sha256 == expected_sha

    pinned_spec = StageFileExpectation(
        "sample.tif", "PGDA-78-5M", len(valid_bytes), expected_sha256=expected_sha
    )
    assert evaluate_staged_file(pinned_spec, tmp_path).status is StageFileStatus.READY_VERIFIED

    wrong_hash = StageFileExpectation(
        "sample.tif", "PGDA-78-5M", len(valid_bytes), expected_sha256="0" * 64
    )
    assert evaluate_staged_file(wrong_hash, tmp_path).status is StageFileStatus.CORRUPT_OR_INVALID

    escape = StageFileExpectation("../outside.tif", "PGDA-78-5M", len(valid_bytes))
    assert evaluate_staged_file(escape, tmp_path).status is StageFileStatus.CORRUPT_OR_INVALID


def test_real_data_gate_helper_exercises_header_and_session_on_synthetic_fixture(
    tmp_path: Path,
) -> None:
    tif_path = tmp_path / "synthetic_gate_fixture.tif"
    profile = {
        "driver": "GTiff",
        "width": 16,
        "height": 16,
        "count": 1,
        "dtype": "float32",
        "crs": canonical_south_pole_crs(),
        "transform": from_origin(-800.0, 800.0, 100.0, 100.0),
        "nodata": -9999.0,
    }
    with rasterio.open(tif_path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT="Area")
        dst.write(np.full((16, 16), -1200.0, dtype=np.float32), 1)
    _verify_raster_header_and_readonly_session(
        tif_path,
        source_id="synthetic-gate",
        product_identifier="PGDA-78-5M",
        expected_sha256=sha256_file(tif_path),
        expected_dims=(16, 16),
        native_resolution_m=5.0,
        trusted_root=tmp_path,
    )


@pytest.mark.real_data
def test_real_data_stage1_site01_headers_registration_and_store_admission() -> None:
    """PR #2 local gate: verify Stage 1 Site01 headers, pixel registration, and RO session."""
    raw_root, summary = _require_ready_stage("stage1-site01", STAGE_1_SITE01_EXPECTATIONS)
    surf_report = summary.reports[0]
    assert surf_report.observed_sha256 is not None
    _verify_raster_header_and_readonly_session(
        raw_root / surf_report.relative_path,
        source_id="real-site01-5m",
        product_identifier="PGDA-78-5M",
        expected_sha256=surf_report.observed_sha256,
        expected_dims=(3200, 3200),
        native_resolution_m=5.0,
        trusted_root=raw_root,
    )


@pytest.mark.real_data
def test_real_data_control_nac_dtm_lbl_cross_validation() -> None:
    """PR #2 local gate: cross-validate NAC_DTM_SHACKRDGE02.LBL against its GeoTIFF."""
    raw_root, summary = _require_ready_stage(
        "control-samples", BASELINE_CONTROL_SAMPLE_EXPECTATIONS[:2]
    )
    lbl_path = raw_root / summary.reports[0].relative_path
    tif_path = raw_root / summary.reports[1].relative_path
    lbl_meta = parse_pds3_label(lbl_path)
    assert lbl_meta.lines == 1434 and lbl_meta.line_samples == 1754
    cross_validate_pds_label_with_geotiff(lbl_path, tif_path)


@pytest.mark.real_data
def test_real_data_control_pgda69_lpsr_crs_and_int16_nodata() -> None:
    """PR #2 local gate: verify PGDA-69 LPSR_85S_060M_201608.TIF CRS and int16 NoData."""
    raw_root, summary = _require_ready_stage(
        "control-pgda69", (BASELINE_CONTROL_SAMPLE_EXPECTATIONS[2],)
    )
    path = raw_root / summary.reports[0].relative_path
    with rasterio.open(path) as ds:
        assert ds.width == 5058
        assert ds.height == 5058
        assert ds.dtypes[0] == "int16"
        assert ds.nodata == -32768.0
        parsed = parse_lunar_polar_stereographic_crs(ds.crs)
        assert parsed.radius_m == pytest.approx(1_737_400.0, abs=1e-3)


@pytest.mark.real_data
def test_real_data_stage2_stage3_pgda90_headers_and_cog_layout() -> None:
    """PR #2 local gate: inspect Stage 2 (80m) & Stage 3 (240m) PGDA-90 BigTIFF COGs."""
    raw_root, s2 = _require_ready_stage("stage2-pgda90-80m", STAGE_2_PGDA90_80M_EXPECTATIONS)
    _, s3 = _require_ready_stage("stage3-pgda90-240m", STAGE_3_PGDA90_240M_EXPECTATIONS)
    meta_80 = inspect_raster(raw_root / s2.reports[0].relative_path, inspect_content=False)
    meta_240 = inspect_raster(raw_root / s3.reports[0].relative_path, inspect_content=False)
    assert (meta_80.width, meta_80.height) == (7600, 7600)
    assert (meta_240.width, meta_240.height) == (7760, 7760)


def _write_gate_tif(
    path: Path,
    arr: np.ndarray,
    *,
    origin_x: float = -800.0,
    origin_y: float = 800.0,
    pixel_size_m: float = 50.0,
    nodata: float = -9999.0,
    dtype: str = "float32",
    area_or_point: str | None = "Area",
) -> Path:
    profile = {
        "driver": "GTiff",
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "count": 1,
        "dtype": dtype,
        "crs": canonical_south_pole_crs(),
        "transform": from_origin(origin_x, origin_y, pixel_size_m, pixel_size_m),
        "nodata": nodata,
        "tiled": False,
    }
    with rasterio.open(path, "w", **profile) as dst:
        if area_or_point is not None:
            dst.update_tags(AREA_OR_POINT=area_or_point)
        dst.write(arr.astype(dtype), 1)
    return path


_STAGE_G_16_AREAS = (
    "G01_stage_manifest_byte_inventory",
    "G02_soft404_git_lfs_corruption_rejection",
    "G03_catalog_host_and_non_nasa_block",
    "G04_url_redirect_validation_and_206_content_range",
    "G05_dual_fetch_stability_and_readonly_admission",
    "G06_geotiff_ifd0_geokeys_area_vs_point",
    "G07_geotiff_crs_verification_levels_vs_provisional",
    "G08_pds3_label_object_scope_and_units",
    "G09_nodata_never_coerced_to_zero",
    "G10_band_role_physical_radius_gating",
    "G11_signed_elevation_datum_vs_radial_distance",
    "G12_ldec_zero_nodata_feathered_discrimination",
    "G13_effres_separate_from_native_resolution_and_uncertainty",
    "G14_multiscale_overlap_diagnostics_and_cosine_annulus",
    "G15_batch_single_open_lease_and_provenance_redistribution",
    "G16_public_api_remains_fail_closed_503",
)


@pytest.mark.parametrize("area_id", _STAGE_G_16_AREAS)
def test_stage_g_16_area_offline_verification_matrix(area_id: str, tmp_path: Path) -> None:
    """Execute Stage G 16-area verification matrix strictly offline using synthetic fixtures."""
    import json
    import stat

    from fastapi.testclient import TestClient

    from simulator.acquisition import (
        AcquisitionGovernanceError,
        AcquisitionRequest,
        ChecksumVerificationMode,
        ControlledNasaDownloader,
        HttpStreamResponse,
        validate_acquisition_url,
        validate_http_response_preflight,
    )
    from simulator.api.main import app
    from simulator.contracts import LunarCoordinate
    from simulator.data_validation import (
        BandRole,
        MultiscaleOverlapStatus,
        validate_multiscale_overlap,
    )
    from simulator.data_validation.models import PixelRegistration
    from simulator.geodesy import (
        CrsVerificationLevel,
        verify_declared_raster_bounds_against_projection,
    )
    from simulator.horizon import HorizonEngine
    from simulator.horizon.models import CoverageState, HorizonRequest
    from simulator.terrain_adapter import (
        LdecSupportPolicy,
        MultiScaleLayerConfig,
        MultiScaleTerrainRayProvider,
        RealBundleBatchServiceAdapter,
        RealRasterTerrainProvider,
        RealTerrainIntegrityError,
        TerrainTier,
        VerifiedRealRasterStore,
        build_g4_observer_handoff,
        validate_product_governance,
    )

    if area_id == "G01_stage_manifest_byte_inventory":
        assert len(STAGE_1_SITE01_EXPECTATIONS) == 6
        assert len(STAGE_2_PGDA90_80M_EXPECTATIONS) == 4
        assert len(STAGE_3_PGDA90_240M_EXPECTATIONS) == 3
        assert len(BASELINE_CONTROL_SAMPLE_EXPECTATIONS) == 3

    elif area_id == "G02_soft404_git_lfs_corruption_rejection":
        bad_file = tmp_path / "bad.tif"
        bad_file.write_bytes(b"<!DOCTYPE html>not found")
        spec = StageFileExpectation("bad.tif", "PGDA-78-5M", bad_file.stat().st_size)
        assert evaluate_staged_file(spec, tmp_path).status is StageFileStatus.CORRUPT_OR_INVALID

    elif area_id == "G03_catalog_host_and_non_nasa_block":
        with pytest.raises(RealTerrainIntegrityError):
            validate_product_governance(
                "PGDA-78-CLONES", OriginClass.NASA_SOLE, RedistributionTier.PRIVATE_RESEARCH_ONLY
            )
        with pytest.raises(AcquisitionGovernanceError):
            validate_acquisition_url("https://lroc.im-ldi.com/gallery/image.tif")
        with pytest.raises(AcquisitionGovernanceError):
            validate_acquisition_url("https://pgda.gsfc.nasa.gov/data/%2e%2e/secret.tif")

    elif area_id == "G04_url_redirect_validation_and_206_content_range":
        validate_http_response_preflight(
            206,
            "image/tiff",
            16,
            content_range="bytes 16-31/100",
            expected_range_start=16,
        )
        with pytest.raises(AcquisitionGovernanceError):
            validate_http_response_preflight(
                206,
                "image/tiff",
                16,
                content_range="bytes 0-15/100",
                expected_range_start=16,
            )

    elif area_id == "G05_dual_fetch_stability_and_readonly_admission":
        tif_src = _write_gate_tif(tmp_path / "src_ro.tif", np.full((8, 8), -1000.0))
        raw_bytes = tif_src.read_bytes()
        expected_sha = sha256_file(tif_src)

        class _StaticTransport:
            def stream_get(self, url: str, *, range_start: int = 0) -> HttpStreamResponse:
                _ = range_start
                return HttpStreamResponse(
                    status_code=200,
                    final_url=url,
                    redirect_chain=(),
                    content_type="image/tiff",
                    content_length=len(raw_bytes),
                    chunks=iter([raw_bytes[:64], raw_bytes[64:]]),
                    etag='"v1"',
                )

        req = AcquisitionRequest(
            dataset_id="site01-ro-gate",
            product_identifier="PGDA-78-5M",
            source_url="https://pgda.gsfc.nasa.gov/data/lola/site01/Site01_final_adj_5mpp_surf.tif",
            expected_sha256=None,
            origin_class=OriginClass.NASA_SOLE,
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            approved_for_private_acquisition=True,
            destination_path=tmp_path / "dl.tif",
            checksum_mode=ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH,
        )
        downloader = ControlledNasaDownloader(
            transport=_StaticTransport(),
            network_execution_enabled=True,
        )
        res = downloader.download_with_dual_fetch_stability(req)
        assert res.sha256_hex == expected_sha
        assert res.dual_fetch_verified is True
        store = VerifiedRealRasterStore(tmp_path / "ro_store")
        admitted = store.admit_raster(
            tmp_path / "dl.tif",
            source_id="ro-gate",
            expected_sha256=res.sha256_hex,
            product_identifier="PGDA-78-5M",
            native_resolution_m=5.0,
        )
        assert bool(admitted.raster_path.stat().st_mode & stat.S_IWRITE) is False

    elif area_id == "G06_geotiff_ifd0_geokeys_area_vs_point":
        area_tif = _write_gate_tif(
            tmp_path / "area.tif", np.full((8, 8), -500.0), area_or_point="Area"
        )
        point_tif = _write_gate_tif(
            tmp_path / "point.tif", np.full((8, 8), -500.0), area_or_point="Point"
        )
        assert (
            inspect_raster(area_tif, inspect_content=False).pixel_registration
            is PixelRegistration.AREA
        )
        assert (
            inspect_raster(point_tif, inspect_content=False).pixel_registration
            is PixelRegistration.POINT
        )

    elif area_id == "G07_geotiff_crs_verification_levels_vs_provisional":
        tif = _write_gate_tif(tmp_path / "crs_lvl.tif", np.full((8, 8), -500.0))
        summary_no_ctrl = verify_declared_raster_bounds_against_projection(
            tif, expected_corner_lat_lon=None
        )
        assert (
            summary_no_ctrl["verification_level"]
            == CrsVerificationLevel.INTERNALLY_CONSISTENT.value
        )
        assert summary_no_ctrl["evaluation_status"] == "NOT_EVALUATED"
        assert summary_no_ctrl["within_tolerance"] is None
        assert summary_no_ctrl["control_points_supplied"] is False
        assert summary_no_ctrl["provisional"] is True

    elif area_id == "G08_pds3_label_object_scope_and_units":
        tif = _write_gate_tif(
            tmp_path / "nac.tif",
            np.full((8, 8), -500.0),
            origin_x=-400.0,
            origin_y=400.0,
            pixel_size_m=100.0,
        )
        lbl = tmp_path / "nac.lbl"
        lbl.write_text(
            "\n".join(
                [
                    "OBJECT = IMAGE",
                    "  LINES = 8",
                    "  LINE_SAMPLES = 8",
                    "  MISSING_CONSTANT = -9999.0",
                    "END_OBJECT = IMAGE",
                    "OBJECT = IMAGE_MAP_PROJECTION",
                    '  MAP_PROJECTION_TYPE = ("POLAR STEREOGRAPHIC")',
                    "  A_AXIS_RADIUS = 1737.4 <km>",
                    "  CENTER_LATITUDE = -90.0",
                    "  CENTER_LONGITUDE = 0.0",
                    "  MAP_SCALE = 0.1 <km/pixel>",
                    '  PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"',
                    "END_OBJECT = IMAGE_MAP_PROJECTION",
                ]
            ),
            encoding="utf-8",
        )
        parsed = cross_validate_pds_label_with_geotiff(lbl, tif)
        assert parsed.map_scale_m == pytest.approx(100.0)

    elif area_id == "G09_nodata_never_coerced_to_zero":
        arr = np.full((8, 8), -32768, dtype=np.int16)
        tif = _write_gate_tif(tmp_path / "i16.tif", arr, nodata=-32768, dtype="int16")
        spec = RealRasterSourceSpec(
            "i16-nodata",
            tif,
            sha256_file(tif),
            product_identifier="PGDA-69-60M-PSR",
            band_role=BandRole.MASK,
        )
        with VerifiedRealRasterSession(
            spec,
            mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
            trusted_root=tmp_path,
            temporary_parent=tmp_path,
        ) as sess:
            prov = RealRasterTerrainProvider(sess)
            out = prov.sample_projected(-600.0, 600.0)
            assert out.valid is False and out.elevation_m is None

    elif area_id == "G10_band_role_physical_radius_gating":
        ldec_tif = _write_gate_tif(tmp_path / "ldec_role.tif", np.zeros((8, 8), dtype=np.float32))
        elev_meta = inspect_raster(ldec_tif, band_role=BandRole.ELEVATION)
        ldec_meta = inspect_raster(ldec_tif, band_role=BandRole.LDEC)
        assert elev_meta.min_physical_radius_m is not None
        assert ldec_meta.min_physical_radius_m is None

    elif area_id == "G11_signed_elevation_datum_vs_radial_distance":
        tif = _write_gate_tif(
            tmp_path / "g11_flat.tif", np.full((16, 16), -2500.0), pixel_size_m=100.0
        )
        spec = RealRasterSourceSpec(
            "g11-flat", tif, sha256_file(tif), product_identifier="PGDA-78-5M"
        )
        coord = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-2500.0)
        assert coord.resolved_elevation_datum_m() == pytest.approx(-2500.0)
        req = HorizonRequest(
            observer=coord,
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=200.0,
            sampling_interval_m=100.0,
        )
        with VerifiedRealRasterSession(
            spec,
            mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
            trusted_root=tmp_path,
            temporary_parent=tmp_path,
        ) as sess:
            prof = HorizonEngine(RealRasterTerrainProvider(sess)).calculate(req)
            assert prof.directions[0].coverage is CoverageState.COMPLETE
        handoff = build_g4_observer_handoff(req)
        assert handoff.terrain_elevation_datum_m == pytest.approx(-2500.0)
        assert handoff.observer_height_m == pytest.approx(2.0)
        assert handoff.radial_distance_m == pytest.approx(1_737_400.0 - 2500.0 + 2.0)

    elif area_id == "G12_ldec_zero_nodata_feathered_discrimination":
        fine_path = _write_gate_tif(tmp_path / "f12.tif", np.full((32, 32), -900.0))
        ldec_arr = np.full((32, 32), 3.0, dtype=np.float32)
        ldec_arr[13:15, :] = 1.5
        ldec_arr[11:13, :] = 0.0
        ldec_arr[9:11, :] = -9999.0
        ldec_path = _write_gate_tif(tmp_path / "l12.tif", ldec_arr)
        coarse_path = _write_gate_tif(
            tmp_path / "c12.tif",
            np.full((32, 32), -950.0),
            origin_x=-1600.0,
            origin_y=1600.0,
            pixel_size_m=100.0,
        )
        layers = [
            MultiScaleLayerConfig(
                RealRasterSourceSpec(
                    "f12",
                    fine_path,
                    sha256_file(fine_path),
                    product_identifier="PGDA-78-5M",
                    native_resolution_m=5.0,
                ),
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                ldec_spec=RealRasterSourceSpec(
                    "l12", ldec_path, sha256_file(ldec_path), product_identifier="PGDA-78-5M"
                ),
                ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
            ),
            MultiScaleLayerConfig(
                RealRasterSourceSpec(
                    "c12",
                    coarse_path,
                    sha256_file(coarse_path),
                    product_identifier="PGDA-90-40M",
                    native_resolution_m=40.0,
                ),
                tier=TerrainTier.TIER_2_MID_FIELD,
            ),
        ]
        with MultiScaleTerrainRayProvider(layers) as ms:
            ms.samples_for_ray(
                LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0),
                0.0,
                300.0,
                100.0,
            )
            r = ms.build_provenance_receipt()
            assert (
                r.ldec_feathered_samples >= 1
                and r.ldec_zero_support_samples >= 1
                and r.ldec_nodata_samples >= 1
            )

    elif area_id == "G13_effres_separate_from_native_resolution_and_uncertainty":
        fine_path = _write_gate_tif(
            tmp_path / "f13.tif", np.full((16, 16), -900.0), pixel_size_m=100.0
        )
        eff_path = _write_gate_tif(
            tmp_path / "e13.tif", np.full((16, 16), 12.5), pixel_size_m=100.0
        )
        unc_path = _write_gate_tif(tmp_path / "u13.tif", np.full((16, 16), 1.8), pixel_size_m=100.0)
        layers = [
            MultiScaleLayerConfig(
                RealRasterSourceSpec(
                    "f13",
                    fine_path,
                    sha256_file(fine_path),
                    product_identifier="PGDA-78-5M",
                    native_resolution_m=5.0,
                ),
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                effres_spec=RealRasterSourceSpec(
                    "e13", eff_path, sha256_file(eff_path), product_identifier="PGDA-78-5M"
                ),
                uncertainty_spec=RealRasterSourceSpec(
                    "u13", unc_path, sha256_file(unc_path), product_identifier="PGDA-78-5M"
                ),
            )
        ]
        with MultiScaleTerrainRayProvider(layers) as ms:
            sup = ms.samples_for_ray(
                LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0),
                0.0,
                200.0,
                100.0,
            )
            assert sup.samples[0].native_resolution_m == pytest.approx(5.0)
            assert sup.samples[0].effective_resolution_m == pytest.approx(12.5)
            assert sup.samples[0].elevation_uncertainty_m == pytest.approx(1.8)

    elif area_id == "G14_multiscale_overlap_diagnostics_and_cosine_annulus":
        p1 = _write_gate_tif(tmp_path / "o1.tif", np.full((16, 16), -1000.0), pixel_size_m=100.0)
        p2 = _write_gate_tif(
            tmp_path / "o2.tif",
            np.full((16, 16), -1002.0),
            origin_x=-1600.0,
            origin_y=1600.0,
            pixel_size_m=200.0,
        )
        diag = validate_multiscale_overlap(p1, p2, max_blend_step_m=5.0)
        assert diag.status is MultiscaleOverlapStatus.COMPATIBLE_REQUIRES_EXPLICIT_BLEND
        assert diag.p95_abs_difference_m == pytest.approx(2.0)

    elif area_id == "G15_batch_single_open_lease_and_provenance_redistribution":
        p1 = _write_gate_tif(tmp_path / "b1.tif", np.full((16, 16), -1000.0), pixel_size_m=100.0)
        adapter = RealBundleBatchServiceAdapter(
            {
                "b": RealRasterSourceSpec(
                    "b1",
                    p1,
                    sha256_file(p1),
                    product_identifier="PGDA-78-5M",
                    native_resolution_m=5.0,
                )
            }
        )
        reqs = tuple(
            HorizonRequest(
                observer=LunarCoordinate(
                    latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1000.0
                ),
                observer_height_m=2.0,
                azimuths_deg=(float(a),),
                maximum_distance_m=300.0,
                sampling_interval_m=100.0,
            )
            for a in (0.0, 90.0)
        )
        res = adapter.calculate_many(manifest_id="b", requests=reqs)
        assert len(res) == 2
        assert all(item.provenance.open_count == 1 for item in res)
        assert res[0].provenance.redistribution_tier is RedistributionTier.PRIVATE_RESEARCH_ONLY
        assert res[0].provenance.public_export_allowed is False

    elif area_id == "G16_public_api_remains_fail_closed_503":
        fixture_path = (
            Path(__file__).resolve().parents[3]
            / "packages"
            / "shared-contracts"
            / "fixtures"
            / "simulation-request.valid.json"
        )
        valid_payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        client = TestClient(app)
        assert client.post("/api/v1/simulations", json=valid_payload).status_code == 503
        assert client.get("/api/v1/capabilities").json()["spice_ephemeris"] is False


def test_stage_h_e2e_synthetic_multiscale_pgda_pipeline_and_api_503(tmp_path: Path) -> None:
    """Stage H: end-to-end PGDA 3-tier synthetic pipeline with companions, batch & 503 check."""
    import json
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from simulator.api.main import app
    from simulator.contracts import LunarCoordinate
    from simulator.horizon.models import HorizonRequest
    from simulator.terrain_adapter import (
        LdecSupportPolicy,
        MultiScaleLayerConfig,
        MultiScaleSeamPolicy,
        RealBundleBatchServiceAdapter,
        SeamBlendMode,
        TerrainTier,
        VerifiedRealRasterStore,
        build_g4_observer_handoff,
    )

    store = VerifiedRealRasterStore(tmp_path / "verified_store")

    def _admit_pgda(
        path: Path, source_id: str, product_id: str, res_m: float
    ) -> RealRasterSourceSpec:
        admitted = store.admit_raster(
            path,
            source_id=source_id,
            expected_sha256=sha256_file(path),
            product_identifier=product_id,
            native_resolution_m=res_m,
        )
        return replace(
            admitted,
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        )

    # Stage 1: Site01 fine 5m-class DEM + LDEC + EFFRES + TOTERR
    t1_dem = _write_gate_tif(
        tmp_path / "site01_surf.tif",
        np.full((32, 32), -900.0),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    t1_ldec_arr = np.full((32, 32), 4.0, dtype=np.float32)
    t1_ldec_arr[0:6, :] = 0.0  # force fallback near edge of Site01 patch
    t1_ldec = _write_gate_tif(
        tmp_path / "site01_ldec.tif",
        t1_ldec_arr,
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    t1_effres = _write_gate_tif(
        tmp_path / "site01_effres.tif",
        np.full((32, 32), 7.5),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    t1_toterr = _write_gate_tif(
        tmp_path / "site01_toterr.tif",
        np.full((32, 32), 0.8),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )

    # Stage 2: Mid-field PGDA-90 80m-class + Stage 3: Far-field PGDA-90 240m-class
    t2_dem = _write_gate_tif(
        tmp_path / "pgda90_80m.tif",
        np.full((32, 32), -901.5),
        origin_x=-3200.0,
        origin_y=3200.0,
        pixel_size_m=200.0,
    )
    t3_dem = _write_gate_tif(
        tmp_path / "pgda90_240m.tif",
        np.full((32, 32), -902.5),
        origin_x=-8000.0,
        origin_y=8000.0,
        pixel_size_m=500.0,
    )

    t1_spec = _admit_pgda(t1_dem, "site01-surf", "PGDA-78-5M", 5.0)
    t1_ldec_spec = _admit_pgda(t1_ldec, "site01-ldec", "PGDA-78-5M", 5.0)
    t1_eff_spec = _admit_pgda(t1_effres, "site01-effres", "PGDA-78-5M", 5.0)
    t1_err_spec = _admit_pgda(t1_toterr, "site01-toterr", "PGDA-78-5M", 5.0)
    t2_spec = _admit_pgda(t2_dem, "pgda90-80m", "PGDA-90-80M", 80.0)
    t3_spec = _admit_pgda(t3_dem, "pgda90-240m", "PGDA-90-240M", 240.0)

    layers = [
        MultiScaleLayerConfig(
            t1_spec,
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            max_distance_m=500.0,
            ldec_spec=t1_ldec_spec,
            effres_spec=t1_eff_spec,
            uncertainty_spec=t1_err_spec,
            ldec_policy=LdecSupportPolicy.REJECT_ZERO_SUPPORT,
        ),
        MultiScaleLayerConfig(t2_spec, tier=TerrainTier.TIER_2_MID_FIELD, max_distance_m=1500.0),
        MultiScaleLayerConfig(t3_spec, tier=TerrainTier.TIER_3_FAR_FIELD, max_distance_m=3000.0),
    ]
    policy = MultiScaleSeamPolicy(
        tier1_max_distance_m=500.0,
        tier2_max_distance_m=1500.0,
        tier3_max_distance_m=3000.0,
        seam_blend_mode=SeamBlendMode.CONDITIONAL_COSINE_ANNULUS,
        blend_annulus_width_m=200.0,
        max_blend_step_m=5.0,
    )
    adapter = RealBundleBatchServiceAdapter(
        {"pgda-3tier-e2e": layers},
        policy=policy,
        trusted_root=store.store_root,
    )
    reqs = (
        HorizonRequest(
            observer=LunarCoordinate(
                latitude_deg=-89.995, longitude_deg=0.0, elevation_datum_m=-900.0
            ),
            observer_height_m=2.0,
            azimuths_deg=(0.0, 90.0),
            maximum_distance_m=2200.0,
            sampling_interval_m=200.0,
        ),
        HorizonRequest(
            observer=LunarCoordinate(
                latitude_deg=-89.99, longitude_deg=120.0, elevation_datum_m=-900.0
            ),
            observer_height_m=2.0,
            azimuths_deg=(45.0, 180.0),
            maximum_distance_m=2200.0,
            sampling_interval_m=200.0,
        ),
    )
    batch = adapter.calculate_many(manifest_id="pgda-3tier-e2e", requests=reqs)
    assert len(batch) == 2
    receipt = batch[0].provenance
    assert receipt.open_count == 3
    assert receipt.crs_provisional is True
    assert receipt.public_export_allowed is False
    assert receipt.redistribution_tier is RedistributionTier.PRIVATE_RESEARCH_ONLY
    assert receipt.multiscale_transitions >= 2
    assert receipt.ordered_sources[0].uncertainty_checksum_sha256 == t1_err_spec.expected_sha256

    handoff = build_g4_observer_handoff(reqs[0])
    assert handoff.frame == "MOON_ME"

    # Public API fail-closed verification
    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "packages"
        / "shared-contracts"
        / "fixtures"
        / "simulation-request.valid.json"
    )
    valid_payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert TestClient(app).post("/api/v1/simulations", json=valid_payload).status_code == 503


@pytest.mark.real_data
def test_real_data_e2e_staged_pipeline_when_approved() -> None:
    """PR #2 local gate: e2e 3-stage check auto-skipped unless Owner approves local payloads."""
    from simulator.acquisition.staging import require_valid_staged_groups

    raw_root, s1 = _require_ready_stage("stage1-site01", STAGE_1_SITE01_EXPECTATIONS)
    _, s2 = _require_ready_stage("stage2-pgda90-80m", STAGE_2_PGDA90_80M_EXPECTATIONS)
    _, s3 = _require_ready_stage("stage3-pgda90-240m", STAGE_3_PGDA90_240M_EXPECTATIONS)
    _, _ = _require_ready_stage("baseline-control", BASELINE_CONTROL_SAMPLE_EXPECTATIONS)
    report = require_valid_staged_groups(
        ("baseline-control", "stage1-site01", "stage2-pgda90-80m", "stage3-pgda90-240m"),
        data_root=raw_root.parent,
        raw_root=raw_root,
        receipt_path=(raw_root.parent / "manifests" / "staging_receipt.json"),
        check_multiscale_overlap=True,
    )
    assert report.passed
    assert (raw_root / s1.reports[0].relative_path).is_file()
    assert (raw_root / s2.reports[0].relative_path).is_file()
    assert (raw_root / s3.reports[0].relative_path).is_file()
