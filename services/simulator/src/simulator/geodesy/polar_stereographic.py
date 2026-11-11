"""Provisional custom Lunar Polar Stereographic Variant A & legacy Variant B CRS support."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Literal

from rasterio.crs import CRS
from rasterio.transform import Affine

from simulator.data_validation.models import PixelRegistration
from simulator.geodesy.datum import (
    LUNAR_REFERENCE_RADIUS_M,
    DatumValidationError,
    normalize_longitude_east_deg,
)


class GeodesyError(ValueError):
    """Raised when a lunar projection, CRS, or pixel-mapping definition is invalid."""


class ProvisionalCrsStatus(str, Enum):
    """Verification maturity of a parsed or constructed polar stereographic CRS."""

    PROVISIONAL_VARIANT_A = "PROVISIONAL_VARIANT_A"
    PROVISIONAL_VARIANT_B_CONVERTED = "PROVISIONAL_VARIANT_B_CONVERTED"
    UNSUPPORTED_FRAME = "UNSUPPORTED_FRAME"
    UNSUPPORTED_PROJECTION = "UNSUPPORTED_PROJECTION"
    UNSUPPORTED_DATUM = "UNSUPPORTED_DATUM"
    INCONSISTENT_PARAMETERS = "INCONSISTENT_PARAMETERS"


class LunarFrameKind(str, Enum):
    """Explicit distinction between MOON_ME, MOON_PA, unknown, and non-lunar frames."""

    MOON_ME = "MOON_ME"
    MOON_PA = "MOON_PA"
    UNSPECIFIED_LUNAR = "UNSPECIFIED_LUNAR"
    NON_LUNAR = "NON_LUNAR"


class CrsVerificationLevel(str, Enum):
    """Explicit epistemic verification maturity ladder for Lunar CRS definitions."""

    PARSED = "PARSED"
    SYNTACTICALLY_VALID = "SYNTACTICALLY_VALID"
    INTERNALLY_CONSISTENT = "INTERNALLY_CONSISTENT"
    MATHEMATICALLY_TRANSFORMABLE = "MATHEMATICALLY_TRANSFORMABLE"
    EMPIRICALLY_MATCHED = "EMPIRICALLY_MATCHED"
    SCIENTIFICALLY_VALIDATED = "SCIENTIFICALLY_VALIDATED"


@dataclass(frozen=True)
class PolarStereographicParameters:
    """Parameters for spherical Lunar Polar Stereographic (X=Easting 90E, Y=Northing 0E)."""

    name: str
    hemisphere: Literal["south", "north"]
    latitude_of_origin_deg: float
    central_meridian_deg: float
    scale_factor_k0: float
    standard_parallel_deg: float | None
    false_easting_m: float
    false_northing_m: float
    radius_m: float
    frame_kind: LunarFrameKind
    status: ProvisionalCrsStatus
    variant: Literal["VARIANT_A", "VARIANT_B_CONVERTED"]
    provisional: bool = True
    notes: tuple[str, ...] = ()

    @property
    def proj4(self) -> str:
        """Build an unambiguous spherical Variant A PROJ string (never both +k and +lat_ts)."""
        return (
            f"+proj=stere +lat_0={self.latitude_of_origin_deg:g} "
            f"+lon_0={self.central_meridian_deg:g} +k={self.scale_factor_k0:.15g} "
            f"+x_0={self.false_easting_m:g} +y_0={self.false_northing_m:g} "
            f"+R={self.radius_m:g} +units=m +no_defs"
        )

    def to_rasterio_crs(self) -> CRS:
        """Return the Rasterio/PROJ CRS object without dual k_0/lat_ts conflict."""
        return CRS.from_proj4(self.proj4)


CANONICAL_SOUTH_POLE_STERE_SPEC = PolarStereographicParameters(
    name="Lunar_Polar_Stereographic_South_Pole",
    hemisphere="south",
    latitude_of_origin_deg=-90.0,
    central_meridian_deg=0.0,
    scale_factor_k0=1.0,
    standard_parallel_deg=None,
    false_easting_m=0.0,
    false_northing_m=0.0,
    radius_m=LUNAR_REFERENCE_RADIUS_M,
    frame_kind=LunarFrameKind.MOON_ME,
    status=ProvisionalCrsStatus.PROVISIONAL_VARIANT_A,
    variant="VARIANT_A",
    provisional=True,
    notes=(
        "PROVISIONAL custom EPSG:9810 Variant A definition (k0=1, lat_0=-90, lon_0=0, R=1737400 m) "
        "until verified against authoritative NASA LOLA/PGDA control points and PDS labels.",
    ),
)

CANONICAL_NORTH_POLE_STERE_SPEC = PolarStereographicParameters(
    name="Lunar_Polar_Stereographic_North_Pole",
    hemisphere="north",
    latitude_of_origin_deg=90.0,
    central_meridian_deg=0.0,
    scale_factor_k0=1.0,
    standard_parallel_deg=None,
    false_easting_m=0.0,
    false_northing_m=0.0,
    radius_m=LUNAR_REFERENCE_RADIUS_M,
    frame_kind=LunarFrameKind.MOON_ME,
    status=ProvisionalCrsStatus.PROVISIONAL_VARIANT_A,
    variant="VARIANT_A",
    provisional=True,
    notes=(
        "PROVISIONAL North Polar EPSG:9810 Variant A definition "
        "(k0=1, lat_0=+90, lon_0=0, R=1737400 m).",
    ),
)


def canonical_south_pole_proj4() -> str:
    """Return the canonical Variant A PROJ string for Lunar_Polar_Stereographic_South_Pole."""
    return CANONICAL_SOUTH_POLE_STERE_SPEC.proj4


def canonical_south_pole_crs() -> CRS:
    """Return the provisional Rasterio CRS for Lunar_Polar_Stereographic_South_Pole."""
    return CANONICAL_SOUTH_POLE_STERE_SPEC.to_rasterio_crs()


def canonical_north_pole_crs() -> CRS:
    """Return the provisional Rasterio CRS for Lunar_Polar_Stereographic_North_Pole."""
    return CANONICAL_NORTH_POLE_STERE_SPEC.to_rasterio_crs()


def variant_b_standard_parallel_to_k0(lat_ts_deg: float, lat_0_deg: float = -90.0) -> float:
    """Convert spherical Polar Stereographic Variant B standard parallel to pole scale k0."""
    if not math.isfinite(lat_ts_deg) or not math.isfinite(lat_0_deg):
        raise GeodesyError("standard parallel and latitude of origin must be finite.")
    if abs(lat_0_deg) != 90.0:
        raise GeodesyError("polar stereographic latitude of origin must be -90 or +90 degrees.")
    if lat_ts_deg == 0.0 or abs(lat_ts_deg) > 90.0:
        raise GeodesyError("standard parallel must lie in (0, 90] of the matching pole hemisphere.")
    if (lat_0_deg < 0.0 and lat_ts_deg > 0.0) or (lat_0_deg > 0.0 and lat_ts_deg < 0.0):
        raise GeodesyError("standard parallel hemisphere must match latitude of origin.")
    return (1.0 + math.sin(math.radians(abs(lat_ts_deg)))) / 2.0


def _detect_frame_kind(
    wkt_text: str, radius_m: float | None, semi_minor_m: float | None
) -> LunarFrameKind:
    """Classify CRS WKT/radii into MOON_ME, MOON_PA, unspecified lunar sphere, or non-lunar."""
    lowered = wkt_text.lower()
    # Strip NASA "Mean Earth" lunar frame phrases before checking for terrestrial "earth".
    without_mean_earth = (
        lowered.replace("mean earth", "").replace("mean_earth", "").replace("mean-earth", "")
    )
    if (
        "wgs 84" in lowered
        or "epsg:3032" in lowered
        or "epsg:4326" in lowered
        or "earth" in without_mean_earth
    ):
        return LunarFrameKind.NON_LUNAR
    if radius_m is not None and abs(radius_m - LUNAR_REFERENCE_RADIUS_M) > 1_000.0:
        return LunarFrameKind.NON_LUNAR
    if semi_minor_m is not None and abs(semi_minor_m - LUNAR_REFERENCE_RADIUS_M) > 1_000.0:
        return LunarFrameKind.NON_LUNAR
    if "moon_pa" in lowered or "principal axis" in lowered:
        return LunarFrameKind.MOON_PA
    if (
        "moon_me" in lowered
        or "mean earth" in lowered
        or "mean_earth" in lowered
        or "mean-earth" in lowered
        or "moon (2015)" in lowered
        or "moon_2000" in lowered
    ):
        return LunarFrameKind.MOON_ME
    if radius_m is not None and abs(radius_m - LUNAR_REFERENCE_RADIUS_M) <= 1e-3:
        return LunarFrameKind.UNSPECIFIED_LUNAR
    return LunarFrameKind.NON_LUNAR


def _extract_radii(
    crs_obj: CRS, proj_dict: dict[str, object], wkt_text: str
) -> tuple[float | None, float | None]:
    """Extract semi-major and semi-minor datum radii (in metres) from a pyproj CRS."""
    if "R" in proj_dict:
        radius = float(proj_dict["R"])  # type: ignore[arg-type]
        return radius, radius
    if "a" in proj_dict:
        semi_major = float(proj_dict["a"])  # type: ignore[arg-type]
        if "b" in proj_dict:
            return semi_major, float(proj_dict["b"])  # type: ignore[arg-type]
        if "rf" in proj_dict:
            rf = float(proj_dict["rf"])  # type: ignore[arg-type]
            semi_minor = semi_major if rf == 0.0 else semi_major * (1.0 - 1.0 / rf)
            return semi_major, semi_minor
        return semi_major, semi_major
    match = re.search(
        r'(?:ELLIPSOID|SPHEROID)\["[^"]*",\s*([0-9eE.+\-]+)\s*,\s*([0-9eE.+\-]+)',
        wkt_text,
        flags=re.IGNORECASE,
    )
    if match:
        semi_major = float(match.group(1))
        inv_flat = float(match.group(2))
        semi_minor = semi_major if inv_flat == 0.0 else semi_major * (1.0 - 1.0 / inv_flat)
        return semi_major, semi_minor
    try:
        proj4 = crs_obj.to_proj4()
    except Exception:
        proj4 = ""
    if "+datum=WGS84" in proj4 or "WGS 84" in wkt_text:
        return 6_378_137.0, 6_356_752.314245179
    return None, None


def _validate_lunar_datum_crs_obj(
    crs_obj: CRS,
    *,
    require_moon_me_or_spherical_moon: bool = True,
    allow_unspecified_lunar: bool = True,
    max_radius_deviation_m: float = 1e-3,
) -> tuple[str, dict[str, object], LunarFrameKind, float]:
    """Validate spherical lunar datum R=1737400 m and MOON_ME/MOON_PA separation on a CRS."""
    wkt_text = crs_obj.to_wkt()
    proj_dict = crs_obj.to_dict()
    semi_major, semi_minor = _extract_radii(crs_obj, proj_dict, wkt_text)
    frame_kind = _detect_frame_kind(wkt_text, semi_major, semi_minor)
    if frame_kind is LunarFrameKind.NON_LUNAR:
        raise GeodesyError(
            "CRS uses a non-lunar or Earth datum/ellipsoid; only radius R=1737400 m is allowed."
        )
    if frame_kind is LunarFrameKind.MOON_PA and require_moon_me_or_spherical_moon:
        raise GeodesyError(
            "CRS specifies MOON_PA / Principal Axis; MOON_PA cannot be equated with MOON_ME."
        )
    if frame_kind is LunarFrameKind.UNSPECIFIED_LUNAR and not allow_unspecified_lunar:
        raise GeodesyError(
            "CRS uses spherical lunar radius R=1737400 m "
            "without explicit MOON_ME WKT datum attestation."
        )
    if semi_major is None or semi_minor is None:
        raise GeodesyError("CRS datum must explicitly declare lunar spherical radius R=1737400 m.")
    if abs(semi_major - semi_minor) > 1e-6:
        raise GeodesyError(
            f"Ellipsoidal lunar datum ({semi_major}, {semi_minor}) rejected; "
            "spherical R=1737400 m required."
        )
    if abs(semi_major - LUNAR_REFERENCE_RADIUS_M) > max_radius_deviation_m:
        raise GeodesyError(
            f"Lunar radius mismatch: observed {semi_major} m "
            f"vs canonical {LUNAR_REFERENCE_RADIUS_M} m."
        )
    return wkt_text, proj_dict, frame_kind, semi_major


def validate_lunar_datum_crs(
    crs_input: CRS | str,
    *,
    require_moon_me_or_spherical_moon: bool = True,
    allow_unspecified_lunar: bool = True,
    max_radius_deviation_m: float = 1e-3,
) -> LunarFrameKind:
    """Validate spherical lunar datum R=1737400 m without requiring polar stereographic."""
    try:
        crs_obj = crs_input if isinstance(crs_input, CRS) else CRS.from_user_input(crs_input)
    except Exception as error:
        raise GeodesyError(f"Unable to parse CRS definition: {error}") from error
    _, _, frame_kind, _ = _validate_lunar_datum_crs_obj(
        crs_obj,
        require_moon_me_or_spherical_moon=require_moon_me_or_spherical_moon,
        allow_unspecified_lunar=allow_unspecified_lunar,
        max_radius_deviation_m=max_radius_deviation_m,
    )
    return frame_kind


def parse_lunar_polar_stereographic_crs(
    crs_input: CRS | str,
    *,
    require_moon_me_or_spherical_moon: bool = True,
    allow_unspecified_lunar: bool = True,
    max_radius_deviation_m: float = 1e-3,
) -> PolarStereographicParameters:
    """Parse WKT/PROJ into validated Variant A/B Lunar Polar Stereographic parameters.

    Rejects Earth CRS (EPSG:3032/WGS84), ellipsoidal datums, non-meter units,
    MOON_PA conflation with MOON_ME, and inconsistent dual k_0 / lat_ts definitions.
    """
    if isinstance(crs_input, str):
        raw_lat_ts = re.search(r"(?:^|\s)\+lat_ts=([+-]?[0-9.eE+\-]+)", crs_input)
        raw_k = re.search(r"(?:^|\s)\+k(?:_0)?=([+-]?[0-9.eE+\-]+)", crs_input)
        raw_lat0 = re.search(r"(?:^|\s)\+lat_0=([+-]?[0-9.eE+\-]+)", crs_input)
        if raw_lat_ts and raw_k:
            lat0_val = float(raw_lat0.group(1)) if raw_lat0 else -90.0
            expected_k = variant_b_standard_parallel_to_k0(float(raw_lat_ts.group(1)), lat0_val)
            if abs(float(raw_k.group(1)) - expected_k) > 1e-9:
                raise GeodesyError(
                    "Conflicting polar stereographic parameters: k_0 and lat_ts disagree."
                )

    try:
        crs_obj = crs_input if isinstance(crs_input, CRS) else CRS.from_user_input(crs_input)
    except Exception as error:
        raise GeodesyError(f"Unable to parse CRS definition: {error}") from error

    raw_proj_dict = crs_obj.to_dict()
    proj_name = raw_proj_dict.get("proj")
    if proj_name != "stere":
        raise GeodesyError(
            f"Expected polar stereographic projection ('stere'), observed '{proj_name}'."
        )

    wkt_text, proj_dict, frame_kind, semi_major = _validate_lunar_datum_crs_obj(
        crs_obj,
        require_moon_me_or_spherical_moon=require_moon_me_or_spherical_moon,
        allow_unspecified_lunar=allow_unspecified_lunar,
        max_radius_deviation_m=max_radius_deviation_m,
    )

    units = proj_dict.get("units")
    if units is not None and units != "m":
        raise GeodesyError(
            f"Polar stereographic linear units must be meters ('m'), observed '{units}'."
        )

    lat_0 = float(proj_dict.get("lat_0", 0.0))
    if not math.isfinite(lat_0) or abs(abs(lat_0) - 90.0) > 1e-9:
        raise GeodesyError(f"Polar stereographic lat_0 must be -90 or +90, observed {lat_0}.")
    hemisphere: Literal["south", "north"] = "south" if lat_0 < 0.0 else "north"
    lon_0 = normalize_longitude_east_deg(float(proj_dict.get("lon_0", 0.0)))
    x_0 = float(proj_dict.get("x_0", 0.0))
    y_0 = float(proj_dict.get("y_0", 0.0))
    if not (math.isfinite(lon_0) and math.isfinite(x_0) and math.isfinite(y_0)):
        raise GeodesyError("Polar stereographic origin parameters must be finite.")

    has_lat_ts = "lat_ts" in proj_dict
    has_k = "k" in proj_dict or "k_0" in proj_dict
    k_raw = proj_dict.get("k", proj_dict.get("k_0"))
    notes: list[str] = []

    if has_lat_ts:
        lat_ts = float(proj_dict["lat_ts"])
        derived_k0 = variant_b_standard_parallel_to_k0(lat_ts, lat_0)
        if has_k and k_raw is not None:
            declared_k = float(k_raw)
            if abs(declared_k - derived_k0) > 1e-9:
                raise GeodesyError(
                    "Conflicting polar stereographic parameters: k_0 and lat_ts disagree."
                )
        if "moon (2015)" in wkt_text.lower() or abs(lat_ts - lat_0) <= 1e-9:
            notes.append(
                f"Legacy Variant B / Moon (2015) lat_ts={lat_ts:g} "
                f"normalized to Variant A k0={derived_k0:.15g}."
            )
        else:
            notes.append(
                f"Variant B lat_ts={lat_ts:g} normalized to Variant A k0={derived_k0:.15g}."
            )
        return PolarStereographicParameters(
            name=f"Lunar_Polar_Stereographic_{hemisphere.title()}_Pole",
            hemisphere=hemisphere,
            latitude_of_origin_deg=-90.0 if hemisphere == "south" else 90.0,
            central_meridian_deg=lon_0,
            scale_factor_k0=derived_k0,
            standard_parallel_deg=lat_ts,
            false_easting_m=x_0,
            false_northing_m=y_0,
            radius_m=semi_major,
            frame_kind=frame_kind,
            status=ProvisionalCrsStatus.PROVISIONAL_VARIANT_B_CONVERTED,
            variant="VARIANT_B_CONVERTED",
            provisional=True,
            notes=tuple(notes),
        )

    k0 = float(k_raw) if k_raw is not None else 1.0
    if not math.isfinite(k0) or k0 <= 0.0:
        raise GeodesyError("Scale factor k0 must be finite and strictly positive.")
    return PolarStereographicParameters(
        name=f"Lunar_Polar_Stereographic_{hemisphere.title()}_Pole",
        hemisphere=hemisphere,
        latitude_of_origin_deg=-90.0 if hemisphere == "south" else 90.0,
        central_meridian_deg=lon_0,
        scale_factor_k0=k0,
        standard_parallel_deg=None,
        false_easting_m=x_0,
        false_northing_m=y_0,
        radius_m=semi_major,
        frame_kind=frame_kind,
        status=ProvisionalCrsStatus.PROVISIONAL_VARIANT_A,
        variant="VARIANT_A",
        provisional=True,
        notes=("PROVISIONAL EPSG:9810 Variant A parameters parsed.",),
    )


def crs_is_compatible_with_south_pole_me(
    crs_input: CRS | str,
    *,
    allow_unspecified_lunar: bool = False,
    allow_variant_b: bool = True,
    expected_radius_m: float = LUNAR_REFERENCE_RADIUS_M,
) -> bool:
    """Return True when `crs_input` matches South Polar Stereographic in MOON_ME.

    By default, `UNSPECIFIED_LUNAR` (e.g. a bare PROJ4 string lacking WKT datum
    attestation) returns `False` so unattested frames never pass silently; pass
    `allow_unspecified_lunar=True` only when checking stripped PROJ strings.
    Both canonical Variant A (`k0=1.0`) and mathematically equivalent documented
    Variant B (`standard_parallel_deg` -> exact spherical `k0`) are checked.
    """
    try:
        parsed = parse_lunar_polar_stereographic_crs(crs_input)
    except GeodesyError:
        return False

    allowed_frames = (
        {LunarFrameKind.MOON_ME, LunarFrameKind.UNSPECIFIED_LUNAR}
        if allow_unspecified_lunar
        else {LunarFrameKind.MOON_ME}
    )
    if parsed.hemisphere != "south" or parsed.frame_kind not in allowed_frames:
        return False
    if abs(parsed.radius_m - expected_radius_m) > 1e-3:
        return False
    if (
        abs(parsed.central_meridian_deg - 0.0) > 1e-12
        or abs(parsed.false_easting_m) > 1e-9
        or abs(parsed.false_northing_m) > 1e-9
    ):
        return False

    if parsed.variant == "VARIANT_B_CONVERTED":
        if not allow_variant_b or parsed.standard_parallel_deg is None:
            return False
        expected_k0 = variant_b_standard_parallel_to_k0(parsed.standard_parallel_deg, -90.0)
        return abs(parsed.scale_factor_k0 - expected_k0) <= 1e-9
    return abs(parsed.scale_factor_k0 - 1.0) <= 1e-9


def forward_polar_stereographic(
    latitude_deg: float,
    longitude_deg: float,
    params: PolarStereographicParameters = CANONICAL_SOUTH_POLE_STERE_SPEC,
) -> tuple[float, float]:
    """Project (planetocentric lat_deg, positive-east lon_deg) to planar (X_m, Y_m)."""
    if not math.isfinite(latitude_deg) or not math.isfinite(longitude_deg):
        raise GeodesyError("latitude_deg and longitude_deg must be finite.")
    if not -90.0 <= latitude_deg <= 90.0:
        raise GeodesyError("latitude_deg must lie within [-90, 90].")
    if (params.hemisphere == "south" and latitude_deg >= 90.0) or (
        params.hemisphere == "north" and latitude_deg <= -90.0
    ):
        raise GeodesyError("Antipodal pole cannot be projected into polar stereographic plane.")

    phi = math.radians(latitude_deg)
    delta_lon = math.radians(longitude_deg - params.central_meridian_deg)
    if params.hemisphere == "south":
        if latitude_deg == -90.0:
            return params.false_easting_m, params.false_northing_m
        rho = 2.0 * params.radius_m * params.scale_factor_k0 * math.tan(math.pi / 4.0 + phi / 2.0)
        x_m = params.false_easting_m + rho * math.sin(delta_lon)
        y_m = params.false_northing_m + rho * math.cos(delta_lon)
        return x_m, y_m

    if latitude_deg == 90.0:
        return params.false_easting_m, params.false_northing_m
    rho = 2.0 * params.radius_m * params.scale_factor_k0 * math.tan(math.pi / 4.0 - phi / 2.0)
    x_m = params.false_easting_m + rho * math.sin(delta_lon)
    y_m = params.false_northing_m - rho * math.cos(delta_lon)
    return x_m, y_m


def inverse_polar_stereographic(
    x_m: float,
    y_m: float,
    params: PolarStereographicParameters = CANONICAL_SOUTH_POLE_STERE_SPEC,
) -> tuple[float, float]:
    """Inverse-project planar (X_m, Y_m) to (lat_deg, east_lon_deg in (-180, 180])."""
    if not math.isfinite(x_m) or not math.isfinite(y_m):
        raise GeodesyError("x_m and y_m must be finite planar coordinates.")
    dx = x_m - params.false_easting_m
    dy = y_m - params.false_northing_m
    rho = math.hypot(dx, dy)
    if rho == 0.0:
        lat = -90.0 if params.hemisphere == "south" else 90.0
        return lat, normalize_longitude_east_deg(params.central_meridian_deg)
    c = 2.0 * math.atan(rho / (2.0 * params.radius_m * params.scale_factor_k0))
    if params.hemisphere == "south":
        lat_rad = math.asin(max(-1.0, min(1.0, -math.cos(c))))
        lon_rad = math.radians(params.central_meridian_deg) + math.atan2(dx, dy)
    else:
        lat_rad = math.asin(max(-1.0, min(1.0, math.cos(c))))
        lon_rad = math.radians(params.central_meridian_deg) + math.atan2(dx, -dy)
    return math.degrees(lat_rad), normalize_longitude_east_deg(math.degrees(lon_rad))


@dataclass(frozen=True)
class PixelGridGeometry:
    """Explicit affine mapping between projected metres and raster indices.

    Separates `AREA` cell-edge containment from `POINT` centre-sampling and never
    silently shifts pixel centres for PGDA GMT-vs-GeoTIFF tiepoint discrepancies.
    """

    transform: Affine
    width: int
    height: int
    pixel_registration: PixelRegistration
    declared_center_tiepoint_override: bool = False

    def __post_init__(self) -> None:
        """Validate positive dimensions, unrotated north-up affine axes, and pixel registration."""
        if self.width <= 0 or self.height <= 0:
            raise GeodesyError("Raster dimensions must be strictly positive.")
        if self.transform.b != 0.0 or self.transform.d != 0.0:
            raise GeodesyError("Rotated or sheared raster affine transforms are not supported.")
        if self.transform.a <= 0.0 or self.transform.e >= 0.0:
            raise GeodesyError("North-up pixel orientation (a > 0, e < 0) is required.")
        if self.pixel_registration is PixelRegistration.UNKNOWN:
            raise DatumValidationError(
                "Explicit AREA_OR_POINT registration is required for sampling."
            )

    def projected_to_cell_coords(self, x_m: float, y_m: float) -> tuple[float, float]:
        """Map projected (x_m, y_m) to continuous cell coordinates [0, width) x [0, height)."""
        if self.declared_center_tiepoint_override:
            # Explicit override when unshifted transform places pixel (0,0) center at (c,f).
            col_float = (x_m - self.transform.c) / self.transform.a + 0.5
            row_float = (y_m - self.transform.f) / self.transform.e + 0.5
            return col_float, row_float
        return (
            (x_m - self.transform.c) / self.transform.a,
            (y_m - self.transform.f) / self.transform.e,
        )

    def contains_projected(self, x_m: float, y_m: float) -> bool:
        """Half-open cell containment covering the full raster extent without boundary overlap."""
        col_float, row_float = self.projected_to_cell_coords(x_m, y_m)
        return 0.0 <= col_float < self.width and 0.0 <= row_float < self.height

    def projected_to_pixel_index(self, x_m: float, y_m: float) -> tuple[int, int] | None:
        """Return nearest containing `(col, row)` pixel or `None` when outside raster bounds."""
        col_float, row_float = self.projected_to_cell_coords(x_m, y_m)
        if not (0.0 <= col_float < self.width and 0.0 <= row_float < self.height):
            return None
        return math.floor(col_float), math.floor(row_float)

    def projected_to_bilinear_grid(self, x_m: float, y_m: float) -> tuple[float, float] | None:
        """Return pixel-centre coordinates `(col_c, row_c)` within [0, w-1] x [0, h-1]."""
        col_float, row_float = self.projected_to_cell_coords(x_m, y_m)
        col_center = col_float - 0.5
        row_center = row_float - 0.5
        if not (0.0 <= col_center <= self.width - 1 and 0.0 <= row_center <= self.height - 1):
            return None
        return col_center, row_center

    def pixel_center_projected(self, row: int, col: int) -> tuple[float, float]:
        """Return projected `(x_m, y_m)` at pixel `(row, col)` centre under tiepoint rules."""
        shift = 0.0 if self.declared_center_tiepoint_override else 0.5
        return (
            float(self.transform.c) + (col + shift) * float(self.transform.a),
            float(self.transform.f) + (row + shift) * float(self.transform.e),
        )
