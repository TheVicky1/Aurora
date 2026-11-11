"""Workstream A verification for lunar datum, radial zenith, rays, and Polar Stereographic CRS."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import Affine, from_origin

from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState, PixelRegistration
from simulator.geodesy import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
    LUNAR_REFERENCE_RADIUS_M,
    GeodesyError,
    LunarFrameKind,
    PixelGridGeometry,
    ProvisionalCrsStatus,
    bearing_deg_sphere,
    canonical_south_pole_crs,
    canonical_south_pole_proj4,
    cartesian_me_to_planetocentric,
    compare_analytical_vs_proj,
    crs_is_compatible_with_south_pole_me,
    forward_polar_stereographic,
    independent_polar_stereographic_check,
    inverse_polar_stereographic,
    normalize_longitude_east_deg,
    observer_body_fixed_state,
    parse_lunar_polar_stereographic_crs,
    planetocentric_to_cartesian_me_m,
    radial_zenith_unit_vector,
    ray_point_on_sphere,
    spherical_separation_rad,
    variant_b_standard_parallel_to_k0,
    verify_declared_raster_bounds_against_projection,
)
from simulator.geodesy.datum import DatumValidationError
from simulator.horizon.engine import HorizonEngine, HorizonRequestError, apparent_elevation_deg
from simulator.horizon.models import (
    HorizonRequest,
    RaySupportInterval,
    TerrainRaySample,
    TerrainRaySupport,
)


def test_longitude_east_normalization_uses_half_open_domain() -> None:
    assert normalize_longitude_east_deg(-180.0) == 180.0
    assert normalize_longitude_east_deg(180.0) == 180.0
    assert normalize_longitude_east_deg(270.0) == -90.0
    assert normalize_longitude_east_deg(360.0) == 0.0
    assert normalize_longitude_east_deg(-0.0) == 0.0
    with pytest.raises(DatumValidationError):
        normalize_longitude_east_deg(float("nan"))


def test_radial_zenith_and_observer_body_fixed_handoff_separation() -> None:
    coord = LunarCoordinate(latitude_deg=-89.5, longitude_deg=90.0, elevation_datum_m=-3200.0)
    state = observer_body_fixed_state(coord, observer_height_m=2.5)
    assert state.frame == "MOON_ME"
    assert state.naif_body_id == 301
    assert state.naif_frame_id == 31006
    assert state.mast_direction_convention == "RADIAL_ZENITH_U_HAT"
    assert state.status == "PROVISIONAL_G3_HANDOFF"
    assert state.terrain_elevation_datum_m == -3200.0
    assert state.observer_height_m == 2.5
    assert state.radial_distance_m == pytest.approx(LUNAR_REFERENCE_RADIUS_M - 3200.0 + 2.5)
    ux, uy, uz = radial_zenith_unit_vector(-89.5, 90.0)
    assert math.hypot(math.hypot(ux, uy), uz) == pytest.approx(1.0, abs=1e-15)
    assert "n_hat_surface" in state.surface_normal_note

    x_m, y_m, z_m = planetocentric_to_cartesian_me_m(-89.5, 180.0, -4500.0)
    lat_back, lon_back, elev_back = cartesian_me_to_planetocentric(x_m, y_m, z_m)
    assert lat_back == pytest.approx(-89.5, abs=1e-12)
    assert lon_back == pytest.approx(180.0, abs=1e-12)
    assert elev_back == pytest.approx(-4500.0, abs=1e-9)


def test_signed_horizon_allows_negative_lunar_craters_without_global_clamp() -> None:
    obs = LunarCoordinate(latitude_deg=-89.9, longitude_deg=0.0, elevation_datum_m=-4200.0)
    far_crater = LunarCoordinate(latitude_deg=-89.5, longitude_deg=0.0, elevation_datum_m=-12_500.0)

    class _SignedProvider:
        def samples_for_ray(self, observer, azimuth_deg, maximum_distance_m, sampling_interval_m):
            lat, lon = ray_point_on_sphere(
                observer.latitude_deg, observer.longitude_deg, azimuth_deg, maximum_distance_m
            )
            return TerrainRaySupport(
                samples=(
                    TerrainRaySample(
                        distance_m=maximum_distance_m,
                        coordinate=LunarCoordinate(
                            latitude_deg=lat, longitude_deg=lon, elevation_datum_m=-2100.0
                        ),
                        source_id="signed-fixture",
                        native_resolution_m=5.0,
                    ),
                ),
                coverage=CoverageState.COMPLETE,
                evaluated_distance_m=maximum_distance_m,
                support_intervals=(RaySupportInterval(0.0, maximum_distance_m, "signed-fixture"),),
            )

    sep = spherical_separation_rad(
        obs.latitude_deg, obs.longitude_deg, far_crater.latitude_deg, far_crater.longitude_deg
    )
    angle = apparent_elevation_deg(-4200.0 + 2.0, -12_500.0, sep)
    assert math.isfinite(angle) and angle < 0.0

    profile = HorizonEngine(_SignedProvider()).calculate(
        HorizonRequest(
            observer=obs,
            observer_height_m=2.0,
            azimuths_deg=(0.0,),
            maximum_distance_m=500.0,
            sampling_interval_m=500.0,
        )
    )
    assert profile.directions[0].coverage == CoverageState.COMPLETE
    assert profile.directions[0].controlling_elevation_m == pytest.approx(-2100.0)
    assert profile.directions[0].horizon_angle_deg is not None
    assert profile.directions[0].horizon_angle_deg > 0.0

    with pytest.raises(HorizonRequestError, match="physical radius"):
        apparent_elevation_deg(-1_737_400.0, 0.0, sep)


def test_provisional_south_pole_stereographic_matches_proj_and_axes() -> None:
    proj4 = canonical_south_pole_proj4()
    assert "+k=1" in proj4 and "+lat_ts=" not in proj4
    assert canonical_south_pole_crs() == CRS.from_proj4(proj4)
    assert CANONICAL_SOUTH_POLE_STERE_SPEC.provisional is True
    assert CANONICAL_SOUTH_POLE_STERE_SPEC.status is ProvisionalCrsStatus.PROVISIONAL_VARIANT_A

    # Check axis semantics: 0E -> +Y Northing, +90E -> +X Easting, 180 -> -Y, -90E -> -X
    x0, y0 = forward_polar_stereographic(-89.0, 0.0)
    x90, y90 = forward_polar_stereographic(-89.0, 90.0)
    x180, y180 = forward_polar_stereographic(-89.0, 180.0)
    assert abs(x0) < 1e-9 and y0 > 0.0
    assert x90 > 0.0 and abs(y90) < 1e-9
    assert abs(x180) < 1e-9 and y180 == pytest.approx(-y0, rel=1e-12)

    # Pole singularity safety
    px, py = forward_polar_stereographic(-90.0, 137.0)
    assert px == 0.0 and py == 0.0
    plat, plon = inverse_polar_stereographic(0.0, 0.0)
    assert plat == -90.0 and plon == 0.0

    summary = compare_analytical_vs_proj(
        (
            (-90.0, 0.0),
            (-89.5, 0.0),
            (-89.5, 90.0),
            (-89.5, 180.0),
            (-89.5, -90.0),
            (-85.0, 42.25),
            (-80.123, -179.999),
        )
    )
    assert summary.provisional is True
    assert summary.max_forward_error_m < 1e-6
    assert summary.max_inverse_latitude_error_deg < 1e-9
    assert summary.max_inverse_longitude_error_deg < 1e-9


def test_variant_b_and_legacy_crs_parsing_and_moon_pa_or_earth_rejection() -> None:
    variant_b = parse_lunar_polar_stereographic_crs(
        "+proj=stere +lat_0=-90 +lon_0=0 +lat_ts=-70 +x_0=0 +y_0=0 +R=1737400 +units=m +no_defs"
    )
    assert variant_b.variant == "VARIANT_B_CONVERTED"
    assert variant_b.scale_factor_k0 == pytest.approx(
        variant_b_standard_parallel_to_k0(-70.0, -90.0), rel=1e-12
    )
    assert "+k=" in variant_b.proj4 and "+lat_ts=" not in variant_b.proj4

    legacy_b90 = parse_lunar_polar_stereographic_crs(
        "+proj=stere +lat_0=-90 +lon_0=0 +lat_ts=-90 +x_0=0 +y_0=0 +R=1737400 +units=m +no_defs"
    )
    assert legacy_b90.scale_factor_k0 == pytest.approx(1.0, abs=1e-12)
    assert not crs_is_compatible_with_south_pole_me(legacy_b90.to_rasterio_crs())
    assert crs_is_compatible_with_south_pole_me(
        legacy_b90.to_rasterio_crs(), allow_unspecified_lunar=True
    )

    for bad in (
        "EPSG:3032",
        "EPSG:4326",
        "+proj=stere +lat_0=-90 +lon_0=0 +k=1 +x_0=0 +y_0=0 +R=1737400 +units=km +no_defs",
        (
            "+proj=stere +lat_0=-90 +lon_0=0 +k=1 +x_0=0 +y_0=0 "
            "+a=1737400 +b=1735000 +units=m +no_defs"
        ),
    ):
        with pytest.raises(GeodesyError):
            parse_lunar_polar_stereographic_crs(bad)

    moon_pa_wkt = (
        'PROJCRS["Moon_PA_Stere",'
        'BASEGEOGCRS["MOON_PA",DATUM["MOON_PA",'
        'ELLIPSOID["Sphere",1737400,0,LENGTHUNIT["metre",1]]]],'
        'CONVERSION["Polar Stereographic (variant A)",'
        'METHOD["Polar Stereographic (variant A)",ID["EPSG",9810]],'
        'PARAMETER["Latitude of natural origin",-90],'
        'PARAMETER["Longitude of natural origin",0],'
        'PARAMETER["Scale factor at natural origin",1],'
        'PARAMETER["False easting",0],'
        'PARAMETER["False northing",0]],'
        'CS[Cartesian,2],AXIS["E",east],AXIS["N",north],LENGTHUNIT["metre",1]]'
    )
    with pytest.raises(GeodesyError, match="MOON_PA"):
        parse_lunar_polar_stereographic_crs(moon_pa_wkt)
    parsed_pa = parse_lunar_polar_stereographic_crs(
        moon_pa_wkt, require_moon_me_or_spherical_moon=False
    )
    assert parsed_pa.frame_kind is LunarFrameKind.MOON_PA


def test_pixel_grid_geometry_handles_area_vs_center_tiepoint_explicitly(tmp_path: Path) -> None:
    transform = from_origin(-100.0, 100.0, 20.0, 20.0)
    area_grid = PixelGridGeometry(transform, 10, 10, PixelRegistration.AREA)
    assert area_grid.projected_to_pixel_index(-100.0, 99.9) == (0, 0)
    assert area_grid.projected_to_pixel_index(100.0, 99.9) is None
    assert area_grid.projected_to_bilinear_grid(-90.0, 90.0) == pytest.approx((0.0, 0.0))

    override_grid = PixelGridGeometry(
        transform, 10, 10, PixelRegistration.POINT, declared_center_tiepoint_override=True
    )
    assert override_grid.projected_to_bilinear_grid(-100.0, 100.0) == pytest.approx((0.0, 0.0))

    with pytest.raises(GeodesyError):
        PixelGridGeometry(
            Affine(20.0, 1.0, -100.0, 0.0, -20.0, 100.0), 10, 10, PixelRegistration.AREA
        )

    tif_path = tmp_path / "control.tif"
    with rasterio.open(
        tif_path,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=1,
        dtype="float32",
        crs=canonical_south_pole_crs(),
        transform=from_origin(-1000.0, 1000.0, 500.0, 500.0),
    ) as ds:
        ds.write(np.zeros((1, 4, 4), dtype="float32"))
    bounds_report = verify_declared_raster_bounds_against_projection(tif_path)
    assert bounds_report["provisional"] is True
    assert bounds_report["control_points_supplied"] is False
    assert bounds_report["evaluation_status"] == "NOT_EVALUATED"
    assert bounds_report["within_tolerance"] is None

    # External corner control points verify bounds explicitly (EMPIRICALLY_MATCHED).
    ul_lat, ul_lon = inverse_polar_stereographic(-1000.0, 1000.0)
    lr_lat, lr_lon = inverse_polar_stereographic(1000.0, -1000.0)
    verified_bounds = verify_declared_raster_bounds_against_projection(
        tif_path, expected_corner_lat_lon=((ul_lat, ul_lon), (lr_lat, lr_lon))
    )
    assert verified_bounds["control_points_supplied"] is True
    assert verified_bounds["evaluation_status"] == "PASS"
    assert verified_bounds["verification_level"] == "EMPIRICALLY_MATCHED"
    assert verified_bounds["within_tolerance"] is True

    shifted_bounds = verify_declared_raster_bounds_against_projection(
        tif_path, expected_corner_lat_lon=((-89.0, 0.0), (lr_lat, lr_lon))
    )
    assert shifted_bounds["within_tolerance"] is False
    assert shifted_bounds["evaluation_status"] == "FAIL"


def test_ray_point_on_sphere_handles_pole_and_antimeridian_smoothly() -> None:
    # From South Pole moving north along 135 deg
    lat_p, lon_p = ray_point_on_sphere(-90.0, 0.0, 135.0, 10_000.0)
    assert lat_p > -90.0
    assert lon_p == pytest.approx(135.0, abs=1e-9)
    assert bearing_deg_sphere(-90.0, 0.0, lat_p, lon_p) == pytest.approx(135.0, abs=1e-6)

    # Crossing South Pole from (-89.9, 0.0) due South (180 deg) past -90 to opposite meridian 180
    cross_lat, cross_lon = ray_point_on_sphere(-89.9, 0.0, 180.0, 10_000.0)
    assert cross_lat > -90.0
    assert cross_lon == pytest.approx(180.0, abs=1e-9)
    assert bearing_deg_sphere(-89.9, 0.0, cross_lat, cross_lon) == pytest.approx(180.0, abs=1e-6)

    # Crossing antimeridian from (-85.0, 179.95) due East (90 deg)
    anti_lat, anti_lon = ray_point_on_sphere(-85.0, 179.95, 90.0, 20_000.0)
    assert -180.0 < anti_lon < 0.0
    assert bearing_deg_sphere(-85.0, 179.95, anti_lat, anti_lon) == pytest.approx(90.0, abs=1e-5)


def test_mean_earth_lunar_wkt_accepted_while_terrestrial_earth_rejected() -> None:
    mean_earth_wkt = (
        'PROJCRS["Moon_South_Pole_Stereographic",'
        'BASEGEOGCRS["Mean Earth",DATUM["Mean Earth",'
        'ELLIPSOID["Sphere",1737400,0,LENGTHUNIT["metre",1]]]],'
        'CONVERSION["Polar Stereographic (variant A)",'
        'METHOD["Polar Stereographic (variant A)",ID["EPSG",9810]],'
        'PARAMETER["Latitude of natural origin",-90],'
        'PARAMETER["Longitude of natural origin",0],'
        'PARAMETER["Scale factor at natural origin",1],'
        'PARAMETER["False easting",0],'
        'PARAMETER["False northing",0]],'
        'CS[Cartesian,2],AXIS["E",east],AXIS["N",north],LENGTHUNIT["metre",1]]'
    )
    parsed_me = parse_lunar_polar_stereographic_crs(mean_earth_wkt)
    assert parsed_me.frame_kind is LunarFrameKind.MOON_ME

    terrestrial_earth_wkt = mean_earth_wkt.replace("Mean Earth", "Earth")
    with pytest.raises(GeodesyError, match="non-lunar"):
        parse_lunar_polar_stereographic_crs(terrestrial_earth_wkt)


def test_validate_lunar_datum_crs_handles_geographic_and_blocks_pa_or_earth() -> None:
    from simulator.geodesy import validate_lunar_datum_crs

    geographic_me = CRS.from_proj4("+proj=longlat +R=1737400 +no_defs")
    assert validate_lunar_datum_crs(geographic_me) is LunarFrameKind.UNSPECIFIED_LUNAR

    with pytest.raises(GeodesyError, match="non-lunar"):
        validate_lunar_datum_crs("EPSG:4326")

    pa_wkt = (
        'GEOGCS["Moon_PA_IAU_2015",'
        'DATUM["Moon_PA",SPHEROID["Moon",1737400,0]],'
        'PRIMEM["Reference_Meridian",0],UNIT["degree",0.0174532925199433]]'
    )
    with pytest.raises(GeodesyError, match="MOON_PA"):
        validate_lunar_datum_crs(pa_wkt, require_moon_me_or_spherical_moon=True)


def test_geodesy_and_data_validation_cold_imports_do_not_cycle() -> None:
    import os
    import subprocess
    import sys

    sim_dir = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(sim_dir / "src")}
    for stmt in ("import simulator.data_validation", "import simulator.geodesy"):
        proc = subprocess.run(
            [sys.executable, "-c", stmt],
            cwd=str(sim_dir),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"{stmt} failed: {proc.stderr}"


def test_independent_conformal_check_and_attested_variant_b_compatibility() -> None:
    ind = independent_polar_stereographic_check(
        ((-90.0, 0.0), (-89.5, 45.0), (-85.0, -135.0), (-80.0, 180.0))
    )
    assert ind["passed"] is True
    assert ind["provisional"] is True
    assert ind["max_radial_error_m"] < 1e-9

    attested_b70_wkt = (
        'PROJCRS["Moon_ME_VariantB70",'
        'BASEGEOGCRS["Mean Earth",DATUM["Mean Earth",'
        'ELLIPSOID["Sphere",1737400,0,LENGTHUNIT["metre",1]]]],'
        'CONVERSION["Polar Stereographic (variant B)",'
        'METHOD["Polar Stereographic (variant B)",ID["EPSG",9829]],'
        'PARAMETER["Latitude of standard parallel",-70],'
        'PARAMETER["Longitude of origin",0],'
        'PARAMETER["False easting",0],'
        'PARAMETER["False northing",0]],'
        'CS[Cartesian,2],AXIS["E",east],AXIS["N",north],LENGTHUNIT["metre",1]]'
    )
    assert crs_is_compatible_with_south_pole_me(attested_b70_wkt, allow_variant_b=True)
    assert not crs_is_compatible_with_south_pole_me(attested_b70_wkt, allow_variant_b=False)
    wrong_radius_wkt = attested_b70_wkt.replace("1737400", "1738100")
    assert not crs_is_compatible_with_south_pole_me(wrong_radius_wkt)
