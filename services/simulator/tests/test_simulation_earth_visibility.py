"""Unit and acceptance tests for Aurora G5 Earth Visibility & Direct-to-Earth (DTE) Engine.

Validates topocentric terrain occultation, line-of-sight margins, geometric horizon checks,
fail-closed NoData policies, temporal communication window intervals, and G6 handoff contracts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState
from simulator.geometry.contracts import (
    EarthGeometryResult,
    ScientificProvenance,
)
from simulator.horizon.models import (
    TerrainRaySample,
    TerrainRaySupport,
)
from simulator.simulation import (
    EarthVisibilityEvaluator,
    EarthVisibilityStatus,
    G6HandoffBundle,
    HorizonProfileCalculator,
    HorizonSample,
    ScientificSimulationService,
    SimulationProvenance,
    TemporalEarthVisibilityEngine,
    TerrainEarthVisibilityResult,
    TerrainHorizonProfile,
)

# ---------------------------------------------------------------------------
# Test Fixtures & Mocks
# ---------------------------------------------------------------------------


@dataclass
class SyntheticEarthTerrainMockProvider:
    """Configurable synthetic terrain provider for controlled mathematical testing."""

    source_id: str = "SYNTHETIC-G5-EARTH-TEST-DEM"
    native_resolution_m: float = 20.0
    ridge_azimuth_deg: float | None = None
    ridge_distance_m: float = 1_000.0
    ridge_height_m: float = 200.0
    crater_rim_elevation_m: float | None = None
    fail_on_azimuth_deg: float | None = None

    def sample_lat_lon(self, latitude_deg: float, longitude_deg: float) -> Any:
        @dataclass
        class MockSample:
            elevation_m: float = 0.0
            is_valid: bool = True

        return MockSample()

    def sample_projected(self, x_m: float, y_m: float) -> Any:
        return self.sample_lat_lon(0.0, 0.0)

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
    ) -> TerrainRaySupport:
        if (
            self.fail_on_azimuth_deg is not None
            and abs(azimuth_deg - self.fail_on_azimuth_deg) < 1e-3
        ):
            raise RuntimeError("Synthetic terrain read error.")

        num_samples = int(maximum_distance_m / sampling_interval_m)
        ray_samples: list[TerrainRaySample] = []

        for i in range(1, num_samples + 1):
            dist = i * sampling_interval_m
            elev = 0.0

            # Single directional ridge
            if self.ridge_azimuth_deg is not None:
                az_diff = abs((azimuth_deg - self.ridge_azimuth_deg + 180.0) % 360.0 - 180.0)
                if az_diff < 5.0 and abs(dist - self.ridge_distance_m) <= sampling_interval_m:
                    elev = self.ridge_height_m

            # Surrounding crater rim
            if self.crater_rim_elevation_m is not None:
                if dist >= 5_000.0:
                    elev = self.crater_rim_elevation_m

            ray_samples.append(
                TerrainRaySample(
                    distance_m=dist,
                    coordinate=LunarCoordinate(
                        latitude_deg=observer.latitude_deg,
                        longitude_deg=observer.longitude_deg,
                        elevation_datum_m=elev,
                    ),
                    source_id=self.source_id,
                    native_resolution_m=self.native_resolution_m,
                    valid=True,
                    elevation_uncertainty_m=0.5,
                )
            )

        return TerrainRaySupport(
            samples=tuple(ray_samples),
            coverage=CoverageState.COMPLETE,
            evaluated_distance_m=maximum_distance_m,
        )


def _make_dummy_earth_geom(
    elevation_deg: float,
    azimuth_deg: float | None = 0.0,
    epoch_utc: str = "2026-11-14T00:00:00Z",
) -> EarthGeometryResult:
    """Construct an EarthGeometryResult fixture with deterministic provenance."""
    return EarthGeometryResult(
        latitude_deg=-89.5,
        longitude_deg=130.0,
        elevation_datum_m=0.0,
        epoch_utc=epoch_utc,
        ephemeris_time_et=847972869.185,
        reference_frame="MOON_ME",
        earth_elevation_deg=elevation_deg,
        earth_azimuth_deg=azimuth_deg,
        azimuth_defined=azimuth_deg is not None,
        earth_zenith_deg=90.0 - elevation_deg,
        earth_direction_local=(0.0, 1.0, 0.0),
        earth_direction_moon_me=(1.0, 0.0, 0.0),
        reference_body_normal=(0.0, 0.0, -1.0),
        is_above_reference_horizon=elevation_deg > 0.0,
        subearth_latitude_deg=1.25,
        subearth_longitude_deg=-2.50,
        earth_distance_km=384_400.0,
        provenance=ScientificProvenance(
            manifest_id="DE421",
            manifest_sha256="0" * 64,
            calculation_epoch_utc=epoch_utc,
            ephemeris_time_et=847972869.185,
            reference_frame="MOON_ME",
            aberration_correction="NONE",
            reference_body="MOON",
            reference_radius_m=1_737_400.0,
            calculation_method="SPICE_DE421",
            kernels_used=("de421.bsp", "moon_pa_de421_1900-2050.bpc"),
        ),
    )


# ---------------------------------------------------------------------------
# Unit Tests
# ---------------------------------------------------------------------------


def test_earth_above_flat_terrain_horizon() -> None:
    """Earth at +5° elevation over flat lunar terrain must be DIRECT_LOS_OPEN."""
    provider = SyntheticEarthTerrainMockProvider()
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.5,
        observer_lon_deg=130.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=10.0,
    )

    evaluator = EarthVisibilityEvaluator()
    earth_geom = _make_dummy_earth_geom(elevation_deg=5.0, azimuth_deg=45.0)

    result = evaluator.evaluate_visibility(profile, earth_geom)

    assert result.status == EarthVisibilityStatus.DIRECT_LOS_OPEN
    assert result.is_visible is True
    assert result.elevation_margin_deg is not None
    assert result.elevation_margin_deg > 4.9
    assert result.earth_elevation_deg == 5.0
    assert result.earth_azimuth_deg == 45.0
    assert result.provenance.calculation_method == "TERRAIN_HORIZON_INTERSECTION"


def test_earth_below_geometric_horizon() -> None:
    """Earth below 0° elevation must immediately resolve to BELOW_GEOMETRIC_HORIZON."""
    provider = SyntheticEarthTerrainMockProvider()
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.5,
        observer_lon_deg=130.0,
        maximum_distance_m=5_000.0,
        azimuth_step_deg=45.0,
    )

    evaluator = EarthVisibilityEvaluator()
    earth_geom = _make_dummy_earth_geom(elevation_deg=-1.5, azimuth_deg=180.0)

    result = evaluator.evaluate_visibility(profile, earth_geom)

    assert result.status == EarthVisibilityStatus.BELOW_GEOMETRIC_HORIZON
    assert result.is_visible is False
    assert result.elevation_margin_deg == -1.5
    assert result.horizon_elevation_deg is None
    assert result.provenance.calculation_method == "GEOMETRIC_HORIZON_CHECK"


def test_earth_blocked_by_mountain_ridge() -> None:
    """Earth at +3° elevation occulted by a 200m mountain ridge at 1km distance (~11° apparent)."""
    provider = SyntheticEarthTerrainMockProvider(
        ridge_azimuth_deg=90.0,
        ridge_distance_m=1_000.0,
        ridge_height_m=200.0,
    )
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.5,
        observer_lon_deg=130.0,
        maximum_distance_m=5_000.0,
        azimuth_step_deg=1.0,
    )

    evaluator = EarthVisibilityEvaluator()
    # Earth at 90° azimuth with elevation 3.0°
    earth_geom = _make_dummy_earth_geom(elevation_deg=3.0, azimuth_deg=90.0)

    result = evaluator.evaluate_visibility(profile, earth_geom)

    assert result.status == EarthVisibilityStatus.TERRAIN_OCCULTED
    assert result.is_visible is False
    assert result.elevation_margin_deg is not None
    assert result.elevation_margin_deg < 0.0  # Earth is below mountain ridge
    assert result.horizon_elevation_deg is not None
    assert result.horizon_elevation_deg > 10.0
    assert result.distance_to_occulting_obstacle_m is not None
    assert abs(result.distance_to_occulting_obstacle_m - 1_000.0) < 50.0


def test_earth_clearing_mountain_ridge() -> None:
    """Earth at +15° elevation clears the 200m mountain ridge (~11° apparent)."""
    provider = SyntheticEarthTerrainMockProvider(
        ridge_azimuth_deg=90.0,
        ridge_distance_m=1_000.0,
        ridge_height_m=200.0,
    )
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.5,
        observer_lon_deg=130.0,
        maximum_distance_m=5_000.0,
        azimuth_step_deg=1.0,
    )

    evaluator = EarthVisibilityEvaluator()
    earth_geom = _make_dummy_earth_geom(elevation_deg=15.0, azimuth_deg=90.0)

    result = evaluator.evaluate_visibility(profile, earth_geom)

    assert result.status == EarthVisibilityStatus.DIRECT_LOS_OPEN
    assert result.is_visible is True
    assert result.elevation_margin_deg is not None
    assert result.elevation_margin_deg > 3.0
    assert result.distance_to_occulting_obstacle_m is None


def test_earth_visibility_in_crater_floor() -> None:
    """Observer in deep crater with 500m rim at 5km distance (~5.7° apparent elevation)."""
    provider = SyntheticEarthTerrainMockProvider(
        crater_rim_elevation_m=500.0,
    )
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.5,
        observer_lon_deg=130.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=10.0,
    )

    evaluator = EarthVisibilityEvaluator()
    # Earth hovering at typical lunar south pole elevation +3.5°
    earth_geom = _make_dummy_earth_geom(elevation_deg=3.5, azimuth_deg=120.0)

    result = evaluator.evaluate_visibility(profile, earth_geom)

    assert result.status == EarthVisibilityStatus.TERRAIN_OCCULTED
    assert result.is_visible is False
    assert result.elevation_margin_deg is not None
    assert result.elevation_margin_deg < 0.0


def test_earth_visibility_missing_dem_fail_closed() -> None:
    """Missing or invalid terrain samples must fail-closed to INVALID_OR_UNKNOWN."""
    provenance = SimulationProvenance(
        terrain_dataset_id="TEST-FAIL-CLOSED",
        terrain_crs="IAU_2015:30100",
        coordinate_frame="MOON_ME",
        kernel_manifest_id="DE421",
        calculation_epoch_utc="2026-11-14T00:00:00Z",
        calculation_method="TEST",
        horizontal_resolution_m=20.0,
    )
    # Profile with missing invalid sample at 90° azimuth
    samples = [
        HorizonSample(
            azimuth_deg=0.0,
            horizon_elevation_deg=0.0,
            distance_m=1000.0,
            elevation_m=0.0,
            is_valid=True,
        ),
        HorizonSample(
            azimuth_deg=90.0,
            horizon_elevation_deg=0.0,
            distance_m=1000.0,
            elevation_m=0.0,
            is_valid=False,
        ),
        HorizonSample(
            azimuth_deg=180.0,
            horizon_elevation_deg=0.0,
            distance_m=1000.0,
            elevation_m=0.0,
            is_valid=True,
        ),
        HorizonSample(
            azimuth_deg=270.0,
            horizon_elevation_deg=0.0,
            distance_m=1000.0,
            elevation_m=0.0,
            is_valid=True,
        ),
    ]
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.5,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        observer_height_m=0.0,
        maximum_distance_m=1000.0,
        azimuth_step_deg=90.0,
        samples=tuple(samples),
        is_complete=False,
        provenance=provenance,
    )

    evaluator = EarthVisibilityEvaluator()
    # Query at 90° where data is invalid
    earth_geom = _make_dummy_earth_geom(elevation_deg=10.0, azimuth_deg=90.0)

    result = evaluator.evaluate_visibility(profile, earth_geom)

    assert result.status == EarthVisibilityStatus.INVALID_OR_UNKNOWN
    assert result.is_visible is False
    assert result.horizon_elevation_deg is None


def test_earth_visibility_zenith_singularity() -> None:
    """Earth directly overhead (zenith) has undefined azimuth and is always unobstructed."""
    provider = SyntheticEarthTerrainMockProvider()
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=0.0,
        observer_lon_deg=0.0,
        maximum_distance_m=5_000.0,
        azimuth_step_deg=45.0,
    )

    evaluator = EarthVisibilityEvaluator()
    earth_geom = _make_dummy_earth_geom(elevation_deg=89.99, azimuth_deg=None)

    result = evaluator.evaluate_visibility(profile, earth_geom)

    assert result.status == EarthVisibilityStatus.DIRECT_LOS_OPEN
    assert result.is_visible is True
    assert result.azimuth_defined is False
    assert result.provenance.calculation_method == "ZENITH_UNOBSTRUCTED"


def test_earth_temporal_simulation_intervals() -> None:
    """Verify temporal engine tracks continuous visibility, blackouts, and duty cycles."""

    class MockGeometryService:
        active_manifest_id = "DE421"

        def get_earth_geometry(
            self,
            latitude_deg: float,
            longitude_deg: float,
            utc_time: str,
            elevation_datum_m: float = 0.0,
        ) -> EarthGeometryResult:
            # Alternates: first 3h at +5°, next 2h at -2°, remaining 3h at +5°
            hour = int(utc_time[11:13])
            elev = -2.0 if 3 <= hour < 5 else 5.0
            return _make_dummy_earth_geom(elevation_deg=elev, azimuth_deg=0.0, epoch_utc=utc_time)

    provider = SyntheticEarthTerrainMockProvider()
    profile = HorizonProfileCalculator(provider).calculate_profile(
        observer_lat_deg=-89.5,
        observer_lon_deg=0.0,
        maximum_distance_m=5_000.0,
        azimuth_step_deg=45.0,
    )

    engine = TemporalEarthVisibilityEngine(
        geometry_service=MockGeometryService(),  # type: ignore[arg-type]
    )

    start = "2026-11-14T00:00:00Z"
    end = "2026-11-14T07:00:00Z"
    result = engine.simulate(
        horizon_profile=profile,
        start_utc=start,
        end_utc=end,
        step_seconds=3600.0,
    )

    assert result.sample_count == 8
    assert result.valid_sample_count == 8
    assert result.visible_sample_count == 6  # Hours 0, 1, 2, 5, 6, 7
    assert result.occulted_sample_count == 2  # Hours 3, 4
    assert result.visibility_percentage == 75.0
    assert result.occulted_percentage == 25.0
    assert result.transitions_count == 2
    assert result.longest_continuous_visibility is not None
    assert result.longest_continuous_visibility.sample_count == 3
    assert result.longest_continuous_blackout is not None
    assert result.longest_continuous_blackout.sample_count == 2


def test_scientific_simulation_service_earth_methods() -> None:
    """Verify simulation facade exposes evaluate_earth_visibility and builds G6 handoff."""

    class MockGeometryService:
        active_manifest_id = "DE421"

        def get_sun_vector_for_terrain(self, **kwargs: Any) -> Any:
            from simulator.geometry.contracts import SunTerrainVectorResult

            prov = ScientificProvenance(
                manifest_id="AURORA-G4-SPICE-BASELINE-DE421",
                manifest_sha256="0" * 64,
                calculation_epoch_utc="2026-11-14T00:00:00Z",
                ephemeris_time_et=847972869.185,
                reference_frame="MOON_ME",
                aberration_correction="NONE",
                reference_body="MOON",
                reference_radius_m=1_737_400.0,
                calculation_method="SPICE_CSPICE_SPKPOS",
                kernels_used=("de421.bsp",),
            )
            return SunTerrainVectorResult(
                sun_direction_moon_me=(0.0, 1.0, 0.0),
                sun_direction_local_enu=(0.0, 1.0, 0.0),
                solar_elevation_deg=1.5,
                solar_azimuth_deg=45.0,
                azimuth_defined=True,
                epoch_utc="2026-11-14T00:00:00Z",
                epoch_et=847972869.185,
                sun_distance_km=149_597_870.7,
                kernel_manifest_id="DE421",
                aberration_correction="NONE",
                provenance=prov,
            )

        def get_earth_geometry(self, **kwargs: Any) -> EarthGeometryResult:
            utc = kwargs.get("utc_time", "2026-11-14T00:00:00Z")
            return _make_dummy_earth_geom(elevation_deg=4.0, azimuth_deg=180.0, epoch_utc=utc)

    provider = SyntheticEarthTerrainMockProvider()
    svc = ScientificSimulationService(
        terrain_provider=provider,
        geometry_service=MockGeometryService(),  # type: ignore[arg-type]
    )

    # 1. Single epoch Earth visibility
    res = svc.evaluate_earth_visibility(
        latitude_deg=-89.5,
        longitude_deg=130.0,
        epoch_utc="2026-11-14T00:00:00Z",
    )
    assert isinstance(res, TerrainEarthVisibilityResult)
    assert res.status == EarthVisibilityStatus.DIRECT_LOS_OPEN
    assert res.is_visible is True

    # 2. Temporal Earth simulation
    temp_res = svc.simulate_temporal_earth_visibility(
        latitude_deg=-89.5,
        longitude_deg=130.0,
        start_utc="2026-11-14T00:00:00Z",
        end_utc="2026-11-14T03:00:00Z",
        step_seconds=3600.0,
    )
    assert temp_res.sample_count == 4
    assert temp_res.visibility_percentage == 100.0

    # 3. G6 Handoff Bundle integration
    handoff = svc.build_g6_handoff(
        latitude_deg=-89.5,
        longitude_deg=130.0,
        epoch_utc="2026-11-14T00:00:00Z",
        start_utc="2026-11-14T00:00:00Z",
        end_utc="2026-11-14T03:00:00Z",
        step_seconds=3600.0,
    )
    assert isinstance(handoff, G6HandoffBundle)
    assert handoff.visibility_at_epoch is not None
    assert handoff.earth_visibility_at_epoch is not None
    assert handoff.earth_visibility_at_epoch.is_visible is True
    assert handoff.temporal_analysis is not None
    assert handoff.earth_temporal_analysis is not None
    assert handoff.earth_temporal_analysis.visibility_percentage == 100.0
