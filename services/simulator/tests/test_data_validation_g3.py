"""Workstream C tests: G2/G3 validation, soft-404 rejection, windowed stats, normalization."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from simulator.data_validation import (
    AccessControlTier,
    MultiscaleOverlapStatus,
    NormalizationError,
    OriginClass,
    RedistributionTier,
    TerrainDataPipeline,
    TerrainDatasetManifest,
    inspect_file_signature,
    inspect_raster,
    normalize_raster_to_cog,
    sha256_file,
    validate_integrity,
    validate_manifest,
    validate_multiscale_overlap,
    validate_raster,
)
from simulator.data_validation.inspector import RasterInspectionError
from simulator.data_validation.manifests import (
    AcquisitionStatus,
    DatasetCategory,
    FileInformation,
    Governance,
    Provenance,
    RedistributionStatus,
    ScientificMetadata,
    SpatialMetadata,
    UsageStatus,
    VerificationStatus,
)
from simulator.data_validation.models import DatasetManifest, PixelRegistration, RasterExpectations
from simulator.geodesy import canonical_south_pole_crs


def _write_polar_tif(
    path: Path,
    values: np.ndarray,
    *,
    origin_x: float = -1000.0,
    origin_y: float = 1000.0,
    pixel_size_m: float = 100.0,
    nodata: float | None = -9999.0,
    area_or_point: str = "Area",
    crs=None,
    tiled: bool = False,
) -> Path:
    use_crs = canonical_south_pole_crs() if crs is None else crs
    profile = {
        "driver": "GTiff",
        "width": int(values.shape[1]),
        "height": int(values.shape[0]),
        "count": 1,
        "dtype": "float32",
        "crs": use_crs,
        "transform": from_origin(origin_x, origin_y, pixel_size_m, pixel_size_m),
        "nodata": nodata,
        "tiled": tiled,
    }
    if tiled:
        profile["blockxsize"] = 16
        profile["blockysize"] = 16
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT=area_or_point)
        dst.write(values.astype(np.float32), 1)
    return path


def _real_manifest(
    path: Path,
    *,
    dataset_id: str = "nasa-lola-sample",
    product_identifier: str = "LOLA-4-GDR-PURE",
    origin_class: OriginClass = OriginClass.NASA_SOLE,
    redistribution_tier: RedistributionTier = RedistributionTier.PRIVATE_RESEARCH_ONLY,
    size_bytes: int | None = None,
    sha256: str | None = None,
    blocked: bool = False,
) -> TerrainDatasetManifest:
    return TerrainDatasetManifest(
        schema_version=2,
        dataset_id=dataset_id,
        name="NASA Lunar DEM Test",
        version="2026.1",
        provider="NASA GSFC PGDA",
        product_identifier=product_identifier,
        description="Real NASA-structured synthetic test fixture.",
        category=DatasetCategory.ELEVATION,
        spatial=SpatialMetadata(
            crs=canonical_south_pole_crs().to_wkt(),
            coordinate_reference_frame="MOON_ME",
            horizontal_datum="MOON_ME",
            vertical_datum="MOON_ME_SPHERE_R1737400M_PROVISIONAL",
            coordinate_units="m",
            bounds=(-1000.0, 200.0, -200.0, 1000.0),
            pixel_registration=PixelRegistration.AREA,
            resolution=(100.0, 100.0),
            width=8,
            height=8,
            provisional_flags=("CRS_PROVISIONAL",),
        ),
        file=FileInformation(
            storage_reference=path.name,
            file_format="GeoTIFF",
            size_bytes=path.stat().st_size if size_bytes is None else size_bytes,
            sha256=sha256_file(path) if sha256 is None else sha256,
            nodata="-9999.0",
            data_type="float32",
        ),
        scientific=ScientificMetadata(
            elevation_units="m",
            effective_resolution_m=100.0,
            effective_resolution_kind="NOMINAL_SYNTHETIC",
        ),
        provenance=Provenance(
            source_url="https://pgda.gsfc.nasa.gov/products/78",
            documentation_url="https://pgda.gsfc.nasa.gov/",
            acquisition_date_utc="2026-11-11T00:00:00Z",
            processing_history=("normalized",),
            software_versions={"simulator": "0.1.0"},
            attribution_requirements="NASA GSFC PGDA",
            source_citation="Mazarico et al.",
            source_archive="PGDA",
            mission_instrument="LRO/LOLA",
        ),
        governance=Governance(
            usage_status=UsageStatus.BLOCKED if blocked else UsageStatus.APPROVED,
            redistribution_status=RedistributionStatus.PRIVATE_ONLY,
            acquisition_status=AcquisitionStatus.AVAILABLE_LOCALLY,
            verification_status=VerificationStatus.STRUCTURALLY_VALIDATED,
            origin_class=origin_class,
            redistribution_tier=redistribution_tier,
            access_control_tier=AccessControlTier.OPEN_ARCHIVE_PRIVATE_USE,
            blocker_ref="G2-DEC-002" if "PGDA" in product_identifier else None,
        ),
        synthetic=False,
    )


def test_real_manifest_g2_governance_and_fail_closed_integrity(tmp_path: Path) -> None:
    tif = _write_polar_tif(tmp_path / "real.tif", np.full((8, 8), -2500.0, dtype="float32"))
    valid = _real_manifest(tif)
    assert not validate_manifest(valid).has_errors
    reloaded = TerrainDatasetManifest.from_dict(valid.to_dict())
    assert reloaded == valid

    non_nasa = _real_manifest(tif, origin_class=OriginClass.MIXED_ORIGIN)
    assert validate_manifest(non_nasa).has_errors

    pgda_public = _real_manifest(
        tif,
        product_identifier="PGDA-78-LOLA",
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
    )
    assert validate_manifest(pgda_public).has_errors

    blocked = _real_manifest(tif, blocked=True)
    assert validate_manifest(blocked).has_errors

    missing_sha = DatasetManifest(
        "real-no-sha",
        "1.0",
        "https://pds-geosciences.wustl.edu/lro/example.tif",
        expected_size_bytes=None,
        sha256=None,
        synthetic=False,
    )
    assert validate_integrity(tif, missing_sha).has_errors


def test_soft_404_html_and_lfs_rejection_and_signature_check(tmp_path: Path) -> None:
    html_fake = tmp_path / "Site01_README.tif"
    html_fake.write_text("<!DOCTYPE html><html><title>404</title></html>", encoding="utf-8")
    assert inspect_file_signature(html_fake) == "HTML_OR_XML_ERROR_PAGE"
    with pytest.raises(RasterInspectionError, match="Invalid binary signature"):
        inspect_raster(html_fake)

    lfs_fake = tmp_path / "lfs.txt"
    lfs_fake.write_text(
        "version https://git-lfs.github.com/spec/v1\noid sha256:00\nsize 10\n",
        encoding="utf-8",
    )
    assert inspect_file_signature(lfs_fake) == "GIT_LFS_POINTER"
    with pytest.raises(RasterInspectionError, match="Deceptive payload signature"):
        inspect_raster(lfs_fake)


def test_lunar_crs_and_signed_radius_validation(tmp_path: Path) -> None:
    tif = _write_polar_tif(tmp_path / "polar.tif", np.full((16, 16), -4200.0, dtype="float32"))
    report = validate_raster(
        tif,
        "polar",
        RasterExpectations(
            require_lunar_polar_stereographic=True,
            require_moon_me=True,
            require_base_ifd=True,
        ),
    )
    assert not report.has_errors

    earth_tif = _write_polar_tif(
        tmp_path / "earth.tif", np.zeros((8, 8), dtype="float32"), crs="EPSG:3032"
    )
    earth_report = validate_raster(
        earth_tif,
        "earth",
        RasterExpectations(require_lunar_polar_stereographic=True),
    )
    assert earth_report.has_errors

    impossible = _write_polar_tif(
        tmp_path / "impossible.tif", np.full((8, 8), -1_737_400.0, dtype="float32")
    )
    assert validate_raster(impossible, "impossible").has_errors


def test_multiscale_overlap_diagnostics_and_normalization(tmp_path: Path) -> None:
    crs = canonical_south_pole_crs()
    fine = _write_polar_tif(
        tmp_path / "fine.tif",
        np.full((16, 16), -2000.0, dtype="float32"),
        pixel_size_m=50.0,
        crs=crs,
    )
    coarse_blend = _write_polar_tif(
        tmp_path / "coarse_blend.tif",
        np.full((8, 8), -2002.5, dtype="float32"),
        pixel_size_m=100.0,
        crs=crs,
    )
    blend_diag = validate_multiscale_overlap(fine, coarse_blend, max_blend_step_m=5.0)
    assert blend_diag.status is MultiscaleOverlapStatus.COMPATIBLE_REQUIRES_EXPLICIT_BLEND
    assert blend_diag.mean_signed_difference_m == pytest.approx(2.5)

    coarse_step = _write_polar_tif(
        tmp_path / "coarse_step.tif",
        np.full((8, 8), -2015.0, dtype="float32"),
        pixel_size_m=100.0,
        crs=crs,
    )
    step_diag = validate_multiscale_overlap(fine, coarse_step, max_blend_step_m=5.0)
    assert step_diag.status is MultiscaleOverlapStatus.INCOMPATIBLE_STEP_DISCONTINUITY

    # Non-destructive normalization preserves NaN (never 0) and raw SHA-256 across 4 tiles
    src_vals = np.full((32, 32), -1200.0, dtype="float32")
    src_vals[0, 0] = -9999.0
    src_path = _write_polar_tif(tmp_path / "raw_dem.tif", src_vals, nodata=-9999.0)
    raw_sha = sha256_file(src_path)
    norm_path = tmp_path / "normalized" / "norm_dem.tif"
    norm = normalize_raster_to_cog(src_path, norm_path, raw_sha, block_size=16)
    assert norm.source_sha256 == raw_sha
    assert sha256_file(src_path) == raw_sha
    assert norm.tiled is True
    assert norm.tile_count == 4
    with rasterio.open(norm_path) as dst:
        arr = dst.read(1)
        assert np.isnan(arr[0, 0])
        assert arr[0, 1] == pytest.approx(-1200.0)
        assert dst.tags()["AREA_OR_POINT"] == "Area"

    with pytest.raises(NormalizationError, match="non-destructive"):
        normalize_raster_to_cog(src_path, src_path, raw_sha)


def test_pipeline_discover_rejects_symlinks_on_lstat(tmp_path: Path, monkeypatch) -> None:
    tif = _write_polar_tif(tmp_path / "real.tif", np.full((8, 8), -100.0, dtype="float32"))
    manifest = _real_manifest(tif)
    pipeline = TerrainDataPipeline(tmp_path)
    assert pipeline.discover(manifest) is not None

    real_lstat = Path.lstat

    def fake_lstat(self_path: Path):
        res = real_lstat(self_path)
        if self_path.name == "real.tif":
            return os.stat_result(
                (stat.S_IFLNK | 0o777, res.st_ino, res.st_dev, 1, 0, 0, 0, 0, 0, 0)
            )
        return res

    monkeypatch.setattr(Path, "lstat", fake_lstat)
    assert pipeline.discover(manifest) is None


def test_overlap_rejects_unknown_registration_and_masks_float32_nodata_before_widening(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crs = canonical_south_pole_crs()
    arr_fine = np.full((8, 8), -1500.0, dtype="float32")
    arr_fine[0, 0] = np.float32(-3.4e38)

    fine_f32 = _write_polar_tif(
        tmp_path / "fine_f32.tif",
        arr_fine,
        nodata=-3.4e38,  # Deliberately pass Python float64 literal != np.float32(-3.4e38)
        crs=crs,
        area_or_point="Area",
    )
    coarse_f32 = _write_polar_tif(
        tmp_path / "coarse_f32.tif",
        np.full((8, 8), -1500.0, dtype="float32"),
        nodata=-3.4e38,
        crs=crs,
        area_or_point="Area",
    )
    diag = validate_multiscale_overlap(fine_f32, coarse_f32, max_blend_step_m=5.0)
    assert diag.status is MultiscaleOverlapStatus.COMPATIBLE_DIRECT
    assert diag.max_abs_difference_m == pytest.approx(0.0)

    norm_f32 = tmp_path / "norm_f32.tif"
    normalize_raster_to_cog(fine_f32, norm_f32, sha256_file(fine_f32), block_size=16)
    with rasterio.open(norm_f32) as dst:
        norm_arr = dst.read(1)
        assert np.isnan(norm_arr[0, 0])
        assert norm_arr[0, 1] == pytest.approx(-1500.0)

    from dataclasses import replace

    import simulator.data_validation.compatibility as compat_mod

    monkeypatch.setattr(
        compat_mod,
        "inspect_raster",
        lambda path, *, inspect_content=True: replace(
            inspect_raster(path, inspect_content=inspect_content),
            pixel_registration=PixelRegistration.UNKNOWN,
        ),
    )
    unk_diag = validate_multiscale_overlap(fine_f32, coarse_f32)
    assert unk_diag.status is MultiscaleOverlapStatus.INCOMPATIBLE_REGISTRATION
    assert unk_diag.pixel_registration_match is False


def test_manifest_blocks_redistribution_status_blocked_and_raster_validates_moon_me_geographic(
    tmp_path: Path,
) -> None:
    from dataclasses import replace

    from rasterio.crs import CRS

    from simulator.data_validation.models import ValidationStatus

    tif = _write_polar_tif(tmp_path / "m.tif", np.full((8, 8), -100.0, dtype="float32"))
    base_manifest = _real_manifest(tif, blocked=False)
    blocked_redist = replace(
        base_manifest,
        governance=replace(
            base_manifest.governance,
            redistribution_status=RedistributionStatus.BLOCKED,
        ),
    )
    m_report = validate_manifest(blocked_redist)
    assert m_report.has_errors is True
    assert any(
        f.check_name == "blocked_status" and f.status is ValidationStatus.FAIL
        for f in m_report.findings
    )

    geo_moon_me = _write_polar_tif(
        tmp_path / "geo_me.tif",
        np.full((8, 8), -100.0, dtype="float32"),
        crs=CRS.from_proj4("+proj=longlat +R=1737400 +no_defs"),
    )
    ok_rep = validate_raster(
        geo_moon_me,
        "geo-me",
        RasterExpectations(require_lunar_polar_stereographic=False, require_moon_me=True),
    )
    assert ok_rep.has_errors is False
    assert any(
        f.check_name == "lunar_datum" and f.status is ValidationStatus.PASS for f in ok_rep.findings
    )

    geo_earth = _write_polar_tif(
        tmp_path / "geo_earth.tif",
        np.full((8, 8), -100.0, dtype="float32"),
        crs="EPSG:4326",
    )
    bad_rep = validate_raster(
        geo_earth,
        "geo-earth",
        RasterExpectations(require_lunar_polar_stereographic=False, require_moon_me=True),
    )
    assert bad_rep.has_errors is True
    assert any(
        f.check_name == "lunar_datum" and f.status is ValidationStatus.FAIL
        for f in bad_rep.findings
    )


def test_geotiff_ifd0_geokeys_and_band_role_suppresses_spurious_radius(tmp_path: Path) -> None:
    from simulator.data_validation import BandRole

    ldec_tif = _write_polar_tif(
        tmp_path / "site01_ldec.tif",
        np.full((8, 8), 0.0, dtype="float32"),
        area_or_point="Area",
    )
    elev_meta = inspect_raster(ldec_tif, band_role=BandRole.ELEVATION)
    assert elev_meta.min_physical_radius_m == pytest.approx(1_737_400.0)
    assert elev_meta.geotiff_key_metadata.get("tiff_variant") == "ClassicTIFF"
    assert "ModelPixelScaleTag" in elev_meta.geotiff_key_metadata
    assert "ModelTiepointTag" in elev_meta.geotiff_key_metadata
    assert "decoded_geokeys" in elev_meta.geotiff_key_metadata
    assert (
        elev_meta.geotiff_key_metadata["decoded_geokeys"].get("GTRasterTypeGeoKey") == "PixelIsArea"
    )

    ldec_meta = inspect_raster(ldec_tif, band_role=BandRole.LDEC)
    assert ldec_meta.band_role is BandRole.LDEC
    assert ldec_meta.min_physical_radius_m is None
