"""Multi-scale NASA lunar terrain registry, selector, companion layers, and conditional seams."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from simulator.contracts import LunarCoordinate
from simulator.data_validation import (
    BandRole,
    MultiscaleOverlapStatus,
    validate_multiscale_overlap,
)
from simulator.geodesy import (
    forward_polar_stereographic,
    normalize_longitude_east_deg,
    ray_point_on_sphere,
)
from simulator.horizon.engine import HorizonEngine, _expected_sample_distances
from simulator.horizon.models import (
    HorizonProfileResult,
    HorizonRequest,
    TerrainRaySample,
    TerrainRaySupport,
)
from simulator.terrain_adapter.real_provider import (
    BoundaryEdgePolicy,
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
        """Validate layer product governance and positive finite max_distance_m."""
        for candidate_spec in (
            self.spec,
            self.ldec_spec,
            self.effres_spec,
            self.uncertainty_spec,
        ):
            if candidate_spec is not None:
                validate_product_governance(
                    candidate_spec.product_identifier,
                    candidate_spec.origin_class,
                    candidate_spec.redistribution_tier,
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


@dataclass(frozen=True)
class MultiScaleSeamPolicy:
    """Explicit configuration for cross-tier cutoffs and conditional cosine seam blending."""

    tier1_max_distance_m: float = 5_000.0
    tier2_max_distance_m: float = 25_000.0
    tier3_max_distance_m: float = 120_000.0
    seam_blend_mode: SeamBlendMode = SeamBlendMode.UNBLENDED_EXPLICIT
    blend_annulus_width_m: float = 200.0
    max_blend_step_m: float = 5.0

    def __post_init__(self) -> None:
        """Validate monotonic positive tier cutoffs and finite seam blend dimensions."""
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

    def default_cutoff_for_tier(self, tier: TerrainTier) -> float:
        """Return the configured distance cutoff in metres for a terrain tier."""
        if tier is TerrainTier.TIER_1_NEAR_FIELD:
            return self.tier1_max_distance_m
        if tier is TerrainTier.TIER_2_MID_FIELD:
            return self.tier2_max_distance_m
        return self.tier3_max_distance_m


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
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def transitions(self) -> tuple[SeamTransitionRecord, ...]:
        return tuple(self._transitions)

    @property
    def policy(self) -> MultiScaleSeamPolicy:
        return self._policy

    def _open_single_session(
        self,
        spec: RealRasterSourceSpec,
        *,
        sampling_mode_override: SamplingMode | None = None,
        band_role: BandRole = BandRole.ELEVATION,
    ) -> tuple[VerifiedRealRasterSession, RealRasterTerrainProvider]:
        """Open one verified raster session and paired tile-cached provider cleanly."""
        effective_spec = replace(spec, band_role=band_role) if spec.band_role != band_role else spec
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
                band_role=band_role,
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
                rule = validate_product_governance(
                    cfg.spec.product_identifier,
                    cfg.spec.origin_class,
                    cfg.spec.redistribution_tier,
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
                            band_role=BandRole.LDEC,
                        )
                        layer_sessions.append(ldec_session)
                    effres_session = None
                    effres_provider = None
                    if cfg.effres_spec is not None:
                        effres_session, effres_provider = self._open_single_session(
                            cfg.effres_spec,
                            sampling_mode_override=SamplingMode.NEAREST,
                            band_role=BandRole.EFFRES,
                        )
                        layer_sessions.append(effres_session)
                    uncertainty_session = None
                    uncertainty_provider = None
                    if cfg.uncertainty_spec is not None:
                        uncertainty_session, uncertainty_provider = self._open_single_session(
                            cfg.uncertainty_spec,
                            sampling_mode_override=SamplingMode.NEAREST,
                            band_role=BandRole.UNCERTAINTY,
                        )
                        layer_sessions.append(uncertainty_session)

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
    ) -> tuple[float | None, float | None, float | None, str | None]:
        """Return `(elevation_m, eff_res_m, uncertainty_m, rejection_reason)` for one layer."""
        if not rt.allows_latitude(lat_deg):
            return None, None, None, "outside_product_latitude_envelope"

        outcome = rt.provider.sample_projected(x_m, y_m)
        if not outcome.valid or outcome.elevation_m is None:
            return None, None, None, outcome.reason or "missing"

        if rt.ldec_provider is not None:
            ldec_out = rt.ldec_provider.sample_projected(x_m, y_m)
            if not ldec_out.valid or ldec_out.elevation_m is None:
                rt.ldec_nodata_hits += 1
                if rt.config.ldec_policy is LdecSupportPolicy.REJECT_ZERO_SUPPORT:
                    return None, None, None, "ldec_nodata"
            else:
                ldec_val = ldec_out.elevation_m
                if ldec_val <= 0.0:
                    rt.ldec_zero_hits += 1
                    if rt.config.ldec_policy is LdecSupportPolicy.REJECT_ZERO_SUPPORT:
                        return None, None, None, "ldec_zero_support"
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

        return outcome.elevation_m, eff_res, uncertainty_m, None

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
    ) -> TerrainRaySupport:
        """Sample elevations across tiers with deterministic fallback & conditional cosine seams."""
        if not self._opened or self._closed:
            raise RealTerrainIntegrityError("MultiScaleTerrainRayProvider is not open.")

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
            fallback_reason: str | None = None
            blended = False
            blend_w: float | None = None

            for rt_idx, rt in enumerate(self._runtimes):
                within_cutoff = dist_m <= rt.effective_max_distance_m + 1e-9
                if not within_cutoff:
                    fallback_reason = "tier_cutoff"
                    continue
                x_m, y_m = forward_polar_stereographic(lat_deg, lon_deg, rt.session.crs_params)
                elev, eff_res, unc_m, rej = self._sample_runtime(rt, x_m, y_m, lat_deg)
                if elev is None:
                    fallback_reason = rej or "missing"
                    continue

                chosen_rt = rt
                chosen_elev = elev
                chosen_native_res = rt.provider.native_resolution_m
                chosen_eff_res = eff_res
                chosen_unc = unc_m
                chosen_source_id = rt.provider.source_id

                # Conditional cosine blend ONLY in annulus when pair overlap passed validation.
                if (
                    self._policy.seam_blend_mode is SeamBlendMode.CONDITIONAL_COSINE_ANNULUS
                    and dist_m > rt.effective_max_distance_m - self._policy.blend_annulus_width_m
                ):
                    for coarse_rt in self._runtimes[rt_idx + 1 :]:
                        if coarse_rt.config.tier <= rt.config.tier:
                            continue
                        if dist_m > coarse_rt.effective_max_distance_m + 1e-9:
                            continue
                        pair = (rt.provider.source_id, coarse_rt.provider.source_id)
                        if pair not in self._verified_blend_pairs:
                            continue
                        cx_m, cy_m = forward_polar_stereographic(
                            lat_deg, lon_deg, coarse_rt.session.crs_params
                        )
                        c_elev, c_eff_res, c_unc_m, _ = self._sample_runtime(
                            coarse_rt, cx_m, cy_m, lat_deg
                        )
                        if c_elev is not None:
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
                            if eff_res is not None and c_eff_res is not None:
                                chosen_eff_res = max(eff_res, c_eff_res)
                            else:
                                chosen_eff_res = eff_res if eff_res is not None else c_eff_res
                            if unc_m is not None and c_unc_m is not None:
                                chosen_unc = math.hypot(w * unc_m, (1.0 - w) * c_unc_m)
                            else:
                                chosen_unc = unc_m if unc_m is not None else c_unc_m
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
                self._transitions.append(
                    SeamTransitionRecord(
                        azimuth_deg=azimuth_deg,
                        distance_m=dist_m,
                        from_source_id=prev_source_id,
                        to_source_id=chosen_source_id,
                        reason=fallback_reason or ("annular_blend" if blended else "tier_switch"),
                        blended=blended,
                        blend_weight_fine=blend_w,
                    )
                )
            elif blended:
                self._transitions.append(
                    SeamTransitionRecord(
                        azimuth_deg=azimuth_deg,
                        distance_m=dist_m,
                        from_source_id=chosen_rt.provider.source_id,
                        to_source_id=chosen_source_id,
                        reason="annular_blend",
                        blended=True,
                        blend_weight_fine=blend_w,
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
            )
            source_spans[idx] = chosen_source_id

        return build_ray_support(
            distances=distances,
            samples_by_index=samples_by_idx,
            missing_indices=missing_indices,
            source_span_ids=source_spans,
            maximum_distance_m=maximum_distance_m,
            ordered_source_ids=used_source_ids,
        )

    def build_provenance_receipt(self) -> RealTerrainProvenanceReceipt:
        """Construct path-free multi-source bundle provenance after verified computation."""
        ordered: list[OrderedSourceProvenance] = []
        total_hits = 0
        total_misses = 0
        total_opens = 0
        total_hashes = 0
        total_ldec_zero = 0
        total_ldec_nodata = 0
        total_ldec_feathered = 0
        for rt in self._runtimes:
            total_hits += rt.provider.tile_cache_hits
            total_misses += rt.provider.tile_cache_misses
            total_opens += rt.session.open_count
            total_hashes += rt.session.sha256_check_count
            total_ldec_zero += rt.ldec_zero_hits
            total_ldec_nodata += rt.ldec_nodata_hits
            total_ldec_feathered += rt.ldec_feathered_hits
            min_lat, max_lat = rt.resolved_latitude_bounds()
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
                    used_in_profile=rt.used_samples > 0,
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
            multiscale_transitions=len(self._transitions),
            ldec_zero_support_samples=total_ldec_zero,
            ldec_nodata_samples=total_ldec_nodata,
            ldec_feathered_samples=total_ldec_feathered,
            observer_body_fixed_frame="MOON_ME",
        )


class MultiScaleHorizonApplicationService:
    """Single-lease application service running HorizonEngine over a multi-scale bundle."""

    def __init__(
        self,
        *,
        policy: MultiScaleSeamPolicy | None = None,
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
        profiles: list[HorizonProfileResult] = []
        receipt: RealTerrainProvenanceReceipt | None = None
        try:
            ms_provider.open()
            engine = engine_factory(ms_provider)
            for request in requests:
                profiles.append(engine.calculate(request))
            ms_provider.verify_all_unchanged_before_commit()
            receipt = ms_provider.build_provenance_receipt()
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
        if len(profiles) != len(requests) or receipt is None:
            raise RealTerrainIntegrityError(
                "Multi-scale execution failed to yield profile/receipt."
            )
        return tuple(
            RealHorizonCalculation(profile=profile, provenance=receipt) for profile in profiles
        )
