"""Lunar reference sphere datum, frame constants, and G3-to-G4 handoff geometry."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from simulator.contracts import LunarCoordinate

LUNAR_REFERENCE_RADIUS_M = 1_737_400.0
CANONICAL_BODY_FIXED_FRAME = "MOON_ME"
NAIF_MOON_BODY_ID = 301
MOON_ME_NAIF_FRAME_ID = 31006
MOON_PA_NAIF_FRAME_ID = 31007
DEFAULT_ELEVATION_DATUM_LABEL = "MOON_ME_SPHERE_R1737400M_PROVISIONAL"


class DatumValidationError(ValueError):
    """Raised when lunar vertical datum, radius, or frame invariants fail."""


def _require_finite_scalar(value: float, name: str) -> float:
    """Validate that a numeric input is a non-boolean finite float."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise DatumValidationError(f"{name} must be a finite numeric scalar.")
    return float(value)


def normalize_longitude_east_deg(longitude_deg: float) -> float:
    """Normalize positive-east longitude into the canonical (-180, +180] degree domain."""
    lon = _require_finite_scalar(longitude_deg, "longitude_deg")
    wrapped = (lon + 180.0) % 360.0 - 180.0
    if wrapped == -180.0:
        wrapped = 180.0
    if wrapped == 0.0:
        wrapped = 0.0
    return wrapped


def validate_signed_elevation_datum_m(
    elevation_m: float,
    reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> float:
    """Validate signed terrain elevation without imposing arbitrary min/max terrain bounds.

    Negative, zero, and positive elevations relative to `reference_radius_m` are
    accepted whenever `reference_radius_m + elevation_m > 0`.
    """
    radius = _require_finite_scalar(reference_radius_m, "reference_radius_m")
    if radius <= 0.0:
        raise DatumValidationError("reference_radius_m must be strictly positive.")
    elev = _require_finite_scalar(elevation_m, "elevation_datum_m")
    if radius + elev <= 0.0:
        raise DatumValidationError(
            "physical radius r = R_ref + elevation_datum_m must be strictly positive."
        )
    return elev


def validate_observer_mast_height_m(observer_height_m: float) -> float:
    """Validate non-negative radial mast height along the lunar radial zenith vector."""
    mast = _require_finite_scalar(observer_height_m, "observer_height_m")
    if mast < 0.0:
        raise DatumValidationError("observer_height_m must be finite and non-negative.")
    return mast


def radial_zenith_unit_vector(
    latitude_deg: float, longitude_deg: float
) -> tuple[float, float, float]:
    """Return the outward radial zenith unit vector u_hat_Zenith in MOON_ME Cartesian axes.

    This radial vector originates at Body 301 centre-of-mass and is explicitly
    distinct from both local terrain surface normal n_hat_surface and physical
    gravity plumb vertical.
    """
    lat = _require_finite_scalar(latitude_deg, "latitude_deg")
    lon = _require_finite_scalar(longitude_deg, "longitude_deg")
    if not -90.0 <= lat <= 90.0:
        raise DatumValidationError("latitude_deg must lie within [-90, 90].")
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    cos_lat = math.cos(lat_rad)
    return (
        cos_lat * math.cos(lon_rad),
        cos_lat * math.sin(lon_rad),
        math.sin(lat_rad),
    )


def planetocentric_to_cartesian_me_m(
    latitude_deg: float,
    longitude_deg: float,
    elevation_datum_m: float = 0.0,
    reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> tuple[float, float, float]:
    """Convert MOON_ME planetocentric coordinates and signed datum elevation to Cartesian metres."""
    elev = validate_signed_elevation_datum_m(elevation_datum_m, reference_radius_m)
    ux, uy, uz = radial_zenith_unit_vector(latitude_deg, longitude_deg)
    radius_m = reference_radius_m + elev
    return (radius_m * ux, radius_m * uy, radius_m * uz)


def cartesian_me_to_planetocentric(
    x_m: float,
    y_m: float,
    z_m: float,
    reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> tuple[float, float, float]:
    """Convert MOON_ME Cartesian metres to (latitude_deg, east_lon_deg, elevation_datum_m)."""
    x = _require_finite_scalar(x_m, "x_m")
    y = _require_finite_scalar(y_m, "y_m")
    z = _require_finite_scalar(z_m, "z_m")
    ref = _require_finite_scalar(reference_radius_m, "reference_radius_m")
    if ref <= 0.0:
        raise DatumValidationError("reference_radius_m must be strictly positive.")
    xy_norm = math.hypot(x, y)
    radius = math.hypot(xy_norm, z)
    if radius <= 0.0:
        raise DatumValidationError("Cartesian position cannot equal the Moon centre of mass.")
    latitude_deg = math.degrees(math.atan2(z, xy_norm))
    longitude_deg = (
        0.0 if xy_norm == 0.0 else normalize_longitude_east_deg(math.degrees(math.atan2(y, x)))
    )
    return latitude_deg, longitude_deg, radius - ref


@dataclass(frozen=True)
class ObserverBodyFixedState:
    """Explicit G3-to-G4 observer position handoff in MOON_ME body-fixed space."""

    latitude_deg: float
    longitude_deg: float
    terrain_elevation_datum_m: float
    observer_height_m: float
    radial_distance_m: float
    position_me_m: tuple[float, float, float]
    zenith_unit_vector_me: tuple[float, float, float]
    frame: Literal["MOON_ME"] = "MOON_ME"
    naif_body_id: int = NAIF_MOON_BODY_ID
    naif_frame_id: int = MOON_ME_NAIF_FRAME_ID
    reference_radius_m: float = LUNAR_REFERENCE_RADIUS_M
    mast_direction_convention: Literal["RADIAL_ZENITH_U_HAT"] = "RADIAL_ZENITH_U_HAT"
    surface_normal_note: str = (
        "observer_height_m is applied along radial zenith u_hat_Zenith from Moon Body 301 CoM, "
        "distinct from surface normal n_hat_surface and physical gravity vertical."
    )
    status: Literal["PROVISIONAL_G3_HANDOFF"] = "PROVISIONAL_G3_HANDOFF"


def observer_body_fixed_state(
    coordinate: LunarCoordinate,
    observer_height_m: float = 0.0,
) -> ObserverBodyFixedState:
    """Build the body-fixed MOON_ME state separating terrain elevation from radial mast height."""
    if coordinate.frame != CANONICAL_BODY_FIXED_FRAME:
        raise DatumValidationError("observer coordinate must use MOON_ME.")
    lat = _require_finite_scalar(coordinate.latitude_deg, "latitude_deg")
    if not -90.0 <= lat <= 90.0:
        raise DatumValidationError("latitude_deg must lie within [-90, 90].")
    lon = normalize_longitude_east_deg(coordinate.longitude_deg)
    terrain_elev = validate_signed_elevation_datum_m(coordinate.resolved_elevation_datum_m())
    mast = validate_observer_mast_height_m(observer_height_m)
    ux, uy, uz = radial_zenith_unit_vector(lat, lon)
    radial_distance_m = LUNAR_REFERENCE_RADIUS_M + terrain_elev + mast
    return ObserverBodyFixedState(
        latitude_deg=lat,
        longitude_deg=lon,
        terrain_elevation_datum_m=terrain_elev,
        observer_height_m=mast,
        radial_distance_m=radial_distance_m,
        position_me_m=(
            radial_distance_m * ux,
            radial_distance_m * uy,
            radial_distance_m * uz,
        ),
        zenith_unit_vector_me=(ux, uy, uz),
    )
