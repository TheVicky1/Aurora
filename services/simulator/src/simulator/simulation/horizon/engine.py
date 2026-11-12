"""High-performance spherical terrain horizon profile calculation engine.

Computes physical apparent terrain obstruction angles across 360-degree azimuths
using spherical lunar geometry, curvature correction, and configurable sampling.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from simulator.contracts import LunarCoordinate
from simulator.simulation.contracts import (
    HorizonSample,
    SimulationConfigurationError,
    SimulationProvenance,
    SimulationTerrainError,
    TerrainHorizonProfile,
)
from simulator.terrain_adapter.provider_protocol import TerrainProvider

LUNAR_REFERENCE_RADIUS_M = 1_737_400.0


def calculate_apparent_elevation_deg(
    observer_elevation_m: float,
    observer_height_m: float,
    distances_m: np.ndarray,
    terrain_elevations_m: np.ndarray,
    reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> np.ndarray:
    """Vectorized calculation of spherical apparent elevation angles in degrees.

    Uses exact spherical radial geometry:
        r_obs = R + h_obs + h_instrument
        psi = d / R
        r_terrain = R + h_terrain
        theta = atan2(r_terrain * cos(psi) - r_obs, r_terrain * sin(psi))
    """
    r_obs = reference_radius_m + observer_elevation_m + observer_height_m
    psi = distances_m / reference_radius_m
    r_terrain = reference_radius_m + terrain_elevations_m

    num = r_terrain * np.cos(psi) - r_obs
    den = r_terrain * np.sin(psi)

    # Avoid divide by zero at distance 0
    with np.errstate(divide="ignore", invalid="ignore"):
        angles_rad = np.arctan2(num, den)

    return np.degrees(angles_rad)


class HorizonProfileCalculator:
    """Calculates comprehensive 360-degree terrain horizon profiles."""

    def __init__(
        self,
        terrain_provider: TerrainProvider,
        reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
    ) -> None:
        self._provider = terrain_provider
        self._radius_m = reference_radius_m

    @property
    def provider(self) -> TerrainProvider:
        return self._provider

    def calculate_profile(
        self,
        observer_lat_deg: float,
        observer_lon_deg: float,
        observer_height_m: float = 0.0,
        maximum_distance_m: float = 20_000.0,
        azimuth_step_deg: float = 1.0,
        ray_step_m: float | None = None,
    ) -> TerrainHorizonProfile:
        """Calculate complete 360-degree horizon profile for an observer location."""
        if not (-90.0 <= observer_lat_deg <= 90.0):
            raise SimulationConfigurationError(
                f"Invalid observer latitude {observer_lat_deg}; must be within [-90, 90]."
            )
        if not (0.0 < azimuth_step_deg <= 90.0):
            raise SimulationConfigurationError(
                f"Invalid azimuth step {azimuth_step_deg}; must be in (0, 90]."
            )
        if maximum_distance_m <= 0:
            raise SimulationConfigurationError("maximum_distance_m must be strictly positive.")

        # Determine ray sampling interval
        native_res = getattr(self._provider, "native_resolution_m", 20.0)
        step_m = ray_step_m if ray_step_m is not None else max(5.0, native_res)

        # Sample observer ground elevation
        obs_sample = self._provider.sample_lat_lon(observer_lat_deg, observer_lon_deg)
        obs_elev_m = getattr(obs_sample, "elevation_m", 0.0)

        # Azimuth grid [0, 360)
        num_azimuths = round(360.0 / azimuth_step_deg)
        azimuths = [i * azimuth_step_deg for i in range(num_azimuths)]

        obs_coord = LunarCoordinate(
            latitude_deg=observer_lat_deg,
            longitude_deg=observer_lon_deg,
            elevation_datum_m=obs_elev_m,
        )

        samples: list[HorizonSample] = []
        is_complete = True

        for az in azimuths:
            try:
                ray_support = self._provider.samples_for_ray(
                    observer=obs_coord,
                    azimuth_deg=az,
                    maximum_distance_m=maximum_distance_m,
                    sampling_interval_m=step_m,
                )
            except Exception as exc:
                raise SimulationTerrainError(
                    f"Terrain provider failed generating ray at azimuth {az:.1f}°: {exc}"
                ) from exc

            ray_samples = ray_support.samples
            if not ray_samples:
                # No terrain samples returned in this direction
                samples.append(
                    HorizonSample(
                        azimuth_deg=az,
                        horizon_elevation_deg=-90.0,
                        distance_m=0.0,
                        elevation_m=obs_elev_m,
                        is_valid=False,
                    )
                )
                is_complete = False
                continue

            # Extract distances and elevations
            dists: list[float] = []
            elevs: list[float] = []
            uncs: list[float | None] = []
            for s in ray_samples:
                if s.valid and s.coordinate is not None:
                    dists.append(s.distance_m)
                    coord_elev = getattr(
                        s.coordinate,
                        "elevation_datum_m",
                        getattr(s.coordinate, "elevation_m", 0.0),
                    )
                    elevs.append(0.0 if coord_elev is None else float(coord_elev))
                    uncs.append(getattr(s, "elevation_uncertainty_m", None))
                else:
                    is_complete = False

            if not dists:
                samples.append(
                    HorizonSample(
                        azimuth_deg=az,
                        horizon_elevation_deg=-90.0,
                        distance_m=0.0,
                        elevation_m=obs_elev_m,
                        is_valid=False,
                    )
                )
                is_complete = False
                continue

            arr_dists = np.array(dists, dtype=np.float64)
            arr_elevs = np.array(elevs, dtype=np.float64)

            # Filter out zero distance
            valid_mask = arr_dists > 1e-3
            if not np.any(valid_mask):
                samples.append(
                    HorizonSample(
                        azimuth_deg=az,
                        horizon_elevation_deg=-90.0,
                        distance_m=0.0,
                        elevation_m=obs_elev_m,
                        is_valid=True,
                    )
                )
                continue

            arr_dists = arr_dists[valid_mask]
            arr_elevs = arr_elevs[valid_mask]

            angles = calculate_apparent_elevation_deg(
                observer_elevation_m=obs_elev_m,
                observer_height_m=observer_height_m,
                distances_m=arr_dists,
                terrain_elevations_m=arr_elevs,
                reference_radius_m=self._radius_m,
            )

            # Find maximum obstruction
            max_idx = int(np.argmax(angles))
            max_angle = float(angles[max_idx])
            ctrl_dist = float(arr_dists[max_idx])
            ctrl_elev = float(arr_elevs[max_idx])

            # Propagate vertical uncertainty to angular uncertainty if available
            ctrl_unc_m = uncs[max_idx] if max_idx < len(uncs) else None
            ctrl_angle_unc_deg = None
            if ctrl_unc_m is not None and ctrl_dist > 1.0:
                ctrl_angle_unc_deg = float(np.degrees(np.arctan2(ctrl_unc_m, ctrl_dist)))

            samples.append(
                HorizonSample(
                    azimuth_deg=az,
                    horizon_elevation_deg=max_angle,
                    distance_m=ctrl_dist,
                    elevation_m=ctrl_elev,
                    elevation_uncertainty_m=ctrl_unc_m,
                    angle_uncertainty_deg=ctrl_angle_unc_deg,
                    is_valid=True,
                )
            )

        metadata: dict[str, Any] = (
            self._provider.get_metadata() if hasattr(self._provider, "get_metadata") else {}
        )
        source_id = str(metadata.get("source_id", getattr(self._provider, "source_id", "G3_DEM")))
        crs_name = str(metadata.get("crs", "IAU_2015:30100"))

        has_any_unc = any(s.angle_uncertainty_deg is not None for s in samples)
        from simulator.simulation.contracts import UncertaintyEvaluationState

        provenance = SimulationProvenance(
            terrain_dataset_id=source_id,
            terrain_crs=crs_name,
            calculation_method="SPHERICAL_GREAT_CIRCLE_HORIZON",
            horizontal_resolution_m=native_res,
            uncertainty_model="VERTICAL_QUADRATURE" if has_any_unc else "UNAVAILABLE",
            uncertainty_state=(
                UncertaintyEvaluationState.MEASURED_PROPAGATION
                if has_any_unc
                else UncertaintyEvaluationState.UNMODELLED
            ),
        )

        return TerrainHorizonProfile(
            observer_lat_deg=observer_lat_deg,
            observer_lon_deg=observer_lon_deg,
            observer_elevation_m=obs_elev_m,
            observer_height_m=observer_height_m,
            maximum_distance_m=maximum_distance_m,
            azimuth_step_deg=azimuth_step_deg,
            samples=tuple(samples),
            is_complete=is_complete,
            provenance=provenance,
        )
