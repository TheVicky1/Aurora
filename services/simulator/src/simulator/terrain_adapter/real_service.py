"""Single-lease real-terrain horizon calculation service with G2/G3 provenance receipts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from simulator.data_validation.manifests import OriginClass, RedistributionTier
from simulator.data_validation.models import BandRole
from simulator.geodesy import ObserverBodyFixedState, observer_body_fixed_state
from simulator.horizon.engine import HorizonEngine
from simulator.horizon.models import HorizonProfileResult, HorizonRequest
from simulator.terrain_adapter.real_provider import (
    BoundaryEdgePolicy,
    RealRasterTerrainProvider,
    SamplingMode,
)
from simulator.terrain_adapter.real_store import (
    RealRasterSnapshotMode,
    RealRasterSourceSpec,
    RealTerrainIntegrityError,
    VerifiedRealRasterSession,
    validate_product_governance,
)
from simulator.terrain_adapter.service import (
    SyntheticHorizonCalculationError,
    SyntheticHorizonFailure,
    SyntheticHorizonFailureCategory,
    SyntheticHorizonFailureScope,
)

if TYPE_CHECKING:
    from simulator.terrain_adapter.multiscale import (
        MultiScaleHorizonApplicationService,
        MultiScaleLayerConfig,
        MultiScaleSeamPolicy,
    )


class RealHorizonCancellationError(RuntimeError):
    """Raised when a real-terrain calculation is explicitly cancelled."""


class RealHorizonTransientError(RuntimeError):
    """Raised on transient real-terrain execution errors safe for bounded retry."""


class _RequestValidationOnlyProvider:
    """Unreachable provider used strictly to run HorizonEngine request validation before I/O."""

    def samples_for_ray(self, *_: object) -> object:
        """Fail if request validation ever attempts terrain sampling before opening a lease."""
        raise AssertionError("HorizonRequest validation must execute before terrain session open.")


@dataclass(frozen=True)
class OrderedSourceProvenance:
    """Path-free provenance metadata for one terrain source in an ordered bundle."""

    source_id: str
    product_identifier: str
    dataset_checksum_sha256: str
    origin_class: OriginClass
    redistribution_tier: RedistributionTier
    native_resolution_m: float
    elevation_uncertainty_m: float | None
    role: str = "primary"
    used_in_profile: bool = True
    effective_max_distance_m: float | None = None
    min_latitude_deg: float | None = None
    max_latitude_deg: float | None = None
    ldec_policy: str | None = None
    ldec_checksum_sha256: str | None = None
    effres_checksum_sha256: str | None = None
    uncertainty_checksum_sha256: str | None = None
    companion_redistribution_tiers: tuple[RedistributionTier, ...] = ()
    companion_origin_classes: tuple[OriginClass, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize source provenance metadata into a JSON-safe, path-free dictionary."""
        return {
            "source_id": self.source_id,
            "product_identifier": self.product_identifier,
            "dataset_checksum_sha256": self.dataset_checksum_sha256,
            "origin_class": self.origin_class.value,
            "redistribution_tier": self.redistribution_tier.value,
            "native_resolution_m": self.native_resolution_m,
            "elevation_uncertainty_m": self.elevation_uncertainty_m,
            "role": self.role,
            "used_in_profile": self.used_in_profile,
            "effective_max_distance_m": self.effective_max_distance_m,
            "min_latitude_deg": self.min_latitude_deg,
            "max_latitude_deg": self.max_latitude_deg,
            "ldec_policy": self.ldec_policy,
            "ldec_checksum_sha256": self.ldec_checksum_sha256,
            "effres_checksum_sha256": self.effres_checksum_sha256,
            "uncertainty_checksum_sha256": self.uncertainty_checksum_sha256,
            "companion_redistribution_tiers": [
                tier.value for tier in self.companion_redistribution_tiers
            ],
            "companion_origin_classes": [origin.value for origin in self.companion_origin_classes],
        }


def compute_bundle_digest_sha256(
    ordered_sources: tuple[OrderedSourceProvenance, ...],
    *,
    crs_status: str,
    sampling_mode: str,
    seam_blend_mode: str,
    boundary_edge_policy: str | None = None,
    blend_annulus_width_m: float | None = None,
    max_blend_step_m: float | None = None,
) -> str:
    """Compute a deterministic, path-free SHA-256 identity over a real-terrain source bundle."""
    payload = {
        "crs_status": crs_status,
        "sampling_mode": sampling_mode,
        "seam_blend_mode": seam_blend_mode,
        "boundary_edge_policy": boundary_edge_policy,
        "blend_annulus_width_m": blend_annulus_width_m,
        "max_blend_step_m": max_blend_step_m,
        "sources": [
            {
                "source_id": item.source_id,
                "product_identifier": item.product_identifier,
                "checksum": item.dataset_checksum_sha256,
                "role": item.role,
                "native_resolution_m": item.native_resolution_m,
                "effective_max_distance_m": item.effective_max_distance_m,
                "min_latitude_deg": item.min_latitude_deg,
                "max_latitude_deg": item.max_latitude_deg,
                "ldec_policy": item.ldec_policy,
                "ldec_checksum_sha256": item.ldec_checksum_sha256,
                "effres_checksum_sha256": item.effres_checksum_sha256,
                "uncertainty_checksum_sha256": item.uncertainty_checksum_sha256,
                "companion_redistribution_tiers": [
                    tier.value for tier in item.companion_redistribution_tiers
                ],
                "companion_origin_classes": [
                    origin.value for origin in item.companion_origin_classes
                ],
            }
            for item in ordered_sources
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def aggregate_redistribution_tier(
    ordered_sources: tuple[OrderedSourceProvenance, ...],
) -> tuple[RedistributionTier, bool]:
    """Derive strictest G2 redistribution tier and public-export eligibility.

    Per G2-DEC-001 and G2-DEC-003 Option A, if any contributing source or
    configured companion layer is PGDA or otherwise restricted
    (`PRIVATE_RESEARCH_ONLY`, `BLOCKED`, `CONDITIONAL`), downstream derived
    products cannot claim `PUBLIC_ALLOWED`.
    """
    if not ordered_sources:
        return RedistributionTier.BLOCKED, False
    tiers = {src.redistribution_tier for src in ordered_sources}
    origins = {src.origin_class for src in ordered_sources}
    for src in ordered_sources:
        tiers.update(src.companion_redistribution_tiers)
        origins.update(src.companion_origin_classes)
    if RedistributionTier.BLOCKED in tiers or any(
        origin is not OriginClass.NASA_SOLE for origin in origins
    ):
        return RedistributionTier.BLOCKED, False
    if RedistributionTier.PRIVATE_RESEARCH_ONLY in tiers:
        return RedistributionTier.PRIVATE_RESEARCH_ONLY, False
    if RedistributionTier.CONDITIONAL in tiers:
        return RedistributionTier.CONDITIONAL, False
    if tiers == {RedistributionTier.PUBLIC_ALLOWED}:
        return RedistributionTier.PUBLIC_ALLOWED, True
    return RedistributionTier.PRIVATE_RESEARCH_ONLY, False


@dataclass(frozen=True)
class RealTerrainProvenanceReceipt:
    """Immutable, path-free provenance receipt emitted for one real-terrain calculation."""

    bundle_digest_sha256: str
    ordered_sources: tuple[OrderedSourceProvenance, ...]
    redistribution_tier: RedistributionTier
    public_export_allowed: bool
    crs_status: str
    crs_provisional: bool
    sampling_mode: str
    seam_blend_mode: str
    tile_cache_hits: int
    tile_cache_misses: int
    open_count: int
    sha256_check_count: int
    multiscale_transitions: int = 0
    ldec_zero_support_samples: int = 0
    ldec_nodata_samples: int = 0
    ldec_feathered_samples: int = 0
    observer_body_fixed_frame: str = "MOON_ME"

    @property
    def dataset_identity(self) -> str:
        """M1/M2-compatible semantic bundle identity."""
        if not self.ordered_sources:
            return "unverified"
        if len(self.ordered_sources) == 1:
            return self.ordered_sources[0].source_id
        return "bundle:" + "+".join(item.source_id for item in self.ordered_sources)

    @property
    def manifest_identity(self) -> str:
        """M1/M2-compatible manifest descriptor without filesystem paths."""
        if not self.ordered_sources:
            return f"empty:{self.crs_status}"
        if len(self.ordered_sources) == 1:
            return f"{self.ordered_sources[0].product_identifier}:{self.crs_status}"
        return f"multiscale:{self.seam_blend_mode}:{self.crs_status}"

    @property
    def dataset_checksum_sha256(self) -> str:
        """M1/M2-compatible deterministic SHA-256 identity over the source bundle."""
        return self.bundle_digest_sha256

    def to_dict(self) -> dict[str, Any]:
        """Serialize the path-free bundle receipt for downstream JSON/report emission."""
        return {
            "bundle_digest_sha256": self.bundle_digest_sha256,
            "ordered_sources": [item.to_dict() for item in self.ordered_sources],
            "redistribution_tier": self.redistribution_tier.value,
            "public_export_allowed": self.public_export_allowed,
            "crs_status": self.crs_status,
            "crs_provisional": self.crs_provisional,
            "sampling_mode": self.sampling_mode,
            "seam_blend_mode": self.seam_blend_mode,
            "tile_cache_hits": self.tile_cache_hits,
            "tile_cache_misses": self.tile_cache_misses,
            "open_count": self.open_count,
            "sha256_check_count": self.sha256_check_count,
            "multiscale_transitions": self.multiscale_transitions,
            "ldec_zero_support_samples": self.ldec_zero_support_samples,
            "ldec_nodata_samples": self.ldec_nodata_samples,
            "ldec_feathered_samples": self.ldec_feathered_samples,
            "observer_body_fixed_frame": self.observer_body_fixed_frame,
        }


@dataclass(frozen=True)
class RealHorizonCalculation:
    """Result and path-free G2/G3 provenance receipt of a real-terrain calculation."""

    profile: HorizonProfileResult
    provenance: RealTerrainProvenanceReceipt


class RealHorizonApplicationService:
    """Internal G3 calculation service for single-source verified NASA GeoTIFFs."""

    def __init__(
        self,
        *,
        snapshot_mode: RealRasterSnapshotMode = RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root: Path | None = None,
        temporary_parent: Path | None = None,
        sampling_mode: SamplingMode = SamplingMode.BILINEAR,
        boundary_edge_policy: BoundaryEdgePolicy = BoundaryEdgePolicy.CLAMP_WITHIN_AREA,
        verify_sha256_on_open: bool = True,
        tile_size: int = 256,
        max_cached_tiles: int = 32,
    ) -> None:
        """Configure snapshot lease mode, sampling policy, and tile cache bounds."""
        self._snapshot_mode = snapshot_mode
        self._trusted_root = trusted_root
        self._temporary_parent = temporary_parent
        self._sampling_mode = sampling_mode
        self._boundary_edge_policy = boundary_edge_policy
        self._verify_sha256_on_open = verify_sha256_on_open
        self._tile_size = tile_size
        self._max_cached_tiles = max_cached_tiles

    @staticmethod
    def validate_request(request: HorizonRequest) -> None:
        """Validate `request` against `HorizonEngine` invariants before opening terrain files."""
        HorizonEngine(_RequestValidationOnlyProvider())._validate_request(request)

    def calculate(
        self,
        request: HorizonRequest,
        source_spec: RealRasterSourceSpec,
        *,
        engine_factory: Callable[[RealRasterTerrainProvider], HorizonEngine] = HorizonEngine,
    ) -> RealHorizonCalculation:
        """Validate request, open a verified lease once, evaluate horizon, and clean up safely."""
        return self.calculate_many((request,), source_spec, engine_factory=engine_factory)[0]

    def calculate_many(
        self,
        requests: Sequence[HorizonRequest],
        source_spec: RealRasterSourceSpec,
        *,
        engine_factory: Callable[[RealRasterTerrainProvider], HorizonEngine] = HorizonEngine,
    ) -> tuple[RealHorizonCalculation, ...]:
        """Validate all requests, hold ONE verified session open for the batch, and verify."""
        if not requests:
            return ()
        for request in requests:
            self.validate_request(request)

        if source_spec.band_role is not BandRole.ELEVATION:
            raise RealTerrainIntegrityError(
                "RealHorizonApplicationService requires BandRole.ELEVATION, "
                f"got '{source_spec.band_role.value}'."
            )
        rule = validate_product_governance(
            source_spec.product_identifier,
            source_spec.origin_class,
            source_spec.redistribution_tier,
            allow_synthetic_unspecified=source_spec.allow_synthetic_unspecified,
            source_filename=source_spec.raster_path.name,
            band_role=source_spec.band_role,
        )
        if rule is not None and not rule.is_elevation_product:
            raise RealTerrainIntegrityError(
                f"Product '{source_spec.product_identifier}' is not an elevation DEM product."
            )

        session = VerifiedRealRasterSession(
            source_spec,
            mode=self._snapshot_mode,
            trusted_root=self._trusted_root,
            temporary_parent=self._temporary_parent,
            verify_sha256_on_open=self._verify_sha256_on_open,
        )
        provider: RealRasterTerrainProvider | None = None
        cleanup_errors: list[BaseException] = []
        calc_error: BaseException | None = None
        batch_runs: list[tuple[HorizonProfileResult, bool, int, int]] = []
        results: tuple[RealHorizonCalculation, ...] = ()

        try:
            session.open()
            provider = RealRasterTerrainProvider(
                session,
                sampling_mode=self._sampling_mode,
                boundary_edge_policy=self._boundary_edge_policy,
                tile_size=self._tile_size,
                max_cached_tiles=self._max_cached_tiles,
            )
            calc_engine = engine_factory(provider)
            for request in requests:
                hits_before = provider.tile_cache_hits
                misses_before = provider.tile_cache_misses
                valid_before = provider.sample_count - provider.nodata_count
                profile = calc_engine.calculate(request)
                hits_delta = provider.tile_cache_hits - hits_before
                misses_delta = provider.tile_cache_misses - misses_before
                used_in_profile = (provider.sample_count - provider.nodata_count) > valid_before
                batch_runs.append((profile, used_in_profile, hits_delta, misses_delta))

            session.verify_unchanged_before_commit()

            built: list[RealHorizonCalculation] = []
            for profile, used_in_profile, hits_delta, misses_delta in batch_runs:
                src_entry = OrderedSourceProvenance(
                    source_id=source_spec.source_id,
                    product_identifier=source_spec.product_identifier,
                    dataset_checksum_sha256=session.dataset_checksum_sha256,
                    origin_class=source_spec.origin_class,
                    redistribution_tier=source_spec.redistribution_tier,
                    native_resolution_m=provider.native_resolution_m,
                    elevation_uncertainty_m=source_spec.elevation_uncertainty_m,
                    role="primary",
                    used_in_profile=used_in_profile,
                )
                ordered = (src_entry,)
                tier, public_allowed = aggregate_redistribution_tier(ordered)
                bundle_digest = compute_bundle_digest_sha256(
                    ordered,
                    crs_status=session.crs_params.status.value,
                    sampling_mode=self._sampling_mode.value,
                    seam_blend_mode="SINGLE_SOURCE",
                    boundary_edge_policy=self._boundary_edge_policy.value,
                )
                receipt = RealTerrainProvenanceReceipt(
                    bundle_digest_sha256=bundle_digest,
                    ordered_sources=ordered,
                    redistribution_tier=tier,
                    public_export_allowed=public_allowed,
                    crs_status=session.crs_params.status.value,
                    crs_provisional=session.crs_params.provisional,
                    sampling_mode=self._sampling_mode.value,
                    seam_blend_mode="SINGLE_SOURCE",
                    tile_cache_hits=hits_delta,
                    tile_cache_misses=misses_delta,
                    open_count=session.open_count,
                    sha256_check_count=session.sha256_check_count,
                    multiscale_transitions=0,
                    observer_body_fixed_frame="MOON_ME",
                )
                built.append(RealHorizonCalculation(profile=profile, provenance=receipt))
            results = tuple(built)
        except BaseException as error:
            calc_error = error
        finally:
            if provider is not None:
                try:
                    provider.invalidate()
                except BaseException as err:
                    cleanup_errors.append(err)
            try:
                session.close()
            except BaseException as err:
                cleanup_errors.append(err)

        if calc_error is not None:
            if cleanup_errors and isinstance(calc_error, Exception):
                raise ExceptionGroup(
                    "real horizon calculation and cleanup failed", [calc_error, *cleanup_errors]
                ) from None
            raise calc_error
        if cleanup_errors:
            raise RealTerrainIntegrityError(f"Real terrain cleanup failure: {cleanup_errors[0]}")
        if len(results) != len(requests):
            raise RealTerrainIntegrityError(
                "Calculation finished without producing results and receipts for full batch."
            )
        return results


def build_g4_observer_handoff(request: HorizonRequest) -> ObserverBodyFixedState:
    """Construct the clean G3 -> G4 MOON_ME body-fixed observer handoff packet."""
    return observer_body_fixed_state(
        request.observer,
        observer_height_m=request.observer_height_m,
    )


class RealBundleBatchServiceAdapter:
    """Bridge real single-source or multi-scale G3 services into M2 CandidateBatchOrchestrator."""

    def __init__(
        self,
        manifest_registry: Mapping[str, RealRasterSourceSpec | Sequence[MultiScaleLayerConfig]],
        *,
        single_service: RealHorizonApplicationService | None = None,
        multiscale_service: MultiScaleHorizonApplicationService | None = None,
        policy: MultiScaleSeamPolicy | None = None,
        sampling_mode: SamplingMode = SamplingMode.BILINEAR,
        snapshot_mode: RealRasterSnapshotMode = RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root: Path | None = None,
        temporary_parent: Path | None = None,
        verify_sha256_on_open: bool = True,
    ) -> None:
        """Initialize the M2 batch service adapter from a trusted real/multi-scale registry."""
        self._registry = dict(manifest_registry)
        self._single_service = single_service or RealHorizonApplicationService(
            snapshot_mode=snapshot_mode,
            trusted_root=trusted_root,
            temporary_parent=temporary_parent,
            sampling_mode=sampling_mode,
            verify_sha256_on_open=verify_sha256_on_open,
        )
        self._multiscale_service = multiscale_service
        self._policy = policy
        self._sampling_mode = sampling_mode
        self._snapshot_mode = snapshot_mode
        self._trusted_root = trusted_root
        self._temporary_parent = temporary_parent
        self._verify_sha256_on_open = verify_sha256_on_open

    def _resolve_target(
        self, manifest_id: str
    ) -> RealRasterSourceSpec | Sequence[MultiScaleLayerConfig]:
        """Resolve `manifest_id` against the trusted G3 bundle registry fail-closed."""
        if manifest_id not in self._registry:
            raise SyntheticHorizonCalculationError(
                SyntheticHorizonFailure(
                    SyntheticHorizonFailureCategory.DATASET_INTEGRITY_FAILURE,
                    SyntheticHorizonFailureScope.SHARED_DATASET,
                    "M1_DATASET_INTEGRITY_FAILURE",
                    "configured manifest_id is not registered in trusted G3 bundle registry",
                    False,
                )
            )
        return self._registry[manifest_id]

    def _multiscale_service_instance(self) -> MultiScaleHorizonApplicationService:
        """Return configured or default `MultiScaleHorizonApplicationService` instance."""
        from simulator.terrain_adapter.multiscale import MultiScaleHorizonApplicationService

        return self._multiscale_service or MultiScaleHorizonApplicationService(
            policy=self._policy,
            sampling_mode=self._sampling_mode,
            snapshot_mode=self._snapshot_mode,
            trusted_root=self._trusted_root,
            temporary_parent=self._temporary_parent,
            verify_sha256_on_open=self._verify_sha256_on_open,
        )

    @staticmethod
    def _raise_mapped_batch_error(error: BaseException) -> None:
        """Translate internal real-terrain exceptions to M1 batch calculation failures."""
        if isinstance(error, RealTerrainIntegrityError):
            raise SyntheticHorizonCalculationError(
                SyntheticHorizonFailure(
                    SyntheticHorizonFailureCategory.DATASET_INTEGRITY_FAILURE,
                    SyntheticHorizonFailureScope.SHARED_DATASET,
                    "M1_DATASET_INTEGRITY_FAILURE",
                    "shared real terrain integrity verification failed",
                    False,
                )
            ) from None
        if isinstance(error, RealHorizonCancellationError):
            raise SyntheticHorizonCalculationError(
                SyntheticHorizonFailure(
                    SyntheticHorizonFailureCategory.CANCELLATION,
                    SyntheticHorizonFailureScope.CANCELLATION,
                    "M1_CANCELLATION",
                    "real terrain calculation was cancelled",
                    False,
                )
            ) from None
        if isinstance(error, RealHorizonTransientError):
            raise SyntheticHorizonCalculationError(
                SyntheticHorizonFailure(
                    SyntheticHorizonFailureCategory.TRANSIENT_EXECUTION_FAILURE,
                    SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
                    "M1_TRANSIENT_EXECUTION_FAILURE",
                    "real terrain calculation encountered a transient failure",
                    True,
                )
            ) from None
        raise SyntheticHorizonCalculationError(
            SyntheticHorizonFailure(
                SyntheticHorizonFailureCategory.CANDIDATE_EXECUTION_FAILURE,
                SyntheticHorizonFailureScope.CANDIDATE_LOCAL,
                "M1_CANDIDATE_EXECUTION_FAILURE",
                "real terrain candidate calculation failed",
                False,
            )
        ) from None

    def calculate_with_receipt(
        self, *, manifest_id: str, request: HorizonRequest
    ) -> RealHorizonCalculation:
        """Execute a registered real/multi-scale terrain bundle returning M2-compatible receipts."""
        return self.calculate_many(manifest_id=manifest_id, requests=(request,))[0]

    def calculate_many(
        self, *, manifest_id: str, requests: Sequence[HorizonRequest]
    ) -> tuple[RealHorizonCalculation, ...]:
        """Execute a batch under ONE verified single-source or multi-scale session lease."""
        for request in requests:
            RealHorizonApplicationService.validate_request(request)
        target = self._resolve_target(manifest_id)
        if not requests:
            return ()
        try:
            if isinstance(target, RealRasterSourceSpec):
                return self._single_service.calculate_many(requests, target)
            return self._multiscale_service_instance().calculate_many(requests, target)
        except Exception as error:
            self._raise_mapped_batch_error(error)
            raise  # unreachable; keeps static analyzers satisfied
