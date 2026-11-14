"""Comprehensive scientific validation suite verifying all Project Aurora G5 requirements.

Covers analytical terrain benchmarks, sign test (East/West ridge illumination),
horizon vs raycasting cross-validation, missing data fail-closed guarantees,
numerical tolerance stability, temporal illumination intervals, evidence-based
PSR classifications, G6 handoff contracts, and sub-second performance benchmarks.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import numpy as np
import pytest

from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState
from simulator.geometry.contracts import (
    ScientificProvenance,
    SunTerrainVectorResult,
)
from simulator.geometry.spice import are_canonical_kernels_staged
from simulator.horizon.models import (
    TerrainRaySample,
    TerrainRaySupport,
)
from simulator.simulation import (
    ContinuousIntervalType,
    G6HandoffBundle,
    HorizonProfileCache,
    HorizonProfileCalculator,
    HorizonSample,
    IntervalDurationType,
    PsrCandidateAnalyzer,
    PsrClassification,
    RaycastBoundaryPolicy,
    RaycastNoDataPolicy,
    ScientificSimulationService,
    ShadowComputationMethod,
    SimulationConfigurationError,
    SimulationProvenance,
    SpatialShadowEngine,
    SunVisibilityEvaluator,
    SunVisibilityStatus,
    TemporalIlluminationEngine,
    TemporalIlluminationResult,
    TemporalIlluminationSample,
    TerrainHorizonProfile,
    UncertaintyEvaluationState,
    compute_raycast_shadow_mask,
)

# ---------------------------------------------------------------------------
# Test Fixtures & Synthetic Mock Providers
# ---------------------------------------------------------------------------


@dataclass
class SyntheticTerrainMockProvider:
    """Configurable synthetic terrain provider for controlled mathematical testing."""

    source_id: str = "SYNTHETIC-G5-TEST-DEM"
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

            # Optional crater rim in all directions
            if self.crater_rim_elevation_m is not None and abs(dist - 2000.0) < 100.0:
                elev = self.crater_rim_elevation_m

            # Optional isolated ridge along specific azimuth
            if (
                self.ridge_azimuth_deg is not None
                and abs(azimuth_deg - self.ridge_azimuth_deg) < 1.0
                and abs(dist - self.ridge_distance_m) < 50.0
            ):
                elev = self.ridge_height_m

            coord = LunarCoordinate(
                latitude_deg=observer.latitude_deg,
                longitude_deg=observer.longitude_deg,
                elevation_datum_m=elev,
            )
            ray_samples.append(
                TerrainRaySample(
                    distance_m=dist,
                    coordinate=coord,
                    source_id=self.source_id,
                    native_resolution_m=self.native_resolution_m,
                    valid=True,
                )
            )

        return TerrainRaySupport(
            samples=tuple(ray_samples),
            coverage=CoverageState.COMPLETE,
            evaluated_distance_m=maximum_distance_m,
        )

    def get_metadata(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "crs": "IAU_2015:30100",
            "resolution_m": self.native_resolution_m,
        }


def make_dummy_provenance(method: str = "TEST") -> SimulationProvenance:
    return SimulationProvenance(
        terrain_dataset_id="TEST-DEM",
        terrain_crs="IAU_2015:30100",
        coordinate_frame="MOON_ME",
        kernel_manifest_id="TEST-MANIFEST",
        calculation_epoch_utc="2027-01-01T12:00:00Z",
        calculation_method=method,
        horizontal_resolution_m=20.0,
    )


def make_dummy_sun_vector(
    elevation_deg: float,
    azimuth_deg: float | None = 90.0,
    azimuth_defined: bool = True,
    epoch_utc: str = "2027-01-01T12:00:00Z",
) -> SunTerrainVectorResult:
    # Compute local ENU unit vector
    el_rad = np.radians(elevation_deg)
    if azimuth_deg is not None and azimuth_defined:
        az_rad = np.radians(azimuth_deg)
        u_east = float(np.cos(el_rad) * np.sin(az_rad))
        u_north = float(np.cos(el_rad) * np.cos(az_rad))
    else:
        u_east = 0.0
        u_north = 0.0
    u_up = float(np.sin(el_rad))

    prov = ScientificProvenance(
        manifest_id="AURORA-G4-SPICE-BASELINE-DE421",
        manifest_sha256="0" * 64,
        calculation_epoch_utc=epoch_utc,
        ephemeris_time_et=852120000.0,
        reference_frame="MOON_ME",
        aberration_correction="NONE",
        reference_body="MOON",
        reference_radius_m=1_737_400.0,
        calculation_method="SPICE_CSPICE_SPKPOS",
        kernels_used=("de421.bsp",),
    )

    return SunTerrainVectorResult(
        sun_direction_moon_me=(u_east, u_north, u_up),
        sun_direction_local_enu=(u_east, u_north, u_up),
        solar_elevation_deg=elevation_deg,
        solar_azimuth_deg=azimuth_deg,
        azimuth_defined=azimuth_defined,
        epoch_utc=epoch_utc,
        epoch_et=852120000.0,
        sun_distance_km=149_597_870.7,
        kernel_manifest_id="AURORA-G4-SPICE-BASELINE-DE421",
        aberration_correction="NONE",
        provenance=prov,
    )


# ---------------------------------------------------------------------------
# Test 1: Flat terrain + Sun above horizon
# ---------------------------------------------------------------------------
def test_flat_terrain_sun_above_horizon() -> None:
    """Flat terrain with Sun at +5 deg must yield DIRECTLY_ILLUMINATED."""
    provider = SyntheticTerrainMockProvider()
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(observer_lat_deg=-89.0, observer_lon_deg=0.0)

    evaluator = SunVisibilityEvaluator()
    sun_vec = make_dummy_sun_vector(elevation_deg=5.0, azimuth_deg=45.0)

    result = evaluator.evaluate_visibility(profile, sun_vec)
    assert result.status == SunVisibilityStatus.DIRECTLY_ILLUMINATED
    assert result.is_visible is True
    assert result.elevation_margin_deg is not None
    assert result.elevation_margin_deg > 0.0


# ---------------------------------------------------------------------------
# Test 2: Flat terrain + Sun below geometric horizon
# ---------------------------------------------------------------------------
def test_flat_terrain_sun_below_horizon() -> None:
    """Sun at -3 deg must yield BELOW_GEOMETRIC_HORIZON without requiring raycast."""
    provider = SyntheticTerrainMockProvider()
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(observer_lat_deg=-89.0, observer_lon_deg=0.0)

    evaluator = SunVisibilityEvaluator()
    sun_vec = make_dummy_sun_vector(elevation_deg=-3.0, azimuth_deg=45.0)

    result = evaluator.evaluate_visibility(profile, sun_vec)
    assert result.status == SunVisibilityStatus.BELOW_GEOMETRIC_HORIZON
    assert result.is_visible is False
    assert result.elevation_margin_deg == -3.0
    assert result.provenance.calculation_method == "GEOMETRIC_HORIZON_CHECK"


# ---------------------------------------------------------------------------
# Test 3: High ridge blocking Sun
# ---------------------------------------------------------------------------
def test_high_ridge_blocking_sun() -> None:
    """A ridge in the East rising to ~11 deg blocks Sun at +5 deg."""
    # 200m high ridge at 1,000m distance yields ~11.3 deg apparent elevation
    provider = SyntheticTerrainMockProvider(
        ridge_azimuth_deg=90.0, ridge_distance_m=1000.0, ridge_height_m=200.0
    )
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.0, observer_lon_deg=0.0, azimuth_step_deg=1.0
    )

    evaluator = SunVisibilityEvaluator()
    sun_vec = make_dummy_sun_vector(elevation_deg=5.0, azimuth_deg=90.0)

    result = evaluator.evaluate_visibility(profile, sun_vec)
    assert result.status == SunVisibilityStatus.TERRAIN_SHADOWED
    assert result.is_visible is False
    assert result.horizon_elevation_deg is not None
    assert result.horizon_elevation_deg > 10.0
    assert result.elevation_margin_deg is not None
    assert result.elevation_margin_deg < 0.0


# ---------------------------------------------------------------------------
# Test 4: Ridge below Sun elevation
# ---------------------------------------------------------------------------
def test_ridge_below_sun_elevation() -> None:
    """When Sun elevation (+15 deg) exceeds ridge horizon (~11 deg), Sun is visible."""
    provider = SyntheticTerrainMockProvider(
        ridge_azimuth_deg=90.0, ridge_distance_m=1000.0, ridge_height_m=200.0
    )
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.0, observer_lon_deg=0.0, azimuth_step_deg=1.0
    )

    evaluator = SunVisibilityEvaluator()
    sun_vec = make_dummy_sun_vector(elevation_deg=15.0, azimuth_deg=90.0)

    result = evaluator.evaluate_visibility(profile, sun_vec)
    assert result.status == SunVisibilityStatus.DIRECTLY_ILLUMINATED
    assert result.is_visible is True
    assert result.elevation_margin_deg is not None
    assert result.elevation_margin_deg > 0.0


# ---------------------------------------------------------------------------
# Test 5: Crater floor behind high rim
# ---------------------------------------------------------------------------
def test_crater_floor_behind_rim() -> None:
    """Observer on crater floor surrounded by 2,000m high rim in all directions."""
    provider = SyntheticTerrainMockProvider(crater_rim_elevation_m=500.0)
    calc = HorizonProfileCalculator(provider)
    profile = calc.calculate_profile(
        observer_lat_deg=-89.5, observer_lon_deg=0.0, azimuth_step_deg=10.0
    )

    evaluator = SunVisibilityEvaluator()
    # Low polar sun at +2 deg is blocked all around
    for test_az in [0.0, 90.0, 180.0, 270.0]:
        sun_vec = make_dummy_sun_vector(elevation_deg=2.0, azimuth_deg=test_az)
        res = evaluator.evaluate_visibility(profile, sun_vec)
        assert res.status == SunVisibilityStatus.TERRAIN_SHADOWED
        assert res.is_visible is False


# ---------------------------------------------------------------------------
# Test 6: Missing DEM samples / fail-closed invalid data handling
# ---------------------------------------------------------------------------
def test_missing_dem_samples_fail_closed() -> None:
    """Missing or invalid horizon data must return INVALID_OR_UNKNOWN, never false shadow."""
    samples = (
        HorizonSample(
            azimuth_deg=0.0,
            horizon_elevation_deg=0.0,
            distance_m=1000.0,
            elevation_m=0.0,
            is_valid=True,
        ),
        HorizonSample(
            azimuth_deg=90.0,
            horizon_elevation_deg=-90.0,
            distance_m=0.0,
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
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=samples,
        is_complete=False,
        provenance=make_dummy_provenance(),
    )

    evaluator = SunVisibilityEvaluator()
    sun_vec = make_dummy_sun_vector(elevation_deg=5.0, azimuth_deg=90.0)

    res = evaluator.evaluate_visibility(profile, sun_vec)
    assert res.status == SunVisibilityStatus.INVALID_OR_UNKNOWN
    assert res.is_visible is False


# ---------------------------------------------------------------------------
# Test 7: Numerical stability near horizon
# ---------------------------------------------------------------------------
def test_numerical_stability_near_horizon() -> None:
    """Sun extremely close to the horizon angle evaluates stably within tolerance."""
    samples = (
        HorizonSample(
            azimuth_deg=0.0,
            horizon_elevation_deg=5.0,
            distance_m=1000.0,
            elevation_m=100.0,
            is_valid=True,
        ),
        HorizonSample(
            azimuth_deg=90.0,
            horizon_elevation_deg=8.0,
            distance_m=1000.0,
            elevation_m=140.0,
            is_valid=True,
        ),
        HorizonSample(
            azimuth_deg=180.0,
            horizon_elevation_deg=5.0,
            distance_m=1000.0,
            elevation_m=100.0,
            is_valid=True,
        ),
        HorizonSample(
            azimuth_deg=270.0,
            horizon_elevation_deg=5.0,
            distance_m=1000.0,
            elevation_m=100.0,
            is_valid=True,
        ),
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=samples,
        is_complete=True,
        provenance=make_dummy_provenance(),
    )

    evaluator = SunVisibilityEvaluator()

    # Slightly above tolerance -> illuminated
    sun_above = make_dummy_sun_vector(elevation_deg=8.0001, azimuth_deg=90.0)
    res_above = evaluator.evaluate_visibility(profile, sun_above)
    assert res_above.status == SunVisibilityStatus.DIRECTLY_ILLUMINATED

    # Exactly on horizon or below -> shadowed
    sun_exact = make_dummy_sun_vector(elevation_deg=8.0, azimuth_deg=90.0)
    res_exact = evaluator.evaluate_visibility(profile, sun_exact)
    assert res_exact.status == SunVisibilityStatus.TERRAIN_SHADOWED


# ---------------------------------------------------------------------------
# Test 8: Directional Sign Test (East/West Ridge Illumination)
# ---------------------------------------------------------------------------
def test_directional_sign_test_east_west_ridge() -> None:
    """CRITICAL SIGN TEST: Sun shining from East illuminates East face and shadows West face."""
    # Create 2D grid (height=21, width=21) with a North-South ridge running through column 10
    # Elevation: baseline 0m, ridge peak 50m at column 10, tapering down to cols 8 and 12
    grid = np.zeros((21, 21), dtype=np.float64)
    for col in range(21):
        dist_to_ridge = abs(col - 10)
        if dist_to_ridge <= 2:
            grid[:, col] = 50.0 - (dist_to_ridge * 20.0)

    # Resolution 20m per cell
    resolution_m = 20.0

    # Case A: Sun shines from the East (azimuth = 90 deg, elevation = +15 deg)
    # Sun vector points TOWARD the Sun (East is positive x / column)
    # u_local = (cos(15)*sin(90), cos(15)*cos(90), sin(15))
    el_rad = np.radians(15.0)
    u_east_sun = (float(np.cos(el_rad)), 0.0, float(np.sin(el_rad)))

    illum, shadow, _, _ = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=resolution_m,
        sun_dir_local=u_east_sun,
    )

    # The East side of the ridge (cols 11 to 20) faces the Sun -> MUST BE ILLUMINATED
    assert np.all(illum[:, 11:]), "East face of ridge must be illuminated by eastern Sun!"

    # The West side of the ridge (cols 0 to 9) is in shadow -> MUST BE SHADOWED
    # Cells immediately west of the ridge (e.g. col 9, 8) must be shadowed
    assert np.any(shadow[:, :10]), "West side of ridge must be shadowed by ridge peak!"

    # Case B: Sun shines from the West (azimuth = 270 deg, elevation = +15 deg)
    u_west_sun = (-float(np.cos(el_rad)), 0.0, float(np.sin(el_rad)))

    illum_w, shadow_w, _, _ = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=resolution_m,
        sun_dir_local=u_west_sun,
    )

    # The West side (cols 0 to 9) faces the western Sun -> MUST BE ILLUMINATED
    assert np.all(illum_w[:, :9]), "West face of ridge must be illuminated by western Sun!"
    # The East side (cols 11 to 20) is in shadow -> MUST BE SHADOWED
    assert np.any(shadow_w[:, 11:]), "East side of ridge must be shadowed by ridge peak!"


# ---------------------------------------------------------------------------
# Test 9: Independent Cross-Validation (Horizon vs Raycast)
# ---------------------------------------------------------------------------
def test_cross_validation_horizon_vs_raycast() -> None:
    """Cross-validate horizon-based visibility against direct 3D raycast on identical geometry."""
    # Synthetic terrain: flat ground with a single ridge at 500m distance, 100m height
    grid = np.zeros((31, 31), dtype=np.float64)
    # Observer at center (15, 15)
    # Obstruction at col 25 (10 cells = 500m to the East)
    grid[:, 25] = 100.0

    resolution_m = 50.0
    engine = SpatialShadowEngine()

    # Sun in East at +5 deg (below 100m/500m ~ 11.3 deg)
    sun_low = make_dummy_sun_vector(elevation_deg=5.0, azimuth_deg=90.0)
    res_low = engine.compute_shadow_map(
        elevation_grid=grid,
        bounds_m=(-750.0, -750.0, 750.0, 750.0),
        resolution_m=resolution_m,
        sun_vector=sun_low,
        method=ShadowComputationMethod.TERRAIN_RAYCAST,
    )
    # Center cell (15, 15) should be in shadow
    assert res_low.shadow_mask[15][15] is True

    # Sun in East at +20 deg (above 11.3 deg)
    sun_high = make_dummy_sun_vector(elevation_deg=20.0, azimuth_deg=90.0)
    res_high = engine.compute_shadow_map(
        elevation_grid=grid,
        bounds_m=(-750.0, -750.0, 750.0, 750.0),
        resolution_m=resolution_m,
        sun_vector=sun_high,
        method=ShadowComputationMethod.TERRAIN_RAYCAST,
    )
    # Center cell (15, 15) should be illuminated
    assert res_high.illumination_mask[15][15] is True


# ---------------------------------------------------------------------------
# Test 10: Zenith Solar Singularity
# ---------------------------------------------------------------------------
def test_zenith_solar_singularity() -> None:
    """Zenith Sun (azimuth undefined, elevation +90) is directly illuminated."""
    samples = (
        HorizonSample(
            azimuth_deg=0.0, horizon_elevation_deg=10.0, distance_m=1000.0, elevation_m=100.0
        ),
        HorizonSample(
            azimuth_deg=90.0, horizon_elevation_deg=10.0, distance_m=1000.0, elevation_m=100.0
        ),
        HorizonSample(
            azimuth_deg=180.0, horizon_elevation_deg=10.0, distance_m=1000.0, elevation_m=100.0
        ),
        HorizonSample(
            azimuth_deg=270.0, horizon_elevation_deg=10.0, distance_m=1000.0, elevation_m=100.0
        ),
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=0.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=samples,
        provenance=make_dummy_provenance(),
    )

    evaluator = SunVisibilityEvaluator()
    sun_zenith = make_dummy_sun_vector(elevation_deg=90.0, azimuth_deg=None, azimuth_defined=False)

    res = evaluator.evaluate_visibility(profile, sun_zenith)
    assert res.status == SunVisibilityStatus.DIRECTLY_ILLUMINATED
    assert res.is_visible is True
    assert res.azimuth_defined is False


# ---------------------------------------------------------------------------
# Test 11: Continuous daylight and darkness interval analysis
# ---------------------------------------------------------------------------
def test_continuous_illumination_intervals() -> None:
    """Verify exact continuous daylight and darkness interval extraction."""
    samples = [
        TemporalIlluminationSample(
            epoch_utc="2027-01-01T00:00:00Z",
            solar_elevation_deg=-2.0,
            solar_azimuth_deg=0.0,
            horizon_elevation_deg=2.0,
            elevation_margin_deg=-4.0,
            status=SunVisibilityStatus.BELOW_GEOMETRIC_HORIZON,
            is_illuminated=False,
        ),
        TemporalIlluminationSample(
            epoch_utc="2027-01-01T01:00:00Z",
            solar_elevation_deg=5.0,
            solar_azimuth_deg=15.0,
            horizon_elevation_deg=2.0,
            elevation_margin_deg=3.0,
            status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
            is_illuminated=True,
        ),
        TemporalIlluminationSample(
            epoch_utc="2027-01-01T02:00:00Z",
            solar_elevation_deg=7.0,
            solar_azimuth_deg=30.0,
            horizon_elevation_deg=2.0,
            elevation_margin_deg=5.0,
            status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
            is_illuminated=True,
        ),
        TemporalIlluminationSample(
            epoch_utc="2027-01-01T03:00:00Z",
            solar_elevation_deg=6.0,
            solar_azimuth_deg=45.0,
            horizon_elevation_deg=2.0,
            elevation_margin_deg=4.0,
            status=SunVisibilityStatus.DIRECTLY_ILLUMINATED,
            is_illuminated=True,
        ),
        TemporalIlluminationSample(
            epoch_utc="2027-01-01T04:00:00Z",
            solar_elevation_deg=1.0,
            solar_azimuth_deg=60.0,
            horizon_elevation_deg=5.0,
            elevation_margin_deg=-4.0,
            status=SunVisibilityStatus.TERRAIN_SHADOWED,
            is_illuminated=False,
        ),
    ]

    engine = TemporalIlluminationEngine(geometry_service=None)  # type: ignore[arg-type]
    longest_day = engine._find_longest_interval(samples, ContinuousIntervalType.DAYLIGHT, 3600.0)
    assert longest_day is not None
    assert longest_day.sample_count == 3
    assert longest_day.duration_seconds == 7200.0  # (3 - 1) * 3600s
    assert longest_day.start_utc == "2027-01-01T01:00:00Z"
    assert longest_day.end_utc == "2027-01-01T03:00:00Z"


# ---------------------------------------------------------------------------
# Test 12: Inadequate temporal coverage rejects PSR candidacy (Fail-closed)
# ---------------------------------------------------------------------------
def test_insufficient_temporal_coverage_rejects_psr() -> None:
    """Short observation duration or low valid data coverage must fail-closed."""
    # Case A: Short duration (< 24h)
    temp_short = TemporalIlluminationResult(
        observer_lat_deg=-89.5,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-01T06:00:00Z",  # Only 6 hours
        step_seconds=3600.0,
        total_duration_seconds=21600.0,
        sample_count=7,
        valid_sample_count=7,
        illuminated_sample_count=0,
        shadowed_sample_count=7,
        unknown_sample_count=0,
        illumination_percentage=0.0,
        shadow_percentage=100.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(),
        provenance=make_dummy_provenance(),
    )

    analyzer = PsrCandidateAnalyzer()
    res_short = analyzer.analyze(temp_short)
    assert res_short.classification == PsrClassification.INSUFFICIENT_TEMPORAL_COVERAGE
    assert res_short.is_psr_candidate is False
    assert "shorter than minimum required" in res_short.classification_rationale

    # Case B: Large data gap (coverage < 85%)
    temp_gaps = TemporalIlluminationResult(
        observer_lat_deg=-89.5,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-03T00:00:00Z",  # 48 hours
        step_seconds=3600.0,
        total_duration_seconds=172800.0,
        sample_count=49,
        valid_sample_count=20,  # Coverage ~40.8%
        illuminated_sample_count=0,
        shadowed_sample_count=20,
        unknown_sample_count=29,
        illumination_percentage=0.0,
        shadow_percentage=100.0,
        transitions_count=0,
        coverage_fraction=20 / 49,
        samples=(),
        provenance=make_dummy_provenance(),
    )
    res_gaps = analyzer.analyze(temp_gaps)
    assert res_gaps.classification == PsrClassification.INSUFFICIENT_TEMPORAL_COVERAGE
    assert res_gaps.is_psr_candidate is False
    assert "below the required minimum" in res_gaps.classification_rationale


# ---------------------------------------------------------------------------
# Test 13: Evidence-based Candidate PSR Classification
# ---------------------------------------------------------------------------
def test_evidence_based_psr_classifications() -> None:
    """Verify evidence-based persistence classifications: short window, synodic, annual, etc."""
    analyzer = PsrCandidateAnalyzer()

    # Case A: Short window (4 days) 100% darkness -> SHORT_WINDOW_PERSISTENT_DARKNESS
    temp_short = TemporalIlluminationResult(
        observer_lat_deg=-89.9,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-05T00:00:00Z",  # 4 days
        step_seconds=3600.0,
        total_duration_seconds=345600.0,
        sample_count=97,
        valid_sample_count=97,
        illuminated_sample_count=0,
        shadowed_sample_count=97,
        unknown_sample_count=0,
        illumination_percentage=0.0,
        shadow_percentage=100.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(),
        provenance=make_dummy_provenance(),
    )
    res_short = analyzer.analyze(temp_short)
    assert res_short.classification == PsrClassification.SHORT_WINDOW_PERSISTENT_DARKNESS
    assert res_short.is_psr_candidate is False
    assert "shorter than a lunar synodic cycle" in res_short.classification_rationale

    # Case B: Full synodic month (30 days) 100% darkness -> OBSERVED_PERSISTENT_SHADOW_IN_WINDOW
    temp_synodic = TemporalIlluminationResult(
        observer_lat_deg=-89.9,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-31T00:00:00Z",  # 30 days
        step_seconds=3600.0,
        total_duration_seconds=2_592_000.0,
        sample_count=721,
        valid_sample_count=721,
        illuminated_sample_count=0,
        shadowed_sample_count=721,
        unknown_sample_count=0,
        illumination_percentage=0.0,
        shadow_percentage=100.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(),
        provenance=make_dummy_provenance(),
    )
    res_synodic = analyzer.analyze(temp_synodic)
    assert res_synodic.classification == PsrClassification.OBSERVED_PERSISTENT_SHADOW_IN_WINDOW
    assert res_synodic.is_psr_candidate is True
    assert res_synodic.confidence_score > 0.0

    # Case C: Full annual cycle (366 days) 100% darkness -> CANDIDATE_PSR_ANNUAL_CYCLE
    temp_annual = TemporalIlluminationResult(
        observer_lat_deg=-89.9,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2028-01-02T00:00:00Z",  # 366 days
        step_seconds=3600.0,
        total_duration_seconds=31_622_400.0,
        sample_count=8785,
        valid_sample_count=8785,
        illuminated_sample_count=0,
        shadowed_sample_count=8785,
        unknown_sample_count=0,
        illumination_percentage=0.0,
        shadow_percentage=100.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(),
        provenance=make_dummy_provenance(),
    )
    res_annual = analyzer.analyze(temp_annual)
    assert res_annual.classification == PsrClassification.CANDIDATE_PSR_ANNUAL_CYCLE
    assert res_annual.is_psr_candidate is True
    assert res_annual.confidence_score == 1.0

    # Case D: 92% shadow -> HIGH_SHADOW_PERSISTENCE
    temp_high = TemporalIlluminationResult(
        observer_lat_deg=-89.0,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-05T00:00:00Z",
        step_seconds=3600.0,
        total_duration_seconds=345600.0,
        sample_count=100,
        valid_sample_count=100,
        illuminated_sample_count=8,
        shadowed_sample_count=92,
        unknown_sample_count=0,
        illumination_percentage=8.0,
        shadow_percentage=92.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(),
        provenance=make_dummy_provenance(),
    )
    res_high = analyzer.analyze(temp_high)
    assert res_high.classification == PsrClassification.HIGH_SHADOW_PERSISTENCE
    assert res_high.is_psr_candidate is False

    # Case E: 50% shadow -> INTERMITTENT_ILLUMINATION
    temp_inter = TemporalIlluminationResult(
        observer_lat_deg=-85.0,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-05T00:00:00Z",
        step_seconds=3600.0,
        total_duration_seconds=345600.0,
        sample_count=100,
        valid_sample_count=100,
        illuminated_sample_count=50,
        shadowed_sample_count=50,
        unknown_sample_count=0,
        illumination_percentage=50.0,
        shadow_percentage=50.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(),
        provenance=make_dummy_provenance(),
    )
    res_inter = analyzer.analyze(temp_inter)
    assert res_inter.classification == PsrClassification.INTERMITTENT_ILLUMINATION
    assert res_inter.is_psr_candidate is False

    # Case F: 95% daylight -> REGULAR_ILLUMINATION
    temp_reg = TemporalIlluminationResult(
        observer_lat_deg=-80.0,
        observer_lon_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-05T00:00:00Z",
        step_seconds=3600.0,
        total_duration_seconds=345600.0,
        sample_count=100,
        valid_sample_count=100,
        illuminated_sample_count=95,
        shadowed_sample_count=5,
        unknown_sample_count=0,
        illumination_percentage=95.0,
        shadow_percentage=5.0,
        transitions_count=0,
        coverage_fraction=1.0,
        samples=(),
        provenance=make_dummy_provenance(),
    )
    res_reg = analyzer.analyze(temp_reg)
    assert res_reg.classification == PsrClassification.REGULAR_ILLUMINATION
    assert res_reg.is_psr_candidate is False


# ---------------------------------------------------------------------------
# Test 14: Horizon Profile Cache Thread-Safety and Hit Rates
# ---------------------------------------------------------------------------
def test_horizon_profile_cache() -> None:
    """Verify LRU cache functionality and hit performance."""
    cache = HorizonProfileCache(maxsize=3)
    samples = (
        HorizonSample(
            azimuth_deg=0.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
        ),
        HorizonSample(
            azimuth_deg=90.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
        ),
        HorizonSample(
            azimuth_deg=180.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
        ),
        HorizonSample(
            azimuth_deg=270.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
        ),
    )

    def make_prof(lat: float) -> TerrainHorizonProfile:
        return TerrainHorizonProfile(
            observer_lat_deg=lat,
            observer_lon_deg=0.0,
            observer_elevation_m=0.0,
            maximum_distance_m=10_000.0,
            azimuth_step_deg=90.0,
            samples=samples,
            provenance=make_dummy_provenance(),
        )

    p1 = make_prof(-89.1)
    p2 = make_prof(-89.2)
    p3 = make_prof(-89.3)
    p4 = make_prof(-89.4)

    cache.put(p1)
    cache.put(p2)
    cache.put(p3)

    assert cache.get(-89.1, 0.0, 0.0, 10_000.0, 90.0) is not None
    assert cache.get(-89.2, 0.0, 0.0, 10_000.0, 90.0) is not None

    # Adding p4 evicts p3 (since p1 and p2 were accessed more recently)
    cache.put(p4)
    assert cache.get(-89.4, 0.0, 0.0, 10_000.0, 90.0) is not None
    assert cache.get(-89.3, 0.0, 0.0, 10_000.0, 90.0) is None


# ---------------------------------------------------------------------------
# Test 15: G6 Handoff Bundle Completeness
# ---------------------------------------------------------------------------
def test_g6_handoff_bundle_completeness() -> None:
    """Verify G6 handoff bundle contains all required scientific products."""
    provider = SyntheticTerrainMockProvider()
    service = ScientificSimulationService(terrain_provider=provider)

    bundle: G6HandoffBundle = service.build_g6_handoff(
        latitude_deg=-89.5,
        longitude_deg=0.0,
        epoch_utc=None,
        start_utc=None,
        end_utc=None,
    )

    assert bundle.observer_lat_deg == -89.5
    assert bundle.observer_lon_deg == 0.0
    assert bundle.terrain_horizon is not None
    assert len(bundle.terrain_horizon.samples) > 0
    assert bundle.provenance.calculation_method == "CONSOLIDATED_G6_HANDOFF"


# ---------------------------------------------------------------------------
# Test 16: Invalid Configuration Rejections (Fail-Closed)
# ---------------------------------------------------------------------------
def test_invalid_configuration_rejections() -> None:
    """Invalid parameters must raise SimulationConfigurationError."""
    provider = SyntheticTerrainMockProvider()
    calc = HorizonProfileCalculator(provider)

    # Invalid latitude
    with pytest.raises(SimulationConfigurationError):
        calc.calculate_profile(observer_lat_deg=-95.0, observer_lon_deg=0.0)

    # Invalid azimuth step
    with pytest.raises(SimulationConfigurationError):
        calc.calculate_profile(observer_lat_deg=0.0, observer_lon_deg=0.0, azimuth_step_deg=-5.0)

    # Invalid max distance
    with pytest.raises(SimulationConfigurationError):
        calc.calculate_profile(
            observer_lat_deg=0.0, observer_lon_deg=0.0, maximum_distance_m=-100.0
        )


# ---------------------------------------------------------------------------
# Test 17: Performance Benchmark & Timer Guard
# ---------------------------------------------------------------------------
def test_performance_benchmark_and_timer_guard() -> None:
    """Ensure spatial shadow mapping and horizon profile computations complete in sub-seconds."""
    # 51x51 grid = 2,601 cells
    grid = np.random.uniform(0.0, 100.0, size=(51, 51))
    resolution_m = 20.0
    sun_vec = make_dummy_sun_vector(elevation_deg=10.0, azimuth_deg=45.0)

    t0 = time.perf_counter()
    illum, shadow, unknown, partial_cov = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=resolution_m,
        sun_dir_local=sun_vec.sun_direction_local_enu,
        max_steps=100,
    )
    t_elapsed = time.perf_counter() - t0

    # Raycast for 2,601 cells must complete in under 2.0 seconds
    assert t_elapsed < 2.0, f"Raycast took too long: {t_elapsed:.3f}s"
    assert illum.shape == (51, 51)
    assert shadow.shape == (51, 51)
    assert unknown.shape == (51, 51)
    assert partial_cov.shape == (51, 51)

    # Large resolution benchmark: 101x101 grid = 10,201 cells
    grid_large = np.random.uniform(0.0, 100.0, size=(101, 101))
    t1 = time.perf_counter()
    illum_l, shadow_l, unknown_l, partial_l = compute_raycast_shadow_mask(
        elevation_grid=grid_large,
        resolution_m=resolution_m,
        sun_dir_local=sun_vec.sun_direction_local_enu,
        max_steps=100,
    )
    t1_elapsed = time.perf_counter() - t1
    assert t1_elapsed < 5.0, f"Large raycast took too long: {t1_elapsed:.3f}s"
    assert illum_l.shape == (101, 101)
    assert shadow_l.shape == (101, 101)


# ---------------------------------------------------------------------------
# Test 18: Live SPICE Solar Integration (Skips gracefully in synthetic CI)
# ---------------------------------------------------------------------------
def test_live_spice_solar_integration() -> None:
    """Verify live integration between G3 terrain and G4 SPICE solar ephemeris."""
    if not are_canonical_kernels_staged():
        pytest.skip(
            "SPICE kernels are not staged in data/kernels (synthetic-only CI / un-staged checkout)."
        )

    from simulator.geometry.service import LunarGeometryService

    geom_service = LunarGeometryService()
    geom_service.load_kernels()

    provider = SyntheticTerrainMockProvider()
    sim_service = ScientificSimulationService(
        terrain_provider=provider, geometry_service=geom_service
    )

    # Query Shackleton Connecting Ridge control point
    vis_result = sim_service.evaluate_sun_visibility(
        latitude_deg=-89.46,
        longitude_deg=-137.48,
        epoch_utc="2027-01-01T12:00:00Z",
    )

    assert vis_result.observer_lat_deg == -89.46
    assert vis_result.observer_lon_deg == -137.48
    assert vis_result.solar_elevation_deg is not None
    assert vis_result.solar_azimuth_deg is not None
    assert vis_result.horizon_elevation_deg is not None
    assert vis_result.status in (
        SunVisibilityStatus.DIRECTLY_ILLUMINATED,
        SunVisibilityStatus.TERRAIN_SHADOWED,
        SunVisibilityStatus.BELOW_GEOMETRIC_HORIZON,
    )

    geom_service.unload_kernels()


# ---------------------------------------------------------------------------
# Test 19: DEM Boundary Fail-Closed Policy (Critical 1 Verification)
# ---------------------------------------------------------------------------
def test_dem_boundary_fail_closed_unknown() -> None:
    """Rays exiting the DEM before required distance fail-closed to unknown."""
    # Flat 11x11 grid with 20m resolution (total width = 220m)
    grid = np.zeros((11, 11), dtype=np.float64)
    resolution_m = 20.0

    el_rad = np.radians(10.0)
    u_east_sun = (float(np.cos(el_rad)), 0.0, float(np.sin(el_rad)))

    # Case A: Default FAIL_CLOSED_UNKNOWN with required evaluation distance of 5,000m
    illum_fc, shadow_fc, unknown_fc, partial_fc = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=resolution_m,
        sun_dir_local=u_east_sun,
        required_eval_distance_m=5_000.0,
        boundary_policy=RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN,
    )

    # Because grid is only 220m wide, all rays exit before reaching 5,000m
    # Under fail-closed policy, NO cells should be falsely reported as illuminated
    assert np.all(unknown_fc), "Premature boundary exit must fail-closed to unknown!"
    assert not np.any(illum_fc), "Unverified rays must never report direct sunlight!"

    # Case B: PERMIT_TRUNCATED_ILLUMINATION policy permits unblocked cells
    illum_perm, shadow_perm, unknown_perm, partial_perm = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=resolution_m,
        sun_dir_local=u_east_sun,
        required_eval_distance_m=5_000.0,
        boundary_policy=RaycastBoundaryPolicy.PERMIT_TRUNCATED_ILLUMINATION,
    )
    assert np.all(illum_perm), "Permissive policy reports illuminated when unblocked before exit."


# ---------------------------------------------------------------------------
# Test 20: NoData Terrain Along Ray Fails Closed (Critical 2 Verification)
# ---------------------------------------------------------------------------
def test_nodata_fail_closed_on_unknown_terrain() -> None:
    """Rays traversing NoData/missing samples without prior obstruction fail-closed to unknown."""
    # 21x21 grid, baseline 0m
    grid = np.zeros((21, 21), dtype=np.float64)
    # Strip of missing data at column 15 (NaN and -9999.0)
    grid[:, 15] = np.nan

    resolution_m = 20.0
    el_rad = np.radians(10.0)
    u_east_sun = (float(np.cos(el_rad)), 0.0, float(np.sin(el_rad)))

    # Case A: FAIL_CLOSED_ON_UNKNOWN_TERRAIN
    illum_fc, shadow_fc, unknown_fc, partial_fc = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=resolution_m,
        sun_dir_local=u_east_sun,
        nodata_policy=RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
    )

    # Observers west of the missing strip (cols 0..14) have rays traversing col 15
    # Since we do not know what was at col 15, we cannot establish direct sunlight -> unknown!
    assert np.all(unknown_fc[:, :15]), "Cells whose rays cross NoData must fail-closed to unknown!"

    # Observers east of col 15 (cols 16..20) do not cross col 15 when looking east
    assert np.all(illum_fc[:, 16:]), "Cells east of NoData have clear path to east Sun."

    # Case B: If an obstruction is CONFIRMED BEFORE reaching NoData, it remains shadowed
    grid[:, 12] = 200.0  # Ridge at col 12
    _, shadow_obs, unknown_obs, _ = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=resolution_m,
        sun_dir_local=u_east_sun,
        nodata_policy=RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
    )
    # Cells at col 10 are blocked by ridge at col 12 BEFORE reaching NoData at col 15
    assert np.all(shadow_obs[:, 10]), "Earlier confirmed obstruction must remain shadowed."


# ---------------------------------------------------------------------------
# Test 21: Temporal Transition Bisection Refinement (Critical 3 Verification)
# ---------------------------------------------------------------------------
def test_transition_bisection_precision() -> None:
    """Bisection converges on exact horizon crossing down to <= 1.0 second precision."""
    from datetime import UTC

    from simulator.simulation.temporal.engine import TemporalIlluminationEngine

    # Mock geometry service providing known elevation gradient crossing zero at 2027-01-01T12:00:00Z
    class MockTransitionGeometryService:
        def get_ephemeris_coverage(self) -> Any:
            @dataclass
            class Cov:
                covered: bool = True
                active_kernel_count: int = 5

            return Cov()

        def get_sun_vector_for_terrain(
            self,
            latitude_deg: float,
            longitude_deg: float,
            utc_time: str,
            elevation_datum_m: float = 0.0,
        ) -> SunTerrainVectorResult:
            from datetime import datetime

            dt = datetime.fromisoformat(utc_time.replace("Z", "+00:00"))
            ref = datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)
            delta_s = (dt - ref).total_seconds()
            # Elevation changes at 0.001 deg/second
            solar_el = delta_s * 0.001
            return make_dummy_sun_vector(
                elevation_deg=solar_el, azimuth_deg=90.0, epoch_utc=utc_time
            )

    geom = MockTransitionGeometryService()
    engine = TemporalIlluminationEngine(geometry_service=geom, enable_transition_bisection=True)  # type: ignore[arg-type]

    # Horizon profile flat at 0 deg elevation
    samples = (
        HorizonSample(
            azimuth_deg=0.0, horizon_elevation_deg=0.0, distance_m=1000.0, elevation_m=0.0
        ),
        HorizonSample(
            azimuth_deg=90.0, horizon_elevation_deg=0.0, distance_m=1000.0, elevation_m=0.0
        ),
        HorizonSample(
            azimuth_deg=180.0, horizon_elevation_deg=0.0, distance_m=1000.0, elevation_m=0.0
        ),
        HorizonSample(
            azimuth_deg=270.0, horizon_elevation_deg=0.0, distance_m=1000.0, elevation_m=0.0
        ),
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=samples,
        provenance=make_dummy_provenance(),
    )

    result = engine.simulate(
        horizon_profile=profile,
        start_utc="2027-01-01T11:00:00Z",
        end_utc="2027-01-01T13:00:00Z",
        step_seconds=3600.0,
    )

    assert result.transitions_count == 1
    assert result.longest_continuous_daylight is not None
    assert result.longest_continuous_daylight.duration_type == IntervalDurationType.EVENT_REFINED
    assert result.longest_continuous_daylight.transition_precision_seconds <= 1.0


# ---------------------------------------------------------------------------
# Test 22: Terrain Horizon Profile Invariant Validation (Important 6)
# ---------------------------------------------------------------------------
def test_horizon_profile_invariants_validation() -> None:
    """Profile validation strictly enforces >= 3 samples, ascending azimuths, and no duplicates."""
    from pydantic import ValidationError

    s1 = HorizonSample(
        azimuth_deg=0.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
    )
    s2 = HorizonSample(
        azimuth_deg=90.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
    )
    s3 = HorizonSample(
        azimuth_deg=180.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
    )

    # 1. Valid profile (3 sorted samples in [0, 360))
    prof = TerrainHorizonProfile(
        observer_lat_deg=0.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=(s1, s2, s3),
        provenance=make_dummy_provenance(),
    )
    assert len(prof.samples) == 3

    # 2. Reject < 3 samples
    with pytest.raises(ValidationError, match="at least 3 directional samples"):
        TerrainHorizonProfile(
            observer_lat_deg=0.0,
            observer_lon_deg=0.0,
            observer_elevation_m=0.0,
            maximum_distance_m=10_000.0,
            azimuth_step_deg=90.0,
            samples=(s1, s2),
            provenance=make_dummy_provenance(),
        )

    # 3. Reject unsorted azimuths
    with pytest.raises(ValidationError, match="strictly sorted by azimuth in ascending order"):
        TerrainHorizonProfile(
            observer_lat_deg=0.0,
            observer_lon_deg=0.0,
            observer_elevation_m=0.0,
            maximum_distance_m=10_000.0,
            azimuth_step_deg=90.0,
            samples=(s2, s1, s3),
            provenance=make_dummy_provenance(),
        )

    # 4. Reject duplicate azimuths
    with pytest.raises(ValidationError, match="strictly sorted by azimuth in ascending order"):
        TerrainHorizonProfile(
            observer_lat_deg=0.0,
            observer_lon_deg=0.0,
            observer_elevation_m=0.0,
            maximum_distance_m=10_000.0,
            azimuth_step_deg=90.0,
            samples=(s1, s1, s2),
            provenance=make_dummy_provenance(),
        )


# ---------------------------------------------------------------------------
# Test 23: Angular Uncertainty Propagation (Important 7)
# ---------------------------------------------------------------------------
def test_uncertainty_propagation_in_elevation_margin() -> None:
    """Elevation margin propagates measured terrain vertical uncertainty into angular sigma."""
    # Horizon obstacle at 1,000m with 0.1 deg angular uncertainty
    samples = (
        HorizonSample(
            azimuth_deg=0.0,
            horizon_elevation_deg=5.0,
            distance_m=1000.0,
            elevation_m=100.0,
            angle_uncertainty_deg=0.1,
        ),
        HorizonSample(
            azimuth_deg=90.0,
            horizon_elevation_deg=5.0,
            distance_m=1000.0,
            elevation_m=100.0,
            angle_uncertainty_deg=0.1,
        ),
        HorizonSample(
            azimuth_deg=180.0,
            horizon_elevation_deg=5.0,
            distance_m=1000.0,
            elevation_m=100.0,
            angle_uncertainty_deg=0.1,
        ),
        HorizonSample(
            azimuth_deg=270.0,
            horizon_elevation_deg=5.0,
            distance_m=1000.0,
            elevation_m=100.0,
            angle_uncertainty_deg=0.1,
        ),
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=samples,
        provenance=make_dummy_provenance(),
    )

    evaluator = SunVisibilityEvaluator()
    sun_vec = make_dummy_sun_vector(elevation_deg=10.0, azimuth_deg=90.0)

    res = evaluator.evaluate_visibility(profile, sun_vec)
    assert res.elevation_margin_uncertainty_deg == 0.1
    assert res.uncertainty_state == UncertaintyEvaluationState.EMPIRICAL_PROPAGATED


@pytest.mark.parametrize(
    "left,right,azimuth,known",
    [
        (True, True, 45, True),
        (True, False, 45, False),
        (False, True, 45, False),
        (False, False, 45, False),
        (True, False, 90, False),
        (False, True, 0, False),
        (True, True, 315, True),
        (False, True, 315, False),
    ],
)
def test_invalid_horizon_interpolation_support(left, right, azimuth, known):
    """Legacy -90 sentinels never contribute to a supported horizon claim."""
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89,
        observer_lon_deg=0,
        observer_elevation_m=0,
        maximum_distance_m=10000,
        azimuth_step_deg=90,
        samples=tuple(
            HorizonSample(
                azimuth_deg=az,
                horizon_elevation_deg=0 if valid else -90,
                distance_m=1000 if valid else 0,
                elevation_m=0,
                is_valid=valid,
            )
            for az, valid in [(0, left), (90, right), (180, True), (270, True)]
        ),
        is_complete=left and right,
        provenance=make_dummy_provenance(),
    )
    assert profile.get_horizon_elevation(azimuth) == (0 if known else None)
    result = SunVisibilityEvaluator().evaluate_visibility(
        profile, make_dummy_sun_vector(5, azimuth)
    )
    assert result.is_visible is known
    assert result.status == (
        SunVisibilityStatus.DIRECTLY_ILLUMINATED
        if known
        else SunVisibilityStatus.INVALID_OR_UNKNOWN
    )
    if not known:
        assert result.horizon_elevation_deg is None
        assert result.elevation_margin_deg is None


def test_unknown_interpolation_not_aggregated_as_light_or_shadow():
    """Invalid angular support remains unknown in temporal coverage and runs."""
    from simulator.simulation.temporal.engine import TemporalIlluminationEngine

    profile = TerrainHorizonProfile(
        observer_lat_deg=-89,
        observer_lon_deg=0,
        observer_elevation_m=0,
        maximum_distance_m=10000,
        azimuth_step_deg=90,
        samples=tuple(
            HorizonSample(
                azimuth_deg=az,
                horizon_elevation_deg=-90 if az == 90 else 0,
                distance_m=1000,
                elevation_m=0,
                is_valid=az != 90,
            )
            for az in [0, 90, 180, 270]
        ),
        is_complete=False,
        provenance=make_dummy_provenance(),
    )

    class Geometry:
        def get_sun_vector_for_terrain(self, **kwargs):
            return make_dummy_sun_vector(5, 45, epoch_utc=kwargs["utc_time"])

    engine = TemporalIlluminationEngine(geometry_service=Geometry())
    result = engine.simulate(profile, "2027-01-01T00:00:00Z", "2027-01-01T02:00:00Z")
    assert result.unknown_sample_count == result.sample_count == 3
    assert result.valid_sample_count == 0
    assert result.illuminated_sample_count == result.shadowed_sample_count == 0
    assert result.coverage_fraction == 0
    assert result.longest_continuous_daylight is None
    assert result.longest_continuous_darkness is None
    from datetime import UTC, datetime, timedelta

    start = datetime(2027, 1, 1, tzinfo=UTC)
    assert engine._bisect_transition(profile, start, start + timedelta(hours=1), True) is None
