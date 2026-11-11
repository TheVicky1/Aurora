"""Targeted regression tests for every PR #50 / CodeRabbit review fix."""

from __future__ import annotations

import gzip
import importlib.util
import io
import json
import tarfile
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin

from simulator.acquisition.client import (
    AcquisitionRequest,
    ControlledNasaDownloader,
    HttpStreamResponse,
    UrllibHttpTransport,
    inspect_and_validate_payload,
)
from simulator.acquisition.guards import MAX_REDIRECT_HOPS, AcquisitionGovernanceError
from simulator.acquisition.pds_labels import PdsLabelError, cross_validate_pds_label_with_geotiff
from simulator.acquisition.readiness import default_data_root
from simulator.acquisition.staging import AutomatedNasaStagingService, StagingValidator
from simulator.contracts import LunarCoordinate
from simulator.data_validation import (
    BandRole,
    MultiscaleOverlapStatus,
    OriginClass,
    RedistributionTier,
    inspect_raster,
    normalize_raster_to_cog,
    sha256_file,
    validate_multiscale_overlap,
)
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
from simulator.data_validation.models import PixelRegistration
from simulator.data_validation.normalization import NormalizationError
from simulator.geodesy import (
    canonical_south_pole_crs,
    verify_declared_raster_bounds_against_projection,
)
from simulator.horizon.models import HorizonRequest
from simulator.terrain_adapter import (
    MultiScaleHorizonApplicationService,
    MultiScaleLayerConfig,
    MultiScaleSeamPolicy,
    MultiScaleTerrainRayProvider,
    RealHorizonApplicationService,
    RealRasterSnapshotMode,
    RealRasterSourceSpec,
    RealTerrainIntegrityError,
    SeamBlendMode,
    TerrainTier,
    VerifiedRealRasterSession,
    VerifiedRealRasterStore,
)


def _load_policy_module() -> Any:
    """Dynamically load `scripts/check_repository_policy.py` for unit assertions."""
    source = Path(__file__).parents[3] / "scripts" / "check_repository_policy.py"
    specification = importlib.util.spec_from_file_location("repository_policy", source)
    assert specification and specification.loader
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def _write_polar_tif(
    path: Path,
    arr: np.ndarray,
    *,
    origin_x: float | None = None,
    origin_y: float | None = None,
    pixel_size_m: float = 100.0,
    crs: Any | None = None,
    nodata: float = -9999.0,
    dtype: str = "float32",
    area_or_point: str = "Area",
) -> Path:
    """Write a minimal single-band polar stereographic GeoTIFF for regression tests."""
    h, w = arr.shape
    ox = -(w * pixel_size_m) / 2.0 if origin_x is None else origin_x
    oy = (h * pixel_size_m) / 2.0 if origin_y is None else origin_y
    profile = {
        "driver": "GTiff",
        "width": int(w),
        "height": int(h),
        "count": 1,
        "dtype": dtype,
        "crs": canonical_south_pole_crs() if crs is None else crs,
        "transform": from_origin(ox, oy, pixel_size_m, pixel_size_m),
        "nodata": nodata,
        "tiled": False,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT=area_or_point)
        dst.write(arr.astype(np.dtype(dtype)), 1)
    return path


def test_repository_policy_restricts_images_to_docs_assets_and_derived_keys_across_data(
    tmp_path: Path,
) -> None:
    policy = _load_policy_module()
    png_header = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16

    (tmp_path / "docs" / "assets").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "assets" / "ok.png").write_bytes(png_header)
    (tmp_path / "assets").mkdir(parents=True, exist_ok=True)
    (tmp_path / "assets" / "bad.png").write_bytes(png_header)
    (tmp_path / "docs" / "bad.png").write_bytes(png_header)

    (tmp_path / "data" / "samples").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "samples" / "leak.json").write_text(
        json.dumps({"horizon_angles_deg": [1.0, 2.0]}), encoding="utf-8"
    )

    assert policy.violations(tmp_path, ["docs/assets/ok.png"], 1024) == []

    bad_assets = policy.violations(tmp_path, ["assets/bad.png"], 1024)
    assert len(bad_assets) == 1 and "docs/assets" in bad_assets[0]

    bad_docs = policy.violations(tmp_path, ["docs/bad.png"], 1024)
    assert len(bad_docs) == 1 and "docs/assets" in bad_docs[0]

    bad_data = policy.violations(tmp_path, ["data/samples/leak.json"], 1024)
    assert len(bad_data) == 1 and "prohibited derived scientific array inside data/:" in bad_data[0]


def test_urllib_transport_resets_redirect_hops_on_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    base_url = "https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/start.tif"
    hop_urls = [
        f"https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/hop{i}.tif"
        for i in range(1, MAX_REDIRECT_HOPS + 1)
    ]

    class _FakeHttpResponse:
        def __init__(self, final_url: str, payload: bytes) -> None:
            self._final_url = final_url
            self._stream = io.BytesIO(payload)
            self.status = 200
            self.headers = Message()
            self.headers["Content-Type"] = "image/tiff"
            self.headers["Content-Length"] = str(len(payload))

        def geturl(self) -> str:
            return self._final_url

        def read(self, size: int = -1) -> bytes:
            return self._stream.read(size)

        def close(self) -> None:
            self._stream.close()

    attempt_counter = {"n": 0}

    class _FakeOpener:
        def __init__(self, redirect_handler: urllib.request.HTTPRedirectHandler) -> None:
            self._redirect_handler = redirect_handler

        def open(self, req: urllib.request.Request, timeout: float = 30.0) -> _FakeHttpResponse:
            del timeout
            attempt_counter["n"] += 1
            cur_req: urllib.request.Request | None = req
            for hop in hop_urls:
                assert cur_req is not None
                cur_req = self._redirect_handler.redirect_request(
                    cur_req, None, 302, "Found", Message(), hop
                )
            if attempt_counter["n"] == 1:
                raise urllib.error.HTTPError(
                    hop_urls[-1], 503, "Service Unavailable", Message(), None
                )
            return _FakeHttpResponse(hop_urls[-1], b"II*\x00\x08\x00\x00\x00")

    def fake_build_opener(*handlers: Any) -> _FakeOpener:
        redirect_handler = next(
            h for h in handlers if isinstance(h, urllib.request.HTTPRedirectHandler)
        )
        return _FakeOpener(redirect_handler)

    monkeypatch.setattr(urllib.request, "build_opener", fake_build_opener)
    transport = UrllibHttpTransport(max_retries=1, backoff_base_seconds=0.0)
    resp = transport.stream_get(base_url)
    assert attempt_counter["n"] == 2
    assert len(resp.redirect_chain) == MAX_REDIRECT_HOPS + 1
    assert resp.redirect_chain[0] == base_url
    assert resp.redirect_chain[-1] == hop_urls[-1]
    assert b"".join(resp.chunks) == b"II*\x00\x08\x00\x00\x00"


def test_inspect_payload_dual_fetch_part_suffixes_and_corrupt_tgz_trailer(tmp_path: Path) -> None:
    tif_src = _write_polar_tif(tmp_path / "source.tif", np.full((8, 8), -100.0, dtype="float32"))
    tif_part_a = tmp_path / "product.tif.part.a"
    tif_part_a.write_bytes(tif_src.read_bytes())

    assert inspect_and_validate_payload(tif_part_a, expect_binary_raster=False) == "TIFF"
    assert (
        inspect_and_validate_payload(
            tif_part_a, expect_binary_raster=False, target_filename="product.tif"
        )
        == "TIFF"
    )
    bad_part_a = tmp_path / "deceptive.tif.part.a"
    bad_part_a.write_bytes(b"NOT_A_TIFF_PAYLOAD")
    with pytest.raises(AcquisitionGovernanceError, match="non-TIFF"):
        inspect_and_validate_payload(bad_part_a, expect_binary_raster=False)

    tgz_buf = io.BytesIO()
    with gzip.GzipFile(fileobj=tgz_buf, mode="wb") as gz:
        with tarfile.open(fileobj=gz, mode="w") as tf:
            data = b"roi-content"
            info = tarfile.TarInfo("rois/sample.txt")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    valid_tgz = tmp_path / "ok.tar.gz"
    valid_tgz.write_bytes(tgz_buf.getvalue())
    assert inspect_and_validate_payload(valid_tgz) == "TGZ_ARCHIVE"

    corrupt_bytes = bytearray(tgz_buf.getvalue())
    corrupt_bytes[-2] ^= 0xFF
    bad_tgz = tmp_path / "corrupt_trailer.tar.gz"
    bad_tgz.write_bytes(bytes(corrupt_bytes))
    with pytest.raises(AcquisitionGovernanceError, match="TGZ archive validation failed"):
        inspect_and_validate_payload(bad_tgz)


def test_downloader_rejects_truncated_stream_without_expected_bytes(tmp_path: Path) -> None:
    tif_src = _write_polar_tif(tmp_path / "src.tif", np.full((8, 8), -200.0, dtype="float32"))
    raw = tif_src.read_bytes()
    sha = sha256_file(tif_src)
    url = "https://pgda.gsfc.nasa.gov/products/78/dem.tif"

    class _StaticTransport:
        def __init__(self, maker: Any) -> None:
            self._maker = maker

        def stream_get(self, target_url: str, *, range_start: int = 0) -> HttpStreamResponse:
            return self._maker(target_url, range_start)

    # HTTP 200 truncated relative to Content-Length with expected_bytes=None
    dest_200 = tmp_path / "trunc200.tif"
    req_200 = AcquisitionRequest(
        dataset_id="trunc-200",
        product_identifier="PGDA-78-5M",
        source_url=url,
        expected_sha256=sha,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=dest_200,
        expected_bytes=None,
    )
    trunc_200 = _StaticTransport(
        lambda u, _r: HttpStreamResponse(
            200, u, (u,), "image/tiff", len(raw), iter([raw[: len(raw) // 2]])
        )
    )
    with pytest.raises(AcquisitionGovernanceError, match="Content-Length"):
        ControlledNasaDownloader(trunc_200, network_execution_enabled=True).download(req_200)
    assert not dest_200.with_name(dest_200.name + ".part").exists()

    # HTTP 206 resume mismatched against Content-Range slice/total with expected_bytes=None
    dest_206 = tmp_path / "trunc206.tif"
    split = len(raw) // 2
    dest_206.with_name(dest_206.name + ".part").write_bytes(raw[:split])
    req_206 = AcquisitionRequest(
        dataset_id="trunc-206",
        product_identifier="PGDA-78-5M",
        source_url=url,
        expected_sha256=sha,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=dest_206,
        expected_bytes=None,
    )
    trunc_206 = _StaticTransport(
        lambda u, start: HttpStreamResponse(
            206,
            u,
            (u,),
            "image/tiff",
            len(raw) - start - 8,
            iter([raw[start : len(raw) - 8]]),
            content_range=f"bytes {start}-{len(raw) - 1}/{len(raw)}",
        )
    )
    with pytest.raises(AcquisitionGovernanceError, match="Content-Range"):
        ControlledNasaDownloader(trunc_206, network_execution_enabled=True).download(req_206)
    assert not dest_206.with_name(dest_206.name + ".part").exists()


def test_default_data_root_and_pds3_offset_and_atomic_receipt(tmp_path: Path) -> None:
    expected_repo_root = Path(__file__).resolve().parents[3]
    assert default_data_root(env={}) == (expected_repo_root / "data").resolve()

    # Rectangular 12x16 raster off-pole to prove exact (offset + 0.5) * scale matching
    tif = _write_polar_tif(
        tmp_path / "rect.tif",
        np.full((12, 16), -500.0, dtype="float32"),
        origin_x=-900.0,
        origin_y=700.0,
        pixel_size_m=100.0,
    )
    lbl = tmp_path / "rect.lbl"
    lbl.write_text(
        "\n".join(
            [
                'DATA_SET_ID = "LRO-L-LROC-5-RDR-V1.0"',
                'PRODUCT_ID = "NAC_DTM_SHACKRDGE02"',
                "OBJECT = IMAGE",
                "  LINES = 12",
                "  LINE_SAMPLES = 16",
                "  MISSING_CONSTANT = -9999.0",
                "END_OBJECT = IMAGE",
                "OBJECT = IMAGE_MAP_PROJECTION",
                '  MAP_PROJECTION_TYPE = "POLAR STEREOGRAPHIC"',
                "  A_AXIS_RADIUS = 1737.4 <km>",
                "  B_AXIS_RADIUS = 1737.4 <km>",
                "  C_AXIS_RADIUS = 1737.4 <km>",
                "  CENTER_LATITUDE = -90.0 <deg>",
                "  CENTER_LONGITUDE = 0.0 <deg>",
                "  MAP_SCALE = 0.1 <km/pixel>",
                "  LINE_PROJECTION_OFFSET = 6.5",
                "  SAMPLE_PROJECTION_OFFSET = 8.5",
                '  PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"',
                "  POSITIVE_LONGITUDE_DIRECTION = EAST",
                '  COORDINATE_SYSTEM_NAME = "MEAN_EARTH"',
                "END_OBJECT = IMAGE_MAP_PROJECTION",
            ]
        ),
        encoding="utf-8",
    )
    parsed = cross_validate_pds_label_with_geotiff(lbl, tif)
    assert parsed.sample_projection_offset == pytest.approx(8.5)
    assert parsed.line_projection_offset == pytest.approx(6.5)

    # COORDINATE_SYSTEM_TYPE must NOT substitute for PROJECTION_LATITUDE_TYPE
    bad_lbl = tmp_path / "no_lat_type.lbl"
    bad_lbl.write_text(
        lbl.read_text(encoding="utf-8").replace(
            'PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"',
            'COORDINATE_SYSTEM_TYPE = "PLANETOCENTRIC"',
        ),
        encoding="utf-8",
    )
    with pytest.raises(PdsLabelError, match="PROJECTION_LATITUDE_TYPE"):
        cross_validate_pds_label_with_geotiff(bad_lbl, tif)

    # Atomic staging receipt write + verification leaves no temp siblings
    svc = AutomatedNasaStagingService(data_root=tmp_path / "data")
    receipt_path = tmp_path / "data" / "manifests" / "staging_receipt.json"
    svc._write_receipt_json(
        receipt_path=receipt_path,
        owner_signoff_ref="OWNER-SIGNOFF",
        group_ids=("baseline-control",),
        entries={},
    )
    assert receipt_path.is_file()
    assert [p.name for p in receipt_path.parent.iterdir()] == ["staging_receipt.json"]
    validator = StagingValidator(data_root=tmp_path / "data", receipt_path=receipt_path)
    assert validator._load_receipts() == {}


def test_false_origin_pole_bounds_and_512_cog_and_source_mutation_and_overlap_min(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crs_shifted = CRS.from_proj4(
        "+proj=stere +lat_0=-90 +lon_0=0 +k=1 +x_0=500000 +y_0=500000 +R=1737400 +units=m +no_defs"
    )
    shifted_tif = _write_polar_tif(
        tmp_path / "shifted_pole.tif",
        np.full((8, 8), -1000.0, dtype="float32"),
        origin_x=499600.0,
        origin_y=500400.0,
        pixel_size_m=100.0,
        crs=crs_shifted,
    )
    diag = verify_declared_raster_bounds_against_projection(shifted_tif)
    assert diag["pole_in_bounds"] is True
    assert diag["interior_center_roundtrip_error_m"] <= 1e-6

    # 512x512 single-block COG with BLOCKSIZE=512
    src_512 = _write_polar_tif(
        tmp_path / "src_512.tif", np.full((512, 512), -1000.0, dtype="float32"), pixel_size_m=10.0
    )
    src_512_sha = sha256_file(src_512)
    cog_512 = tmp_path / "cog_512.tif"
    res_512 = normalize_raster_to_cog(src_512, cog_512, src_512_sha, block_size=512)
    assert res_512.is_cog_compatible is True
    inspected_512 = inspect_raster(cog_512, inspect_content=False)
    assert inspected_512.tiled is True
    assert inspected_512.is_cog_compatible is True

    # Mutating source file during normalization must fail before replacing output
    import simulator.data_validation.normalization as norm_mod

    orig_rio_copy = norm_mod.rio_copy
    target_out = tmp_path / "existing_out.tif"
    target_out.write_bytes(b"KEEP_ORIGINAL")

    def mutating_rio_copy(*args: Any, **kwargs: Any) -> Any:
        out = orig_rio_copy(*args, **kwargs)
        _write_polar_tif(src_512, np.full((512, 512), -1234.0, dtype="float32"), pixel_size_m=10.0)
        return out

    monkeypatch.setattr(norm_mod, "rio_copy", mutating_rio_copy)
    with pytest.raises(NormalizationError, match="changed during COG normalization"):
        normalize_raster_to_cog(src_512, target_out, src_512_sha, block_size=512)
    assert target_out.read_bytes() == b"KEEP_ORIGINAL"
    monkeypatch.undo()

    # Overlap must honor caller's min_valid_overlap_samples > evaluated grid size
    ov_a = _write_polar_tif(tmp_path / "ov_a.tif", np.full((8, 8), -1000.0, dtype="float32"))
    ov_b = _write_polar_tif(tmp_path / "ov_b.tif", np.full((8, 8), -1000.0, dtype="float32"))
    ov_diag = validate_multiscale_overlap(
        ov_a, ov_b, grid_samples_per_axis=4, min_valid_overlap_samples=32
    )
    assert ov_diag.status is MultiscaleOverlapStatus.NO_OVERLAP
    assert ov_diag.samples_evaluated == 16
    assert ov_diag.valid_overlap_samples == 16


def test_real_store_and_multiscale_role_geometry_blend_and_per_request_receipts(
    tmp_path: Path,
) -> None:
    store = VerifiedRealRasterStore(tmp_path / "store")
    clones_tif = _write_polar_tif(
        tmp_path / "clones.tif", np.full((8, 8), -1000.0, dtype="float32")
    )
    with pytest.raises(RealTerrainIntegrityError, match="clones"):
        store.admit_raster(clones_tif, "bad-clones", product_identifier="PGDA-78-5M")
    assert not (tmp_path / "store" / "bad-clones").exists()

    # Non-elevation products rejected in ELEVATION role and primary horizon services
    psr_tif = _write_polar_tif(
        tmp_path / "psr.tif", np.ones((16, 16), dtype="int16"), nodata=-32768, dtype="int16"
    )
    with pytest.raises(RealTerrainIntegrityError, match="role violation"):
        RealRasterSourceSpec(
            "bad-psr-default", psr_tif, sha256_file(psr_tif), product_identifier="PGDA-69-PSR"
        )
    with pytest.raises(RealTerrainIntegrityError, match="role violation"):
        store.admit_raster(psr_tif, "bad-psr-store", product_identifier="PGDA-69-PSR")

    psr_mask_spec = store.admit_raster(
        psr_tif, "psr-mask", product_identifier="PGDA-69-PSR", band_role=BandRole.MASK
    )
    assert psr_mask_spec.band_role is BandRole.MASK
    req = HorizonRequest(
        observer=LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0),
        observer_height_m=2.0,
        azimuths_deg=(0.0,),
        maximum_distance_m=300.0,
        sampling_interval_m=100.0,
    )
    with pytest.raises(RealTerrainIntegrityError, match="BandRole.ELEVATION"):
        RealHorizonApplicationService(trusted_root=store.store_root).calculate(req, psr_mask_spec)
    with pytest.raises(RealTerrainIntegrityError, match="BandRole.ELEVATION"):
        MultiScaleLayerConfig(psr_mask_spec, tier=TerrainTier.TIER_1_NEAR_FIELD)

    # Synthetic unspecified passthrough in multiscale
    synth_tif = _write_polar_tif(tmp_path / "synth.tif", np.full((16, 16), -900.0, dtype="float32"))
    synth_spec = RealRasterSourceSpec(
        "synth-id",
        synth_tif,
        sha256_file(synth_tif),
        product_identifier="SYNTHETIC_TEST",
        allow_synthetic_unspecified=True,
    )
    synth_cfg = MultiScaleLayerConfig(
        synth_spec, tier=TerrainTier.TIER_1_NEAR_FIELD, max_distance_m=300.0
    )
    synth_res = MultiScaleHorizonApplicationService(
        snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        trusted_root=tmp_path,
        temporary_parent=tmp_path,
    ).calculate(req, [synth_cfg])
    assert synth_res.provenance.ordered_sources[0].used_in_profile is True

    # Companion geometry mismatch rejected cleanly before computation
    fine_tif = _write_polar_tif(
        tmp_path / "fine.tif", np.full((16, 16), -900.0, dtype="float32"), pixel_size_m=50.0
    )
    wrong_dim_ldec = _write_polar_tif(
        tmp_path / "wrong_ldec.tif", np.full((8, 8), 2.0, dtype="float32"), pixel_size_m=100.0
    )
    fine_spec = RealRasterSourceSpec(
        "fine", fine_tif, sha256_file(fine_tif), product_identifier="PGDA-78-5M"
    )
    wrong_ldec_spec = RealRasterSourceSpec(
        "ldec-bad",
        wrong_dim_ldec,
        sha256_file(wrong_dim_ldec),
        product_identifier="PGDA-78-5M",
        band_role=BandRole.LDEC,
    )
    with pytest.raises(RealTerrainIntegrityError, match="dimensions"):
        with MultiScaleTerrainRayProvider(
            [
                MultiScaleLayerConfig(
                    fine_spec, tier=TerrainTier.TIER_1_NEAR_FIELD, ldec_spec=wrong_ldec_spec
                )
            ],
            snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
            trusted_root=tmp_path,
            temporary_parent=tmp_path,
        ):
            pass


def test_multiscale_companion_mismatch_and_blend_uncertainty_and_batch_receipts(
    tmp_path: Path,
) -> None:
    fine_tif = _write_polar_tif(
        tmp_path / "f2.tif", np.full((24, 24), -900.0, dtype="float32"), pixel_size_m=50.0
    )
    fine_unc_tif = _write_polar_tif(
        tmp_path / "f2_unc.tif", np.full((24, 24), 1.5, dtype="float32"), pixel_size_m=50.0
    )
    bad_unc_tif = _write_polar_tif(
        tmp_path / "bad_unc.tif",
        np.full((24, 24), 1.5, dtype="float32"),
        origin_x=-550.0,
        origin_y=600.0,
        pixel_size_m=50.0,
    )
    coarse_tif = _write_polar_tif(
        tmp_path / "c2.tif", np.full((24, 24), -902.0, dtype="float32"), pixel_size_m=100.0
    )

    fine_spec = RealRasterSourceSpec(
        "fine2", fine_tif, sha256_file(fine_tif), product_identifier="PGDA-78-5M"
    )
    bad_unc_spec = RealRasterSourceSpec(
        "badunc",
        bad_unc_tif,
        sha256_file(bad_unc_tif),
        product_identifier="PGDA-78-5M",
        band_role=BandRole.UNCERTAINTY,
    )
    bad_provider = MultiScaleTerrainRayProvider(
        [
            MultiScaleLayerConfig(
                fine_spec, tier=TerrainTier.TIER_1_NEAR_FIELD, uncertainty_spec=bad_unc_spec
            )
        ],
        snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        trusted_root=tmp_path,
        temporary_parent=tmp_path,
    )
    with pytest.raises(RealTerrainIntegrityError, match="affine transform"):
        bad_provider.open()

    # At blend boundary (w == 0) and interior blend (0 < w < 1), missing coarse unc => None
    fine_unc_spec = RealRasterSourceSpec(
        "fine-unc",
        fine_unc_tif,
        sha256_file(fine_unc_tif),
        product_identifier="PGDA-78-5M",
        band_role=BandRole.UNCERTAINTY,
    )
    coarse_spec = RealRasterSourceSpec(
        "coarse2", coarse_tif, sha256_file(coarse_tif), product_identifier="PGDA-90-40M"
    )
    layers = [
        MultiScaleLayerConfig(
            fine_spec,
            tier=TerrainTier.TIER_1_NEAR_FIELD,
            max_distance_m=300.0,
            uncertainty_spec=fine_unc_spec,
        ),
        MultiScaleLayerConfig(coarse_spec, tier=TerrainTier.TIER_2_MID_FIELD, max_distance_m=800.0),
    ]
    policy = MultiScaleSeamPolicy(
        seam_blend_mode=SeamBlendMode.CONDITIONAL_COSINE_ANNULUS,
        blend_annulus_width_m=100.0,
        max_blend_step_m=5.0,
    )
    obs = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0)
    with MultiScaleTerrainRayProvider(
        layers,
        policy=policy,
        snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        trusted_root=tmp_path,
        temporary_parent=tmp_path,
    ) as prov:
        support = prov.samples_for_ray(obs, 0.0, 400.0, 50.0)
        by_dist = {s.distance_m: s for s in support.samples}
        assert by_dist[200.0].elevation_uncertainty_m == pytest.approx(1.5)
        assert by_dist[250.0].elevation_uncertainty_m is None  # 0 < w < 1, coarse missing
        assert by_dist[300.0].elevation_uncertainty_m is None  # w == 0, coarse missing

    # calculate_many emits per-request provenance deltas rather than one shared cumulative receipt
    req_tier1_only = HorizonRequest(
        observer=obs,
        observer_height_m=2.0,
        azimuths_deg=(0.0,),
        maximum_distance_m=200.0,
        sampling_interval_m=100.0,
    )
    req_multi = HorizonRequest(
        observer=obs,
        observer_height_m=2.0,
        azimuths_deg=(0.0,),
        maximum_distance_m=500.0,
        sampling_interval_m=100.0,
    )
    batch = MultiScaleHorizonApplicationService(
        policy=policy,
        snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        trusted_root=tmp_path,
        temporary_parent=tmp_path,
    ).calculate_many((req_tier1_only, req_multi), layers)
    assert len(batch) == 2
    assert batch[0].provenance.ordered_sources[0].used_in_profile is True
    assert batch[0].provenance.ordered_sources[1].used_in_profile is False
    assert batch[0].provenance.multiscale_transitions == 0
    assert batch[1].provenance.ordered_sources[0].used_in_profile is True
    assert batch[1].provenance.ordered_sources[1].used_in_profile is True
    assert batch[1].provenance.multiscale_transitions >= 1


def test_synthetic_manifest_none_sha_id_conflict_excluded_dir_and_companion_tier(
    tmp_path: Path,
) -> None:
    """Verify follow-up CodeRabbit fixes for manifest SHA/IDs, source dirs, and companion tiers."""
    from simulator.data_validation import AccessControlTier, TerrainDatasetManifest

    dem_tif = _write_polar_tif(tmp_path / "dem.tif", np.full((16, 16), -900.0, dtype="float32"))

    def _make_manifest(
        product_id: str,
        *,
        sha256: str | None,
        tier: RedistributionTier,
        access: AccessControlTier,
        synthetic: bool = False,
    ) -> TerrainDatasetManifest:
        return TerrainDatasetManifest(
            schema_version=2,
            dataset_id=f"ds-{product_id.lower()}",
            name=f"Manifest {product_id}",
            version="2026.1",
            provider="NASA",
            product_identifier=product_id,
            description="Regression test manifest.",
            category=DatasetCategory.ELEVATION,
            spatial=SpatialMetadata(
                crs=canonical_south_pole_crs().to_wkt(),
                coordinate_reference_frame="MOON_ME",
                horizontal_datum="MOON_ME",
                vertical_datum="MOON_ME_SPHERE_R1737400M_PROVISIONAL",
                coordinate_units="m",
                bounds=(-800.0, -800.0, 800.0, 800.0),
                pixel_registration=PixelRegistration.AREA,
                resolution=(100.0, 100.0),
                width=16,
                height=16,
                provisional_flags=("CRS_PROVISIONAL",),
            ),
            file=FileInformation(
                storage_reference=dem_tif.name,
                file_format="GeoTIFF",
                size_bytes=dem_tif.stat().st_size,
                sha256=sha256,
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
                attribution_requirements="NASA",
                source_citation="Test citation",
                source_archive="PGDA",
                mission_instrument="LRO/LOLA",
            ),
            governance=Governance(
                usage_status=UsageStatus.APPROVED,
                redistribution_status=(
                    RedistributionStatus.APPROVED
                    if tier is RedistributionTier.PUBLIC_ALLOWED
                    else RedistributionStatus.PRIVATE_ONLY
                ),
                acquisition_status=AcquisitionStatus.AVAILABLE_LOCALLY,
                verification_status=VerificationStatus.STRUCTURALLY_VALIDATED,
                origin_class=OriginClass.NASA_SOLE,
                redistribution_tier=tier,
                access_control_tier=access,
            ),
            synthetic=synthetic,
        )

    # 1. Synthetic manifest with file.sha256=None opens cleanly when expected_sha256=None.
    synth_manifest = _make_manifest(
        "SYNTHETIC_TEST",
        sha256=None,
        tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        access=AccessControlTier.RESTRICTED,
        synthetic=True,
    )
    synth_spec = RealRasterSourceSpec(
        "synth-no-sha",
        dem_tif,
        expected_sha256=None,
        manifest=synth_manifest,
        product_identifier="SYNTHETIC_TEST",
        allow_synthetic_unspecified=True,
    )
    with VerifiedRealRasterSession(
        synth_spec,
        mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        trusted_root=tmp_path,
        temporary_parent=tmp_path,
    ) as session:
        assert session.dataset_checksum_sha256 == sha256_file(dem_tif)

    # 2. Caller product_identifier conflicting with manifest.product_identifier is rejected.
    psr_manifest = _make_manifest(
        "PGDA-69-PSR",
        sha256=sha256_file(dem_tif),
        tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        access=AccessControlTier.OPEN_ARCHIVE_PRIVATE_USE,
    )
    store = VerifiedRealRasterStore(tmp_path / "store")
    with pytest.raises(RealTerrainIntegrityError, match="conflicts with manifest"):
        store.admit_raster(
            dem_tif,
            "conflict-admit",
            expected_sha256=sha256_file(dem_tif),
            manifest=psr_manifest,
            product_identifier="PGDA-78-5M",
        )
    with pytest.raises(RealTerrainIntegrityError, match="conflicts with manifest"):
        RealRasterSourceSpec(
            "conflict-spec",
            dem_tif,
            sha256_file(dem_tif),
            manifest=psr_manifest,
            product_identifier="PGDA-78-5M",
        )

    # 3. Excluded parent directory components (e.g. Clones/surf.tif) are rejected before copy.
    clones_dir = tmp_path / "Clones"
    clones_dir.mkdir(parents=True, exist_ok=True)
    innocent_name = _write_polar_tif(
        clones_dir / "surf.tif", np.full((16, 16), -900.0, dtype="float32")
    )
    with pytest.raises(RealTerrainIntegrityError, match="Raster directory"):
        store.admit_raster(innocent_name, "clones-subdir", product_identifier="PGDA-78-5M")
    assert not (tmp_path / "store" / "clones-subdir").exists()

    # 4. Private companion (e.g. PGDA-78-5M uncertainty) blocks PUBLIC_ALLOWED on public primary.
    pub_dem = _write_polar_tif(
        tmp_path / "lola_pub.tif", np.full((16, 16), -900.0, dtype="float32")
    )
    priv_unc = _write_polar_tif(
        tmp_path / "pgda_toterr.tif", np.full((16, 16), 2.5, dtype="float32")
    )
    pub_unc = _write_polar_tif(tmp_path / "lola_err.tif", np.full((16, 16), 3.0, dtype="float32"))
    pub_spec = RealRasterSourceSpec(
        "lola-pub",
        pub_dem,
        sha256_file(pub_dem),
        product_identifier="LOLA-4-GDR-PURE",
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
    )
    priv_unc_spec = RealRasterSourceSpec(
        "pgda-unc",
        priv_unc,
        sha256_file(priv_unc),
        product_identifier="PGDA-78-5M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        band_role=BandRole.UNCERTAINTY,
    )
    pub_unc_spec = RealRasterSourceSpec(
        "lola-unc",
        pub_unc,
        sha256_file(pub_unc),
        product_identifier="LOLA-4-GDR-PURE",
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        band_role=BandRole.UNCERTAINTY,
    )
    req = HorizonRequest(
        observer=LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-900.0),
        observer_height_m=2.0,
        azimuths_deg=(0.0,),
        maximum_distance_m=300.0,
        sampling_interval_m=100.0,
    )
    svc = MultiScaleHorizonApplicationService(
        snapshot_mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY,
        trusted_root=tmp_path,
        temporary_parent=tmp_path,
    )
    mixed_res = svc.calculate(
        req,
        [
            MultiScaleLayerConfig(
                pub_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=400.0,
                uncertainty_spec=priv_unc_spec,
            )
        ],
    )
    assert mixed_res.provenance.redistribution_tier is RedistributionTier.PRIVATE_RESEARCH_ONLY
    assert mixed_res.provenance.public_export_allowed is False
    assert mixed_res.provenance.ordered_sources[0].to_dict()["companion_redistribution_tiers"] == [
        "PRIVATE_RESEARCH_ONLY"
    ]

    all_pub_res = svc.calculate(
        req,
        [
            MultiScaleLayerConfig(
                pub_spec,
                tier=TerrainTier.TIER_1_NEAR_FIELD,
                max_distance_m=400.0,
                uncertainty_spec=pub_unc_spec,
            )
        ],
    )
    assert all_pub_res.provenance.redistribution_tier is RedistributionTier.PUBLIC_ALLOWED
    assert all_pub_res.provenance.public_export_allowed is True
