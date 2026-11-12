"""Auditable, fail-closed NASA staging workflow, manifest registry, and pre-pipeline validator."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np

from simulator.acquisition.client import (
    AcquisitionReceipt,
    AcquisitionRequest,
    ChecksumVerificationMode,
    ControlledNasaDownloader,
    HttpTransport,
    UrllibHttpTransport,
    inspect_and_validate_payload,
)
from simulator.acquisition.guards import AcquisitionGovernanceError, validate_acquisition_url
from simulator.acquisition.pds_labels import PdsLabelError, cross_validate_pds_label_with_geotiff
from simulator.acquisition.readiness import (
    BASELINE_CONTROL_SAMPLE_EXPECTATIONS,
    STAGE_1_SITE01_EXPECTATIONS,
    STAGE_2_PGDA90_80M_EXPECTATIONS,
    STAGE_3_PGDA90_240M_EXPECTATIONS,
    default_data_root,
    resolve_contained_path,
)
from simulator.data_validation.compatibility import (
    MultiscaleOverlapStatus,
    validate_multiscale_overlap,
)
from simulator.data_validation.inspector import RasterInspectionError, inspect_raster
from simulator.data_validation.integrity import sha256_file
from simulator.data_validation.manifests import OriginClass, RedistributionTier
from simulator.data_validation.models import BandRole, PixelRegistration, RasterMetadata
from simulator.data_validation.validators import check_band_role_domain, check_band_role_dtype
from simulator.ephemeris.manifests import KernelRole, max_bytes_for_role
from simulator.geodesy import GeodesyError, parse_lunar_polar_stereographic_crs
from simulator.terrain_adapter.real_store import (
    EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS,
    NASA_LUNAR_PRODUCT_CATALOG,
    validate_product_governance,
)

STAGING_RECEIPT_SCHEMA_VERSION = "aurora.staging_receipt.v1"
STAGING_SOFTWARE_VERSION = "aurora-simulator/0.3.0"
MAX_STAGING_RECEIPT_BYTES = 1_048_576
DEFAULT_DISK_HEADROOM_BYTES = 512 * 1024 * 1024


class StagingBucket(str, Enum):
    """Target local root under the ignored data/ workspace."""

    RAW = "raw"
    KERNELS = "kernels"


class AutomationMode(str, Enum):
    """Whether an asset can be downloaded automatically or needs manual action."""

    AUTOMATED_DIRECT_HTTPS = "AUTOMATED_DIRECT_HTTPS"
    MANUAL_PARAMETERIZATION_REQUIRED = "MANUAL_PARAMETERIZATION_REQUIRED"
    BLOCKED_OR_MANUAL_REVIEW_ONLY = "BLOCKED_OR_MANUAL_REVIEW_ONLY"


class GovernanceApprovalState(str, Enum):
    """Static governance posture for a cataloged NASA asset."""

    APPROVED_PUBLIC = "APPROVED_PUBLIC"
    APPROVED_PRIVATE_RESEARCH_ONLY = "APPROVED_PRIVATE_RESEARCH_ONLY"
    DEFERRED_PENDING_GATE_G4 = "DEFERRED_PENDING_GATE_G4"
    CONDITIONAL_BLOCKED_PENDING_OWNER_REVIEW = "CONDITIONAL_BLOCKED_PENDING_OWNER_REVIEW"
    EXCLUDED_REJECTED = "EXCLUDED_REJECTED"


class ChecksumAuthority(str, Enum):
    """Integrity authority documented for an asset."""

    UPSTREAM_PINNED = "UPSTREAM_PINNED"
    G0_OBSERVED_DUAL_FETCH = "G0_OBSERVED_DUAL_FETCH"
    UPSTREAM_MD5_BRIDGE_DUAL_FETCH = "UPSTREAM_MD5_BRIDGE_DUAL_FETCH"
    LOCALLY_COMPUTED_DUAL_FETCH = "LOCALLY_COMPUTED_DUAL_FETCH"


class PayloadKind(str, Enum):
    """Scientific and container semantics used for pre-pipeline validation."""

    GEOTIFF_DEM = "GEOTIFF_DEM"
    GEOTIFF_COMPANION = "GEOTIFF_COMPANION"
    GEOTIFF_MASK = "GEOTIFF_MASK"
    PDS3_LABEL = "PDS3_LABEL"
    TGZ_ARCHIVE = "TGZ_ARCHIVE"
    SPICE_TEXT_KERNEL = "SPICE_TEXT_KERNEL"
    SPICE_BINARY_KERNEL = "SPICE_BINARY_KERNEL"


class StagingValidationError(RuntimeError):
    """Raised when pre-pipeline staged NASA data fails completeness or scientific checks."""


@dataclass(frozen=True)
class StagedAssetSpec:
    """Authoritative metadata, governance, verification, and layout contract for one staged file."""

    asset_id: str
    group_id: str
    product_identifier: str
    product_version: str
    relative_path: str
    staging_bucket: StagingBucket
    source_url: str
    origin_class: OriginClass
    redistribution_tier: RedistributionTier
    payload_kind: PayloadKind
    band_role: BandRole
    expected_bytes: int | None
    expected_sha256: str | None
    checksum_authority: ChecksumAuthority
    alternative_verification: str
    automation_mode: AutomationMode
    governance_state: GovernanceApprovalState
    required_companions: tuple[str, ...] = ()
    depends_on_groups: tuple[str, ...] = ()
    expected_dimensions: tuple[int, int] | None = None
    nominal_resolution_m: float | None = None
    expected_format: str | None = None
    kernel_role: KernelRole | None = None
    allow_conditional_zenodo: bool = False
    excluded_reason: str | None = None
    md5_bridge_url: str | None = None
    upstream_md5_filename: str | None = None

    @property
    def is_raster_tiff(self) -> bool:
        return self.payload_kind in {
            PayloadKind.GEOTIFF_DEM,
            PayloadKind.GEOTIFF_COMPANION,
            PayloadKind.GEOTIFF_MASK,
        }


@dataclass(frozen=True)
class StagingGroupSpec:
    """Logical staging unit corresponding to a verification gate, tier, or kernel baseline."""

    group_id: str
    title: str
    staging_bucket: StagingBucket
    assets: tuple[StagedAssetSpec, ...]
    depends_on_groups: tuple[str, ...] = ()
    tier_order: int | None = None
    primary_dem_relative_path: str | None = None
    primary_label_pair: tuple[str, str] | None = None
    companion_alignment_target: str | None = None


_ISO_DATE_PREFIX_RE = re.compile(r"(20\d{2}-\d{2}-\d{2}(?:[T ][0-9:.+-Z]+)?)")


def _parse_iso_datetime_utc(raw: str, *, field_name: str) -> datetime:
    cleaned = raw.strip()
    if not cleaned:
        raise AcquisitionGovernanceError(f"Step-7 decision record missing '{field_name}'.")
    try:
        if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
            parsed_date = date.fromisoformat(cleaned)
            return datetime(parsed_date.year, parsed_date.month, parsed_date.day, tzinfo=UTC)
        normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
        parsed = datetime.fromisoformat(normalized)
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except ValueError as error:
        raise AcquisitionGovernanceError(
            f"Step-7 decision record invalid ISO-8601 '{field_name}': {raw!r}."
        ) from error


@dataclass(frozen=True)
class Step7DecisionRecord:
    """Durable Step-7 Project Owner authorization record scoped to exact product & assets."""

    decision_id: str
    product_identifier: str
    asset_ids: frozenset[str]
    approved_source_urls: frozenset[str]
    permitted_acquisition_method: AutomationMode
    approved_storage_scope: str
    permitted_processing_purpose: str
    redistribution_restriction: RedistributionTier
    approver_identity: str
    approval_date_utc: str
    expiry_or_review_condition: str

    def __post_init__(self) -> None:
        required_text = {
            "decision_id": self.decision_id,
            "product_identifier": self.product_identifier,
            "approved_storage_scope": self.approved_storage_scope,
            "permitted_processing_purpose": self.permitted_processing_purpose,
            "approver_identity": self.approver_identity,
            "approval_date_utc": self.approval_date_utc,
            "expiry_or_review_condition": self.expiry_or_review_condition,
        }
        for fname, fval in required_text.items():
            if not str(fval).strip():
                raise AcquisitionGovernanceError(
                    f"Step-7 decision record missing mandatory field '{fname}'."
                )
        if not self.asset_ids or any(not str(a).strip() for a in self.asset_ids):
            raise AcquisitionGovernanceError(
                f"Step-7 decision '{self.decision_id}' must list exact non-empty asset_ids."
            )
        if not self.approved_source_urls or any(
            not str(u).strip() for u in self.approved_source_urls
        ):
            raise AcquisitionGovernanceError(
                f"Step-7 decision '{self.decision_id}' must specify approved_source_urls."
            )
        _parse_iso_datetime_utc(self.approval_date_utc, field_name="approval_date_utc")

    def validate_for_asset(
        self, spec: StagedAssetSpec, *, now_utc: datetime | None = None
    ) -> tuple[bool, str]:
        if spec.product_identifier != self.product_identifier:
            return (
                False,
                f"Decision '{self.decision_id}' product "
                f"'{self.product_identifier}' != '{spec.product_identifier}'.",
            )
        if spec.asset_id not in self.asset_ids:
            return (
                False,
                f"Asset '{spec.asset_id}' not explicitly authorized "
                f"in Step-7 decision '{self.decision_id}'.",
            )
        if not any(
            spec.source_url == pat or (pat.endswith("/") and spec.source_url.startswith(pat))
            for pat in self.approved_source_urls
        ):
            return (
                False,
                f"Source URL '{spec.source_url}' rejected by Step-7 decision '{self.decision_id}'.",
            )
        if spec.automation_mode is not self.permitted_acquisition_method:
            return (
                False,
                f"Acquisition method '{spec.automation_mode.value}' "
                f"not permitted by decision '{self.decision_id}'.",
            )
        expected_scope = f"data/{spec.staging_bucket.value}"
        if self.approved_storage_scope.strip().rstrip("/").lower() not in {
            expected_scope,
            spec.staging_bucket.value,
        }:
            return (
                False,
                f"Storage scope '{self.approved_storage_scope}' "
                f"does not authorize '{expected_scope}'.",
            )
        if (
            spec.redistribution_tier
            in {RedistributionTier.PRIVATE_RESEARCH_ONLY, RedistributionTier.CONDITIONAL}
            and self.redistribution_restriction is RedistributionTier.PUBLIC_ALLOWED
        ) or self.redistribution_restriction is RedistributionTier.BLOCKED:
            return (
                False,
                f"Decision '{self.decision_id}' redistribution restriction "
                f"'{self.redistribution_restriction.value}' "
                f"conflicts with '{spec.redistribution_tier.value}'.",
            )
        match = _ISO_DATE_PREFIX_RE.search(self.expiry_or_review_condition)
        if match and "expires" in self.expiry_or_review_condition.lower():
            exp_dt = _parse_iso_datetime_utc(
                match.group(1), field_name="expiry_or_review_condition"
            )
            current = datetime.now(UTC) if now_utc is None else now_utc
            # Date-only expiry (YYYY-MM-DD) remains valid through the end of that UTC day.
            if len(match.group(1)) == 10:
                exp_dt = exp_dt.replace(hour=23, minute=59, second=59)
            if current > exp_dt:
                return (
                    False,
                    f"Step-7 decision '{self.decision_id}' expired at {exp_dt.isoformat()}.",
                )
        return True, "Authorized by Step-7 decision record."


def _load_step7_decision_records(decision_file: Path) -> tuple[Step7DecisionRecord, ...]:
    if not decision_file.is_file():
        raise AcquisitionGovernanceError(f"Step-7 decision file not found: '{decision_file}'.")
    raw = json.loads(decision_file.read_text(encoding="utf-8"))
    items = raw.get("decisions", []) if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not items:
        raise AcquisitionGovernanceError("Step-7 decision file must contain a non-empty list.")
    records: list[Step7DecisionRecord] = []
    for entry in items:
        if not isinstance(entry, dict):
            raise AcquisitionGovernanceError("Invalid Step-7 decision entry object.")
        records.append(
            Step7DecisionRecord(
                decision_id=str(entry.get("decision_id", "")),
                product_identifier=str(entry.get("product_identifier", "")),
                asset_ids=frozenset(str(x) for x in entry.get("asset_ids", ())),
                approved_source_urls=frozenset(
                    str(x) for x in entry.get("approved_source_urls", ())
                ),
                permitted_acquisition_method=AutomationMode(
                    str(entry.get("permitted_acquisition_method", ""))
                ),
                approved_storage_scope=str(entry.get("approved_storage_scope", "")),
                permitted_processing_purpose=str(entry.get("permitted_processing_purpose", "")),
                redistribution_restriction=RedistributionTier(
                    str(entry.get("redistribution_restriction", ""))
                ),
                approver_identity=str(entry.get("approver_identity", "")),
                approval_date_utc=str(entry.get("approval_date_utc", "")),
                expiry_or_review_condition=str(entry.get("expiry_or_review_condition", "")),
            )
        )
    return tuple(records)


@dataclass(frozen=True)
class ProductAcquisitionApproval:
    """Explicit Step-7 owner approval required before any network download is permitted.

    All approvals default to empty/disabled so downloads fail closed until
    explicitly enabled by complete per-asset Step-7 decision records outside CI.
    """

    decision_records: tuple[Step7DecisionRecord, ...] = ()
    approved_product_identifiers: frozenset[str] = field(default_factory=frozenset)
    approved_asset_ids: frozenset[str] = field(default_factory=frozenset)
    network_execution_enabled: bool = False
    owner_signoff_ref: str = ""
    allow_conditional_zenodo: bool = False
    allow_conditional_pgda_roi: bool = False
    allow_deferred_spice_kernels: bool = False
    overwrite_corrupt: bool = False
    min_free_headroom_bytes: int = DEFAULT_DISK_HEADROOM_BYTES
    allow_ci_override: bool = False

    def matching_decision_for_asset(self, spec: StagedAssetSpec) -> Step7DecisionRecord | None:
        for record in self.decision_records:
            ok, _ = record.validate_for_asset(spec)
            if ok:
                return record
        return None

    def is_asset_approved(self, spec: StagedAssetSpec) -> tuple[bool, str]:
        """Return whether automated acquisition of ``spec`` is explicitly authorized."""
        if not self.network_execution_enabled:
            return (
                False,
                "Network execution is disabled by default (network_execution_enabled=False).",
            )
        if spec.governance_state is GovernanceApprovalState.EXCLUDED_REJECTED:
            return False, spec.excluded_reason or "Product is excluded by governance policy."
        norm_pid = re.sub(r"[^A-Z0-9]+", "-", spec.product_identifier.strip().upper()).strip("-")
        for blocked in EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS:
            b_norm = re.sub(r"[^A-Z0-9]+", "-", blocked).strip("-")
            if blocked in spec.product_identifier.upper() or b_norm in norm_pid:
                return (
                    False,
                    f"Product '{spec.product_identifier}' is blocked by exclusion policy.",
                )
        if spec.automation_mode is not AutomationMode.AUTOMATED_DIRECT_HTTPS:
            return (
                False,
                f"Asset '{spec.asset_id}' requires '{spec.automation_mode.value}' before download.",
            )
        if (
            spec.governance_state
            is GovernanceApprovalState.CONDITIONAL_BLOCKED_PENDING_OWNER_REVIEW
        ):
            if spec.allow_conditional_zenodo:
                if not self.allow_conditional_zenodo:
                    return (
                        False,
                        f"Conditional dataset '{spec.product_identifier}' "
                        "blocked pending G2-OQ-003.",
                    )
            elif not self.allow_conditional_pgda_roi:
                return (
                    False,
                    f"Conditional ancillary asset '{spec.product_identifier}' ({spec.asset_id}) "
                    "blocked pending explicit conditional ROI owner review.",
                )
        if spec.governance_state is GovernanceApprovalState.DEFERRED_PENDING_GATE_G4:
            if not self.allow_deferred_spice_kernels:
                return (
                    False,
                    f"SPICE kernel '{spec.asset_id}' deferred to Gate G4 under G2-DEC-011.",
                )
        if not self.decision_records:
            return (
                False,
                "Missing durable Step-7 decision_records; bare owner_signoff_ref or product IDs "
                "cannot authorize NASA downloads.",
            )
        matched = self.matching_decision_for_asset(spec)
        if matched is None:
            reasons = [
                msg
                for rec in self.decision_records
                for ok, msg in (rec.validate_for_asset(spec),)
                if not ok
            ]
            detail = reasons[0] if reasons else "No matching Step-7 decision record."
            return (
                False,
                f"Asset '{spec.asset_id}' ({spec.product_identifier}) "
                f"lacks Step-7 approval: {detail}",
            )
        if self.approved_product_identifiers and (
            spec.product_identifier not in self.approved_product_identifiers
        ):
            return (
                False,
                f"Product '{spec.product_identifier}' omitted from approved_product_identifiers.",
            )
        if self.approved_asset_ids and spec.asset_id not in self.approved_asset_ids:
            return (
                False,
                f"Asset '{spec.asset_id}' omitted from approved_asset_ids.",
            )
        return True, f"Approved under {matched.decision_id}."


@dataclass(frozen=True)
class AssetAcquisitionOutcome:
    """Auditable outcome for a single asset during automated staging."""

    asset_id: str
    product_identifier: str
    relative_path: str
    staging_bucket: StagingBucket
    status: str  # DOWNLOADED_AND_VERIFIED | SKIPPED_ALREADY_VERIFIED | BLOCKED | FAILED
    sha256_hex: str | None = None
    total_bytes: int | None = None
    checksum_mode: str | None = None
    dual_fetch_verified: bool = False
    redistribution_tier: str | None = None
    signature: str | None = None
    detail: str = ""


@dataclass(frozen=True)
class GroupAcquisitionOutcome:
    """Summary of automated staging execution across one or more groups."""

    group_ids: tuple[str, ...]
    outcomes: tuple[AssetAcquisitionOutcome, ...]
    receipt_path: Path | None = None

    @property
    def all_succeeded(self) -> bool:
        return all(
            item.status in {"DOWNLOADED_AND_VERIFIED", "SKIPPED_ALREADY_VERIFIED"}
            for item in self.outcomes
        )


@dataclass(frozen=True)
class AssetValidationResult:
    """Pre-pipeline verification result for a single staged file."""

    asset_id: str
    group_id: str
    product_identifier: str
    relative_path: str
    passed: bool
    checks_passed: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    observed_bytes: int | None = None
    observed_sha256: str | None = None
    metadata: RasterMetadata | None = None


@dataclass(frozen=True)
class StagingValidationReport:
    """Complete pre-pipeline verification summary returned by ``StagingValidator``."""

    group_ids: tuple[str, ...]
    passed: bool
    asset_results: tuple[AssetValidationResult, ...]
    cross_group_errors: tuple[str, ...] = ()
    cross_group_warnings: tuple[str, ...] = ()

    def summary_lines(self) -> list[str]:
        """Return deterministic human-readable lines for CLI output and exception messages."""
        group_label = ", ".join(self.group_ids) if self.group_ids else "custom-assets"
        lines = [f"Staging validation ({group_label}): {'PASS' if self.passed else 'FAIL'}"]
        for item in self.asset_results:
            state = "PASS" if item.passed else "FAIL"
            lines.append(
                f"  [{state}] {item.asset_id} ({item.relative_path})"
                + (f": {'; '.join(item.errors)}" if item.errors else "")
            )
        for err in self.cross_group_errors:
            lines.append(f"  [CROSS-GROUP FAIL] {err}")
        for warn in self.cross_group_warnings:
            lines.append(f"  [CROSS-GROUP WARN] {warn}")
        return lines


_SITE01_BASE = "https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01"
_PGDA90_BASE = "https://pgda.gsfc.nasa.gov/data/LOLA_20mpp"
_NAC_BASE = "https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/SHACKRDGE02"
_PGDA69_BASE = "https://pgda.gsfc.nasa.gov/data/MoonIllumination"
_NAIF_BASE = "https://naif.jpl.nasa.gov/pub/naif/generic_kernels"

_SITE01_COMPANION_PATHS = (
    "lola/site01/Site01_final_adj_5mpp_surf.tif",
    "lola/site01/Site01_final_adj_5mpp_ldec.tif",
    "lola/site01/Site01_final_adj_5mpp_toterr.tif",
    "lola/site01/Site01_final_adj_5mpp_slp.tif",
    "lola/site01/Site01_final_adj_5mpp_slperr.tif",
    "lola/site01/Site01_ROIs.tgz",
)

_PGDA90_80M_PATHS = (
    "lola/pgda90/LDEM_80S_80MPP_ADJ.TIF",
    "lola/pgda90/LDEC_80S_80MPP_ADJ.TIF",
    "lola/pgda90/LDEM_80S_80MPP_ADJ_EFFRES.TIF",
    "lola/pgda90/LDEM_80S_80MPP_ADJ_ERR.TIF",
)

_PGDA90_240M_PATHS = (
    "lola/pgda90/LDEM_60S_240MPP_ADJ.TIF",
    "lola/pgda90/LDEM_60S_240MPP_ADJ_EFFRES.TIF",
    "lola/pgda90/LDEM_60S_240MPP_ADJ_ERR.TIF",
)

_DUAL_FETCH_ALT_CHECK = (
    "Upstream HTTP directory publishes no SHA-256 checksum; enforce HTTPS allowlist, exact HTTP "
    "byte-length match, dual-fetch SHA-256 stability across independent fetches, magic/GeoTIFF/TGZ "
    "signature verification, and full block/header decode."
)

BASELINE_CONTROL_ASSETS: tuple[StagedAssetSpec, ...] = (
    StagedAssetSpec(
        asset_id="control-nac-dtm-lbl",
        group_id="baseline-control",
        product_identifier=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[0].product_identifier,
        product_version="LRO-L-LROC-5-RDR-V1.0 (LROLRC_2001)",
        relative_path=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[0].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_NAC_BASE}/NAC_DTM_SHACKRDGE02.LBL",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        payload_kind=PayloadKind.PDS3_LABEL,
        band_role=BandRole.UNSPECIFIED,
        expected_bytes=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[0].expected_bytes,
        expected_sha256=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[0].expected_sha256,
        checksum_authority=ChecksumAuthority.UPSTREAM_PINNED,
        alternative_verification="Matched against PDS LROC RDR SHA-256 and GeoTIFF companion.",
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PUBLIC,
        required_companions=(BASELINE_CONTROL_SAMPLE_EXPECTATIONS[1].relative_path,),
        expected_format="PDS3_LBL",
    ),
    StagedAssetSpec(
        asset_id="control-nac-dtm-tif",
        group_id="baseline-control",
        product_identifier=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[1].product_identifier,
        product_version="LRO-L-LROC-5-RDR-V1.0 (LROLRC_2001)",
        relative_path=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[1].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_NAC_BASE}/NAC_DTM_SHACKRDGE02.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        payload_kind=PayloadKind.GEOTIFF_DEM,
        band_role=BandRole.ELEVATION,
        expected_bytes=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[1].expected_bytes,
        expected_sha256=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[1].expected_sha256,
        checksum_authority=ChecksumAuthority.UPSTREAM_PINNED,
        alternative_verification="Matched against PDS LROC RDR SHA-256 and PDS3 .LBL header.",
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PUBLIC,
        required_companions=(BASELINE_CONTROL_SAMPLE_EXPECTATIONS[0].relative_path,),
        expected_dimensions=(1754, 1434),
        nominal_resolution_m=2.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="control-pgda69-lpsr",
        group_id="baseline-control",
        product_identifier=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[2].product_identifier,
        product_version="201608 (PGDA COG 2025-03-20 release)",
        relative_path=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[2].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA69_BASE}/LPSR_85S_060M_201608.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_MASK,
        band_role=BandRole.MASK,
        expected_bytes=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[2].expected_bytes,
        expected_sha256=BASELINE_CONTROL_SAMPLE_EXPECTATIONS[2].expected_sha256,
        checksum_authority=ChecksumAuthority.G0_OBSERVED_DUAL_FETCH,
        alternative_verification=(
            "G0-observed SHA-256 baseline (PGDA publishes no upstream checksum) verified with "
            "dual-fetch stability, GeoTIFF int16 nodata (-32768), and MOON_ME CRS check."
        ),
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        expected_dimensions=(5058, 5058),
        nominal_resolution_m=60.0,
        expected_format="GEOTIFF",
    ),
)


def _site01_companions_excluding(rel_path: str) -> tuple[str, ...]:
    return tuple(item for item in _SITE01_COMPANION_PATHS if item != rel_path)


STAGE_1_SITE01_ASSETS: tuple[StagedAssetSpec, ...] = (
    StagedAssetSpec(
        asset_id="stage1-site01-surf",
        group_id="stage1-site01",
        product_identifier=STAGE_1_SITE01_EXPECTATIONS[0].product_identifier,
        product_version="final_adj (PGDA HTTP Last-Modified 2020-06-05T18:39:35Z)",
        relative_path=STAGE_1_SITE01_EXPECTATIONS[0].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_SITE01_BASE}/Site01_final_adj_5mpp_surf.tif",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_DEM,
        band_role=BandRole.ELEVATION,
        expected_bytes=STAGE_1_SITE01_EXPECTATIONS[0].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=_site01_companions_excluding(
            STAGE_1_SITE01_EXPECTATIONS[0].relative_path
        ),
        depends_on_groups=("stage2-pgda90-80m", "stage3-pgda90-240m"),
        expected_dimensions=(3200, 3200),
        nominal_resolution_m=5.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage1-site01-ldec",
        group_id="stage1-site01",
        product_identifier=STAGE_1_SITE01_EXPECTATIONS[1].product_identifier,
        product_version="final_adj (PGDA HTTP Last-Modified 2020-06-05T18:39:35Z)",
        relative_path=STAGE_1_SITE01_EXPECTATIONS[1].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_SITE01_BASE}/Site01_final_adj_5mpp_ldec.tif",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.LDEC,
        expected_bytes=STAGE_1_SITE01_EXPECTATIONS[1].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/site01/Site01_final_adj_5mpp_surf.tif",),
        depends_on_groups=("stage2-pgda90-80m", "stage3-pgda90-240m"),
        expected_dimensions=(3200, 3200),
        nominal_resolution_m=5.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage1-site01-toterr",
        group_id="stage1-site01",
        product_identifier=STAGE_1_SITE01_EXPECTATIONS[2].product_identifier,
        product_version="final_adj (PGDA HTTP Last-Modified 2020-06-05T18:39:35Z)",
        relative_path=STAGE_1_SITE01_EXPECTATIONS[2].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_SITE01_BASE}/Site01_final_adj_5mpp_toterr.tif",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.UNCERTAINTY,
        expected_bytes=STAGE_1_SITE01_EXPECTATIONS[2].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/site01/Site01_final_adj_5mpp_surf.tif",),
        depends_on_groups=("stage2-pgda90-80m", "stage3-pgda90-240m"),
        expected_dimensions=(3200, 3200),
        nominal_resolution_m=5.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage1-site01-slp",
        group_id="stage1-site01",
        product_identifier=STAGE_1_SITE01_EXPECTATIONS[3].product_identifier,
        product_version="final_adj (PGDA HTTP Last-Modified 2020-06-05T18:39:35Z)",
        relative_path=STAGE_1_SITE01_EXPECTATIONS[3].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_SITE01_BASE}/Site01_final_adj_5mpp_slp.tif",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.SLOPE,
        expected_bytes=STAGE_1_SITE01_EXPECTATIONS[3].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/site01/Site01_final_adj_5mpp_surf.tif",),
        depends_on_groups=("stage2-pgda90-80m", "stage3-pgda90-240m"),
        expected_dimensions=(3200, 3200),
        nominal_resolution_m=5.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage1-site01-slperr",
        group_id="stage1-site01",
        product_identifier=STAGE_1_SITE01_EXPECTATIONS[4].product_identifier,
        product_version="final_adj (PGDA HTTP Last-Modified 2020-06-05T18:39:35Z)",
        relative_path=STAGE_1_SITE01_EXPECTATIONS[4].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_SITE01_BASE}/Site01_final_adj_5mpp_slperr.tif",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.UNCERTAINTY,
        expected_bytes=STAGE_1_SITE01_EXPECTATIONS[4].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/site01/Site01_final_adj_5mpp_surf.tif",),
        depends_on_groups=("stage2-pgda90-80m", "stage3-pgda90-240m"),
        expected_dimensions=(3200, 3200),
        nominal_resolution_m=5.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage1-site01-rois",
        group_id="stage1-site01",
        product_identifier=STAGE_1_SITE01_EXPECTATIONS[5].product_identifier,
        product_version="final_adj ROI shapefile bundle (PGDA HTTP 2020-06-05)",
        relative_path=STAGE_1_SITE01_EXPECTATIONS[5].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_SITE01_BASE}/Site01_ROIs.tgz",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=STAGE_1_SITE01_EXPECTATIONS[5].redistribution_tier,
        payload_kind=PayloadKind.TGZ_ARCHIVE,
        band_role=BandRole.UNSPECIFIED,
        expected_bytes=STAGE_1_SITE01_EXPECTATIONS[5].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=(
            "Exact 2,934 B match, dual-fetch SHA-256 stability, gzip CRC and tar member safety."
        ),
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.CONDITIONAL_BLOCKED_PENDING_OWNER_REVIEW,
        required_companions=("lola/site01/Site01_final_adj_5mpp_surf.tif",),
        depends_on_groups=("stage2-pgda90-80m", "stage3-pgda90-240m"),
        expected_format="TGZ",
    ),
)

STAGE_2_PGDA90_80M_ASSETS: tuple[StagedAssetSpec, ...] = (
    StagedAssetSpec(
        asset_id="stage2-pgda90-80m-ldem",
        group_id="stage2-pgda90-80m",
        product_identifier=STAGE_2_PGDA90_80M_EXPECTATIONS[0].product_identifier,
        product_version="ADJ 2023-06/2023-07 BigTIFF COG (no upstream semantic tag)",
        relative_path=STAGE_2_PGDA90_80M_EXPECTATIONS[0].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA90_BASE}/LDEM_80S_80MPP_ADJ.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_DEM,
        band_role=BandRole.ELEVATION,
        expected_bytes=STAGE_2_PGDA90_80M_EXPECTATIONS[0].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=_PGDA90_80M_PATHS[1:],
        depends_on_groups=("stage3-pgda90-240m",),
        expected_dimensions=(7600, 7600),
        nominal_resolution_m=80.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage2-pgda90-80m-ldec",
        group_id="stage2-pgda90-80m",
        product_identifier=STAGE_2_PGDA90_80M_EXPECTATIONS[1].product_identifier,
        product_version="ADJ 2023-06/2023-07 BigTIFF COG (no upstream semantic tag)",
        relative_path=STAGE_2_PGDA90_80M_EXPECTATIONS[1].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA90_BASE}/LDEC_80S_80MPP_ADJ.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.LDEC,
        expected_bytes=STAGE_2_PGDA90_80M_EXPECTATIONS[1].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/pgda90/LDEM_80S_80MPP_ADJ.TIF",),
        depends_on_groups=("stage3-pgda90-240m",),
        expected_dimensions=(7600, 7600),
        nominal_resolution_m=80.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage2-pgda90-80m-effres",
        group_id="stage2-pgda90-80m",
        product_identifier=STAGE_2_PGDA90_80M_EXPECTATIONS[2].product_identifier,
        product_version="ADJ 2023-06/2023-07 BigTIFF COG (no upstream semantic tag)",
        relative_path=STAGE_2_PGDA90_80M_EXPECTATIONS[2].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA90_BASE}/LDEM_80S_80MPP_ADJ_EFFRES.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.EFFRES,
        expected_bytes=STAGE_2_PGDA90_80M_EXPECTATIONS[2].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/pgda90/LDEM_80S_80MPP_ADJ.TIF",),
        depends_on_groups=("stage3-pgda90-240m",),
        expected_dimensions=(7600, 7600),
        nominal_resolution_m=80.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage2-pgda90-80m-err",
        group_id="stage2-pgda90-80m",
        product_identifier=STAGE_2_PGDA90_80M_EXPECTATIONS[3].product_identifier,
        product_version="ADJ 2023-06/2023-07 BigTIFF COG (no upstream semantic tag)",
        relative_path=STAGE_2_PGDA90_80M_EXPECTATIONS[3].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA90_BASE}/LDEM_80S_80MPP_ADJ_ERR.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.UNCERTAINTY,
        expected_bytes=STAGE_2_PGDA90_80M_EXPECTATIONS[3].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/pgda90/LDEM_80S_80MPP_ADJ.TIF",),
        depends_on_groups=("stage3-pgda90-240m",),
        expected_dimensions=(7600, 7600),
        nominal_resolution_m=80.0,
        expected_format="GEOTIFF",
    ),
)

STAGE_3_PGDA90_240M_ASSETS: tuple[StagedAssetSpec, ...] = (
    StagedAssetSpec(
        asset_id="stage3-pgda90-240m-ldem",
        group_id="stage3-pgda90-240m",
        product_identifier=STAGE_3_PGDA90_240M_EXPECTATIONS[0].product_identifier,
        product_version="ADJ 2023-06/2023-07 BigTIFF COG (no upstream semantic tag)",
        relative_path=STAGE_3_PGDA90_240M_EXPECTATIONS[0].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA90_BASE}/LDEM_60S_240MPP_ADJ.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_DEM,
        band_role=BandRole.ELEVATION,
        expected_bytes=STAGE_3_PGDA90_240M_EXPECTATIONS[0].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=_PGDA90_240M_PATHS[1:],
        expected_dimensions=(7760, 7760),
        nominal_resolution_m=240.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage3-pgda90-240m-effres",
        group_id="stage3-pgda90-240m",
        product_identifier=STAGE_3_PGDA90_240M_EXPECTATIONS[1].product_identifier,
        product_version="ADJ 2023-06/2023-07 BigTIFF COG (no upstream semantic tag)",
        relative_path=STAGE_3_PGDA90_240M_EXPECTATIONS[1].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA90_BASE}/LDEM_60S_240MPP_ADJ_EFFRES.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.EFFRES,
        expected_bytes=STAGE_3_PGDA90_240M_EXPECTATIONS[1].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/pgda90/LDEM_60S_240MPP_ADJ.TIF",),
        expected_dimensions=(7760, 7760),
        nominal_resolution_m=240.0,
        expected_format="GEOTIFF",
    ),
    StagedAssetSpec(
        asset_id="stage3-pgda90-240m-err",
        group_id="stage3-pgda90-240m",
        product_identifier=STAGE_3_PGDA90_240M_EXPECTATIONS[2].product_identifier,
        product_version="ADJ 2023-06/2023-07 BigTIFF COG (no upstream semantic tag)",
        relative_path=STAGE_3_PGDA90_240M_EXPECTATIONS[2].relative_path,
        staging_bucket=StagingBucket.RAW,
        source_url=f"{_PGDA90_BASE}/LDEM_60S_240MPP_ADJ_ERR.TIF",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        payload_kind=PayloadKind.GEOTIFF_COMPANION,
        band_role=BandRole.UNCERTAINTY,
        expected_bytes=STAGE_3_PGDA90_240M_EXPECTATIONS[2].expected_bytes,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=_DUAL_FETCH_ALT_CHECK,
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.APPROVED_PRIVATE_RESEARCH_ONLY,
        required_companions=("lola/pgda90/LDEM_60S_240MPP_ADJ.TIF",),
        expected_dimensions=(7760, 7760),
        nominal_resolution_m=240.0,
        expected_format="GEOTIFF",
    ),
)

SPICE_CANDIDATE_BASELINE_ASSETS: tuple[StagedAssetSpec, ...] = (
    StagedAssetSpec(
        asset_id="spice-lsk-naif0012",
        group_id="spice-candidate-baseline",
        product_identifier="SPICE-NAIF0012",
        product_version="naif0012 (generic LSK)",
        relative_path="lsk/naif0012.tls",
        staging_bucket=StagingBucket.KERNELS,
        source_url=f"{_NAIF_BASE}/lsk/naif0012.tls",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        payload_kind=PayloadKind.SPICE_TEXT_KERNEL,
        band_role=BandRole.UNSPECIFIED,
        expected_bytes=5_257,
        expected_sha256="678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b",
        checksum_authority=ChecksumAuthority.UPSTREAM_PINNED,
        alternative_verification="Pinned SHA-256 + KPL/LSK header + no KERNELS_TO_LOAD directive.",
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.DEFERRED_PENDING_GATE_G4,
        expected_format="SPICE_TEXT",
        kernel_role="LSK",
    ),
    StagedAssetSpec(
        asset_id="spice-fk-moon-080317",
        group_id="spice-candidate-baseline",
        product_identifier="SPICE-MOON-FK",
        product_version="moon_080317 (generic lunar FK)",
        relative_path="fk/moon_080317.tf",
        staging_bucket=StagingBucket.KERNELS,
        source_url=f"{_NAIF_BASE}/fk/satellites/moon_080317.tf",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        payload_kind=PayloadKind.SPICE_TEXT_KERNEL,
        band_role=BandRole.UNSPECIFIED,
        expected_bytes=21_437,
        expected_sha256="78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993",
        checksum_authority=ChecksumAuthority.UPSTREAM_PINNED,
        alternative_verification="Pinned SHA-256 + KPL/FK header + no KERNELS_TO_LOAD directive.",
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.DEFERRED_PENDING_GATE_G4,
        expected_format="SPICE_TEXT",
        kernel_role="FK",
    ),
    StagedAssetSpec(
        asset_id="spice-pck-pck00010",
        group_id="spice-candidate-baseline",
        product_identifier="SPICE-PCK00010",
        product_version="pck00010 (generic text PCK)",
        relative_path="pck/pck00010.tpc",
        staging_bucket=StagingBucket.KERNELS,
        source_url=f"{_NAIF_BASE}/pck/pck00010.tpc",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        payload_kind=PayloadKind.SPICE_TEXT_KERNEL,
        band_role=BandRole.UNSPECIFIED,
        expected_bytes=126_143,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification="Dual-fetch SHA-256 + KPL/PCK header + size <= 32 MiB.",
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.DEFERRED_PENDING_GATE_G4,
        expected_format="SPICE_TEXT",
        kernel_role="PCK",
    ),
    StagedAssetSpec(
        asset_id="spice-pck-moon-pa-de421",
        group_id="spice-candidate-baseline",
        product_identifier="SPICE-MOON-PA-DE421",
        product_version="moon_pa_de421_1900-2050 (binary lunar PCK)",
        relative_path="pck/moon_pa_de421_1900-2050.bpc",
        staging_bucket=StagingBucket.KERNELS,
        source_url=f"{_NAIF_BASE}/pck/moon_pa_de421_1900-2050.bpc",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        payload_kind=PayloadKind.SPICE_BINARY_KERNEL,
        band_role=BandRole.UNSPECIFIED,
        expected_bytes=None,  # Research docs note 1,770,496 B vs G1 15 MiB; pin at HTTP Gate G4.
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        alternative_verification=(
            "Dual-fetch SHA-256 + DAF/PCK prefix + Content-Length reconciliation (<= 32 MiB)."
        ),
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.DEFERRED_PENDING_GATE_G4,
        expected_format="SPICE_BINARY",
        kernel_role="PCK",
    ),
    StagedAssetSpec(
        asset_id="spice-spk-de421",
        group_id="spice-candidate-baseline",
        product_identifier="SPICE-DE421",
        product_version="de421 (JPL planetary/lunar ephemeris SPK)",
        relative_path="spk/de421.bsp",
        staging_bucket=StagingBucket.KERNELS,
        source_url=f"{_NAIF_BASE}/spk/planets/de421.bsp",
        origin_class=OriginClass.NASA_SOLE,
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        payload_kind=PayloadKind.SPICE_BINARY_KERNEL,
        band_role=BandRole.UNSPECIFIED,
        expected_bytes=16_846_848,
        expected_sha256=None,
        checksum_authority=ChecksumAuthority.UPSTREAM_MD5_BRIDGE_DUAL_FETCH,
        alternative_verification=(
            "Dual-fetch SHA-256 + NAIF aa_checksums.txt MD5 bridge check + DAF/SPK binary prefix."
        ),
        automation_mode=AutomationMode.AUTOMATED_DIRECT_HTTPS,
        governance_state=GovernanceApprovalState.DEFERRED_PENDING_GATE_G4,
        expected_format="SPICE_BINARY",
        kernel_role="SPK",
        md5_bridge_url=f"{_NAIF_BASE}/spk/planets/aa_checksums.txt",
        upstream_md5_filename="de421.bsp",
    ),
)

NASA_STAGING_GROUPS: dict[str, StagingGroupSpec] = {
    "baseline-control": StagingGroupSpec(
        group_id="baseline-control",
        title="Baseline Control Samples (LROC NAC DTM + PGDA-69 PSR)",
        staging_bucket=StagingBucket.RAW,
        assets=BASELINE_CONTROL_ASSETS,
        primary_label_pair=(
            "lroc/nac_dtm/NAC_DTM_SHACKRDGE02.LBL",
            "lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF",
        ),
    ),
    "stage3-pgda90-240m": StagingGroupSpec(
        group_id="stage3-pgda90-240m",
        title="Stage 3 Far-Field Tier 3 (PGDA-90 240 m/px 60S..90S)",
        staging_bucket=StagingBucket.RAW,
        assets=STAGE_3_PGDA90_240M_ASSETS,
        tier_order=3,
        primary_dem_relative_path="lola/pgda90/LDEM_60S_240MPP_ADJ.TIF",
        companion_alignment_target="lola/pgda90/LDEM_60S_240MPP_ADJ.TIF",
    ),
    "stage2-pgda90-80m": StagingGroupSpec(
        group_id="stage2-pgda90-80m",
        title="Stage 2 Mid-Field Tier 2 (PGDA-90 80 m/px 80S..90S)",
        staging_bucket=StagingBucket.RAW,
        assets=STAGE_2_PGDA90_80M_ASSETS,
        depends_on_groups=("stage3-pgda90-240m",),
        tier_order=2,
        primary_dem_relative_path="lola/pgda90/LDEM_80S_80MPP_ADJ.TIF",
        companion_alignment_target="lola/pgda90/LDEM_80S_80MPP_ADJ.TIF",
    ),
    "stage1-site01": StagingGroupSpec(
        group_id="stage1-site01",
        title="Stage 1 Near-Field Tier 1 (PGDA-78 Site01 5 m/px)",
        staging_bucket=StagingBucket.RAW,
        assets=STAGE_1_SITE01_ASSETS,
        depends_on_groups=("stage2-pgda90-80m", "stage3-pgda90-240m"),
        tier_order=1,
        primary_dem_relative_path="lola/site01/Site01_final_adj_5mpp_surf.tif",
        companion_alignment_target="lola/site01/Site01_final_adj_5mpp_surf.tif",
    ),
    "spice-candidate-baseline": StagingGroupSpec(
        group_id="spice-candidate-baseline",
        title="SPICE Candidate Kernel Baseline (Deferred Pending Gate G4 / G2-DEC-011)",
        staging_bucket=StagingBucket.KERNELS,
        assets=SPICE_CANDIDATE_BASELINE_ASSETS,
    ),
}

NASA_STAGING_ASSET_SPECS: tuple[StagedAssetSpec, ...] = tuple(
    asset for group in NASA_STAGING_GROUPS.values() for asset in group.assets
)
NASA_STAGING_ASSETS_BY_ID: dict[str, StagedAssetSpec] = {
    asset.asset_id: asset for asset in NASA_STAGING_ASSET_SPECS
}

PIPELINE_REQUIRED_GROUPS: tuple[str, ...] = (
    "baseline-control",
    "stage1-site01",
    "stage2-pgda90-80m",
    "stage3-pgda90-240m",
)


def _bucket_root(
    bucket: StagingBucket,
    *,
    raw_root: Path | None = None,
    kernels_root: Path | None = None,
    data_root: Path | None = None,
) -> Path:
    base = data_root if data_root is not None else default_data_root()
    if bucket is StagingBucket.RAW:
        return (raw_root if raw_root is not None else (base / "raw")).resolve()
    return (kernels_root if kernels_root is not None else (base / "kernels")).resolve()


def _expiry_dt_from_condition(condition: str) -> datetime | None:
    """Extract optional expiration deadline from ``expiry_or_review_condition``."""
    match = _ISO_DATE_PREFIX_RE.search(condition)
    if match and "expires" in condition.lower():
        exp_dt = _parse_iso_datetime_utc(match.group(1), field_name="expiry_or_review_condition")
        if len(match.group(1)) == 10:
            exp_dt = exp_dt.replace(hour=23, minute=59, second=59)
        return exp_dt
    return None


_BLOCKED_PRODUCT_NORMALIZED = {
    re.sub(r"[^A-Z0-9]+", "-", token).strip("-") for token in EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS
}


def _has_blocked_product_token(product_identifier: str) -> bool:
    upper = product_identifier.strip().upper()
    norm = re.sub(r"[^A-Z0-9]+", "-", upper).strip("-")
    return any(
        blocked in upper or b_norm in norm
        for blocked, b_norm in zip(
            EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS, _BLOCKED_PRODUCT_NORMALIZED
        )
    )


def _check_catalog_and_url_governance(spec: StagedAssetSpec) -> list[str]:
    """Run static catalog and HTTPS host governance checks without making network requests."""
    errors: list[str] = []
    try:
        validate_acquisition_url(
            spec.source_url,
            allow_conditional_zenodo=spec.allow_conditional_zenodo,
        )
    except AcquisitionGovernanceError as error:
        errors.append(f"URL governance rejected '{spec.source_url}': {error}")

    if _has_blocked_product_token(spec.product_identifier):
        errors.append(
            f"Product '{spec.product_identifier}' is excluded by repository data governance."
        )
    if spec.staging_bucket is StagingBucket.RAW:
        try:
            rule = validate_product_governance(
                spec.product_identifier,
                spec.origin_class,
                spec.redistribution_tier,
                source_filename=Path(spec.relative_path).name,
            )
            if rule is None and spec.product_identifier not in NASA_LUNAR_PRODUCT_CATALOG:
                errors.append(
                    f"Terrain product '{spec.product_identifier}' missing from "
                    "NASA_LUNAR_PRODUCT_CATALOG."
                )
        except Exception as error:
            errors.append(f"Product governance rejected '{spec.product_identifier}': {error}")
    return errors


def _expand_requested_groups(
    group_ids: tuple[str, ...],
    registry: dict[str, StagingGroupSpec] | None = None,
) -> tuple[str, ...]:
    """Validate group IDs and return deterministic deduplicated order."""
    catalog = registry if registry is not None else NASA_STAGING_GROUPS
    ordered: list[str] = []
    for gid in group_ids:
        if gid not in catalog:
            raise ValueError(f"Unknown staging group '{gid}'. Expected one of: {sorted(catalog)}.")
        if gid not in ordered:
            ordered.append(gid)
    return tuple(ordered)


_MANDATORY_RECEIPT_FIELDS = (
    "sha256_hex",
    "checksum_mode",
    "checksum_authority",
    "signature_validation_passed",
    "approval_decision_ref",
    "approver_identity",
    "approval_date_utc",
    "expiry_or_review_condition",
    "acquired_at_utc",
    "governance_state",
    "redistribution_tier",
    "verification_method",
    "authenticity_disclaimer",
)

_CHECKSUM_MODE_BY_AUTHORITY = {
    ChecksumAuthority.UPSTREAM_PINNED: ChecksumVerificationMode.UPSTREAM_PINNED,
    ChecksumAuthority.G0_OBSERVED_DUAL_FETCH: ChecksumVerificationMode.G0_OBSERVED_DUAL_FETCH,
    ChecksumAuthority.UPSTREAM_MD5_BRIDGE_DUAL_FETCH: (
        ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH
    ),
    ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH: (
        ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH
    ),
}


def _verify_receipt_payload_signature(payload: dict[str, Any]) -> None:
    """Fail closed if a staging receipt has tampered content or missing integrity digest."""
    if "schema_version" not in payload and "receipt_sha256" not in payload:
        return
    declared = payload.get("receipt_sha256")
    if not isinstance(declared, str) or len(declared.strip()) != 64:
        raise StagingValidationError("Staging receipt missing valid 64-char 'receipt_sha256'.")
    unsigned = {k: v for k, v in payload.items() if k != "receipt_sha256"}
    canonical = (json.dumps(unsigned, indent=2, sort_keys=True) + "\n").encode("utf-8")
    expected = hashlib.sha256(canonical).hexdigest()
    if declared.lower() != expected.lower():
        raise StagingValidationError(
            "Staging receipt 'receipt_sha256' does not match receipt payload."
        )


def _validate_receipt_record(
    spec: StagedAssetSpec,
    rec: dict[str, Any] | None,
    observed_sha: str,
    observed_bytes: int,
    *,
    now_utc: datetime | None = None,
) -> list[str]:
    """Validate completeness, cryptographic digests, and Step-7 provenance of an asset receipt."""
    if rec is None:
        return [f"Asset '{spec.relative_path}' lacks verified staging receipt entry."]
    errors: list[str] = []
    for field_name in _MANDATORY_RECEIPT_FIELDS:
        val = rec.get(field_name)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append(
                f"Staging receipt for '{spec.asset_id}' missing mandatory field '{field_name}'."
            )
    if errors:
        return errors

    rec_sha = str(rec["sha256_hex"]).lower()
    if rec_sha != observed_sha.lower():
        errors.append(
            f"Receipt SHA-256 mismatch for '{spec.relative_path}': {observed_sha} != {rec_sha}."
        )
    rec_bytes = rec.get("total_bytes")
    if rec_bytes is None or int(rec_bytes) != observed_bytes:
        errors.append(
            f"Receipt total_bytes ({rec_bytes}) != observed {observed_bytes} B "
            f"for '{spec.relative_path}'."
        )
    rec_rel = rec.get("relative_path")
    if rec_rel is not None and str(rec_rel) != spec.relative_path:
        errors.append(f"Receipt relative_path '{rec_rel}' != expected '{spec.relative_path}'.")
    rec_pid = rec.get("product_identifier")
    if rec_pid is not None and str(rec_pid) != spec.product_identifier:
        errors.append(
            f"Receipt product_identifier '{rec_pid}' != expected '{spec.product_identifier}'."
        )
    if rec.get("signature_validation_passed") is not True:
        errors.append(f"Receipt for '{spec.asset_id}' lacks signature_validation_passed=True.")
    if str(rec.get("checksum_authority")) != spec.checksum_authority.value:
        errors.append(
            f"Receipt checksum_authority '{rec.get('checksum_authority')}' != "
            f"expected '{spec.checksum_authority.value}'."
        )
    if (
        spec.checksum_authority
        in {
            ChecksumAuthority.G0_OBSERVED_DUAL_FETCH,
            ChecksumAuthority.UPSTREAM_MD5_BRIDGE_DUAL_FETCH,
            ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
        }
        and rec.get("dual_fetch_verified") is not True
    ):
        errors.append(
            f"Receipt for '{spec.asset_id}' lacks dual_fetch_verified=True required under "
            f"{spec.checksum_authority.value}."
        )
    if spec.checksum_authority is ChecksumAuthority.UPSTREAM_MD5_BRIDGE_DUAL_FETCH:
        md5_val = str(rec.get("upstream_md5_hex") or "").strip().lower()
        if len(md5_val) != 32 or not all(ch in "0123456789abcdef" for ch in md5_val):
            errors.append(f"Receipt for '{spec.asset_id}' lacks valid 32-char 'upstream_md5_hex'.")
    if str(rec.get("redistribution_tier")) != spec.redistribution_tier.value:
        errors.append(
            f"Receipt redistribution_tier '{rec.get('redistribution_tier')}' != "
            f"'{spec.redistribution_tier.value}'."
        )
    try:
        _parse_iso_datetime_utc(str(rec["acquired_at_utc"]), field_name="acquired_at_utc")
        _parse_iso_datetime_utc(str(rec["approval_date_utc"]), field_name="approval_date_utc")
        exp_dt = _expiry_dt_from_condition(str(rec["expiry_or_review_condition"]))
        current = datetime.now(UTC) if now_utc is None else now_utc
        if exp_dt is not None and current > exp_dt:
            errors.append(
                f"Receipt Step-7 approval '{rec.get('approval_decision_ref')}' expired at "
                f"{exp_dt.isoformat()}."
            )
    except AcquisitionGovernanceError as error:
        errors.append(str(error))
    return errors


def _build_receipt_entry(
    spec: StagedAssetSpec,
    *,
    decision: Step7DecisionRecord,
    source_url: str,
    acquired_at_utc: str,
    sha256_hex: str,
    total_bytes: int,
    resumed_from_bytes: int,
    signature: str,
    checksum_mode: str,
    dual_fetch_verified: bool,
    verification_method: str,
    authenticity_disclaimer: str,
    upstream_md5_hex: str | None,
    etag: str | None,
    last_modified: str | None,
    redirect_chain: tuple[str, ...] | list[str],
    status: str,
) -> dict[str, Any]:
    return {
        "asset_id": spec.asset_id,
        "product_identifier": spec.product_identifier,
        "relative_path": spec.relative_path,
        "staging_bucket": spec.staging_bucket.value,
        "source_url": source_url,
        "acquired_at_utc": acquired_at_utc,
        "sha256_hex": sha256_hex,
        "upstream_md5_hex": upstream_md5_hex,
        "total_bytes": total_bytes,
        "resumed_from_bytes": resumed_from_bytes,
        "signature": signature,
        "signature_validation_passed": True,
        "checksum_mode": checksum_mode,
        "checksum_authority": spec.checksum_authority.value,
        "verification_method": verification_method,
        "dual_fetch_verified": dual_fetch_verified,
        "governance_state": spec.governance_state.value,
        "redistribution_tier": spec.redistribution_tier.value,
        "approval_decision_ref": decision.decision_id,
        "approver_identity": decision.approver_identity,
        "approval_date_utc": decision.approval_date_utc,
        "expiry_or_review_condition": decision.expiry_or_review_condition,
        "authenticity_disclaimer": authenticity_disclaimer,
        "etag": etag,
        "last_modified": last_modified,
        "redirect_chain": list(redirect_chain),
        "status": status,
    }


class AutomatedNasaStagingService:
    """Downloads, verifies, and stages owner-approved NASA assets with full audit receipts."""

    def __init__(
        self,
        *,
        data_root: Path | None = None,
        raw_root: Path | None = None,
        kernels_root: Path | None = None,
        transport: HttpTransport | None = None,
        chunk_bytes: int = 4 * 1024 * 1024,
        groups_registry: dict[str, StagingGroupSpec] | None = None,
    ) -> None:
        self._data_root = (data_root if data_root is not None else default_data_root()).resolve()
        self._raw_root = raw_root
        self._kernels_root = kernels_root
        self._transport = transport
        self._chunk_bytes = chunk_bytes
        self._groups = groups_registry if groups_registry is not None else NASA_STAGING_GROUPS

    def _dest_for_asset(self, spec: StagedAssetSpec) -> Path:
        root = _bucket_root(
            spec.staging_bucket,
            raw_root=self._raw_root,
            kernels_root=self._kernels_root,
            data_root=self._data_root,
        )
        return resolve_contained_path(root, spec.relative_path)

    def _load_receipt_lookup(self, receipt_path: Path | None) -> dict[str, dict[str, Any]]:
        if receipt_path is None or not receipt_path.is_file():
            return {}
        try:
            payload = json.loads(receipt_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if isinstance(payload, dict):
            _verify_receipt_payload_signature(payload)
        entries = payload.get("assets", {}) if isinstance(payload, dict) else {}
        return dict(entries) if isinstance(entries, dict) else {}

    def _existing_asset_verified(
        self,
        spec: StagedAssetSpec,
        dest: Path,
        prior_receipt: dict[str, Any] | None,
    ) -> tuple[bool, str | None, int | None, str | None, str]:
        """Verify an already-staged local file idempotently; fail closed if corrupt."""
        if not dest.exists():
            return False, None, None, None, "MISSING"
        if not dest.is_file():
            raise AcquisitionGovernanceError(
                f"Staged target exists but is not a regular file: '{dest}'."
            )
        observed_bytes = dest.stat().st_size
        if spec.expected_bytes is not None and observed_bytes != spec.expected_bytes:
            raise AcquisitionGovernanceError(
                f"Existing file '{dest}' size {observed_bytes} B differs from expected "
                f"{spec.expected_bytes} B; inspect or remove before re-staging."
            )
        root = _bucket_root(
            spec.staging_bucket,
            raw_root=self._raw_root,
            kernels_root=self._kernels_root,
            data_root=self._data_root,
        )
        sig = inspect_and_validate_payload(
            dest,
            expect_binary_raster=spec.is_raster_tiff,
            expected_format=spec.expected_format,
            staging_root=root,
        )
        if spec.is_raster_tiff:
            try:
                inspect_raster(dest, inspect_content=False, band_role=spec.band_role)
            except RasterInspectionError as error:
                raise AcquisitionGovernanceError(
                    f"Existing raster '{dest}' failed GeoTIFF inspection: {error}"
                ) from error
        observed_sha = sha256_file(dest)
        if (
            spec.expected_sha256 is not None
            and spec.checksum_authority is ChecksumAuthority.UPSTREAM_PINNED
        ):
            if observed_sha.lower() != spec.expected_sha256.lower():
                raise AcquisitionGovernanceError(
                    f"Existing file '{dest}' SHA-256 mismatch against pinned manifest digest."
                )
            return True, observed_sha, observed_bytes, sig, "MATCHED_PINNED_SHA256"

        if (
            spec.expected_sha256 is not None
            and observed_sha.lower() != spec.expected_sha256.lower()
        ):
            raise AcquisitionGovernanceError(
                f"Existing file '{dest}' SHA-256 mismatch against baseline digest."
            )
        receipt_errors = _validate_receipt_record(spec, prior_receipt, observed_sha, observed_bytes)
        if receipt_errors:
            raise AcquisitionGovernanceError(
                f"Existing unpinned file '{dest}' lacks a valid complete staging receipt: "
                + "; ".join(receipt_errors)
            )
        return True, observed_sha, observed_bytes, sig, "MATCHED_STAGING_RECEIPT"

    def _verify_disk_headroom(
        self,
        pending_assets: list[StagedAssetSpec],
        *,
        headroom_bytes: int,
    ) -> None:
        required = sum(asset.expected_bytes or 0 for asset in pending_assets)
        check_dir = self._data_root
        check_dir.mkdir(parents=True, exist_ok=True)
        free_bytes = shutil.disk_usage(check_dir).free
        needed_total = required + max(headroom_bytes, 0)
        if free_bytes < needed_total:
            raise AcquisitionGovernanceError(
                f"Insufficient disk space in '{check_dir}': {free_bytes} B free, require at least "
                f"{needed_total} B ({required} B payload + {headroom_bytes} B headroom)."
            )

    def stage_groups(
        self,
        group_ids: tuple[str, ...] | list[str],
        *,
        approval: ProductAcquisitionApproval,
        receipt_path: Path | None = None,
        enforce_group_dependencies: bool = True,
        run_post_validation: bool = True,
        strict_expected_dimensions: bool = True,
        check_multiscale_overlap: bool = False,
    ) -> GroupAcquisitionOutcome:
        """Execute fail-closed automated acquisition, verification, and staging."""
        ordered_groups = _expand_requested_groups(tuple(group_ids), self._groups)
        if not approval.allow_ci_override and (
            os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")
        ):
            raise AcquisitionGovernanceError(
                "Automated NASA downloads are blocked in CI environments."
            )

        effective_receipt_path = (
            receipt_path
            if receipt_path is not None
            else (self._data_root / "manifests" / "staging_receipt.json")
        )
        receipt_lookup = self._load_receipt_lookup(effective_receipt_path)

        # Dependency gate before any download starts.
        if enforce_group_dependencies:
            validator = StagingValidator(
                data_root=self._data_root,
                raw_root=self._raw_root,
                kernels_root=self._kernels_root,
                receipt_path=effective_receipt_path if effective_receipt_path.is_file() else None,
                groups_registry=self._groups,
            )
            for gid in ordered_groups:
                for dep_gid in self._groups[gid].depends_on_groups:
                    if dep_gid not in ordered_groups:
                        dep_report = validator.validate_groups(
                            (dep_gid,),
                            enforce_group_dependencies=False,
                            strict_byte_sizes=True,
                            strict_expected_dimensions=strict_expected_dimensions,
                            require_receipt_for_unpinned=True,
                            check_multiscale_overlap=False,
                        )
                        if not dep_report.passed:
                            raise AcquisitionGovernanceError(
                                f"Group '{gid}' requires prerequisite group '{dep_gid}', which is "
                                "neither included in this run nor valid on disk."
                            )

        # Authorization & static governance gate before disk/network I/O.
        target_assets: list[StagedAssetSpec] = []
        for gid in ordered_groups:
            target_assets.extend(self._groups[gid].assets)

        decisions_by_asset: dict[str, Step7DecisionRecord] = {}
        for spec in target_assets:
            gov_errs = _check_catalog_and_url_governance(spec)
            if gov_errs:
                raise AcquisitionGovernanceError("; ".join(gov_errs))
            allowed, reason = approval.is_asset_approved(spec)
            if not allowed:
                raise AcquisitionGovernanceError(reason)
            matched_decision = approval.matching_decision_for_asset(spec)
            if matched_decision is None:
                raise AcquisitionGovernanceError(
                    f"Asset '{spec.asset_id}' lacks matching Step-7 decision record."
                )
            decisions_by_asset[spec.asset_id] = matched_decision

        # Inspect existing files first; only charge headroom for files needing fetch.
        outcomes: list[AssetAcquisitionOutcome] = []
        skipped_pairs: list[
            tuple[StagedAssetSpec, AssetAcquisitionOutcome, dict[str, Any] | None]
        ] = []
        to_fetch: list[StagedAssetSpec] = []
        for spec in target_assets:
            dest = self._dest_for_asset(spec)
            prior = receipt_lookup.get(spec.asset_id)
            if dest.exists():
                try:
                    ok, obs_sha, obs_bytes, sig, note = self._existing_asset_verified(
                        spec, dest, prior
                    )
                    if ok:
                        item = AssetAcquisitionOutcome(
                            asset_id=spec.asset_id,
                            product_identifier=spec.product_identifier,
                            relative_path=spec.relative_path,
                            staging_bucket=spec.staging_bucket,
                            status="SKIPPED_ALREADY_VERIFIED",
                            sha256_hex=obs_sha,
                            total_bytes=obs_bytes,
                            checksum_mode=_CHECKSUM_MODE_BY_AUTHORITY[
                                spec.checksum_authority
                            ].value,
                            dual_fetch_verified=bool(prior and prior.get("dual_fetch_verified"))
                            or spec.checksum_authority
                            in {
                                ChecksumAuthority.G0_OBSERVED_DUAL_FETCH,
                                ChecksumAuthority.UPSTREAM_MD5_BRIDGE_DUAL_FETCH,
                                ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
                            },
                            redistribution_tier=spec.redistribution_tier.value,
                            signature=sig,
                            detail=note,
                        )
                        outcomes.append(item)
                        skipped_pairs.append((spec, item, prior))
                        continue
                except AcquisitionGovernanceError:
                    if not approval.overwrite_corrupt:
                        raise
                    if dest.exists():
                        dest.chmod(stat.S_IREAD | stat.S_IWRITE)
                        dest.unlink(missing_ok=True)
            to_fetch.append(spec)

        if to_fetch:
            self._verify_disk_headroom(to_fetch, headroom_bytes=approval.min_free_headroom_bytes)

        downloader = ControlledNasaDownloader(
            self._transport,
            chunk_bytes=self._chunk_bytes,
            network_execution_enabled=approval.network_execution_enabled,
        )

        receipt_entries: dict[str, dict[str, Any]] = dict(receipt_lookup)
        now_iso = datetime.now(UTC).isoformat()
        for spec, outcome, prior in skipped_pairs:
            prior_map = prior or {}
            receipt_entries[outcome.asset_id] = _build_receipt_entry(
                spec,
                decision=decisions_by_asset[spec.asset_id],
                source_url=str(prior_map.get("source_url") or spec.source_url),
                acquired_at_utc=str(prior_map.get("acquired_at_utc") or now_iso),
                sha256_hex=str(outcome.sha256_hex or ""),
                total_bytes=int(outcome.total_bytes or 0),
                resumed_from_bytes=int(prior_map.get("resumed_from_bytes") or 0),
                signature=str(outcome.signature or prior_map.get("signature") or "UNKNOWN"),
                checksum_mode=str(outcome.checksum_mode or spec.checksum_authority.value),
                dual_fetch_verified=outcome.dual_fetch_verified,
                verification_method=str(
                    prior_map.get("verification_method")
                    or f"{spec.checksum_authority.value}+signature"
                ),
                authenticity_disclaimer=str(
                    prior_map.get("authenticity_disclaimer") or spec.alternative_verification
                ),
                upstream_md5_hex=prior_map.get("upstream_md5_hex"),
                etag=prior_map.get("etag"),
                last_modified=prior_map.get("last_modified"),
                redirect_chain=prior_map.get("redirect_chain") or (),
                status=outcome.status,
            )

        for spec in to_fetch:
            dest = self._dest_for_asset(spec)
            mode = _CHECKSUM_MODE_BY_AUTHORITY[spec.checksum_authority]
            max_limit = (
                max_bytes_for_role(spec.kernel_role)
                if spec.kernel_role is not None
                else spec.expected_bytes
            )
            request = AcquisitionRequest(
                dataset_id=spec.asset_id,
                product_identifier=spec.product_identifier,
                source_url=spec.source_url,
                expected_sha256=spec.expected_sha256,
                origin_class=spec.origin_class,
                redistribution_tier=spec.redistribution_tier,
                approved_for_private_acquisition=True,
                destination_path=dest,
                allow_conditional_zenodo=spec.allow_conditional_zenodo,
                expect_binary_raster=spec.is_raster_tiff,
                max_size_bytes=max_limit,
                checksum_mode=mode,
                expected_bytes=spec.expected_bytes,
                expected_format=spec.expected_format,
                md5_bridge_url=spec.md5_bridge_url,
                md5_bridge_filename=spec.upstream_md5_filename,
            )
            receipt: AcquisitionReceipt = (
                downloader.download(request)
                if mode is ChecksumVerificationMode.UPSTREAM_PINNED
                else downloader.download_with_dual_fetch_stability(request)
            )
            outcome = AssetAcquisitionOutcome(
                asset_id=spec.asset_id,
                product_identifier=spec.product_identifier,
                relative_path=spec.relative_path,
                staging_bucket=spec.staging_bucket,
                status="DOWNLOADED_AND_VERIFIED",
                sha256_hex=receipt.sha256_hex,
                total_bytes=receipt.total_bytes,
                checksum_mode=receipt.checksum_mode.value,
                dual_fetch_verified=receipt.dual_fetch_verified,
                redistribution_tier=receipt.redistribution_tier.value,
                signature=receipt.signature,
                detail=receipt.authenticity_disclaimer,
            )
            outcomes.append(outcome)
            receipt_entries[spec.asset_id] = _build_receipt_entry(
                spec,
                decision=decisions_by_asset[spec.asset_id],
                source_url=receipt.source_url,
                acquired_at_utc=datetime.now(UTC).isoformat(),
                sha256_hex=receipt.sha256_hex,
                total_bytes=receipt.total_bytes,
                resumed_from_bytes=receipt.resumed_from_bytes,
                signature=receipt.signature,
                checksum_mode=receipt.checksum_mode.value,
                dual_fetch_verified=receipt.dual_fetch_verified,
                verification_method=f"{spec.checksum_authority.value}+signature",
                authenticity_disclaimer=receipt.authenticity_disclaimer,
                upstream_md5_hex=receipt.upstream_md5_hex,
                etag=receipt.etag,
                last_modified=receipt.last_modified,
                redirect_chain=receipt.redirect_chain,
                status="DOWNLOADED_AND_VERIFIED",
            )

        decision_ids = tuple(sorted({d.decision_id for d in decisions_by_asset.values()}))
        written_receipt = self._write_receipt_json(
            receipt_path=effective_receipt_path,
            owner_signoff_ref=approval.owner_signoff_ref or ",".join(decision_ids),
            decision_ids=decision_ids,
            group_ids=ordered_groups,
            entries=receipt_entries,
        )

        if run_post_validation:
            validator = StagingValidator(
                data_root=self._data_root,
                raw_root=self._raw_root,
                kernels_root=self._kernels_root,
                receipt_path=written_receipt,
                groups_registry=self._groups,
            )
            report = validator.validate_groups(
                ordered_groups,
                enforce_group_dependencies=enforce_group_dependencies,
                require_receipt_for_unpinned=True,
                strict_expected_dimensions=strict_expected_dimensions,
                check_multiscale_overlap=check_multiscale_overlap,
            )
            if not report.passed:
                raise StagingValidationError(
                    "Post-download staging validation failed:\n" + "\n".join(report.summary_lines())
                )

        return GroupAcquisitionOutcome(
            group_ids=ordered_groups,
            outcomes=tuple(outcomes),
            receipt_path=written_receipt,
        )

    def stage_assets(
        self,
        asset_ids: tuple[str, ...] | list[str],
        *,
        approval: ProductAcquisitionApproval,
        receipt_path: Path | None = None,
        run_post_validation: bool = True,
        strict_expected_dimensions: bool = True,
    ) -> GroupAcquisitionOutcome:
        """Execute fail-closed automated acquisition for individual assets without group lockout."""
        if not approval.allow_ci_override and (
            os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")
        ):
            raise AcquisitionGovernanceError(
                "Automated NASA downloads are blocked in CI environments."
            )

        effective_receipt_path = (
            receipt_path
            if receipt_path is not None
            else (self._data_root / "manifests" / "staging_receipt.json")
        )
        receipt_lookup = self._load_receipt_lookup(effective_receipt_path)

        assets_lookup = {a.asset_id: a for g in self._groups.values() for a in g.assets}
        target_assets: list[StagedAssetSpec] = []
        for aid in asset_ids:
            spec = assets_lookup.get(aid) or NASA_STAGING_ASSETS_BY_ID.get(aid)
            if spec is None:
                raise AcquisitionGovernanceError(f"Unknown asset identifier: '{aid}'.")
            target_assets.append(spec)

        decisions_by_asset: dict[str, Step7DecisionRecord] = {}
        for spec in target_assets:
            gov_errs = _check_catalog_and_url_governance(spec)
            if gov_errs:
                raise AcquisitionGovernanceError("; ".join(gov_errs))
            allowed, reason = approval.is_asset_approved(spec)
            if not allowed:
                raise AcquisitionGovernanceError(reason)
            matched_decision = approval.matching_decision_for_asset(spec)
            if matched_decision is None:
                raise AcquisitionGovernanceError(
                    f"Asset '{spec.asset_id}' lacks matching Step-7 decision record."
                )
            decisions_by_asset[spec.asset_id] = matched_decision

        outcomes: list[AssetAcquisitionOutcome] = []
        skipped_pairs: list[
            tuple[StagedAssetSpec, AssetAcquisitionOutcome, dict[str, Any] | None]
        ] = []
        to_fetch: list[StagedAssetSpec] = []
        for spec in target_assets:
            dest = self._dest_for_asset(spec)
            prior = receipt_lookup.get(spec.asset_id)
            if dest.exists():
                try:
                    ok, obs_sha, obs_bytes, sig, note = self._existing_asset_verified(
                        spec, dest, prior
                    )
                    if ok:
                        item = AssetAcquisitionOutcome(
                            asset_id=spec.asset_id,
                            product_identifier=spec.product_identifier,
                            relative_path=spec.relative_path,
                            staging_bucket=spec.staging_bucket,
                            status="SKIPPED_ALREADY_VERIFIED",
                            sha256_hex=obs_sha,
                            total_bytes=obs_bytes,
                            checksum_mode=_CHECKSUM_MODE_BY_AUTHORITY[
                                spec.checksum_authority
                            ].value,
                            dual_fetch_verified=bool(prior and prior.get("dual_fetch_verified"))
                            or spec.checksum_authority
                            in {
                                ChecksumAuthority.G0_OBSERVED_DUAL_FETCH,
                                ChecksumAuthority.UPSTREAM_MD5_BRIDGE_DUAL_FETCH,
                                ChecksumAuthority.LOCALLY_COMPUTED_DUAL_FETCH,
                            },
                            redistribution_tier=spec.redistribution_tier.value,
                            signature=sig,
                            detail=note,
                        )
                        outcomes.append(item)
                        skipped_pairs.append((spec, item, prior))
                        continue
                except AcquisitionGovernanceError:
                    if not approval.overwrite_corrupt:
                        raise
                    if dest.exists():
                        dest.chmod(stat.S_IREAD | stat.S_IWRITE)
                        dest.unlink(missing_ok=True)
            to_fetch.append(spec)

        if to_fetch:
            self._verify_disk_headroom(to_fetch, headroom_bytes=approval.min_free_headroom_bytes)

        downloader = ControlledNasaDownloader(
            self._transport,
            chunk_bytes=self._chunk_bytes,
            network_execution_enabled=approval.network_execution_enabled,
        )
        receipt_entries: dict[str, dict[str, Any]] = dict(receipt_lookup)
        for spec, outcome, prior_map in skipped_pairs:
            prior_map = prior_map or {}
            receipt_entries[spec.asset_id] = _build_receipt_entry(
                spec,
                decision=decisions_by_asset[spec.asset_id],
                source_url=prior_map.get("source_url") or spec.source_url,
                acquired_at_utc=prior_map.get("acquired_at_utc") or datetime.now(UTC).isoformat(),
                sha256_hex=outcome.sha256_hex,
                total_bytes=outcome.total_bytes,
                resumed_from_bytes=prior_map.get("resumed_from_bytes", 0),
                signature=outcome.signature,
                checksum_mode=outcome.checksum_mode,
                dual_fetch_verified=outcome.dual_fetch_verified,
                verification_method=prior_map.get("verification_method")
                or f"{spec.checksum_authority.value}+signature",
                authenticity_disclaimer=prior_map.get("authenticity_disclaimer")
                or outcome.detail
                or "Existing verified asset on disk.",
                upstream_md5_hex=prior_map.get("upstream_md5_hex"),
                etag=prior_map.get("etag"),
                last_modified=prior_map.get("last_modified"),
                redirect_chain=prior_map.get("redirect_chain") or (),
                status=outcome.status,
            )

        for spec in to_fetch:
            dest = self._dest_for_asset(spec)
            mode = _CHECKSUM_MODE_BY_AUTHORITY[spec.checksum_authority]
            max_limit = (
                max_bytes_for_role(spec.kernel_role)
                if spec.kernel_role is not None
                else spec.expected_bytes
            )
            request = AcquisitionRequest(
                dataset_id=spec.asset_id,
                product_identifier=spec.product_identifier,
                source_url=spec.source_url,
                expected_sha256=spec.expected_sha256,
                origin_class=spec.origin_class,
                redistribution_tier=spec.redistribution_tier,
                approved_for_private_acquisition=True,
                destination_path=dest,
                allow_conditional_zenodo=spec.allow_conditional_zenodo,
                expect_binary_raster=spec.is_raster_tiff,
                max_size_bytes=max_limit,
                checksum_mode=mode,
                expected_bytes=spec.expected_bytes,
                expected_format=spec.expected_format,
                md5_bridge_url=spec.md5_bridge_url,
                md5_bridge_filename=spec.upstream_md5_filename,
            )
            receipt: AcquisitionReceipt = (
                downloader.download(request)
                if mode is ChecksumVerificationMode.UPSTREAM_PINNED
                else downloader.download_with_dual_fetch_stability(request)
            )
            outcome = AssetAcquisitionOutcome(
                asset_id=spec.asset_id,
                product_identifier=spec.product_identifier,
                relative_path=spec.relative_path,
                staging_bucket=spec.staging_bucket,
                status="DOWNLOADED_AND_VERIFIED",
                sha256_hex=receipt.sha256_hex,
                total_bytes=receipt.total_bytes,
                checksum_mode=receipt.checksum_mode.value,
                dual_fetch_verified=receipt.dual_fetch_verified,
                redistribution_tier=receipt.redistribution_tier.value,
                signature=receipt.signature,
                detail=receipt.authenticity_disclaimer,
            )
            outcomes.append(outcome)
            receipt_entries[spec.asset_id] = _build_receipt_entry(
                spec,
                decision=decisions_by_asset[spec.asset_id],
                source_url=receipt.source_url,
                acquired_at_utc=datetime.now(UTC).isoformat(),
                sha256_hex=receipt.sha256_hex,
                total_bytes=receipt.total_bytes,
                resumed_from_bytes=receipt.resumed_from_bytes,
                signature=receipt.signature,
                checksum_mode=receipt.checksum_mode.value,
                dual_fetch_verified=receipt.dual_fetch_verified,
                verification_method=f"{spec.checksum_authority.value}+signature",
                authenticity_disclaimer=receipt.authenticity_disclaimer,
                upstream_md5_hex=receipt.upstream_md5_hex,
                etag=receipt.etag,
                last_modified=receipt.last_modified,
                redirect_chain=receipt.redirect_chain,
                status="DOWNLOADED_AND_VERIFIED",
            )

        decision_ids = tuple(sorted({d.decision_id for d in decisions_by_asset.values()}))
        written_receipt = self._write_receipt_json(
            receipt_path=effective_receipt_path,
            owner_signoff_ref=approval.owner_signoff_ref or ",".join(decision_ids),
            decision_ids=decision_ids,
            group_ids=(),
            entries=receipt_entries,
        )

        if run_post_validation:
            validator = StagingValidator(
                data_root=self._data_root,
                raw_root=self._raw_root,
                kernels_root=self._kernels_root,
                receipt_path=written_receipt,
                groups_registry=self._groups,
            )
            report = validator.validate_assets(
                tuple(a.asset_id for a in target_assets),
                require_receipt_for_unpinned=True,
                strict_expected_dimensions=strict_expected_dimensions,
            )
            if not report.passed:
                raise StagingValidationError(
                    "Post-download asset validation failed:\n" + "\n".join(report.summary_lines())
                )

        return GroupAcquisitionOutcome(
            group_ids=(),
            outcomes=tuple(outcomes),
            receipt_path=written_receipt,
        )

    def _write_receipt_json(
        self,
        *,
        receipt_path: Path,
        owner_signoff_ref: str,
        decision_ids: tuple[str, ...] = (),
        group_ids: tuple[str, ...],
        entries: dict[str, dict[str, Any]],
    ) -> Path:
        receipt_payload = {
            "schema_version": STAGING_RECEIPT_SCHEMA_VERSION,
            "software_version": STAGING_SOFTWARE_VERSION,
            "generated_at_utc": datetime.now(UTC).isoformat(),
            "owner_signoff_ref": owner_signoff_ref,
            "decision_ids": list(decision_ids),
            "groups": list(group_ids),
            "assets": dict(sorted(entries.items())),
        }
        raw_text = json.dumps(receipt_payload, indent=2, sort_keys=True) + "\n"
        encoded = raw_text.encode("utf-8")
        if len(encoded) > MAX_STAGING_RECEIPT_BYTES:
            raise AcquisitionGovernanceError(
                f"Staging receipt size {len(encoded)} B exceeds 1 MiB repository manifest ceiling."
            )
        digest = hashlib.sha256(encoded).hexdigest()
        receipt_payload["receipt_sha256"] = digest
        final_text = json.dumps(receipt_payload, indent=2, sort_keys=True) + "\n"
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_tmp = tempfile.mkstemp(
            prefix=f".{receipt_path.name}.",
            suffix=".tmp",
            dir=str(receipt_path.parent),
        )
        tmp_path = Path(raw_tmp)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(final_text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, receipt_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
        return receipt_path


class StagingValidator:
    """Fail-closed pre-pipeline validator for staged rasters, companions, labels, and kernels."""

    def __init__(
        self,
        *,
        data_root: Path | None = None,
        raw_root: Path | None = None,
        kernels_root: Path | None = None,
        receipt_path: Path | None = None,
        groups_registry: dict[str, StagingGroupSpec] | None = None,
    ) -> None:
        self._data_root = (data_root if data_root is not None else default_data_root()).resolve()
        self._raw_root = raw_root
        self._kernels_root = kernels_root
        self._receipt_path = receipt_path
        self._groups = groups_registry if groups_registry is not None else NASA_STAGING_GROUPS

    def _load_receipts(self) -> dict[str, dict[str, Any]]:
        if self._receipt_path is None:
            return {}
        if not self._receipt_path.is_file():
            raise StagingValidationError(
                f"Specified staging receipt file does not exist: '{self._receipt_path}'."
            )
        data = json.loads(self._receipt_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            _verify_receipt_payload_signature(data)
        assets = data.get("assets", {}) if isinstance(data, dict) else {}
        return dict(assets) if isinstance(assets, dict) else {}

    def _inspect_and_validate_raster(
        self,
        spec: StagedAssetSpec,
        target_path: Path,
        *,
        strict_expected_dimensions: bool,
        inspect_raster_content: bool,
        checks_passed: list[str],
        errors: list[str],
        warnings: list[str],
    ) -> RasterMetadata | None:
        """Decode raster metadata/blocks and enforce CRS, NoData, and BandRole constraints."""
        try:
            raster_meta = inspect_raster(
                target_path,
                inspect_content=inspect_raster_content,
                band_role=spec.band_role,
            )
            checks_passed.append("raster_open_and_decode")
        except RasterInspectionError as error:
            errors.append(f"Raster inspection failed for '{spec.relative_path}': {error}")
            return None

        if not raster_meta.base_ifd_selected:
            errors.append("Base full-resolution IFD 0 was not selected.")
        if strict_expected_dimensions and spec.expected_dimensions is not None:
            obs_dims = (raster_meta.width, raster_meta.height)
            if obs_dims != spec.expected_dimensions:
                errors.append(
                    f"Raster dimensions {obs_dims} != expected {spec.expected_dimensions}."
                )
            else:
                checks_passed.append("raster_dimensions")

        if not raster_meta.crs_wkt:
            errors.append(f"Missing CRS WKT on lunar raster '{spec.relative_path}'.")
        else:
            try:
                parsed_crs = parse_lunar_polar_stereographic_crs(
                    raster_meta.crs_wkt,
                    require_moon_me_or_spherical_moon=True,
                )
                if not parsed_crs.provisional:
                    errors.append(
                        "Lunar CRS unexpectedly marked non-provisional before gate approval."
                    )
                checks_passed.append("lunar_crs")
            except GeodesyError as error:
                errors.append(f"Invalid lunar CRS on '{spec.relative_path}': {error}")

        if spec.band_role is BandRole.ELEVATION and raster_meta.nodata is None:
            errors.append(f"Elevation DEM '{spec.relative_path}' omits explicit NoData.")
        for dtype_err in check_band_role_dtype(spec.band_role, raster_meta.dtypes):
            errors.append(f"{dtype_err} ('{spec.relative_path}')")
        if not inspect_raster_content:
            return raster_meta

        if (raster_meta.positive_infinity_count or 0) > 0 or (
            raster_meta.negative_infinity_count or 0
        ) > 0:
            errors.append(f"Infinite cell values detected in '{spec.relative_path}'.")
        if (raster_meta.valid_data_fraction or 0.0) <= 0.0:
            errors.append(f"Raster '{spec.relative_path}' has zero valid data cells.")
        if spec.band_role is BandRole.ELEVATION:
            if (
                raster_meta.min_physical_radius_m is None
                or raster_meta.min_physical_radius_m <= 0.0
            ):
                errors.append(f"Non-positive physical lunar radius in '{spec.relative_path}'.")
            if (
                raster_meta.min_elevation_m is not None and raster_meta.min_elevation_m < -15_000.0
            ) or (
                raster_meta.max_elevation_m is not None and raster_meta.max_elevation_m > 15_000.0
            ):
                errors.append(
                    f"Elevation bounds [{raster_meta.min_elevation_m}, "
                    f"{raster_meta.max_elevation_m}] m outside plausible "
                    "lunar surface domain [-15000, +15000] m."
                )
        else:
            role_errors, role_warnings = check_band_role_domain(
                spec.band_role,
                raster_meta.dtypes,
                raster_meta.min_elevation_m,
                raster_meta.max_elevation_m,
            )
            errors.extend(f"{msg} ('{spec.relative_path}')" for msg in role_errors)
            warnings.extend(role_warnings)
        checks_passed.append("physical_domain")
        return raster_meta

    def validate_asset(
        self,
        spec: StagedAssetSpec,
        *,
        strict_byte_sizes: bool = True,
        strict_expected_dimensions: bool = True,
        require_receipt_for_unpinned: bool = True,
        receipt_entries: dict[str, dict[str, Any]] | None = None,
        inspect_raster_content: bool = True,
    ) -> AssetValidationResult:
        """Validate presence, governance, integrity, format, CRS, and domain of one asset."""
        checks_passed: list[str] = []
        errors: list[str] = []
        warnings: list[str] = []

        gov_errors = _check_catalog_and_url_governance(spec)
        if gov_errors:
            errors.extend(gov_errors)
        else:
            checks_passed.append("product_governance")

        root = _bucket_root(
            spec.staging_bucket,
            raw_root=self._raw_root,
            kernels_root=self._kernels_root,
            data_root=self._data_root,
        )
        try:
            target_path = resolve_contained_path(root, spec.relative_path)
            checks_passed.append("path_containment")
        except ValueError as error:
            errors.append(str(error))
            return AssetValidationResult(
                asset_id=spec.asset_id,
                group_id=spec.group_id,
                product_identifier=spec.product_identifier,
                relative_path=spec.relative_path,
                passed=False,
                checks_passed=tuple(checks_passed),
                errors=tuple(errors),
            )

        if not target_path.is_file():
            errors.append(f"Missing required staged file: '{target_path}'.")
            return AssetValidationResult(
                asset_id=spec.asset_id,
                group_id=spec.group_id,
                product_identifier=spec.product_identifier,
                relative_path=spec.relative_path,
                passed=False,
                checks_passed=tuple(checks_passed),
                errors=tuple(errors),
            )
        checks_passed.append("file_present")

        observed_bytes = target_path.stat().st_size
        if observed_bytes <= 0:
            errors.append(f"Empty 0-byte staged file rejected: '{target_path}'.")
        elif strict_byte_sizes and spec.expected_bytes is not None:
            if observed_bytes != spec.expected_bytes:
                errors.append(
                    f"Byte size mismatch for '{spec.relative_path}': "
                    f"observed {observed_bytes} B != expected {spec.expected_bytes} B."
                )
            else:
                checks_passed.append("exact_byte_size")
        elif spec.kernel_role is not None:
            role_cap = max_bytes_for_role(spec.kernel_role)
            if observed_bytes > role_cap:
                errors.append(
                    f"Kernel '{spec.relative_path}' exceeds role cap "
                    f"({observed_bytes} > {role_cap})."
                )
            else:
                checks_passed.append("kernel_size_cap")

        # Companion file existence check
        missing_comp = False
        for comp_rel in spec.required_companions:
            try:
                comp_path = resolve_contained_path(root, comp_rel)
            except ValueError as error:
                errors.append(str(error))
                continue
            if not comp_path.is_file():
                missing_comp = True
                errors.append(
                    f"Missing required companion '{comp_rel}' for '{spec.relative_path}'."
                )

        if spec.required_companions and not missing_comp:
            checks_passed.append("companions_present")

        # Container / magic / SPICE / PDS3 format verification
        try:
            inspect_and_validate_payload(
                target_path,
                expect_binary_raster=spec.is_raster_tiff,
                expected_format=spec.expected_format,
                staging_root=root,
            )
            checks_passed.append("payload_format")
        except AcquisitionGovernanceError as error:
            errors.append(str(error))
            return AssetValidationResult(
                asset_id=spec.asset_id,
                group_id=spec.group_id,
                product_identifier=spec.product_identifier,
                relative_path=spec.relative_path,
                passed=False,
                checks_passed=tuple(checks_passed),
                errors=tuple(errors),
                observed_bytes=observed_bytes,
            )

        # Cryptographic SHA-256 and mandatory staging receipt verification
        observed_sha = sha256_file(target_path)
        receipt_map = receipt_entries or {}
        rec = receipt_map.get(spec.asset_id)
        if spec.expected_sha256 is not None:
            if observed_sha.lower() != spec.expected_sha256.lower():
                errors.append(
                    f"SHA-256 mismatch for '{spec.relative_path}': "
                    f"{observed_sha} != {spec.expected_sha256}."
                )
            else:
                checks_passed.append("pinned_sha256")
        if (
            spec.checksum_authority is not ChecksumAuthority.UPSTREAM_PINNED
            or spec.expected_sha256 is None
        ):
            if rec is not None or require_receipt_for_unpinned:
                rec_errors = _validate_receipt_record(spec, rec, observed_sha, observed_bytes)
                if rec_errors:
                    errors.extend(rec_errors)
                else:
                    checks_passed.append("receipt_sha256")
            else:
                warnings.append("No receipt enforced because require_receipt_for_unpinned=False.")

        raster_meta = (
            self._inspect_and_validate_raster(
                spec,
                target_path,
                strict_expected_dimensions=strict_expected_dimensions,
                inspect_raster_content=inspect_raster_content,
                checks_passed=checks_passed,
                errors=errors,
                warnings=warnings,
            )
            if spec.is_raster_tiff
            else None
        )

        return AssetValidationResult(
            asset_id=spec.asset_id,
            group_id=spec.group_id,
            product_identifier=spec.product_identifier,
            relative_path=spec.relative_path,
            passed=not errors,
            checks_passed=tuple(checks_passed),
            errors=tuple(errors),
            warnings=tuple(warnings),
            observed_bytes=observed_bytes,
            observed_sha256=observed_sha,
            metadata=raster_meta,
        )

    def _validate_companion_alignment(
        self,
        group: StagingGroupSpec,
        asset_by_rel: dict[str, AssetValidationResult],
        cross_errors: list[str],
        cross_warnings: list[str],
    ) -> None:
        target_rel = group.companion_alignment_target
        if target_rel is None or target_rel not in asset_by_rel:
            return
        primary_res = asset_by_rel[target_rel]
        primary_meta = primary_res.metadata
        if primary_meta is None:
            return
        try:
            primary_crs = parse_lunar_polar_stereographic_crs(
                primary_meta.crs_wkt or "", require_moon_me_or_spherical_moon=True
            )
        except GeodesyError:
            return

        for spec in group.assets:
            is_comp = spec.payload_kind is PayloadKind.GEOTIFF_COMPANION
            if spec.relative_path == target_rel or not is_comp:
                continue
            comp_res = asset_by_rel.get(spec.relative_path)
            if comp_res is None or comp_res.metadata is None:
                continue
            comp_meta = comp_res.metadata
            if (comp_meta.width, comp_meta.height) != (
                primary_meta.width,
                primary_meta.height,
            ):
                cross_errors.append(
                    f"Companion '{spec.relative_path}' grid ({comp_meta.width}x"
                    f"{comp_meta.height}) != primary '{target_rel}' "
                    f"({primary_meta.width}x{primary_meta.height})."
                )
            if not np.allclose(comp_meta.transform, primary_meta.transform, rtol=0.0, atol=1e-6):
                cross_errors.append(
                    f"Companion '{spec.relative_path}' transform diverges from '{target_rel}'."
                )
            if not np.allclose(comp_meta.bounds, primary_meta.bounds, rtol=0.0, atol=1e-4):
                cross_errors.append(
                    f"Companion '{spec.relative_path}' bounds diverge from '{target_rel}'."
                )
            if comp_meta.crs_wkt:
                try:
                    comp_crs = parse_lunar_polar_stereographic_crs(
                        comp_meta.crs_wkt, require_moon_me_or_spherical_moon=True
                    )
                    lat_diff = abs(
                        comp_crs.latitude_of_origin_deg - primary_crs.latitude_of_origin_deg
                    )
                    lon_diff = abs(comp_crs.central_meridian_deg - primary_crs.central_meridian_deg)
                    if (
                        abs(comp_crs.radius_m - primary_crs.radius_m) > 1.0
                        or lat_diff > 1e-6
                        or lon_diff > 1e-6
                    ):
                        cross_errors.append(
                            f"Companion '{spec.relative_path}' projection diverges "
                            f"from '{target_rel}'."
                        )
                except GeodesyError:
                    pass
            if (
                comp_meta.pixel_registration is not PixelRegistration.UNKNOWN
                and primary_meta.pixel_registration is not PixelRegistration.UNKNOWN
                and comp_meta.pixel_registration is not primary_meta.pixel_registration
            ):
                cross_errors.append(
                    f"Companion '{spec.relative_path}' pixel registration "
                    f"({comp_meta.pixel_registration.value}) != '{target_rel}' "
                    f"({primary_meta.pixel_registration.value})."
                )
            elif (
                comp_meta.pixel_registration is PixelRegistration.UNKNOWN
                or primary_meta.pixel_registration is PixelRegistration.UNKNOWN
            ):
                cross_warnings.append(
                    f"AREA_OR_POINT missing on '{spec.relative_path}' or '{target_rel}'."
                )

    def validate_assets(
        self,
        asset_ids: tuple[str, ...] | list[str],
        *,
        strict_byte_sizes: bool = True,
        strict_expected_dimensions: bool = True,
        require_receipt_for_unpinned: bool = True,
        inspect_raster_content: bool = True,
    ) -> StagingValidationReport:
        """Validate an explicit subset of catalogued assets independently."""
        receipt_entries = self._load_receipts()
        results: list[AssetValidationResult] = []
        asset_by_rel: dict[str, AssetValidationResult] = {}
        cross_errors: list[str] = []
        cross_warnings: list[str] = []

        assets_lookup = {a.asset_id: a for g in self._groups.values() for a in g.assets}
        for aid in asset_ids:
            spec = assets_lookup.get(aid) or NASA_STAGING_ASSETS_BY_ID.get(aid)
            if spec is None:
                raise StagingValidationError(f"Unknown asset identifier: '{aid}'.")
            res = self.validate_asset(
                spec,
                strict_byte_sizes=strict_byte_sizes,
                strict_expected_dimensions=strict_expected_dimensions,
                require_receipt_for_unpinned=require_receipt_for_unpinned,
                receipt_entries=receipt_entries,
                inspect_raster_content=inspect_raster_content,
            )
            results.append(res)
            asset_by_rel[spec.relative_path] = res

        # Cross-validate PDS3 label pairs if both are in validated assets
        for group in self._groups.values():
            if group.primary_label_pair is not None:
                lbl_rel, tif_rel = group.primary_label_pair
                if lbl_rel in asset_by_rel and tif_rel in asset_by_rel:
                    lbl_res = asset_by_rel[lbl_rel]
                    tif_res = asset_by_rel[tif_rel]
                    if lbl_res.passed and tif_res.passed:
                        root = _bucket_root(
                            StagingBucket.RAW,
                            raw_root=self._raw_root,
                            kernels_root=self._kernels_root,
                            data_root=self._data_root,
                        )
                        lbl_path = resolve_contained_path(root, lbl_rel)
                        tif_path = resolve_contained_path(root, tif_rel)
                        try:
                            cross_validate_pds_label_with_geotiff(lbl_path, tif_path)
                        except PdsLabelError as error:
                            cross_errors.append(
                                "PDS3 label cross-validation failed "
                                f"({lbl_rel} <-> {tif_rel}): {error}"
                            )

        passed = bool(results) and all(r.passed for r in results) and not cross_errors
        return StagingValidationReport(
            group_ids=(),
            passed=passed,
            asset_results=tuple(results),
            cross_group_errors=tuple(cross_errors),
            cross_group_warnings=tuple(cross_warnings),
        )

    def validate_groups(
        self,
        group_ids: tuple[str, ...] | list[str] = PIPELINE_REQUIRED_GROUPS,
        *,
        strict_byte_sizes: bool = True,
        strict_expected_dimensions: bool = True,
        require_receipt_for_unpinned: bool = True,
        enforce_group_dependencies: bool = True,
        inspect_raster_content: bool = True,
        check_multiscale_overlap: bool = True,
        max_blend_step_m: float = 5.0,
        _visited_deps: frozenset[str] = frozenset(),
    ) -> StagingValidationReport:
        """Validate completeness, integrity, alignment, and deps before pipeline runs."""
        ordered_groups = _expand_requested_groups(tuple(group_ids), self._groups)
        receipt_entries = self._load_receipts()

        results: list[AssetValidationResult] = []
        cross_errors: list[str] = []
        cross_warnings: list[str] = []
        asset_by_rel: dict[str, AssetValidationResult] = {}

        for gid in ordered_groups:
            group = self._groups[gid]
            for asset in group.assets:
                res = self.validate_asset(
                    asset,
                    strict_byte_sizes=strict_byte_sizes,
                    strict_expected_dimensions=strict_expected_dimensions,
                    require_receipt_for_unpinned=require_receipt_for_unpinned,
                    receipt_entries=receipt_entries,
                    inspect_raster_content=inspect_raster_content,
                )
                results.append(res)
                asset_by_rel[asset.relative_path] = res

            # PDS3 .LBL vs GeoTIFF cross-validation
            if group.primary_label_pair is not None:
                lbl_rel, tif_rel = group.primary_label_pair
                lbl_res = asset_by_rel.get(lbl_rel)
                tif_res = asset_by_rel.get(tif_rel)
                if lbl_res and tif_res and lbl_res.passed and tif_res.passed:
                    raw_root = _bucket_root(
                        group.staging_bucket,
                        raw_root=self._raw_root,
                        kernels_root=self._kernels_root,
                        data_root=self._data_root,
                    )
                    lbl_path = resolve_contained_path(raw_root, lbl_rel)
                    tif_path = resolve_contained_path(raw_root, tif_rel)
                    try:
                        cross_validate_pds_label_with_geotiff(lbl_path, tif_path)
                    except PdsLabelError as error:
                        cross_errors.append(
                            f"PDS3/GeoTIFF cross-validation failed "
                            f"({lbl_rel} vs {tif_rel}): {error}"
                        )

            self._validate_companion_alignment(group, asset_by_rel, cross_errors, cross_warnings)

        # Inter-group dependency checks (either in requested set or valid on disk)
        if enforce_group_dependencies:
            checked_here = set(ordered_groups)
            failed_here = {res.group_id for res in results if not res.passed}
            for gid in ordered_groups:
                for dep_gid in self._groups[gid].depends_on_groups:
                    if dep_gid in checked_here:
                        if dep_gid in failed_here:
                            cross_errors.append(
                                f"Group '{gid}' depends on '{dep_gid}', which failed validation."
                            )
                        continue
                    if dep_gid in _visited_deps:
                        continue
                    dep_report = self.validate_groups(
                        (dep_gid,),
                        strict_byte_sizes=strict_byte_sizes,
                        strict_expected_dimensions=strict_expected_dimensions,
                        require_receipt_for_unpinned=require_receipt_for_unpinned,
                        enforce_group_dependencies=True,
                        inspect_raster_content=inspect_raster_content,
                        check_multiscale_overlap=False,
                        _visited_deps=_visited_deps | {gid},
                    )
                    if not dep_report.passed:
                        cross_errors.append(
                            f"Group '{gid}' missing/invalid prerequisite group '{dep_gid}'."
                        )

        # Multi-scale DEM tier resolution & spatial overlap verification
        tier_groups = sorted(
            (
                self._groups[gid]
                for gid in ordered_groups
                if self._groups[gid].tier_order is not None
                and self._groups[gid].primary_dem_relative_path is not None
            ),
            key=lambda g: int(g.tier_order or 0),
        )
        raw_root = _bucket_root(
            StagingBucket.RAW,
            raw_root=self._raw_root,
            kernels_root=self._kernels_root,
            data_root=self._data_root,
        )
        for fine_group, coarse_group in zip(tier_groups, tier_groups[1:]):
            fine_rel = fine_group.primary_dem_relative_path or ""
            coarse_rel = coarse_group.primary_dem_relative_path or ""
            fine_res = asset_by_rel.get(fine_rel)
            coarse_res = asset_by_rel.get(coarse_rel)
            if (
                not fine_res
                or not coarse_res
                or not fine_res.passed
                or not coarse_res.passed
                or fine_res.metadata is None
                or coarse_res.metadata is None
            ):
                continue
            if fine_res.metadata.resolution[0] >= coarse_res.metadata.resolution[0]:
                cross_errors.append(
                    f"Tier resolution not strictly monotonic: '{fine_rel}' "
                    f"({fine_res.metadata.resolution[0]} m) >= '{coarse_rel}' "
                    f"({coarse_res.metadata.resolution[0]} m)."
                )
            if check_multiscale_overlap:
                fine_path = resolve_contained_path(raw_root, fine_rel)
                coarse_path = resolve_contained_path(raw_root, coarse_rel)
                diag = validate_multiscale_overlap(
                    fine_path, coarse_path, max_blend_step_m=max_blend_step_m
                )
                if diag.status in {
                    MultiscaleOverlapStatus.INCOMPATIBLE_CRS_OR_DATUM,
                    MultiscaleOverlapStatus.INCOMPATIBLE_REGISTRATION,
                    MultiscaleOverlapStatus.NO_OVERLAP,
                }:
                    cross_errors.append(
                        f"Multi-scale overlap {diag.status.value} "
                        f"({fine_rel} vs {coarse_rel}): {diag.note}"
                    )
                elif diag.status is MultiscaleOverlapStatus.INCOMPATIBLE_STEP_DISCONTINUITY:
                    cross_warnings.append(
                        f"Multi-scale overlap {diag.status.value} "
                        f"({fine_rel} vs {coarse_rel}): {diag.note}"
                    )

        overall_passed = bool(results) and all(r.passed for r in results) and not cross_errors
        return StagingValidationReport(
            group_ids=ordered_groups,
            passed=overall_passed,
            asset_results=tuple(results),
            cross_group_errors=tuple(cross_errors),
            cross_group_warnings=tuple(cross_warnings),
        )


def require_valid_staged_groups(
    group_ids: tuple[str, ...] | list[str] = PIPELINE_REQUIRED_GROUPS,
    *,
    data_root: Path | None = None,
    raw_root: Path | None = None,
    kernels_root: Path | None = None,
    receipt_path: Path | None = None,
    strict_byte_sizes: bool = True,
    strict_expected_dimensions: bool = True,
    require_receipt_for_unpinned: bool = True,
    enforce_group_dependencies: bool = True,
    inspect_raster_content: bool = True,
    check_multiscale_overlap: bool = True,
    max_blend_step_m: float = 5.0,
    groups_registry: dict[str, StagingGroupSpec] | None = None,
) -> StagingValidationReport:
    """Validate required NASA staged assets and fail closed with ``StagingValidationError``."""
    validator = StagingValidator(
        data_root=data_root,
        raw_root=raw_root,
        kernels_root=kernels_root,
        receipt_path=receipt_path,
        groups_registry=groups_registry,
    )
    report = validator.validate_groups(
        group_ids,
        strict_byte_sizes=strict_byte_sizes,
        strict_expected_dimensions=strict_expected_dimensions,
        require_receipt_for_unpinned=require_receipt_for_unpinned,
        enforce_group_dependencies=enforce_group_dependencies,
        inspect_raster_content=inspect_raster_content,
        check_multiscale_overlap=check_multiscale_overlap,
        max_blend_step_m=max_blend_step_m,
    )
    if not report.passed:
        raise StagingValidationError("\n".join(report.summary_lines()))
    return report


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m simulator.acquisition.staging",
        description="Aurora fail-closed NASA staging validator and governed downloader.",
    )
    parser.add_argument(
        "--data-root",
        type=Path,
        default=None,
        help="Override local data/ root directory (default: repo data/).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List manifest groups, automation modes, and approval posture.")

    val = sub.add_parser("validate", help="Validate locally staged NASA datasets.")
    val.add_argument(
        "--groups",
        nargs="+",
        default=None,
        help="One or more staging groups to validate (defaults to all required pipeline groups).",
    )
    val.add_argument(
        "--assets",
        nargs="+",
        default=None,
        help="One or more individual asset identifiers to validate independently.",
    )
    val.add_argument("--receipt", type=Path, default=None)
    val.add_argument(
        "--require-receipt",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Require cryptographic staging receipt for assets lacking upstream SHA-256.",
    )
    val.add_argument("--header-only", action="store_true")
    val.add_argument("--no-deps", action="store_true")

    acq = sub.add_parser(
        "acquire",
        help="Download and stage explicitly owner-approved NASA products (disabled by default).",
    )
    acq.add_argument(
        "--groups",
        nargs="+",
        default=None,
        help="One or more staging groups to acquire.",
    )
    acq.add_argument(
        "--assets",
        nargs="+",
        default=None,
        help="One or more individual asset identifiers to acquire.",
    )
    acq.add_argument("--decision-file", type=Path, default=None)
    acq.add_argument("--approve-product", action="append", default=[])
    acq.add_argument("--approve-asset", action="append", default=[])
    acq.add_argument("--owner-signoff", default="")
    acq.add_argument("--enable-network-execution", action="store_true")
    acq.add_argument("--allow-conditional-zenodo", action="store_true")
    acq.add_argument("--allow-conditional-roi", action="store_true")
    acq.add_argument("--allow-deferred-spice", action="store_true")
    acq.add_argument("--receipt", type=Path, default=None)
    acq.add_argument("--no-deps", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint keeping network execution disabled by default."""
    args = _build_cli_parser().parse_args(argv)
    if args.command == "list":
        for gid, group in NASA_STAGING_GROUPS.items():
            total = sum(a.expected_bytes or 0 for a in group.assets)
            print(f"{gid}: {group.title} ({len(group.assets)} files, known {total:,} B)")
            for asset in group.assets:
                print(
                    f"  - {asset.asset_id}: {asset.relative_path} | "
                    f"{asset.product_identifier} | {asset.governance_state.value} | "
                    f"{asset.automation_mode.value}"
                )
        return 0

    if args.command == "validate":
        validator = StagingValidator(data_root=args.data_root, receipt_path=args.receipt)
        if args.assets:
            report = validator.validate_assets(
                args.assets,
                require_receipt_for_unpinned=args.require_receipt,
                inspect_raster_content=not args.header_only,
            )
        else:
            target_groups = (
                args.groups if args.groups is not None else list(PIPELINE_REQUIRED_GROUPS)
            )
            report = validator.validate_groups(
                target_groups,
                require_receipt_for_unpinned=args.require_receipt,
                inspect_raster_content=not args.header_only,
                enforce_group_dependencies=not args.no_deps,
            )
        print("\n".join(report.summary_lines()))
        return 0 if report.passed else 1

    if args.command == "acquire":
        if not args.groups and not args.assets:
            print(
                "Acquisition blocked/failed: At least one of --groups or --assets is required.",
                file=sys.stderr,
            )
            return 2
        try:
            decision_records = (
                _load_step7_decision_records(args.decision_file)
                if args.decision_file is not None
                else ()
            )
            approval = ProductAcquisitionApproval(
                decision_records=decision_records,
                approved_product_identifiers=frozenset(args.approve_product),
                approved_asset_ids=frozenset(args.approve_asset),
                network_execution_enabled=bool(args.enable_network_execution),
                owner_signoff_ref=str(args.owner_signoff),
                allow_conditional_zenodo=bool(args.allow_conditional_zenodo),
                allow_conditional_pgda_roi=bool(args.allow_conditional_roi),
                allow_deferred_spice_kernels=bool(args.allow_deferred_spice),
            )
            transport = (
                UrllibHttpTransport(allow_conditional_zenodo=bool(args.allow_conditional_zenodo))
                if args.enable_network_execution
                else None
            )
            service = AutomatedNasaStagingService(
                data_root=args.data_root,
                transport=transport,
            )
            if args.assets:
                outcome = service.stage_assets(
                    args.assets,
                    approval=approval,
                    receipt_path=args.receipt,
                )
            else:
                outcome = service.stage_groups(
                    args.groups,
                    approval=approval,
                    receipt_path=args.receipt,
                    enforce_group_dependencies=not args.no_deps,
                )
        except (AcquisitionGovernanceError, StagingValidationError, ValueError) as error:
            print(f"Acquisition blocked/failed: {error}", file=sys.stderr)
            return 2
        for item in outcome.outcomes:
            print(
                f"[{item.status}] {item.asset_id} -> {item.relative_path} "
                f"({item.total_bytes} B, sha256={item.sha256_hex})"
            )
        return 0 if outcome.all_succeeded else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
