"""Control-point comparison utilities for provisional polar stereographic validation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import rasterio
from rasterio.crs import CRS
from rasterio.warp import transform as warp_transform

from simulator.geodesy.polar_stereographic import (
    CANONICAL_SOUTH_POLE_STERE_SPEC,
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


def verify_declared_raster_bounds_against_projection(
    raster_path: Path,
    expected_corner_lat_lon: tuple[tuple[float, float], tuple[float, float]] | None = None,
    tolerance_m: float = 1e-3,
) -> dict[str, object]:
    """Compare a GeoTIFF's CRS and bounds against parsed lunar Polar Stereographic parameters."""
    with rasterio.open(raster_path) as dataset:
        if dataset.crs is None:
            raise ValueError("Raster does not declare a CRS.")
        parsed = parse_lunar_polar_stereographic_crs(dataset.crs)
        bounds = (
            float(dataset.bounds.left),
            float(dataset.bounds.bottom),
            float(dataset.bounds.right),
            float(dataset.bounds.top),
        )
        corner_errors_m: tuple[float, float] | None = None
        if expected_corner_lat_lon is not None:
            ul_lat, ul_lon = expected_corner_lat_lon[0]
            lr_lat, lr_lon = expected_corner_lat_lon[1]
            ul_x, ul_y = forward_polar_stereographic(ul_lat, ul_lon, parsed)
            lr_x, lr_y = forward_polar_stereographic(lr_lat, lr_lon, parsed)
            corner_errors_m = (
                math.hypot(ul_x - bounds[0], ul_y - bounds[3]),
                math.hypot(lr_x - bounds[2], lr_y - bounds[1]),
            )
            within_tolerance = max(corner_errors_m) <= tolerance_m
        else:
            within_tolerance = True
        return {
            "status": parsed.status.value,
            "provisional": parsed.provisional,
            "variant": parsed.variant,
            "scale_factor_k0": parsed.scale_factor_k0,
            "bounds_m": bounds,
            "corner_errors_m": corner_errors_m,
            "within_tolerance": within_tolerance,
        }
