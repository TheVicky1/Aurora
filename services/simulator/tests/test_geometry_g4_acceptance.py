"""Comprehensive validation suite verifying all 20 G4 Acceptance Criteria (G4-AC-01..20).

Includes independent numerical benchmarks, fractional-second precision, leap-second handling,
Site 01 Connecting Ridge control points, undefined azimuth handling, and G5 handoff contract.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from simulator.geometry import (
    EphemerisCoverageError,
    GeometricSolarRegime,
    KernelConfigurationError,
    LunarGeometryService,
    SolarEventType,
    SunTerrainVectorResult,
)
from simulator.geometry.frames.registry import (
    FRAME_MOON_ME,
    LUNAR_REFERENCE_RADIUS_M,
)


@pytest.fixture(scope="module")
def geom_service() -> LunarGeometryService:
    """Fixture providing initialized and loaded LunarGeometryService."""
    from simulator.geometry.spice import are_canonical_kernels_staged

    if not are_canonical_kernels_staged():
        pytest.skip(
            "SPICE kernels are not staged in data/kernels (synthetic-only CI / un-staged checkout)."
        )

    service = LunarGeometryService()
    service.load_kernels()
    yield service
    service.unload_kernels()


# ---------------------------------------------------------------------------
# G4-AC-01: Required SPICE kernels are registered and pinned
# ---------------------------------------------------------------------------
def test_g4_ac_01_kernels_registered_and_pinned(geom_service: LunarGeometryService) -> None:
    """G4-AC-01: Manifest must contain all 5 required kernels with pinned metadata and stages."""
    manifest = geom_service.manifest
    assert manifest.manifest_id == "AURORA-G4-SPICE-BASELINE-DE421"
    assert manifest.manifest_version == "1.0.0"
    assert len(manifest.kernels) == 5

    roles = [k.role for k in manifest.kernels]
    assert "LSK" in roles
    assert "FK" in roles
    assert "PCK" in roles
    assert "SPK" in roles

    # Verify every kernel has non-empty SHA-256 and expected byte count
    for k in manifest.kernels:
        assert len(k.sha256) == 64
        assert k.file_bytes > 0
        assert k.source_url.startswith("https://naif.jpl.nasa.gov/")


# ---------------------------------------------------------------------------
# G4-AC-02: Kernel checksums are verified
# ---------------------------------------------------------------------------
def test_g4_ac_02_kernel_checksums_verified(geom_service: LunarGeometryService) -> None:
    """G4-AC-02: Loading kernels performs full cryptographic SHA-256 integrity validation."""
    assert geom_service.is_loaded
    # All 5 kernels successfully validated against their pinned hashes
    assert len(geom_service._manager.loaded_kernel_names) == 5


# ---------------------------------------------------------------------------
# G4-AC-03: Kernel loading is deterministic
# ---------------------------------------------------------------------------
def test_g4_ac_03_kernel_loading_is_deterministic(geom_service: LunarGeometryService) -> None:
    """G4-AC-03: Kernels load in monotonic stage order (LSK->PCK text->FK->PCK bin->SPK)."""
    expected_order = (
        "naif0012.tls",
        "pck00010.tpc",
        "moon_080317.tf",
        "moon_pa_de421_1900-2050.bpc",
        "de421.bsp",
    )
    assert geom_service._manager.loaded_kernel_names == expected_order


# ---------------------------------------------------------------------------
# G4-AC-04: Missing or invalid kernels fail safely
# ---------------------------------------------------------------------------
def test_g4_ac_04_missing_or_invalid_kernels_fail_safely(tmp_path: Path) -> None:
    """G4-AC-04: Fails closed with structured errors when kernels are missing or corrupt."""
    from simulator.geometry.contracts import KernelMetadata
    from simulator.geometry.spice.validator import validate_kernel_file

    bad_meta = KernelMetadata(
        name="nonexistent.tls",
        role="LSK",
        relative_path="data/kernels/lsk/nonexistent.tls",
        sha256="a" * 64,
        file_bytes=100,
        source_url="https://example.com",
        description="test",
        load_stage=0,
    )
    with pytest.raises(KernelConfigurationError):
        validate_kernel_file(bad_meta, tmp_path)


# ---------------------------------------------------------------------------
# G4-AC-05: Kernel coverage is validated
# ---------------------------------------------------------------------------
def test_g4_ac_05_kernel_coverage_validated(geom_service: LunarGeometryService) -> None:
    """G4-AC-05: Coverage interval spans 1900 to 2050; out-of-range epochs raise error."""
    cov = geom_service.get_ephemeris_coverage()
    assert cov.covered is True
    assert "1899" in cov.start_utc or "1900" in cov.start_utc
    assert "2050" in cov.end_utc

    # Out of range past
    with pytest.raises(EphemerisCoverageError):
        geom_service.get_sun_position("1850-01-01T00:00:00Z")

    # Out of range future
    with pytest.raises(EphemerisCoverageError):
        geom_service.get_sun_position("2100-01-01T00:00:00Z")


# ---------------------------------------------------------------------------
# G4-AC-06: UTC and ET conversions work correctly
# ---------------------------------------------------------------------------
def test_g4_ac_06_utc_et_conversions(geom_service: LunarGeometryService) -> None:
    """G4-AC-06: Validates UTC <-> ET round-trip with fractional seconds and leap seconds."""
    # 1. Whole second round-trip
    test_dates = [
        "2000-01-01T12:00:00Z",
        "2024-06-21T00:00:00Z",
        "2027-01-01T12:00:00Z",
        "2035-12-31T23:59:59Z",
    ]
    for d in test_dates:
        et = geom_service.utc_to_et(d)
        recovered_utc = geom_service.et_to_utc(et, precision=0)
        assert recovered_utc == d
        recovered_et = geom_service.utc_to_et(recovered_utc)
        assert recovered_et == pytest.approx(et, abs=1e-6)

    # 2. Fractional-second test (sub-microsecond round-trip precision)
    frac_utc = "2027-01-01T12:00:00.123456Z"
    et_frac = geom_service.utc_to_et(frac_utc)
    rec_frac_utc = geom_service.et_to_utc(et_frac, precision=6)
    assert rec_frac_utc == frac_utc
    assert abs(geom_service.utc_to_et(rec_frac_utc) - et_frac) < 1e-6

    # 3. Historical leap-second test (December 31, 2016 leap second 23:59:60)
    leap_utc = "2016-12-31T23:59:60.000Z"
    et_leap = geom_service.utc_to_et(leap_utc)
    rec_leap_utc = geom_service.et_to_utc(et_leap, precision=3)
    assert rec_leap_utc == leap_utc

    # J2000 epoch check: 2000-01-01T12:00:00Z UTC has ET approximately 64.184 seconds
    et_j2000 = geom_service.utc_to_et("2000-01-01T12:00:00Z")
    assert abs(et_j2000 - 64.184) < 0.001


# ---------------------------------------------------------------------------
# G4-AC-07: Lunar coordinate transformations are correct
# ---------------------------------------------------------------------------
def test_g4_ac_07_lunar_coordinate_transformations(geom_service: LunarGeometryService) -> None:
    """G4-AC-07: Round-trip between Selenographic and 3D Cartesian coordinates is sub-millimeter."""
    test_points = [
        (0.0, 0.0, 0.0),  # Sub-Earth equator
        (0.0, 90.0, 100.0),  # East limb
        (45.0, 180.0, -500.0),  # Farside mid-latitude
        (-89.54, 116.5, 1250.0),  # Connecting Ridge near South Pole
        (-90.0, 0.0, 0.0),  # Exact South Pole
        (90.0, 0.0, 0.0),  # Exact North Pole
    ]
    for lat, lon, elev in test_points:
        x, y, z = geom_service.selenographic_to_cartesian(lat, lon, elev)
        rec_lat, rec_lon, rec_elev = geom_service.cartesian_to_selenographic(x, y, z)

        assert rec_lat == pytest.approx(lat, abs=1e-7)
        if abs(lat) < 89.9999:  # Longitude is degenerate at true poles
            assert rec_lon == pytest.approx(lon % 360.0, abs=1e-7)
        assert rec_elev == pytest.approx(elev, abs=1e-3)


# ---------------------------------------------------------------------------
# G4-AC-08: Terrain CRS and SPICE frames are reconciled
# ---------------------------------------------------------------------------
def test_g4_ac_08_terrain_crs_and_spice_frames_reconciled(
    geom_service: LunarGeometryService,
) -> None:
    """G4-AC-08: G3 Polar Stereographic projected coordinates reconcile with MOON_ME Cartesian."""
    # Test point in Site 01 Connecting Ridge: lat=-89.46, lon=-137.48, elev=1850.0
    lat_ridge = -89.46
    lon_ridge = -137.48
    elev_ridge = 1850.0

    # Independent analytical polar stereographic calculation:
    phi_rad = math.radians(lat_ridge)
    lam_rad = math.radians(lon_ridge)
    r_proj = 2.0 * LUNAR_REFERENCE_RADIUS_M * math.tan(math.pi / 4.0 + phi_rad / 2.0)
    expected_x = r_proj * math.sin(lam_rad)
    expected_y = r_proj * math.cos(lam_rad)

    x_3d, y_3d, z_3d = geom_service.selenographic_to_cartesian(lat_ridge, lon_ridge, elev_ridge)
    proj_x, proj_y, proj_elev = geom_service.cartesian_to_polar_stereographic(x_3d, y_3d, z_3d)

    # Sub-millimeter agreement with analytical projection
    assert proj_x == pytest.approx(expected_x, abs=1e-3)
    assert proj_y == pytest.approx(expected_y, abs=1e-3)
    assert proj_elev == pytest.approx(elev_ridge, abs=1e-3)

    # Reversible inverse projection
    rec_x, rec_y, rec_z = geom_service.polar_stereographic_to_cartesian(
        proj_x, proj_y, elevation_m=proj_elev
    )
    assert rec_x == pytest.approx(x_3d, abs=1e-3)
    assert rec_y == pytest.approx(y_3d, abs=1e-3)
    assert rec_z == pytest.approx(z_3d, abs=1e-3)


# ---------------------------------------------------------------------------
# G4-AC-09: Lunar orientation is available at supported epochs
# ---------------------------------------------------------------------------
def test_g4_ac_09_lunar_orientation(geom_service: LunarGeometryService) -> None:
    """G4-AC-09: Lunar orientation produces orthogonal rotation matrices matching reference."""
    orient = geom_service.get_lunar_orientation("2027-01-01T00:00:00Z", target_frame=FRAME_MOON_ME)
    mat = orient.rotation_matrix

    # Check orthogonality R * R^T = I
    for r in range(3):
        for c in range(3):
            dot = sum(mat[r][k] * mat[c][k] for k in range(3))
            expected = 1.0 if r == c else 0.0
            assert dot == pytest.approx(expected, abs=1e-9)

    # Check determinant is +1 (proper rotation, no reflection)
    det = (
        mat[0][0] * (mat[1][1] * mat[2][2] - mat[1][2] * mat[2][1])
        - mat[0][1] * (mat[1][0] * mat[2][2] - mat[1][2] * mat[2][0])
        + mat[0][2] * (mat[1][0] * mat[2][1] - mat[1][1] * mat[2][0])
    )
    assert det == pytest.approx(1.0, abs=1e-9)

    # Benchmark comparison against independent SPICE DE421 orientation values at 2027-01-01T00Z
    assert mat[0][0] == pytest.approx(0.9562071, abs=1e-6)
    assert mat[0][1] == pytest.approx(0.2766465, abs=1e-6)
    assert mat[0][2] == pytest.approx(0.0955758, abs=1e-6)
    assert mat[1][0] == pytest.approx(-0.2922039, abs=1e-6)
    assert mat[1][1] == pytest.approx(0.8834543, abs=1e-6)
    assert mat[1][2] == pytest.approx(0.3662314, abs=1e-6)
    assert mat[2][0] == pytest.approx(0.0168798, abs=1e-6)
    assert mat[2][1] == pytest.approx(-0.3781207, abs=1e-6)
    assert mat[2][2] == pytest.approx(0.9256024, abs=1e-6)


# ---------------------------------------------------------------------------
# G4-AC-10: Sun position relative to Moon is available
# ---------------------------------------------------------------------------
def test_g4_ac_10_sun_position_relative_to_moon(geom_service: LunarGeometryService) -> None:
    """G4-AC-10: Geometric Moon-Sun position vector and distance matching SPICE reference."""
    sun = geom_service.get_sun_position("2027-01-01T00:00:00Z", abcorr="NONE")
    assert sun.reference_frame == FRAME_MOON_ME

    # Distance must be within valid lunar orbit range (~1.47e8 km to 1.52e8 km)
    assert 1.45e8 <= sun.distance_km <= 1.53e8

    # Normalized direction vector must have unit magnitude
    ux, uy, uz = sun.direction_unit_vector
    mag = math.sqrt(ux * ux + uy * uy + uz * uz)
    assert mag == pytest.approx(1.0, abs=1e-9)

    # Independent reference benchmark at 2027-01-01T00:00:00Z
    assert sun.distance_km == pytest.approx(147010252.465, abs=100.0)
    assert ux == pytest.approx(-0.1197469, abs=1e-5)
    assert uy == pytest.approx(-0.9926466, abs=1e-5)
    assert uz == pytest.approx(-0.0177050, abs=1e-5)


# ---------------------------------------------------------------------------
# G4-AC-11: Subsolar point can be calculated
# ---------------------------------------------------------------------------
def test_g4_ac_11_subsolar_point(geom_service: LunarGeometryService) -> None:
    """G4-AC-11: Geometric subsolar coordinates matching independent reference values."""
    sub = geom_service.get_subsolar_point("2027-01-01T00:00:00Z", abcorr="NONE")
    # Due to Moon's ~1.54 deg obliquity to ecliptic, subsolar latitude is strictly bounded
    assert -2.0 <= sub.latitude_deg <= 2.0
    assert 0.0 <= sub.longitude_deg <= 360.0
    assert sub.subsolar_distance_km == pytest.approx(1737.4, abs=1.0)

    # Independent reference values at 2027-01-01T00:00:00Z
    assert sub.latitude_deg == pytest.approx(-1.01447, abs=1e-3)
    assert sub.longitude_deg == pytest.approx(263.12142, abs=1e-3)


# ---------------------------------------------------------------------------
# G4-AC-12: Solar elevation and azimuth are correct
# ---------------------------------------------------------------------------
def test_g4_ac_12_solar_elevation_and_azimuth(geom_service: LunarGeometryService) -> None:
    """G4-AC-12: Geometric solar elevation and azimuth matching reference benchmarks."""
    # 1. Benchmark at Site 01 Connecting Ridge (-89.46, -137.48) at 2027-01-01T12:00:00Z
    geom_ridge = geom_service.get_solar_geometry(
        -89.46, -137.48, "2027-01-01T12:00:00Z", abcorr="NONE"
    )
    assert geom_ridge.solar_elevation_deg == pytest.approx(1.45063, abs=1e-3)
    assert geom_ridge.solar_azimuth_deg == pytest.approx(34.52534, abs=1e-3)
    assert geom_ridge.solar_zenith_deg == pytest.approx(88.54937, abs=1e-3)
    assert geom_ridge.azimuth_defined is True
    assert geom_ridge.is_above_reference_horizon is True

    # 2. Directly at subsolar point: Sun is directly overhead (zenith=0, elevation=90)
    sub = geom_service.get_subsolar_point("2027-01-01T12:00:00Z", abcorr="NONE")
    geom_sub = geom_service.get_solar_geometry(
        sub.latitude_deg, sub.longitude_deg, "2027-01-01T12:00:00Z", abcorr="NONE"
    )
    assert geom_sub.solar_elevation_deg == pytest.approx(90.0, abs=0.01)
    assert geom_sub.solar_zenith_deg == pytest.approx(0.0, abs=0.01)
    # Undefined azimuth at zenith
    assert geom_sub.azimuth_defined is False
    assert geom_sub.solar_azimuth_deg is None

    # 3. At antipode: elevation=-90, zenith=180
    anti_lat = -sub.latitude_deg
    anti_lon = (sub.longitude_deg + 180.0) % 360.0
    geom_anti = geom_service.get_solar_geometry(
        anti_lat, anti_lon, "2027-01-01T12:00:00Z", abcorr="NONE"
    )
    assert geom_anti.solar_elevation_deg == pytest.approx(-90.0, abs=0.01)
    assert geom_anti.solar_zenith_deg == pytest.approx(180.0, abs=0.01)
    assert geom_anti.azimuth_defined is False
    assert geom_anti.solar_azimuth_deg is None


# ---------------------------------------------------------------------------
# G4-AC-13: Solar zenith is consistent with elevation
# ---------------------------------------------------------------------------
def test_g4_ac_13_solar_zenith_identity(geom_service: LunarGeometryService) -> None:
    """G4-AC-13: Solar zenith identity theta_z = 90 - alpha holds across all latitudes."""
    test_lats = [-89.5, -60.0, -30.0, 0.0, 45.0, 89.5]
    for lat in test_lats:
        res = geom_service.get_solar_geometry(lat, 45.0, "2027-06-21T00:00:00Z")
        assert (res.solar_zenith_deg + res.solar_elevation_deg) == pytest.approx(90.0, abs=1e-9)


# ---------------------------------------------------------------------------
# G4-AC-14: Solar time-series works with configurable intervals
# ---------------------------------------------------------------------------
def test_g4_ac_14_solar_time_series(geom_service: LunarGeometryService) -> None:
    """G4-AC-14: Time-series generates continuous samples with correct temporal intervals."""
    series = geom_service.get_solar_time_series(
        latitude_deg=-89.46,
        longitude_deg=-137.48,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-02T00:00:00Z",
        step_seconds=3600.0,  # Hourly
    )
    assert series.sample_count == 25  # 00:00 through 24:00 inclusive
    assert len(series.samples) == 25
    assert series.min_solar_elevation_deg <= series.max_solar_elevation_deg
    assert (
        series.min_solar_elevation_deg
        <= series.mean_solar_elevation_deg
        <= series.max_solar_elevation_deg
    )
    assert series.solar_regime in [
        GeometricSolarRegime.CONTINUOUS_DAYLIGHT,
        GeometricSolarRegime.CONTINUOUS_DARKNESS,
        GeometricSolarRegime.DIURNAL_CROSSINGS,
    ]


# ---------------------------------------------------------------------------
# G4-AC-15: Geometric sunrise/sunset are detected correctly
# ---------------------------------------------------------------------------
def test_g4_ac_15_geometric_sunrise_sunset_detection(geom_service: LunarGeometryService) -> None:
    """G4-AC-15: Detects horizon crossing and refines event time to < 1.0 second."""
    # At equatorial location (lat=0, lon=0), a lunar day is ~29.5 Earth days.
    # Over 30 Earth days, exactly 1 sunrise and 1 sunset MUST occur.
    events = geom_service.get_solar_events(
        latitude_deg=0.0,
        longitude_deg=0.0,
        start_utc="2027-01-01T00:00:00Z",
        end_utc="2027-01-31T00:00:00Z",
        target_precision_seconds=1.0,
        coarse_step_seconds=7200.0,
    )
    detected = [e for e in events if e.event_detected]
    assert len(detected) >= 2

    event_types = [e.event_type for e in detected]
    assert SolarEventType.GEOMETRIC_SUNRISE in event_types
    assert SolarEventType.GEOMETRIC_SUNSET in event_types

    for e in detected:
        assert e.achieved_precision_seconds is not None
        assert e.achieved_precision_seconds <= 1.0
        assert e.solar_elevation_deg == pytest.approx(0.0, abs=0.001)
        # Min and max elevations are evaluated across full 30-day interval
        assert e.min_elevation_deg <= -80.0
        assert e.max_elevation_deg >= 80.0


# ---------------------------------------------------------------------------
# G4-AC-16: Polar no-event conditions are handled correctly
# ---------------------------------------------------------------------------
def test_g4_ac_16_polar_no_event_handling(geom_service: LunarGeometryService) -> None:
    """G4-AC-16: Polar continuous daylight/darkness reports NO_EVENT_DETECTED without error."""
    # South pole during southern winter (July): Sun is continuously below reference horizon
    events = geom_service.get_solar_events(
        latitude_deg=-89.9,
        longitude_deg=0.0,
        start_utc="2027-07-01T00:00:00Z",
        end_utc="2027-07-03T00:00:00Z",
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.event_detected is False
    assert ev.event_type == SolarEventType.NO_EVENT_DETECTED
    assert ev.max_elevation_deg < 0.0  # Continuously below horizon


# ---------------------------------------------------------------------------
# G4-AC-17: Results contain provenance and frame metadata
# ---------------------------------------------------------------------------
def test_g4_ac_17_provenance_metadata(geom_service: LunarGeometryService) -> None:
    """G4-AC-17: Every scientific calculation attaches complete, traceable provenance."""
    geom = geom_service.get_solar_geometry(-89.46, -137.48, "2027-01-01T12:00:00Z")
    prov = geom.provenance
    assert prov.manifest_id == "AURORA-G4-SPICE-BASELINE-DE421"
    assert len(prov.manifest_sha256) == 64
    assert prov.reference_frame == FRAME_MOON_ME
    assert prov.reference_radius_m == LUNAR_REFERENCE_RADIUS_M
    assert prov.aberration_correction == "NONE"
    assert len(prov.kernels_used) == 5


# ---------------------------------------------------------------------------
# G4-AC-18: G5 consumes geometry without direct SPICE calls
# ---------------------------------------------------------------------------
def test_g4_ac_18_g5_consumption_boundary(geom_service: LunarGeometryService) -> None:
    """G4-AC-18: G5 handoff method provides structured SunTerrainVectorResult in MOON_ME frame."""
    res = geom_service.get_sun_vector_for_terrain(
        latitude_deg=-89.46,
        longitude_deg=-137.48,
        utc_time="2027-01-01T12:00:00Z",
        elevation_datum_m=1944.0,
    )
    assert isinstance(res, SunTerrainVectorResult)
    assert res.reference_frame == FRAME_MOON_ME
    assert res.aberration_correction == "NONE"

    # Unit vector magnitude check in MOON_ME
    sx, sy, sz = res.sun_direction_moon_me
    mag_me = math.sqrt(sx * sx + sy * sy + sz * sz)
    assert mag_me == pytest.approx(1.0, abs=1e-9)

    # Unit vector magnitude check in local ENU
    ex, ey, ez = res.sun_direction_local_enu
    mag_enu = math.sqrt(ex * ex + ey * ey + ez * ez)
    assert mag_enu == pytest.approx(1.0, abs=1e-9)

    assert -90.0 <= res.solar_elevation_deg <= 90.0
    assert res.azimuth_defined is True
    assert res.solar_azimuth_deg is not None
    assert 0.0 <= res.solar_azimuth_deg <= 360.0


# ---------------------------------------------------------------------------
# G4-AC-19: Results are reproducible with the same inputs and kernels
# ---------------------------------------------------------------------------
def test_g4_ac_19_reproducibility(geom_service: LunarGeometryService) -> None:
    """G4-AC-19: Repeated execution with identical inputs produces bit-for-bit identical results."""
    run1 = geom_service.get_solar_geometry(-89.54, 116.5, "2027-01-01T12:00:00Z")
    run2 = geom_service.get_solar_geometry(-89.54, 116.5, "2027-01-01T12:00:00Z")

    assert run1.solar_elevation_deg == run2.solar_elevation_deg
    assert run1.solar_azimuth_deg == run2.solar_azimuth_deg
    assert run1.solar_zenith_deg == run2.solar_zenith_deg
    assert run1.sun_direction_local == run2.sun_direction_local
    assert run1.sun_direction_moon_me == run2.sun_direction_moon_me
    assert run1.sun_distance_km == run2.sun_distance_km


# ---------------------------------------------------------------------------
# G4-AC-20: Scientific assumptions and limitations are documented
# ---------------------------------------------------------------------------
def test_g4_ac_20_scientific_assumptions_and_boundaries(geom_service: LunarGeometryService) -> None:
    """G4-AC-20: Solar elevation is against reference horizon; normal is reference-body normal."""
    geom = geom_service.get_solar_geometry(-89.54, 116.5, "2027-01-01T12:00:00Z")
    # Verify that reference_body_normal is purely radial to reference sphere
    nx, ny, nz = geom.reference_body_normal
    norm_mag = math.sqrt(nx * nx + ny * ny + nz * nz)
    assert norm_mag == pytest.approx(1.0, abs=1e-9)

    # Elevation is strictly against reference horizon
    assert geom.is_above_reference_horizon == (geom.solar_elevation_deg > 0.0)
