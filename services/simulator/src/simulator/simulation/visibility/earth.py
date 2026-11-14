"""Direct-to-Earth (DTE) line-of-sight visibility engine combining G4 geometry with G5 horizons."""

from __future__ import annotations

from simulator.geometry.contracts import EarthGeometryResult
from simulator.simulation.contracts import (
    EarthVisibilityStatus,
    ShadowComputationMethod,
    SimulationProvenance,
    TerrainEarthVisibilityResult,
    TerrainHorizonProfile,
    UncertaintyEvaluationState,
)

_HORIZON_NUMERICAL_TOLERANCE_DEG = 1e-6


class EarthVisibilityEvaluator:
    """Evaluates whether the Earth is directly visible (DTE LOS open) or occulted by terrain."""

    def evaluate_visibility(
        self,
        horizon_profile: TerrainHorizonProfile,
        earth_geom: EarthGeometryResult,
        tolerance_deg: float = _HORIZON_NUMERICAL_TOLERANCE_DEG,
    ) -> TerrainEarthVisibilityResult:
        """Determine Direct-to-Earth visibility at an observer given Earth topocentric geometry."""
        earth_elev = earth_geom.earth_elevation_deg
        earth_az = earth_geom.earth_azimuth_deg
        az_defined = earth_geom.azimuth_defined and earth_az is not None
        epoch_utc = earth_geom.epoch_utc
        ref_frame = earth_geom.reference_frame
        manifest_id = earth_geom.provenance.manifest_id

        # 1. Below geometric reference-body horizon
        if earth_elev <= 0.0:
            margin = earth_elev  # Negative margin
            provenance = SimulationProvenance(
                terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
                terrain_crs=horizon_profile.provenance.terrain_crs,
                coordinate_frame=ref_frame,
                kernel_manifest_id=manifest_id,
                calculation_epoch_utc=epoch_utc,
                calculation_method="GEOMETRIC_HORIZON_CHECK",
                horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            )
            return TerrainEarthVisibilityResult(
                observer_lat_deg=horizon_profile.observer_lat_deg,
                observer_lon_deg=horizon_profile.observer_lon_deg,
                epoch_utc=epoch_utc,
                earth_elevation_deg=earth_elev,
                earth_azimuth_deg=earth_az,
                azimuth_defined=az_defined,
                horizon_elevation_deg=None,
                elevation_margin_deg=margin,
                status=EarthVisibilityStatus.BELOW_GEOMETRIC_HORIZON,
                is_visible=False,
                earth_direction_moon_me=earth_geom.earth_direction_moon_me,
                subearth_latitude_deg=earth_geom.subearth_latitude_deg,
                subearth_longitude_deg=earth_geom.subearth_longitude_deg,
                earth_distance_km=earth_geom.earth_distance_km,
                method=ShadowComputationMethod.HORIZON_PROFILE,
                provenance=provenance,
            )

        # 2. Zenith singularity (elevation close to +90)
        if not az_defined:
            margin = earth_elev - (-90.0)
            provenance = SimulationProvenance(
                terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
                terrain_crs=horizon_profile.provenance.terrain_crs,
                coordinate_frame=ref_frame,
                kernel_manifest_id=manifest_id,
                calculation_epoch_utc=epoch_utc,
                calculation_method="ZENITH_UNOBSTRUCTED",
                horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            )
            return TerrainEarthVisibilityResult(
                observer_lat_deg=horizon_profile.observer_lat_deg,
                observer_lon_deg=horizon_profile.observer_lon_deg,
                epoch_utc=epoch_utc,
                earth_elevation_deg=earth_elev,
                earth_azimuth_deg=earth_az,
                azimuth_defined=False,
                horizon_elevation_deg=-90.0,
                elevation_margin_deg=margin,
                status=EarthVisibilityStatus.DIRECT_LOS_OPEN,
                is_visible=True,
                earth_direction_moon_me=earth_geom.earth_direction_moon_me,
                subearth_latitude_deg=earth_geom.subearth_latitude_deg,
                subearth_longitude_deg=earth_geom.subearth_longitude_deg,
                earth_distance_km=earth_geom.earth_distance_km,
                method=ShadowComputationMethod.HORIZON_PROFILE,
                provenance=provenance,
            )

        # 3. Intersect with terrain horizon profile
        horizon_elev = horizon_profile.get_horizon_elevation(earth_az)
        margin = None if horizon_elev is None else earth_elev - horizon_elev

        # Extract propagated angular uncertainty from nearest horizon sample
        closest_sample = min(
            horizon_profile.samples,
            key=lambda s: abs((s.azimuth_deg - earth_az + 180.0) % 360.0 - 180.0),
        )
        margin_unc = closest_sample.angle_uncertainty_deg

        unc_state = (
            UncertaintyEvaluationState.MEASURED_PROPAGATION
            if margin_unc is not None
            else UncertaintyEvaluationState.PARAMETRIC_TOLERANCE
        )

        # Check completeness of profile and determine line of sight
        if horizon_elev is None:
            status = EarthVisibilityStatus.INVALID_OR_UNKNOWN
            is_vis = False
            obstacle_dist = None
        elif earth_elev > (horizon_elev + tolerance_deg):
            status = EarthVisibilityStatus.DIRECT_LOS_OPEN
            is_vis = True
            obstacle_dist = None
        else:
            status = EarthVisibilityStatus.TERRAIN_OCCULTED
            is_vis = False
            obstacle_dist = closest_sample.distance_m

        provenance = SimulationProvenance(
            terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
            terrain_crs=horizon_profile.provenance.terrain_crs,
            coordinate_frame=ref_frame,
            kernel_manifest_id=manifest_id,
            calculation_epoch_utc=epoch_utc,
            calculation_method="TERRAIN_HORIZON_INTERSECTION",
            horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            uncertainty_model=(
                "PARAMETRIC_TOLERANCE" if margin_unc is None else "MEASURED_ANGULAR_PROPAGATION"
            ),
            uncertainty_state=unc_state,
        )

        return TerrainEarthVisibilityResult(
            observer_lat_deg=horizon_profile.observer_lat_deg,
            observer_lon_deg=horizon_profile.observer_lon_deg,
            epoch_utc=epoch_utc,
            earth_elevation_deg=earth_elev,
            earth_azimuth_deg=earth_az,
            azimuth_defined=True,
            horizon_elevation_deg=horizon_elev,
            elevation_margin_deg=margin,
            elevation_margin_uncertainty_deg=margin_unc,
            uncertainty_state=unc_state,
            status=status,
            is_visible=is_vis,
            distance_to_occulting_obstacle_m=obstacle_dist,
            earth_direction_moon_me=earth_geom.earth_direction_moon_me,
            subearth_latitude_deg=earth_geom.subearth_latitude_deg,
            subearth_longitude_deg=earth_geom.subearth_longitude_deg,
            earth_distance_km=earth_geom.earth_distance_km,
            method=ShadowComputationMethod.HORIZON_PROFILE,
            provenance=provenance,
        )
