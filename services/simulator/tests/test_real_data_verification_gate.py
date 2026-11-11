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
