"""Deterministic pairwise candidate-site horizon comparison engine.

This module provides exhaustive, mathematically defensible, and provenance-traceable
pairwise comparison of candidate landing sites based on M1 horizon profiles and M2
batch orchestration outcomes.

It adheres strictly to Aurora engineering constraints:
- Purely internal, synchronous, in-memory domain logic.
- No ranking, dominance, scoring, or landing probability claims.
- Decoupled 4-tier evaluation: Availability -> Compatibility -> Domain -> Evidence.
- Strict non-null tripartite dataset equivalence (identity, manifest, checksum).
- Lossless preservation of M2.1 validation, M2.2 orchestration, and M2.3 failure records.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from simulator.candidate_analysis.aggregation import (
    BatchProvenanceSummary,
    CandidateFailureRecord,
    ProvenanceUniformityState,
)
from simulator.candidate_analysis.models import (
    CandidateSite,
    CandidateValidationIssue,
)
from simulator.candidate_analysis.orchestration import (
    BatchCalculationConfiguration,
    CandidateBatchResult,
    CandidateExecutionFailure,
    CandidateExecutionOutcome,
    CandidateExecutionProvenance,
    CandidateExecutionStatus,
)
from simulator.contracts import StrictInteger
from simulator.horizon.models import CoverageState, HorizonDirectionResult, HorizonProfileResult

# Elevation difference engineering comparison tolerance in degrees (~0.36 arcseconds)
ELEVATION_DIFFERENCE_TOLERANCE_DEG = 1e-4

# Maximum allowed depth for raw input serialization inspection
_MAX_RAW_INPUT_DEPTH = 20


class _ComparisonBaseModel(BaseModel):
    """Immutable base model forbidding extra fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ComparisonEligibility(str, Enum):
    """Operational macro-level eligibility mapping 1-to-1 to evaluation tiers."""

    ELIGIBLE_MUTUAL_COMPLETE = "ELIGIBLE_MUTUAL_COMPLETE"
    ELIGIBLE_MUTUAL_PARTIAL = "ELIGIBLE_MUTUAL_PARTIAL"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    DISJOINT_DOMAIN = "DISJOINT_DOMAIN"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNAVAILABLE = "UNAVAILABLE"


class ComparisonEvidenceState(str, Enum):
    """Detailed physical classification of mutual directional observations."""

    COMPLETE_EVIDENCE = "COMPLETE_EVIDENCE"
    PARTIAL_RAY_ONLY = "PARTIAL_RAY_ONLY"
    INCOMPLETE_DIRECTIONS_ONLY = "INCOMPLETE_DIRECTIONS_ONLY"
    PARTIAL_RAY_AND_INCOMPLETE_DIRECTIONS = "PARTIAL_RAY_AND_INCOMPLETE_DIRECTIONS"
    ZERO_VALID_EVIDENCE = "ZERO_VALID_EVIDENCE"


class IncompatibilityReason(str, Enum):
    """Reason why two candidates cannot be physically compared (Tier 2)."""

    UNVERIFIED_DATASET_PROVENANCE = "UNVERIFIED_DATASET_PROVENANCE"
    DATASET_IDENTITY_MISMATCH = "DATASET_IDENTITY_MISMATCH"
    DATASET_CHECKSUM_MISMATCH = "DATASET_CHECKSUM_MISMATCH"
    MANIFEST_IDENTITY_MISMATCH = "MANIFEST_IDENTITY_MISMATCH"
    COORDINATE_FRAME_MISMATCH = "COORDINATE_FRAME_MISMATCH"
    AZIMUTH_CONVENTION_MISMATCH = "AZIMUTH_CONVENTION_MISMATCH"
    OBSERVER_HEIGHT_MISMATCH = "OBSERVER_HEIGHT_MISMATCH"
    MAXIMUM_DISTANCE_MISMATCH = "MAXIMUM_DISTANCE_MISMATCH"
    SAMPLING_INTERVAL_MISMATCH = "SAMPLING_INTERVAL_MISMATCH"
    DUPLICATE_AZIMUTHS_IN_PROFILE = "DUPLICATE_AZIMUTHS_IN_PROFILE"
    AZIMUTH_OUT_OF_BOUNDS = "AZIMUTH_OUT_OF_BOUNDS"


class DomainDisjointnessReason(str, Enum):
    """Reason why candidate azimuth requests share zero overlap (Tier 3)."""

    NO_SHARED_AZIMUTHS = "NO_SHARED_AZIMUTHS"


class InsufficientEvidenceReason(str, Enum):
    """Reason why an otherwise compatible pair has no valid angles (Tier 4)."""

    ZERO_VALID_MUTUAL_DIRECTIONS = "ZERO_VALID_MUTUAL_DIRECTIONS"


class UnavailabilityReason(str, Enum):
    """Reason why horizon profile evidence is missing for a candidate pair (Tier 1)."""

    CANDIDATE_A_REJECTED = "CANDIDATE_A_REJECTED"
    CANDIDATE_B_REJECTED = "CANDIDATE_B_REJECTED"
    CANDIDATE_A_BLOCKED = "CANDIDATE_A_BLOCKED"
    CANDIDATE_B_BLOCKED = "CANDIDATE_B_BLOCKED"
    CANDIDATE_A_CANCELLED_BEFORE_EXECUTION = "CANDIDATE_A_CANCELLED_BEFORE_EXECUTION"
    CANDIDATE_B_CANCELLED_BEFORE_EXECUTION = "CANDIDATE_B_CANCELLED_BEFORE_EXECUTION"
    CANDIDATE_A_CANCELLED_DURING_EXECUTION = "CANDIDATE_A_CANCELLED_DURING_EXECUTION"
    CANDIDATE_B_CANCELLED_DURING_EXECUTION = "CANDIDATE_B_CANCELLED_DURING_EXECUTION"
    CANDIDATE_A_FAILED = "CANDIDATE_A_FAILED"
    CANDIDATE_B_FAILED = "CANDIDATE_B_FAILED"
    BOTH_CANDIDATES_UNAVAILABLE = "BOTH_CANDIDATES_UNAVAILABLE"


class RawInputSerializationIssueCode(str, Enum):
    """Specific reason why a submitted raw candidate payload cannot be strict JSON."""

    NON_MAPPING_RAW_INPUT = "NON_MAPPING_RAW_INPUT"
    CIRCULAR_REFERENCE = "CIRCULAR_REFERENCE"
    NON_STRING_KEY = "NON_STRING_KEY"
    UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    NON_FINITE_NUMBER = "NON_FINITE_NUMBER"
    MAX_DEPTH_EXCEEDED = "MAX_DEPTH_EXCEEDED"


class RawInputSerializationIssue(_ComparisonBaseModel):
    """Structured diagnostic describing why raw input could not be serialized to JSON."""

    code: RawInputSerializationIssueCode
    message: str
    unsupported_type: str | None = None


class RawInputSnapshotIssueCode(str, Enum):
    """Reason why complete in-memory snapshot isolation could not be guaranteed."""

    UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    MAX_DEPTH_EXCEEDED = "MAX_DEPTH_EXCEEDED"


class RawInputSnapshotIssue(_ComparisonBaseModel):
    """Structured diagnostic describing why in-memory snapshot isolation is incomplete."""

    code: RawInputSnapshotIssueCode
    message: str
    unsupported_type: str | None = None


class CandidateComparisonRecord(_ComparisonBaseModel):
    """Lossless candidate state preserving validated entity, raw input, config, and failures."""

    input_index: StrictInteger = Field(ge=0)
    candidate_id: str | None = None
    status: CandidateExecutionStatus
    attempt_count: StrictInteger = Field(ge=0)

    # Validated domain entity (Present ONLY when schema validation succeeded)
    candidate: CandidateSite | None = None

    # Raw submitted input (Preserved in memory; None if unprovided)
    raw_input: Any = None

    # Execution configuration & verified M1 snapshot provenance
    provenance: CandidateExecutionProvenance | None = None
    azimuth_convention: str | None = None

    # Structured failure & validation issue attribution
    failure: CandidateExecutionFailure | None = None
    validation_issues: tuple[CandidateValidationIssue, ...] = ()
    failure_records: tuple[CandidateFailureRecord, ...] = ()

    # Serialization diagnostic if raw_input contains non-JSON elements
    raw_input_serialization_issue: RawInputSerializationIssue | None = None

    # In-memory snapshot diagnostic if complete isolation could not be guaranteed
    raw_input_snapshot_issue: RawInputSnapshotIssue | None = None

    @property
    def is_schema_valid(self) -> bool:
        """True if the candidate parsed into a structurally valid CandidateSite."""
        return self.candidate is not None

    @property
    def is_snapshot_isolated(self) -> bool:
        """True if raw_input was completely isolated from external memory mutations."""
        return self.raw_input_snapshot_issue is None

    @property
    def has_verified_receipt(self) -> bool:
        """True if M1 verified and recorded a SHA-256 terrain snapshot checksum."""
        return self.provenance is not None and self.provenance.dataset_checksum_sha256 is not None

    @property
    def dataset_identity(self) -> str | None:
        """Return semantic dataset identity if available."""
        return self.provenance.dataset_identity if self.provenance else None

    @property
    def manifest_identity(self) -> str | None:
        """Return manifest identity string if available."""
        return self.provenance.manifest_identity if self.provenance else None

    @property
    def dataset_checksum_sha256(self) -> str | None:
        """Return the verified SHA-256 terrain digest if available."""
        return self.provenance.dataset_checksum_sha256 if self.provenance else None

    def to_dict(self) -> dict[str, object]:
        """Return a strict RFC 8259 JSON-compatible dictionary without crashing."""
        serialized_raw, issue = _safe_serialize_raw_input(self.raw_input)
        issue_model = issue or self.raw_input_serialization_issue

        return {
            "input_index": self.input_index,
            "candidate_id": self.candidate_id,
            "status": self.status.value,
            "attempt_count": self.attempt_count,
            "candidate": self.candidate.model_dump(mode="json") if self.candidate else None,
            "raw_input": serialized_raw,
            "raw_input_serialization_issue": (
                issue_model.model_dump(mode="json") if issue_model else None
            ),
            "raw_input_snapshot_issue": (
                self.raw_input_snapshot_issue.model_dump(mode="json")
                if self.raw_input_snapshot_issue
                else None
            ),
            "provenance": (self.provenance.model_dump(mode="json") if self.provenance else None),
            "azimuth_convention": self.azimuth_convention,
            "failure": self.failure.model_dump(mode="json") if self.failure else None,
            "validation_issues": [
                issue.model_dump(mode="json") for issue in self.validation_issues
            ],
            "failure_records": [record.model_dump(mode="json") for record in self.failure_records],
        }


class DirectionalHorizonComparison(_ComparisonBaseModel):
    """Direction-by-direction horizon angle differential over a mutual quantized azimuth."""

    azimuth_deg: float
    horizon_angle_a_deg: float | None = None
    horizon_angle_b_deg: float | None = None
    angle_difference_deg: float | None = None  # alpha_a - alpha_b
    coverage_a: str
    coverage_b: str
    is_valid_comparison: bool


class AggregateComparisonMetrics(_ComparisonBaseModel):
    """Summary descriptive statistics over mutual directions."""

    requested_directions_a_count: int = Field(ge=0)
    requested_directions_b_count: int = Field(ge=0)
    mutual_azimuths_count: int = Field(ge=0)
    valid_comparison_directions_count: int = Field(ge=0)
    mutual_complete_directions_count: int = Field(ge=0)
    mutual_partial_directions_count: int = Field(ge=0)
    mutual_unknown_directions_count: int = Field(ge=0)
    mutual_invalid_directions_count: int = Field(ge=0)
    asymmetric_validity_directions_count: int = Field(ge=0)
    unmatched_directions_a_count: int = Field(ge=0)
    unmatched_directions_b_count: int = Field(ge=0)

    evidence_state: ComparisonEvidenceState

    mean_angle_difference_deg: float | None = None
    min_angle_difference_deg: float | None = None
    max_angle_difference_deg: float | None = None
    mean_absolute_difference_deg: float | None = None
    directions_a_higher_count: int = Field(default=0, ge=0)
    directions_b_higher_count: int = Field(default=0, ge=0)
    directions_equal_count: int = Field(
        default=0,
        ge=0,
        description=(
            "Count of valid directions where abs(alpha_a - alpha_b) <= 1e-4 degrees "
            "(equal within engineering tolerance)."
        ),
    )
    domain_coverage_ratio_a: float = Field(ge=0.0, le=1.0)
    domain_coverage_ratio_b: float = Field(ge=0.0, le=1.0)
    is_full_domain_comparison: bool


class CandidatePairComparisonResult(_ComparisonBaseModel):
    """Pairwise comparison result for Candidate A vs Candidate B."""

    pair_id: str = Field(
        description=(
            "Batch-scoped deterministic composite pair identifier in the canonical format "
            "cmp:{idx_a}:{len_a}:{id_a}:{idx_b}:{len_b}:{id_b}."
        )
    )
    candidate_a_index: StrictInteger = Field(ge=0)
    candidate_b_index: StrictInteger = Field(ge=0)
    candidate_a_id: str | None = None
    candidate_b_id: str | None = None

    eligibility: ComparisonEligibility
    unavailability_reason: UnavailabilityReason | None = None
    disjoint_domain_reason: DomainDisjointnessReason | None = None
    insufficient_evidence_reason: InsufficientEvidenceReason | None = None
    incompatibility_reasons: tuple[IncompatibilityReason, ...] = ()
    configured_manifest_divergence: bool = False

    candidate_a: CandidateComparisonRecord
    candidate_b: CandidateComparisonRecord

    metrics: AggregateComparisonMetrics | None = None
    directional_comparisons: tuple[DirectionalHorizonComparison, ...] | None = None

    def to_dict(self) -> dict[str, object]:
        """Return strict JSON-compatible representation."""
        return {
            "pair_id": self.pair_id,
            "candidate_a_index": self.candidate_a_index,
            "candidate_b_index": self.candidate_b_index,
            "candidate_a_id": self.candidate_a_id,
            "candidate_b_id": self.candidate_b_id,
            "eligibility": self.eligibility.value,
            "unavailability_reason": (
                self.unavailability_reason.value if self.unavailability_reason else None
            ),
            "disjoint_domain_reason": (
                self.disjoint_domain_reason.value if self.disjoint_domain_reason else None
            ),
            "insufficient_evidence_reason": (
                self.insufficient_evidence_reason.value
                if self.insufficient_evidence_reason
                else None
            ),
            "incompatibility_reasons": [r.value for r in self.incompatibility_reasons],
            "configured_manifest_divergence": self.configured_manifest_divergence,
            "candidate_a": self.candidate_a.to_dict(),
            "candidate_b": self.candidate_b.to_dict(),
            "metrics": self.metrics.model_dump(mode="json") if self.metrics else None,
            "directional_comparisons": (
                [d.model_dump(mode="json") for d in self.directional_comparisons]
                if self.directional_comparisons is not None
                else None
            ),
        }


class CandidateBatchComparisonResult(_ComparisonBaseModel):
    """Complete batch comparison output containing all evaluated candidate pairs."""

    batch_id: str | None = None
    total_candidates: int = Field(ge=0)
    total_pairs_evaluated: int = Field(ge=0)
    eligible_pairs_count: int = Field(ge=0)
    insufficient_evidence_pairs_count: int = Field(ge=0)
    disjoint_domain_pairs_count: int = Field(ge=0)
    incompatible_pairs_count: int = Field(ge=0)
    unavailable_pairs_count: int = Field(ge=0)

    batch_provenance: BatchProvenanceSummary
    pairs: tuple[CandidatePairComparisonResult, ...]

    def to_dict(self) -> dict[str, object]:
        """Return strict JSON-compatible representation."""
        return {
            "batch_id": self.batch_id,
            "total_candidates": self.total_candidates,
            "total_pairs_evaluated": self.total_pairs_evaluated,
            "eligible_pairs_count": self.eligible_pairs_count,
            "insufficient_evidence_pairs_count": self.insufficient_evidence_pairs_count,
            "disjoint_domain_pairs_count": self.disjoint_domain_pairs_count,
            "incompatible_pairs_count": self.incompatible_pairs_count,
            "unavailable_pairs_count": self.unavailable_pairs_count,
            "batch_provenance": self.batch_provenance.model_dump(mode="json"),
            "pairs": [p.to_dict() for p in self.pairs],
        }


# ============================================================================
# HELPER FUNCTIONS & QUANTIZATION
# ============================================================================


class AzimuthOutOfBoundsError(ValueError):
    """Raised when an azimuth value or its quantized key is outside [0, 360)."""


def quantize_azimuth(azimuth_deg: float) -> float:
    """Quantize an azimuth to 4 decimal places with strict half-open contract enforcement.

    Contract Rules:
    - Input must be finite.
    - Applies IEEE-754 round-to-nearest on binary64 float (4 fractional digits).
    - Sanitizes negative zero (-0.0 -> +0.0).
    - Enforces [0.0, 360.0). If rounding produces 360.0, it is rejected without modulo wrap.
    """
    if not math.isfinite(azimuth_deg):
        raise ValueError("azimuth must be a finite number")
    key = round(azimuth_deg, 4)
    if key == 0.0:
        key = 0.0  # Eliminate IEEE -0.0
    if key < 0.0 or key >= 360.0:
        raise AzimuthOutOfBoundsError(
            f"azimuth {azimuth_deg} quantizes to {key}, which is outside [0, 360)"
        )
    return key


def _snapshot_raw_input(
    raw: Any,
    depth: int = 0,
    memo: dict[int, Any] | None = None,
) -> tuple[Any, RawInputSnapshotIssue | None]:
    """Create an isolated, defensive in-memory snapshot of submitted candidate input.

    Ownership & Immutability Guarantees:
    - Primitives (str, int, float, bool, None, bytes) are immutable and returned directly.
    - Supported mutable containers (Mapping, list, tuple, set) are recursively cloned into fresh
      containers to isolate the comparison record from any subsequent caller mutations.
    - Circular references are resolved via a memo mapping (id(obj) -> clone), preserving
      cyclical graph topologies without infinite recursion.
    - If an unsupported or custom type is encountered, it is retained by reference so submitted
      information is not discarded, but an explicit RawInputSnapshotIssue is recorded so the
      caller is never misled that complete isolation was achieved.
    - If the recursion depth exceeds _MAX_RAW_INPUT_DEPTH (20), recursion terminates safely and an
      explicit RawInputSnapshotIssue(code=MAX_DEPTH_EXCEEDED) is recorded.
    """
    if raw is None or isinstance(raw, (str, int, float, bool, bytes)):
        return raw, None

    if memo is None:
        memo = {}

    obj_id = id(raw)
    if obj_id in memo:
        return memo[obj_id], None

    if depth > _MAX_RAW_INPUT_DEPTH:
        return raw, RawInputSnapshotIssue(
            code=RawInputSnapshotIssueCode.MAX_DEPTH_EXCEEDED,
            message=(
                f"input nesting depth exceeded maximum supported depth {_MAX_RAW_INPUT_DEPTH}; "
                "deeper structures remain unisolated"
            ),
        )

    if isinstance(raw, Mapping):
        cloned_dict: dict[Any, Any] = {}
        memo[obj_id] = cloned_dict
        first_issue: RawInputSnapshotIssue | None = None
        for k, v in raw.items():
            cloned_k, k_issue = _snapshot_raw_input(k, depth + 1, memo)
            cloned_v, v_issue = _snapshot_raw_input(v, depth + 1, memo)
            cloned_dict[cloned_k] = cloned_v
            if first_issue is None:
                first_issue = k_issue or v_issue
        return cloned_dict, first_issue

    if isinstance(raw, list):
        cloned_list: list[Any] = []
        memo[obj_id] = cloned_list
        first_issue = None
        for item in raw:
            cloned_item, item_issue = _snapshot_raw_input(item, depth + 1, memo)
            cloned_list.append(cloned_item)
            if first_issue is None:
                first_issue = item_issue
        return cloned_list, first_issue

    if isinstance(raw, tuple):
        cloned_items: list[Any] = []
        first_issue = None
        for item in raw:
            cloned_item, item_issue = _snapshot_raw_input(item, depth + 1, memo)
            cloned_items.append(cloned_item)
            if first_issue is None:
                first_issue = item_issue
        cloned_tuple = tuple(cloned_items)
        memo[obj_id] = cloned_tuple
        return cloned_tuple, first_issue

    if isinstance(raw, set):
        cloned_set: set[Any] = set()
        memo[obj_id] = cloned_set
        first_issue = None
        for item in raw:
            cloned_item, item_issue = _snapshot_raw_input(item, depth + 1, memo)
            cloned_set.add(cloned_item)
            if first_issue is None:
                first_issue = item_issue
        return cloned_set, first_issue

    # Unsupported custom or uncopyable object: retain reference without silent claim of isolation
    memo[obj_id] = raw
    return raw, RawInputSnapshotIssue(
        code=RawInputSnapshotIssueCode.UNSUPPORTED_TYPE,
        message=(
            f"complete snapshot isolation cannot be guaranteed for unsupported type "
            f"'{type(raw).__name__}'"
        ),
        unsupported_type=type(raw).__name__,
    )


def _safe_serialize_raw_input(
    raw: Any, depth: int = 0, seen: set[int] | None = None
) -> tuple[Any, RawInputSerializationIssue | None]:
    """Safely convert raw submitted input to JSON-compliant primitives without crashing.

    Preserves dicts, lists, strings, finite numbers, bools, and None.
    If non-serializable objects or circular refs are encountered, returns None and
    an explicit issue.
    """
    if raw is None:
        return None, None
    if isinstance(raw, (str, bool, int)):
        return raw, None
    if isinstance(raw, float):
        if not math.isfinite(raw):
            return None, RawInputSerializationIssue(
                code=RawInputSerializationIssueCode.NON_FINITE_NUMBER,
                message=f"non-finite float {raw} cannot be represented in strict JSON",
            )
        return raw, None

    if seen is None:
        seen = set()
    obj_id = id(raw)
    if obj_id in seen:
        return None, RawInputSerializationIssue(
            code=RawInputSerializationIssueCode.CIRCULAR_REFERENCE,
            message="circular reference detected in submitted candidate input",
        )
    if depth > _MAX_RAW_INPUT_DEPTH:
        return None, RawInputSerializationIssue(
            code=RawInputSerializationIssueCode.MAX_DEPTH_EXCEEDED,
            message=f"input nesting exceeds maximum supported depth {_MAX_RAW_INPUT_DEPTH}",
        )

    seen.add(obj_id)
    try:
        if isinstance(raw, Mapping):
            serialized_dict: dict[str, Any] = {}
            for k, v in raw.items():
                if not isinstance(k, str):
                    return None, RawInputSerializationIssue(
                        code=RawInputSerializationIssueCode.NON_STRING_KEY,
                        message=f"non-string dictionary key {type(k).__name__} is not JSON valid",
                    )
                child, issue = _safe_serialize_raw_input(v, depth + 1, seen)
                if issue:
                    return None, issue
                serialized_dict[k] = child
            return serialized_dict, None

        if isinstance(raw, (list, tuple)):
            serialized_list: list[Any] = []
            for item in raw:
                child, issue = _safe_serialize_raw_input(item, depth + 1, seen)
                if issue:
                    return None, issue
                serialized_list.append(child)
            return serialized_list, None

        # Custom or unsupported object
        return None, RawInputSerializationIssue(
            code=RawInputSerializationIssueCode.UNSUPPORTED_TYPE,
            message=f"unsupported Python type {type(raw).__name__} cannot be strictly serialized",
            unsupported_type=type(raw).__name__,
        )
    finally:
        seen.remove(obj_id)


def _format_pair_id(idx_a: int, id_a: str | None, idx_b: int, id_b: str | None) -> str:
    """Return deterministic length-prefixed composite pair identifier.

    Scope & Identity Invariants:
    - Scope: Strictly batch-scoped. Guarantees collision-free uniqueness among all
      unordered pairs evaluated within a single candidate batch.
    - Identity Normalization: Both `None` and empty string `""` encode as length 0 (`0::`).
      This is intentional; M2.1 rules normalize missing or blank IDs to the absence of
      recoverable candidate identity.
    - Intra-batch uniqueness is guaranteed by the canonical index tuple (idx_a, idx_b) with
      idx_a < idx_b, even when candidate IDs are missing, empty, or duplicated.
    """
    str_a = id_a if id_a is not None else ""
    str_b = id_b if id_b is not None else ""
    return f"cmp:{idx_a}:{len(str_a)}:{str_a}:{idx_b}:{len(str_b)}:{str_b}"


def _build_candidate_comparison_record(
    outcome: CandidateExecutionOutcome,
    raw_input: Any = None,
    failure_records: tuple[CandidateFailureRecord, ...] = (),
) -> CandidateComparisonRecord:
    """Build a lossless candidate comparison record from an M2.2 outcome."""
    # Take a defensive, immutable snapshot of the raw input at intake
    raw_input_snapshot, snapshot_issue = _snapshot_raw_input(raw_input)

    # Extract CandidateSite from provenance if available
    candidate_site: CandidateSite | None = None
    if outcome.provenance is not None and outcome.provenance.candidate is not None:
        candidate_site = outcome.provenance.candidate

    # Extract azimuth_convention from profile if available
    azimuth_convention: str | None = None
    if outcome.profile is not None:
        azimuth_convention = outcome.profile.azimuth_convention

    # Filter failure records relevant to this input index
    relevant_failures = tuple(r for r in failure_records if r.input_index == outcome.input_index)

    # Check for raw input non-mapping serialization issue
    serialization_issue: RawInputSerializationIssue | None = None
    if raw_input_snapshot is not None and not isinstance(raw_input_snapshot, Mapping):
        serialization_issue = RawInputSerializationIssue(
            code=RawInputSerializationIssueCode.NON_MAPPING_RAW_INPUT,
            message=f"raw input is of non-mapping type {type(raw_input_snapshot).__name__}",
            unsupported_type=type(raw_input_snapshot).__name__,
        )

    return CandidateComparisonRecord(
        input_index=outcome.input_index,
        candidate_id=outcome.candidate_id,
        status=outcome.status,
        attempt_count=outcome.attempt_count,
        candidate=candidate_site,
        raw_input=raw_input_snapshot,
        provenance=outcome.provenance,
        azimuth_convention=azimuth_convention,
        failure=outcome.failure,
        validation_issues=outcome.validation_issues,
        failure_records=relevant_failures,
        raw_input_serialization_issue=serialization_issue,
        raw_input_snapshot_issue=snapshot_issue,
    )


def _quantize_profile_directions(
    profile: HorizonProfileResult,
) -> tuple[dict[float, HorizonDirectionResult] | None, IncompatibilityReason | None]:
    """Quantize directions in a profile; detect duplicate keys and out-of-bounds keys."""
    quantized: dict[float, HorizonDirectionResult] = {}
    for direction in profile.directions:
        try:
            key = quantize_azimuth(direction.azimuth_deg)
        except (AzimuthOutOfBoundsError, ValueError):
            return None, IncompatibilityReason.AZIMUTH_OUT_OF_BOUNDS
        if key in quantized:
            return None, IncompatibilityReason.DUPLICATE_AZIMUTHS_IN_PROFILE
        quantized[key] = direction
    return quantized, None


# ============================================================================
# FOUR-TIER COMPARISON ENGINE CORE
# ============================================================================


def compare_candidate_pair(
    outcome_a: CandidateExecutionOutcome,
    outcome_b: CandidateExecutionOutcome,
    *,
    configuration: BatchCalculationConfiguration,
    raw_input_a: Any = None,
    raw_input_b: Any = None,
    all_failure_records: tuple[CandidateFailureRecord, ...] = (),
    include_directional_comparisons: bool = True,
) -> CandidatePairComparisonResult:
    """Execute the four-tier comparison between Candidate A and Candidate B.

    Enforces strict canonical ordering: outcome_a.input_index < outcome_b.input_index.
    """
    if outcome_a.input_index >= outcome_b.input_index:
        raise ValueError("candidate_a must have strictly smaller input_index than candidate_b")

    record_a = _build_candidate_comparison_record(outcome_a, raw_input_a, all_failure_records)
    record_b = _build_candidate_comparison_record(outcome_b, raw_input_b, all_failure_records)

    pair_id = _format_pair_id(
        record_a.input_index, record_a.candidate_id, record_b.input_index, record_b.candidate_id
    )

    # -------------------------------------------------------------------------
    # TIER 1: AVAILABILITY CHECK
    # -------------------------------------------------------------------------
    profile_a = outcome_a.profile
    profile_b = outcome_b.profile

    if profile_a is None or profile_b is None:
        unavailability_reason: UnavailabilityReason
        if profile_a is None and profile_b is None:
            unavailability_reason = UnavailabilityReason.BOTH_CANDIDATES_UNAVAILABLE
        elif profile_a is None:
            unavailability_reason = _unavailability_reason_for_candidate_a(outcome_a)
        else:
            unavailability_reason = _unavailability_reason_for_candidate_b(outcome_b)

        return CandidatePairComparisonResult(
            pair_id=pair_id,
            candidate_a_index=record_a.input_index,
            candidate_b_index=record_b.input_index,
            candidate_a_id=record_a.candidate_id,
            candidate_b_id=record_b.candidate_id,
            eligibility=ComparisonEligibility.UNAVAILABLE,
            unavailability_reason=unavailability_reason,
            candidate_a=record_a,
            candidate_b=record_b,
        )

    # -------------------------------------------------------------------------
    # TIER 2: CALCULATION COMPATIBILITY CHECK
    # -------------------------------------------------------------------------
    prov_a = outcome_a.provenance
    prov_b = outcome_b.provenance
    incompatibility_reasons: list[IncompatibilityReason] = []

    # Tripartite dataset match: non-empty, verified, exact match
    if (
        prov_a is None
        or prov_b is None
        or not prov_a.dataset_identity
        or not prov_b.dataset_identity
        or not prov_a.manifest_identity
        or not prov_b.manifest_identity
        or not prov_a.dataset_checksum_sha256
        or not prov_b.dataset_checksum_sha256
    ):
        incompatibility_reasons.append(IncompatibilityReason.UNVERIFIED_DATASET_PROVENANCE)
    else:
        if prov_a.dataset_identity != prov_b.dataset_identity:
            incompatibility_reasons.append(IncompatibilityReason.DATASET_IDENTITY_MISMATCH)
        if prov_a.manifest_identity != prov_b.manifest_identity:
            incompatibility_reasons.append(IncompatibilityReason.MANIFEST_IDENTITY_MISMATCH)
        if prov_a.dataset_checksum_sha256 != prov_b.dataset_checksum_sha256:
            incompatibility_reasons.append(IncompatibilityReason.DATASET_CHECKSUM_MISMATCH)
        elif (
            prov_a.bundle_digest_sha256 is not None or prov_b.bundle_digest_sha256 is not None
        ) and prov_a.bundle_digest_sha256 != prov_b.bundle_digest_sha256:
            incompatibility_reasons.append(IncompatibilityReason.DATASET_CHECKSUM_MISMATCH)
        elif (prov_a.ordered_sources or prov_b.ordered_sources) and tuple(
            (s.source_id, s.dataset_checksum_sha256, s.role) for s in prov_a.ordered_sources
        ) != tuple(
            (s.source_id, s.dataset_checksum_sha256, s.role) for s in prov_b.ordered_sources
        ):
            incompatibility_reasons.append(IncompatibilityReason.DATASET_CHECKSUM_MISMATCH)

    # Reference frames
    if profile_a.observer.frame != profile_b.observer.frame:
        incompatibility_reasons.append(IncompatibilityReason.COORDINATE_FRAME_MISMATCH)
    if profile_a.azimuth_convention != profile_b.azimuth_convention:
        incompatibility_reasons.append(IncompatibilityReason.AZIMUTH_CONVENTION_MISMATCH)

    # Simulation parameters (exact binary equality within batch)
    if prov_a and prov_b:
        if prov_a.observer_height_m != prov_b.observer_height_m:
            incompatibility_reasons.append(IncompatibilityReason.OBSERVER_HEIGHT_MISMATCH)
        if prov_a.maximum_distance_m != prov_b.maximum_distance_m:
            incompatibility_reasons.append(IncompatibilityReason.MAXIMUM_DISTANCE_MISMATCH)
        if prov_a.sampling_interval_m != prov_b.sampling_interval_m:
            incompatibility_reasons.append(IncompatibilityReason.SAMPLING_INTERVAL_MISMATCH)

    # Profile azimuth quantization, bounds, and intra-profile duplicate check
    quantized_a, incomp_a = _quantize_profile_directions(profile_a)
    quantized_b, incomp_b = _quantize_profile_directions(profile_b)
    if incomp_a:
        incompatibility_reasons.append(incomp_a)
    if incomp_b and incomp_b not in incompatibility_reasons:
        incompatibility_reasons.append(incomp_b)

    # Flag configured manifest ID divergence (metadata note, not an incompatibility)
    configured_manifest_divergence = bool(
        prov_a and prov_b and prov_a.manifest_id != prov_b.manifest_id
    )

    if incompatibility_reasons:
        return CandidatePairComparisonResult(
            pair_id=pair_id,
            candidate_a_index=record_a.input_index,
            candidate_b_index=record_b.input_index,
            candidate_a_id=record_a.candidate_id,
            candidate_b_id=record_b.candidate_id,
            eligibility=ComparisonEligibility.INCOMPATIBLE,
            incompatibility_reasons=tuple(incompatibility_reasons),
            configured_manifest_divergence=configured_manifest_divergence,
            candidate_a=record_a,
            candidate_b=record_b,
        )

    # Type assertion: at this point, quantized_a and quantized_b are guaranteed dicts
    assert quantized_a is not None and quantized_b is not None

    # -------------------------------------------------------------------------
    # TIER 3: GEOMETRIC DOMAIN OVERLAP CHECK
    # -------------------------------------------------------------------------
    keys_a = set(quantized_a.keys())
    keys_b = set(quantized_b.keys())
    mutual_keys = sorted(keys_a & keys_b)

    if not mutual_keys:
        return CandidatePairComparisonResult(
            pair_id=pair_id,
            candidate_a_index=record_a.input_index,
            candidate_b_index=record_b.input_index,
            candidate_a_id=record_a.candidate_id,
            candidate_b_id=record_b.candidate_id,
            eligibility=ComparisonEligibility.DISJOINT_DOMAIN,
            disjoint_domain_reason=DomainDisjointnessReason.NO_SHARED_AZIMUTHS,
            configured_manifest_divergence=configured_manifest_divergence,
            candidate_a=record_a,
            candidate_b=record_b,
        )

    # -------------------------------------------------------------------------
    # TIER 4: NUMERICAL EVIDENCE & DIRECTIONAL VALIDITY CHECK
    # -------------------------------------------------------------------------
    directional_comparisons: list[DirectionalHorizonComparison] = []
    valid_diffs: list[float] = []

    mutual_complete_count = 0
    mutual_partial_count = 0
    mutual_unknown_count = 0
    mutual_invalid_count = 0
    asymmetric_validity_count = 0

    dir_a_higher = 0
    dir_b_higher = 0
    dir_equal = 0

    for key in mutual_keys:
        dir_a = quantized_a[key]
        dir_b = quantized_b[key]

        angle_a = dir_a.horizon_angle_deg
        angle_b = dir_b.horizon_angle_deg

        is_valid = (
            angle_a is not None
            and angle_b is not None
            and math.isfinite(angle_a)
            and math.isfinite(angle_b)
        )

        diff: float | None = None
        if is_valid:
            assert angle_a is not None and angle_b is not None
            diff = angle_a - angle_b
            valid_diffs.append(diff)

            # Directional equality within engineering tolerance
            if diff > ELEVATION_DIFFERENCE_TOLERANCE_DEG:
                dir_a_higher += 1
            elif diff < -ELEVATION_DIFFERENCE_TOLERANCE_DEG:
                dir_b_higher += 1
            else:
                dir_equal += 1

            # Ray coverage intersection
            if (
                dir_a.coverage is CoverageState.COMPLETE
                and dir_b.coverage is CoverageState.COMPLETE
            ):
                mutual_complete_count += 1
            else:
                mutual_partial_count += 1
        else:
            # Check for asymmetric validity (one candidate valid, other invalid)
            valid_a = angle_a is not None and math.isfinite(angle_a)
            valid_b = angle_b is not None and math.isfinite(angle_b)
            if valid_a != valid_b:
                asymmetric_validity_count += 1
            else:
                # Neither candidate produced a valid angle (both non-valid)
                if (
                    dir_a.coverage is CoverageState.INVALID
                    or dir_b.coverage is CoverageState.INVALID
                ):
                    mutual_invalid_count += 1
                else:
                    mutual_unknown_count += 1

        if include_directional_comparisons:
            directional_comparisons.append(
                DirectionalHorizonComparison(
                    azimuth_deg=key,
                    horizon_angle_a_deg=angle_a,
                    horizon_angle_b_deg=angle_b,
                    angle_difference_deg=diff,
                    coverage_a=dir_a.coverage.value,
                    coverage_b=dir_b.coverage.value,
                    is_valid_comparison=is_valid,
                )
            )

    valid_count = len(valid_diffs)
    mutual_count = len(mutual_keys)
    unmatched_a = len(keys_a - set(mutual_keys))
    unmatched_b = len(keys_b - set(mutual_keys))
    req_a = len(profile_a.directions)
    req_b = len(profile_b.directions)

    cov_ratio_a = round(mutual_count / req_a, 4) if req_a > 0 else 0.0
    cov_ratio_b = round(mutual_count / req_b, 4) if req_b > 0 else 0.0
    is_full_domain = req_a == mutual_count and req_b == mutual_count

    # Classify physical evidence state and macro eligibility
    evidence_state: ComparisonEvidenceState
    eligibility: ComparisonEligibility
    insufficient_reason: InsufficientEvidenceReason | None = None

    if valid_count == 0:
        eligibility = ComparisonEligibility.INSUFFICIENT_EVIDENCE
        insufficient_reason = InsufficientEvidenceReason.ZERO_VALID_MUTUAL_DIRECTIONS
        evidence_state = ComparisonEvidenceState.ZERO_VALID_EVIDENCE
    elif valid_count == mutual_count and mutual_partial_count == 0:
        eligibility = ComparisonEligibility.ELIGIBLE_MUTUAL_COMPLETE
        evidence_state = ComparisonEvidenceState.COMPLETE_EVIDENCE
    else:
        eligibility = ComparisonEligibility.ELIGIBLE_MUTUAL_PARTIAL
        has_partial_rays = mutual_partial_count > 0
        has_missing_directions = valid_count < mutual_count

        if has_partial_rays and not has_missing_directions:
            evidence_state = ComparisonEvidenceState.PARTIAL_RAY_ONLY
        elif not has_partial_rays and has_missing_directions:
            evidence_state = ComparisonEvidenceState.INCOMPLETE_DIRECTIONS_ONLY
        else:
            evidence_state = ComparisonEvidenceState.PARTIAL_RAY_AND_INCOMPLETE_DIRECTIONS

    # Compute statistical differentials strictly over valid directions
    mean_diff: float | None = None
    min_diff: float | None = None
    max_diff: float | None = None
    mean_abs_diff: float | None = None

    if valid_count > 0:
        mean_diff = round(sum(valid_diffs) / valid_count, 6)
        min_diff = round(min(valid_diffs), 6)
        max_diff = round(max(valid_diffs), 6)
        mean_abs_diff = round(sum(abs(x) for x in valid_diffs) / valid_count, 6)

    # Preserve all observational counts even on insufficient evidence
    metrics = AggregateComparisonMetrics(
        requested_directions_a_count=req_a,
        requested_directions_b_count=req_b,
        mutual_azimuths_count=mutual_count,
        valid_comparison_directions_count=valid_count,
        mutual_complete_directions_count=mutual_complete_count,
        mutual_partial_directions_count=mutual_partial_count,
        mutual_unknown_directions_count=mutual_unknown_count,
        mutual_invalid_directions_count=mutual_invalid_count,
        asymmetric_validity_directions_count=asymmetric_validity_count,
        unmatched_directions_a_count=unmatched_a,
        unmatched_directions_b_count=unmatched_b,
        evidence_state=evidence_state,
        mean_angle_difference_deg=mean_diff,
        min_angle_difference_deg=min_diff,
        max_angle_difference_deg=max_diff,
        mean_absolute_difference_deg=mean_abs_diff,
        directions_a_higher_count=dir_a_higher,
        directions_b_higher_count=dir_b_higher,
        directions_equal_count=dir_equal,
        domain_coverage_ratio_a=cov_ratio_a,
        domain_coverage_ratio_b=cov_ratio_b,
        is_full_domain_comparison=is_full_domain,
    )

    return CandidatePairComparisonResult(
        pair_id=pair_id,
        candidate_a_index=record_a.input_index,
        candidate_b_index=record_b.input_index,
        candidate_a_id=record_a.candidate_id,
        candidate_b_id=record_b.candidate_id,
        eligibility=eligibility,
        insufficient_evidence_reason=insufficient_reason,
        configured_manifest_divergence=configured_manifest_divergence,
        candidate_a=record_a,
        candidate_b=record_b,
        metrics=metrics,
        directional_comparisons=(
            tuple(directional_comparisons) if include_directional_comparisons else None
        ),
    )


# ============================================================================
# BATCH-LEVEL PAIRWISE AGGREGATION
# ============================================================================


def compare_candidate_batch(
    batch_result: CandidateBatchResult,
    *,
    batch_id: str | None = None,
    raw_candidates: object = None,
    include_directional_comparisons: bool = True,
) -> CandidateBatchComparisonResult:
    """Compare all distinct unordered candidate pairs in a batch.

    Iterates all pairs (i, j) with 0 <= i < j < N in strictly canonical order.
    """
    outcomes = batch_result.outcomes
    total_candidates = len(outcomes)
    configuration = batch_result.configuration

    # Extract raw inputs if iterable
    raw_list: list[Any] = [None] * total_candidates
    if raw_candidates is not None and isinstance(raw_candidates, (list, tuple)):
        for idx in range(min(len(raw_candidates), total_candidates)):
            raw_list[idx] = raw_candidates[idx]

    # Extract failure records from batch summary if available
    failure_records: tuple[CandidateFailureRecord, ...] = ()
    batch_provenance: BatchProvenanceSummary
    if batch_result.summary is not None:
        failure_records = batch_result.summary.failures.records
        batch_provenance = batch_result.summary.provenance
    else:
        # Fallback empty provenance summary if summary is missing
        batch_provenance = BatchProvenanceSummary(
            configured_manifest_id=configuration.manifest_id,
            uniformity_state=ProvenanceUniformityState.NO_RECEIPTS,
            distinct_datasets=(),
            unverified_candidate_ids=(),
        )

    pairs: list[CandidatePairComparisonResult] = []
    eligible_count = 0
    insufficient_count = 0
    disjoint_count = 0
    incompatible_count = 0
    unavailable_count = 0

    for i in range(total_candidates):
        for j in range(i + 1, total_candidates):
            outcome_a = outcomes[i]
            outcome_b = outcomes[j]

            pair_result = compare_candidate_pair(
                outcome_a,
                outcome_b,
                configuration=configuration,
                raw_input_a=raw_list[i],
                raw_input_b=raw_list[j],
                all_failure_records=failure_records,
                include_directional_comparisons=include_directional_comparisons,
            )
            pairs.append(pair_result)

            match pair_result.eligibility:
                case (
                    ComparisonEligibility.ELIGIBLE_MUTUAL_COMPLETE
                    | ComparisonEligibility.ELIGIBLE_MUTUAL_PARTIAL
                ):
                    eligible_count += 1
                case ComparisonEligibility.INSUFFICIENT_EVIDENCE:
                    insufficient_count += 1
                case ComparisonEligibility.DISJOINT_DOMAIN:
                    disjoint_count += 1
                case ComparisonEligibility.INCOMPATIBLE:
                    incompatible_count += 1
                case ComparisonEligibility.UNAVAILABLE:
                    unavailable_count += 1

    return CandidateBatchComparisonResult(
        batch_id=batch_id,
        total_candidates=total_candidates,
        total_pairs_evaluated=len(pairs),
        eligible_pairs_count=eligible_count,
        insufficient_evidence_pairs_count=insufficient_count,
        disjoint_domain_pairs_count=disjoint_count,
        incompatible_pairs_count=incompatible_count,
        unavailable_pairs_count=unavailable_count,
        batch_provenance=batch_provenance,
        pairs=tuple(pairs),
    )


# ============================================================================
# PRIVATE REASON MAPPERS
# ============================================================================


def _unavailability_reason_for_candidate_a(
    outcome: CandidateExecutionOutcome,
) -> UnavailabilityReason:
    """Map Candidate A's non-successful execution status to an UnavailabilityReason."""
    match outcome.status:
        case CandidateExecutionStatus.REJECTED:
            return UnavailabilityReason.CANDIDATE_A_REJECTED
        case CandidateExecutionStatus.BLOCKED:
            return UnavailabilityReason.CANDIDATE_A_BLOCKED
        case CandidateExecutionStatus.CANCELLED:
            if outcome.attempt_count > 0:
                return UnavailabilityReason.CANDIDATE_A_CANCELLED_DURING_EXECUTION
            return UnavailabilityReason.CANDIDATE_A_CANCELLED_BEFORE_EXECUTION
        case _:
            return UnavailabilityReason.CANDIDATE_A_FAILED


def _unavailability_reason_for_candidate_b(
    outcome: CandidateExecutionOutcome,
) -> UnavailabilityReason:
    """Map Candidate B's non-successful execution status to an UnavailabilityReason."""
    match outcome.status:
        case CandidateExecutionStatus.REJECTED:
            return UnavailabilityReason.CANDIDATE_B_REJECTED
        case CandidateExecutionStatus.BLOCKED:
            return UnavailabilityReason.CANDIDATE_B_BLOCKED
        case CandidateExecutionStatus.CANCELLED:
            if outcome.attempt_count > 0:
                return UnavailabilityReason.CANDIDATE_B_CANCELLED_DURING_EXECUTION
            return UnavailabilityReason.CANDIDATE_B_CANCELLED_BEFORE_EXECUTION
        case _:
            return UnavailabilityReason.CANDIDATE_B_FAILED
