"""Workstream B tests: RealRasterTerrainProvider, IFD-0 LRU tiles, threat-modeled sessions."""

from __future__ import annotations

import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin

from simulator.assessment.candidate.models import LandingFootprint
from simulator.assessment.terrain.staged_raster import extract_staged_terrain
from simulator.contracts import LunarCoordinate
from simulator.data_validation import OriginClass, RedistributionTier, sha256_file
from simulator.geodesy import canonical_south_pole_crs, forward_polar_stereographic
from simulator.horizon.models import CoverageState, HorizonRequest
from simulator.terrain_adapter import (
    BoundaryEdgePolicy,
    RealHorizonApplicationService,
    RealHorizonCancellationError,
    RealRasterSnapshotMode,
    RealRasterSourceSpec,
    RealRasterTerrainProvider,
    RealTerrainIntegrityError,
    SamplingMode,
    VerifiedRealRasterSession,
    VerifiedRealRasterStore,
)


def _write_geo_dem(
    path: Path,
    arr: np.ndarray,
    *,
    origin_x: float = -2000.0,
    origin_y: float = 2000.0,
    pixel_size_m: float = 50.0,
    nodata: float | None = -9999.0,
    area_or_point: str = "Area",
    crs=None,
    tiled: bool = True,
    block_size: int = 16,
    add_fake_overviews: bool = False,
) -> Path:
    use_crs = canonical_south_pole_crs() if crs is None else crs
    dtype = "float64" if arr.dtype == np.float64 else "float32"
    profile = {
        "driver": "GTiff",
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "count": 1,
        "dtype": dtype,
        "crs": use_crs,
        "transform": from_origin(origin_x, origin_y, pixel_size_m, pixel_size_m),
        "nodata": nodata,
        "tiled": tiled,
    }
    if tiled:
        profile["blockxsize"] = block_size
        profile["blockysize"] = block_size
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT=area_or_point)
        dst.write(arr.astype(dtype), 1)
    if add_fake_overviews:
        with rasterio.open(path, "r+") as ds:
            ds.build_overviews([2, 4], Resampling.average)
    return path


def _south_pole_request(
    *,
    lat_deg: float = -90.0,
    lon_deg: float = 0.0,
    elev_m: float = -2500.0,
    max_dist_m: float = 1000.0,
    step_m: float = 200.0,
    az_step_deg: float = 30.0,
) -> HorizonRequest:
    azimuths = tuple(float(a) for a in range(0, 360, int(az_step_deg)))
    return HorizonRequest(
        observer=LunarCoordinate(
            latitude_deg=lat_deg,
            longitude_deg=lon_deg,
            elevation_datum_m=elev_m,
        ),
        observer_height_m=2.0,
        azimuths_deg=azimuths,
        maximum_distance_m=max_dist_m,
        sampling_interval_m=step_m,
    )


def test_real_provider_signed_bilinear_accuracy_single_open_and_cache_reuse(tmp_path: Path) -> None:
    # Tilted negative-elevation ramp: z(x, y) = -3000 + 0.02 * x - 0.01 * y
    pixel_size = 50.0
    width = 64
    height = 64
    origin_x = -1600.0
    origin_y = 1600.0
    cols = origin_x + (np.arange(width) + 0.5) * pixel_size
    rows = origin_y - (np.arange(height) + 0.5) * pixel_size
    xx, yy = np.meshgrid(cols, rows)
    elev = -3000.0 + 0.02 * xx - 0.01 * yy

    dem_path = _write_geo_dem(
        tmp_path / "ramp.tif",
        elev.astype(np.float64),
        origin_x=origin_x,
        origin_y=origin_y,
        pixel_size_m=pixel_size,
        add_fake_overviews=True,
    )
    store = VerifiedRealRasterStore(tmp_path / "store")
    spec = store.admit_raster(
        dem_path,
        source_id="pgda-test-ramp",
        product_identifier="PGDA-78-5M",
        native_resolution_m=50.0,
        elevation_uncertainty_m=0.5,
    )

    with VerifiedRealRasterSession(
        spec,
        mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root=store.store_root,
        verify_sha256_on_open=True,
    ) as session:
        provider = RealRasterTerrainProvider(
            session,
            sampling_mode=SamplingMode.BILINEAR,
            tile_size=16,
            max_cached_tiles=8,
        )
        # Analytical bilinear value off pixel centers must match float precision (no overviews).
        sample = provider.sample_projected(125.0, -240.0)
        expected_z = -3000.0 + 0.02 * 125.0 - 0.01 * (-240.0)
        assert sample.valid
        assert sample.elevation_m == pytest.approx(expected_z, abs=1e-9)

        service_res = RealHorizonApplicationService(
            snapshot_mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
            trusted_root=store.store_root,
            sampling_mode=SamplingMode.BILINEAR,
            tile_size=16,
            max_cached_tiles=8,
        ).calculate(_south_pole_request(az_step_deg=5.0), spec)

        assert service_res.provenance.open_count == 1
        assert service_res.provenance.sha256_check_count == 1
        assert service_res.provenance.tile_cache_hits > 50
        assert service_res.provenance.public_export_allowed is False
        assert (
            service_res.provenance.redistribution_tier is RedistributionTier.PRIVATE_RESEARCH_ONLY
        )
        serialized = str(service_res.provenance.to_dict())
        assert str(tmp_path) not in serialized
        assert tmp_path.name not in serialized


def test_pixel_registration_area_vs_point_vs_declared_center_tiepoint(tmp_path: Path) -> None:
    arr = np.array([[100.0, 200.0], [300.0, 400.0]], dtype=np.float32)
    area_tif = _write_geo_dem(
        tmp_path / "area.tif",
        arr,
        origin_x=0.0,
        origin_y=200.0,
        pixel_size_m=100.0,
        area_or_point="Area",
        tiled=False,
    )
    point_tif = _write_geo_dem(
        tmp_path / "point.tif",
        arr,
        origin_x=0.0,
        origin_y=200.0,
        pixel_size_m=100.0,
        area_or_point="Point",
        tiled=False,
    )
    # In standard AREA / GTiff convention, pixel (0, 0) center is at (50, 150) -> 100.0,
    # whereas unshifted declared_center_tiepoint_override places pixel (0, 0) center at (0, 200).
    area_spec = RealRasterSourceSpec(
        "area", area_tif, sha256_file(area_tif), product_identifier="PGDA-78-5M"
    )
    point_override_spec = RealRasterSourceSpec(
        "point-gmt",
        point_tif,
        sha256_file(point_tif),
        declared_center_tiepoint_override=True,
        product_identifier="PGDA-78-5M",
    )
    with (
        VerifiedRealRasterSession(area_spec) as s_area,
        VerifiedRealRasterSession(point_override_spec) as s_point,
    ):
        p_area = RealRasterTerrainProvider(s_area, sampling_mode=SamplingMode.BILINEAR)
        p_point = RealRasterTerrainProvider(
            s_point,
            sampling_mode=SamplingMode.BILINEAR,
            boundary_edge_policy=BoundaryEdgePolicy.STRICT_CENTER_HULL,
        )
        assert p_area.sample_projected(50.0, 150.0).elevation_m == pytest.approx(100.0)
        # Pixel (0, 0) center under declared center tiepoint is exact (0.0, 200.0):
        assert p_point.sample_projected(0.0, 200.0).elevation_m == pytest.approx(100.0)
        # Midpoint between pixel (0,0) center (0,200) and (1,0) center (100,200) -> 150.0:
        assert p_point.sample_projected(50.0, 200.0).elevation_m == pytest.approx(150.0)


def test_nodata_and_oob_produce_missing_intervals_never_zero(tmp_path: Path) -> None:
    arr = np.full((32, 32), -1500.0, dtype=np.float32)
    # Put a NoData hole in north-poleward X=0, Y>0 direction (~azimuth 0 deg)
    arr[0:10, 14:18] = -9999.0
    dem_path = _write_geo_dem(
        tmp_path / "nodata_hole.tif",
        arr,
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
        nodata=-9999.0,
    )
    spec = RealRasterSourceSpec(
        "nodata-test", dem_path, sha256_file(dem_path), product_identifier="PGDA-78-5M"
    )
    with VerifiedRealRasterSession(spec) as session:
        provider = RealRasterTerrainProvider(session, sampling_mode=SamplingMode.BILINEAR)
        # Ray due North (az=0, +Y): crosses valid center, then NoData hole, then OOB (>800 m)
        support = provider.samples_for_ray(
            LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1500.0),
            azimuth_deg=0.0,
            maximum_distance_m=1200.0,
            sampling_interval_m=100.0,
        )
        assert support.coverage is CoverageState.PARTIAL
        assert len(support.missing_intervals) >= 1
        assert all(
            sample.coordinate.resolved_elevation_datum_m() != 0.0 for sample in support.samples
        )


def test_antimeridian_and_pole_crossing_continuity(tmp_path: Path) -> None:
    # DEM centered around (lat=-89.9, lon=180.0) crossing the +/-180 antimeridian
    cx, cy = forward_polar_stereographic(-89.9, 180.0)
    dem_path = _write_geo_dem(
        tmp_path / "antimeridian.tif",
        np.full((32, 32), -1800.0, dtype=np.float32),
        origin_x=cx - 800.0,
        origin_y=cy + 800.0,
        pixel_size_m=50.0,
    )
    spec = RealRasterSourceSpec(
        "antimeridian", dem_path, sha256_file(dem_path), product_identifier="PGDA-78-5M"
    )
    with VerifiedRealRasterSession(spec) as session:
        provider = RealRasterTerrainProvider(session)
        # Eastbound ray across 180 -> -179.x and Westbound across 180 -> +179.x stay inside DEM.
        obs = LunarCoordinate(latitude_deg=-89.9, longitude_deg=180.0, elevation_datum_m=-1800.0)
        for az in (45.0, 90.0, 270.0, 315.0):
            sup = provider.samples_for_ray(
                obs, az, maximum_distance_m=500.0, sampling_interval_m=100.0
            )
            assert sup.coverage is CoverageState.COMPLETE
            assert len(sup.samples) == 5


def test_isolated_snapshot_cleanup_on_cancellation_and_midrun_tamper(tmp_path: Path) -> None:
    dem_path = _write_geo_dem(
        tmp_path / "tamper.tif",
        np.full((32, 32), -2000.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    temp_root = tmp_path / "temp_snaps"
    spec = RealRasterSourceSpec(
        "tamper-test", dem_path, sha256_file(dem_path), product_identifier="PGDA-78-5M"
    )
    service = RealHorizonApplicationService(
        snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        temporary_parent=temp_root,
    )

    class CancellingEngine:
        def __init__(self, _provider: RealRasterTerrainProvider) -> None:
            pass

        def calculate(self, _req: HorizonRequest):
            raise RealHorizonCancellationError("cancelled by caller")

    with pytest.raises(RealHorizonCancellationError):
        service.calculate(
            _south_pole_request(max_dist_m=500.0, step_m=100.0),
            spec,
            engine_factory=CancellingEngine,
        )
    assert list(temp_root.glob("*")) == []

    # Direct session tamper check detects mid-lease replacement / size mutation
    with pytest.raises(RealTerrainIntegrityError, match="mutation"):
        session = VerifiedRealRasterSession(
            spec, mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE, verify_sha256_on_open=True
        )
        session.open()
        try:
            os.chmod(dem_path, stat.S_IRUSR | stat.S_IWUSR)
            with dem_path.open("ab") as fh:
                fh.write(b"corrupt")
            session.verify_unchanged_before_commit()
        finally:
            session.close()


def test_rejects_earth_crs_and_non_nasa_origin_and_supports_parallel_threads(
    tmp_path: Path,
) -> None:
    earth_tif = _write_geo_dem(
        tmp_path / "earth.tif", np.zeros((16, 16), dtype=np.float32), crs="EPSG:3032"
    )
    earth_spec = RealRasterSourceSpec(
        "earth", earth_tif, sha256_file(earth_tif), product_identifier="PGDA-78-5M"
    )
    with pytest.raises(RealTerrainIntegrityError, match="non-lunar"):
        with VerifiedRealRasterSession(earth_spec):
            pass

    with pytest.raises(RealTerrainIntegrityError, match="G2-DEC-001"):
        RealRasterSourceSpec("jaxa", earth_tif, origin_class=OriginClass.MIXED_ORIGIN)

    valid_tif = _write_geo_dem(
        tmp_path / "parallel.tif",
        np.full((32, 32), -1400.0, dtype=np.float32),
        origin_x=-800.0,
        origin_y=800.0,
        pixel_size_m=50.0,
    )
    valid_spec = RealRasterSourceSpec(
        "parallel", valid_tif, sha256_file(valid_tif), product_identifier="PGDA-78-5M"
    )
    svc = RealHorizonApplicationService(
        snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY, temporary_parent=tmp_path / "t"
    )

    def run_once(offset: float):
        return svc.calculate(
            _south_pole_request(
                lat_deg=-90.0, elev_m=-1400.0 + offset, max_dist_m=500.0, step_m=100.0
            ),
            valid_spec,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_once, 0.0)
        f2 = pool.submit(run_once, 1.0)
        r1 = f1.result()
        r2 = f2.result()
    assert len(r1.profile.directions) == len(r2.profile.directions)
    assert list((tmp_path / "t").glob("*")) == []


def test_readonly_store_rejects_hardlink_and_spec_enforces_product_governance(
    tmp_path: Path,
) -> None:
    src = _write_geo_dem(
        tmp_path / "source.tif",
        np.full((16, 16), -1200.0, dtype=np.float32),
        origin_x=-400.0,
        origin_y=400.0,
        pixel_size_m=50.0,
    )
    digest = sha256_file(src)

    with pytest.raises(RealTerrainIntegrityError, match="blocked"):
        RealRasterSourceSpec(
            "clones",
            src,
            digest,
            product_identifier="PGDA_78_Clones",
        )
    with pytest.raises(RealTerrainIntegrityError, match="PUBLIC_ALLOWED"):
        RealRasterSourceSpec(
            "pgda-public",
            src,
            digest,
            product_identifier="PGDA-78-5M",
            redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        )

    hardlink = tmp_path / "hardlinked.tif"
    os.link(src, hardlink)
    linked_spec = RealRasterSourceSpec(
        "hardlinked", hardlink, digest, product_identifier="PGDA-78-5M"
    )
    with pytest.raises(RealTerrainIntegrityError, match="hardlinked"):
        with VerifiedRealRasterSession(
            linked_spec,
            mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        ):
            pass

    # Isolated copy still succeeds safely because it duplicates into a private single-link snapshot.
    with VerifiedRealRasterSession(
        linked_spec,
        mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        temporary_parent=tmp_path / "iso",
    ) as iso_session:
        assert iso_session.active_path != hardlink
        iso_session.verify_unchanged_before_commit()


def test_store_catalog_normalization_manifest_errors_permissions_and_concurrent_admission(
    tmp_path: Path,
) -> None:
    from simulator.data_validation.manifests import (
        AccessControlTier,
        AcquisitionStatus,
        DatasetCategory,
        FileInformation,
        Governance,
        Provenance,
        RedistributionStatus,
        ScientificMetadata,
        SpatialMetadata,
        TerrainDatasetManifest,
        UsageStatus,
        VerificationStatus,
    )
    from simulator.data_validation.models import PixelRegistration

    src = _write_geo_dem(
        tmp_path / "caller_writable.tif",
        np.full((16, 16), -1200.0, dtype=np.float32),
        origin_x=-400.0,
        origin_y=400.0,
        pixel_size_m=50.0,
    )
    digest = sha256_file(src)

    # Finding #7: normalized separators/case match catalog rules.
    with pytest.raises(RealTerrainIntegrityError, match="PUBLIC_ALLOWED"):
        RealRasterSourceSpec(
            "pgda-norm",
            src,
            digest,
            product_identifier="pgda_78_5m",
            redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        )
    lola_spec = RealRasterSourceSpec(
        "lola-norm",
        src,
        digest,
        product_identifier="lola_4_gdr_pure",
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
    )
    assert lola_spec.product_identifier == "lola_4_gdr_pure"

    # Finding #8: invalid manifest extracts findings cleanly rather than AttributeError.
    blocked_manifest = TerrainDatasetManifest(
        schema_version=2,
        dataset_id="bad-manifest",
        name="Blocked Manifest",
        version="2026.1",
        provider="NASA GSFC PGDA",
        product_identifier="PGDA-78-5M",
        description="Blocked test manifest.",
        category=DatasetCategory.ELEVATION,
        spatial=SpatialMetadata(
            crs=canonical_south_pole_crs().to_wkt(),
            coordinate_reference_frame="MOON_ME",
            horizontal_datum="MOON_ME",
            vertical_datum="MOON_ME_SPHERE_R1737400M_PROVISIONAL",
            coordinate_units="m",
            bounds=(-400.0, -400.0, 400.0, 400.0),
            pixel_registration=PixelRegistration.AREA,
            resolution=(50.0, 50.0),
            width=16,
            height=16,
            provisional_flags=("CRS_PROVISIONAL",),
        ),
        file=FileInformation(
            storage_reference=src.name,
            file_format="GeoTIFF",
            size_bytes=src.stat().st_size,
            sha256=digest,
            nodata="-9999.0",
            data_type="float32",
        ),
        scientific=ScientificMetadata(
            elevation_units="m",
            effective_resolution_m=5.0,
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
            usage_status=UsageStatus.BLOCKED,
            redistribution_status=RedistributionStatus.BLOCKED,
            acquisition_status=AcquisitionStatus.BLOCKED,
            verification_status=VerificationStatus.STRUCTURALLY_VALIDATED,
            origin_class=OriginClass.NASA_SOLE,
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            access_control_tier=AccessControlTier.OPEN_ARCHIVE_PRIVATE_USE,
            blocker_ref="G2-DEC-002",
        ),
        synthetic=False,
    )
    with pytest.raises(RealTerrainIntegrityError, match="failed governance validation"):
        RealRasterSourceSpec(
            "bad-manifest",
            src,
            digest,
            manifest=blocked_manifest,
            product_identifier="PGDA-78-5M",
        )

    # Finding #9: VERIFIED_READONLY_STORE does not chmod caller files outside store admission.
    os.chmod(src, stat.S_IRUSR | stat.S_IWUSR)
    caller_spec = RealRasterSourceSpec("caller-file", src, digest, product_identifier="PGDA-78-5M")
    with VerifiedRealRasterSession(
        caller_spec, mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE
    ) as session:
        assert (src.stat().st_mode & stat.S_IWUSR) != 0
        assert session.identity.readonly_enforced is False

    # Finding #10: concurrent store admissions never collide or fail on existing read-only targets.
    store = VerifiedRealRasterStore(tmp_path / "store")
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(
            store.admit_raster,
            src,
            "concurrent-src",
            expected_sha256=digest,
            product_identifier="PGDA-78-5M",
        )
        f2 = pool.submit(
            store.admit_raster,
            src,
            "concurrent-src",
            expected_sha256=digest,
            product_identifier="PGDA-78-5M",
        )
        s1 = f1.result()
        s2 = f2.result()
    assert s1.raster_path == s2.raster_path
    assert not list(s1.raster_path.parent.glob("*.admit.tmp"))
    with VerifiedRealRasterSession(
        s1,
        mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root=tmp_path / "store",
    ) as admitted_sess:
        assert admitted_sess.identity.readonly_enforced is True


def test_stage_c4_catalog_lookup_and_pre_commit_tamper_guards(tmp_path: Path) -> None:
    from simulator.terrain_adapter.real_store import validate_product_governance

    for bad_id in ("SLDEM 2015", "pgda_78 Clones", "JAXA Kaguya DTM", "WAC_GLD100"):
        with pytest.raises(RealTerrainIntegrityError):
            validate_product_governance(
                bad_id, OriginClass.NASA_SOLE, RedistributionTier.PRIVATE_RESEARCH_ONLY
            )

    surf_rule = validate_product_governance(
        "PGDA-78-5M-SURF", OriginClass.NASA_SOLE, RedistributionTier.PRIVATE_RESEARCH_ONLY
    )
    assert surf_rule is not None
    assert surf_rule.product_identifier == "PGDA-78-5M"
    assert surf_rule.checksum_authority == "SIZE_AND_DUAL_FETCH_ONLY"

    pgda90_20 = validate_product_governance(
        "PGDA-90-20M", OriginClass.NASA_SOLE, RedistributionTier.PRIVATE_RESEARCH_ONLY
    )
    assert pgda90_20 is not None
    assert pgda90_20.nominal_resolution_m == 20.0

    src = _write_geo_dem(
        tmp_path / "ro_src.tif",
        np.full((16, 16), -1250.0, dtype=np.float32),
        origin_x=-400.0,
        origin_y=400.0,
        pixel_size_m=50.0,
    )
    digest = sha256_file(src)
    store = VerifiedRealRasterStore(tmp_path / "ro_store")
    admitted = store.admit_raster(
        src, "ro-guard", expected_sha256=digest, product_identifier="PGDA-78-5M"
    )

    with VerifiedRealRasterSession(
        admitted,
        mode=RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root=tmp_path / "ro_store",
        verify_sha256_before_commit=True,
    ) as strict_sess:
        assert strict_sess.sha256_check_count == 1
        strict_sess.verify_unchanged_before_commit()
        assert strict_sess.sha256_check_count == 2
        # Relaxing read-only protection mid-calculation fails pre-commit guard
        os.chmod(admitted.raster_path, stat.S_IRUSR | stat.S_IWUSR)
        try:
            with pytest.raises(RealTerrainIntegrityError, match="Read-only protection"):
                strict_sess.verify_unchanged_before_commit()
        finally:
            os.chmod(admitted.raster_path, stat.S_IRUSR)


@pytest.mark.parametrize(
    ("origin_x", "missing_center", "total_cells", "valid_cells"),
    [
        (-105.0, False, 9, 9),
        (-105.0, True, 9, 4),
        (-5.0, False, 9, 3),
        (100.0, False, 8, 0),
    ],
)
def test_staged_footprint_coverage_requires_elevation_and_slope_support(
    tmp_path: Path, origin_x: float, missing_center: bool, total_cells: int, valid_cells: int
) -> None:
    # 10 m pixels with a plane of rise/run = 0.2, entirely below -9999 m.
    ramp = np.tile(-10100.0 + 2 * np.arange(21, dtype=float), (21, 1))
    if missing_center:
        ramp[10, 10] = -32768.0
    dem = _write_geo_dem(
        tmp_path / "control.tif",
        ramp,
        origin_x=origin_x,
        origin_y=105.0,
        pixel_size_m=10.0,
        nodata=-32768.0,
    )
    spec = VerifiedRealRasterStore(tmp_path / "store").admit_raster(
        dem,
        "private-control",
        expected_sha256=sha256_file(dem),
        product_identifier="PGDA-78-5M",
    )
    footprint = LandingFootprint(
        footprint_id="pole-control",
        center_latitude_deg=-90,
        center_longitude_deg=0,
        radius_m=15.0,
    )
    with VerifiedRealRasterSession(spec) as session:
        evidence = extract_staged_terrain(session, footprint, 15.0)
        tighter = extract_staged_terrain(session, footprint, 10.0).statistics
        oversized = footprint.model_copy(update={"radius_m": 10_000.0})
        with pytest.raises(ValueError, match="terrain sampling budget"):
            extract_staged_terrain(session, oversized, 15.0)

    stats = evidence.statistics
    assert evidence.source_sha256 == sha256_file(dem)
    assert evidence.footprint == footprint
    assert evidence.projected_center_m == (0.0, 0.0)
    assert stats.total_footprint_cells == total_cells
    assert stats.valid_terrain_cells == valid_cells
    assert stats.missing_terrain_cells == total_cells - valid_cells
    assert (
        stats.terrain_coverage_fraction
        == tighter.terrain_coverage_fraction
        == valid_cells / total_cells
    )
    assert tighter.fraction_below_slope_threshold == 0.0
    if valid_cells:
        assert stats.mean_slope_deg == pytest.approx(np.degrees(np.arctan(0.2)))
        assert stats.fraction_below_slope_threshold == 1.0
