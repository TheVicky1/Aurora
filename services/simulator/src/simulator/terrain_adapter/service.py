"""Internal request-scoped orchestration for synthetic horizon calculations."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

from simulator.data_validation.manifests import TerrainDatasetManifest
from simulator.data_validation.registry import TerrainDatasetRegistry
from simulator.horizon.engine import HorizonEngine
from simulator.horizon.models import HorizonProfileResult, HorizonRequest, TerrainRayProvider
from simulator.terrain_adapter.binding import (
    SyntheticBindingError,
    SyntheticRasterBinding,
    SyntheticRasterLease,
)
from simulator.terrain_adapter.provider import (
    RegisteredRasterTerrainProvider,
    SyntheticDatasetIntegrityError,
)
from simulator.terrain_adapter.snapshot import SyntheticRasterSnapshot, SyntheticSnapshotError

logger = logging.getLogger(__name__)


def _safe_manifest_identifier(value: object) -> str:
    """Prevent request-controlled path-looking values entering ordinary logs."""
    if (
        not isinstance(value, str)
        or not value
        or Path(value).is_absolute()
        or "/" in value
        or "\\" in value
    ):
        return "<invalid>"
    return value


class SyntheticManifestResolver(Protocol):
    """Application-owned authority for resolving an M1 fixture by identifier."""

    def resolve(self, manifest_id: str) -> TerrainDatasetManifest | None:
        """Resolve one authoritative manifest or report that it is unknown."""


class RegistryManifestResolver:
    """Adapter making the existing registry suitable for explicit service injection."""

    def __init__(self, registry: TerrainDatasetRegistry) -> None:
        """Retain the application-owned registry used for manifest lookup."""
        self._registry = registry

    def resolve(self, manifest_id: str) -> TerrainDatasetManifest | None:
        """Return the registry manifest associated with ``manifest_id``."""
        return self._registry.get(manifest_id)


class SyntheticHorizonServiceError(RuntimeError):
    """Internal lifecycle failure; never translated into a public API contract."""


class SyntheticHorizonTransientError(SyntheticHorizonServiceError):
    """Explicit internal signal for a retry-safe, candidate-local M1 failure."""


class SyntheticHorizonCancellationError(SyntheticHorizonServiceError):
    """Explicit internal signal that a calculation was cancelled before completion."""


class SyntheticHorizonFailureCategory(str, Enum):
    """Stable M1 failure categories consumed by internal orchestration callers."""

    DATASET_INTEGRITY_FAILURE = "DATASET_INTEGRITY_FAILURE"
    CANDIDATE_EXECUTION_FAILURE = "CANDIDATE_EXECUTION_FAILURE"
    TRANSIENT_EXECUTION_FAILURE = "TRANSIENT_EXECUTION_FAILURE"
    CANCELLATION = "CANCELLATION"
    CLEANUP_FAILURE = "CLEANUP_FAILURE"


class SyntheticHorizonFailureScope(str, Enum):
    """The affected execution scope for one structured M1 failure."""

    CANDIDATE_LOCAL = "CANDIDATE_LOCAL"
    SHARED_DATASET = "SHARED_DATASET"
    EXECUTION_LIFECYCLE = "EXECUTION_LIFECYCLE"
    CANCELLATION = "CANCELLATION"


@dataclass(frozen=True)
class SyntheticHorizonFailure:
    """Safe, serializable M1 failure receipt without exception internals or paths."""

    category: SyntheticHorizonFailureCategory
    scope: SyntheticHorizonFailureScope
    code: str
    message: str
    retry_eligible: bool
    cleanup_failure: bool = False

    def to_dict(self) -> dict[str, object]:
        """Return stable internal diagnostic information suitable for serialization."""
        return {
            "category": self.category.value,
            "scope": self.scope.value,
            "code": self.code,
            "message": self.message,
            "retry_eligible": self.retry_eligible,
            "cleanup_failure": self.cleanup_failure,
        }


@dataclass(frozen=True)
class SyntheticHorizonProvenanceReceipt:
    """Immutable provenance from the exact M1 snapshot consumed by one calculation."""

    manifest_id: str
    dataset_identity: str
    manifest_identity: str
    dataset_checksum_sha256: str

    def __post_init__(self) -> None:
        if len(self.dataset_checksum_sha256) != 64 or any(
            character not in "0123456789abcdef" for character in self.dataset_checksum_sha256
        ):
            raise ValueError("verified dataset checksum must be a lower-case SHA-256")

    def to_dict(self) -> dict[str, str]:
        """Return path-free, serializable verified dataset provenance."""
        return {
            "manifest_id": self.manifest_id,
            "dataset_identity": self.dataset_identity,
            "manifest_identity": self.manifest_identity,
            "dataset_checksum_sha256": self.dataset_checksum_sha256,
        }


@dataclass(frozen=True)
class SyntheticHorizonCalculation:
    """One M1 horizon profile and its calculation-specific verified receipt."""

    profile: HorizonProfileResult
    provenance: SyntheticHorizonProvenanceReceipt


class SyntheticHorizonCalculationError(SyntheticHorizonServiceError):
    """Typed M1 boundary failure carrying a safe classification and optional receipt."""

    def __init__(
        self,
        failure: SyntheticHorizonFailure,
        provenance: SyntheticHorizonProvenanceReceipt | None = None,
    ) -> None:
        super().__init__(failure.message)
        self.failure = failure
        self.provenance = provenance


class _SyntheticHorizonLifecycleFailure(Exception):
    """Private lifecycle state translated into either legacy or structured contracts."""

    def __init__(
        self,
        calculation_error: BaseException | None,
        cleanup_failures: list[BaseException],
        provenance: SyntheticHorizonProvenanceReceipt | None,
    ) -> None:
        self.calculation_error = calculation_error
        self.cleanup_failures = cleanup_failures
        self.provenance = provenance


class _ValidationProvider:
    """Unreachable provider used only to invoke existing D1-05 request validation."""

    def samples_for_ray(self, *_: object) -> object:
        raise AssertionError("request validation must happen before terrain sampling")


ProviderFactory = Callable[
    [SyntheticRasterBinding, SyntheticRasterLease, SyntheticRasterSnapshot], TerrainRayProvider
]
EngineFactory = Callable[[TerrainRayProvider], HorizonEngine]
SnapshotFactory = Callable[[SyntheticRasterBinding, Path, Path | None], SyntheticRasterSnapshot]


def _default_provider_factory(
    binding: SyntheticRasterBinding,
    lease: SyntheticRasterLease,
    snapshot: SyntheticRasterSnapshot,
) -> RegisteredRasterTerrainProvider:
    """Create the default provider bound to one verified synthetic snapshot."""
    return RegisteredRasterTerrainProvider(binding, lease, snapshot)


def _default_snapshot_factory(
    binding: SyntheticRasterBinding, data_root: Path, temporary_parent: Path | None
) -> SyntheticRasterSnapshot:
    """Create the default request-local snapshot lifecycle object."""
    return SyntheticRasterSnapshot(binding, data_root, temporary_parent)


class SyntheticHorizonApplicationService:
    """The sole M1 application boundary for one synthetic horizon calculation.

    This internal service deliberately is not connected to FastAPI. Dependencies
    are injected so application composition, rather than request metadata,
    establishes resolver authority and request-local resource ownership.
    """

    def __init__(
        self,
        resolver: SyntheticManifestResolver,
        data_root: Path,
        *,
        temporary_parent: Path | None = None,
        provider_factory: ProviderFactory = _default_provider_factory,
        engine_factory: EngineFactory = HorizonEngine,
        snapshot_factory: SnapshotFactory = _default_snapshot_factory,
    ) -> None:
        """Capture trusted dependencies for independent request-local calculations."""
        self._resolver = resolver
        self._data_root = data_root
        self._temporary_parent = temporary_parent
        self._provider_factory = provider_factory
        self._engine_factory = engine_factory
        self._snapshot_factory = snapshot_factory

    @staticmethod
    def _validate_request(request: HorizonRequest) -> None:
        """Invoke D1-05's existing validator before any fixture resource is acquired."""
        HorizonEngine(_ValidationProvider())._validate_request(request)

    @staticmethod
    def _cleanup(
        provider: TerrainRayProvider | None,
        lease: SyntheticRasterLease | None,
        snapshot: SyntheticRasterSnapshot | None,
    ) -> list[BaseException]:
        """Attempt all cleanup, retaining every failure for caller aggregation."""
        failures: list[BaseException] = []
        if provider is not None:
            invalidate = getattr(provider, "invalidate", None)
            if callable(invalidate):
                try:
                    invalidate()
                except BaseException as error:  # Retain but never skip subsequent cleanup.
                    failures.append(error)
        if lease is not None:
            try:
                lease.invalidate()
            except BaseException as error:
                failures.append(error)
        if snapshot is not None:
            try:
                snapshot.cleanup()
            except BaseException as error:
                failures.append(error)
        return failures

    @staticmethod
    def _contains_error_type(
        error: BaseException, error_types: tuple[type[BaseException], ...]
    ) -> bool:
        """Inspect exception groups without requiring callers to parse error messages."""
        if isinstance(error, error_types):
            return True
        if isinstance(error, BaseExceptionGroup):
            return any(
                SyntheticHorizonApplicationService._contains_error_type(item, error_types)
                for item in error.exceptions
            )
        return False

    @classmethod
    def _structured_failure(
        cls, lifecycle: _SyntheticHorizonLifecycleFailure
    ) -> SyntheticHorizonFailure:
        """Classify lifecycle state using stable M1 exception types and cleanup context."""
        error = lifecycle.calculation_error
        cleanup_failure = bool(lifecycle.cleanup_failures)
        if error is None:
            return SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.CLEANUP_FAILURE,
                SyntheticHorizonFailureScope.EXECUTION_LIFECYCLE,
                "M1_CLEANUP_FAILURE",
                "M1 resource cleanup failed",
                False,
                cleanup_failure=True,
            )
        if cls._contains_error_type(
            error,
            (SyntheticSnapshotError, SyntheticBindingError, SyntheticDatasetIntegrityError),
        ):
            return SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.DATASET_INTEGRITY_FAILURE,
                SyntheticHorizonFailureScope.SHARED_DATASET,
                "M1_DATASET_INTEGRITY_FAILURE",
                "shared synthetic terrain integrity verification failed",
                False,
                cleanup_failure=cleanup_failure,
            )
        if cls._contains_error_type(error, (SyntheticHorizonCancellationError,)):
            return SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.CANCELLATION,
                SyntheticHorizonFailureScope.CANCELLATION,
                "M1_CANCELLATION",
                "M1 calculation was cancelled",
                False,
                cleanup_failure=cleanup_failure,
            )
        if cls._contains_error_type(error, (SyntheticHorizonTransientError,)):
            return SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.TRANSIENT_EXECUTION_FAILURE,
                SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
                "M1_TRANSIENT_EXECUTION_FAILURE",
                "M1 calculation encountered an explicitly transient failure",
                not cleanup_failure,
                cleanup_failure=cleanup_failure,
            )
        return SyntheticHorizonFailure(
            SyntheticHorizonFailureCategory.CANDIDATE_EXECUTION_FAILURE,
            SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
            "M1_CANDIDATE_EXECUTION_FAILURE",
            "M1 candidate calculation failed",
            False,
            cleanup_failure=cleanup_failure,
        )

    @staticmethod
    def _raise_legacy_lifecycle_failure(lifecycle: _SyntheticHorizonLifecycleFailure) -> None:
        """Preserve calculate()'s existing exception identity and grouping behavior."""
        calculation_error = lifecycle.calculation_error
        cleanup_failures = lifecycle.cleanup_failures
        if calculation_error is not None:
            if cleanup_failures:
                if not isinstance(calculation_error, Exception) or not all(
                    isinstance(error, Exception) for error in cleanup_failures
                ):
                    raise BaseExceptionGroup(
                        "synthetic horizon calculation and cleanup failed",
                        [calculation_error, *cleanup_failures],
                    ) from None
                raise ExceptionGroup(
                    "synthetic horizon calculation and cleanup failed",
                    [calculation_error, *cleanup_failures],
                ) from None
            raise calculation_error.with_traceback(calculation_error.__traceback__)
        if len(cleanup_failures) == 1:
            raise cleanup_failures[0]
        raise ExceptionGroup("synthetic horizon cleanup failed", cleanup_failures)

    def _calculate_lifecycle(
        self, *, manifest_id: str, request: HorizonRequest
    ) -> SyntheticHorizonCalculation:
        """Run exactly one M1 lifecycle and retain receipt data before cleanup."""
        started = time.monotonic()
        provider: TerrainRayProvider | None = None
        lease: SyntheticRasterLease | None = None
        snapshot: SyntheticRasterSnapshot | None = None
        binding: SyntheticRasterBinding | None = None
        result: HorizonProfileResult | None = None
        provenance: SyntheticHorizonProvenanceReceipt | None = None
        calculation_error: BaseException | None = None
        try:
            self._validate_request(request)
            if not isinstance(manifest_id, str) or not manifest_id:
                raise SyntheticHorizonServiceError("synthetic manifest identifier is required")
            try:
                manifest = self._resolver.resolve(manifest_id)
            except Exception:
                raise SyntheticHorizonServiceError("synthetic manifest resolution failed") from None
            if manifest is None:
                raise SyntheticHorizonServiceError("synthetic manifest is unknown or unregistered")
            binding = SyntheticRasterBinding.from_manifest(manifest)
            logger.info(
                "synthetic_horizon_started manifest_id=%s identity=%s checksum=%s",
                binding.dataset_id,
                binding.manifest_identity,
                binding.expected_sha256,
            )
            snapshot = self._snapshot_factory(binding, self._data_root, self._temporary_parent)
            snapshot.create()
            provenance = SyntheticHorizonProvenanceReceipt(
                manifest_id=manifest_id,
                dataset_identity=binding.dataset_id,
                manifest_identity=binding.manifest_identity,
                dataset_checksum_sha256=snapshot.verified_sha256,
            )
            logger.info("synthetic_horizon_snapshot_verified manifest_id=%s", binding.dataset_id)
            lease = SyntheticRasterLease(binding)
            provider = self._provider_factory(binding, lease, snapshot)
            engine = self._engine_factory(provider)
            result = engine.calculate(request)
            logger.info(
                "synthetic_horizon_succeeded manifest_id=%s directions=%d samples=%d",
                binding.dataset_id,
                len(result.directions),
                sum(direction.valid_sample_count for direction in result.directions),
            )
        except BaseException as error:
            calculation_error = error
            logger.warning(
                "synthetic_horizon_failed manifest_id=%s failure_category=%s",
                _safe_manifest_identifier(manifest_id),
                type(error).__name__,
            )

        cleanup_failures = self._cleanup(provider, lease, snapshot)
        elapsed_ms = round((time.monotonic() - started) * 1000.0, 3)
        logger.info(
            "synthetic_horizon_cleanup manifest_id=%s cleanup_failures=%d duration_ms=%s",
            binding.dataset_id if binding is not None else _safe_manifest_identifier(manifest_id),
            len(cleanup_failures),
            elapsed_ms,
        )
        if calculation_error is not None or cleanup_failures:
            raise _SyntheticHorizonLifecycleFailure(calculation_error, cleanup_failures, provenance)
        if result is None or provenance is None:
            raise _SyntheticHorizonLifecycleFailure(
                SyntheticHorizonServiceError("synthetic horizon calculation produced no result"),
                [],
                provenance,
            )
        return SyntheticHorizonCalculation(result, provenance)

    def calculate(self, *, manifest_id: str, request: HorizonRequest) -> HorizonProfileResult:
        """Return the legacy M1 profile while preserving existing failure semantics."""
        try:
            return self._calculate_lifecycle(manifest_id=manifest_id, request=request).profile
        except _SyntheticHorizonLifecycleFailure as lifecycle:
            self._raise_legacy_lifecycle_failure(lifecycle)
            raise AssertionError("legacy lifecycle failure must raise")

    def calculate_with_receipt(
        self, *, manifest_id: str, request: HorizonRequest
    ) -> SyntheticHorizonCalculation:
        """Return one M1 profile with immutable verified snapshot provenance."""
        try:
            return self._calculate_lifecycle(manifest_id=manifest_id, request=request)
        except _SyntheticHorizonLifecycleFailure as lifecycle:
            calculation_error = lifecycle.calculation_error
            if (
                calculation_error is not None and not isinstance(calculation_error, Exception)
            ) or any(not isinstance(error, Exception) for error in lifecycle.cleanup_failures):
                self._raise_legacy_lifecycle_failure(lifecycle)
            structured = SyntheticHorizonCalculationError(
                self._structured_failure(lifecycle), lifecycle.provenance
            )
            cause = lifecycle.calculation_error or lifecycle.cleanup_failures[0]
            raise structured from cause
