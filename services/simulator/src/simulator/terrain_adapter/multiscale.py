"""Multi-scale NASA lunar terrain registry, selector, companion layers, and conditional seams."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any

from simulator.contracts import LunarCoordinate
from simulator.data_validation import (
    BandRole,
    MultiscaleOverlapStatus,
    validate_multiscale_overlap,
)
from simulator.geodesy import (
    forward_polar_stereographic,
    inverse_polar_stereographic,
    normalize_longitude_east_deg,
    ray_point_on_sphere,
)
from simulator.horizon.engine import (
    HorizonEngine,
    _expected_sample_distances,
    apparent_elevation_deg,
)
from simulator.horizon.models import (
    HorizonProfileResult,
    HorizonRequest,
    ObservationSupportClass,
    TerrainRaySample,
    TerrainRaySupport,
    classify_observation_support,
)
from simulator.terrain_adapter.real_provider import (
    BoundaryEdgePolicy,
    PointSampleOutcome,
    RealRasterTerrainProvider,
    SamplingMode,
    build_ray_support,
)
from simulator.terrain_adapter.real_service import (
    OrderedSourceProvenance,
    RealHorizonCalculation,
    RealTerrainProvenanceReceipt,
    aggregate_redistribution_tier,
    compute_bundle_digest_sha256,
)
from simulator.terrain_adapter.real_store import (
    EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS as EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS,
)
from simulator.terrain_adapter.real_store import (
    NASA_LUNAR_PRODUCT_CATALOG as NASA_LUNAR_PRODUCT_CATALOG,
)
from simulator.terrain_adapter.real_store import (
    ProductCatalogRule,
    RealRasterSnapshotMode,
    RealRasterSourceSpec,
    RealTerrainIntegrityError,
    TerrainTier,
    VerifiedRealRasterSession,
    validate_product_governance,
)


class SeamBlendMode(str, Enum):
    """Explicit seam transition behavior across multi-scale raster boundaries."""

    UNBLENDED_EXPLICIT = "UNBLENDED_EXPLICIT"
    CONDITIONAL_COSINE_ANNULUS = "CONDITIONAL_COSINE_ANNULUS"


class LdecSupportPolicy(str, Enum):
    """How optional LOLA data-count (`LDEC`) companion layers govern terrain support."""

    FLAG_INTERPOLATED_ONLY = "FLAG_INTERPOLATED_ONLY"
    REJECT_ZERO_SUPPORT = "REJECT_ZERO_SUPPORT"


@dataclass(frozen=True)
class MultiScaleLayerConfig:
    """One terrain source assigned to a tier, optional distance cutoff, and companion maps."""

    spec: RealRasterSourceSpec
    tier: TerrainTier
    priority_within_tier: int = 0
    max_distance_m: float | None = None
    min_latitude_deg: float | None = None
    max_latitude_deg: float | None = None
    ldec_spec: RealRasterSourceSpec | None = None
    effres_spec: RealRasterSourceSpec | None = None
    uncertainty_spec: RealRasterSourceSpec | None = None
    ldec_policy: LdecSupportPolicy = LdecSupportPolicy.FLAG_INTERPOLATED_ONLY

    def __post_init__(self) -> None:
        """Validate layer product governance, band roles, and positive finite max_distance_m."""
        if self.spec.band_role is not BandRole.ELEVATION:
            raise RealTerrainIntegrityError(
                "MultiScaleLayerConfig primary spec must use BandRole.ELEVATION, "
                f"got '{self.spec.band_role.value}'."
            )
        primary_rule = validate_product_governance(
            self.spec.product_identifier,
            self.spec.origin_class,
            self.spec.redistribution_tier,
            allow_synthetic_unspecified=self.spec.allow_synthetic_unspecified,
            source_filename=self.spec.raster_path.name,
            band_role=self.spec.band_role,
        )
        if primary_rule is not None and not primary_rule.is_elevation_product:
            raise RealTerrainIntegrityError(
                f"MultiScaleLayerConfig primary product '{self.spec.product_identifier}' "
                "is not an elevation DEM product."
            )
        companion_specs = (
            (BandRole.LDEC, self.ldec_spec),
            (BandRole.EFFRES, self.effres_spec),
            (BandRole.UNCERTAINTY, self.uncertainty_spec),
        )
        for expected_role, candidate_spec in companion_specs:
            if candidate_spec is None:
                continue
            if candidate_spec.band_role not in {
                expected_role,
                BandRole.ELEVATION,
                BandRole.UNSPECIFIED,
            }:
                raise RealTerrainIntegrityError(
                    f"Companion '{candidate_spec.source_id}' has incompatible band_role "
                    f"'{candidate_spec.band_role.value}' for {expected_role.value} slot."
                )
            validate_product_governance(
                candidate_spec.product_identifier,
                candidate_spec.origin_class,
                candidate_spec.redistribution_tier,
                allow_synthetic_unspecified=candidate_spec.allow_synthetic_unspecified,
                source_filename=candidate_spec.raster_path.name,
                band_role=candidate_spec.band_role,
            )
        if self.max_distance_m is not None and (
            not math.isfinite(self.max_distance_m) or self.max_distance_m <= 0.0
        ):
            raise RealTerrainIntegrityError("Layer max_distance_m must be finite and positive.")


@dataclass(frozen=True)
class SeamTransitionRecord:
    """Diagnostic record for every tier transition, seam blend, or fallback along a ray."""

    azimuth_deg: float
    distance_m: float
    from_source_id: str | None
    to_source_id: str | None
    reason: str
    blended: bool = False
    blend_weight_fine: float | None = None
    local_elevation_residual_m: float | None = None
    is_discontinuity: bool = False
    propagated_uncertainty_m: float | None = None


@dataclass(frozen=True)
class MultiScaleRoutingPolicy:
    """Multi-scale tier routing policy governing distance thresholds and origins."""

    tier1_max_distance_m: float = 5_000.0  # 5 m DEM near-field range cutoff
    tier2_max_distance_m: float = 25_000.0  # 80 m DEM mid-field range cutoff
    tier3_max_distance_m: float = 120_000.0  # 240 m DEM far-field range cutoff
    distance_reference: str = "OBSERVER_RAY_ORIGIN"  # Great-circle distance along ray from observer

    def __post_init__(self) -> None:
        """Validate strictly positive monotonic tier cutoffs."""
        if (
            self.tier1_max_distance_m <= 0.0
            or self.tier2_max_distance_m < self.tier1_max_distance_m
            or self.tier3_max_distance_m < self.tier2_max_distance_m
        ):
            raise RealTerrainIntegrityError(
                "MultiScaleRoutingPolicy thresholds must be strictly positive and monotonic: "
                "0 < tier1 <= tier2 <= tier3."
            )


@dataclass(frozen=True)
class MultiScaleSeamPolicy:
    """Explicit configuration for cross-tier cutoffs and conditional cosine seam blending."""

    tier1_max_distance_m: float = 5_000.0
    tier2_max_distance_m: float = 25_000.0
    tier3_max_distance_m: float = 120_000.0
    seam_blend_mode: SeamBlendMode = SeamBlendMode.UNBLENDED_EXPLICIT
    blend_annulus_width_m: float = 200.0
    max_blend_step_m: float = 5.0
    propagate_seam_uncertainty: bool = True
    routing: MultiScaleRoutingPolicy | None = None

    def __post_init__(self) -> None:
        """Validate monotonic positive tier cutoffs and finite seam blend dimensions."""
        if self.routing is not None:
            object.__setattr__(self, "tier1_max_distance_m", self.routing.tier1_max_distance_m)
            object.__setattr__(self, "tier2_max_distance_m", self.routing.tier2_max_distance_m)
            object.__setattr__(self, "tier3_max_distance_m", self.routing.tier3_max_distance_m)
        if (
            self.tier1_max_distance_m <= 0.0
            or self.tier2_max_distance_m < self.tier1_max_distance_m
            or self.tier3_max_distance_m < self.tier2_max_distance_m
        ):
            raise RealTerrainIntegrityError(
                "Tier distance cutoffs must be positive and non-decreasing."
            )
        if self.blend_annulus_width_m <= 0.0 or not math.isfinite(self.blend_annulus_width_m):
            raise RealTerrainIntegrityError("blend_annulus_width_m must be positive and finite.")
        if self.max_blend_step_m < 0.0 or not math.isfinite(self.max_blend_step_m):
            raise RealTerrainIntegrityError("max_blend_step_m must be finite and non-negative.")

    @property
    def routing_policy(self) -> MultiScaleRoutingPolicy:
        """Return explicit MultiScaleRoutingPolicy instance matching configured cutoffs."""
        return MultiScaleRoutingPolicy(
            tier1_max_distance_m=self.tier1_max_distance_m,
            tier2_max_distance_m=self.tier2_max_distance_m,
            tier3_max_distance_m=self.tier3_max_distance_m,
        )

    def default_cutoff_for_tier(self, tier: TerrainTier) -> float:
        """Return the configured distance cutoff in metres for a terrain tier."""
        if tier is TerrainTier.TIER_1_NEAR_FIELD:
            return self.tier1_max_distance_m
        if tier is TerrainTier.TIER_2_MID_FIELD:
            return self.tier2_max_distance_m
        return self.tier3_max_distance_m


@dataclass(frozen=True)
class AdaptiveRaySamplingPolicy:
    """Adaptive multi-scale distance step sizing and local slope/discontinuity refinement."""

    tier1_step_m: float = 5.0  # 5m DEM tier interval (suggested 2.5 - 5.0 m)
    tier2_step_m: float = 25.0  # 80m DEM tier interval (suggested 20 - 40 m)
    tier3_step_m: float = 80.0  # 240m DEM tier interval (suggested 60 - 120 m)
    steep_slope_threshold_deg: float = 15.0  # refine step when terrain slope exceeds threshold
    enable_steep_refinement: bool = True
    enable_seam_refinement: bool = True
    seam_refinement_margin_m: float = 200.0
    seam_refinement_step_m: float = 5.0

    def __post_init__(self) -> None:
        """Validate positive finite intervals and thresholds."""
        for name, val in (
            ("tier1_step_m", self.tier1_step_m),
            ("tier2_step_m", self.tier2_step_m),
            ("tier3_step_m", self.tier3_step_m),
            ("seam_refinement_margin_m", self.seam_refinement_margin_m),
            ("seam_refinement_step_m", self.seam_refinement_step_m),
        ):
            if not isinstance(val, (int, float)) or not math.isfinite(val) or val <= 0:
                raise RealTerrainIntegrityError(f"{name} must be finite and strictly positive.")
        if not (0.0 < self.steep_slope_threshold_deg < 90.0):
            raise RealTerrainIntegrityError("steep_slope_threshold_deg must be in (0, 90) degrees.")


def generate_adaptive_sample_distances(
    maximum_distance_m: float,
    sampling_policy: AdaptiveRaySamplingPolicy,
    seam_policy: MultiScaleSeamPolicy,
) -> tuple[float, ...]:
    """Generate tier-adapted non-uniform sample distances with boundary refinement."""
    if maximum_distance_m <= 0.0 or not math.isfinite(maximum_distance_m):
        raise RealTerrainIntegrityError("maximum_distance_m must be finite and positive.")

    distances: list[float] = []
    current_d = 0.0
    r1 = seam_policy.tier1_max_distance_m
    r2 = seam_policy.tier2_max_distance_m
    w = sampling_policy.seam_refinement_margin_m

    while current_d < maximum_distance_m - 1e-6:
        if current_d < r1:
            step = sampling_policy.tier1_step_m
        elif current_d < r2:
            step = sampling_policy.tier2_step_m
        else:
            step = sampling_policy.tier3_step_m

        if sampling_policy.enable_seam_refinement:
            near_seam1 = abs(current_d - r1) <= w
            near_seam2 = abs(current_d - r2) <= w
            if near_seam1 or near_seam2:
                step = min(step, sampling_policy.seam_refinement_step_m)

        current_d += step
        if current_d >= maximum_distance_m - 1e-6:
            distances.append(maximum_distance_m)
            break
        distances.append(current_d)

    return tuple(sorted(set(distances)))


@dataclass
class _OpenedLayerRuntime:
    config: MultiScaleLayerConfig
    session: VerifiedRealRasterSession
    provider: RealRasterTerrainProvider
    catalog_rule: ProductCatalogRule | None
    effective_max_distance_m: float
    ldec_session: VerifiedRealRasterSession | None = None
    ldec_provider: RealRasterTerrainProvider | None = None
    effres_session: VerifiedRealRasterSession | None = None
    effres_provider: RealRasterTerrainProvider | None = None
    uncertainty_session: VerifiedRealRasterSession | None = None
    uncertainty_provider: RealRasterTerrainProvider | None = None
    used_samples: int = 0
    ldec_zero_hits: int = 0
    ldec_nodata_hits: int = 0
    ldec_feathered_hits: int = 0

    def resolved_latitude_bounds(self) -> tuple[float | None, float | None]:
        """Return resolved min/max latitude envelope intersected with catalog rules."""
        min_lat = self.config.min_latitude_deg
        max_lat = self.config.max_latitude_deg
        if self.catalog_rule is not None:
            min_lat = (
                self.catalog_rule.min_latitude_deg
                if min_lat is None
                else max(min_lat, self.catalog_rule.min_latitude_deg)
            )
            max_lat = (
                self.catalog_rule.max_latitude_deg
                if max_lat is None
                else min(max_lat, self.catalog_rule.max_latitude_deg)
            )
        return min_lat, max_lat

    def allows_latitude(self, latitude_deg: float) -> bool:
        """Check whether `latitude_deg` lies inside the layer's effective latitude envelope."""
        min_lat, max_lat = self.resolved_latitude_bounds()
        if min_lat is not None and latitude_deg < min_lat:
            return False
        if max_lat is not None and latitude_deg > max_lat:
            return False
        return True


def _cosine_blend_weight(distance_m: float, cutoff_m: float, width_m: float) -> float:
    """Return raised cosine weight in [0, 1] for fine layer across [cutoff - width, cutoff]."""
    start_m = cutoff_m - width_m
    if distance_m <= start_m:
        return 1.0
    if distance_m >= cutoff_m:
        return 0.0
    phase = (distance_m - start_m) / width_m
    return 0.5 * (1.0 + math.cos(math.pi * phase))


class MultiScaleTerrainRayProvider:
    """Multi-scale NASA lunar TerrainRayProvider with deterministic fallback & conditional seams."""

    def __init__(
        self,
        layers: Sequence[MultiScaleLayerConfig],
        *,
        policy: MultiScaleSeamPolicy | None = None,
        adaptive_policy: AdaptiveRaySamplingPolicy | None = None,
        sampling_mode: SamplingMode = SamplingMode.BILINEAR,
        boundary_edge_policy: BoundaryEdgePolicy = BoundaryEdgePolicy.CLAMP_WITHIN_AREA,
        snapshot_mode: RealRasterSnapshotMode = RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root: Path | None = None,
        temporary_parent: Path | None = None,
        verify_sha256_on_open: bool = True,
        tile_size: int = 256,
        max_cached_tiles: int = 32,
    ) -> None:
        """Configure ordered multi-scale raster layers, policy, and snapshot settings."""
        if not layers:
            raise RealTerrainIntegrityError(
                "MultiScaleTerrainRayProvider requires at least one layer."
            )
        self._policy = policy or MultiScaleSeamPolicy()
        self._adaptive_policy = adaptive_policy
        self._sampling_mode = sampling_mode
        self._boundary_edge_policy = boundary_edge_policy
        self._snapshot_mode = snapshot_mode
        self._trusted_root = trusted_root
        self._temporary_parent = temporary_parent
        self._verify_sha256_on_open = verify_sha256_on_open
        self._tile_size = tile_size
        self._max_cached_tiles = max_cached_tiles

        seen_ids: set[str] = set()
        for layer in layers:
            if layer.spec.source_id in seen_ids:
                raise RealTerrainIntegrityError(
                    f"Duplicate multi-scale source_id '{layer.spec.source_id}'."
                )
            seen_ids.add(layer.spec.source_id)

        self._configs = tuple(
            sorted(
                layers,
                key=lambda item: (int(item.tier), item.priority_within_tier, item.spec.source_id),
            )
        )
        self._runtimes: list[_OpenedLayerRuntime] = []
        self._verified_blend_pairs: set[tuple[str, str]] = set()
        self._transitions: list[SeamTransitionRecord] = []
        self._opened = False
        self._closed = False

    def __enter__(self) -> MultiScaleTerrainRayProvider:
        """Open all configured primary and companion raster leases on entry."""
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        """Close all opened raster leases and clean up temporary snapshots on exit."""
        self.close()

    @property
    def transitions(self) -> tuple[SeamTransitionRecord, ...]:
        """Return recorded cross-tier seam transition and fallback diagnostics."""
        return tuple(self._transitions)

    @property
    def policy(self) -> MultiScaleSeamPolicy:
        """Return the configured multi-scale seam blending and cutoff policy."""
        return self._policy

    @property
    def source_id(self) -> str:
        """Composite identifier representing configured multi-scale source layers."""
        return "+".join(c.spec.source_id for c in self._configs)

    @property
    def native_resolution_m(self) -> float:
        """Finest nominal horizontal resolution in metres among configured tiers."""
        res_list = [
            c.spec.native_resolution_m
            for c in self._configs
            if c.spec.native_resolution_m is not None and c.spec.native_resolution_m > 0
        ]
        return min(res_list) if res_list else 240.0

    def sample_lat_lon(self, latitude_deg: float, longitude_deg: float) -> PointSampleOutcome:
        """Sample composite elevation across tiers at spherical lunar coordinates."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")
        lat_norm = float(latitude_deg)
        lon_norm = normalize_longitude_east_deg(float(longitude_deg))
        for rt in self._runtimes:
            x_m, y_m = forward_polar_stereographic(lat_norm, lon_norm, rt.session.crs_params)
            elev, _, _, _, _ = self._sample_runtime(rt, x_m, y_m, lat_norm)
            if elev is not None:
                return PointSampleOutcome(elevation_m=elev, reason=None, in_bounds=True)
        return PointSampleOutcome(
            elevation_m=None, reason="all_tiers_nodata_or_out_of_bounds", in_bounds=False
        )

    def sample_projected(self, x_m: float, y_m: float) -> PointSampleOutcome:
        """Sample composite elevation across tiers at projected polar stereographic coordinates."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")
        lat_deg, lon_deg = inverse_polar_stereographic(
            x_m, y_m, self._runtimes[0].session.crs_params
        )
        return self.sample_lat_lon(lat_deg, lon_deg)

    def get_elevation(
        self,
        bounds: tuple[float, float, float, float] | None = None,
        resolution_m: float | None = None,
    ) -> Any:
        """Return elevation sample or array from the primary active tier."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")
        return self._runtimes[0].provider.get_elevation(bounds=bounds, resolution_m=resolution_m)

    def get_uncertainty(
        self,
        bounds: tuple[float, float, float, float] | None = None,
        resolution_m: float | None = None,
    ) -> Any:
        """Return companion uncertainty raster array or sample if available on the primary tier."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")
        if self._runtimes[0].uncertainty_provider is not None:
            return self._runtimes[0].uncertainty_provider.get_elevation(
                bounds=bounds, resolution_m=resolution_m
            )
        return None

    def get_metadata(self) -> dict[str, Any]:
        """Return standardized composite multi-scale metadata."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")
        return {
            "source_id": self.source_id,
            "native_resolution_m": self.native_resolution_m,
            "policy": {
                "seam_blend_mode": self._policy.seam_blend_mode.value,
                "tier1_max_distance_m": self._policy.tier1_max_distance_m,
                "tier2_max_distance_m": self._policy.tier2_max_distance_m,
                "tier3_max_distance_m": self._policy.tier3_max_distance_m,
                "blend_annulus_width_m": self._policy.blend_annulus_width_m,
            },
            "tiers": [
                {
                    "source_id": rt.config.spec.source_id,
                    "tier": rt.config.tier.value,
                    "resolution_m": rt.provider.native_resolution_m,
                    "has_ldec": rt.ldec_provider is not None,
                    "has_effres": rt.effres_provider is not None,
                    "has_uncertainty": rt.uncertainty_provider is not None,
                }
                for rt in self._runtimes
            ],
        }

    def cache_stats(self) -> dict[str, Any]:
        """Aggregate tile cache performance metrics across all active tier and companion rasters."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")
        total_hits = 0
        total_misses = 0
        total_evictions = 0
        total_memory = 0
        total_cached_tiles = 0
        layer_stats: dict[str, Any] = {}

        for rt in self._runtimes:
            for prov in (
                rt.provider,
                rt.ldec_provider,
                rt.effres_provider,
                rt.uncertainty_provider,
            ):
                if prov is not None:
                    st = prov.cache_stats()
                    total_hits += st["hits"]
                    total_misses += st["misses"]
                    total_evictions += st["evictions"]
                    total_memory += st["memory_bytes"]
                    total_cached_tiles += st["cached_tiles"]
                    layer_stats[prov.source_id] = st

        total_q = total_hits + total_misses
        return {
            "hits": total_hits,
            "misses": total_misses,
            "evictions": total_evictions,
            "cached_tiles": total_cached_tiles,
            "memory_bytes": total_memory,
            "hit_ratio": (total_hits / total_q) if total_q > 0 else 0.0,
            "layers": layer_stats,
        }

    def clear_cache(self) -> None:
        """Evict all cached tiles and reset query counters across all active providers."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")
        for rt in self._runtimes:
            rt.provider.clear_cache()
            if rt.ldec_provider is not None:
                rt.ldec_provider.clear_cache()
            if rt.effres_provider is not None:
                rt.effres_provider.clear_cache()
            if rt.uncertainty_provider is not None:
                rt.uncertainty_provider.clear_cache()

    def _verify_companion_geometry(
        self,
        primary_session: VerifiedRealRasterSession,
        companion_session: VerifiedRealRasterSession,
        *,
        companion_role: str,
        companion_source_id: str,
    ) -> None:
        """Require companion LDEC/EFFRES/uncertainty grids to match primary DEM geometry."""
        pri_grid = primary_session.grid
        cmp_grid = companion_session.grid
        if (pri_grid.width, pri_grid.height) != (cmp_grid.width, cmp_grid.height):
            raise RealTerrainIntegrityError(
                f"Companion '{companion_source_id}' ({companion_role}) dimensions "
                f"({cmp_grid.width}x{cmp_grid.height}) do not match primary layer "
                f"({pri_grid.width}x{pri_grid.height})."
            )
        if pri_grid.pixel_registration != cmp_grid.pixel_registration:
            raise RealTerrainIntegrityError(
                f"Companion '{companion_source_id}' ({companion_role}) pixel registration "
                f"({cmp_grid.pixel_registration.value}) differs from primary layer "
                f"({pri_grid.pixel_registration.value})."
            )
        pri_t = pri_grid.transform
        cmp_t = cmp_grid.transform
        for attr in ("a", "b", "c", "d", "e", "f"):
            if not math.isclose(
                float(getattr(pri_t, attr)),
                float(getattr(cmp_t, attr)),
                rel_tol=1e-7,
                abs_tol=1e-6,
            ):
                raise RealTerrainIntegrityError(
                    f"Companion '{companion_source_id}' ({companion_role}) affine transform "
                    "does not match primary DEM grid."
                )
        pri_crs = primary_session.crs_params
        cmp_crs = companion_session.crs_params
        if (
            pri_crs.hemisphere != cmp_crs.hemisphere
            or pri_crs.frame_kind != cmp_crs.frame_kind
            or not math.isclose(
                pri_crs.latitude_of_origin_deg, cmp_crs.latitude_of_origin_deg, abs_tol=1e-6
            )
            or not math.isclose(
                pri_crs.central_meridian_deg, cmp_crs.central_meridian_deg, abs_tol=1e-6
            )
            or not math.isclose(
                pri_crs.scale_factor_k0, cmp_crs.scale_factor_k0, rel_tol=1e-9, abs_tol=1e-9
            )
            or not math.isclose(pri_crs.false_easting_m, cmp_crs.false_easting_m, abs_tol=1e-6)
            or not math.isclose(pri_crs.false_northing_m, cmp_crs.false_northing_m, abs_tol=1e-6)
            or not math.isclose(pri_crs.radius_m, cmp_crs.radius_m, abs_tol=1e-3)
        ):
            raise RealTerrainIntegrityError(
                f"Companion '{companion_source_id}' ({companion_role}) CRS parameters "
                "do not match primary DEM CRS."
            )

    def _open_single_session(
        self,
        spec: RealRasterSourceSpec,
        *,
        sampling_mode_override: SamplingMode | None = None,
        companion_role: BandRole | None = None,
    ) -> tuple[VerifiedRealRasterSession, RealRasterTerrainProvider]:
        """Open one verified raster session and paired tile-cached provider cleanly."""
        if companion_role is None:
            if spec.band_role is not BandRole.ELEVATION:
                raise RealTerrainIntegrityError(
                    f"Primary layer '{spec.source_id}' must use BandRole.ELEVATION, "
                    f"got '{spec.band_role.value}'."
                )
            effective_spec = spec
            active_role = spec.band_role
        else:
            if spec.band_role not in {companion_role, BandRole.ELEVATION, BandRole.UNSPECIFIED}:
                raise RealTerrainIntegrityError(
                    f"Companion '{spec.source_id}' band_role '{spec.band_role.value}' "
                    f"conflicts with slot '{companion_role.value}'."
                )
            active_role = companion_role
            effective_spec = (
                replace(spec, band_role=companion_role)
                if spec.band_role != companion_role
                else spec
            )
        session = VerifiedRealRasterSession(
            effective_spec,
            mode=self._snapshot_mode,
            trusted_root=self._trusted_root,
            temporary_parent=self._temporary_parent,
            verify_sha256_on_open=self._verify_sha256_on_open,
        )
        session.open()
        try:
            provider = RealRasterTerrainProvider(
                session,
                sampling_mode=(
                    sampling_mode_override
                    if sampling_mode_override is not None
                    else self._sampling_mode
                ),
                boundary_edge_policy=self._boundary_edge_policy,
                tile_size=self._tile_size,
                max_cached_tiles=self._max_cached_tiles,
                band_role=active_role,
            )
        except BaseException:
            try:
                session.close()
            except BaseException:
                pass
            raise
        return session, provider

    def open(self) -> None:
        """Open all layer and companion sessions once and verify conditional blend pairs."""
        if self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider cannot be reopened.")
        try:
            for cfg in self._configs:
                if cfg.spec.band_role is not BandRole.ELEVATION:
                    raise RealTerrainIntegrityError(
                        f"Primary layer '{cfg.spec.source_id}' must use BandRole.ELEVATION."
                    )
                rule = validate_product_governance(
                    cfg.spec.product_identifier,
                    cfg.spec.origin_class,
                    cfg.spec.redistribution_tier,
                    allow_synthetic_unspecified=cfg.spec.allow_synthetic_unspecified,
                    source_filename=cfg.spec.raster_path.name,
                    band_role=cfg.spec.band_role,
                )
                if rule is not None and not rule.is_elevation_product:
                    raise RealTerrainIntegrityError(
                        f"Product '{cfg.spec.product_identifier}' is not an elevation DEM product."
                    )
                layer_sessions: list[VerifiedRealRasterSession] = []
                try:
                    session, provider = self._open_single_session(cfg.spec)
                    layer_sessions.append(session)
                    cutoff = (
                        cfg.max_distance_m
                        if cfg.max_distance_m is not None
                        else self._policy.default_cutoff_for_tier(cfg.tier)
                    )
                    ldec_session = None
                    ldec_provider = None
                    if cfg.ldec_spec is not None:
                        # Preserve discrete companion counts without bilinear interpolation.
                        ldec_session, ldec_provider = self._open_single_session(
                            cfg.ldec_spec,
                            sampling_mode_override=SamplingMode.NEAREST,
                            companion_role=BandRole.LDEC,
                        )
                        layer_sessions.append(ldec_session)
                        self._verify_companion_geometry(
                            session,
                            ldec_session,
                            companion_role="ldec",
                            companion_source_id=cfg.ldec_spec.source_id,
                        )
                    effres_session = None
                    effres_provider = None
                    if cfg.effres_spec is not None:
                        effres_session, effres_provider = self._open_single_session(
                            cfg.effres_spec,
                            sampling_mode_override=SamplingMode.NEAREST,
                            companion_role=BandRole.EFFRES,
                        )
                        layer_sessions.append(effres_session)
                        self._verify_companion_geometry(
                            session,
                            effres_session,
                            companion_role="effres",
                            companion_source_id=cfg.effres_spec.source_id,
                        )
                    uncertainty_session = None
                    uncertainty_provider = None
                    if cfg.uncertainty_spec is not None:
                        uncertainty_session, uncertainty_provider = self._open_single_session(
                            cfg.uncertainty_spec,
                            sampling_mode_override=SamplingMode.NEAREST,
                            companion_role=BandRole.UNCERTAINTY,
                        )
                        layer_sessions.append(uncertainty_session)
                        self._verify_companion_geometry(
                            session,
                            uncertainty_session,
                            companion_role="uncertainty",
                            companion_source_id=cfg.uncertainty_spec.source_id,
                        )

                    self._runtimes.append(
                        _OpenedLayerRuntime(
                            config=cfg,
                            session=session,
                            provider=provider,
                            catalog_rule=rule,
                            effective_max_distance_m=cutoff,
                            ldec_session=ldec_session,
                            ldec_provider=ldec_provider,
                            effres_session=effres_session,
                            effres_provider=effres_provider,
                            uncertainty_session=uncertainty_session,
                            uncertainty_provider=uncertainty_provider,
                        )
                    )
                except BaseException:
                    for open_session in reversed(layer_sessions):
                        try:
                            open_session.close()
                        except BaseException:
                            pass
                    raise

            if self._policy.seam_blend_mode is SeamBlendMode.CONDITIONAL_COSINE_ANNULUS:
                self._validate_all_adjacent_tier_overlaps()
            self._opened = True
        except BaseException:
            self.close()
            raise

    def _validate_all_adjacent_tier_overlaps(self) -> None:
        """Validate fine/coarse overlap steps before permitting conditional seam blending."""
        for idx, fine_rt in enumerate(self._runtimes):
            for coarse_rt in self._runtimes[idx + 1 :]:
                if coarse_rt.config.tier <= fine_rt.config.tier:
                    continue
                diag = validate_multiscale_overlap(
                    fine_rt.session.active_path,
                    coarse_rt.session.active_path,
                    max_blend_step_m=self._policy.max_blend_step_m,
                )
                if diag.status in {
                    MultiscaleOverlapStatus.INCOMPATIBLE_STEP_DISCONTINUITY,
                    MultiscaleOverlapStatus.INCOMPATIBLE_CRS_OR_DATUM,
                    MultiscaleOverlapStatus.INCOMPATIBLE_REGISTRATION,
                }:
                    raise RealTerrainIntegrityError(
                        "Conditional seam blending refused between "
                        f"'{fine_rt.provider.source_id}' and '{coarse_rt.provider.source_id}': "
                        f"{diag.status.value} (mean step {diag.mean_signed_difference_m} m, "
                        f"limit {self._policy.max_blend_step_m:.3f} m)."
                    )
                if diag.status in {
                    MultiscaleOverlapStatus.COMPATIBLE_DIRECT,
                    MultiscaleOverlapStatus.COMPATIBLE_REQUIRES_EXPLICIT_BLEND,
                }:
                    self._verified_blend_pairs.add(
                        (fine_rt.provider.source_id, coarse_rt.provider.source_id)
                    )

    def verify_all_unchanged_before_commit(self) -> None:
        """Verify every open DEM and companion raster session remained unchanged."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not active.")
        for rt in self._runtimes:
            rt.session.verify_unchanged_before_commit()
            if rt.ldec_session is not None:
                rt.ldec_session.verify_unchanged_before_commit()
            if rt.effres_session is not None:
                rt.effres_session.verify_unchanged_before_commit()
            if rt.uncertainty_session is not None:
                rt.uncertainty_session.verify_unchanged_before_commit()

    def invalidate(self) -> None:
        """Invalidate all primary and companion provider tile caches across layers."""
        for rt in self._runtimes:
            rt.provider.invalidate()
            if rt.ldec_provider is not None:
                rt.ldec_provider.invalidate()
            if rt.effres_provider is not None:
                rt.effres_provider.invalidate()
            if rt.uncertainty_provider is not None:
                rt.uncertainty_provider.invalidate()

    def close(self) -> None:
        """Invalidate caches and close every open DEM/companion session."""
        self._closed = True
        errors: list[BaseException] = []
        self.invalidate()
        for rt in self._runtimes:
            for sess in (
                rt.session,
                rt.ldec_session,
                rt.effres_session,
                rt.uncertainty_session,
            ):
                if sess is not None:
                    try:
                        sess.close()
                    except BaseException as err:
                        errors.append(err)
        self._runtimes.clear()
        if errors:
            raise RealTerrainIntegrityError(f"Multi-scale cleanup failed: {errors[0]}")

    def _sample_runtime(
        self, rt: _OpenedLayerRuntime, x_m: float, y_m: float, lat_deg: float
    ) -> tuple[
        float | None, float | None, float | None, ObservationSupportClass | None, str | None
    ]:
        """Return (elevation_m, eff_res_m, unc_m, support, reason) for one layer."""
        if not rt.allows_latitude(lat_deg):
            return None, None, None, None, "outside_product_latitude_envelope"

        outcome = rt.provider.sample_projected(x_m, y_m)
        if not outcome.valid or outcome.elevation_m is None:
            return (
                None,
                None,
                None,
                ObservationSupportClass.ZERO_SUPPORT,
                outcome.reason or "missing",
            )

        ldec_val: float | None = None
        if rt.ldec_provider is not None:
            ldec_out = rt.ldec_provider.sample_projected(x_m, y_m)
            if not ldec_out.valid or ldec_out.elevation_m is None:
                rt.ldec_nodata_hits += 1
                if rt.config.ldec_policy is LdecSupportPolicy.REJECT_ZERO_SUPPORT:
                    return None, None, None, ObservationSupportClass.ZERO_SUPPORT, "ldec_nodata"
            else:
                ldec_val = ldec_out.elevation_m
                if ldec_val <= 0.0:
                    rt.ldec_zero_hits += 1
                    if rt.config.ldec_policy is LdecSupportPolicy.REJECT_ZERO_SUPPORT:
                        return (
                            None,
                            None,
                            None,
                            ObservationSupportClass.INTERPOLATED_ONLY,
                            "ldec_zero_support",
                        )
                elif abs(ldec_val - round(ldec_val)) > 1e-6:
                    # Non-integer count signals feathered or interpolated transition zone.
                    rt.ldec_feathered_hits += 1

        eff_res: float | None = None
        if rt.effres_provider is not None:
            eff_out = rt.effres_provider.sample_projected(x_m, y_m)
            if (
                eff_out.valid
                and eff_out.elevation_m is not None
                and math.isfinite(eff_out.elevation_m)
                and eff_out.elevation_m > 0.0
            ):
                eff_res = eff_out.elevation_m

        uncertainty_m: float | None = rt.config.spec.elevation_uncertainty_m
        if rt.uncertainty_provider is not None:
            unc_out = rt.uncertainty_provider.sample_projected(x_m, y_m)
            if (
                unc_out.valid
                and unc_out.elevation_m is not None
                and math.isfinite(unc_out.elevation_m)
                and unc_out.elevation_m >= 0.0
            ):
                uncertainty_m = unc_out.elevation_m

        support_class = classify_observation_support(ldec_val, is_valid=True, effres_m=eff_res)
        return outcome.elevation_m, eff_res, uncertainty_m, support_class, None

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
        *,
        adaptive_policy: AdaptiveRaySamplingPolicy | None = None,
        force_uniform: bool = False,
    ) -> TerrainRaySupport:
        """Sample elevations across tiers with deterministic fallback & conditional cosine seams."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")

        effective_adaptive_policy = (
            None if force_uniform else (adaptive_policy or self._adaptive_policy)
        )
        if effective_adaptive_policy is not None:
            distances = generate_adaptive_sample_distances(
                maximum_distance_m, effective_adaptive_policy, self._policy
            )
        else:
            distances = _expected_sample_distances(maximum_distance_m, sampling_interval_m)

        obs_lat = float(observer.latitude_deg)
        obs_lon = normalize_longitude_east_deg(float(observer.longitude_deg))
        radius_m = self._runtimes[0].session.crs_params.radius_m

        samples_by_idx: dict[int, TerrainRaySample] = {}
        missing_indices: list[int] = []
        source_spans: list[str | None] = [None] * len(distances)
        used_source_ids: list[str] = []
        prev_source_id: str | None = None

        for idx, dist_m in enumerate(distances):
            lat_deg, lon_deg = ray_point_on_sphere(
                obs_lat, obs_lon, azimuth_deg, dist_m, reference_radius_m=radius_m
            )
            chosen_rt: _OpenedLayerRuntime | None = None
            chosen_elev: float | None = None
            chosen_native_res: float | None = None
            chosen_eff_res: float | None = None
            chosen_unc: float | None = None
            chosen_source_id: str | None = None
            chosen_support: ObservationSupportClass | None = None
            fallback_reason: str | None = None
            blended = False
            blend_w: float | None = None
            is_disc = False
            step_residual_m: float | None = None
            propagated_unc: float | None = None

            for rt_idx, rt in enumerate(self._runtimes):
                within_cutoff = dist_m <= rt.effective_max_distance_m + 1e-9
                if not within_cutoff:
                    fallback_reason = "tier_cutoff"
                    continue
                x_m, y_m = forward_polar_stereographic(lat_deg, lon_deg, rt.session.crs_params)
                elev, eff_res, unc_m, supp_cls, rej = self._sample_runtime(rt, x_m, y_m, lat_deg)
                if elev is None:
                    fallback_reason = rej or "missing"
                    continue

                chosen_rt = rt
                chosen_elev = elev
                chosen_native_res = rt.provider.native_resolution_m
                chosen_eff_res = eff_res
                chosen_unc = unc_m
                chosen_source_id = rt.provider.source_id
                chosen_support = supp_cls
                propagated_unc = unc_m

                # Evaluate seam transition against adjacent coarser tier in transition zone
                if dist_m > rt.effective_max_distance_m - self._policy.blend_annulus_width_m:
                    for coarse_rt in self._runtimes[rt_idx + 1 :]:
                        if coarse_rt.config.tier <= rt.config.tier:
                            continue
                        if dist_m > coarse_rt.effective_max_distance_m + 1e-9:
                            continue
                        cx_m, cy_m = forward_polar_stereographic(
                            lat_deg, lon_deg, coarse_rt.session.crs_params
                        )
                        c_elev, c_eff_res, c_unc_m, c_supp_cls, _ = self._sample_runtime(
                            coarse_rt, cx_m, cy_m, lat_deg
                        )
                        if c_elev is not None:
                            step_residual_m = abs(elev - c_elev)
                            if step_residual_m > self._policy.max_blend_step_m:
                                # Step exceeds scientific blending threshold -> flag discontinuity!
                                # Preserve native fine-scale elevation without silent averaging.
                                is_disc = True
                                if self._policy.propagate_seam_uncertainty:
                                    propagated_unc = (
                                        math.hypot(unc_m, step_residual_m)
                                        if unc_m is not None
                                        else step_residual_m
                                    )
                                    chosen_unc = propagated_unc
                            elif (
                                self._policy.seam_blend_mode
                                is SeamBlendMode.CONDITIONAL_COSINE_ANNULUS
                                and (rt.provider.source_id, coarse_rt.provider.source_id)
                                in self._verified_blend_pairs
                            ):
                                w = _cosine_blend_weight(
                                    dist_m,
                                    rt.effective_max_distance_m,
                                    self._policy.blend_annulus_width_m,
                                )
                                chosen_elev = w * elev + (1.0 - w) * c_elev
                                chosen_native_res = max(
                                    rt.provider.native_resolution_m,
                                    coarse_rt.provider.native_resolution_m,
                                )
                                chosen_support = ObservationSupportClass.FEATHERED_OR_TRANSITIONAL
                                if w >= 1.0:
                                    chosen_eff_res = eff_res
                                    chosen_unc = unc_m
                                elif w <= 0.0:
                                    chosen_eff_res = c_eff_res
                                    chosen_unc = c_unc_m
                                else:
                                    chosen_eff_res = (
                                        max(eff_res, c_eff_res)
                                        if (eff_res is not None and c_eff_res is not None)
                                        else None
                                    )
                                    chosen_unc = (
                                        math.hypot(w * unc_m, (1.0 - w) * c_unc_m)
                                        if (unc_m is not None and c_unc_m is not None)
                                        else None
                                    )
                                chosen_source_id = (
                                    f"{rt.provider.source_id}+{coarse_rt.provider.source_id}"
                                )
                                coarse_rt.used_samples += 1
                                blended = True
                                blend_w = w
                                if coarse_rt.provider.source_id not in used_source_ids:
                                    used_source_ids.append(coarse_rt.provider.source_id)
                        break
                break

            if chosen_rt is None or chosen_elev is None or chosen_source_id is None:
                missing_indices.append(idx)
                if prev_source_id is not None:
                    self._transitions.append(
                        SeamTransitionRecord(
                            azimuth_deg=azimuth_deg,
                            distance_m=dist_m,
                            from_source_id=prev_source_id,
                            to_source_id=None,
                            reason=fallback_reason or "all_tiers_missing",
                        )
                    )
                    prev_source_id = None
                continue

            chosen_rt.used_samples += 1
            if chosen_rt.provider.source_id not in used_source_ids:
                used_source_ids.append(chosen_rt.provider.source_id)
            if chosen_source_id not in used_source_ids:
                used_source_ids.append(chosen_source_id)

            if prev_source_id is not None and chosen_source_id != prev_source_id:
                reason = fallback_reason or (
                    "annular_blend"
                    if blended
                    else ("seam_discontinuity_unblended" if is_disc else "tier_switch")
                )
                self._transitions.append(
                    SeamTransitionRecord(
                        azimuth_deg=azimuth_deg,
                        distance_m=dist_m,
                        from_source_id=prev_source_id,
                        to_source_id=chosen_source_id,
                        reason=reason,
                        blended=blended,
                        blend_weight_fine=blend_w,
                        local_elevation_residual_m=step_residual_m,
                        is_discontinuity=is_disc,
                        propagated_uncertainty_m=propagated_unc if is_disc else None,
                    )
                )
            elif blended or is_disc:
                self._transitions.append(
                    SeamTransitionRecord(
                        azimuth_deg=azimuth_deg,
                        distance_m=dist_m,
                        from_source_id=chosen_rt.provider.source_id,
                        to_source_id=chosen_source_id,
                        reason="annular_blend" if blended else "seam_discontinuity_flagged",
                        blended=blended,
                        blend_weight_fine=blend_w,
                        local_elevation_residual_m=step_residual_m,
                        is_discontinuity=is_disc,
                        propagated_uncertainty_m=propagated_unc if is_disc else None,
                    )
                )
            prev_source_id = chosen_source_id

            coord = LunarCoordinate(
                latitude_deg=lat_deg,
                longitude_deg=lon_deg,
                elevation_datum_m=chosen_elev,
            )
            samples_by_idx[idx] = TerrainRaySample(
                distance_m=dist_m,
                coordinate=coord,
                source_id=chosen_source_id,
                native_resolution_m=chosen_native_res,
                effective_resolution_m=chosen_eff_res,
                elevation_uncertainty_m=chosen_unc,
                valid=True,
                observation_support=chosen_support,
            )
            source_spans[idx] = chosen_source_id

        # Steep slope adaptive refinement (Finding 5)
        if (
            effective_adaptive_policy is not None
            and effective_adaptive_policy.enable_steep_refinement
        ):
            refined_samples: list[TerrainRaySample] = []
            sorted_indices = sorted(samples_by_idx.keys())
            steep_tan = math.tan(math.radians(effective_adaptive_policy.steep_slope_threshold_deg))

            for i in range(len(sorted_indices) - 1):
                idx_curr = sorted_indices[i]
                idx_next = sorted_indices[i + 1]
                s_curr = samples_by_idx[idx_curr]
                s_next = samples_by_idx[idx_next]
                refined_samples.append(s_curr)

                if (
                    s_curr.valid
                    and s_next.valid
                    and s_curr.coordinate is not None
                    and s_next.coordinate is not None
                ):
                    delta_d = s_next.distance_m - s_curr.distance_m
                    delta_z = abs(
                        float(s_next.coordinate.elevation_datum_m or 0.0)
                        - float(s_curr.coordinate.elevation_datum_m or 0.0)
                    )
                    if (
                        delta_d > effective_adaptive_policy.tier1_step_m
                        and (delta_z / delta_d) > steep_tan
                    ):
                        mid_d = (s_curr.distance_m + s_next.distance_m) / 2.0
                        mid_lat, mid_lon = ray_point_on_sphere(
                            obs_lat, obs_lon, azimuth_deg, mid_d, reference_radius_m=radius_m
                        )
                        for rt in self._runtimes:
                            if mid_d <= rt.effective_max_distance_m + 1e-9:
                                mx, my = forward_polar_stereographic(
                                    mid_lat, mid_lon, rt.session.crs_params
                                )
                                melev, meff, munc, msupp, _ = self._sample_runtime(
                                    rt, mx, my, mid_lat
                                )
                                if melev is not None:
                                    mid_coord = LunarCoordinate(
                                        latitude_deg=mid_lat,
                                        longitude_deg=mid_lon,
                                        elevation_datum_m=melev,
                                    )
                                    mid_sample = TerrainRaySample(
                                        distance_m=mid_d,
                                        coordinate=mid_coord,
                                        source_id=f"{rt.provider.source_id}:steep_refined",
                                        native_resolution_m=rt.provider.native_resolution_m,
                                        effective_resolution_m=meff,
                                        elevation_uncertainty_m=munc,
                                        valid=True,
                                        observation_support=msupp,
                                    )
                                    refined_samples.append(mid_sample)
                                    break
            if sorted_indices:
                refined_samples.append(samples_by_idx[sorted_indices[-1]])

            if len(refined_samples) > len(sorted_indices):
                refined_samples.sort(key=lambda s: s.distance_m)
                distances = tuple(s.distance_m for s in refined_samples)
                samples_by_idx = {i: s for i, s in enumerate(refined_samples)}
                missing_indices = [i for i, s in enumerate(refined_samples) if not s.valid]
                source_spans = [s.source_id for s in refined_samples]

        return build_ray_support(
            distances=distances,
            samples_by_index=samples_by_idx,
            missing_indices=missing_indices,
            source_span_ids=source_spans,
            maximum_distance_m=maximum_distance_m,
            ordered_source_ids=used_source_ids,
        )

    def evaluate_horizon_convergence(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        *,
        adaptive_policy: AdaptiveRaySamplingPolicy | None = None,
        reference_step_m: float = 2.5,
    ) -> dict[str, float]:
        """Compare adaptive raycast against uniform reference raycast for convergence."""
        policy = adaptive_policy or self._adaptive_policy or AdaptiveRaySamplingPolicy()
        radius_m = self._runtimes[0].session.crs_params.radius_m

        sup_adapt = self.samples_for_ray(
            observer, azimuth_deg, maximum_distance_m, 20.0, adaptive_policy=policy
        )
        sup_ref = self.samples_for_ray(
            observer,
            azimuth_deg,
            maximum_distance_m,
            reference_step_m,
            force_uniform=True,
        )

        obs_datum = float(observer.elevation_datum_m or 0.0)

        def max_angle(support: TerrainRaySupport) -> tuple[float, float]:
            max_ang = -90.0
            crit_dist = 0.0
            for s in support.samples:
                if not s.valid or s.coordinate is None:
                    continue
                d = s.distance_m
                if d <= 1e-3:
                    continue
                sep = d / radius_m
                ang = apparent_elevation_deg(obs_datum, float(s.coordinate.elevation_datum_m), sep)
                if ang > max_ang:
                    max_ang = ang
                    crit_dist = d
            return max_ang, crit_dist

        ang_adapt, d_adapt = max_angle(sup_adapt)
        ang_ref, d_ref = max_angle(sup_ref)
        delta_angle = abs(ang_adapt - ang_ref)

        return {
            "azimuth_deg": azimuth_deg,
            "adaptive_horizon_angle_deg": ang_adapt,
            "reference_horizon_angle_deg": ang_ref,
            "horizon_angle_error_deg": delta_angle,
            "adaptive_sample_count": len(sup_adapt.samples),
            "reference_sample_count": len(sup_ref.samples),
            "converged": float(delta_angle < 0.05),
        }

    def _snapshot_counters(self) -> tuple[int, tuple[tuple[int, int, int, int, int, int], ...]]:
        """Capture transition count and per-layer cumulative counters for per-request deltas."""
        return (
            len(self._transitions),
            tuple(
                (
                    rt.used_samples,
                    rt.provider.tile_cache_hits,
                    rt.provider.tile_cache_misses,
                    rt.ldec_zero_hits,
                    rt.ldec_nodata_hits,
                    rt.ldec_feathered_hits,
                )
                for rt in self._runtimes
            ),
        )

    def _build_receipt_from_counts(
        self,
        *,
        used_flags: tuple[bool, ...],
        total_hits: int,
        total_misses: int,
        transitions_count: int,
        total_ldec_zero: int,
        total_ldec_nodata: int,
        total_ldec_feathered: int,
    ) -> RealTerrainProvenanceReceipt:
        """Build a path-free multi-source provenance receipt from explicit counters."""
        ordered: list[OrderedSourceProvenance] = []
        total_opens = 0
        total_hashes = 0
        for rt, used in zip(self._runtimes, used_flags, strict=True):
            total_opens += rt.session.open_count
            total_hashes += rt.session.sha256_check_count
            min_lat, max_lat = rt.resolved_latitude_bounds()
            companion_specs = tuple(
                comp
                for comp in (
                    rt.config.ldec_spec,
                    rt.config.effres_spec,
                    rt.config.uncertainty_spec,
                )
                if comp is not None
            )
            ordered.append(
                OrderedSourceProvenance(
                    source_id=rt.provider.source_id,
                    product_identifier=rt.config.spec.product_identifier,
                    dataset_checksum_sha256=rt.session.dataset_checksum_sha256,
                    origin_class=rt.config.spec.origin_class,
                    redistribution_tier=rt.config.spec.redistribution_tier,
                    native_resolution_m=rt.provider.native_resolution_m,
                    elevation_uncertainty_m=rt.config.spec.elevation_uncertainty_m,
                    role=f"tier_{int(rt.config.tier)}",
                    used_in_profile=used,
                    effective_max_distance_m=rt.effective_max_distance_m,
                    min_latitude_deg=min_lat,
                    max_latitude_deg=max_lat,
                    ldec_policy=(
                        rt.config.ldec_policy.value if rt.ldec_session is not None else None
                    ),
                    ldec_checksum_sha256=(
                        rt.ldec_session.dataset_checksum_sha256
                        if rt.ldec_session is not None
                        else None
                    ),
                    effres_checksum_sha256=(
                        rt.effres_session.dataset_checksum_sha256
                        if rt.effres_session is not None
                        else None
                    ),
                    uncertainty_checksum_sha256=(
                        rt.uncertainty_session.dataset_checksum_sha256
                        if rt.uncertainty_session is not None
                        else None
                    ),
                    companion_redistribution_tiers=tuple(
                        comp.redistribution_tier for comp in companion_specs
                    ),
                    companion_origin_classes=tuple(comp.origin_class for comp in companion_specs),
                )
            )
        ordered_tuple = tuple(ordered)
        red_tier, public_ok = aggregate_redistribution_tier(ordered_tuple)
        crs_params = self._runtimes[0].session.crs_params
        bundle_digest = compute_bundle_digest_sha256(
            ordered_tuple,
            crs_status=crs_params.status.value,
            sampling_mode=self._sampling_mode.value,
            seam_blend_mode=self._policy.seam_blend_mode.value,
            boundary_edge_policy=self._boundary_edge_policy.value,
            blend_annulus_width_m=self._policy.blend_annulus_width_m,
            max_blend_step_m=self._policy.max_blend_step_m,
        )
        return RealTerrainProvenanceReceipt(
            bundle_digest_sha256=bundle_digest,
            ordered_sources=ordered_tuple,
            redistribution_tier=red_tier,
            public_export_allowed=public_ok,
            crs_status=crs_params.status.value,
            crs_provisional=crs_params.provisional,
            sampling_mode=self._sampling_mode.value,
            seam_blend_mode=self._policy.seam_blend_mode.value,
            tile_cache_hits=total_hits,
            tile_cache_misses=total_misses,
            open_count=total_opens,
            sha256_check_count=total_hashes,
            multiscale_transitions=transitions_count,
            ldec_zero_support_samples=total_ldec_zero,
            ldec_nodata_samples=total_ldec_nodata,
            ldec_feathered_samples=total_ldec_feathered,
            observer_body_fixed_frame="MOON_ME",
        )

    def build_provenance_receipt(self) -> RealTerrainProvenanceReceipt:
        """Construct cumulative path-free multi-source bundle provenance after computation."""
        return self._build_receipt_from_counts(
            used_flags=tuple(rt.used_samples > 0 for rt in self._runtimes),
            total_hits=sum(rt.provider.tile_cache_hits for rt in self._runtimes),
            total_misses=sum(rt.provider.tile_cache_misses for rt in self._runtimes),
            transitions_count=len(self._transitions),
            total_ldec_zero=sum(rt.ldec_zero_hits for rt in self._runtimes),
            total_ldec_nodata=sum(rt.ldec_nodata_hits for rt in self._runtimes),
            total_ldec_feathered=sum(rt.ldec_feathered_hits for rt in self._runtimes),
        )

    def build_delta_provenance_receipt(
        self,
        before: tuple[int, tuple[tuple[int, int, int, int, int, int], ...]],
        after: tuple[int, tuple[tuple[int, int, int, int, int, int], ...]],
    ) -> RealTerrainProvenanceReceipt:
        """Construct per-request provenance receipt from before/after counter snapshots."""
        trans_before, stats_before = before
        trans_after, stats_after = after
        used_flags: list[bool] = []
        total_hits = 0
        total_misses = 0
        total_ldec_zero = 0
        total_ldec_nodata = 0
        total_ldec_feathered = 0
        for b, a in zip(stats_before, stats_after, strict=True):
            used_flags.append((a[0] - b[0]) > 0)
            total_hits += a[1] - b[1]
            total_misses += a[2] - b[2]
            total_ldec_zero += a[3] - b[3]
            total_ldec_nodata += a[4] - b[4]
            total_ldec_feathered += a[5] - b[5]
        return self._build_receipt_from_counts(
            used_flags=tuple(used_flags),
            total_hits=total_hits,
            total_misses=total_misses,
            transitions_count=trans_after - trans_before,
            total_ldec_zero=total_ldec_zero,
            total_ldec_nodata=total_ldec_nodata,
            total_ldec_feathered=total_ldec_feathered,
        )


class MultiScaleHorizonApplicationService:
    """Single-lease application service running HorizonEngine over a multi-scale bundle."""

    def __init__(
        self,
        *,
        policy: MultiScaleSeamPolicy | None = None,
        adaptive_policy: AdaptiveRaySamplingPolicy | None = None,
        sampling_mode: SamplingMode = SamplingMode.BILINEAR,
        boundary_edge_policy: BoundaryEdgePolicy = BoundaryEdgePolicy.CLAMP_WITHIN_AREA,
        snapshot_mode: RealRasterSnapshotMode = RealRasterSnapshotMode.VERIFIED_READONLY_STORE,
        trusted_root: Path | None = None,
        temporary_parent: Path | None = None,
        verify_sha256_on_open: bool = True,
        tile_size: int = 256,
        max_cached_tiles: int = 32,
    ) -> None:
        """Configure seam policy, sampling rules, and snapshot mode for bundle execution."""
        self._policy = policy or MultiScaleSeamPolicy()
        self._adaptive_policy = adaptive_policy
        self._sampling_mode = sampling_mode
        self._boundary_edge_policy = boundary_edge_policy
        self._snapshot_mode = snapshot_mode
        self._trusted_root = trusted_root
        self._temporary_parent = temporary_parent
        self._verify_sha256_on_open = verify_sha256_on_open
        self._tile_size = tile_size
        self._max_cached_tiles = max_cached_tiles

    def calculate(
        self,
        request: HorizonRequest,
        layers: Sequence[MultiScaleLayerConfig],
        *,
        engine_factory: Callable[[MultiScaleTerrainRayProvider], HorizonEngine] = HorizonEngine,
    ) -> RealHorizonCalculation:
        """Validate request, open multi-scale bundle once, execute horizon, verify & cleanup."""
        return self.calculate_many((request,), layers, engine_factory=engine_factory)[0]

    def calculate_many(
        self,
        requests: Sequence[HorizonRequest],
        layers: Sequence[MultiScaleLayerConfig],
        *,
        engine_factory: Callable[[MultiScaleTerrainRayProvider], HorizonEngine] = HorizonEngine,
    ) -> tuple[RealHorizonCalculation, ...]:
        """Validate batch requests, hold ONE multi-scale bundle lease open, verify & cleanup."""
        if not requests:
            return ()
        from simulator.terrain_adapter.real_service import RealHorizonApplicationService

        for request in requests:
            RealHorizonApplicationService.validate_request(request)

        ms_provider = MultiScaleTerrainRayProvider(
            layers,
            policy=self._policy,
            adaptive_policy=self._adaptive_policy,
            sampling_mode=self._sampling_mode,
            boundary_edge_policy=self._boundary_edge_policy,
            snapshot_mode=self._snapshot_mode,
            trusted_root=self._trusted_root,
            temporary_parent=self._temporary_parent,
            verify_sha256_on_open=self._verify_sha256_on_open,
            tile_size=self._tile_size,
            max_cached_tiles=self._max_cached_tiles,
        )
        calc_error: BaseException | None = None
        cleanup_errors: list[BaseException] = []
        per_request_runs: list[
            tuple[
                HorizonProfileResult,
                tuple[int, tuple[tuple[int, int, int, int, int, int], ...]],
                tuple[int, tuple[tuple[int, int, int, int, int, int], ...]],
            ]
        ] = []
        receipts: list[RealTerrainProvenanceReceipt] = []
        try:
            ms_provider.open()
            engine = engine_factory(ms_provider)
            for request in requests:
                before = ms_provider._snapshot_counters()
                profile = engine.calculate(request)
                after = ms_provider._snapshot_counters()
                per_request_runs.append((profile, before, after))
            ms_provider.verify_all_unchanged_before_commit()
            receipts = [
                ms_provider.build_delta_provenance_receipt(before, after)
                for _, before, after in per_request_runs
            ]
        except BaseException as error:
            calc_error = error
        finally:
            try:
                ms_provider.close()
            except BaseException as err:
                cleanup_errors.append(err)

        if calc_error is not None:
            if cleanup_errors and isinstance(calc_error, Exception):
                raise ExceptionGroup(
                    "multi-scale horizon calculation and cleanup failed",
                    [calc_error, *cleanup_errors],
                ) from None
            raise calc_error
        if cleanup_errors:
            raise RealTerrainIntegrityError(f"Multi-scale cleanup failed: {cleanup_errors[0]}")
        if len(per_request_runs) != len(requests) or len(receipts) != len(requests):
            raise RealTerrainIntegrityError(
                "Multi-scale execution failed to yield profile/receipt."
            )
        return tuple(
            RealHorizonCalculation(profile=profile, provenance=receipt)
            for (profile, _, _), receipt in zip(per_request_runs, receipts, strict=True)
        )
