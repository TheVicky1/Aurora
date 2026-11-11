"""G2/G3 controlled NASA terrain acquisition guards, PDS label verification, and downloader."""

from simulator.acquisition.client import (
    AcquisitionReceipt,
    AcquisitionRequest,
    ControlledNasaDownloader,
    HttpStreamResponse,
    HttpTransport,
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
)

__all__ = [
    "AcquisitionGovernanceError",
    "AcquisitionReceipt",
    "AcquisitionRequest",
    "BASELINE_CONTROL_SAMPLE_EXPECTATIONS",
    "ControlledNasaDownloader",
    "HttpStreamResponse",
    "HttpTransport",
    "PdsLabelError",
    "PdsPolarStereographicMetadata",
    "STAGE_1_SITE01_EXPECTATIONS",
    "STAGE_2_PGDA90_80M_EXPECTATIONS",
    "STAGE_3_PGDA90_240M_EXPECTATIONS",
    "StageFileExpectation",
    "StageFileStatus",
    "StageReadinessSummary",
    "StagedFileReport",
    "cross_validate_pds_label_with_geotiff",
    "default_data_root",
    "evaluate_stage_readiness",
    "evaluate_staged_file",
    "parse_pds3_label",
    "real_data_tests_enabled",
    "validate_acquisition_url",
    "validate_http_response_preflight",
    "validate_redirect_chain",
    "validate_safe_archive_member",
]
