"""G2/G3 controlled NASA terrain acquisition guards, PDS label verification, and downloader."""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

from simulator.acquisition.client import (
    AcquisitionReceipt,
    AcquisitionRequest,
    ChecksumVerificationMode,
    ControlledNasaDownloader,
    HttpStreamResponse,
    HttpTransport,
    UrllibHttpTransport,
    inspect_and_validate_payload,
    safe_extract_tgz,
)
from simulator.acquisition.guards import (
    AcquisitionGovernanceError,
    validate_acquisition_url,
    validate_http_response_preflight,
    validate_redirect_chain,
    validate_safe_archive_member,
)
from simulator.acquisition.pds_labels import (
    PdsLabelError,
    PdsPolarStereographicMetadata,
    cross_validate_pds_label_with_geotiff,
    parse_pds3_label,
)
from simulator.acquisition.readiness import (
    BASELINE_CONTROL_SAMPLE_EXPECTATIONS,
    STAGE_1_SITE01_EXPECTATIONS,
    STAGE_2_PGDA90_80M_EXPECTATIONS,
    STAGE_3_PGDA90_240M_EXPECTATIONS,
    StagedFileReport,
    StageFileExpectation,
    StageFileStatus,
    StageReadinessSummary,
    default_data_root,
    evaluate_stage_readiness,
    evaluate_staged_file,
    real_data_tests_enabled,
    resolve_contained_path,
)

if TYPE_CHECKING:
    from simulator.acquisition.staging import (
        BASELINE_CONTROL_ASSETS,
        NASA_STAGING_ASSET_SPECS,
        NASA_STAGING_GROUPS,
        PIPELINE_REQUIRED_GROUPS,
        SPICE_CANDIDATE_BASELINE_ASSETS,
        STAGE_1_SITE01_ASSETS,
        STAGE_2_PGDA90_80M_ASSETS,
        STAGE_3_PGDA90_240M_ASSETS,
        AssetAcquisitionOutcome,
        AssetValidationResult,
        AutomatedNasaStagingService,
        AutomationMode,
        ChecksumAuthority,
        GovernanceApprovalState,
        GroupAcquisitionOutcome,
        PayloadKind,
        ProductAcquisitionApproval,
        StagedAssetSpec,
        StagingBucket,
        StagingGroupSpec,
        StagingValidationError,
        StagingValidationReport,
        StagingValidator,
        Step7DecisionRecord,
        require_valid_staged_groups,
    )

_LAZY_STAGING_EXPORTS: frozenset[str] = frozenset(
    {
        "BASELINE_CONTROL_ASSETS",
        "NASA_STAGING_ASSET_SPECS",
        "NASA_STAGING_GROUPS",
        "PIPELINE_REQUIRED_GROUPS",
        "SPICE_CANDIDATE_BASELINE_ASSETS",
        "STAGE_1_SITE01_ASSETS",
        "STAGE_2_PGDA90_80M_ASSETS",
        "STAGE_3_PGDA90_240M_ASSETS",
        "AssetAcquisitionOutcome",
        "AssetValidationResult",
        "AutomatedNasaStagingService",
        "AutomationMode",
        "ChecksumAuthority",
        "GovernanceApprovalState",
        "GroupAcquisitionOutcome",
        "PayloadKind",
        "ProductAcquisitionApproval",
        "StagedAssetSpec",
        "StagingBucket",
        "StagingGroupSpec",
        "StagingValidationError",
        "StagingValidationReport",
        "StagingValidator",
        "Step7DecisionRecord",
        "require_valid_staged_groups",
    }
)


def __getattr__(name: str) -> Any:
    if name in _LAZY_STAGING_EXPORTS:
        mod = import_module("simulator.acquisition.staging")
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(__all__))


__all__ = [
    "AcquisitionGovernanceError",
    "AcquisitionReceipt",
    "AcquisitionRequest",
    "AssetAcquisitionOutcome",
    "AssetValidationResult",
    "AutomatedNasaStagingService",
    "AutomationMode",
    "BASELINE_CONTROL_ASSETS",
    "BASELINE_CONTROL_SAMPLE_EXPECTATIONS",
    "ChecksumAuthority",
    "ChecksumVerificationMode",
    "ControlledNasaDownloader",
    "GovernanceApprovalState",
    "GroupAcquisitionOutcome",
    "HttpStreamResponse",
    "HttpTransport",
    "NASA_STAGING_ASSET_SPECS",
    "NASA_STAGING_GROUPS",
    "PIPELINE_REQUIRED_GROUPS",
    "PayloadKind",
    "PdsLabelError",
    "PdsPolarStereographicMetadata",
    "ProductAcquisitionApproval",
    "SPICE_CANDIDATE_BASELINE_ASSETS",
    "STAGE_1_SITE01_ASSETS",
    "STAGE_1_SITE01_EXPECTATIONS",
    "STAGE_2_PGDA90_80M_ASSETS",
    "STAGE_2_PGDA90_80M_EXPECTATIONS",
    "STAGE_3_PGDA90_240M_ASSETS",
    "STAGE_3_PGDA90_240M_EXPECTATIONS",
    "StageFileExpectation",
    "StageFileStatus",
    "StageReadinessSummary",
    "StagedAssetSpec",
    "StagedFileReport",
    "StagingBucket",
    "StagingGroupSpec",
    "StagingValidationError",
    "StagingValidationReport",
    "StagingValidator",
    "Step7DecisionRecord",
    "UrllibHttpTransport",
    "cross_validate_pds_label_with_geotiff",
    "default_data_root",
    "evaluate_stage_readiness",
    "evaluate_staged_file",
    "inspect_and_validate_payload",
    "parse_pds3_label",
    "real_data_tests_enabled",
    "require_valid_staged_groups",
    "resolve_contained_path",
    "safe_extract_tgz",
    "validate_acquisition_url",
    "validate_http_response_preflight",
    "validate_redirect_chain",
    "validate_safe_archive_member",
]
