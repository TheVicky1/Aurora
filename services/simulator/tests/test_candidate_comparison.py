"""Comprehensive unit test suite for M2.4 pairwise candidate comparison engine."""

from __future__ import annotations

import json
import math
from typing import Any

import pytest

from simulator.candidate_analysis import (
    AzimuthOutOfBoundsError,
    BatchCalculationConfiguration,
    BatchExecutionStatus,
    CandidateBatchResult,
    CandidateExecutionFailure,
    CandidateExecutionOutcome,
    CandidateExecutionProvenance,
    CandidateExecutionStatus,
    CandidateSite,
    CandidateValidationIssue,
    ComparisonEligibility,
    ComparisonEvidenceState,
    DomainDisjointnessReason,
    IncompatibilityReason,
    InsufficientEvidenceReason,
    RawInputSerializationIssueCode,
    RawInputSnapshotIssue,
    RawInputSnapshotIssueCode,
    UnavailabilityReason,
    compare_candidate_batch,
    compare_candidate_pair,
    quantize_azimuth,
)
from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState
from simulator.horizon.models import (
    HorizonDirectionResult,
    HorizonProfileResult,
    UncertaintyState,
)

# ============================================================================
# FIXTURES & HELPERS
# ============================================================================


def _config(**overrides: object) -> BatchCalculationConfiguration:
    """Build a default batch calculation configuration with optional parameter overrides."""
    values: dict[str, object] = {
        "manifest_id": "synthetic-grid",
        "observer_height_m": 2.0,
        "azimuths_deg": (0.0, 90.0, 180.0, 270.0),
        "maximum_distance_m": 1_000.0,
        "sampling_interval_m": 500.0,
    }
    values.update(overrides)
    return BatchCalculationConfiguration.model_validate(values)


def _candidate_site(candidate_id: str = "SITE-1", lon: float = 0.0) -> CandidateSite:
    """Build a valid CandidateSite model with the specified candidate identifier and longitude."""
    return CandidateSite.model_validate(
        {
            "candidate_id": candidate_id,
            "label": f"Site {candidate_id}",
            "coordinate": {
                "latitude_deg": 0.0,
                "longitude_deg": lon,
                "height_m": 10.0,
            },
        }
    )


def _direction(
    azimuth_deg: float,
    angle_deg: float | None = 1.0,
    coverage: CoverageState = CoverageState.COMPLETE,
) -> HorizonDirectionResult:
    """Build a mock HorizonDirectionResult fixture for testing."""
    return HorizonDirectionResult(
        azimuth_deg=azimuth_deg,
        coverage=coverage,
        horizon_angle_deg=angle_deg,
        controlling_coordinate=None,
        controlling_distance_m=500.0 if angle_deg is not None else None,
        controlling_elevation_m=100.0 if angle_deg is not None else None,
        source_id="synthetic-grid:1:1",
        native_resolution_m=10.0,
        angle_uncertainty_deg=None,
        uncertainty_state=UncertaintyState.UNAVAILABLE,
        requested_support_m=1_000.0,
        evaluated_support_m=1_000.0,
        last_valid_distance_m=1_000.0,
        valid_sample_count=2 if coverage is CoverageState.COMPLETE else 1,
        missing_sample_count=0 if coverage is CoverageState.COMPLETE else 1,
        missing_intervals=(),
        diagnostic="test",
    )


def _profile(
    directions: list[HorizonDirectionResult] | None = None,
    frame: str = "MOON_ME",
    convention: str = "degrees clockwise from north",
    observer_height_m: float = 2.0,
    maximum_distance_m: float = 1_000.0,
    sampling_interval_m: float = 500.0,
) -> HorizonProfileResult:
    """Build a mock HorizonProfileResult fixture with default or custom directions."""
    coord = LunarCoordinate(latitude_deg=0.0, longitude_deg=0.0, height_m=10.0, frame=frame)
    if directions is None:
        directions = [
            _direction(0.0, 1.0, CoverageState.COMPLETE),
            _direction(90.0, 2.0, CoverageState.COMPLETE),
            _direction(180.0, 1.5, CoverageState.COMPLETE),
            _direction(270.0, 0.5, CoverageState.COMPLETE),
        ]
    return HorizonProfileResult(
        observer=coord,
        observer_height_m=observer_height_m,
        maximum_distance_m=maximum_distance_m,
        sampling_interval_m=sampling_interval_m,
        azimuth_convention=convention,
        directions=tuple(directions),
    )


def _provenance(
    candidate_id: str = "SITE-1",
    manifest_id: str = "synthetic-grid",
    dataset_identity: str = "ldem_128",
    manifest_identity: str = "ldem_128_manifest",
    dataset_checksum_sha256: str = (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    ),
    observer_height_m: float = 2.0,
    azimuths_deg: tuple[float, ...] = (0.0, 90.0, 180.0, 270.0),
    maximum_distance_m: float = 1_000.0,
    sampling_interval_m: float = 500.0,
) -> CandidateExecutionProvenance:
    """Build a mock CandidateExecutionProvenance with verified dataset attributes."""
    site = _candidate_site(candidate_id)
    return CandidateExecutionProvenance(
        candidate=site,
        manifest_id=manifest_id,
        dataset_identity=dataset_identity,
        manifest_identity=manifest_identity,
        dataset_checksum_sha256=dataset_checksum_sha256,
        observer_height_m=observer_height_m,
        azimuths_deg=azimuths_deg,
        maximum_distance_m=maximum_distance_m,
        sampling_interval_m=sampling_interval_m,
    )


def _outcome_completed(
    input_index: int,
    candidate_id: str = "SITE-1",
    profile: HorizonProfileResult | None = None,
    provenance: CandidateExecutionProvenance | None = None,
) -> CandidateExecutionOutcome:
    """Build a completed CandidateExecutionOutcome fixture with profile and provenance."""
    prov = provenance or _provenance(candidate_id)
    prof = profile or _profile()
    return CandidateExecutionOutcome(
        input_index=input_index,
        candidate_id=candidate_id,
        status=CandidateExecutionStatus.COMPLETED,
        provenance=prov,
        profile=prof,
        attempt_count=1,
    )


def _outcome_rejected(
    input_index: int,
    candidate_id: str | None = None,
    issue_code: str = "COORDINATE_INVALID",
) -> CandidateExecutionOutcome:
    """Build a rejected CandidateExecutionOutcome fixture with validation issues."""
    return CandidateExecutionOutcome(
        input_index=input_index,
        candidate_id=candidate_id,
        status=CandidateExecutionStatus.REJECTED,
        validation_issues=(
            CandidateValidationIssue(
                code=issue_code,
                location=("coordinate",),
                message="Invalid coordinate",
            ),
        ),
        attempt_count=0,
    )


def _outcome_failed(
    input_index: int,
    candidate_id: str = "SITE-1",
    code: str = "M1_DATASET_UNAVAILABLE",
) -> CandidateExecutionOutcome:
    """Build a failed CandidateExecutionOutcome fixture with execution failure details."""
    prov = _provenance(candidate_id)
    return CandidateExecutionOutcome(
        input_index=input_index,
        candidate_id=candidate_id,
        status=CandidateExecutionStatus.FAILED,
        provenance=prov,
        failure=CandidateExecutionFailure(
            code=code,
            message="Dataset load error",
            retry_eligible=True,
            shared_integrity_failure=False,
            cleanup_failure=False,
        ),
        attempt_count=1,
    )


def _outcome_blocked(
    input_index: int,
    candidate_id: str = "SITE-1",
) -> CandidateExecutionOutcome:
    """Build a blocked CandidateExecutionOutcome fixture after shared integrity failure."""
    prov = _provenance(candidate_id)
    return CandidateExecutionOutcome(
        input_index=input_index,
        candidate_id=candidate_id,
        status=CandidateExecutionStatus.BLOCKED,
        provenance=prov,
        failure=CandidateExecutionFailure(
            code="SHARED_DATASET_INTEGRITY_FAILURE",
            message="blocked after integrity error",
            shared_integrity_failure=True,
        ),
        attempt_count=0,
    )


def _outcome_cancelled(
    input_index: int,
    candidate_id: str = "SITE-1",
    during_execution: bool = False,
) -> CandidateExecutionOutcome:
    """Build a cancelled CandidateExecutionOutcome fixture before or during execution."""
    prov = _provenance(candidate_id)
    return CandidateExecutionOutcome(
        input_index=input_index,
        candidate_id=candidate_id,
        status=CandidateExecutionStatus.CANCELLED,
        provenance=prov,
        failure=CandidateExecutionFailure(
            code="CANCELLED",
            message="cancelled by operator",
        ),
        attempt_count=1 if during_execution else 0,
    )


# ============================================================================
# SUITE 1: AZIMUTH QUANTIZATION & BOUNDARY CONTRACTS
# ============================================================================


class TestAzimuthQuantization:
    """Rigorous tests for quantize_azimuth adhering to M2.4-D08."""

    def test_standard_finite_quantization(self) -> None:
        assert quantize_azimuth(0.0) == 0.0
        assert quantize_azimuth(12.34567) == 12.3457
        assert quantize_azimuth(180.00004) == 180.0000
        assert quantize_azimuth(359.9999) == 359.9999

    def test_negative_zero_sanitization(self) -> None:
        key = quantize_azimuth(-0.0)
        assert key == 0.0
        assert math.copysign(1.0, key) == 1.0  # Must be positive zero

        near_zero_neg = quantize_azimuth(-0.00001)
        assert near_zero_neg == 0.0
        assert math.copysign(1.0, near_zero_neg) == 1.0

    def test_rejection_at_360_boundary(self) -> None:
        # Values that round up to 360.0 must be rejected, not wrapped to 0.0
        with pytest.raises(AzimuthOutOfBoundsError):
            quantize_azimuth(359.99996)

        with pytest.raises(AzimuthOutOfBoundsError):
            quantize_azimuth(360.0)

        with pytest.raises(AzimuthOutOfBoundsError):
            quantize_azimuth(360.0001)

    def test_negative_azimuth_rejection(self) -> None:
        with pytest.raises(AzimuthOutOfBoundsError):
            quantize_azimuth(-0.0001)

        with pytest.raises(AzimuthOutOfBoundsError):
            quantize_azimuth(-45.0)

    def test_non_finite_rejection(self) -> None:
        with pytest.raises(ValueError, match="finite"):
            quantize_azimuth(float("nan"))
        with pytest.raises(ValueError, match="finite"):
            quantize_azimuth(float("inf"))
        with pytest.raises(ValueError, match="finite"):
            quantize_azimuth(float("-inf"))


# ============================================================================
# SUITE 2: DETERMINISTIC PAIR IDENTITY & ORDERING
# ============================================================================


class TestPairIdentityAndOrdering:
    """Tests canonical ordering and collision-safe pair identity (M2.4-D02)."""

    def test_canonical_index_order_enforcement(self) -> None:
        cfg = _config()
        out_0 = _outcome_completed(0, "A")
        out_1 = _outcome_completed(1, "B")

        # Valid call: 0 < 1
        res = compare_candidate_pair(out_0, out_1, configuration=cfg)
        assert res.pair_id == "cmp:0:1:A:1:1:B"

        # Invalid call: inverted order
        with pytest.raises(ValueError, match="strictly smaller input_index"):
            compare_candidate_pair(out_1, out_0, configuration=cfg)

        # Invalid call: equal index
        with pytest.raises(ValueError, match="strictly smaller input_index"):
            compare_candidate_pair(out_0, out_0, configuration=cfg)

    def test_pair_id_with_missing_and_empty_candidate_ids(self) -> None:
        cfg = _config()
        out_0 = _outcome_rejected(0, None)
        out_1 = _outcome_rejected(1, "")
        out_2 = _outcome_rejected(2, "ALPHA")

        res_01 = compare_candidate_pair(out_0, out_1, configuration=cfg)
        assert res_01.pair_id == "cmp:0:0::1:0:"

        res_02 = compare_candidate_pair(out_0, out_2, configuration=cfg)
        assert res_02.pair_id == "cmp:0:0::2:5:ALPHA"

        res_12 = compare_candidate_pair(out_1, out_2, configuration=cfg)
        assert res_12.pair_id == "cmp:1:0::2:5:ALPHA"
        assert res_02.pair_id != res_12.pair_id

    def test_pair_id_collision_resistance_with_delimiters_and_duplicates(self) -> None:
        cfg = _config()
        # Even if IDs have colons or colons + numbers that look like indices
        out_a = _outcome_rejected(0, "1:B")
        out_b = _outcome_rejected(1, "C")
        res_ab = compare_candidate_pair(out_a, out_b, configuration=cfg)
        assert res_ab.pair_id == "cmp:0:3:1:B:1:1:C"

        # Duplicate IDs across candidates
        out_dup1 = _outcome_rejected(2, "DUPLICATE")
        out_dup2 = _outcome_rejected(5, "DUPLICATE")
        res_dup = compare_candidate_pair(out_dup1, out_dup2, configuration=cfg)
        assert res_dup.pair_id == "cmp:2:9:DUPLICATE:5:9:DUPLICATE"


# ============================================================================
# SUITE 3: LOSSLESS CANDIDATE PRESERVATION & RAW INPUT SERIALIZATION
# ============================================================================


class TestCandidatePreservationAndSerialization:
    """Tests preservation of raw submitted inputs, AST validation issues, failures (M2.4-D09)."""

    def test_preserves_validated_candidate_site(self) -> None:
        cfg = _config()
        out_a = _outcome_completed(0, "SITE-A")
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg)
        assert res.candidate_a.candidate is not None
        assert res.candidate_a.candidate.candidate_id == "SITE-A"
        assert res.candidate_a.is_schema_valid is True
        assert res.candidate_a.has_verified_receipt is True

    def test_preserves_rejected_candidate_without_fabricating_coordinates(self) -> None:
        cfg = _config()
        raw_input = {"candidate_id": "REJ-1", "bad_coord": 999.0}
        out_a = _outcome_rejected(0, "REJ-1")
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=raw_input)
        assert res.candidate_a.candidate is None
        assert res.candidate_a.is_schema_valid is False
        assert res.candidate_a.raw_input == raw_input
        assert len(res.candidate_a.validation_issues) == 1
        assert res.candidate_a.validation_issues[0].code == "COORDINATE_INVALID"

        data = res.to_dict()
        assert data["candidate_a"]["candidate"] is None
        assert data["candidate_a"]["raw_input"] == raw_input

    def test_safe_serialization_non_mapping_raw_input(self) -> None:
        cfg = _config()
        raw_non_map = "plain string input"
        out_a = _outcome_rejected(0, None)
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=raw_non_map)
        # In memory raw_input is preserved
        assert res.candidate_a.raw_input == "plain string input"
        assert res.candidate_a.raw_input_serialization_issue is not None
        assert (
            res.candidate_a.raw_input_serialization_issue.code
            is RawInputSerializationIssueCode.NON_MAPPING_RAW_INPUT
        )

        # to_dict produces valid JSON string without throwing
        data = res.to_dict()
        assert json.dumps(data)
        assert data["candidate_a"]["raw_input"] == "plain string input"
        assert (
            data["candidate_a"]["raw_input_serialization_issue"]["code"] == "NON_MAPPING_RAW_INPUT"
        )

    def test_safe_serialization_circular_reference(self) -> None:
        cfg = _config()
        circular_dict: dict[str, object] = {"a": 1}
        circular_dict["self"] = circular_dict

        out_a = _outcome_rejected(0, None)
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=circular_dict)
        data = res.to_dict()
        assert json.dumps(data)
        assert data["candidate_a"]["raw_input"] is None
        assert data["candidate_a"]["raw_input_serialization_issue"]["code"] == "CIRCULAR_REFERENCE"

    def test_safe_serialization_unsupported_python_type(self) -> None:
        class CustomClass:
            pass

        cfg = _config()
        unsupported_raw = {"field": CustomClass()}
        out_a = _outcome_rejected(0, None)
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=unsupported_raw)
        data = res.to_dict()
        assert json.dumps(data)
        assert data["candidate_a"]["raw_input"] is None
        assert data["candidate_a"]["raw_input_serialization_issue"]["code"] == "UNSUPPORTED_TYPE"
        assert (
            data["candidate_a"]["raw_input_serialization_issue"]["unsupported_type"]
            == "CustomClass"
        )

    def test_safe_serialization_non_finite_float(self) -> None:
        cfg = _config()
        nan_raw = {"val": float("nan")}
        out_a = _outcome_rejected(0, None)
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=nan_raw)
        data = res.to_dict()
        assert json.dumps(data)
        assert data["candidate_a"]["raw_input"] is None
        assert data["candidate_a"]["raw_input_serialization_issue"]["code"] == "NON_FINITE_NUMBER"

    def test_safe_serialization_non_string_dict_keys(self) -> None:
        cfg = _config()
        bad_keys_raw = {123: "value"}
        out_a = _outcome_rejected(0, None)
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=bad_keys_raw)
        data = res.to_dict()
        assert json.dumps(data)
        assert data["candidate_a"]["raw_input"] is None
        assert data["candidate_a"]["raw_input_serialization_issue"]["code"] == "NON_STRING_KEY"

    def test_raw_input_snapshot_isolates_from_external_dict_mutation(self) -> None:
        """Verify that caller mutations after comparison do NOT alter the record snapshot."""
        cfg = _config()
        raw = {"candidate_id": "A", "latitude": 85.0}
        out_a = _outcome_rejected(0, "A")
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=raw)
        assert res.candidate_a.raw_input["latitude"] == 85.0

        # Caller mutates their dictionary subsequently
        raw["latitude"] = 10.0
        raw["new_field"] = "unexpected"

        # Record snapshot must remain completely unaffected
        assert res.candidate_a.raw_input["latitude"] == 85.0
        assert "new_field" not in res.candidate_a.raw_input

    def test_raw_input_snapshot_isolates_nested_collections(self) -> None:
        """Verify that nested lists and mappings are deeply isolated from mutation."""
        cfg = _config()
        raw = {
            "candidate_id": "A",
            "nested": {"tags": ["tag1", "tag2"], "metadata": {"status": "pending"}},
        }
        out_a = _outcome_rejected(0, "A")
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=raw)

        # Mutate nested objects
        raw["nested"]["tags"].append("mutated_tag")  # type: ignore[union-attr]
        raw["nested"]["metadata"]["status"] = "tampered"  # type: ignore[index]

        # Record nested structures must remain unchanged
        assert res.candidate_a.raw_input["nested"]["tags"] == ["tag1", "tag2"]
        assert res.candidate_a.raw_input["nested"]["metadata"]["status"] == "pending"

    def test_raw_input_snapshot_preserves_circular_graph_topology(self) -> None:
        """Verify that circular references are cloned safely preserving cyclic topology."""
        cfg = _config()
        circular: dict[str, object] = {"candidate_id": "A", "val": 42}
        circular["self"] = circular

        out_a = _outcome_rejected(0, "A")
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=circular)

        snapshot = res.candidate_a.raw_input
        assert snapshot is not circular  # Disconnected from caller
        assert snapshot["self"] is snapshot  # Cyclic topology preserved
        assert snapshot["val"] == 42

        # Mutate caller object
        circular["val"] = 999
        assert snapshot["val"] == 42
        assert res.candidate_a.is_snapshot_isolated is True
        assert res.candidate_a.raw_input_snapshot_issue is None

    def test_raw_input_snapshot_records_issue_for_unsupported_custom_objects(self) -> None:
        """Verify that unsupported custom types retain data but record explicit snapshot issue."""

        class CustomClass:
            def __init__(self, value: int) -> None:
                self.value = value

        cfg = _config()
        custom_inst = CustomClass(42)
        raw = {"candidate_id": "A", "custom": custom_inst}
        out_a = _outcome_rejected(0, "A")
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=raw)

        # Custom object is retained without data loss
        assert res.candidate_a.raw_input["custom"] is custom_inst
        # Isolation is NOT silently claimed
        assert res.candidate_a.is_snapshot_isolated is False
        assert res.candidate_a.raw_input_snapshot_issue is not None
        assert isinstance(res.candidate_a.raw_input_snapshot_issue, RawInputSnapshotIssue)
        assert (
            res.candidate_a.raw_input_snapshot_issue.code
            is RawInputSnapshotIssueCode.UNSUPPORTED_TYPE
        )
        assert res.candidate_a.raw_input_snapshot_issue.unsupported_type == "CustomClass"

        # to_dict includes explicit snapshot issue
        data = res.to_dict()
        assert data["candidate_a"]["raw_input_snapshot_issue"]["code"] == "UNSUPPORTED_TYPE"

    def test_raw_input_snapshot_records_issue_for_max_depth_exceeded(self) -> None:
        """Verify that exceeding max depth limits safe recursion and records explicit issue."""
        cfg = _config()
        # Build structure nested 25 levels deep (exceeds _MAX_RAW_INPUT_DEPTH = 20)
        deep_dict: dict[str, Any] = {"leaf": 42}
        for _ in range(25):
            deep_dict = {"level": deep_dict}

        out_a = _outcome_rejected(0, "A")
        out_b = _outcome_completed(1, "SITE-B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg, raw_input_a=deep_dict)

        # Deep structure is retained
        assert res.candidate_a.raw_input is not None
        # Isolation is NOT silently claimed
        assert res.candidate_a.is_snapshot_isolated is False
        assert res.candidate_a.raw_input_snapshot_issue is not None
        assert isinstance(res.candidate_a.raw_input_snapshot_issue, RawInputSnapshotIssue)
        assert (
            res.candidate_a.raw_input_snapshot_issue.code
            is RawInputSnapshotIssueCode.MAX_DEPTH_EXCEEDED
        )


# ============================================================================
# SUITE 4: TIER 1 AVAILABILITY CHECKS
# ============================================================================


class TestTier1Availability:
    """Tests all unavailability variants and reason attributions."""

    def test_both_candidates_unavailable(self) -> None:
        cfg = _config()
        out_a = _outcome_rejected(0, "A")
        out_b = _outcome_failed(1, "B")

        res = compare_candidate_pair(out_a, out_b, configuration=cfg)
        assert res.eligibility is ComparisonEligibility.UNAVAILABLE
        assert res.unavailability_reason is UnavailabilityReason.BOTH_CANDIDATES_UNAVAILABLE
        assert res.metrics is None
        assert res.directional_comparisons is None

    def test_candidate_a_unavailability_variants(self) -> None:
        cfg = _config()
        out_b = _outcome_completed(1, "B")

        # Rejected
        res_rej = compare_candidate_pair(_outcome_rejected(0, "A"), out_b, configuration=cfg)
        assert res_rej.eligibility is ComparisonEligibility.UNAVAILABLE
        assert res_rej.unavailability_reason is UnavailabilityReason.CANDIDATE_A_REJECTED

        # Blocked
        res_blk = compare_candidate_pair(_outcome_blocked(0, "A"), out_b, configuration=cfg)
        assert res_blk.eligibility is ComparisonEligibility.UNAVAILABLE
        assert res_blk.unavailability_reason is UnavailabilityReason.CANDIDATE_A_BLOCKED

        # Cancelled before execution (attempt_count = 0)
        res_c0 = compare_candidate_pair(
            _outcome_cancelled(0, "A", during_execution=False), out_b, configuration=cfg
        )
        assert res_c0.eligibility is ComparisonEligibility.UNAVAILABLE
        assert (
            res_c0.unavailability_reason
            is UnavailabilityReason.CANDIDATE_A_CANCELLED_BEFORE_EXECUTION
        )

        # Cancelled during execution (attempt_count > 0)
        res_c1 = compare_candidate_pair(
            _outcome_cancelled(0, "A", during_execution=True), out_b, configuration=cfg
        )
        assert res_c1.eligibility is ComparisonEligibility.UNAVAILABLE
        assert (
            res_c1.unavailability_reason
            is UnavailabilityReason.CANDIDATE_A_CANCELLED_DURING_EXECUTION
        )

        # Failed
        res_fail = compare_candidate_pair(_outcome_failed(0, "A"), out_b, configuration=cfg)
        assert res_fail.eligibility is ComparisonEligibility.UNAVAILABLE
        assert res_fail.unavailability_reason is UnavailabilityReason.CANDIDATE_A_FAILED

    def test_candidate_b_unavailability_variants(self) -> None:
        cfg = _config()
        out_a = _outcome_completed(0, "A")

        res_rej = compare_candidate_pair(out_a, _outcome_rejected(1, "B"), configuration=cfg)
        assert res_rej.eligibility is ComparisonEligibility.UNAVAILABLE
        assert res_rej.unavailability_reason is UnavailabilityReason.CANDIDATE_B_REJECTED

        res_blk = compare_candidate_pair(out_a, _outcome_blocked(1, "B"), configuration=cfg)
        assert res_blk.eligibility is ComparisonEligibility.UNAVAILABLE
        assert res_blk.unavailability_reason is UnavailabilityReason.CANDIDATE_B_BLOCKED

        res_c0 = compare_candidate_pair(
            out_a, _outcome_cancelled(1, "B", during_execution=False), configuration=cfg
        )
        assert res_c0.eligibility is ComparisonEligibility.UNAVAILABLE
        assert (
            res_c0.unavailability_reason
            is UnavailabilityReason.CANDIDATE_B_CANCELLED_BEFORE_EXECUTION
        )

        res_c1 = compare_candidate_pair(
            out_a, _outcome_cancelled(1, "B", during_execution=True), configuration=cfg
        )
        assert res_c1.eligibility is ComparisonEligibility.UNAVAILABLE
        assert (
            res_c1.unavailability_reason
            is UnavailabilityReason.CANDIDATE_B_CANCELLED_DURING_EXECUTION
        )

        res_fail = compare_candidate_pair(out_a, _outcome_failed(1, "B"), configuration=cfg)
        assert res_fail.eligibility is ComparisonEligibility.UNAVAILABLE
        assert res_fail.unavailability_reason is UnavailabilityReason.CANDIDATE_B_FAILED


# ============================================================================
# SUITE 5: TIER 2 CALCULATION COMPATIBILITY CHECKS
# ============================================================================


class TestTier2Compatibility:
    """Tests tripartite dataset equivalence and simulation parameter compatibility."""

    def test_unverified_dataset_provenance_rejects_missing_receipts(self) -> None:
        cfg = _config()
        # Missing dataset checksum on candidate A
        prov_a = _provenance("A", dataset_checksum_sha256="")
        prov_b = _provenance("B")
        out_a = _outcome_completed(0, "A", provenance=prov_a)
        out_b = _outcome_completed(1, "B", provenance=prov_b)

        res = compare_candidate_pair(out_a, out_b, configuration=cfg)
        assert res.eligibility is ComparisonEligibility.INCOMPATIBLE
        assert IncompatibilityReason.UNVERIFIED_DATASET_PROVENANCE in res.incompatibility_reasons

    def test_none_does_not_equal_none_for_missing_dataset_identities(self) -> None:
        cfg = _config()
        # Both missing dataset_identity: None == None must NOT pass
        # Recreate with empty strings
        prov_a_empty = CandidateExecutionProvenance(
            candidate=_candidate_site("A"),
            manifest_id="m1",
            dataset_identity=None,
            manifest_identity="manifest_1",
            dataset_checksum_sha256="hash1",
            observer_height_m=2.0,
            azimuths_deg=(0.0, 90.0),
            maximum_distance_m=1000.0,
            sampling_interval_m=500.0,
        )
        prov_b_empty = CandidateExecutionProvenance(
            candidate=_candidate_site("B"),
            manifest_id="m1",
            dataset_identity=None,
            manifest_identity="manifest_1",
            dataset_checksum_sha256="hash1",
            observer_height_m=2.0,
            azimuths_deg=(0.0, 90.0),
            maximum_distance_m=1000.0,
            sampling_interval_m=500.0,
        )
        out_a = _outcome_completed(0, "A", provenance=prov_a_empty)
        out_b = _outcome_completed(1, "B", provenance=prov_b_empty)

        res = compare_candidate_pair(out_a, out_b, configuration=cfg)
        assert res.eligibility is ComparisonEligibility.INCOMPATIBLE
        assert IncompatibilityReason.UNVERIFIED_DATASET_PROVENANCE in res.incompatibility_reasons

    def test_tripartite_mismatches(self) -> None:
        cfg = _config()
        # Dataset identity mismatch
        res_ds = compare_candidate_pair(
            _outcome_completed(0, "A", provenance=_provenance("A", dataset_identity="dem1")),
            _outcome_completed(1, "B", provenance=_provenance("B", dataset_identity="dem2")),
            configuration=cfg,
        )
        assert IncompatibilityReason.DATASET_IDENTITY_MISMATCH in res_ds.incompatibility_reasons

        # Manifest identity mismatch
        res_man = compare_candidate_pair(
            _outcome_completed(0, "A", provenance=_provenance("A", manifest_identity="man1")),
            _outcome_completed(1, "B", provenance=_provenance("B", manifest_identity="man2")),
            configuration=cfg,
        )
        assert IncompatibilityReason.MANIFEST_IDENTITY_MISMATCH in res_man.incompatibility_reasons

        # Checksum mismatch
        res_chk = compare_candidate_pair(
            _outcome_completed(
                0, "A", provenance=_provenance("A", dataset_checksum_sha256="hashA")
            ),
            _outcome_completed(
                1, "B", provenance=_provenance("B", dataset_checksum_sha256="hashB")
            ),
            configuration=cfg,
        )
        assert IncompatibilityReason.DATASET_CHECKSUM_MISMATCH in res_chk.incompatibility_reasons

    def test_frame_and_azimuth_convention_mismatches(self) -> None:
        cfg = _config()
        prof_me = _profile(convention="degrees clockwise from north")
        prof_pa = _profile(convention="degrees clockwise from north")
        object.__setattr__(prof_pa.observer, "frame", "MOON_PA")
        prof_alt_conv = _profile(convention="counterclockwise")

        res_frame = compare_candidate_pair(
            _outcome_completed(0, "A", profile=prof_me),
            _outcome_completed(1, "B", profile=prof_pa),
            configuration=cfg,
        )
        assert IncompatibilityReason.COORDINATE_FRAME_MISMATCH in res_frame.incompatibility_reasons

        res_conv = compare_candidate_pair(
            _outcome_completed(0, "A", profile=prof_me),
            _outcome_completed(1, "B", profile=prof_alt_conv),
            configuration=cfg,
        )
        assert IncompatibilityReason.AZIMUTH_CONVENTION_MISMATCH in res_conv.incompatibility_reasons

    def test_exact_binary_configuration_mismatches(self) -> None:
        cfg = _config()
        # Height mismatch
        res_h = compare_candidate_pair(
            _outcome_completed(0, "A", provenance=_provenance("A", observer_height_m=2.0)),
            _outcome_completed(1, "B", provenance=_provenance("B", observer_height_m=2.000001)),
            configuration=cfg,
        )
        assert IncompatibilityReason.OBSERVER_HEIGHT_MISMATCH in res_h.incompatibility_reasons

        # Max distance mismatch
        res_dist = compare_candidate_pair(
            _outcome_completed(0, "A", provenance=_provenance("A", maximum_distance_m=1000.0)),
            _outcome_completed(1, "B", provenance=_provenance("B", maximum_distance_m=1000.001)),
            configuration=cfg,
        )
        assert IncompatibilityReason.MAXIMUM_DISTANCE_MISMATCH in res_dist.incompatibility_reasons

        # Sampling interval mismatch
        res_samp = compare_candidate_pair(
            _outcome_completed(0, "A", provenance=_provenance("A", sampling_interval_m=500.0)),
            _outcome_completed(1, "B", provenance=_provenance("B", sampling_interval_m=500.0001)),
            configuration=cfg,
        )
        assert IncompatibilityReason.SAMPLING_INTERVAL_MISMATCH in res_samp.incompatibility_reasons

    def test_intra_profile_duplicate_azimuth_rejection(self) -> None:
        cfg = _config()
        # Profile has directions 10.00001 and 10.00004 which both quantize to 10.0000
        dirs = [
            _direction(10.00001, 1.0),
            _direction(10.00004, 2.0),
        ]
        prof_dup = _profile(dirs)
        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=prof_dup),
            _outcome_completed(1, "B"),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.INCOMPATIBLE
        assert IncompatibilityReason.DUPLICATE_AZIMUTHS_IN_PROFILE in res.incompatibility_reasons

    def test_non_finite_azimuth_in_profile_yields_azimuth_out_of_bounds(self) -> None:
        cfg = _config()
        # Direct mutation of azimuth to float('nan') on direction
        dirs = [_direction(0.0, 1.0)]
        object.__setattr__(dirs[0], "azimuth_deg", float("nan"))
        prof_nan = _profile(dirs)
        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=prof_nan),
            _outcome_completed(1, "B"),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.INCOMPATIBLE
        assert IncompatibilityReason.AZIMUTH_OUT_OF_BOUNDS in res.incompatibility_reasons

    def test_configured_manifest_divergence_is_flagged_without_blocking_compatible_run(
        self,
    ) -> None:
        cfg = _config()
        # Different manifest_id (e.g. alias), but identical tripartite
        # dataset/checksum/manifest_identity
        prov_a = _provenance("A", manifest_id="manifest-alias-1")
        prov_b = _provenance("B", manifest_id="manifest-alias-2")

        res = compare_candidate_pair(
            _outcome_completed(0, "A", provenance=prov_a),
            _outcome_completed(1, "B", provenance=prov_b),
            configuration=cfg,
        )
        assert res.configured_manifest_divergence is True
        assert res.eligibility is ComparisonEligibility.ELIGIBLE_MUTUAL_COMPLETE


# ============================================================================
# SUITE 6: TIER 3 GEOMETRIC DOMAIN OVERLAP CHECKS
# ============================================================================


class TestTier3DomainOverlap:
    """Tests azimuth domain intersection and disjoint domain reason (M2.4-D04)."""

    def test_completely_disjoint_azimuth_requests(self) -> None:
        cfg = _config()
        dirs_a = [_direction(0.0, 1.0), _direction(45.0, 1.2)]
        dirs_b = [_direction(90.0, 2.0), _direction(180.0, 2.2)]

        prof_a = _profile(dirs_a)
        prof_b = _profile(dirs_b)

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=prof_a),
            _outcome_completed(1, "B", profile=prof_b),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.DISJOINT_DOMAIN
        assert res.disjoint_domain_reason is DomainDisjointnessReason.NO_SHARED_AZIMUTHS
        assert res.metrics is None
        assert res.directional_comparisons is None


# ============================================================================
# SUITE 7: TIER 4 NUMERICAL EVIDENCE VALIDITY & THE 7 SCENARIOS (R3)
# ============================================================================


class TestTier4NumericalEvidenceAndR3Scenarios:
    """Tests the 4x4 ray coverage truth table, R3 scenarios, and evidence metrics."""

    def test_scenario_1_all_mutual_complete(self) -> None:
        """Scenario 1: All mutual directions COMPLETE / COMPLETE."""
        cfg = _config()
        dirs_a = [
            _direction(0.0, 1.0, CoverageState.COMPLETE),
            _direction(90.0, 2.0, CoverageState.COMPLETE),
        ]
        dirs_b = [
            _direction(0.0, 0.5, CoverageState.COMPLETE),
            _direction(90.0, 1.5, CoverageState.COMPLETE),
        ]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.ELIGIBLE_MUTUAL_COMPLETE
        assert res.metrics is not None
        assert res.metrics.evidence_state is ComparisonEvidenceState.COMPLETE_EVIDENCE
        assert res.metrics.valid_comparison_directions_count == 2
        assert res.metrics.mutual_complete_directions_count == 2
        assert res.metrics.mutual_partial_directions_count == 0
        assert res.metrics.mean_angle_difference_deg == 0.5

    def test_scenario_2_partial_rays_only(self) -> None:
        """Scenario 2: All mutual directions valid, but some rays PARTIAL."""
        cfg = _config()
        dirs_a = [
            _direction(0.0, 1.0, CoverageState.COMPLETE),
            _direction(90.0, 2.0, CoverageState.PARTIAL),
        ]
        dirs_b = [
            _direction(0.0, 0.5, CoverageState.PARTIAL),
            _direction(90.0, 1.5, CoverageState.COMPLETE),
        ]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.ELIGIBLE_MUTUAL_PARTIAL
        assert res.metrics is not None
        assert res.metrics.evidence_state is ComparisonEvidenceState.PARTIAL_RAY_ONLY
        assert res.metrics.valid_comparison_directions_count == 2
        assert res.metrics.mutual_complete_directions_count == 0
        assert res.metrics.mutual_partial_directions_count == 2

    def test_scenario_3_incomplete_directions_only(self) -> None:
        """Scenario 3: Valid rays are all COMPLETE, but some mutual directions are UNKNOWN."""
        cfg = _config()
        dirs_a = [
            _direction(0.0, 1.0, CoverageState.COMPLETE),
            _direction(90.0, None, CoverageState.UNKNOWN),
        ]
        dirs_b = [
            _direction(0.0, 0.5, CoverageState.COMPLETE),
            _direction(90.0, None, CoverageState.UNKNOWN),
        ]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.ELIGIBLE_MUTUAL_PARTIAL
        assert res.metrics is not None
        assert res.metrics.evidence_state is ComparisonEvidenceState.INCOMPLETE_DIRECTIONS_ONLY
        assert res.metrics.valid_comparison_directions_count == 1
        assert res.metrics.mutual_complete_directions_count == 1
        assert res.metrics.mutual_unknown_directions_count == 1

    def test_scenario_4_partial_rays_and_incomplete_directions(self) -> None:
        """Scenario 4: Mixed - some rays PARTIAL, and some directions UNKNOWN/INVALID."""
        cfg = _config()
        dirs_a = [
            _direction(0.0, 1.0, CoverageState.PARTIAL),
            _direction(90.0, 2.0, CoverageState.COMPLETE),
            _direction(180.0, None, CoverageState.UNKNOWN),
        ]
        dirs_b = [
            _direction(0.0, 0.5, CoverageState.COMPLETE),
            _direction(90.0, 1.5, CoverageState.COMPLETE),
            _direction(180.0, None, CoverageState.UNKNOWN),
        ]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.ELIGIBLE_MUTUAL_PARTIAL
        assert res.metrics is not None
        assert (
            res.metrics.evidence_state
            is ComparisonEvidenceState.PARTIAL_RAY_AND_INCOMPLETE_DIRECTIONS
        )
        assert res.metrics.valid_comparison_directions_count == 2
        assert res.metrics.mutual_partial_directions_count == 1
        assert res.metrics.mutual_complete_directions_count == 1
        assert res.metrics.mutual_unknown_directions_count == 1

    def test_scenario_5_asymmetric_direction_validity(self) -> None:
        """Scenario 5: One candidate has angle, the other candidate has UNKNOWN or INVALID."""
        cfg = _config()
        dirs_a = [
            _direction(0.0, 1.0, CoverageState.COMPLETE),
            _direction(90.0, 2.0, CoverageState.COMPLETE),
        ]
        dirs_b = [
            _direction(0.0, 0.5, CoverageState.COMPLETE),
            _direction(90.0, None, CoverageState.INVALID),
        ]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.ELIGIBLE_MUTUAL_PARTIAL
        assert res.metrics is not None
        assert res.metrics.valid_comparison_directions_count == 1
        assert res.metrics.asymmetric_validity_directions_count == 1
        assert res.metrics.mutual_invalid_directions_count == 0
        assert res.metrics.mutual_unknown_directions_count == 0
        assert res.metrics.mutual_complete_directions_count == 1
        assert res.metrics.mutual_partial_directions_count == 0
        # Verify mutual exclusivity and count conservation across all 5 categories
        assert (
            res.metrics.mutual_complete_directions_count
            + res.metrics.mutual_partial_directions_count
            + res.metrics.asymmetric_validity_directions_count
            + res.metrics.mutual_unknown_directions_count
            + res.metrics.mutual_invalid_directions_count
            == res.metrics.mutual_azimuths_count
        )

    def test_scenario_unknown_invalid_direction_pair(self) -> None:
        """Verify UNKNOWN / INVALID direction pair classifies as mutual_invalid."""
        cfg = _config()
        dirs_a = [
            _direction(0.0, None, CoverageState.UNKNOWN),
        ]
        dirs_b = [
            _direction(0.0, None, CoverageState.INVALID),
        ]
        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.INSUFFICIENT_EVIDENCE
        assert res.metrics is not None
        assert res.metrics.mutual_azimuths_count == 1
        assert res.metrics.valid_comparison_directions_count == 0
        assert res.metrics.asymmetric_validity_directions_count == 0
        assert res.metrics.mutual_unknown_directions_count == 0
        assert res.metrics.mutual_invalid_directions_count == 1
        # Verify conservation equation
        assert (
            res.metrics.mutual_complete_directions_count
            + res.metrics.mutual_partial_directions_count
            + res.metrics.asymmetric_validity_directions_count
            + res.metrics.mutual_unknown_directions_count
            + res.metrics.mutual_invalid_directions_count
            == res.metrics.mutual_azimuths_count
        )

    def test_scenario_6_zero_valid_evidence_collapse(self) -> None:
        """Scenario 6: Mutual azimuths exist, but ZERO valid angle comparisons (M=0).

        Critical invariant: metrics must NOT be None; observation counts must be preserved.
        """
        cfg = _config()
        dirs_a = [
            _direction(0.0, None, CoverageState.UNKNOWN),
            _direction(90.0, None, CoverageState.INVALID),
        ]
        dirs_b = [
            _direction(0.0, None, CoverageState.UNKNOWN),
            _direction(90.0, None, CoverageState.INVALID),
        ]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.eligibility is ComparisonEligibility.INSUFFICIENT_EVIDENCE
        assert (
            res.insufficient_evidence_reason
            is InsufficientEvidenceReason.ZERO_VALID_MUTUAL_DIRECTIONS
        )
        # Metrics must exist to retain observational evidence
        assert res.metrics is not None
        assert res.metrics.evidence_state is ComparisonEvidenceState.ZERO_VALID_EVIDENCE
        assert res.metrics.valid_comparison_directions_count == 0
        assert res.metrics.mutual_azimuths_count == 2
        assert res.metrics.mutual_unknown_directions_count == 1
        assert res.metrics.mutual_invalid_directions_count == 1
        # Differential statistics must collapse to None
        assert res.metrics.mean_angle_difference_deg is None
        assert res.metrics.min_angle_difference_deg is None
        assert res.metrics.max_angle_difference_deg is None
        assert res.metrics.mean_absolute_difference_deg is None

    def test_scenario_7_domain_asymmetry(self) -> None:
        """Scenario 7: Azimuth requested by only one candidate (unmatched count)."""
        cfg = _config()
        dirs_a = [_direction(0.0, 1.0), _direction(90.0, 2.0), _direction(180.0, 3.0)]
        dirs_b = [_direction(0.0, 0.5), _direction(90.0, 1.5), _direction(270.0, 4.0)]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.metrics is not None
        assert res.metrics.mutual_azimuths_count == 2  # 0.0 and 90.0
        assert res.metrics.unmatched_directions_a_count == 1  # 180.0
        assert res.metrics.unmatched_directions_b_count == 1  # 270.0
        assert res.metrics.is_full_domain_comparison is False
        assert res.metrics.domain_coverage_ratio_a == round(2 / 3, 4)
        assert res.metrics.domain_coverage_ratio_b == round(2 / 3, 4)


# ============================================================================
# SUITE 8: DIRECTIONAL DIFFERENTIALS & ENGINEERING TOLERANCE
# ============================================================================


class TestDirectionalDifferentialsAndTolerance:
    """Tests linear subtraction (alpha_a - alpha_b) and tau = 1e-4 deg equality tolerance."""

    def test_linear_signed_subtraction(self) -> None:
        cfg = _config()
        # Azimuth 0: 5.0 - 3.0 = +2.0 (A higher)
        # Azimuth 90: 2.0 - 4.0 = -2.0 (B higher)
        dirs_a = [_direction(0.0, 5.0), _direction(90.0, 2.0)]
        dirs_b = [_direction(0.0, 3.0), _direction(90.0, 4.0)]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.metrics is not None
        assert res.metrics.directions_a_higher_count == 1
        assert res.metrics.directions_b_higher_count == 1
        assert res.metrics.directions_equal_count == 0
        assert res.metrics.min_angle_difference_deg == -2.0
        assert res.metrics.max_angle_difference_deg == 2.0
        assert res.metrics.mean_angle_difference_deg == 0.0
        assert res.metrics.mean_absolute_difference_deg == 2.0

        # Check directional records
        assert res.directional_comparisons is not None
        assert len(res.directional_comparisons) == 2
        assert res.directional_comparisons[0].angle_difference_deg == 2.0
        assert res.directional_comparisons[1].angle_difference_deg == -2.0

    def test_engineering_tolerance_classification(self) -> None:
        cfg = _config()
        # Diff within tolerance: 1.00005 - 1.00000 = 0.00005 <= 1e-4 -> equal
        # Diff exceeding tolerance: 1.00020 - 1.00000 = 0.00020 > 1e-4 -> A higher
        # Diff exceeding neg tolerance: 1.00000 - 1.00020 = -0.00020 < -1e-4 -> B higher
        dirs_a = [
            _direction(0.0, 1.00005),
            _direction(90.0, 1.00020),
            _direction(180.0, 1.00000),
        ]
        dirs_b = [
            _direction(0.0, 1.00000),
            _direction(90.0, 1.00000),
            _direction(180.0, 1.00020),
        ]

        res = compare_candidate_pair(
            _outcome_completed(0, "A", profile=_profile(dirs_a)),
            _outcome_completed(1, "B", profile=_profile(dirs_b)),
            configuration=cfg,
        )
        assert res.metrics is not None
        assert res.metrics.directions_equal_count == 1
        assert res.metrics.directions_a_higher_count == 1
        assert res.metrics.directions_b_higher_count == 1

    def test_include_directional_comparisons_flag(self) -> None:
        cfg = _config()
        out_a = _outcome_completed(0, "A")
        out_b = _outcome_completed(1, "B")

        res_with = compare_candidate_pair(
            out_a, out_b, configuration=cfg, include_directional_comparisons=True
        )
        assert res_with.directional_comparisons is not None

        res_without = compare_candidate_pair(
            out_a, out_b, configuration=cfg, include_directional_comparisons=False
        )
        assert res_without.directional_comparisons is None


# ============================================================================
# SUITE 9: BATCH-LEVEL PAIRWISE COMPARISON & PROVENANCE ROLL-UP
# ============================================================================


class TestBatchLevelComparison:
    """Tests compare_candidate_batch for canonical pair combination and rollup metrics."""

    def test_empty_and_single_candidate_batches(self) -> None:
        cfg = _config()
        batch_0 = CandidateBatchResult(
            configuration=cfg,
            status=BatchExecutionStatus.COMPLETED,
            outcomes=(),
        )
        res_0 = compare_candidate_batch(batch_0)
        assert res_0.total_candidates == 0
        assert res_0.total_pairs_evaluated == 0
        assert len(res_0.pairs) == 0

        batch_1 = CandidateBatchResult(
            configuration=cfg,
            status=BatchExecutionStatus.COMPLETED,
            outcomes=(_outcome_completed(0, "A"),),
        )
        res_1 = compare_candidate_batch(batch_1)
        assert res_1.total_candidates == 1
        assert res_1.total_pairs_evaluated == 0
        assert len(res_1.pairs) == 0

    def test_multi_candidate_batch_evaluation_and_rollups(self) -> None:
        cfg = _config()
        # 4 candidates:
        # C0: Completed
        # C1: Completed
        # C2: Rejected
        # C3: Incompatible (different checksum)
        out_0 = _outcome_completed(0, "C0")
        out_1 = _outcome_completed(1, "C1")
        out_2 = _outcome_rejected(2, "C2")
        out_3 = _outcome_completed(
            3, "C3", provenance=_provenance("C3", dataset_checksum_sha256="different_hash")
        )

        batch = CandidateBatchResult(
            configuration=cfg,
            status=BatchExecutionStatus.COMPLETED_WITH_ISSUES,
            outcomes=(out_0, out_1, out_2, out_3),
        )

        raw_candidates = [
            {"candidate_id": "C0"},
            {"candidate_id": "C1"},
            {"candidate_id": "C2", "invalid": True},
            {"candidate_id": "C3"},
        ]

        batch_cmp = compare_candidate_batch(batch, raw_candidates=raw_candidates)
        # N = 4 -> N*(N-1)/2 = 6 pairs
        assert batch_cmp.total_candidates == 4
        assert batch_cmp.total_pairs_evaluated == 6
        assert len(batch_cmp.pairs) == 6

        # Check conservation of pair counts
        total_classified = (
            batch_cmp.eligible_pairs_count
            + batch_cmp.insufficient_evidence_pairs_count
            + batch_cmp.disjoint_domain_pairs_count
            + batch_cmp.incompatible_pairs_count
            + batch_cmp.unavailable_pairs_count
        )
        assert total_classified == 6

        # Specifically:
        # (0, 1): Eligible
        # (0, 2): Unavailable (C2 rejected)
        # (0, 3): Incompatible (C3 diff checksum)
        # (1, 2): Unavailable (C2 rejected)
        # (1, 3): Incompatible (C3 diff checksum)
        # (2, 3): Unavailable (C2 rejected)
        assert batch_cmp.eligible_pairs_count == 1
        assert batch_cmp.unavailable_pairs_count == 3
        assert batch_cmp.incompatible_pairs_count == 2
        assert batch_cmp.insufficient_evidence_pairs_count == 0
        assert batch_cmp.disjoint_domain_pairs_count == 0

        # Verify strict JSON serializability of batch output
        serialized = batch_cmp.to_dict()
        assert json.dumps(serialized)
