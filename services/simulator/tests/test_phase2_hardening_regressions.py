"""Offline regression tests covering consolidated Phase 2 hardening.

Verifies governance, geodesy, raster validation, and repository policy bounds.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from simulator.acquisition.client import (
    MAX_ARCHIVE_COMPRESSION_RATIO,
    MAX_ARCHIVE_MEMBERS,
    AcquisitionRequest,
    ChecksumVerificationMode,
    ControlledNasaDownloader,
    HttpStreamResponse,
    UrllibHttpTransport,
    inspect_and_validate_payload,
    parse_naif_aa_checksums_md5,
)
from simulator.acquisition.guards import (
    MAX_REDIRECT_HOPS,
    AcquisitionGovernanceError,
    ensure_safe_contained_target,
    validate_acquisition_url,
    validate_http_response_preflight,
    validate_redirect_chain,
    validate_redirect_transition,
)
from simulator.acquisition.staging import (
    NASA_STAGING_ASSET_SPECS,
    NASA_STAGING_GROUPS,
    AutomatedNasaStagingService,
    AutomationMode,
    GovernanceApprovalState,
    ProductAcquisitionApproval,
    StagingGroupSpec,
    StagingValidationError,
    StagingValidator,
    Step7DecisionRecord,
)
from simulator.acquisition.staging import (
    main as staging_cli_main,
)
from simulator.data_validation.compatibility import (
    MultiscaleOverlapStatus,
    validate_multiscale_overlap,
)
from simulator.data_validation.inspector import RasterInspectionError, inspect_raster
from simulator.data_validation.manifests import (
    AccessControlTier,
    AcquisitionStatus,
    DatasetCategory,
    FileInformation,
    Governance,
    OriginClass,
    Provenance,
    RedistributionStatus,
    RedistributionTier,
    ScientificMetadata,
    SpatialMetadata,
    TerrainDatasetManifest,
    UsageStatus,
    VerificationStatus,
    validate_manifest,
)
from simulator.data_validation.models import BandRole, PixelRegistration, RasterExpectations
from simulator.data_validation.normalization import normalize_raster_to_cog
from simulator.data_validation.validators import validate_raster
from simulator.geodesy import (
    GeodesyError,
    canonical_south_pole_crs,
    parse_lunar_polar_stereographic_crs,
    verify_declared_raster_bounds_against_projection,
)
from simulator.terrain_adapter.real_provider import (
    BoundaryEdgePolicy,
    RealRasterTerrainProvider,
    SamplingMode,
)
from simulator.terrain_adapter.real_store import (
    RealRasterSourceSpec,
    RealTerrainIntegrityError,
    VerifiedRealRasterSession,
    validate_product_governance,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SIMULATOR_ROOT = Path(__file__).resolve().parents[1]


def _write_tif(
    path: Path,
    values: np.ndarray,
    *,
    origin_x: float = -400.0,
    origin_y: float = 400.0,
    pixel_size_m: float = 50.0,
    nodata: float | int | None = -9999.0,
    dtype: str = "float32",
    area_or_point: str | None = "Area",
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=int(values.shape[1]),
        height=int(values.shape[0]),
        count=1,
        dtype=dtype,
        crs=canonical_south_pole_crs(),
        transform=from_origin(origin_x, origin_y, pixel_size_m, pixel_size_m),
        nodata=nodata,
    ) as dst:
        if area_or_point is not None:
            dst.update_tags(AREA_OR_POINT=area_or_point)
        dst.write(values.astype(dtype), 1)
    return path


class _DictTransport:
    def __init__(self, seq_by_url: dict[str, list[HttpStreamResponse]]) -> None:
        self._seq = {k: list(v) for k, v in seq_by_url.items()}
        self.calls: list[tuple[str, int]] = []

    def stream_get(self, url: str, *, range_start: int = 0) -> HttpStreamResponse:
        self.calls.append((url, range_start))
        queue = self._seq.get(url)
        if not queue:
            raise AssertionError(f"Unexpected or exhausted URL request: {url}")
        return queue.pop(0)


def _resp(
    data: bytes,
    url: str,
    *,
    status_code: int = 200,
    content_type: str = "application/octet-stream",
    etag: str | None = '"e1"',
    last_modified: str | None = "Mon, 05 Jun 2020 18:39:35 GMT",
    content_range: str | None = None,
    redirect_chain: tuple[str, ...] = (),
) -> HttpStreamResponse:
    return HttpStreamResponse(
        status_code=status_code,
        final_url=url,
        redirect_chain=redirect_chain,
        content_type=content_type,
        content_length=len(data),
        chunks=iter((data,)),
        etag=etag,
        last_modified=last_modified,
        content_range=content_range,
    )


def test_cli_entrypoint_no_runtime_warning_and_urllib_wiring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SIMULATOR_ROOT / "src")
    for argv in (["--help"], ["list"]):
        proc = subprocess.run(
            [sys.executable, "-W", "default", "-m", "simulator.acquisition.staging", *argv],
            cwd=str(SIMULATOR_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert "RuntimeWarning" not in proc.stderr

    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    # Missing decision file fails closed via CLI acquire
    assert (
        staging_cli_main(
            [
                "--data-root",
                str(tmp_path),
                "acquire",
                "--groups",
                "baseline-control",
                "--approve-product",
                "NAC_DTM",
                "--approve-product",
                "PGDA-69-PSR",
                "--owner-signoff",
                "Owner-Test",
                "--enable-network-execution",
            ]
        )
        == 2
    )
    assert "Step-7 decision_records" in capsys.readouterr().err

    # CLI acquire with decision-file + monkeypatched urlopen exercises UrllibHttpTransport wiring

    lbl = NASA_STAGING_GROUPS["baseline-control"].assets[0]
    tif = NASA_STAGING_GROUPS["baseline-control"].assets[1]
    lpsr = NASA_STAGING_GROUPS["baseline-control"].assets[2]

    small_lbl = (
        "PDS_VERSION_ID = PDS3\nOBJECT = IMAGE\n  LINES = 8\n  LINE_SAMPLES = 8\n"
        "END_OBJECT = IMAGE\nOBJECT = IMAGE_MAP_PROJECTION\n"
        '  MAP_PROJECTION_TYPE = "POLAR STEREOGRAPHIC"\n'
        '  COORDINATE_SYSTEM_NAME = "MEAN_EARTH"\n'
        "  A_AXIS_RADIUS = 1737.4 <km>\n  B_AXIS_RADIUS = 1737.4 <km>\n"
        "  C_AXIS_RADIUS = 1737.4 <km>\n  CENTER_LATITUDE = -90.0\n  CENTER_LONGITUDE = 0.0\n"
        "  MAP_SCALE = 0.002 <km/pixel>\n  LINE_FIRST_PIXEL = 1\n  SAMPLE_FIRST_PIXEL = 1\n"
        "  LINE_PROJECTION_OFFSET = 3.5\n  SAMPLE_PROJECTION_OFFSET = 3.5\n"
        '  POSITIVE_LONGITUDE_DIRECTION = EAST\n  PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"\n'
        "END_OBJECT = IMAGE_MAP_PROJECTION\nEND\n"
    ).encode("ascii")
    small_tif_path = _write_tif(
        tmp_path / "src_nac.tif",
        np.full((8, 8), -800.0, dtype=np.float32),
        origin_x=-8.0,
        origin_y=8.0,
        pixel_size_m=2.0,
    )
    small_tif = small_tif_path.read_bytes()
    small_lpsr_path = _write_tif(
        tmp_path / "src_lpsr.tif",
        np.ones((8, 8), dtype=np.int16),
        origin_x=-240.0,
        origin_y=240.0,
        pixel_size_m=60.0,
        nodata=-32768,
        dtype="int16",
    )
    small_lpsr = small_lpsr_path.read_bytes()

    patched_group = StagingGroupSpec(
        group_id="baseline-control",
        title="Baseline Control Mock",
        staging_bucket=NASA_STAGING_GROUPS["baseline-control"].staging_bucket,
        primary_label_pair=NASA_STAGING_GROUPS["baseline-control"].primary_label_pair,
        assets=(
            replace(
                lbl,
                expected_bytes=len(small_lbl),
                expected_sha256=hashlib.sha256(small_lbl).hexdigest(),
            ),
            replace(
                tif,
                expected_bytes=len(small_tif),
                expected_sha256=hashlib.sha256(small_tif).hexdigest(),
                expected_dimensions=(8, 8),
            ),
            replace(
                lpsr,
                expected_bytes=len(small_lpsr),
                expected_sha256=hashlib.sha256(small_lpsr).hexdigest(),
                expected_dimensions=(8, 8),
            ),
        ),
    )
    payload_by_url = {
        lbl.source_url: small_lbl,
        tif.source_url: small_tif,
        lpsr.source_url: small_lpsr,
    }
    seen_zenodo_flags: list[bool] = []
    raw_urllib_cls = UrllibHttpTransport

    class _FakeResp:
        def __init__(self, url: str, body: bytes) -> None:
            self._url = url
            self._buf = io.BytesIO(body)
            self.status = 200
            self.headers = {
                "Content-Type": "application/octet-stream",
                "Content-Length": str(len(body)),
                "ETag": '"mock-urllib"',
            }

        def geturl(self) -> str:
            return self._url

        def read(self, n: int = -1) -> bytes:
            return self._buf.read(n)

        def close(self) -> None:
            self._buf.close()

    class _FakeOpener:
        def open(self, req: urllib.request.Request, timeout: float = 30.0) -> _FakeResp:
            del timeout
            return _FakeResp(req.full_url, payload_by_url[req.full_url])

    class _CapturingTransport(raw_urllib_cls):
        def __init__(self, *, allow_conditional_zenodo: bool = False, **kwargs: object) -> None:
            seen_zenodo_flags.append(allow_conditional_zenodo)
            super().__init__(allow_conditional_zenodo=allow_conditional_zenodo, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(urllib.request, "build_opener", lambda *handlers: _FakeOpener())
    monkeypatch.setattr("simulator.acquisition.staging.UrllibHttpTransport", _CapturingTransport)
    monkeypatch.setattr(
        "simulator.acquisition.staging.NASA_STAGING_GROUPS",
        {"baseline-control": patched_group},
    )

    def _fake_init(
        self,
        *,
        data_root=None,
        raw_root=None,
        kernels_root=None,
        transport=None,
        chunk_bytes=4 * 1024 * 1024,
        groups_registry=None,
    ):
        self._data_root = (data_root or tmp_path).resolve()
        self._raw_root = raw_root
        self._kernels_root = kernels_root
        self._transport = transport
        self._chunk_bytes = chunk_bytes
        self._groups = groups_registry or {"baseline-control": patched_group}

    monkeypatch.setattr(AutomatedNasaStagingService, "__init__", _fake_init)

    decision_file = tmp_path / "decisions.json"
    decision_file.write_text(
        json.dumps(
            [
                {
                    "decision_id": "G2-DEC-CLI-01",
                    "product_identifier": "NAC_DTM",
                    "asset_ids": [lbl.asset_id, tif.asset_id],
                    "approved_source_urls": [lbl.source_url, tif.source_url],
                    "permitted_acquisition_method": "AUTOMATED_DIRECT_HTTPS",
                    "approved_storage_scope": "data/raw",
                    "permitted_processing_purpose": "CLI regression check",
                    "redistribution_restriction": "PUBLIC_ALLOWED",
                    "approver_identity": "Owner",
                    "approval_date_utc": "2026-11-11T00:00:00Z",
                    "expiry_or_review_condition": "No expiry",
                },
                {
                    "decision_id": "G2-DEC-CLI-02",
                    "product_identifier": "PGDA-69-PSR",
                    "asset_ids": [lpsr.asset_id],
                    "approved_source_urls": [lpsr.source_url],
                    "permitted_acquisition_method": "AUTOMATED_DIRECT_HTTPS",
                    "approved_storage_scope": "data/raw",
                    "permitted_processing_purpose": "CLI regression check",
                    "redistribution_restriction": "PRIVATE_RESEARCH_ONLY",
                    "approver_identity": "Owner",
                    "approval_date_utc": "2026-11-11T00:00:00Z",
                    "expiry_or_review_condition": "No expiry",
                },
            ]
        ),
        encoding="utf-8",
    )
    receipt_out = tmp_path / "data" / "manifests" / "cli_receipt.json"
    gigabyte = 1024**3
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=gigabyte))
    rc = staging_cli_main(
        [
            "--data-root",
            str(tmp_path / "data"),
            "acquire",
            "--groups",
            "baseline-control",
            "--decision-file",
            str(decision_file),
            "--enable-network-execution",
            "--receipt",
            str(receipt_out),
        ]
    )
    assert rc == 0
    assert seen_zenodo_flags == [False]
    assert receipt_out.is_file()


def test_g0_observed_and_upstream_md5_bridge_dual_fetch_modes(tmp_path: Path) -> None:
    psr_path = _write_tif(
        tmp_path / "lpsr.tif", np.ones((8, 8), dtype=np.int16), nodata=-32768, dtype="int16"
    )
    psr_bytes = psr_path.read_bytes()
    psr_sha = hashlib.sha256(psr_bytes).hexdigest()
    psr_url = "https://pgda.gsfc.nasa.gov/data/MoonIllumination/LPSR_85S_060M_201608.TIF"

    dl_psr = ControlledNasaDownloader(
        _DictTransport({psr_url: [_resp(psr_bytes, psr_url), _resp(psr_bytes, psr_url)]}),
        network_execution_enabled=True,
    )
    psr_req = AcquisitionRequest(
        dataset_id="control-pgda69-lpsr",
        product_identifier="PGDA-69-PSR",
        source_url=psr_url,
        expected_sha256=psr_sha,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=tmp_path / "out_lpsr.tif",
        checksum_mode=ChecksumVerificationMode.G0_OBSERVED_DUAL_FETCH,
        expected_bytes=len(psr_bytes),
        expected_format="GEOTIFF",
    )
    receipt = dl_psr.download_with_dual_fetch_stability(psr_req)
    assert receipt.checksum_mode is ChecksumVerificationMode.G0_OBSERVED_DUAL_FETCH
    assert receipt.dual_fetch_verified is True

    # Drift from G0 baseline SHA-256 fails closed
    bad_psr = ControlledNasaDownloader(
        _DictTransport({psr_url: [_resp(psr_bytes, psr_url), _resp(psr_bytes, psr_url)]}),
        network_execution_enabled=True,
    )
    with pytest.raises(AcquisitionGovernanceError, match="SHA-256 verification failed"):
        bad_psr.download_with_dual_fetch_stability(
            replace(psr_req, destination_path=tmp_path / "bad_lpsr.tif", expected_sha256="f" * 64)
        )

    # UPSTREAM_MD5_BRIDGE_DUAL_FETCH (de421.bsp via NAIF aa_checksums.txt)
    spk_bytes = b"DAF/SPK synthetic kernel payload bytes"
    spk_md5 = hashlib.md5(spk_bytes).hexdigest()
    aa_text = f"{spk_md5}  de421.bsp\n0123456789abcdef0123456789abcdef  other.bsp\n".encode("ascii")
    assert parse_naif_aa_checksums_md5(aa_text.decode("ascii"), "de421.bsp") == spk_md5
    with pytest.raises(AcquisitionGovernanceError, match="missing"):
        parse_naif_aa_checksums_md5(aa_text.decode("ascii"), "missing.bsp")

    spk_url = "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de421.bsp"
    bridge_url = "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/aa_checksums.txt"
    dl_spk = ControlledNasaDownloader(
        _DictTransport(
            {
                bridge_url: [_resp(aa_text, bridge_url, content_type="text/plain")],
                spk_url: [_resp(spk_bytes, spk_url), _resp(spk_bytes, spk_url)],
            }
        ),
        network_execution_enabled=True,
    )
    spk_req = AcquisitionRequest(
        dataset_id="spice-spk-de421",
        product_identifier="SPICE-DE421",
        source_url=spk_url,
        expected_sha256=None,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        approved_for_private_acquisition=True,
        destination_path=tmp_path / "de421.bsp",
        expect_binary_raster=False,
        checksum_mode=ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH,
        expected_bytes=len(spk_bytes),
        expected_format="SPICE_BINARY",
        md5_bridge_url=bridge_url,
        md5_bridge_filename="de421.bsp",
    )
    spk_receipt = dl_spk.download_with_dual_fetch_stability(spk_req)
    assert spk_receipt.checksum_mode is ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH
    assert spk_receipt.upstream_md5_hex == spk_md5
    assert spk_receipt.dual_fetch_verified is True

    # MD5 bridge mismatch fails closed
    bad_aa = f"{'0' * 32}  de421.bsp\n".encode("ascii")
    dl_bad_md5 = ControlledNasaDownloader(
        _DictTransport(
            {
                bridge_url: [_resp(bad_aa, bridge_url, content_type="text/plain")],
                spk_url: [_resp(spk_bytes, spk_url), _resp(spk_bytes, spk_url)],
            }
        ),
        network_execution_enabled=True,
    )
    with pytest.raises(AcquisitionGovernanceError, match="MD5 bridge verification failed"):
        dl_bad_md5.download_with_dual_fetch_stability(
            replace(spk_req, destination_path=tmp_path / "de421_bad.bsp")
        )


def test_archive_url_redirect_http_and_containment_hardening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. ZIP member count limit, compression ratio bomb, and UNIX symlink member
    many_zip = tmp_path / "many.zip"
    with zipfile.ZipFile(many_zip, "w") as zf:
        for i in range(MAX_ARCHIVE_MEMBERS + 1):
            zf.writestr(f"m_{i}.txt", b"x")
    with pytest.raises(AcquisitionGovernanceError, match="exceeds limit"):
        inspect_and_validate_payload(many_zip, expected_format="ZIP", staging_root=tmp_path)

    ratio_zip = tmp_path / "ratio.zip"
    with zipfile.ZipFile(ratio_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 512 KiB of NULs compresses > 100x while staying under max_expanded_bytes=2 MiB
        zf.writestr("zeros.bin", b"\x00" * int(512 * 1024))
    assert MAX_ARCHIVE_COMPRESSION_RATIO == 100.0
    with pytest.raises(AcquisitionGovernanceError, match="Excessive ZIP compression ratio"):
        inspect_and_validate_payload(
            ratio_zip,
            expected_format="ZIP",
            max_expanded_bytes=2 * 1024 * 1024,
            staging_root=tmp_path,
        )

    sym_zip = tmp_path / "sym.zip"
    with zipfile.ZipFile(sym_zip, "w") as zf:
        zi = zipfile.ZipInfo("link_member")
        zi.create_system = 3
        zi.external_attr = (0o120777) << 16
        zf.writestr(zi, b"/etc/passwd")
    with pytest.raises(AcquisitionGovernanceError, match="Symlink/special ZIP archive member"):
        inspect_and_validate_payload(sym_zip, expected_format="ZIP", staging_root=tmp_path)

    # 2. TAR hardlink (LNKTYPE) and gzip bomb
    hard_tgz = tmp_path / "hard.tgz"
    with tarfile.open(hard_tgz, "w:gz") as tf:
        ti = tarfile.TarInfo("hard")
        ti.type = tarfile.LNKTYPE
        ti.linkname = "other"
        tf.addfile(ti)
    with pytest.raises(AcquisitionGovernanceError, match="non-regular/link"):
        inspect_and_validate_payload(hard_tgz, expected_format="TGZ", staging_root=tmp_path)

    bomb_tgz = tmp_path / "bomb.tgz"
    with tarfile.open(bomb_tgz, "w:gz") as tf:
        ti = tarfile.TarInfo("big.bin")
        payload = b"A" * (64 * 1024)
        ti.size = len(payload)
        tf.addfile(ti, io.BytesIO(payload))
    with pytest.raises(AcquisitionGovernanceError, match="TGZ member 'big.bin' size"):
        inspect_and_validate_payload(
            bomb_tgz, expected_format="TGZ", max_expanded_bytes=32 * 1024, staging_root=tmp_path
        )

    # 3. Empty '@' userinfo bypass, disallowed cross-host redirect, allowed LROC redirect, hop limit
    with pytest.raises(AcquisitionGovernanceError, match="Userinfo"):
        validate_acquisition_url("https://@pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/a.tif")
    with pytest.raises(AcquisitionGovernanceError, match="cross-host redirect"):
        validate_redirect_transition(
            "https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/a.tif",
            "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls",
        )
    ok_hop = validate_redirect_transition(
        "https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/a.tif",
        "https://pds.mcp.nasa.gov/data/LRO-L-LROC-5-RDR-V1.0/a.tif",
    )
    assert ok_hop.startswith("https://pds.mcp.nasa.gov/")
    too_many = [
        f"https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/v{i}.tif"
        for i in range(MAX_REDIRECT_HOPS + 2)
    ]
    with pytest.raises(AcquisitionGovernanceError, match="exceeded maximum"):
        validate_redirect_chain(too_many)

    # 4. HTTP 206 missing Content-Range, HTTP 200 fallback, 416 unlink,
    #    Last-Modified drift, and overwrite=False guards
    with pytest.raises(AcquisitionGovernanceError, match="missing required Content-Range"):
        validate_http_response_preflight(
            206, "image/tiff", 10, expected_range_start=5, content_range=None
        )

    url = "https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_surf.tif"
    tif_path = _write_tif(tmp_path / "src_http.tif", np.full((8, 8), -500.0, dtype=np.float32))
    raw = tif_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    dest = tmp_path / "dest.tif"
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(raw[:128])
    dl_200 = ControlledNasaDownloader(
        _DictTransport({url: [_resp(raw, url, status_code=200)]}),
        network_execution_enabled=True,
    )
    rec_200 = dl_200.download(
        AcquisitionRequest(
            dataset_id="r200",
            product_identifier="PGDA-78-5M",
            source_url=url,
            expected_sha256=sha,
            origin_class=OriginClass.NASA_SOLE,
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            approved_for_private_acquisition=True,
            destination_path=dest,
        )
    )
    assert rec_200.resumed_from_bytes == 0 and rec_200.sha256_hex == sha

    # overwrite_existing=False rejects existing file
    with pytest.raises(
        AcquisitionGovernanceError, match="Refusing to overwrite existing destination"
    ):
        dl_200.download(
            AcquisitionRequest(
                dataset_id="r-no-overwrite",
                product_identifier="PGDA-78-5M",
                source_url=url,
                expected_sha256=sha,
                origin_class=OriginClass.NASA_SOLE,
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                approved_for_private_acquisition=True,
                destination_path=dest,
                overwrite_existing=False,
            )
        )

    # 416 unlinks stale .part
    dest_416 = tmp_path / "dest416.tif"
    part_416 = dest_416.with_name(dest_416.name + ".part")
    part_416.write_bytes(b"corrupt")

    class _416Transport:
        def stream_get(self, u: str, *, range_start: int = 0) -> HttpStreamResponse:
            del u, range_start
            raise AcquisitionGovernanceError(
                "HTTP error 416 from NASA/conditional endpoint: Range Not Satisfiable"
            )

    with pytest.raises(AcquisitionGovernanceError, match="416"):
        ControlledNasaDownloader(_416Transport(), network_execution_enabled=True).download(
            AcquisitionRequest(
                dataset_id="r416",
                product_identifier="PGDA-78-5M",
                source_url=url,
                expected_sha256=sha,
                origin_class=OriginClass.NASA_SOLE,
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                approved_for_private_acquisition=True,
                destination_path=dest_416,
            )
        )
    assert not part_416.exists()

    # Last-Modified drift during dual-fetch rejected
    dl_lm = ControlledNasaDownloader(
        _DictTransport(
            {
                url: [
                    _resp(raw, url, etag=None, last_modified="Mon, 05 Jun 2020 18:39:35 GMT"),
                    _resp(raw, url, etag=None, last_modified="Tue, 06 Jun 2020 18:39:35 GMT"),
                ]
            }
        ),
        network_execution_enabled=True,
    )
    with pytest.raises(AcquisitionGovernanceError, match="Last-Modified mismatch"):
        dl_lm.download_with_dual_fetch_stability(
            AcquisitionRequest(
                dataset_id="r-lm",
                product_identifier="PGDA-78-5M",
                source_url=url,
                expected_sha256=None,
                origin_class=OriginClass.NASA_SOLE,
                redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
                approved_for_private_acquisition=True,
                destination_path=tmp_path / "dest_lm.tif",
                checksum_mode=ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH,
            )
        )

    # 5. ensure_safe_contained_target rejects intermediate parent symlink
    safe_root = (tmp_path / "contain_root").resolve()
    (safe_root / "lola" / "site01").mkdir(parents=True, exist_ok=True)
    real_lstat = Path.lstat

    def _fake_lstat(self_p: Path, *, follow_symlinks: bool = False):  # type: ignore[override]
        res = real_lstat(self_p)
        if self_p.name == "site01":
            return os.stat_result((stat.S_IFLNK | 0o777, *res[1:]))
        return res

    monkeypatch.setattr(Path, "lstat", _fake_lstat)
    with pytest.raises(AcquisitionGovernanceError, match="(?i)symlink"):
        ensure_safe_contained_target(safe_root, "lola/site01/file.tif")


def test_step7_decisions_catalog_fail_closed_and_receipt_tamper_guards(tmp_path: Path) -> None:
    asset = NASA_STAGING_ASSET_SPECS[0]
    base_dec = Step7DecisionRecord(
        decision_id="G2-DEC-STEP7-01",
        product_identifier=asset.product_identifier,
        asset_ids=frozenset({asset.asset_id}),
        approved_source_urls=frozenset({asset.source_url}),
        permitted_acquisition_method=asset.automation_mode,
        approved_storage_scope=f"data/{asset.staging_bucket.value}",
        permitted_processing_purpose="Testing",
        redistribution_restriction=asset.redistribution_tier,
        approver_identity="Owner",
        approval_date_utc="2026-11-11T00:00:00Z",
        expiry_or_review_condition="No expiry",
    )
    assert base_dec.validate_for_asset(asset)[0] is True

    # Decision negative boundaries
    assert replace(base_dec, product_identifier="OTHER").validate_for_asset(asset)[0] is False
    assert replace(base_dec, asset_ids=frozenset({"other"})).validate_for_asset(asset)[0] is False
    assert (
        replace(
            base_dec, approved_source_urls=frozenset({"https://pgda.gsfc.nasa.gov/x"})
        ).validate_for_asset(asset)[0]
        is False
    )
    assert (
        replace(
            base_dec, permitted_acquisition_method=AutomationMode.MANUAL_PARAMETERIZATION_REQUIRED
        ).validate_for_asset(asset)[0]
        is False
    )
    assert (
        replace(base_dec, approved_storage_scope="data/kernels").validate_for_asset(asset)[0]
        is False
    )
    assert (
        replace(base_dec, redistribution_restriction=RedistributionTier.BLOCKED).validate_for_asset(
            asset
        )[0]
        is False
    )
    assert (
        replace(base_dec, expiry_or_review_condition="Expires 2020-01-01").validate_for_asset(
            asset
        )[0]
        is False
    )

    # PGDA-78-ROI-ANCILLARY stays blocked unless allow_conditional_pgda_roi=True
    # and explicitly approved
    roi_spec = next(a for a in NASA_STAGING_ASSET_SPECS if a.asset_id == "stage1-site01-rois")
    assert (
        roi_spec.governance_state
        is GovernanceApprovalState.CONDITIONAL_BLOCKED_PENDING_OWNER_REVIEW
    )
    roi_dec = Step7DecisionRecord(
        decision_id="G2-DEC-ROI",
        product_identifier="PGDA-78-ROI-ANCILLARY",
        asset_ids=frozenset({roi_spec.asset_id}),
        approved_source_urls=frozenset({roi_spec.source_url}),
        permitted_acquisition_method=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        approved_storage_scope="data/raw",
        permitted_processing_purpose="Testing ROI block",
        redistribution_restriction=RedistributionTier.CONDITIONAL,
        approver_identity="Owner",
        approval_date_utc="2026-11-11T00:00:00Z",
        expiry_or_review_condition="No expiry",
    )
    blocked_approval = ProductAcquisitionApproval(
        decision_records=(roi_dec,),
        network_execution_enabled=True,
        allow_conditional_pgda_roi=False,
    )
    ok_roi, reason_roi = blocked_approval.is_asset_approved(roi_spec)
    assert (
        ok_roi is False and "allow" not in reason_roi.lower() or "conditional" in reason_roi.lower()
    )
    assert not ok_roi

    # Catalog & RealRasterSourceSpec fail-closed checks
    dummy_tif = _write_tif(tmp_path / "ok.tif", np.full((8, 8), -400.0, dtype=np.float32))
    for bad_prod in (
        "PGDA-78-5M-CLONES",
        "Site01_Clones",
        "UNKNOWN_MYSTERY_PRODUCT",
        "UNSPECIFIED_NASA_PRODUCT",
    ):
        with pytest.raises(RealTerrainIntegrityError):
            validate_product_governance(
                bad_prod, OriginClass.NASA_SOLE, RedistributionTier.PRIVATE_RESEARCH_ONLY
            )
        with pytest.raises(RealTerrainIntegrityError):
            RealRasterSourceSpec(
                "bad-id",
                dummy_tif,
                product_identifier=bad_prod,
            )

    # validate_manifest fails on non-synthetic unknown product
    bad_manifest = TerrainDatasetManifest(
        schema_version=2,
        dataset_id="unk-man",
        name="Unknown Manifest",
        version="2026.1",
        provider="Unknown",
        product_identifier="NONEXISTENT_PRODUCT_ID",
        description="Unknown product manifest",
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
            width=8,
            height=8,
        ),
        file=FileInformation(
            storage_reference=dummy_tif.name,
            file_format="GeoTIFF",
            size_bytes=dummy_tif.stat().st_size,
            sha256="a" * 64,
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
            processing_history=("raw",),
            software_versions={"simulator": "0.1.0"},
            attribution_requirements="PGDA",
            source_citation="Mazarico et al.",
            source_archive="PGDA",
            mission_instrument="LRO/LOLA",
        ),
        governance=Governance(
            usage_status=UsageStatus.APPROVED,
            redistribution_status=RedistributionStatus.PRIVATE_ONLY,
            acquisition_status=AcquisitionStatus.AVAILABLE_LOCALLY,
            verification_status=VerificationStatus.STRUCTURALLY_VALIDATED,
            origin_class=OriginClass.NASA_SOLE,
            redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
            access_control_tier=AccessControlTier.OPEN_ARCHIVE_PRIVATE_USE,
        ),
        synthetic=False,
    )
    assert validate_manifest(bad_manifest).has_errors

    # Receipt mandatory enforcement & tamper rejection
    raw_dest = (
        tmp_path
        / "data"
        / "raw"
        / NASA_STAGING_GROUPS["stage3-pgda90-240m"].assets[0].relative_path
    )
    _write_tif(
        raw_dest,
        np.full((8, 8), -900.0, dtype=np.float32),
        origin_x=-960.0,
        origin_y=960.0,
        pixel_size_m=240.0,
    )
    asset_t3 = replace(
        NASA_STAGING_GROUPS["stage3-pgda90-240m"].assets[0],
        expected_bytes=raw_dest.stat().st_size,
        expected_dimensions=(8, 8),
    )
    reg_t3 = {
        "stage3-pgda90-240m": StagingGroupSpec(
            group_id="stage3-pgda90-240m",
            title="T3",
            staging_bucket=NASA_STAGING_GROUPS["stage3-pgda90-240m"].staging_bucket,
            assets=(asset_t3,),
            tier_order=3,
            primary_dem_relative_path=asset_t3.relative_path,
        )
    }
    # Missing receipt fails closed under default require_receipt_for_unpinned=True
    rep_no_receipt = StagingValidator(
        data_root=tmp_path / "data", groups_registry=reg_t3
    ).validate_groups(("stage3-pgda90-240m",))
    assert not rep_no_receipt.passed

    tampered_receipt = tmp_path / "tampered_receipt.json"
    tampered_receipt.write_text(
        json.dumps(
            {
                "schema_version": "aurora.staging_receipt.v1",
                "receipt_sha256": "0" * 64,
                "assets": {},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(StagingValidationError, match="receipt_sha256"):
        StagingValidator(
            data_root=tmp_path / "data",
            receipt_path=tampered_receipt,
            groups_registry=reg_t3,
        ).validate_groups(("stage3-pgda90-240m",))


def test_band_roles_geokeys_overlap_provider_counters_and_true_cog(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. BandRole domain validations
    bad_slope = _write_tif(tmp_path / "bad_slope.tif", np.full((8, 8), 95.0, dtype=np.float32))
    bad_eff = _write_tif(tmp_path / "bad_eff.tif", np.zeros((8, 8), dtype=np.float32))
    bad_unc = _write_tif(tmp_path / "bad_unc.tif", np.full((8, 8), -1.0, dtype=np.float32))
    float_mask = _write_tif(tmp_path / "float_mask.tif", np.ones((8, 8), dtype=np.float32))
    float_ldec = _write_tif(tmp_path / "float_ldec.tif", np.full((8, 8), 2.5, dtype=np.float32))
    valid_unc = _write_tif(tmp_path / "valid_unc.tif", np.full((8, 8), 1.5, dtype=np.float32))

    assert validate_raster(
        bad_slope, "bad_slope", RasterExpectations(band_role=BandRole.SLOPE)
    ).has_errors
    assert validate_raster(
        bad_eff, "bad_eff", RasterExpectations(band_role=BandRole.EFFRES)
    ).has_errors
    assert validate_raster(
        bad_unc, "bad_unc", RasterExpectations(band_role=BandRole.UNCERTAINTY)
    ).has_errors
    assert validate_raster(
        float_mask, "float_mask", RasterExpectations(band_role=BandRole.MASK)
    ).has_errors

    ldec_rep = validate_raster(
        float_ldec, "float_ldec", RasterExpectations(band_role=BandRole.LDEC)
    )
    assert not ldec_rep.has_errors
    assert any("LDEC" in f.message for f in ldec_rep.findings)
    unc_rep = validate_raster(
        valid_unc, "valid_unc", RasterExpectations(band_role=BandRole.UNCERTAINTY)
    )
    assert not unc_rep.has_errors
    assert any("RMS" in f.message or "error" in f.message.lower() for f in unc_rep.findings)

    # 2. GTRasterTypeGeoKey vs AREA_OR_POINT conflict detection
    conflict_tif = _write_tif(
        tmp_path / "geokey_conflict.tif",
        np.full((8, 8), -500.0, dtype=np.float32),
        area_or_point="Area",
    )
    meta_area = inspect_raster(conflict_tif, inspect_content=False)
    assert meta_area.geotiff_key_metadata["decoded_geokeys"]["GTRasterTypeGeoKey"] == "PixelIsArea"
    monkeypatch.setattr(
        "simulator.data_validation.inspector._extract_geotiff_ifd0_keys",
        lambda _p: {"decoded_geokeys": {"GTRasterTypeGeoKey": "PixelIsPoint"}},
    )
    with pytest.raises(RasterInspectionError, match="contradicts GeoTIFF GTRasterTypeGeoKey"):
        inspect_raster(conflict_tif, inspect_content=False)
    monkeypatch.undo()

    # 3. Multiscale overlap invalid sample args & sparse > 262,144 cell sampling path
    fine = _write_tif(
        tmp_path / "fine.tif",
        np.full((16, 16), -500.0, dtype=np.float32),
        origin_x=-400.0,
        origin_y=400.0,
        pixel_size_m=50.0,
    )
    coarse = _write_tif(
        tmp_path / "coarse.tif",
        np.full((600, 600), -501.0, dtype=np.float32),
        origin_x=-15000.0,
        origin_y=15000.0,
        pixel_size_m=50.0,
    )
    with pytest.raises(ValueError, match="grid_samples_per_axis"):
        validate_multiscale_overlap(fine, coarse, grid_samples_per_axis=0)
    big_coarse = _write_tif(
        tmp_path / "big_coarse.tif",
        np.full((600, 600), -501.0, dtype=np.float32),
        origin_x=-15000.0,
        origin_y=15000.0,
        pixel_size_m=50.0,
    )
    big_fine = _write_tif(
        tmp_path / "big_fine.tif",
        np.full((600, 600), -500.0, dtype=np.float32),
        origin_x=-15000.0,
        origin_y=15000.0,
        pixel_size_m=50.0,
    )
    diag = validate_multiscale_overlap(big_fine, big_coarse, max_blend_step_m=5.0)
    assert diag.status is MultiscaleOverlapStatus.COMPATIBLE_REQUIRES_EXPLICIT_BLEND
    assert diag.p95_abs_difference_m == pytest.approx(1.0)

    # 4. RealRasterTerrainProvider.sample_count never increments on OOB
    #    (NEAREST or STRICT_CENTER_HULL)
    spec_o = RealRasterSourceSpec(
        "oob", fine, hashlib.sha256(fine.read_bytes()).hexdigest(), product_identifier="PGDA-78-5M"
    )
    with VerifiedRealRasterSession(spec_o) as sess:
        for mode in (SamplingMode.NEAREST, SamplingMode.BILINEAR):
            prov = RealRasterTerrainProvider(
                sess, sampling_mode=mode, boundary_edge_policy=BoundaryEdgePolicy.STRICT_CENTER_HULL
            )
            res = prov.sample_projected(9999.0, 9999.0)
            assert res.in_bounds is False
            assert prov.sample_count == 0 and prov.oob_count == 1
            # Center hull edge check for bilinear strict hull
            res_edge = prov.sample_projected(-390.0, 390.0)
            if mode is SamplingMode.BILINEAR:
                assert res_edge.in_bounds is False and prov.sample_count == 0

    # 5. Geodesy bounds override + UNSPECIFIED_LUNAR rejection
    bounds_plain = verify_declared_raster_bounds_against_projection(fine)
    bounds_override = verify_declared_raster_bounds_against_projection(
        fine,
        pixel_registration=PixelRegistration.UNKNOWN,
        declared_center_tiepoint_override=True,
    )
    assert bounds_override["declared_center_tiepoint_override"] is True
    assert bounds_override["bounds_m"] != bounds_plain["bounds_m"]
    with pytest.raises(GeodesyError, match="without explicit MOON_ME"):
        parse_lunar_polar_stereographic_crs(
            canonical_south_pole_crs(), allow_unspecified_lunar=False
        )

    # 6. True COG normalization + integer MASK preservation with NEAREST
    mask_in = _write_tif(
        tmp_path / "lpsr_in.tif",
        np.array([[0, 1] * 16, [1, 0] * 16] * 16, dtype=np.int16),
        origin_x=-960.0,
        origin_y=960.0,
        pixel_size_m=60.0,
        nodata=-32768,
        dtype="int16",
    )
    cog_out = tmp_path / "lpsr_cog.tif"
    cog_res = normalize_raster_to_cog(
        mask_in,
        cog_out,
        hashlib.sha256(mask_in.read_bytes()).hexdigest(),
        block_size=16,
        band_role=BandRole.MASK,
    )
    assert cog_res.is_cog_compatible is True
    assert cog_res.overview_count >= 1
    assert cog_res.dtype == "int16"
    with rasterio.open(cog_out) as ds:
        assert ds.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
        arr_out = ds.read(1)
        assert arr_out.dtype == np.int16


def test_policy_large_json_compact_geojson_and_manifest_parity(tmp_path: Path) -> None:
    policy_path = REPO_ROOT / "scripts" / "check_repository_policy.py"
    spec = importlib.util.spec_from_file_location("check_repository_policy", policy_path)
    assert spec and spec.loader
    policy_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy_mod)

    compact_geo = tmp_path / "site.geojson.json"
    compact_geo.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")

    # Test with large json array > 256 KiB under data/manifests/ (within 1 MiB scan ceiling)
    man_json = tmp_path / "data" / "manifests" / "derived_dump.json"
    man_json.parent.mkdir(parents=True, exist_ok=True)
    man_json.write_text(
        '{"elevation_samples":[' + ",".join(["1.0"] * 70000) + "]}", encoding="utf-8"
    )
    assert man_json.stat().st_size > 256 * 1024
    v1 = policy_mod.violations(tmp_path, ["data/manifests/derived_dump.json"], 1048576)
    assert any("derived" in msg.lower() for msg in v1)

    v2 = policy_mod.violations(tmp_path, ["site.geojson.json"], 1048576)
    assert any("geojson" in msg.lower() for msg in v2)

    # Verify NASA_DATA_STAGING_MANIFEST.md rows match NASA_STAGING_ASSET_SPECS in both directions
    manifest_text = (
        REPO_ROOT / "docs" / "data-acquisition" / "NASA_DATA_STAGING_MANIFEST.md"
    ).read_text(encoding="utf-8")
    table_rows: dict[str, tuple[str, str, str, int | None]] = {}
    for line in manifest_text.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            continue
        asset_id = cells[0].strip("`")
        if asset_id == "Product ID / Family" or not (
            asset_id.startswith(("control-", "stage", "spice-"))
        ):
            continue
        pid = cells[1].split("`")[1]
        rel_full = cells[2].strip("`")
        rel_path = rel_full.removeprefix("data/raw/").removeprefix("data/kernels/")
        url = cells[3].strip("`")
        size_token = cells[4].split()[0].strip("`").replace(",", "")
        exp_bytes = None if size_token == "UNRESOLVED_PIN" else int(size_token)
        table_rows[asset_id] = (pid, rel_path, url, exp_bytes)

    catalog_by_id = {a.asset_id: a for a in NASA_STAGING_ASSET_SPECS}
    assert set(table_rows) == set(catalog_by_id)
    for asset_id, asset in catalog_by_id.items():
        pid, rel_path, url, exp_bytes = table_rows[asset_id]
        assert pid == asset.product_identifier
        assert rel_path == asset.relative_path
        assert url == asset.source_url
        assert exp_bytes == asset.expected_bytes
