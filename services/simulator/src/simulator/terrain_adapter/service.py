"""Internal request-scoped orchestration for synthetic horizon calculations."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from simulator.data_validation.manifests import TerrainDatasetManifest
from simulator.data_validation.registry import TerrainDatasetRegistry
from simulator.horizon.engine import HorizonEngine
from simulator.horizon.models import HorizonProfileResult, HorizonRequest, TerrainRayProvider
from simulator.terrain_adapter.binding import SyntheticRasterBinding, SyntheticRasterLease
from simulator.terrain_adapter.provider import RegisteredRasterTerrainProvider
from simulator.terrain_adapter.snapshot import SyntheticRasterSnapshot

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

    def calculate(self, *, manifest_id: str, request: HorizonRequest) -> HorizonProfileResult:
        """Calculate once with a fresh provider, engine, snapshot, and binding lease."""
        started = time.monotonic()
        provider: TerrainRayProvider | None = None
        lease: SyntheticRasterLease | None = None
        snapshot: SyntheticRasterSnapshot | None = None
        binding: SyntheticRasterBinding | None = None
        result: HorizonProfileResult | None = None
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
        if cleanup_failures:
            if len(cleanup_failures) == 1:
                raise cleanup_failures[0]
            raise ExceptionGroup("synthetic horizon cleanup failed", cleanup_failures)
        if result is None:
            raise SyntheticHorizonServiceError("synthetic horizon calculation produced no result")
        return result
