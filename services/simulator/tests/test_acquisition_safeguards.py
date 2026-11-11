"""Workstream F tests: G2/G3 NASA acquisition guards, HTTP 206 resume, zip-slip, PDS3 LBL."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from simulator.acquisition import (
    AcquisitionGovernanceError,
    AcquisitionRequest,
    ChecksumVerificationMode,
    ControlledNasaDownloader,
    HttpStreamResponse,
    PdsLabelError,
    UrllibHttpTransport,
    cross_validate_pds_label_with_geotiff,
    validate_acquisition_url,
    validate_http_response_preflight,
    validate_redirect_chain,
    validate_safe_archive_member,
)
from simulator.data_validation import OriginClass, RedistributionTier, sha256_file
from simulator.geodesy import canonical_south_pole_crs


@dataclass
class _MockTransport:
    response_builder: object
    ranges_seen: list[int]

    def __init__(self, builder) -> None:
        self.response_builder = builder
        self.ranges_seen = []

    def stream_get(self, url: str, *, range_start: int = 0) -> HttpStreamResponse:
        self.ranges_seen.append(range_start)
        return self.response_builder(url, range_start)


def _write_sample_tif(path: Path) -> Path:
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
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT="Area")
        dst.write(np.full((16, 16), -1200.0, dtype=np.float32), 1)
    return path


def test_url_allowlist_denylist_and_redirect_guards() -> None:
    assert (
        validate_acquisition_url("https://pgda.gsfc.nasa.gov/products/78/dem_5m.tif")
        == "https://pgda.gsfc.nasa.gov/products/78/dem_5m.tif"
    )
    assert validate_acquisition_url(
        "https://lroc.sese.asu.edu/data/LRO-L-LROC-5-RDR-V1.0/nac.tif"
    ).startswith("https://")

    blocked_urls = [
        "http://pgda.gsfc.nasa.gov/products/78/dem.tif",
        "https://imbrium.mit.edu/DATA/LOLA/ldem.img",
        "https://pgda.gsfc.nasa.gov/products/78/Clones/clone.tif",
        "https://pds-geosciences.wustl.edu/lro/sldem2015/tile.img",
        "https://pds-geosciences.wustl.edu/lro/WAC_GLD100/dem.img",
        "https://lroc.sese.asu.edu/gallery/featured_image.tif",
        "https://zenodo.org/record/12345/files/pgda104.tif",
        "https://example.org/unofficial/moon.tif",
    ]
    for bad_url in blocked_urls:
        with pytest.raises(AcquisitionGovernanceError):
            validate_acquisition_url(bad_url)

    # Conditional PGDA-104 Zenodo allowed ONLY when explicitly authorized
    assert validate_acquisition_url(
        "https://zenodo.org/records/12345/files/pgda104_site01.tif",
        allow_conditional_zenodo=True,
    ).startswith("https://zenodo.org/")

    # Redirect from NASA host into SLDEM2015 / third-party host blocked
    with pytest.raises(AcquisitionGovernanceError):
        validate_redirect_chain(
            (
                "https://pgda.gsfc.nasa.gov/products/78/dem.tif",
                "https://pds-geosciences.wustl.edu/lro/sldem2015/dem.tif",
            )
        )


def test_downloader_fail_closed_soft404_lfs_and_http_206_resume(tmp_path: Path) -> None:
    tif = _write_sample_tif(tmp_path / "source.tif")
    raw_bytes = tif.read_bytes()
    expected_sha = sha256_file(tif)
    dest = tmp_path / "staging" / "dem.tif"

    req = AcquisitionRequest(
        dataset_id="pgda-78-test",
        product_identifier="PGDA-78-5M",
        source_url="https://pgda.gsfc.nasa.gov/products/78/dem.tif",
        expected_sha256=expected_sha,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=dest,
    )

    # Default downloader refuses execution unless explicitly enabled
    with pytest.raises(AcquisitionGovernanceError, match="disabled by default"):
        ControlledNasaDownloader().download(req)

    # Soft-404 HTML page on HTTP 200 rejected before commit
    html_transport = _MockTransport(
        lambda url, _r: HttpStreamResponse(
            200,
            url,
            (url,),
            "text/html; charset=utf-8",
            45,
            iter([b"<html><body>404 Not Found</body></html>"]),
        )
    )
    with pytest.raises(AcquisitionGovernanceError, match="Soft-404"):
        ControlledNasaDownloader(html_transport, network_execution_enabled=True).download(req)
    assert not dest.exists()

    # Deceptive Git-LFS text with application/octet-stream rejected after magic check
    lfs_bytes = b"version https://git-lfs.github.com/spec/v1\noid sha256:00\nsize 10\n"
    lfs_transport = _MockTransport(
        lambda url, _r: HttpStreamResponse(
            200,
            url,
            (url,),
            "application/octet-stream",
            len(lfs_bytes),
            iter([lfs_bytes]),
        )
    )
    with pytest.raises(AcquisitionGovernanceError, match="non-TIFF"):
        ControlledNasaDownloader(lfs_transport, network_execution_enabled=True).download(req)
    assert not (dest.with_name(dest.name + ".part")).exists()

    # Simulate partial `.part` resume via HTTP 206 Partial Content
    split = len(raw_bytes) // 2
    dest.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest.with_name(dest.name + ".part")
    part_path.write_bytes(raw_bytes[:split])

    resume_transport = _MockTransport(
        lambda url, start: HttpStreamResponse(
            206,
            url,
            (url,),
            "image/tiff",
            len(raw_bytes) - start,
            iter([raw_bytes[start : start + 512], raw_bytes[start + 512 :]]),
            content_range=f"bytes {start}-{len(raw_bytes) - 1}/{len(raw_bytes)}",
        )
    )
    receipt = ControlledNasaDownloader(resume_transport, network_execution_enabled=True).download(
        req
    )
    assert resume_transport.ranges_seen == [split]
    assert receipt.resumed_from_bytes == split
    assert receipt.sha256_hex == expected_sha
    assert dest.exists() and sha256_file(dest) == expected_sha


def test_zip_slip_prevention_and_pds3_label_cross_validation(tmp_path: Path) -> None:
    staging = tmp_path / "stage"
    staging.mkdir()
    safe = validate_safe_archive_member(staging, "subdir/product.tif")
    assert safe == (staging / "subdir" / "product.tif").resolve()

    for evil in ("../escape.tif", "a/../../etc/passwd", "/abs/path.tif", "C:\\Windows\\win.ini"):
        with pytest.raises(AcquisitionGovernanceError):
            validate_safe_archive_member(staging, evil)

    tif = _write_sample_tif(tmp_path / "lola.tif")
    valid_lbl = tmp_path / "lola.lbl"
    valid_lbl.write_text(
        """
OBJECT = IMAGE
  LINES = 16
  LINE_SAMPLES = 16
END_OBJECT = IMAGE
OBJECT = IMAGE_MAP_PROJECTION
  MAP_PROJECTION_TYPE = "POLAR STEREOGRAPHIC"
  A_AXIS_RADIUS = 1737.4 <km>
  B_AXIS_RADIUS = 1737.4 <km>
  C_AXIS_RADIUS = 1737.4 <km>
  CENTER_LATITUDE = -90.0 <deg>
  CENTER_LONGITUDE = 0.0 <deg>
  MAP_SCALE = 100.0 <m/pixel>
  POSITIVE_LONGITUDE_DIRECTION = EAST
  PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"
  COORDINATE_SYSTEM_NAME = "MEAN_EARTH"
END_OBJECT = IMAGE_MAP_PROJECTION
""",
        encoding="utf-8",
    )
    meta = cross_validate_pds_label_with_geotiff(valid_lbl, tif)
    assert meta.map_scale_m == pytest.approx(100.0)
    assert meta.a_axis_radius_m == pytest.approx(1_737_400.0)

    # Reject MOON_PA vs MOON_ME conflation and scale mismatch
    pa_lbl = tmp_path / "lola_pa.lbl"
    pa_lbl.write_text(
        valid_lbl.read_text(encoding="utf-8").replace("MEAN_EARTH", "PRINCIPAL_AXIS"),
        encoding="utf-8",
    )
    with pytest.raises(PdsLabelError, match="MOON_PA"):
        cross_validate_pds_label_with_geotiff(pa_lbl, tif)

    bad_scale_lbl = tmp_path / "lola_bad_scale.lbl"
    bad_scale_lbl.write_text(
        valid_lbl.read_text(encoding="utf-8").replace("100.0 <m/pixel>", "20.0 <m/pixel>"),
        encoding="utf-8",
    )
    with pytest.raises(PdsLabelError, match="Map scale mismatch"):
        cross_validate_pds_label_with_geotiff(bad_scale_lbl, tif)

    bad_lon_lbl = tmp_path / "lola_bad_lon.lbl"
    bad_lon_lbl.write_text(
        valid_lbl.read_text(encoding="utf-8").replace(
            "CENTER_LONGITUDE = 0.0 <deg>", "CENTER_LONGITUDE = 45.0 <deg>"
        ),
        encoding="utf-8",
    )
    with pytest.raises(PdsLabelError, match="Central meridian mismatch"):
        cross_validate_pds_label_with_geotiff(bad_lon_lbl, tif)


def test_encoded_clone_url_and_unvalidated_final_url_redirect_rejected(tmp_path: Path) -> None:
    with pytest.raises(AcquisitionGovernanceError, match="blocked"):
        validate_acquisition_url("https://pgda.gsfc.nasa.gov/data/%43lones/dem.tif")
    with pytest.raises(AcquisitionGovernanceError, match="blocked"):
        validate_acquisition_url("https://pgda.gsfc.nasa.gov/data/pgda_78_clones/dem.tif")

    dest = tmp_path / "dl" / "final_check.tif"
    req = AcquisitionRequest(
        dataset_id="pgda-final-check",
        product_identifier="PGDA-78-5M",
        source_url="https://pgda.gsfc.nasa.gov/products/78/dem.tif",
        expected_sha256="0" * 64,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=dest,
    )
    bad_final_transport = _MockTransport(
        lambda url, start: HttpStreamResponse(
            200,
            "https://imbrium.mit.edu/SLDEM2015/bad.tif",
            (url,),
            "image/tiff",
            8,
            iter([b"II*\x00\x08\x00\x00\x00"]),
        )
    )
    with pytest.raises(AcquisitionGovernanceError, match="blocked"):
        ControlledNasaDownloader(bad_final_transport, network_execution_enabled=True).download(req)


def test_preflight_governance_failure_deletes_stale_part_file(tmp_path: Path) -> None:
    dest = tmp_path / "stale_resume.tif"
    part_path = dest.with_name(dest.name + ".part")
    part_path.write_bytes(b"stale-partial-data")
    req = AcquisitionRequest(
        dataset_id="stale-part-test",
        product_identifier="PGDA-90-40M",
        source_url="https://pgda.gsfc.nasa.gov/data/dem.tif",
        expected_sha256="c" * 64,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=dest,
    )
    html_preflight_transport = _MockTransport(
        lambda url, start: HttpStreamResponse(
            200,
            url,
            (url,),
            "text/html; charset=utf-8",
            256,
            iter([b"<html>not a tiff</html>"]),
        )
    )
    with pytest.raises(AcquisitionGovernanceError, match="text/html"):
        ControlledNasaDownloader(html_preflight_transport, network_execution_enabled=True).download(
            req
        )
    assert not part_path.exists()
    assert not dest.exists()


def test_lroc_pds_hosts_url_evasion_and_text_soft404_rejected() -> None:
    assert validate_acquisition_url(
        "https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/SHACKRDGE02/NAC_DTM_SHACKRDGE02.TIF"
    ).startswith("https://pds.lroc.im-ldi.com/")
    assert validate_acquisition_url(
        "https://pds.mcp.nasa.gov/lro/LROLRC_2001/data/SDP/NAC_DTM/SHACKRDGE02/NAC_DTM_SHACKRDGE02.LBL"
    ).startswith("https://pds.mcp.nasa.gov/")
    assert validate_acquisition_url(
        "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls"
    ).startswith("https://naif.jpl.nasa.gov/")

    for bad_url in (
        "https://user:pass@pgda.gsfc.nasa.gov/data/dem.tif",
        "https://pgda.gsfc.nasa.gov:8443/data/dem.tif",
        "https://pgda.gsfc.nasa.gov/data/%252e%252e/Clones/dem.tif",
        "https://pgda.gsfc.nasa.gov/data/..%5csecret.tif",
        "https://pgda.gsfc.nasa.gov/portal/index.html",
        "https://naif.jpl.nasa.gov/index.html",
        "https://pds.lroc.im-ldi.com/news/post.html",
        "https://zenodo.org/records/17954508/files/site01.tif",
    ):
        with pytest.raises(AcquisitionGovernanceError):
            validate_acquisition_url(bad_url)

    # Even non-raster documentation/label downloads reject soft-404 HTML portals
    with pytest.raises(AcquisitionGovernanceError, match="Soft-404"):
        validate_http_response_preflight(
            200, "text/html; charset=utf-8", 3789, expect_binary_raster=False
        )


def test_dual_fetch_stability_unpinned_and_drift_rejection(tmp_path: Path) -> None:
    tif = _write_sample_tif(tmp_path / "src_dual.tif")
    raw_bytes = tif.read_bytes()
    expected_sha = sha256_file(tif)
    dest = tmp_path / "staging" / "Site01_final_adj_5mpp_surf.tif"

    req = AcquisitionRequest(
        dataset_id="pgda-78-dual",
        product_identifier="PGDA-78-5M",
        source_url="https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_surf.tif",
        expected_sha256=None,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=dest,
        checksum_mode=ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH,
    )

    # Single-stream download rejects unpinned mode fail-closed
    with pytest.raises(AcquisitionGovernanceError, match="dual_fetch"):
        ControlledNasaDownloader(
            _MockTransport(
                lambda url, _r: HttpStreamResponse(
                    200, url, (url,), "image/tiff", len(raw_bytes), iter([raw_bytes])
                )
            ),
            network_execution_enabled=True,
        ).download(req)

    # Consistent dual-fetch succeeds with explicit non-authority disclaimer & ETag tracking
    stable_transport = _MockTransport(
        lambda url, _r: HttpStreamResponse(
            200,
            url,
            (url,),
            "image/tiff",
            len(raw_bytes),
            iter([raw_bytes]),
            etag='"pgda-v1"',
            last_modified="Mon, 01 Jan 2026 00:00:00 GMT",
        )
    )
    receipt = ControlledNasaDownloader(
        stable_transport, network_execution_enabled=True
    ).download_with_dual_fetch_stability(req)
    assert receipt.checksum_mode is ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH
    assert receipt.dual_fetch_verified is True
    assert "does not publish an authoritative SHA-256" in receipt.authenticity_disclaimer
    assert receipt.sha256_hex == expected_sha
    assert receipt.etag == '"pgda-v1"'

    # Drifting stream B or ETag mismatch must fail closed without leaving destination
    dest2 = tmp_path / "staging" / "drift.tif"
    req2 = AcquisitionRequest(
        dataset_id="pgda-78-drift",
        product_identifier="PGDA-78-5M",
        source_url="https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_surf.tif",
        expected_sha256=None,
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        approved_for_private_acquisition=True,
        destination_path=dest2,
        checksum_mode=ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH,
    )
    calls = {"count": 0}

    def _drifting_builder(url: str, _start: int) -> HttpStreamResponse:
        calls["count"] += 1
        etag = '"v1"' if calls["count"] == 1 else '"v2"'
        return HttpStreamResponse(
            200, url, (url,), "image/tiff", len(raw_bytes), iter([raw_bytes]), etag=etag
        )

    with pytest.raises(AcquisitionGovernanceError, match="ETag mismatch"):
        ControlledNasaDownloader(
            _MockTransport(_drifting_builder), network_execution_enabled=True
        ).download_with_dual_fetch_stability(req2)
    assert not dest2.exists()


def test_urllib_transport_redirect_hop_guard_blocks_before_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_handlers: list[object] = []

    class _FakeResp:
        status = 200

        def __init__(self, final: str, payload: bytes) -> None:
            self._final = final
            self._buf = payload
            self._pos = 0
            self.headers = {
                "Content-Type": "image/tiff",
                "Content-Length": str(len(payload)),
                "ETag": '"test-etag"',
            }

        def geturl(self) -> str:
            return self._final

        def read(self, n: int = -1) -> bytes:
            if self._pos >= len(self._buf):
                return b""
            end = len(self._buf) if n < 0 else self._pos + n
            chunk = self._buf[self._pos : end]
            self._pos = len(self._buf[:end])
            return chunk

        def close(self) -> None:
            pass

    class _FakeOpener:
        def __init__(self, *handlers: object) -> None:
            captured_handlers.extend(handlers)

        def open(self, req: object, timeout: float = 0.0) -> _FakeResp:
            # Verify redirect handler blocks disallowed hop BEFORE opening socket
            redirect_handler = captured_handlers[-1]
            with pytest.raises(AcquisitionGovernanceError, match="blocked"):
                redirect_handler.redirect_request(
                    req,
                    None,
                    302,
                    "Found",
                    {},
                    "https://imbrium.mit.edu/SLDEM2015/evil.tif",
                )
            return _FakeResp(
                "https://pds.mcp.nasa.gov/lro/LROLRC_2001/data/SDP/NAC_DTM/SHACKRDGE02/a.tif",
                b"II*\x00\x08\x00\x00\x00",
            )

    import urllib.request

    monkeypatch.setattr(urllib.request, "build_opener", lambda *handlers: _FakeOpener(*handlers))
    transport = UrllibHttpTransport()
    resp = transport.stream_get(
        "https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/SHACKRDGE02/a.tif"
    )
    assert resp.status_code == 200
    assert resp.etag == '"test-etag"'
    assert b"".join(resp.chunks) == b"II*\x00\x08\x00\x00\x00"


def test_pds3_km_per_pixel_offsets_and_missing_constant_cross_validation(tmp_path: Path) -> None:
    tif = _write_sample_tif(tmp_path / "nac_like.tif")
    lbl = tmp_path / "nac_like.lbl"
    # _write_sample_tif uses 16x16 at 100 m/px (= 0.1 km/px), origin (-800, 800) => offset 7.5
    lbl.write_text(
        """
DATA_SET_ID = "LRO-L-LROC-5-RDR-V1.0"
PRODUCT_ID = "NAC_DTM_SHACKRDGE02"
OBJECT = IMAGE
  LINES = 16
  LINE_SAMPLES = 16
  SCALING_FACTOR = 1.0
  OFFSET = 0.0
  MISSING_CONSTANT = -9999.0
END_OBJECT = IMAGE
OBJECT = IMAGE_MAP_PROJECTION
  MAP_PROJECTION_TYPE = "POLAR STEREOGRAPHIC"
  A_AXIS_RADIUS = 1737.4 <km>
  B_AXIS_RADIUS = 1737.4 <km>
  C_AXIS_RADIUS = 1737.4 <km>
  CENTER_LATITUDE = -90.0 <deg>
  CENTER_LONGITUDE = 0.0 <deg>
  MAP_SCALE = 0.1 <km/pixel>
  MAP_RESOLUTION = 303.2 <px/deg>
  LINE_PROJECTION_OFFSET = 7.5
  SAMPLE_PROJECTION_OFFSET = 7.5
  LINE_FIRST_PIXEL = 1
  LINE_LAST_PIXEL = 16
  SAMPLE_FIRST_PIXEL = 1
  SAMPLE_LAST_PIXEL = 16
  MAP_PROJECTION_ROTATION = 0.0
  PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"
  POSITIVE_LONGITUDE_DIRECTION = EAST
  COORDINATE_SYSTEM_NAME = "MEAN_EARTH"
END_OBJECT = IMAGE_MAP_PROJECTION
""",
        encoding="utf-8",
    )
    meta = cross_validate_pds_label_with_geotiff(lbl, tif)
    assert meta.map_scale_m == pytest.approx(100.0)
    assert meta.line_projection_offset == pytest.approx(7.5)
    assert meta.sample_projection_offset == pytest.approx(7.5)
    assert meta.projection_latitude_type == "PLANETOCENTRIC"

    # Reject MISSING_CONSTANT conflict vs GeoTIFF nodata
    bad_missing = tmp_path / "bad_missing.lbl"
    bad_missing.write_text(
        lbl.read_text(encoding="utf-8").replace(
            "MISSING_CONSTANT = -9999.0", "MISSING_CONSTANT = -32768.0"
        ),
        encoding="utf-8",
    )
    with pytest.raises(PdsLabelError, match="NoData mismatch"):
        cross_validate_pds_label_with_geotiff(bad_missing, tif)

    # Reject PLANETOGRAPHIC latitude type and offset conflicts
    bad_offset = tmp_path / "bad_offset.lbl"
    bad_offset.write_text(
        lbl.read_text(encoding="utf-8").replace(
            "SAMPLE_PROJECTION_OFFSET = 7.5", "SAMPLE_PROJECTION_OFFSET = 500.0"
        ),
        encoding="utf-8",
    )
    with pytest.raises(PdsLabelError, match="PROJECTION_OFFSET"):
        cross_validate_pds_label_with_geotiff(bad_offset, tif)
