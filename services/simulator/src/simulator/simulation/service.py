"""Unified scientific simulation facade integrating terrain, solar geometry, and shadow models."""

from __future__ import annotations

import numpy as np

from simulator.geometry.contracts import EarthGeometryResult, SunTerrainVectorResult
from simulator.geometry.service import LunarGeometryService
from simulator.simulation.contracts import (
    G6HandoffBundle,
    PsrAnalysisResult,
    RaycastBoundaryPolicy,
    RaycastNoDataPolicy,
    ShadowComputationMethod,
    SimulationConfigurationError,
    SimulationProvenance,
    SpatialShadowMapResult,
    TemporalEarthVisibilityResult,
    TemporalIlluminationResult,
    TerrainEarthVisibilityResult,
    TerrainHorizonProfile,
    TerrainVisibilityResult,
)
from simulator.simulation.horizon.cache import HorizonProfileCache
from simulator.simulation.horizon.engine import HorizonProfileCalculator
from simulator.simulation.psr.analyzer import PsrCandidateAnalyzer
from simulator.simulation.shadow.engine import SpatialShadowEngine
from simulator.simulation.temporal.earth import TemporalEarthVisibilityEngine
from simulator.simulation.temporal.engine import TemporalIlluminationEngine
from simulator.simulation.visibility.earth import EarthVisibilityEvaluator
from simulator.simulation.visibility.engine import SunVisibilityEvaluator
from simulator.terrain_adapter.provider_protocol import TerrainProvider


class ScientificSimulationService:
    """Consolidated G5 scientific simulation service."""

    def __init__(
        self,
        terrain_provider: TerrainProvider | None = None,
        geometry_service: LunarGeometryService | None = None,
        cache_capacity: int = 256,
    ) -> None:
        self._provider = terrain_provider
        self._geom_service = geometry_service or LunarGeometryService()
        self._cache = HorizonProfileCache(maxsize=cache_capacity)
        self._horizon_calc = (
            HorizonProfileCalculator(terrain_provider) if terrain_provider is not None else None
        )
        self._vis_evaluator = SunVisibilityEvaluator()
        self._earth_evaluator = EarthVisibilityEvaluator()
        self._shadow_engine = SpatialShadowEngine()
        self._temporal_engine = TemporalIlluminationEngine(
            geometry_service=self._geom_service,
            visibility_evaluator=self._vis_evaluator,
        )
        self._earth_temporal_engine = TemporalEarthVisibilityEngine(
            geometry_service=self._geom_service,
            visibility_evaluator=self._earth_evaluator,
        )
        self._psr_analyzer = PsrCandidateAnalyzer()

    @property
    def terrain_provider(self) -> TerrainProvider | None:
        return self._provider

    @property
    def geometry_service(self) -> LunarGeometryService:
        return self._geom_service

    def get_terrain_horizon(
        self,
        latitude_deg: float,
        longitude_deg: float,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
        use_cache: bool = True,
    ) -> TerrainHorizonProfile:
        """Retrieve or compute a 360-degree terrain horizon profile for an observer."""
        if use_cache:
            dataset_id = (
                getattr(self._provider, "source_id", "DEFAULT")
                if self._provider is not None
                else "DEFAULT"
            )
            crs = (
                getattr(self._provider, "native_crs", "IAU_2015:30100")
                if self._provider is not None
                else "IAU_2015:30100"
            )
            cached = self._cache.get(
                lat_deg=latitude_deg,
                lon_deg=longitude_deg,
                height_m=observer_height_m,
                max_dist_m=maximum_distance_m,
                az_step_deg=azimuth_step_deg,
                dataset_id=dataset_id,
                crs=crs,
            )
            if cached is not None:
                return cached

        if self._horizon_calc is None:
            raise SimulationConfigurationError(
                "A TerrainProvider must be configured to calculate terrain horizon profiles."
            )

        profile = self._horizon_calc.calculate_profile(
            observer_lat_deg=latitude_deg,
            observer_lon_deg=longitude_deg,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
        )

        if use_cache:
            self._cache.put(profile)

        return profile

    def evaluate_sun_visibility(
        self,
        latitude_deg: float,
        longitude_deg: float,
        epoch_utc: str,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
        horizon_profile: TerrainHorizonProfile | None = None,
    ) -> TerrainVisibilityResult:
        """Determine whether direct sunlight is visible at a surface location and epoch."""
        profile = horizon_profile or self.get_terrain_horizon(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
        )

        sun_vec: SunTerrainVectorResult = self._geom_service.get_sun_vector_for_terrain(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            utc_time=epoch_utc,
            elevation_datum_m=profile.observer_elevation_m,
        )

        return self._vis_evaluator.evaluate_visibility(profile, sun_vec)

    def evaluate_earth_visibility(
        self,
        latitude_deg: float,
        longitude_deg: float,
        epoch_utc: str,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
        horizon_profile: TerrainHorizonProfile | None = None,
    ) -> TerrainEarthVisibilityResult:
        """Determine whether direct line-of-sight to Earth is open or occulted at an epoch."""
        profile = horizon_profile or self.get_terrain_horizon(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
        )

        earth_geom: EarthGeometryResult = self._geom_service.get_earth_geometry(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            utc_time=epoch_utc,
            elevation_datum_m=profile.observer_elevation_m,
        )

        return self._earth_evaluator.evaluate_visibility(profile, earth_geom)

    def compute_spatial_shadow_map(
        self,
        elevation_grid: np.ndarray,
        bounds_m: tuple[float, float, float, float],
        resolution_m: float,
        center_lat_deg: float,
        center_lon_deg: float,
        epoch_utc: str,
        method: ShadowComputationMethod = ShadowComputationMethod.TERRAIN_RAYCAST,
        required_eval_distance_m: float | None = None,
        boundary_policy: RaycastBoundaryPolicy = RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN,
        nodata_policy: RaycastNoDataPolicy = RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
    ) -> SpatialShadowMapResult:
        """Compute spatial shadow/illumination mask for a regional DEM grid."""
        center_elev = float(np.nanmedian(elevation_grid)) if elevation_grid.size > 0 else 0.0
        sun_vec: SunTerrainVectorResult = self._geom_service.get_sun_vector_for_terrain(
            latitude_deg=center_lat_deg,
            longitude_deg=center_lon_deg,
            utc_time=epoch_utc,
            elevation_datum_m=center_elev,
        )

        dataset_id = (
            getattr(self._provider, "source_id", "G3_DEM") if self._provider is not None else "DEM"
        )
        crs = (
            getattr(self._provider, "native_crs", "IAU_2015:30100")
            if self._provider is not None
            else "IAU_2015:30100"
        )
        return self._shadow_engine.compute_shadow_map(
            elevation_grid=elevation_grid,
            bounds_m=bounds_m,
            resolution_m=resolution_m,
            sun_vector=sun_vec,
            method=method,
            dataset_id=dataset_id,
            crs=crs,
            required_eval_distance_m=required_eval_distance_m,
            boundary_policy=boundary_policy,
            nodata_policy=nodata_policy,
        )

    def simulate_temporal_illumination(
        self,
        latitude_deg: float,
        longitude_deg: float,
        start_utc: str,
        end_utc: str,
        step_seconds: float = 3600.0,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
        horizon_profile: TerrainHorizonProfile | None = None,
    ) -> TemporalIlluminationResult:
        """Simulate time-series illumination and interval statistics over a temporal window."""
        profile = horizon_profile or self.get_terrain_horizon(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
        )

        return self._temporal_engine.simulate(
            horizon_profile=profile,
            start_utc=start_utc,
            end_utc=end_utc,
            step_seconds=step_seconds,
        )

    def simulate_temporal_earth_visibility(
        self,
        latitude_deg: float,
        longitude_deg: float,
        start_utc: str,
        end_utc: str,
        step_seconds: float = 3600.0,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
        horizon_profile: TerrainHorizonProfile | None = None,
    ) -> TemporalEarthVisibilityResult:
        """Simulate time-series Direct-to-Earth visibility and comm window statistics."""
        profile = horizon_profile or self.get_terrain_horizon(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
        )

        return self._earth_temporal_engine.simulate(
            horizon_profile=profile,
            start_utc=start_utc,
            end_utc=end_utc,
            step_seconds=step_seconds,
        )

    def analyze_psr_candidates(
        self,
        latitude_deg: float,
        longitude_deg: float,
        start_utc: str,
        end_utc: str,
        step_seconds: float = 3600.0,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
        horizon_profile: TerrainHorizonProfile | None = None,
    ) -> PsrAnalysisResult:
        """Perform evidence-based Permanently Shadowed Region analysis."""
        temporal_res = self.simulate_temporal_illumination(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            start_utc=start_utc,
            end_utc=end_utc,
            step_seconds=step_seconds,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
            horizon_profile=horizon_profile,
        )

        return self._psr_analyzer.analyze(temporal_res)

    def build_g6_handoff(
        self,
        latitude_deg: float,
        longitude_deg: float,
        epoch_utc: str | None = None,
        start_utc: str | None = None,
        end_utc: str | None = None,
        step_seconds: float = 3600.0,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
    ) -> G6HandoffBundle:
        """Consolidate G5 scientific simulations into a stable handoff bundle for Gate G6."""
        profile = self.get_terrain_horizon(
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
        )

        vis_at_epoch: TerrainVisibilityResult | None = None
        earth_vis_at_epoch: TerrainEarthVisibilityResult | None = None
        if epoch_utc is not None:
            vis_at_epoch = self.evaluate_sun_visibility(
                latitude_deg=latitude_deg,
                longitude_deg=longitude_deg,
                epoch_utc=epoch_utc,
                horizon_profile=profile,
            )
            earth_vis_at_epoch = self.evaluate_earth_visibility(
                latitude_deg=latitude_deg,
                longitude_deg=longitude_deg,
                epoch_utc=epoch_utc,
                horizon_profile=profile,
            )

        temporal_res: TemporalIlluminationResult | None = None
        earth_temporal_res: TemporalEarthVisibilityResult | None = None
        psr_res: PsrAnalysisResult | None = None
        if start_utc is not None and end_utc is not None:
            temporal_res = self.simulate_temporal_illumination(
                latitude_deg=latitude_deg,
                longitude_deg=longitude_deg,
                start_utc=start_utc,
                end_utc=end_utc,
                step_seconds=step_seconds,
                horizon_profile=profile,
            )
            earth_temporal_res = self.simulate_temporal_earth_visibility(
                latitude_deg=latitude_deg,
                longitude_deg=longitude_deg,
                start_utc=start_utc,
                end_utc=end_utc,
                step_seconds=step_seconds,
                horizon_profile=profile,
            )
            psr_res = self._psr_analyzer.analyze(temporal_res)

        dataset_id = (
            getattr(self._provider, "source_id", "G3_DEM") if self._provider is not None else "DEM"
        )
        provenance = SimulationProvenance(
            terrain_dataset_id=dataset_id,
            terrain_crs="IAU_2015:30100",
            coordinate_frame="MOON_ME",
            kernel_manifest_id=getattr(self._geom_service, "active_manifest_id", "DE421"),
            calculation_epoch_utc=epoch_utc or start_utc,
            calculation_method="CONSOLIDATED_G6_HANDOFF",
            horizontal_resolution_m=getattr(self._provider, "native_resolution_m", 20.0),
        )

        return G6HandoffBundle(
            observer_lat_deg=latitude_deg,
            observer_lon_deg=longitude_deg,
            epoch_utc=epoch_utc,
            visibility_at_epoch=vis_at_epoch,
            earth_visibility_at_epoch=earth_vis_at_epoch,
            temporal_analysis=temporal_res,
            earth_temporal_analysis=earth_temporal_res,
            psr_analysis=psr_res,
            terrain_horizon=profile,
            provenance=provenance,
        )
