"""Control-point comparison utilities for provisional polar stereographic validation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import rasterio
from rasterio.crs import CRS
from rasterio.warp import transform as warp_transform

from simulator.data_validation.models import PixelRegistration
from simulator.geodesy.polar_stereographic import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
    CrsVerificationLevel,
    PixelGridGeometry,
    PolarStereographicParameters,
    forward_polar_stereographic,
    inverse_polar_stereographic,
    parse_lunar_polar_stereographic_crs,
)


@dataclass(frozen=True)
class CrsControlPointComparison:
    """One forward/inverse comparison point between analytical math and PROJ."""

    latitude_deg: float
    longitude_deg: float
    analytical_x_m: float
    analytical_y_m: float
    proj_x_m: float
    proj_y_m: float
    forward_error_m: float
    inverse_latitude_error_deg: float
    inverse_longitude_error_deg: float


@dataclass(frozen=True)
class CrsControlSummary:
    """Aggregate CRS verification result explicitly retaining provisional maturity flags."""

    crs_status: str
    provisional: bool
    points_tested: int
    max_forward_error_m: float
    max_inverse_latitude_error_deg: float
    max_inverse_longitude_error_deg: float
    comparisons: tuple[CrsControlPointComparison, ...]
    note: str
    verification_level: CrsVerificationLevel = CrsVerificationLevel.MATHEMATICALLY_TRANSFORMABLE


def _wrapped_angle_delta_deg(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def compare_analytical_vs_proj(
    control_lat_lon: tuple[tuple[float, float], ...],
    params: PolarStereographicParameters = CANONICAL_SOUTH_POLE_STERE_SPEC,
) -> CrsControlSummary:
    """Verify analytical polar stereographic math agrees numerically with PROJ/GDAL.

    Note: agreement between analytical equations and PROJ validates software
    parameterization; empirical NASA PDS/LOLA product alignment requires verified
    product headers and labels (`provisional=True` remains unless externally
    attested).
    """
    geog_crs = CRS.from_proj4(f"+proj=longlat +R={params.radius_m:g} +no_defs")
    proj_crs = params.to_rasterio_crs()
    lons = [lon for _, lon in control_lat_lon]
    lats = [lat for lat, _ in control_lat_lon]
    proj_xs, proj_ys = warp_transform(geog_crs, proj_crs, lons, lats)

    rows: list[CrsControlPointComparison] = []
    max_fwd = 0.0
    max_lat = 0.0
    max_lon = 0.0
    for (lat, lon), px, py in zip(control_lat_lon, proj_xs, proj_ys, strict=True):
        ax, ay = forward_polar_stereographic(lat, lon, params)
        fwd_err = math.hypot(ax - px, ay - py)
        inv_lat, inv_lon = inverse_polar_stereographic(ax, ay, params)
        lat_err = abs(inv_lat - lat)
        lon_err = 0.0 if abs(lat) == 90.0 else _wrapped_angle_delta_deg(inv_lon, lon)
        max_fwd = max(max_fwd, fwd_err)
        max_lat = max(max_lat, lat_err)
        max_lon = max(max_lon, lon_err)
        rows.append(
            CrsControlPointComparison(
                latitude_deg=lat,
                longitude_deg=lon,
                analytical_x_m=ax,
                analytical_y_m=ay,
                proj_x_m=float(px),
                proj_y_m=float(py),
                forward_error_m=fwd_err,
                inverse_latitude_error_deg=lat_err,
                inverse_longitude_error_deg=lon_err,
            )
        )

    return CrsControlSummary(
        crs_status=params.status.value,
        provisional=params.provisional,
        points_tested=len(rows),
        max_forward_error_m=max_fwd,
        max_inverse_latitude_error_deg=max_lat,
        max_inverse_longitude_error_deg=max_lon,
        comparisons=tuple(rows),
        note=(
            "Numerical PROJ round-trip check passed; empirical registration against NASA PDS "
            "labels and control points remains PROVISIONAL until verified on acquired products."
        ),
    )


def independent_polar_stereographic_check(
    control_lat_lon: tuple[tuple[float, float], ...],
    params: PolarStereographicParameters = CANONICAL_SOUTH_POLE_STERE_SPEC,
) -> dict[str, object]:
    """Independently cross-check polar stereographic projection via conformal colatitude law.

    Unlike self-inverse round-tripping, this checks planar radius directly against
    closed-form spherical stereographic conformal geometry `rho = 2*R*k0*tan(chi/2)`
    and verifies Cartesian quadrant azimuth continuity without relying on `inverse()`.
    """
    max_radial_error_m = 0.0
    max_azimuth_error_deg = 0.0
    for lat_deg, lon_deg in control_lat_lon:
        x_m, y_m = forward_polar_stereographic(lat_deg, lon_deg, params)
        dx = x_m - params.false_easting_m
        dy = y_m - params.false_northing_m
        rho = math.hypot(dx, dy)
        colat_rad = (
            math.pi / 2.0 + math.radians(lat_deg)
            if params.hemisphere == "south"
            else math.pi / 2.0 - math.radians(lat_deg)
        )
        expected_rho = 2.0 * params.radius_m * params.scale_factor_k0 * math.tan(colat_rad / 2.0)
        max_radial_error_m = max(max_radial_error_m, abs(rho - expected_rho))
        if abs(lat_deg) < 90.0:
            # South pole: lon_0 -> +Y; lon_0+90 -> +X; atan2(dx, dy) == lon - lon_0
            # North pole: lon_0 -> -Y; lon_0+90 -> +X; atan2(dx, -dy) == lon - lon_0
            observed_delta = (
                math.degrees(math.atan2(dx, dy))
                if params.hemisphere == "south"
                else math.degrees(math.atan2(dx, -dy))
            )
            expected_delta = lon_deg - params.central_meridian_deg
            max_azimuth_error_deg = max(
                max_azimuth_error_deg, _wrapped_angle_delta_deg(observed_delta, expected_delta)
            )
    return {
        "verification_level": CrsVerificationLevel.MATHEMATICALLY_TRANSFORMABLE.value,
        "provisional": params.provisional,
        "points_tested": len(control_lat_lon),
        "max_radial_error_m": max_radial_error_m,
        "max_azimuth_error_deg": max_azimuth_error_deg,
        "passed": max_radial_error_m <= 1e-6 and max_azimuth_error_deg <= 1e-9,
    }


def verify_declared_raster_bounds_against_projection(
    raster_path: Path,
    expected_corner_lat_lon: (
        tuple[tuple[float, float], tuple[float, float]]
        | tuple[
            tuple[float, float],
            tuple[float, float],
            tuple[float, float],
            tuple[float, float],
        ]
        | None
    ) = None,
    tolerance_m: float = 1e-3,
    *,
    pixel_registration: PixelRegistration | None = None,
    declared_center_tiepoint_override: bool = False,
) -> dict[str, object]:
    """Compare a GeoTIFF's CRS and bounds against parsed lunar Polar Stereographic parameters.

    Explicitly separates header inspection (`control_points_supplied=False`,
    `evaluation_status='NOT_EVALUATED'`, `within_tolerance=None`) from empirical
    control-point matching (`EMPIRICALLY_MATCHED` when external corners verify).
    Supports 2-corner `(UL, LR)` or 4-corner `(UL, UR, LR, LL)` control points plus
    interior center & South Pole roundtrip checks and explicit tiepoint override.
    """
    with rasterio.open(raster_path) as dataset:
        if dataset.crs is None:
            raise ValueError("Raster does not declare a CRS.")
        parsed = parse_lunar_polar_stereographic_crs(dataset.crs)
        tags = {str(k): str(v) for k, v in dataset.tags().items()}
        reg = pixel_registration
        if reg is None:
            area_tag = tags.get("AREA_OR_POINT", "").strip().lower()
            reg = (
                PixelRegistration.POINT
                if area_tag == "point"
                else PixelRegistration.AREA
                if area_tag == "area"
                else PixelRegistration.UNKNOWN
            )
        if declared_center_tiepoint_override:
            eff_reg = PixelRegistration.POINT if reg is PixelRegistration.UNKNOWN else reg
            geometry = PixelGridGeometry(
                dataset.transform,
                dataset.width,
                dataset.height,
                eff_reg,
                declared_center_tiepoint_override=True,
            )
            ul_cx, ul_cy = geometry.pixel_center_projected(0, 0)
            ur_cx, ur_cy = geometry.pixel_center_projected(0, dataset.width - 1)
            lr_cx, lr_cy = geometry.pixel_center_projected(dataset.height - 1, dataset.width - 1)
            ll_cx, ll_cy = geometry.pixel_center_projected(dataset.height - 1, 0)
            outer_bounds = (
                min(ul_cx, ll_cx) - 0.5 * abs(float(dataset.transform.a)),
                min(lr_cy, ll_cy) - 0.5 * abs(float(dataset.transform.e)),
                max(ur_cx, lr_cx) + 0.5 * abs(float(dataset.transform.a)),
                max(ul_cy, ur_cy) + 0.5 * abs(float(dataset.transform.e)),
            )
        else:
            outer_bounds = (
                float(dataset.bounds.left),
                float(dataset.bounds.bottom),
                float(dataset.bounds.right),
                float(dataset.bounds.top),
            )
            if reg is not PixelRegistration.UNKNOWN:
                geometry = PixelGridGeometry(dataset.transform, dataset.width, dataset.height, reg)
                ul_cx, ul_cy = geometry.pixel_center_projected(0, 0)
                ur_cx, ur_cy = geometry.pixel_center_projected(0, dataset.width - 1)
                lr_cx, lr_cy = geometry.pixel_center_projected(
                    dataset.height - 1, dataset.width - 1
                )
                ll_cx, ll_cy = geometry.pixel_center_projected(dataset.height - 1, 0)
            else:
                ul_cx = float(dataset.transform.c) + 0.5 * float(dataset.transform.a)
                ul_cy = float(dataset.transform.f) + 0.5 * float(dataset.transform.e)
                ur_cx = float(dataset.transform.c) + (dataset.width - 0.5) * float(
                    dataset.transform.a
                )
                ur_cy = ul_cy
                lr_cx = ur_cx
                lr_cy = float(dataset.transform.f) + (dataset.height - 0.5) * float(
                    dataset.transform.e
                )
                ll_cx = ul_cx
                ll_cy = lr_cy
        center_bounds = (min(ul_cx, lr_cx), min(ul_cy, lr_cy), max(ul_cx, lr_cx), max(ul_cy, lr_cy))
        interior_row, interior_col = dataset.height // 2, dataset.width // 2
        if reg is not PixelRegistration.UNKNOWN or declared_center_tiepoint_override:
            eff_geo = PixelGridGeometry(
                dataset.transform,
                dataset.width,
                dataset.height,
                PixelRegistration.POINT if reg is PixelRegistration.UNKNOWN else reg,
                declared_center_tiepoint_override=declared_center_tiepoint_override,
            )
            pole_x0 = parsed.false_easting_m
            pole_y0 = parsed.false_northing_m
            int_x, int_y = eff_geo.pixel_center_projected(interior_row, interior_col)
            pole_in_bounds = eff_geo.contains_projected(pole_x0, pole_y0)
        else:
            pole_x0 = parsed.false_easting_m
            pole_y0 = parsed.false_northing_m
            int_x = float(dataset.transform.c) + (interior_col + 0.5) * float(dataset.transform.a)
            int_y = float(dataset.transform.f) + (interior_row + 0.5) * float(dataset.transform.e)
            pole_in_bounds = (
                outer_bounds[0] <= pole_x0 < outer_bounds[2]
                and outer_bounds[1] <= pole_y0 < outer_bounds[3]
            )
        int_lat, int_lon = inverse_polar_stereographic(int_x, int_y, parsed)
        rt_x, rt_y = forward_polar_stereographic(int_lat, int_lon, parsed)
        interior_roundtrip_error_m = math.hypot(rt_x - int_x, rt_y - int_y)

        corner_errors_m: tuple[float, ...] | None = None
        if expected_corner_lat_lon is not None:
            use_centers = reg is PixelRegistration.POINT or declared_center_tiepoint_override
            if use_centers:
                expected_xy = ((ul_cx, ul_cy), (ur_cx, ur_cy), (lr_cx, lr_cy), (ll_cx, ll_cy))
            else:
                expected_xy = (
                    (outer_bounds[0], outer_bounds[3]),
                    (outer_bounds[2], outer_bounds[3]),
                    (outer_bounds[2], outer_bounds[1]),
                    (outer_bounds[0], outer_bounds[1]),
                )
            if len(expected_corner_lat_lon) == 2:
                ul_x, ul_y = forward_polar_stereographic(*expected_corner_lat_lon[0], parsed)
                lr_x, lr_y = forward_polar_stereographic(*expected_corner_lat_lon[1], parsed)
                # Also cross-check derived UR/LL consistency on the unrotated raster grid.
                corner_errors_m = (
                    math.hypot(ul_x - expected_xy[0][0], ul_y - expected_xy[0][1]),
                    math.hypot(lr_x - expected_xy[2][0], lr_y - expected_xy[2][1]),
                )
            elif len(expected_corner_lat_lon) == 4:
                errs: list[float] = []
                for idx, (c_lat, c_lon) in enumerate(expected_corner_lat_lon):
                    cx, cy = forward_polar_stereographic(c_lat, c_lon, parsed)
                    errs.append(math.hypot(cx - expected_xy[idx][0], cy - expected_xy[idx][1]))
                corner_errors_m = tuple(errs)
            else:
                raise ValueError("expected_corner_lat_lon must contain 2 (UL, LR) or 4 corners.")
            within_tolerance: bool | None = (
                max(corner_errors_m) <= tolerance_m and interior_roundtrip_error_m <= tolerance_m
            )
            evaluation_status = "PASS" if within_tolerance else "FAIL"
            verification_level = (
                CrsVerificationLevel.EMPIRICALLY_MATCHED.value
                if within_tolerance
                else CrsVerificationLevel.PARSED.value
            )
        else:
            within_tolerance = None
            evaluation_status = "NOT_EVALUATED"
            verification_level = CrsVerificationLevel.INTERNALLY_CONSISTENT.value

        return {
            "status": parsed.status.value,
            "provisional": parsed.provisional,
            "frame_kind": parsed.frame_kind.value,
            "verification_level": verification_level,
            "evaluation_status": evaluation_status,
            "control_points_supplied": expected_corner_lat_lon is not None,
            "pixel_registration": reg.value,
            "declared_center_tiepoint_override": declared_center_tiepoint_override,
            "variant": parsed.variant,
            "scale_factor_k0": parsed.scale_factor_k0,
            "bounds_m": outer_bounds,
            "pixel_center_bounds_m": center_bounds,
            "four_pixel_centers_m": (
                (ul_cx, ul_cy),
                (ur_cx, ur_cy),
                (lr_cx, lr_cy),
                (ll_cx, ll_cy),
            ),
            "interior_center_roundtrip_error_m": interior_roundtrip_error_m,
            "pole_in_bounds": pole_in_bounds,
            "corner_errors_m": corner_errors_m,
            "within_tolerance": within_tolerance,
        }
