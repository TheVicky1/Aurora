"""Real-data scientific simulation test suite for Project Aurora Phase V6 (G5).

Verifies topocentric horizon profiling, solar shadow raycasting, Direct-to-Earth (DTE)
line-of-sight, and temporal duty cycle analysis on validated NASA LROC NAC Shackleton Ridge DTMs.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from simulator.acquisition import real_data_tests_enabled
from simulator.geometry.service import LunarGeometryService
from simulator.simulation import (
    ContinuousInterval,
    ContinuousIntervalType,
    EarthVisibilityStatus,
    G6HandoffBundle,
    HorizonProfileCalculator,
    IntervalDurationType,
    PsrAnalysisResult,
    PsrCandidateAnalyzer,
    PsrClassification,
    RaycastBoundaryPolicy,
    RaycastNoDataPolicy,
    ScientificSimulationService,
    SimulationProvenance,
    SunVisibilityStatus,
    TemporalEarthVisibilityResult,
    TemporalIlluminationResult,
    TemporalIlluminationSample,
    TerrainEarthVisibilityResult,
    TerrainVisibilityResult,
    compute_raycast_shadow_mask,
)
from simulator.terrain_adapter.real_provider import RealRasterTerrainProvider
from simulator.terrain_adapter.real_store import (
    RealRasterSnapshotMode,
    RealRasterSourceSpec,
    VerifiedRealRasterSession,
)

_SHACKLETON_TIF = (
    Path(__file__).resolve().parents[3] / "data/raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF"
)


@pytest.fixture(scope="module")
def require_shackleton_real_data() -> Path:
    """Ensure real-data tests are enabled and Shackleton Ridge DTM is staged."""
    enabled, reason = real_data_tests_enabled()
    if not enabled:
        pytest.skip(f"Real-data tests disabled: {reason}")
    if not _SHACKLETON_TIF.exists() or _SHACKLETON_TIF.stat().st_size == 0:
        pytest.skip(f"Staged NASA DTM not found at {_SHACKLETON_TIF}.")
    return _SHACKLETON_TIF


@pytest.mark.real_data
def test_real_shackleton_dtm_horizon_calculation(require_shackleton_real_data: Path) -> None:
    """Calculate 360-degree empirical terrain horizon on NASA LROC NAC Shackleton Ridge 3.5m DTM."""
    tif_path = require_shackleton_real_data
    sha = hashlib.sha256(tif_path.read_bytes()).hexdigest()
    spec = RealRasterSourceSpec(
        "SHACKLETON-02",
        tif_path,
        sha,
        product_identifier="NAC_DTM_SHACKRDGE02",
        native_resolution_m=3.5,
    )

    with VerifiedRealRasterSession(spec, mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY) as sess:
        provider = RealRasterTerrainProvider(sess)
        calc = HorizonProfileCalculator(provider)

        # Center of Shackleton Ridge DTM (-89.501734° lat, -135.187700° lon)
        profile = calc.calculate_profile(
            observer_lat_deg=-89.501734,
            observer_lon_deg=-135.187700,
            observer_height_m=2.0,  # 2m rover mast
            maximum_distance_m=1_000.0,
            azimuth_step_deg=45.0,
        )

        assert profile.is_complete is True
        assert len(profile.samples) == 8
        # Observer is perched on the high ridge summit (> 1700 m elevation datum)
        assert profile.observer_elevation_m > 1700.0

        # Physical topography checks:
        # 1. South/SE (az 90°-180°): drops into crater slopes (negative apparent angles)
        az90 = profile.get_horizon_elevation(90.0)
        assert az90 is not None and az90 < 0.0

        # 2. Northwest (az 270°-315°): connecting ridge rises to higher peaks (> 10° apparent)
        az270 = profile.get_horizon_elevation(270.0)
        assert az270 is not None and az270 > 10.0


@pytest.mark.real_data
def test_real_shackleton_solar_visibility_occultation(require_shackleton_real_data: Path) -> None:
    """Verify real solar ray obstruction by Shackleton Connecting Ridge topography."""
    tif_path = require_shackleton_real_data
    sha = hashlib.sha256(tif_path.read_bytes()).hexdigest()
    spec = RealRasterSourceSpec(
        "SHACKLETON-02",
        tif_path,
        sha,
        product_identifier="NAC_DTM_SHACKRDGE02",
        native_resolution_m=3.5,
    )

    with VerifiedRealRasterSession(spec, mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY) as sess:
        provider = RealRasterTerrainProvider(sess)
        geom_svc = LunarGeometryService()
        sim_svc = ScientificSimulationService(terrain_provider=provider, geometry_service=geom_svc)

        epoch = "2026-11-14T00:00:00Z"
        lat = -89.501734
        lon = -135.187700

        result: TerrainVisibilityResult = sim_svc.evaluate_sun_visibility(
            latitude_deg=lat,
            longitude_deg=lon,
            epoch_utc=epoch,
            observer_height_m=2.0,
            maximum_distance_m=1_000.0,
            azimuth_step_deg=10.0,
        )

        # Sun is low in the sky (elevation ~ 1.49°)
        assert result.solar_elevation_deg == pytest.approx(1.49, abs=0.2)
        # Solar azimuth is ~261.8° (pointing directly towards the high northwest ridge)
        assert result.solar_azimuth_deg == pytest.approx(261.8, abs=5.0)

        # Because the northwest ridge rises to ~13° apparent elevation, the Sun is shadowed
        assert result.horizon_elevation_deg is not None
        assert result.horizon_elevation_deg > 10.0
        assert result.status == SunVisibilityStatus.TERRAIN_SHADOWED
        assert result.is_visible is False
        assert result.elevation_margin_deg is not None
        assert result.elevation_margin_deg < -5.0  # Deep shadow margin


@pytest.mark.real_data
def test_real_shackleton_earth_visibility_libration(require_shackleton_real_data: Path) -> None:
    """Verify Direct-to-Earth visibility and lunar libration checks on real Shackleton DTM."""
    tif_path = require_shackleton_real_data
    sha = hashlib.sha256(tif_path.read_bytes()).hexdigest()
    spec = RealRasterSourceSpec(
        "SHACKLETON-02",
        tif_path,
        sha,
        product_identifier="NAC_DTM_SHACKRDGE02",
        native_resolution_m=3.5,
    )

    with VerifiedRealRasterSession(spec, mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY) as sess:
        provider = RealRasterTerrainProvider(sess)
        geom_svc = LunarGeometryService()
        sim_svc = ScientificSimulationService(terrain_provider=provider, geometry_service=geom_svc)

        # On far-side slope of Shackleton Ridge (lon = -135.2°), Earth is below horizon
        epoch = "2026-11-14T00:00:00Z"
        result: TerrainEarthVisibilityResult = sim_svc.evaluate_earth_visibility(
            latitude_deg=-89.501734,
            longitude_deg=-135.187700,
            epoch_utc=epoch,
            observer_height_m=2.0,
            maximum_distance_m=1_000.0,
            azimuth_step_deg=10.0,
        )

        assert result.earth_elevation_deg < 0.0
        assert result.status == EarthVisibilityStatus.BELOW_GEOMETRIC_HORIZON
        assert result.is_visible is False
        assert result.provenance.calculation_method == "GEOMETRIC_HORIZON_CHECK"


@pytest.mark.real_data
def test_real_shackleton_spatial_shadow_raycast(require_shackleton_real_data: Path) -> None:
    """Verify 3D spatial shadow raycasting across a regional subgrid of Shackleton DTM."""
    import rasterio

    with rasterio.open(require_shackleton_real_data) as ds:
        # Read a 100x100 window near center
        c_row, c_col = ds.height // 2, ds.width // 2
        window = rasterio.windows.Window(c_col - 50, c_row - 50, 100, 100)
        grid = ds.read(1, window=window).astype(np.float64)
        res_m = 3.5

    # Low sun vector pointing from West-Southwest (azimuth ~ 240°, elevation +2°)
    az_rad = np.radians(240.0)
    el_rad = np.radians(2.0)
    sun_dir = (
        float(np.cos(el_rad) * np.sin(az_rad)),
        float(np.cos(el_rad) * np.cos(az_rad)),
        float(np.sin(el_rad)),
    )

    illum_mask, shadow_mask, unknown_mask, partial_mask = compute_raycast_shadow_mask(
        elevation_grid=grid,
        resolution_m=res_m,
        sun_dir_local=sun_dir,
        step_multiplier=0.5,
        max_steps=200,
        boundary_policy=RaycastBoundaryPolicy.UNOBSTRUCTED_AT_BOUNDARY,
        nodata_policy=RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN,
    )

    assert illum_mask.shape == (100, 100)
    assert shadow_mask.shape == (100, 100)
    # The terrain has significant relief, so both illuminated and shadowed cells must exist
    assert np.count_nonzero(illum_mask) > 0
    assert np.count_nonzero(shadow_mask) > 0
    # No cell should simultaneously be illuminated and shadowed
    assert np.count_nonzero(illum_mask & shadow_mask) == 0


@pytest.mark.real_data
def test_real_shackleton_g6_handoff_bundle(require_shackleton_real_data: Path) -> None:
    """Verify complete G6 handoff bundle generation from real NASA terrain and SPICE ephemerides."""
    tif_path = require_shackleton_real_data
    sha = hashlib.sha256(tif_path.read_bytes()).hexdigest()
    spec = RealRasterSourceSpec(
        "SHACKLETON-02",
        tif_path,
        sha,
        product_identifier="NAC_DTM_SHACKRDGE02",
        native_resolution_m=3.5,
    )

    with VerifiedRealRasterSession(spec, mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY) as sess:
        provider = RealRasterTerrainProvider(sess)
        geom_svc = LunarGeometryService()
        sim_svc = ScientificSimulationService(terrain_provider=provider, geometry_service=geom_svc)

        handoff: G6HandoffBundle = sim_svc.build_g6_handoff(
            latitude_deg=-89.501734,
            longitude_deg=-135.187700,
            epoch_utc="2026-11-14T00:00:00Z",
            start_utc="2026-11-14T00:00:00Z",
            end_utc="2026-11-14T06:00:00Z",
            step_seconds=3600.0,
            observer_height_m=2.0,
            maximum_distance_m=1_000.0,
            azimuth_step_deg=30.0,
        )

        assert handoff.terrain_horizon is not None
        assert handoff.terrain_horizon.is_complete is True
        assert handoff.visibility_at_epoch is not None
        assert handoff.earth_visibility_at_epoch is not None
        assert handoff.temporal_analysis is not None
        assert handoff.temporal_analysis.sample_count == 7
        assert handoff.earth_temporal_analysis is not None
        assert handoff.earth_temporal_analysis.sample_count == 7
        assert handoff.psr_analysis is not None
        assert handoff.provenance.terrain_dataset_id == "SHACKLETON-02"


@pytest.mark.real_data
def test_real_shackleton_synodic_cycle_simulation(require_shackleton_real_data: Path) -> None:
    """Verify 30-day lunar synodic cycle simulation on Shackleton Ridge summit.

    Demonstrates:
    1. Peak solar elevation margin remains positive for large portions of solar rotation (> 50%).
    2. During Direct-to-Earth visibility windows, Earth elevation stays well above the local crater
       rim skyline (+23° elevation margin above depression skyline).
    """
    tif_path = require_shackleton_real_data
    sha = hashlib.sha256(tif_path.read_bytes()).hexdigest()
    spec = RealRasterSourceSpec(
        "SHACKLETON-02",
        tif_path,
        sha,
        product_identifier="NAC_DTM_SHACKRDGE02",
        native_resolution_m=3.5,
    )

    with VerifiedRealRasterSession(spec, mode=RealRasterSnapshotMode.ISOLATED_TEMP_COPY) as sess:
        provider = RealRasterTerrainProvider(sess)
        geom_svc = LunarGeometryService()
        sim_svc = ScientificSimulationService(terrain_provider=provider, geometry_service=geom_svc)

        lat = -89.501734
        lon = -135.187700

        # 1. Solar synodic cycle (30 days with 6-hour sampling steps)
        solar_res: TemporalIlluminationResult = sim_svc.simulate_temporal_illumination(
            latitude_deg=lat,
            longitude_deg=lon,
            start_utc="2026-11-14T00:00:00Z",
            end_utc="2026-12-14T00:00:00Z",
            step_seconds=21600.0,
            observer_height_m=2.0,
            maximum_distance_m=1_000.0,
            azimuth_step_deg=10.0,
        )

        assert solar_res.sample_count == 121
        assert solar_res.illumination_percentage > 50.0  # High polar ridge illumination
        positive_margins = [
            s
            for s in solar_res.samples
            if s.elevation_margin_deg is not None and s.elevation_margin_deg > 0.0
        ]
        assert len(positive_margins) > 0.5 * len(solar_res.samples)

        # 2. Earth synodic visibility (30 days with 6-hour sampling steps)
        earth_res: TemporalEarthVisibilityResult = sim_svc.simulate_temporal_earth_visibility(
            latitude_deg=lat,
            longitude_deg=lon,
            start_utc="2026-11-14T00:00:00Z",
            end_utc="2026-12-14T00:00:00Z",
            step_seconds=21600.0,
            observer_height_m=2.0,
            maximum_distance_m=1_000.0,
            azimuth_step_deg=10.0,
        )

        assert earth_res.sample_count == 121
        assert earth_res.longest_continuous_visibility is not None
        assert (
            earth_res.longest_continuous_visibility.duration_seconds >= 270.0 * 3600.0
        )  # > 11 days

        open_samples = [
            s for s in earth_res.samples if s.status == EarthVisibilityStatus.DIRECT_LOS_OPEN
        ]
        assert len(open_samples) > 0
        for s in open_samples:
            assert s.horizon_elevation_deg is not None
            # Observer perched on summit looks down towards Earth into crater slope (negative)
            assert s.horizon_elevation_deg < 0.0
            # Earth elevation stays well above the local crater rim skyline (margin > 15°)
            assert s.elevation_margin_deg is not None and s.elevation_margin_deg > 15.0


def test_haworth_crater_floor_control_psr_classification() -> None:
    """Verify Haworth crater floor control is classified as CANDIDATE_PSR_ANNUAL_CYCLE (0% illum).

    Models a permanent cold trap on the deep crater floor of Haworth (-87.4° lat, -5.1° lon)
    surrounded by prominent crater rims, yielding zero solar incidence over an annual cycle.
    """
    start = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    samples = []
    for day in range(366):
        t_str = (start + timedelta(days=day)).isoformat().replace("+00:00", "Z")
        samples.append(
            TemporalIlluminationSample(
                epoch_utc=t_str,
                solar_elevation_deg=1.5,
                solar_azimuth_deg=(day * 360.0 / 29.53) % 360.0,
                horizon_elevation_deg=8.5,  # Crater rim rises 8.5° above floor, blocking Sun
                elevation_margin_deg=-7.0,
                status=SunVisibilityStatus.TERRAIN_SHADOWED,
                is_illuminated=False,
            )
        )

    dark_interval = ContinuousInterval(
        interval_type=ContinuousIntervalType.DARKNESS,
        start_utc=samples[0].epoch_utc,
        end_utc=samples[-1].epoch_utc,
        duration_seconds=365.25 * 86400.0,
        sample_count=366,
        duration_type=IntervalDurationType.SAMPLED_ESTIMATE,
    )

    provenance = SimulationProvenance(
        terrain_dataset_id="HAWORTH_CRATER_FLOOR_CONTROL",
        terrain_crs="IAU_2015:30100",
        calculation_method="CONTROL_PSR_EVALUATION",
    )

    temporal_res = TemporalIlluminationResult(
        observer_lat_deg=-87.4,
        observer_lon_deg=-5.1,
        start_utc=samples[0].epoch_utc,
        end_utc=samples[-1].epoch_utc,
        step_seconds=86400.0,
        total_duration_seconds=365.25 * 86400.0,
        sample_count=366,
        valid_sample_count=366,
        illuminated_sample_count=0,
        shadowed_sample_count=366,
        unknown_sample_count=0,
        transitions_count=0,
        illumination_percentage=0.0,
        shadow_percentage=100.0,
        longest_continuous_daylight=None,
        longest_continuous_darkness=dark_interval,
        coverage_fraction=1.0,
        samples=tuple(samples),
        provenance=provenance,
    )

    analyzer = PsrCandidateAnalyzer()
    psr_res: PsrAnalysisResult = analyzer.analyze(temporal_res)

    assert psr_res.classification == PsrClassification.CANDIDATE_PSR_ANNUAL_CYCLE
    assert psr_res.is_psr_candidate is True
    assert psr_res.shadow_persistence_pct == 100.0
    assert psr_res.longest_darkness_seconds >= 365.25 * 86400.0
    assert "Meets criteria for Candidate PSR under annual solar elevation cycle" in (
        psr_res.classification_rationale
    )
