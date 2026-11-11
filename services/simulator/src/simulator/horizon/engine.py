"""Spherical apparent-terrain-elevation calculations for directional rays."""

from __future__ import annotations

import math

from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState
from simulator.horizon.models import (
    HorizonDirectionResult,
    HorizonProfileResult,
    HorizonRequest,
    TerrainRayProvider,
    TerrainRaySample,
    TerrainRaySupport,
    UncertaintyState,
)

LUNAR_REFERENCE_RADIUS_M = 1_737_400.0
_ANGLE_TIE_TOLERANCE_DEG = 1e-12
_ZERO_SEPARATION_RAD = 1e-14
_BEARING_TOLERANCE_DEG = 1e-5
_DISTANCE_TOLERANCE_M = 1e-3


class HorizonRequestError(ValueError):
    """Raised for malformed horizon requests or terrain-provider responses."""


def _finite_positive(value: float, name: str, *, allow_zero: bool = False) -> None:
    """Require a finite scalar with the requested zero policy."""
    try:
        valid = math.isfinite(value) and (value >= 0 if allow_zero else value > 0)
    except TypeError:
        valid = False
    if not valid:
        qualifier = "non-negative" if allow_zero else "positive"
        raise HorizonRequestError(f"{name} must be finite and {qualifier}.")


def angular_separation_rad(observer: LunarCoordinate, terrain: LunarCoordinate) -> float:
    """Return small-angle-stable sphere-central separation from planetocentric coordinates."""
    latitude_o = math.radians(observer.latitude_deg)
    latitude_t = math.radians(terrain.latitude_deg)
    longitude_delta = math.radians(terrain.longitude_deg - observer.longitude_deg)
    half_latitude = math.sin((latitude_t - latitude_o) / 2.0)
    half_longitude = math.sin(longitude_delta / 2.0)
    haversine = half_latitude * half_latitude + (
        math.cos(latitude_o) * math.cos(latitude_t) * half_longitude * half_longitude
    )
    return 2.0 * math.asin(min(1.0, math.sqrt(haversine)))


def initial_bearing_deg(observer: LunarCoordinate, terrain: LunarCoordinate) -> float:
    """Return the north-clockwise initial bearing on the reference sphere."""
    latitude_o = math.radians(observer.latitude_deg)
    latitude_t = math.radians(terrain.latitude_deg)
    longitude_delta = math.radians(terrain.longitude_deg - observer.longitude_deg)
    east = math.sin(longitude_delta) * math.cos(latitude_t)
    north = math.cos(latitude_o) * math.sin(latitude_t) - math.sin(latitude_o) * math.cos(
        latitude_t
    ) * math.cos(longitude_delta)
    if math.hypot(east, north) <= _ZERO_SEPARATION_RAD:
        raise HorizonRequestError("terrain bearing is undefined at the observer location.")
    return math.degrees(math.atan2(east, north)) % 360.0


def _angular_difference_deg(first: float, second: float) -> float:
    """Return the smallest wrapped difference between two compass bearings."""
    return abs((first - second + 180.0) % 360.0 - 180.0)


def _expected_sample_distances(
    maximum_distance_m: float, sampling_interval_m: float
) -> tuple[float, ...]:
    """Return the endpoint-inclusive grid whose samples represent (0, range]."""
    count = math.floor(maximum_distance_m / sampling_interval_m)
    distances = [sampling_interval_m * index for index in range(1, count + 1)]
    if not distances or maximum_distance_m - distances[-1] > _DISTANCE_TOLERANCE_M:
        distances.append(maximum_distance_m)
    return tuple(distances)


def _finite_datum_elevation(value: float, name: str) -> None:
    """Require finite elevation yielding strictly positive body-centre radius (r > 0)."""
    try:
        valid = (
            not isinstance(value, bool)
            and math.isfinite(value)
            and (LUNAR_REFERENCE_RADIUS_M + float(value)) > 0.0
        )
    except TypeError:
        valid = False
    if not valid:
        raise HorizonRequestError(
            f"{name} must be finite with physical radius R_ref + elevation > 0."
        )


def _coordinate_datum_elevation_m(coordinate: LunarCoordinate, label: str) -> float:
    """Validate and resolve signed datum elevation, preventing ambiguous height_m reuse."""
    try:
        finite_height = not isinstance(coordinate.height_m, bool) and math.isfinite(
            coordinate.height_m
        )
        non_neg_legacy = finite_height and coordinate.height_m >= 0.0
    except TypeError:
        non_neg_legacy = False
    if not non_neg_legacy:
        raise HorizonRequestError(f"{label} must have finite non-negative legacy height_m.")

    if coordinate.elevation_datum_m is not None:
        _finite_datum_elevation(coordinate.elevation_datum_m, f"{label} elevation_datum_m")
        if coordinate.height_m != 0.0 and coordinate.elevation_datum_m != coordinate.height_m:
            raise HorizonRequestError(
                f"{label} cannot carry conflicting elevation_datum_m and height_m values."
            )
        return float(coordinate.elevation_datum_m)
    _finite_datum_elevation(coordinate.height_m, f"{label} height_m")
    return float(coordinate.height_m)


def apparent_elevation_deg(
    observer_elevation_m: float,
    terrain_elevation_m: float,
    separation_rad: float,
) -> float:
    """Calculate terrain elevation above the observer's local tangent plane.

    `observer_elevation_m` and `terrain_elevation_m` are signed elevations relative
    to `LUNAR_REFERENCE_RADIUS_M` (radial mast height enters only via
    `observer_elevation_m = terrain_datum_m + observer_height_m` along radial zenith).
    """
    _finite_positive(LUNAR_REFERENCE_RADIUS_M, "lunar reference radius")
    _finite_datum_elevation(observer_elevation_m, "observer elevation")
    _finite_datum_elevation(terrain_elevation_m, "terrain elevation")
    if not math.isfinite(separation_rad) or separation_rad <= _ZERO_SEPARATION_RAD:
        raise HorizonRequestError("terrain separation must be finite and non-zero.")
    radial_observer = LUNAR_REFERENCE_RADIUS_M + observer_elevation_m
    radial_terrain = LUNAR_REFERENCE_RADIUS_M + terrain_elevation_m
    tangent = radial_terrain * math.sin(separation_rad)
    vertical = radial_terrain * math.cos(separation_rad) - radial_observer
    return math.degrees(math.atan2(vertical, tangent))


def _angle_uncertainty_deg(
    observer_elevation_m: float,
    terrain_elevation_m: float,
    separation_rad: float,
    uncertainty_m: float | None,
) -> float | None:
    """First-order angle uncertainty from independent terrain-height uncertainty.

    It holds geometry and observer elevation fixed; it does not represent
    sampling, interpolation, datum, support, or observer-height uncertainty.
    """
    if uncertainty_m is None:
        return None
    _finite_datum_elevation(observer_elevation_m, "observer elevation")
    _finite_datum_elevation(terrain_elevation_m, "terrain elevation")
    _finite_positive(uncertainty_m, "terrain elevation uncertainty", allow_zero=True)
    radial_observer = LUNAR_REFERENCE_RADIUS_M + observer_elevation_m
    radial_terrain = LUNAR_REFERENCE_RADIUS_M + terrain_elevation_m
    tangent = radial_terrain * math.sin(separation_rad)
    vertical = radial_terrain * math.cos(separation_rad) - radial_observer
    denominator = tangent * tangent + vertical * vertical
    if denominator == 0:
        return None
    derivative_rad_per_m = radial_observer * math.sin(separation_rad) / denominator
    return math.degrees(abs(derivative_rad_per_m) * uncertainty_m)


class HorizonEngine:
    """Compute deterministic horizon profiles from an already validated provider."""

    def __init__(self, terrain: TerrainRayProvider) -> None:
        self._terrain = terrain

    def calculate(self, request: HorizonRequest) -> HorizonProfileResult:
        """Validate a request and calculate one deterministic result per requested azimuth."""
        self._validate_request(request)
        directions = tuple(
            self._calculate_direction(request, azimuth) for azimuth in request.azimuths_deg
        )
        return HorizonProfileResult(
            observer=request.observer,
            observer_height_m=request.observer_height_m,
            maximum_distance_m=request.maximum_distance_m,
            sampling_interval_m=request.sampling_interval_m,
            azimuth_convention="degrees clockwise from north",
            directions=directions,
        )

    def _validate_request(self, request: HorizonRequest) -> None:
        """Reject malformed or bypass-mutated observer and request metadata."""
        observer = request.observer
        try:
            valid_observer = (
                observer.frame == "MOON_ME"
                and math.isfinite(observer.latitude_deg)
                and math.isfinite(observer.longitude_deg)
                and math.isfinite(observer.height_m)
                and -90.0 <= observer.latitude_deg <= 90.0
                and -180.0 <= observer.longitude_deg <= 180.0
                and observer.height_m >= 0.0
                and (
                    observer.elevation_datum_m is None
                    or (
                        not isinstance(observer.elevation_datum_m, bool)
                        and math.isfinite(observer.elevation_datum_m)
                        and (LUNAR_REFERENCE_RADIUS_M + observer.elevation_datum_m) > 0.0
                    )
                )
            )
            if (
                valid_observer
                and observer.elevation_datum_m is not None
                and observer.height_m != 0.0
            ):
                valid_observer = observer.elevation_datum_m == observer.height_m
        except TypeError:
            valid_observer = False
        if not valid_observer:
            raise HorizonRequestError(
                "observer must be a finite MOON_ME planetocentric coordinate."
            )
        _finite_positive(request.observer_height_m, "observer height", allow_zero=True)
        _finite_positive(request.maximum_distance_m, "maximum distance")
        _finite_positive(request.sampling_interval_m, "sampling interval")
        if not request.azimuths_deg:
            raise HorizonRequestError("at least one azimuth is required.")
        for azimuth in request.azimuths_deg:
            if not math.isfinite(azimuth) or not 0.0 <= azimuth < 360.0:
                raise HorizonRequestError("azimuths must be finite values in [0, 360).")

    def _calculate_direction(
        self, request: HorizonRequest, azimuth_deg: float
    ) -> HorizonDirectionResult:
        """Evaluate one provider ray, preserving incomplete and invalid evidence states."""
        support = self._terrain.samples_for_ray(
            request.observer,
            azimuth_deg,
            request.maximum_distance_m,
            request.sampling_interval_m,
        )
        self._validate_support(support)
        if support.coverage == CoverageState.INVALID:
            return self._empty_result(
                request, azimuth_deg, support, CoverageState.INVALID, "invalid terrain support"
            )

        observer_datum_m = _coordinate_datum_elevation_m(request.observer, "observer")
        observer_elevation = observer_datum_m + request.observer_height_m
        valid: list[tuple[float, int, TerrainRaySample, float, float, float]] = []
        missing = 0
        invalid_direction = False
        for index, sample in enumerate(support.samples):
            if not sample.valid or sample.coordinate is None:
                missing += 1
                continue
            sample_elevation_raw = (
                sample.coordinate.elevation_datum_m
                if sample.coordinate.elevation_datum_m is not None
                else sample.coordinate.height_m
            )
            if not math.isfinite(sample_elevation_raw) or not math.isfinite(sample.distance_m):
                missing += 1
                continue
            sample_elevation_m = _coordinate_datum_elevation_m(sample.coordinate, "sample")
            if sample.native_resolution_m is not None:
                _finite_positive(sample.native_resolution_m, "native resolution")
            if sample.effective_resolution_m is not None:
                _finite_positive(sample.effective_resolution_m, "effective resolution")
            if sample.elevation_uncertainty_m is not None:
                _finite_positive(
                    sample.elevation_uncertainty_m,
                    "terrain elevation uncertainty",
                    allow_zero=True,
                )
            separation = angular_separation_rad(request.observer, sample.coordinate)
            if separation <= _ZERO_SEPARATION_RAD:
                continue
            distance = LUNAR_REFERENCE_RADIUS_M * separation
            if (
                sample.distance_m < 0
                or abs(distance - sample.distance_m) > _DISTANCE_TOLERANCE_M
                or distance > request.maximum_distance_m + _DISTANCE_TOLERANCE_M
            ):
                invalid_direction = True
                continue
            bearing = initial_bearing_deg(request.observer, sample.coordinate)
            if _angular_difference_deg(bearing, azimuth_deg) > _BEARING_TOLERANCE_DEG:
                invalid_direction = True
                continue
            angle = apparent_elevation_deg(observer_elevation, sample_elevation_m, separation)
            valid.append((distance, index, sample, separation, angle, sample_elevation_m))

        if invalid_direction and not valid:
            return self._empty_result(
                request,
                azimuth_deg,
                support,
                CoverageState.INVALID,
                "sample direction or distance is invalid",
                missing,
            )
        if support.coverage == CoverageState.UNKNOWN or not valid:
            reason = (
                "terrain provider could not establish coverage"
                if support.coverage == CoverageState.UNKNOWN
                else "no valid terrain samples"
            )
            return self._empty_result(
                request, azimuth_deg, support, CoverageState.UNKNOWN, reason, missing
            )

        valid.sort(key=lambda item: (item[0], item[2].source_id or "", item[1]))
        controlling = valid[0]
        for candidate in valid[1:]:
            if candidate[4] > controlling[4] + _ANGLE_TIE_TOLERANCE_DEG:
                controlling = candidate
        distance, _, sample, separation, angle, sample_elevation_m = controlling
        complete = (
            support.coverage == CoverageState.COMPLETE
            and not support.missing_intervals
            and missing == 0
            and not invalid_direction
            and self._has_complete_evidence(request, support, valid)
        )
        coverage = CoverageState.COMPLETE if complete else CoverageState.PARTIAL
        uncertainty = _angle_uncertainty_deg(
            observer_elevation,
            sample_elevation_m,
            separation,
            sample.elevation_uncertainty_m,
        )
        return HorizonDirectionResult(
            azimuth_deg=azimuth_deg,
            coverage=coverage,
            horizon_angle_deg=angle,
            controlling_coordinate=sample.coordinate,
            controlling_distance_m=distance,
            controlling_elevation_m=sample_elevation_m,
            source_id=sample.source_id,
            native_resolution_m=sample.native_resolution_m,
            angle_uncertainty_deg=uncertainty,
            uncertainty_state=(
                UncertaintyState.AVAILABLE
                if uncertainty is not None
                else UncertaintyState.UNAVAILABLE
            ),
            requested_support_m=request.maximum_distance_m,
            evaluated_support_m=support.evaluated_distance_m,
            last_valid_distance_m=valid[-1][0],
            valid_sample_count=len(valid),
            missing_sample_count=missing,
            missing_intervals=support.missing_intervals,
            diagnostic=(
                "complete terrain support"
                if coverage == CoverageState.COMPLETE
                else "partial terrain support; horizon is provisional"
            ),
            effective_resolution_m=sample.effective_resolution_m,
        )

    def _validate_support(self, support: TerrainRaySupport) -> None:
        """Reject structurally malformed provider support metadata."""
        if not isinstance(support.coverage, CoverageState):
            raise HorizonRequestError("terrain coverage must be a CoverageState value.")
        _finite_positive(support.evaluated_distance_m, "evaluated distance", allow_zero=True)
        for interval in support.missing_intervals:
            _finite_positive(interval.start_m, "missing interval start", allow_zero=True)
            _finite_positive(interval.end_m, "missing interval end")
            if interval.end_m <= interval.start_m:
                raise HorizonRequestError("missing interval end must exceed its start.")
        for interval in support.support_intervals:
            _finite_positive(interval.start_m, "support interval start", allow_zero=True)
            _finite_positive(interval.end_m, "support interval end")
            if interval.end_m <= interval.start_m:
                raise HorizonRequestError("support interval end must exceed its start.")

    def _has_complete_evidence(
        self,
        request: HorizonRequest,
        support: TerrainRaySupport,
        valid: list[tuple[float, int, TerrainRaySample, float, float, float]],
    ) -> bool:
        """Verify endpoint-inclusive sampling and continuous interval support."""
        interval_ratio = request.maximum_distance_m / request.sampling_interval_m
        if not math.isfinite(interval_ratio) or interval_ratio > len(valid) + 1:
            return False
        grid_count = math.floor(interval_ratio)
        final_grid_distance = request.sampling_interval_m * grid_count
        expected_count = grid_count
        if (
            grid_count == 0
            or request.maximum_distance_m - final_grid_distance > _DISTANCE_TOLERANCE_M
        ):
            expected_count += 1
        if len(valid) != expected_count:
            return False
        expected = _expected_sample_distances(
            request.maximum_distance_m, request.sampling_interval_m
        )
        actual = sorted(item[0] for item in valid)
        if any(
            abs(observed - required) > _DISTANCE_TOLERANCE_M
            for observed, required in zip(actual, expected)
        ):
            return False
        intervals = sorted(
            support.support_intervals,
            key=lambda item: (item.start_m, item.end_m, item.source_id or ""),
        )
        if not intervals or abs(intervals[0].start_m) > _DISTANCE_TOLERANCE_M:
            return False
        covered_to = 0.0
        for interval in intervals:
            if interval.start_m > covered_to + _DISTANCE_TOLERANCE_M:
                return False
            covered_to = max(covered_to, interval.end_m)
        if abs(support.evaluated_distance_m - covered_to) > _DISTANCE_TOLERANCE_M:
            return False
        return covered_to >= request.maximum_distance_m - _DISTANCE_TOLERANCE_M

    def _empty_result(
        self,
        request: HorizonRequest,
        azimuth_deg: float,
        support: TerrainRaySupport,
        coverage: CoverageState,
        diagnostic: str,
        missing_samples: int | None = None,
    ) -> HorizonDirectionResult:
        """Build a non-obstruction result without inventing a horizon angle."""
        return HorizonDirectionResult(
            azimuth_deg=azimuth_deg,
            coverage=coverage,
            horizon_angle_deg=None,
            controlling_coordinate=None,
            controlling_distance_m=None,
            controlling_elevation_m=None,
            source_id=None,
            native_resolution_m=None,
            angle_uncertainty_deg=None,
            uncertainty_state=UncertaintyState.UNAVAILABLE,
            requested_support_m=request.maximum_distance_m,
            evaluated_support_m=support.evaluated_distance_m,
            last_valid_distance_m=None,
            valid_sample_count=0,
            missing_sample_count=missing_samples
            if missing_samples is not None
            else len(support.samples),
            missing_intervals=support.missing_intervals,
            diagnostic=diagnostic,
            effective_resolution_m=None,
        )
