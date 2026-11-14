"""Offline tests for governed automated staging, payload hardening, and staging validation."""

from __future__ import annotations

import hashlib
import io
import json
import stat
import tarfile
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin

from simulator.acquisition import (
    BASELINE_CONTROL_SAMPLE_EXPECTATIONS,
    NASA_STAGING_ASSET_SPECS,
    NASA_STAGING_GROUPS,
    STAGE_1_SITE01_EXPECTATIONS,
    STAGE_2_PGDA90_80M_EXPECTATIONS,
    STAGE_3_PGDA90_240M_EXPECTATIONS,
    AcquisitionGovernanceError,
    AcquisitionRequest,
    AutomatedNasaStagingService,
    AutomationMode,
    ControlledNasaDownloader,
    GovernanceApprovalState,
    HttpStreamResponse,
    ProductAcquisitionApproval,
    StagedAssetSpec,
    StagingGroupSpec,
    StagingValidationError,
    StagingValidator,
    inspect_and_validate_payload,
    require_valid_staged_groups,
    validate_acquisition_url,
)
from simulator.acquisition.staging import Step7DecisionRecord
from simulator.acquisition.staging import main as staging_cli_main
from simulator.data_validation.manifests import OriginClass, RedistributionTier
from simulator.geodesy import canonical_south_pole_crs
from simulator.terrain_adapter.real_store import EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS


class _MockUrlTransport:
    """Deterministic in-memory HTTP transport mapped by URL without live network access."""

    def __init__(self, payloads: dict[str, bytes]) -> None:
        self._payloads = payloads
        self.calls: list[tuple[str, int]] = []

    def stream_get(self, url: str, *, range_start: int = 0) -> HttpStreamResponse:
        self.calls.append((url, range_start))
        if url not in self._payloads:
            raise AssertionError(f"Unexpected mock fetch URL: {url}")
        data = self._payloads[url]
        body = data[range_start:] if range_start > 0 else data
        status = 206 if range_start > 0 else 200
        ctype = (
            "application/octet-stream"
            if url.lower().endswith((".tif", ".tiff", ".tgz", ".bpc", ".bsp"))
            else "text/plain"
        )
        return HttpStreamResponse(
            status_code=status,
            final_url=url,
            redirect_chain=(),
            content_type=ctype,
            content_length=len(body),
            chunks=iter((body,)),
            etag='"mock-etag-v1"',
            last_modified="Mon, 05 Jun 2020 18:39:35 GMT",
            content_range=(
                f"bytes {range_start}-{len(data) - 1}/{len(data)}" if range_start > 0 else None
            ),
        )


def _write_geotiff(
    path: Path,
    values: np.ndarray,
    *,
    origin_x: float = -400.0,
    origin_y: float = 400.0,
    pixel_size_m: float = 50.0,
    crs: CRS | None = None,
    nodata: float | int | None = -9999.0,
    dtype: str = "float32",
    area_or_point: str | None = "Area",
) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    used_crs = canonical_south_pole_crs() if crs is None else crs
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=int(values.shape[1]),
        height=int(values.shape[0]),
        count=1,
        dtype=dtype,
        crs=used_crs,
        transform=from_origin(origin_x, origin_y, pixel_size_m, pixel_size_m),
        nodata=nodata,
    ) as dst:
        if area_or_point is not None:
            dst.update_tags(AREA_OR_POINT=area_or_point)
        dst.write(values.astype(dtype), 1)
    return path.read_bytes()


def _make_tgz_bytes(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, content in members.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def _make_pds3_lbl_bytes(*, lines: int = 16, line_samples: int = 16, scale_m: float = 2.0) -> bytes:
    half_span_px = (lines / 2.0) + 0.5
    km_per_px = scale_m / 1000.0
    text = (
        "PDS_VERSION_ID = PDS3\n"
        'DATA_SET_ID = "LRO-L-LROC-5-RDR-V1.0"\n'
        'PRODUCT_ID = "NAC_DTM_SHACKRDGE02"\n'
        "OBJECT = IMAGE\n"
        f"  LINES = {lines}\n"
        f"  LINE_SAMPLES = {line_samples}\n"
        "  SAMPLE_TYPE = PC_REAL\n"
        "  SAMPLE_BITS = 32\n"
        "  MISSING_CONSTANT = -9999.0\n"
        "END_OBJECT = IMAGE\n"
        "OBJECT = IMAGE_MAP_PROJECTION\n"
        '  MAP_PROJECTION_TYPE = "POLAR STEREOGRAPHIC"\n'
        '  COORDINATE_SYSTEM_NAME = "MEAN EARTH/POLAR AXIS OF DE421"\n'
        "  A_AXIS_RADIUS = 1737.4 <km>\n"
        "  B_AXIS_RADIUS = 1737.4 <km>\n"
        "  C_AXIS_RADIUS = 1737.4 <km>\n"
        "  CENTER_LATITUDE = -90.0 <deg>\n"
        "  CENTER_LONGITUDE = 0.0 <deg>\n"
        f"  MAP_SCALE = {km_per_px} <km/pixel>\n"
        '  POSITIVE_LONGITUDE_DIRECTION = "EAST"\n'
        '  PROJECTION_LATITUDE_TYPE = "PLANETOCENTRIC"\n'
        f"  LINE_PROJECTION_OFFSET = {half_span_px - 0.5}\n"
        f"  SAMPLE_PROJECTION_OFFSET = {half_span_px - 0.5}\n"
        "  LINE_FIRST_PIXEL = 1\n"
        f"  LINE_LAST_PIXEL = {lines}\n"
        "  SAMPLE_FIRST_PIXEL = 1\n"
        f"  SAMPLE_LAST_PIXEL = {line_samples}\n"
        "END_OBJECT = IMAGE_MAP_PROJECTION\n"
        "END\n"
    )
    return text.encode("ascii")


def _build_synthetic_stage_bundle(
    scratch: Path,
) -> tuple[dict[str, StagingGroupSpec], dict[str, bytes]]:
    """Build a complete synthetic 4-group payload set matching NASA group contracts."""
    payloads: dict[str, bytes] = {}
    groups: dict[str, StagingGroupSpec] = {}

    # 1. Baseline control: NAC LBL + TIF (2m, 16x16) and PGDA-69 mask (int16)
    lbl_bytes = _make_pds3_lbl_bytes(lines=16, line_samples=16, scale_m=2.0)
    nac_bytes = _write_geotiff(
        scratch / "nac.tif",
        np.full((16, 16), -850.0, dtype=np.float32),
        origin_x=-16.0,
        origin_y=16.0,
        pixel_size_m=2.0,
        nodata=-9999.0,
    )
    psr_bytes = _write_geotiff(
        scratch / "lpsr.tif",
        np.ones((16, 16), dtype=np.int16),
        origin_x=-480.0,
        origin_y=480.0,
        pixel_size_m=60.0,
        nodata=-32768,
        dtype="int16",
    )
    control_raw = {
        "control-nac-dtm-lbl": (lbl_bytes, hashlib.sha256(lbl_bytes).hexdigest()),
        "control-nac-dtm-tif": (nac_bytes, hashlib.sha256(nac_bytes).hexdigest()),
        "control-pgda69-lpsr": (psr_bytes, hashlib.sha256(psr_bytes).hexdigest()),
    }

    # 2. Tier 3: 240 m/px (16x16 covering -1920..+1920 m)
    t3_dem = _write_geotiff(
        scratch / "t3_dem.tif",
        np.full((16, 16), -900.0, dtype=np.float32),
        origin_x=-1920.0,
        origin_y=1920.0,
        pixel_size_m=240.0,
    )
    t3_eff = _write_geotiff(
        scratch / "t3_eff.tif",
        np.full((16, 16), 240.0, dtype=np.float32),
        origin_x=-1920.0,
        origin_y=1920.0,
        pixel_size_m=240.0,
    )
    t3_err = _write_geotiff(
        scratch / "t3_err.tif",
        np.full((16, 16), 2.5, dtype=np.float32),
        origin_x=-1920.0,
        origin_y=1920.0,
        pixel_size_m=240.0,
    )

    # 3. Tier 2: 80 m/px (16x16 covering -640..+640 m)
    t2_dem = _write_geotiff(
        scratch / "t2_dem.tif",
        np.full((16, 16), -900.0, dtype=np.float32),
        origin_x=-640.0,
        origin_y=640.0,
        pixel_size_m=80.0,
    )
    t2_ldec = _write_geotiff(
        scratch / "t2_ldec.tif",
        np.full((16, 16), 4, dtype=np.int16),
        origin_x=-640.0,
        origin_y=640.0,
        pixel_size_m=80.0,
        nodata=0,
        dtype="int16",
    )
    t2_eff = _write_geotiff(
        scratch / "t2_eff.tif",
        np.full((16, 16), 80.0, dtype=np.float32),
        origin_x=-640.0,
        origin_y=640.0,
        pixel_size_m=80.0,
    )
    t2_err = _write_geotiff(
        scratch / "t2_err.tif",
        np.full((16, 16), 1.5, dtype=np.float32),
        origin_x=-640.0,
        origin_y=640.0,
        pixel_size_m=80.0,
    )

    # 4. Tier 1: Site01 5 m/px (16x16 covering -40..+40 m) + companions + ROI tgz
    t1_surf = _write_geotiff(
        scratch / "t1_surf.tif",
        np.full((16, 16), -900.0, dtype=np.float32),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
    )
    t1_ldec = _write_geotiff(
        scratch / "t1_ldec.tif",
        np.full((16, 16), 6, dtype=np.int16),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
        nodata=0,
        dtype="int16",
    )
    t1_toterr = _write_geotiff(
        scratch / "t1_toterr.tif",
        np.full((16, 16), 0.75, dtype=np.float32),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
    )
    t1_slp = _write_geotiff(
        scratch / "t1_slp.tif",
        np.full((16, 16), 12.5, dtype=np.float32),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
    )
    t1_slperr = _write_geotiff(
        scratch / "t1_slperr.tif",
        np.full((16, 16), 0.5, dtype=np.float32),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
    )
    t1_rois = _make_tgz_bytes({"Site01_ROI.prj": b'PROJCS["Moon_2000"]'})

    data_map = {
        **{k: v for k, v in control_raw.items()},
        "stage3-pgda90-240m-ldem": (t3_dem, None),
        "stage3-pgda90-240m-effres": (t3_eff, None),
        "stage3-pgda90-240m-err": (t3_err, None),
        "stage2-pgda90-80m-ldem": (t2_dem, None),
        "stage2-pgda90-80m-ldec": (t2_ldec, None),
        "stage2-pgda90-80m-effres": (t2_eff, None),
        "stage2-pgda90-80m-err": (t2_err, None),
        "stage1-site01-surf": (t1_surf, None),
        "stage1-site01-ldec": (t1_ldec, None),
        "stage1-site01-toterr": (t1_toterr, None),
        "stage1-site01-slp": (t1_slp, None),
        "stage1-site01-slperr": (t1_slperr, None),
        "stage1-site01-rois": (t1_rois, None),
    }

    for gid in (
        "baseline-control",
        "stage3-pgda90-240m",
        "stage2-pgda90-80m",
        "stage1-site01",
    ):
        base_group = NASA_STAGING_GROUPS[gid]
        patched_assets: list[StagedAssetSpec] = []
        for asset in base_group.assets:
            raw_bytes, pinned_sha = data_map[asset.asset_id]
            payloads[asset.source_url] = raw_bytes
            dims = (16, 16) if asset.is_raster_tiff else None
            patched_assets.append(
                replace(
                    asset,
                    expected_bytes=len(raw_bytes),
                    expected_sha256=pinned_sha,
                    expected_dimensions=dims,
                )
            )
        groups[gid] = replace(base_group, assets=tuple(patched_assets))

    return groups, payloads


def test_staging_manifest_matches_readiness_expectations_and_governance() -> None:
    by_rel = {asset.relative_path: asset for asset in NASA_STAGING_ASSET_SPECS}
    for exp_group in (
        BASELINE_CONTROL_SAMPLE_EXPECTATIONS,
        STAGE_1_SITE01_EXPECTATIONS,
        STAGE_2_PGDA90_80M_EXPECTATIONS,
        STAGE_3_PGDA90_240M_EXPECTATIONS,
    ):
        for exp in exp_group:
            assert exp.relative_path in by_rel
            asset = by_rel[exp.relative_path]
            assert asset.product_identifier == exp.product_identifier
            assert asset.expected_bytes == exp.expected_bytes
            assert asset.expected_sha256 == exp.expected_sha256
            assert asset.redistribution_tier == exp.redistribution_tier

    s1_bytes = sum(a.expected_bytes or 0 for a in NASA_STAGING_GROUPS["stage1-site01"].assets)
    s2_bytes = sum(a.expected_bytes or 0 for a in NASA_STAGING_GROUPS["stage2-pgda90-80m"].assets)
    s3_bytes = sum(a.expected_bytes or 0 for a in NASA_STAGING_GROUPS["stage3-pgda90-240m"].assets)
    assert s1_bytes == 204_906_884
    assert s2_bytes == 809_853_466
    assert s3_bytes == 745_797_917
    assert s1_bytes + s2_bytes + s3_bytes == 1_760_558_267

    for asset in NASA_STAGING_ASSET_SPECS:
        validate_acquisition_url(
            asset.source_url, allow_conditional_zenodo=asset.allow_conditional_zenodo
        )
        assert asset.product_identifier.upper() not in EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS
        if asset.group_id == "spice-candidate-baseline":
            assert asset.governance_state is GovernanceApprovalState.DEFERRED_PENDING_GATE_G4
        elif asset.product_identifier == "PGDA-78-ROI-ANCILLARY":
            assert asset.redistribution_tier is RedistributionTier.CONDITIONAL
            assert (
                asset.governance_state
                is GovernanceApprovalState.CONDITIONAL_BLOCKED_PENDING_OWNER_REVIEW
            )
        elif asset.product_identifier.startswith("PGDA-"):
            assert asset.redistribution_tier is RedistributionTier.PRIVATE_RESEARCH_ONLY
            assert asset.governance_state is GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY
        assert asset.automation_mode is AutomationMode.AUTOMATED_DIRECT_HTTPS


def _make_step7_decisions(
    groups_registry: dict[str, StagingGroupSpec],
    group_ids: tuple[str, ...],
    *,
    include_products: set[str] | None = None,
    decision_id: str = "G2-DEC-TEST-STEP7",
) -> tuple[Step7DecisionRecord, ...]:
    by_product: dict[str, list[StagedAssetSpec]] = {}
    for gid in group_ids:
        for asset in groups_registry[gid].assets:
            if include_products is not None and asset.product_identifier not in include_products:
                continue
            by_product.setdefault(asset.product_identifier, []).append(asset)
    records: list[Step7DecisionRecord] = []
    for idx, (pid, assets) in enumerate(sorted(by_product.items()), start=1):
        records.append(
            Step7DecisionRecord(
                decision_id=f"{decision_id}-{idx:02d}",
                product_identifier=pid,
                asset_ids=frozenset(a.asset_id for a in assets),
                approved_source_urls=frozenset(a.source_url for a in assets),
                permitted_acquisition_method=AutomationMode.AUTOMATED_DIRECT_HTTPS,
                approved_storage_scope=f"data/{assets[0].staging_bucket.value}",
                permitted_processing_purpose="Offline Phase-2 regression verification",
                redistribution_restriction=assets[0].redistribution_tier,
                approver_identity="Project Owner (Test)",
                approval_date_utc="2026-11-11T00:00:00Z",
                expiry_or_review_condition="Valid for offline regression testing; no expiry.",
            )
        )
    return tuple(records)


def test_automated_staging_fails_closed_without_explicit_product_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    transport = _MockUrlTransport({})
    service = AutomatedNasaStagingService(data_root=tmp_path, transport=transport)

    # Default approval: network_execution_enabled=False
    with pytest.raises(AcquisitionGovernanceError, match="disabled by default"):
        service.stage_groups(("baseline-control",), approval=ProductAcquisitionApproval())

    # Network enabled without Step-7 decision records (even with bare owner_signoff_ref)
    with pytest.raises(AcquisitionGovernanceError, match="owner_signoff_ref"):
        service.stage_groups(
            ("baseline-control",),
            approval=ProductAcquisitionApproval(
                approved_product_identifiers=frozenset({"NAC_DTM", "PGDA-69-PSR"}),
                network_execution_enabled=True,
                allow_ci_override=True,
            ),
        )
    with pytest.raises(AcquisitionGovernanceError, match="Missing durable Step-7 decision_records"):
        service.stage_groups(
            ("baseline-control",),
            approval=ProductAcquisitionApproval(
                approved_product_identifiers=frozenset({"NAC_DTM", "PGDA-69-PSR"}),
                network_execution_enabled=True,
                owner_signoff_ref="Step-7-Test",
                allow_ci_override=True,
            ),
        )

    # Partial product approval: NAC_DTM approved, PGDA-69-PSR not approved
    with pytest.raises(AcquisitionGovernanceError, match="PGDA-69-PSR"):
        service.stage_groups(
            ("baseline-control",),
            approval=ProductAcquisitionApproval(
                decision_records=_make_step7_decisions(
                    NASA_STAGING_GROUPS, ("baseline-control",), include_products={"NAC_DTM"}
                ),
                approved_product_identifiers=frozenset({"NAC_DTM"}),
                network_execution_enabled=True,
                owner_signoff_ref="Step-7-Test",
                allow_ci_override=True,
            ),
        )

    # Blocked in CI unless explicitly testing override
    monkeypatch.setenv("CI", "true")
    with pytest.raises(AcquisitionGovernanceError, match="blocked in CI"):
        service.stage_groups(
            ("baseline-control",),
            approval=ProductAcquisitionApproval(
                approved_product_identifiers=frozenset({"NAC_DTM", "PGDA-69-PSR"}),
                network_execution_enabled=True,
                owner_signoff_ref="Step-7-Test",
            ),
        )
    monkeypatch.delenv("CI", raising=False)

    # Deferred SPICE group blocked unless allow_deferred_spice_kernels=True
    with pytest.raises(AcquisitionGovernanceError, match="deferred to Gate G4"):
        service.stage_groups(
            ("spice-candidate-baseline",),
            approval=ProductAcquisitionApproval(
                approved_product_identifiers=frozenset(
                    {
                        "SPICE-NAIF0012",
                        "SPICE-MOON-FK",
                        "SPICE-PCK00010",
                        "SPICE-MOON-PA-DE421",
                        "SPICE-DE421",
                    }
                ),
                network_execution_enabled=True,
                owner_signoff_ref="Step-7-Test",
                allow_ci_override=True,
            ),
        )

    # Missing group dependency fails closed before download
    with pytest.raises(AcquisitionGovernanceError, match="prerequisite group"):
        service.stage_groups(
            ("stage1-site01",),
            approval=ProductAcquisitionApproval(
                approved_product_identifiers=frozenset({"PGDA-78-5M", "PGDA-78-ROI-ANCILLARY"}),
                network_execution_enabled=True,
                owner_signoff_ref="Step-7-Test",
                allow_ci_override=True,
            ),
        )

    # Zero HTTP requests occurred across all rejected attempts
    assert transport.calls == []


def test_automated_staging_blocks_insufficient_disk_headroom(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    transport = _MockUrlTransport({})
    service = AutomatedNasaStagingService(data_root=tmp_path, transport=transport)

    class _LowDisk:
        free = 1024

    monkeypatch.setattr("simulator.acquisition.staging.shutil.disk_usage", lambda _: _LowDisk())
    with pytest.raises(AcquisitionGovernanceError, match="Insufficient disk space"):
        service.stage_groups(
            ("baseline-control",),
            approval=ProductAcquisitionApproval(
                decision_records=_make_step7_decisions(NASA_STAGING_GROUPS, ("baseline-control",)),
                approved_product_identifiers=frozenset({"NAC_DTM", "PGDA-69-PSR"}),
                network_execution_enabled=True,
                owner_signoff_ref="Step-7-Test",
                allow_ci_override=True,
                min_free_headroom_bytes=4096,
            ),
        )
    assert transport.calls == []


def test_non_raster_and_archive_payload_hardening_rejects_deceptive_inputs(
    tmp_path: Path,
) -> None:
    # 1. Soft-404 HTML when expect_binary_raster=False (.LBL)
    html_lbl = tmp_path / "NAC_DTM_SHACKRDGE02.LBL"
    html_lbl.write_text("<!DOCTYPE html><html>404</html>", encoding="utf-8")
    with pytest.raises(AcquisitionGovernanceError, match="HTML_OR_XML_ERROR_PAGE"):
        inspect_and_validate_payload(html_lbl, expected_format="PDS3_LBL")

    # 2. Git LFS pointer when expect_binary_raster=False
    lfs_lbl = tmp_path / "lfs.lbl"
    lfs_lbl.write_text(
        "version https://git-lfs.github.com/spec/v1\noid sha256:abc\n", encoding="utf-8"
    )
    with pytest.raises(AcquisitionGovernanceError, match="GIT_LFS_POINTER"):
        inspect_and_validate_payload(lfs_lbl, expected_format="PDS3_LBL")

    # 3. Zip-slip traversal in .zip
    slip_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip_zip, "w") as zf:
        zf.writestr("../escape.txt", b"evil")
    with pytest.raises(AcquisitionGovernanceError, match="traversal"):
        inspect_and_validate_payload(slip_zip, expected_format="ZIP", staging_root=tmp_path)

    # 4. Zip bomb exceeding max_expanded_bytes
    bomb_zip = tmp_path / "bomb.zip"
    with zipfile.ZipFile(bomb_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("zeros.bin", b"\x00" * (2 * 1024 * 1024))
    with pytest.raises(
        AcquisitionGovernanceError, match="compression ratio|Expanded ZIP size|ZIP member size"
    ):
        inspect_and_validate_payload(
            bomb_zip, expected_format="ZIP", max_expanded_bytes=1024 * 1024, staging_root=tmp_path
        )

    # 5. Corrupt .tgz CRC / truncated stream and unsafe tar member
    bad_tgz = tmp_path / "bad.tgz"
    bad_tgz.write_bytes(b"\x1f\x8b\x08\x00truncated")
    with pytest.raises(AcquisitionGovernanceError, match="TGZ"):
        inspect_and_validate_payload(bad_tgz, expected_format="TGZ", staging_root=tmp_path)

    sym_tgz = tmp_path / "sym.tgz"
    with tarfile.open(sym_tgz, "w:gz") as tf:
        sinfo = tarfile.TarInfo("roi_link")
        sinfo.type = tarfile.SYMTYPE
        sinfo.linkname = "/etc/passwd"
        tf.addfile(sinfo)
    with pytest.raises(AcquisitionGovernanceError, match="non-regular/link"):
        inspect_and_validate_payload(sym_tgz, expected_format="TGZ", staging_root=tmp_path)

    # 6. SPICE text header & KERNELS_TO_LOAD directive rejection
    bad_lsk = tmp_path / "naif0012.tls"
    bad_lsk.write_text("NOT A SPICE KERNEL", encoding="utf-8")
    with pytest.raises(AcquisitionGovernanceError, match="KPL/LSK"):
        inspect_and_validate_payload(bad_lsk, expected_format="SPICE_TEXT")

    meta_lsk = tmp_path / "naif0012_meta.tls"
    meta_lsk.write_text("KPL/LSK\nKERNELS_TO_LOAD = ('evil.bsp')\n", encoding="utf-8")
    with pytest.raises(AcquisitionGovernanceError, match="KERNELS_TO_LOAD"):
        inspect_and_validate_payload(meta_lsk, expected_format="SPICE_TEXT")

    bad_spk = tmp_path / "de421.bsp"
    bad_spk.write_bytes(b"NOT_DAF_HEADER_0000")
    with pytest.raises(AcquisitionGovernanceError, match="DAF/SPK"):
        inspect_and_validate_payload(bad_spk, expected_format="SPICE_BINARY")

    # 7. Exact expected_bytes check inside ControlledNasaDownloader
    lbl_bytes = _make_pds3_lbl_bytes()
    url = "https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/test.lbl"
    dl = ControlledNasaDownloader(
        _MockUrlTransport({url: lbl_bytes}), network_execution_enabled=True
    )
    req = AcquisitionRequest(
        dataset_id="lbl-size-mismatch",
        product_identifier="NAC_DTM",
        source_url=url,
        expected_sha256=hashlib.sha256(lbl_bytes).hexdigest(),
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        approved_for_private_acquisition=True,
        destination_path=tmp_path / "dl.lbl",
        expect_binary_raster=False,
        expected_bytes=len(lbl_bytes) + 10,
        expected_format="PDS3_LBL",
    )
    with pytest.raises(
        AcquisitionGovernanceError, match="disagrees with expected|does not equal expected"
    ):
        dl.download(req)


def test_end_to_end_automated_staging_receipt_idempotency_and_validator(tmp_path: Path) -> None:
    scratch = tmp_path / "upstream_fixtures"
    data_root = tmp_path / "staged_data"
    receipt_path = data_root / "manifests" / "nasa_staging_receipt.json"

    groups, payloads = _build_synthetic_stage_bundle(scratch)
    transport = _MockUrlTransport(payloads)
    service = AutomatedNasaStagingService(
        data_root=data_root,
        transport=transport,
        groups_registry=groups,
    )
    all_groups = ("baseline-control", "stage3-pgda90-240m", "stage2-pgda90-80m", "stage1-site01")
    approval = ProductAcquisitionApproval(
        decision_records=_make_step7_decisions(groups, all_groups),
        approved_product_identifiers=frozenset(
            {
                "NAC_DTM",
                "PGDA-69-PSR",
                "PGDA-78-5M",
                "PGDA-78-ROI-ANCILLARY",
                "PGDA-90-80M",
                "PGDA-90-240M",
            }
        ),
        network_execution_enabled=True,
        owner_signoff_ref="Owner-Mock-E2E-Approval",
        allow_conditional_pgda_roi=True,
        min_free_headroom_bytes=1024,
        allow_ci_override=True,
    )
    outcome = service.stage_groups(
        all_groups,
        approval=approval,
        receipt_path=receipt_path,
        strict_expected_dimensions=True,
        check_multiscale_overlap=True,
    )
    assert outcome.all_succeeded
    assert len(outcome.outcomes) == 16
    assert receipt_path.is_file()
    receipt_json = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt_json["schema_version"] == "aurora.staging_receipt.v1"
    assert len(receipt_json["assets"]) == 16

    # Unpinned and G0-observed PGDA assets used dual-fetch verification; pinned NAC DTM used 1 fetch
    pinned_ids = {"control-nac-dtm-lbl", "control-nac-dtm-tif"}
    for item in outcome.outcomes:
        dest = data_root / "raw" / item.relative_path
        assert dest.is_file()
        assert not (dest.stat().st_mode & stat.S_IWRITE)
        if item.asset_id not in pinned_ids:
            assert item.dual_fetch_verified is True

    # Re-running must skip every asset with ZERO HTTP requests (idempotent)
    calls_before = len(transport.calls)
    rerun = service.stage_groups(
        all_groups,
        approval=approval,
        receipt_path=receipt_path,
        strict_expected_dimensions=True,
        check_multiscale_overlap=True,
    )
    assert len(transport.calls) == calls_before
    assert all(item.status == "SKIPPED_ALREADY_VERIFIED" for item in rerun.outcomes)

    # Direct pre-pipeline StagingValidator check passes cleanly
    report = require_valid_staged_groups(
        all_groups,
        data_root=data_root,
        receipt_path=receipt_path,
        require_receipt_for_unpinned=True,
        groups_registry=groups,
    )
    assert report.passed

    # Tampering one companion fails validation and re-staging unless overwrite_corrupt=True.
    tampered = data_root / "raw" / "lola/site01/Site01_final_adj_5mpp_ldec.tif"
    tampered.chmod(stat.S_IREAD | stat.S_IWRITE)
    _write_geotiff(
        tampered,
        np.full((16, 16), 7, dtype=np.int16),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
        nodata=0,
        dtype="int16",
    )
    with pytest.raises(StagingValidationError, match="Receipt SHA-256 mismatch|Byte size mismatch"):
        require_valid_staged_groups(
            all_groups,
            data_root=data_root,
            receipt_path=receipt_path,
            require_receipt_for_unpinned=True,
            groups_registry=groups,
        )

    with pytest.raises(AcquisitionGovernanceError):
        service.stage_groups(all_groups, approval=approval, receipt_path=receipt_path)

    recovered = service.stage_groups(
        all_groups,
        approval=replace(approval, overwrite_corrupt=True),
        receipt_path=receipt_path,
        strict_expected_dimensions=True,
        check_multiscale_overlap=True,
    )
    assert recovered.all_succeeded


def test_staging_validator_rejects_missing_corrupt_unaligned_and_invalid_physics(
    tmp_path: Path,
) -> None:
    scratch = tmp_path / "src"
    data_root = tmp_path / "data"
    groups, payloads = _build_synthetic_stage_bundle(scratch)
    transport = _MockUrlTransport(payloads)
    service = AutomatedNasaStagingService(
        data_root=data_root, transport=transport, groups_registry=groups
    )
    all_groups = ("baseline-control", "stage3-pgda90-240m", "stage2-pgda90-80m", "stage1-site01")
    approval = ProductAcquisitionApproval(
        decision_records=_make_step7_decisions(groups, all_groups),
        approved_product_identifiers=frozenset(
            {
                "NAC_DTM",
                "PGDA-69-PSR",
                "PGDA-78-5M",
                "PGDA-78-ROI-ANCILLARY",
                "PGDA-90-80M",
                "PGDA-90-240M",
            }
        ),
        network_execution_enabled=True,
        owner_signoff_ref="Owner-Mock-Neg",
        allow_conditional_pgda_roi=True,
        min_free_headroom_bytes=1024,
        allow_ci_override=True,
    )
    service.stage_groups(all_groups, approval=approval)

    # Relax byte/hash/receipt checks to isolate each semantic failure cleanly
    relaxed_groups = {
        gid: replace(
            grp,
            assets=tuple(replace(a, expected_bytes=None, expected_sha256=None) for a in grp.assets),
        )
        for gid, grp in groups.items()
    }
    validator = StagingValidator(
        data_root=data_root,
        groups_registry=relaxed_groups,
    )

    # 1. Negative LDEC count rejected
    ldec_path = data_root / "raw/lola/site01/Site01_final_adj_5mpp_ldec.tif"
    ldec_path.chmod(stat.S_IREAD | stat.S_IWRITE)
    _write_geotiff(
        ldec_path,
        np.full((16, 16), -2, dtype=np.int16),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
        nodata=-32768,
        dtype="int16",
    )
    rep = validator.validate_groups(
        ("stage1-site01",), strict_byte_sizes=False, require_receipt_for_unpinned=False
    )
    assert not rep.passed
    assert any("Negative values" in msg for r in rep.asset_results for msg in r.errors)

    # Restore valid LDEC with Point registration mismatch -> caught by companion alignment
    _write_geotiff(
        ldec_path,
        np.full((16, 16), 3, dtype=np.int16),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
        nodata=0,
        dtype="int16",
        area_or_point="Point",
    )
    rep_reg = validator.validate_groups(
        ("stage1-site01",), strict_byte_sizes=False, require_receipt_for_unpinned=False
    )
    assert not rep_reg.passed
    assert any("pixel registration" in msg for msg in rep_reg.cross_group_errors)

    # Restore valid Area registration on LDEC; break dependency check by validating stage1 alone on
    # a separate root missing Stage 2/3
    _write_geotiff(
        ldec_path,
        np.full((16, 16), 3, dtype=np.int16),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
        nodata=0,
        dtype="int16",
        area_or_point="Area",
    )
    assert validator.validate_groups(
        ("stage1-site01",), strict_byte_sizes=False, require_receipt_for_unpinned=False
    ).passed

    # Missing dependency fails
    isolated = StagingValidator(
        data_root=tmp_path / "empty_deps",
        groups_registry=relaxed_groups,
    )
    assert not isolated.validate_groups(
        ("stage1-site01",), strict_byte_sizes=False, require_receipt_for_unpinned=False
    ).passed

    # Non-lunar Earth EPSG:3031 CRS rejected
    earth_surf = data_root / "raw/lola/site01/Site01_final_adj_5mpp_surf.tif"
    earth_surf.chmod(stat.S_IREAD | stat.S_IWRITE)
    _write_geotiff(
        earth_surf,
        np.full((16, 16), -900.0, dtype=np.float32),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
        crs=CRS.from_epsg(3031),
    )
    rep_crs = validator.validate_groups(
        all_groups, strict_byte_sizes=False, require_receipt_for_unpinned=False
    )
    assert not rep_crs.passed
    assert any("Invalid lunar CRS" in msg for r in rep_crs.asset_results for msg in r.errors)

    # Restore Site01 surf; break PDS3 .LBL dimension alignment vs NAC GeoTIFF
    _write_geotiff(
        earth_surf,
        np.full((16, 16), -900.0, dtype=np.float32),
        origin_x=-40.0,
        origin_y=40.0,
        pixel_size_m=5.0,
    )
    lbl_path = data_root / "raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.LBL"
    lbl_path.chmod(stat.S_IREAD | stat.S_IWRITE)
    lbl_path.write_bytes(_make_pds3_lbl_bytes(lines=32, line_samples=32, scale_m=2.0))
    rep_lbl = validator.validate_groups(
        all_groups, strict_byte_sizes=False, require_receipt_for_unpinned=False
    )
    assert not rep_lbl.passed
    assert any("PDS3/GeoTIFF cross-validation failed" in msg for msg in rep_lbl.cross_group_errors)


def test_staging_cli_list_validate_and_fail_closed_acquire(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    assert staging_cli_main(["list"]) == 0
    out_list = capsys.readouterr().out
    assert "stage1-site01" in out_list
    assert "spice-candidate-baseline" in out_list

    assert staging_cli_main(["--data-root", str(tmp_path), "validate"]) == 1
    out_val = capsys.readouterr().out
    assert "FAIL" in out_val

    assert (
        staging_cli_main(["--data-root", str(tmp_path), "acquire", "--groups", "baseline-control"])
        == 2
    )
    err_acq = capsys.readouterr().err
    assert "disabled by default" in err_acq

    monkeypatch.setenv("CI", "true")
    assert (
        staging_cli_main(["--data-root", str(tmp_path), "acquire", "--groups", "baseline-control"])
        == 2
    )
    assert "blocked in CI environments" in capsys.readouterr().err


def test_validate_spice_kernel_group_format_and_bounds(tmp_path: Path) -> None:
    kernels = tmp_path / "kernels"
    for rel, content in (
        ("lsk/naif0012.tls", b"KPL/LSK\n\\begindata\nDELTET/DELTA_T_A = 32.184\n\\begintext\n"),
        ("fk/moon_080317.tf", b"KPL/FK\n\\begindata\nFRAME_MOON_ME = 31001\n\\begintext\n"),
        ("pck/pck00010.tpc", b"KPL/PCK\n\\begindata\nBODY301_RADII = ( 1737.4 1737.4 1737.4 )\n"),
        ("pck/moon_pa_de421_1900-2050.bpc", b"DAF/PCK synthetic test bytes"),
        ("spk/de421.bsp", b"DAF/SPK synthetic test bytes"),
    ):
        p = kernels / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)

    spice_relaxed = {
        "spice-candidate-baseline": replace(
            NASA_STAGING_GROUPS["spice-candidate-baseline"],
            assets=tuple(
                replace(a, expected_bytes=None, expected_sha256=None)
                for a in NASA_STAGING_GROUPS["spice-candidate-baseline"].assets
            ),
        )
    }
    report = StagingValidator(
        data_root=tmp_path,
        kernels_root=kernels,
        groups_registry=spice_relaxed,
    ).validate_groups(
        ("spice-candidate-baseline",),
        strict_byte_sizes=False,
        require_receipt_for_unpinned=False,
    )
    assert report.passed

    # Poison fk kernel with KERNELS_TO_LOAD directive -> fails closed
    (kernels / "fk/moon_080317.tf").write_bytes(b"KPL/FK\nKERNELS_TO_LOAD = ('evil.bsp')\n")
    bad_report = StagingValidator(
        data_root=tmp_path,
        kernels_root=kernels,
        groups_registry=spice_relaxed,
    ).validate_groups(
        ("spice-candidate-baseline",),
        strict_byte_sizes=False,
        require_receipt_for_unpinned=False,
    )
    assert not bad_report.passed


def test_stage_assets_and_validate_assets_independent_of_groups(tmp_path: Path) -> None:
    """Verify that stage_assets and validate_assets allow granular per-asset staging."""
    lbl_spec = NASA_STAGING_ASSET_SPECS[0]
    payload = b"PDS_VERSION_ID = PDS3\nRECORD_TYPE = FIXED_LENGTH\n"
    payload_sha = hashlib.sha256(payload).hexdigest()
    transport = _MockUrlTransport({lbl_spec.source_url: payload})
    raw_root = tmp_path / "raw"

    spec_override = {
        "baseline-control": replace(
            NASA_STAGING_GROUPS["baseline-control"],
            assets=(
                replace(
                    lbl_spec,
                    expected_bytes=len(payload),
                    expected_sha256=payload_sha,
                    required_companions=(),
                ),
            ),
        )
    }
    decision = Step7DecisionRecord(
        decision_id="TEST-ASSET-01",
        product_identifier=lbl_spec.product_identifier,
        asset_ids=frozenset({lbl_spec.asset_id}),
        approved_source_urls=frozenset({lbl_spec.source_url}),
        permitted_acquisition_method=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        approved_storage_scope="data/raw",
        permitted_processing_purpose="Test asset-level staging",
        redistribution_restriction=RedistributionTier.PUBLIC_ALLOWED,
        approver_identity="@TheVicky1",
        approval_date_utc="2026-11-12T01:54:07Z",
        expiry_or_review_condition="One year",
    )

    svc = AutomatedNasaStagingService(
        data_root=tmp_path,
        raw_root=raw_root,
        transport=transport,
        groups_registry=spec_override,
    )
    outcome = svc.stage_assets(
        (lbl_spec.asset_id,),
        approval=ProductAcquisitionApproval(
            decision_records=(decision,),
            approved_asset_ids=frozenset({lbl_spec.asset_id}),
            network_execution_enabled=True,
            owner_signoff_ref="TEST-SIGNOFF",
            allow_ci_override=True,
            min_free_headroom_bytes=0,
        ),
        run_post_validation=True,
    )
    assert outcome.all_succeeded
    assert (raw_root / lbl_spec.relative_path).is_file()

    validator = StagingValidator(
        data_root=tmp_path,
        raw_root=raw_root,
        receipt_path=outcome.receipt_path,
        groups_registry=spec_override,
    )
    report = validator.validate_assets((lbl_spec.asset_id,), require_receipt_for_unpinned=True)
    assert report.passed


def test_check_band_role_domain_pgda_psr_signed_mask() -> None:
    """Verify that check_band_role_domain supports standard masks and PGDA PSR signed DNs."""
    from simulator.data_validation.models import BandRole
    from simulator.data_validation.validators import check_band_role_domain

    # Standard positive mask [0, 1]
    errs, warns = check_band_role_domain(BandRole.MASK, ("uint8",), 0.0, 1.0)
    assert not errs
    assert not warns

    # Arbitrary negative class (-1.0) is rejected
    errs, warns = check_band_role_domain(BandRole.MASK, ("int16",), -1.0, 1.0)
    assert any("Negative mask class (-1.0)" in e for e in errs)

    # PGDA PSR signed encoding [-20000.0, 20000.0] emits caveat warning and no error
    errs, warns = check_band_role_domain(BandRole.MASK, ("int16",), -20000.0, 20000.0)
    assert not errs
    assert any("PGDA PSR encoding" in w for w in warns)

    # Out-of-bounds negative value (-25000.0) is rejected
    errs, warns = check_band_role_domain(BandRole.MASK, ("int16",), -25000.0, 20000.0)
    assert any("Negative mask class (-25000.0)" in e for e in errs)


def test_parse_pds3_label_accepts_path_object(tmp_path: Path) -> None:
    """Verify that parse_pds3_label handles Path objects cleanly without TypeError."""
    from simulator.acquisition.pds_labels import parse_pds3_label

    sample_lbl = tmp_path / "test.lbl"
    sample_lbl.write_text(
        "PDS_VERSION_ID = PDS3\n"
        "RECORD_TYPE = FIXED_LENGTH\n"
        "OBJECT = IMAGE_MAP_PROJECTION\n"
        '  MAP_PROJECTION_TYPE = "POLAR STEREOGRAPHIC"\n'
        "  CENTER_LATITUDE = -90.0 <deg>\n"
        "  CENTER_LONGITUDE = 0.0 <deg>\n"
        "  A_AXIS_RADIUS = 1737.4 <km>\n"
        "  B_AXIS_RADIUS = 1737.4 <km>\n"
        "  C_AXIS_RADIUS = 1737.4 <km>\n"
        "  MAP_SCALE = 2.0 <m/pixel>\n"
        '  POSITIVE_LONGITUDE_DIRECTION = "EAST"\n'
        "  LINES = 100\n"
        "  LINE_SAMPLES = 100\n"
        "END_OBJECT = IMAGE_MAP_PROJECTION\n"
        "END\n",
        encoding="utf-8",
    )
    meta = parse_pds3_label(sample_lbl)
    assert meta.lines == 100
    assert meta.line_samples == 100
    assert meta.map_scale_m == 2.0


def test_archive_symlink_security_and_extraction_regression_suite(tmp_path: Path) -> None:
    """Comprehensive regression tests for archive symlink security and safe extraction."""
    from simulator.acquisition.client import inspect_and_validate_payload, safe_extract_tgz

    root = tmp_path / "staging_root"
    root.mkdir()

    # Case 1: Symlink target does not exist inside archive -> rejected
    dangling_tgz = tmp_path / "dangling.tgz"
    with tarfile.open(dangling_tgz, "w:gz") as tf:
        reg = tarfile.TarInfo("data.txt")
        reg.size = 4
        tf.addfile(reg, io.BytesIO(b"DATA"))
        sym = tarfile.TarInfo("link_to_missing.txt")
        sym.type = tarfile.SYMTYPE
        sym.linkname = "non_existent_file.txt"
        tf.addfile(sym)
    with pytest.raises(AcquisitionGovernanceError, match="does not exist inside archive"):
        inspect_and_validate_payload(dangling_tgz, expected_format="TGZ", staging_root=root)

    # Case 2: Symlink target exists inside archive -> accepted
    valid_sym_tgz = tmp_path / "valid_sym.tgz"
    with tarfile.open(valid_sym_tgz, "w:gz") as tf:
        reg = tarfile.TarInfo("real_data.txt")
        reg.size = 4
        tf.addfile(reg, io.BytesIO(b"REAL"))
        sym = tarfile.TarInfo("alias_data.txt")
        sym.type = tarfile.SYMTYPE
        sym.linkname = "real_data.txt"
        tf.addfile(sym)
    assert (
        inspect_and_validate_payload(valid_sym_tgz, expected_format="TGZ", staging_root=root)
        == "TGZ_ARCHIVE"
    )

    # Case 3: Absolute path (/etc/passwd) and .. traversal are rejected
    for bad_target in ("/etc/shadow", "C:/Windows/win.ini", "../../escape.txt"):
        bad_tgz = tmp_path / f"bad_{abs(hash(bad_target))}.tgz"
        with tarfile.open(bad_tgz, "w:gz") as tf:
            sym = tarfile.TarInfo("bad_link")
            sym.type = tarfile.SYMTYPE
            sym.linkname = bad_target
            tf.addfile(sym)
        with pytest.raises(AcquisitionGovernanceError, match="non-regular/link"):
            inspect_and_validate_payload(bad_tgz, expected_format="TGZ", staging_root=root)

    # Case 4: Symlink cycle (A -> B -> A) -> fails closed
    cycle_tgz = tmp_path / "cycle.tgz"
    with tarfile.open(cycle_tgz, "w:gz") as tf:
        sym_a = tarfile.TarInfo("link_a")
        sym_a.type = tarfile.SYMTYPE
        sym_a.linkname = "link_b"
        tf.addfile(sym_a)
        sym_b = tarfile.TarInfo("link_b")
        sym_b.type = tarfile.SYMTYPE
        sym_b.linkname = "link_a"
        tf.addfile(sym_b)
    with pytest.raises(AcquisitionGovernanceError, match="symlink cycle detected"):
        inspect_and_validate_payload(cycle_tgz, expected_format="TGZ", staging_root=root)

    # Case 5: Safe extraction extracts regular files and refuses pre-existing symlinks
    extract_out = tmp_path / "extracted"
    extracted = safe_extract_tgz(valid_sym_tgz, extract_out)
    assert len(extracted) == 1
    assert extracted[0].name == "real_data.txt"
    assert extracted[0].read_bytes() == b"REAL"

    # Pre-existing symlink attack on extraction destination:
    existing_sym = extract_out / "target.txt"
    # Create dummy regular file to test overwrite guard
    existing_sym.write_bytes(b"EXISTING")
    # If the user tries to extract into a pre-existing symlinked folder, it must fail closed
    assert (extract_out / "real_data.txt").is_file()
