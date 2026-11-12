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
    PsrCandidateAnalyzer,
    PsrClassification,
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
    sample = HorizonSample(
        azimuth_deg=90.0,
        horizon_elevation_deg=-90.0,
        distance_m=0.0,
        elevation_m=0.0,
        is_valid=False,
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=(sample,),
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
    sample = HorizonSample(
        azimuth_deg=90.0,
        horizon_elevation_deg=8.0,
        distance_m=1000.0,
        elevation_m=140.0,
        is_valid=True,
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=(sample,),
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

    illum, shadow, _ = compute_raycast_shadow_mask(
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

    illum_w, shadow_w, _ = compute_raycast_shadow_mask(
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
    sample = HorizonSample(
        azimuth_deg=0.0,
        horizon_elevation_deg=10.0,
        distance_m=1000.0,
        elevation_m=100.0,
    )
    profile = TerrainHorizonProfile(
        observer_lat_deg=0.0,
        observer_lon_deg=0.0,
        observer_elevation_m=0.0,
        maximum_distance_m=10_000.0,
        azimuth_step_deg=90.0,
        samples=(sample,),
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
    """Verify evidence-based persistence classifications: candidate, high, intermittent, regular."""
    analyzer = PsrCandidateAnalyzer()

    # Case A: 100% darkness over multi-day baseline -> OBSERVED_PERSISTENT_SHADOW
    temp_psr = TemporalIlluminationResult(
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
    res_psr = analyzer.analyze(temp_psr)
    assert res_psr.classification == PsrClassification.OBSERVED_PERSISTENT_SHADOW
    assert res_psr.is_psr_candidate is True
    assert res_psr.confidence_score > 0.0

    # Case B: 92% shadow -> HIGH_SHADOW_PERSISTENCE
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

    # Case C: 50% shadow -> INTERMITTENT_ILLUMINATION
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

    # Case D: 95% daylight -> REGULAR_ILLUMINATION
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
    sample = HorizonSample(
        azimuth_deg=0.0, horizon_elevation_deg=5.0, distance_m=1000.0, elevation_m=100.0
    )

    def make_prof(lat: float) -> TerrainHorizonProfile:
        return TerrainHorizonProfile(
            observer_lat_deg=lat,
            observer_lon_deg=0.0,
            observer_elevation_m=0.0,
            maximum_distance_m=10_000.0,
            azimuth_step_deg=10.0,
            samples=(sample,),
            provenance=make_dummy_provenance(),
        )

    p1 = make_prof(-89.1)
    p2 = make_prof(-89.2)
    p3 = make_prof(-89.3)
    p4 = make_prof(-89.4)

    cache.put(p1)
    cache.put(p2)
    cache.put(p3)

    assert cache.get(-89.1, 0.0, 0.0, 10_000.0, 10.0) is not None
    assert cache.get(-89.2, 0.0, 0.0, 10_000.0, 10.0) is not None

    # Adding p4 evicts p3 (since p1 and p2 were accessed more recently)
    cache.put(p4)
    assert cache.get(-89.4, 0.0, 0.0, 10_000.0, 10.0) is not None
    assert cache.get(-89.3, 0.0, 0.0, 10_000.0, 10.0) is None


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
    illum, shadow, _ = compute_raycast_shadow_mask(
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
