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
    ControlledNasaDownloader,
    HttpStreamResponse,
    PdsLabelError,
    cross_validate_pds_label_with_geotiff,
    validate_acquisition_url,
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
    lfs_transport = _MockTransport(
        lambda url, _r: HttpStreamResponse(
            200,
            url,
            (url,),
            "application/octet-stream",
            60,
            iter([b"version https://git-lfs.github.com/spec/v1\noid sha256:00\nsize 10\n"]),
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
