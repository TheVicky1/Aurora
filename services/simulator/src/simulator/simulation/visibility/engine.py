"""Direct Sun visibility evaluation engine combining G4 solar vectors with G5 horizons."""

from __future__ import annotations

from simulator.geometry.contracts import SunTerrainVectorResult
from simulator.simulation.contracts import (
    ShadowComputationMethod,
    SimulationProvenance,
    SunVisibilityStatus,
    TerrainHorizonProfile,
    TerrainVisibilityResult,
)

_HORIZON_NUMERICAL_TOLERANCE_DEG = 1e-6


class SunVisibilityEvaluator:
    """Evaluates whether the Sun is directly visible or obstructed by terrain."""

    def evaluate_visibility(
        self,
        horizon_profile: TerrainHorizonProfile,
        sun_vector: SunTerrainVectorResult,
        tolerance_deg: float = _HORIZON_NUMERICAL_TOLERANCE_DEG,
    ) -> TerrainVisibilityResult:
        """Determine direct solar visibility at an observer point given a solar vector."""
        solar_elev = sun_vector.solar_elevation_deg
        solar_az = sun_vector.solar_azimuth_deg
        az_defined = sun_vector.azimuth_defined and solar_az is not None

        # 1. Below geometric reference-body horizon
        if solar_elev <= 0.0:
            margin = solar_elev  # Negative margin
            provenance = SimulationProvenance(
                terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
                terrain_crs=horizon_profile.provenance.terrain_crs,
                coordinate_frame=sun_vector.reference_frame,
                kernel_manifest_id=sun_vector.kernel_manifest_id,
                calculation_epoch_utc=sun_vector.epoch_utc,
                calculation_method="GEOMETRIC_HORIZON_CHECK",
                horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            )
            return TerrainVisibilityResult(
                observer_lat_deg=horizon_profile.observer_lat_deg,
                observer_lon_deg=horizon_profile.observer_lon_deg,
                epoch_utc=sun_vector.epoch_utc,
                solar_elevation_deg=solar_elev,
                solar_azimuth_deg=solar_az,
                azimuth_defined=az_defined,
                horizon_elevation_deg=None,
                elevation_margin_deg=margin,
                status=SunVisibilityStatus.BELOW_GEOMETRIC_HORIZON,
                is_visible=False,
                sun_direction_moon_me=sun_vector.sun_direction_moon_me,
                method=ShadowComputationMethod.HORIZON_PROFILE,
                provenance=provenance,
            )

        # 2. Zenith singularity (elevation close to +90)
        if not az_defined:
            margin = solar_elev - (-90.0)
            provenance = SimulationProvenance(
                terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
                terrain_crs=horizon_profile.provenance.terrain_crs,
                coordinate_frame=sun_vector.reference_frame,
                kernel_manifest_id=sun_vector.kernel_manifest_id,
                calculation_epoch_utc=sun_vector.epoch_utc,
                calculation_method="ZENITH_UNOBSTRUCTED",
                horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            )
            return TerrainVisibilityResult(
                observer_lat_deg=horizon_profile.observer_lat_deg,
                observer_lon_deg=horizon_profile.observer_lon_deg,
                epoch_utc=sun_vector.epoch_utc,
                solar_elevation_deg=solar_elev,
                solar_azimuth_deg=solar_az,
                azimuth_defined=False,
                horizon_elevation_deg=-90.0,
                elevation_margin_deg=margin,
                status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
                is_visible=True,
                sun_direction_moon_me=sun_vector.sun_direction_moon_me,
                method=ShadowComputationMethod.HORIZON_PROFILE,
                provenance=provenance,
            )

        # 3. Intersect with terrain horizon profile
        horizon_elev = horizon_profile.get_horizon_elevation(solar_az)
        margin = solar_elev - horizon_elev

        # Extract propagated angular uncertainty from nearest horizon sample
        closest_sample = min(
            horizon_profile.samples,
            key=lambda s: abs((s.azimuth_deg - solar_az + 180.0) % 360.0 - 180.0),
        )
        margin_unc = closest_sample.angle_uncertainty_deg
        from simulator.simulation.contracts import UncertaintyEvaluationState

        unc_state = (
            UncertaintyEvaluationState.MEASURED_PROPAGATION
            if margin_unc is not None
            else UncertaintyEvaluationState.PARAMETRIC_TOLERANCE
        )

        # Check completeness of profile
        if not horizon_profile.is_complete and horizon_elev <= -89.9:
            status = SunVisibilityStatus.INVALID_OR_UNKNOWN
            is_vis = False
        elif solar_elev > (horizon_elev + tolerance_deg):
            status = SunVisibilityStatus.DIRECTLY_ILLUMINATED
            is_vis = True
        else:
            status = SunVisibilityStatus.TERRAIN_SHADOWED
            is_vis = False

        provenance = SimulationProvenance(
            terrain_dataset_id=horizon_profile.provenance.terrain_dataset_id,
            terrain_crs=horizon_profile.provenance.terrain_crs,
            coordinate_frame=sun_vector.reference_frame,
            kernel_manifest_id=sun_vector.kernel_manifest_id,
            calculation_epoch_utc=sun_vector.epoch_utc,
            calculation_method="TERRAIN_HORIZON_INTERSECTION",
            horizontal_resolution_m=horizon_profile.provenance.horizontal_resolution_m,
            uncertainty_model=(
                "PARAMETRIC_TOLERANCE" if margin_unc is None else "MEASURED_ANGULAR_PROPAGATION"
            ),
            uncertainty_state=unc_state,
        )

        return TerrainVisibilityResult(
            observer_lat_deg=horizon_profile.observer_lat_deg,
            observer_lon_deg=horizon_profile.observer_lon_deg,
            epoch_utc=sun_vector.epoch_utc,
            solar_elevation_deg=solar_elev,
            solar_azimuth_deg=solar_az,
            azimuth_defined=True,
            horizon_elevation_deg=horizon_elev,
            elevation_margin_deg=margin,
            elevation_margin_uncertainty_deg=margin_unc,
            uncertainty_state=unc_state,
            status=status,
            is_visible=is_vis,
            sun_direction_moon_me=sun_vector.sun_direction_moon_me,
            method=ShadowComputationMethod.HORIZON_PROFILE,
            provenance=provenance,
        )
