"""Independent synthetic checks for D1-05 spherical terrain-horizon geometry."""

from __future__ import annotations

import json
import math
from dataclasses import replace

import pytest

from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState
from simulator.horizon import (
    LUNAR_REFERENCE_RADIUS_M,
    HorizonContractError,
    HorizonEngine,
    HorizonRequest,
    HorizonRequestError,
    HorizonSerializationError,
)
from simulator.horizon.engine import angular_separation_rad
from simulator.horizon.models import (
    DistanceInterval,
    RaySupportInterval,
    TerrainRaySample,
    TerrainRaySupport,
    UncertaintyState,
    _json_compatible,
)


class SyntheticProvider:
    def __init__(self, supports: dict[float, TerrainRaySupport]) -> None:
        self.supports = supports

    def samples_for_ray(self, observer, azimuth_deg, maximum_distance_m, sampling_interval_m):
        return self.supports[azimuth_deg]


def observer(height_m: float = 0.0) -> LunarCoordinate:
    return LunarCoordinate(latitude_deg=0.0, longitude_deg=0.0, height_m=height_m)


def point_at(
    observer_coordinate: LunarCoordinate, bearing_deg: float, distance_m: float, height_m: float
) -> LunarCoordinate:
    """Independent great-circle construction for synthetic sample coordinates."""
    delta = distance_m / LUNAR_REFERENCE_RADIUS_M
    latitude = math.radians(observer_coordinate.latitude_deg)
    longitude = math.radians(observer_coordinate.longitude_deg)
    bearing = math.radians(bearing_deg)
    target_latitude = math.asin(
        math.sin(latitude) * math.cos(delta)
        + math.cos(latitude) * math.sin(delta) * math.cos(bearing)
    )
    target_longitude = longitude + math.atan2(
        math.sin(bearing) * math.sin(delta) * math.cos(latitude),
        math.cos(delta) - math.sin(latitude) * math.sin(target_latitude),
    )
    return LunarCoordinate(
        latitude_deg=math.degrees(target_latitude),
        longitude_deg=(math.degrees(target_longitude) + 180.0) % 360.0 - 180.0,
        height_m=height_m,
    )


def reference_angle_deg(
    observer_height_m: float, terrain_height_m: float, distance_m: float
) -> float:
    """Independent analytical spherical construction used only by tests."""
    delta = distance_m / LUNAR_REFERENCE_RADIUS_M
    radial_observer = LUNAR_REFERENCE_RADIUS_M + observer_height_m
    radial_terrain = LUNAR_REFERENCE_RADIUS_M + terrain_height_m
    return math.degrees(
        math.atan2(
            radial_terrain * math.cos(delta) - radial_observer,
            radial_terrain * math.sin(delta),
        )
    )


def request(subject: LunarCoordinate, azimuths: tuple[float, ...] = (0.0,)) -> HorizonRequest:
    return HorizonRequest(
        observer=subject,
        observer_height_m=0.0,
        azimuths_deg=azimuths,
        maximum_distance_m=20_000.0,
        sampling_interval_m=100.0,
    )


def complete(*samples: TerrainRaySample, distance_m: float = 20_000.0) -> TerrainRaySupport:
    return TerrainRaySupport(
        samples=tuple(samples),
        coverage=CoverageState.COMPLETE,
        evaluated_distance_m=distance_m,
        support_intervals=(RaySupportInterval(0.0, distance_m),),
    )


def sample(
    subject: LunarCoordinate,
    bearing_deg: float,
    distance_m: float,
    height_m: float,
    **kwargs: object,
) -> TerrainRaySample:
    return TerrainRaySample(
        distance_m=distance_m,
        coordinate=point_at(subject, bearing_deg, distance_m, height_m),
        **kwargs,
    )


def short_request(
    subject: LunarCoordinate, azimuth_deg: float = 0.0, maximum_distance_m: float = 300.0
) -> HorizonRequest:
    return HorizonRequest(subject, 0.0, (azimuth_deg,), maximum_distance_m, 100.0)


def grid_samples(
    subject: LunarCoordinate,
    bearing_deg: float,
    maximum_distance_m: float = 300.0,
    *,
    height_m: float = 0.0,
    source_id: str = "synthetic",
) -> tuple[TerrainRaySample, ...]:
    return tuple(
        sample(subject, bearing_deg, distance_m, height_m, source_id=source_id)
        for distance_m in range(100, int(maximum_distance_m) + 1, 100)
    )


def verified_complete(
    samples: tuple[TerrainRaySample, ...],
    maximum_distance_m: float = 300.0,
    intervals: tuple[RaySupportInterval, ...] | None = None,
    evaluated_distance_m: float | None = None,
) -> TerrainRaySupport:
    return TerrainRaySupport(
        samples=samples,
        coverage=CoverageState.COMPLETE,
        evaluated_distance_m=(
            maximum_distance_m if evaluated_distance_m is None else evaluated_distance_m
        ),
        support_intervals=(intervals or (RaySupportInterval(0.0, maximum_distance_m),)),
    )


def test_flat_surface_uses_spherical_geometry_and_ignores_zero_distance() -> None:
    subject = observer()
    distance = 10_000.0
    samples = (
        TerrainRaySample(distance_m=0.0, coordinate=subject, source_id="synthetic"),
        sample(subject, 0.0, distance, 0.0, source_id="synthetic"),
    )
    result = (
        HorizonEngine(SyntheticProvider({0.0: complete(*samples)}))
        .calculate(request(subject))
        .directions[0]
    )
    assert result.coverage == CoverageState.PARTIAL
    assert result.controlling_distance_m == pytest.approx(distance, abs=1e-6)
    assert result.horizon_angle_deg == pytest.approx(
        reference_angle_deg(0.0, 0.0, distance), abs=1e-10
    )


def test_angular_separation_preserves_submetre_distance_precision() -> None:
    subject = observer()
    terrain = point_at(subject, 0.0, 1.0, 0.0)
    assert LUNAR_REFERENCE_RADIUS_M * angular_separation_rad(subject, terrain) == pytest.approx(
        1.0, abs=1e-9
    )


def test_slope_and_ridge_choose_the_independently_predicted_controlling_sample() -> None:
    subject = observer()
    slope = sample(subject, 0.0, 2_000.0, 20.0, source_id="near", native_resolution_m=5.0)
    ridge = sample(
        subject,
        0.0,
        5_000.0,
        150.0,
        source_id="near",
        native_resolution_m=5.0,
        elevation_uncertainty_m=2.0,
    )
    behind = sample(
        subject,
        0.0,
        12_000.0,
        100.0,
        source_id="regional",
        native_resolution_m=80.0,
    )
    result = (
        HorizonEngine(SyntheticProvider({0.0: complete(slope, ridge, behind)}))
        .calculate(request(subject))
        .directions[0]
    )
    expected = max(
        reference_angle_deg(0.0, 20.0, 2_000.0),
        reference_angle_deg(0.0, 150.0, 5_000.0),
        reference_angle_deg(0.0, 100.0, 12_000.0),
    )
    assert result.horizon_angle_deg == pytest.approx(expected, abs=1e-10)
    assert result.controlling_coordinate == ridge.coordinate
    assert result.controlling_distance_m == pytest.approx(5_000.0, abs=1e-6)
    assert result.source_id == "near"
    assert result.uncertainty_state == UncertaintyState.AVAILABLE
    assert result.angle_uncertainty_deg is not None


def test_constant_slope_profile_matches_independent_spherical_maximum() -> None:
    subject = observer()
    distances = (1_000.0, 2_000.0, 3_000.0)
    samples = tuple(
        sample(subject, 0.0, distance, distance * 0.02, source_id="synthetic-slope")
        for distance in distances
    )
    result = (
        HorizonEngine(SyntheticProvider({0.0: complete(*samples)}))
        .calculate(request(subject))
        .directions[0]
    )
    expected_angles = [
        reference_angle_deg(0.0, distance * 0.02, distance) for distance in distances
    ]
    expected_index = max(range(len(expected_angles)), key=expected_angles.__getitem__)
    assert result.horizon_angle_deg == pytest.approx(expected_angles[expected_index], abs=1e-10)
    assert result.controlling_distance_m == pytest.approx(distances[expected_index], abs=1e-6)


def test_north_clockwise_directional_sampling_does_not_leak_obstruction_between_rays() -> None:
    subject = observer()
    north_ridge = sample(subject, 0.0, 3_000.0, 200.0, source_id="north")
    east_flat = sample(subject, 90.0, 3_000.0, 0.0, source_id="east")
    engine = HorizonEngine(
        SyntheticProvider({0.0: complete(north_ridge), 90.0: complete(east_flat)})
    )
    directions = engine.calculate(request(subject, (0.0, 90.0))).directions
    assert [item.azimuth_deg for item in directions] == [0.0, 90.0]
    assert directions[0].horizon_angle_deg > directions[1].horizon_angle_deg
    assert directions[0].source_id == "north"
    assert directions[1].source_id == "east"


def test_observer_height_and_lunar_curvature_differ_from_a_flat_plane() -> None:
    subject = observer()
    distance = 100_000.0
    terrain = sample(subject, 0.0, distance, 0.0, source_id="distant")
    provider = SyntheticProvider({0.0: complete(terrain, distance_m=distance)})
    ground_request = HorizonRequest(subject, 0.0, (0.0,), 100_000.0, 100.0)
    ground = HorizonEngine(provider).calculate(ground_request).directions[0]
    elevated_request = HorizonRequest(subject, 100.0, (0.0,), 100_000.0, 100.0)
    elevated = HorizonEngine(provider).calculate(elevated_request).directions[0]
    flat_plane = math.degrees(math.atan2(0.0, distance))
    assert ground.horizon_angle_deg == pytest.approx(
        reference_angle_deg(0.0, 0.0, distance), abs=1e-10
    )
    assert ground.horizon_angle_deg != pytest.approx(flat_plane, abs=0.01)
    assert elevated.horizon_angle_deg == pytest.approx(
        reference_angle_deg(100.0, 0.0, distance), abs=1e-10
    )
    assert elevated.horizon_angle_deg < ground.horizon_angle_deg


def test_partial_and_unknown_support_never_claim_a_complete_or_clear_horizon() -> None:
    subject = observer()
    known = sample(subject, 0.0, 2_000.0, 30.0, source_id="near")
    partial = TerrainRaySupport(
        samples=(known, TerrainRaySample(2_100.0, coordinate=None, valid=False, reason="nodata")),
        coverage=CoverageState.PARTIAL,
        evaluated_distance_m=2_000.0,
        missing_intervals=(DistanceInterval(2_000.0, 20_000.0),),
    )
    unknown = TerrainRaySupport(
        samples=(), coverage=CoverageState.UNKNOWN, evaluated_distance_m=0.0
    )
    engine = HorizonEngine(SyntheticProvider({0.0: partial, 90.0: unknown}))
    partial_result, unknown_result = engine.calculate(request(subject, (0.0, 90.0))).directions
    assert partial_result.coverage == CoverageState.PARTIAL
    assert partial_result.horizon_angle_deg is not None
    assert partial_result.diagnostic.endswith("provisional")
    assert unknown_result.coverage == CoverageState.UNKNOWN
    assert unknown_result.horizon_angle_deg is None
    assert unknown_result.controlling_coordinate is None


def test_multi_resolution_provenance_and_deterministic_tie_breaking_choose_nearest_sample() -> None:
    subject = observer()
    near = sample(subject, 0.0, 1_000.0, 50.0, source_id="near", native_resolution_m=5.0)
    regional = sample(
        subject,
        0.0,
        8_000.0,
        800.0,
        source_id="regional",
        native_resolution_m=80.0,
    )
    engine = HorizonEngine(SyntheticProvider({0.0: complete(regional, near)}))
    first = engine.calculate(request(subject)).directions[0]
    second = engine.calculate(request(subject)).directions[0]
    assert first == second
    assert first.source_id == "regional"
    assert first.native_resolution_m == 80.0


def test_exact_distance_and_angle_tie_uses_source_identifier_deterministically() -> None:
    subject = observer()
    coordinate = point_at(subject, 0.0, 2_000.0, 100.0)
    first = TerrainRaySample(2_000.0, coordinate=coordinate, source_id="alpha")
    second = TerrainRaySample(2_000.0, coordinate=coordinate, source_id="zeta")
    result = (
        HorizonEngine(SyntheticProvider({0.0: complete(second, first)}))
        .calculate(request(subject))
        .directions[0]
    )
    assert result.source_id == "alpha"


@pytest.mark.parametrize(
    "bad_request",
    [
        lambda subject: HorizonRequest(subject, 0.0, (), 1_000.0, 10.0),
        lambda subject: HorizonRequest(subject, 0.0, (360.0,), 1_000.0, 10.0),
        lambda subject: HorizonRequest(subject, 0.0, (float("nan"),), 1_000.0, 10.0),
        lambda subject: HorizonRequest(subject, 0.0, (float("inf"),), 1_000.0, 10.0),
        lambda subject: HorizonRequest(subject, 0.0, (float("-inf"),), 1_000.0, 10.0),
        lambda subject: HorizonRequest(subject, float("inf"), (0.0,), 1_000.0, 10.0),
        lambda subject: HorizonRequest(subject, 0.0, (0.0,), -1.0, 10.0),
        lambda subject: HorizonRequest(subject, 0.0, (0.0,), 1_000.0, 0.0),
    ],
)
def test_invalid_requests_fail_explicitly(bad_request) -> None:
    subject = observer()
    engine = HorizonEngine(SyntheticProvider({}))
    with pytest.raises(HorizonRequestError):
        engine.calculate(bad_request(subject))


def test_invalid_support_and_malformed_intervals_fail_explicitly() -> None:
    subject = observer()
    invalid = TerrainRaySupport(
        samples=(), coverage=CoverageState.INVALID, evaluated_distance_m=0.0
    )
    invalid_result = (
        HorizonEngine(SyntheticProvider({0.0: invalid})).calculate(request(subject)).directions[0]
    )
    assert invalid_result.coverage == CoverageState.INVALID
    malformed = TerrainRaySupport(
        samples=(),
        coverage=CoverageState.PARTIAL,
        evaluated_distance_m=1.0,
        missing_intervals=(DistanceInterval(10.0, 10.0),),
    )
    with pytest.raises(HorizonRequestError):
        HorizonEngine(SyntheticProvider({0.0: malformed})).calculate(request(subject))


def test_complete_declaration_without_grid_evidence_is_only_partial() -> None:
    subject = observer()
    sparse = verified_complete((sample(subject, 0.0, 100.0, 0.0),))
    result = (
        HorizonEngine(SyntheticProvider({0.0: sparse}))
        .calculate(short_request(subject))
        .directions[0]
    )
    assert result.coverage == CoverageState.PARTIAL


@pytest.mark.parametrize(
    "samples, intervals, evaluated_distance_m",
    [
        (
            lambda subject: (sample(subject, 0.0, 100.0, 0.0), sample(subject, 0.0, 300.0, 0.0)),
            None,
            None,
        ),
        (
            lambda subject: grid_samples(subject, 0.0)[:-1],
            None,
            None,
        ),
        (
            lambda subject: grid_samples(subject, 0.0),
            (RaySupportInterval(0.0, 100.0, "near"), RaySupportInterval(200.0, 300.0, "regional")),
            None,
        ),
        (
            lambda subject: grid_samples(subject, 0.0),
            None,
            299.0,
        ),
    ],
    ids=[
        "missing-intermediate",
        "missing-endpoint",
        "source-gap",
        "inconsistent-evaluated-distance",
    ],
)
def test_incomplete_support_evidence_cannot_claim_complete(
    samples, intervals, evaluated_distance_m
) -> None:
    subject = observer()
    support = verified_complete(
        samples(subject), intervals=intervals, evaluated_distance_m=evaluated_distance_m
    )
    result = (
        HorizonEngine(SyntheticProvider({0.0: support}))
        .calculate(short_request(subject))
        .directions[0]
    )
    assert result.coverage == CoverageState.PARTIAL
    assert result.diagnostic.endswith("provisional")


def test_contiguous_endpoint_inclusive_support_is_complete_and_order_independent() -> None:
    subject = observer()
    samples = grid_samples(subject, 0.0)
    first = verified_complete(samples)
    second = verified_complete(tuple(reversed(samples)))
    request_value = short_request(subject)
    first_result = (
        HorizonEngine(SyntheticProvider({0.0: first})).calculate(request_value).directions[0]
    )
    second_result = (
        HorizonEngine(SyntheticProvider({0.0: second})).calculate(request_value).directions[0]
    )
    assert first_result.coverage == CoverageState.COMPLETE
    assert first_result == second_result


def test_extreme_expected_grid_is_rejected_before_materializing_samples() -> None:
    subject = observer()
    support = TerrainRaySupport(
        samples=(sample(subject, 0.0, 100.0, 0.0),),
        coverage=CoverageState.COMPLETE,
        evaluated_distance_m=1_000_000_000.0,
        support_intervals=(RaySupportInterval(0.0, 1_000_000_000.0),),
    )
    request_value = HorizonRequest(subject, 0.0, (0.0,), 1_000_000_000.0, 0.001)
    result = HorizonEngine(SyntheticProvider({0.0: support})).calculate(request_value).directions[0]
    assert result.coverage == CoverageState.PARTIAL


def test_wrong_bearing_is_invalid_and_cannot_control_the_horizon() -> None:
    subject = observer()
    east = verified_complete(grid_samples(subject, 90.0, height_m=1_000.0))
    result = (
        HorizonEngine(SyntheticProvider({0.0: east}))
        .calculate(short_request(subject))
        .directions[0]
    )
    assert result.coverage == CoverageState.INVALID
    assert result.horizon_angle_deg is None


def test_north_and_east_samples_follow_north_clockwise_azimuths() -> None:
    subject = observer()
    north = verified_complete(grid_samples(subject, 0.0))
    east = verified_complete(grid_samples(subject, 90.0))
    engine = HorizonEngine(SyntheticProvider({0.0: north, 90.0: east}))
    north_result, east_result = engine.calculate(
        HorizonRequest(subject, 0.0, (0.0, 90.0), 300.0, 100.0)
    ).directions
    assert north_result.coverage == CoverageState.COMPLETE
    assert east_result.coverage == CoverageState.COMPLETE


def test_bearing_tolerance_rejects_only_outside_samples() -> None:
    subject = observer()
    within = verified_complete(grid_samples(subject, 0.000005))
    accepted = (
        HorizonEngine(SyntheticProvider({0.0: within}))
        .calculate(short_request(subject))
        .directions[0]
    )
    wrong_high = sample(subject, 1.0, 200.0, 10_000.0, source_id="wrong")
    mixed = TerrainRaySupport(
        samples=grid_samples(subject, 0.0) + (wrong_high,),
        coverage=CoverageState.COMPLETE,
        evaluated_distance_m=300.0,
        support_intervals=(RaySupportInterval(0.0, 300.0),),
    )
    rejected = (
        HorizonEngine(SyntheticProvider({0.0: mixed}))
        .calculate(short_request(subject))
        .directions[0]
    )
    assert accepted.coverage == CoverageState.COMPLETE
    assert rejected.coverage == CoverageState.PARTIAL
    assert rejected.source_id != "wrong"


def test_bearing_validation_handles_longitude_wraparound_and_near_polar_coordinates() -> None:
    wrapped_observer = LunarCoordinate(latitude_deg=0.0, longitude_deg=179.999, height_m=0.0)
    polar_observer = LunarCoordinate(latitude_deg=90.0, longitude_deg=45.0, height_m=0.0)
    wrapped = verified_complete(grid_samples(wrapped_observer, 90.0))
    polar = verified_complete(grid_samples(polar_observer, 90.0))
    wrapped_result = (
        HorizonEngine(SyntheticProvider({90.0: wrapped}))
        .calculate(short_request(wrapped_observer, 90.0))
        .directions[0]
    )
    polar_result = (
        HorizonEngine(SyntheticProvider({90.0: polar}))
        .calculate(short_request(polar_observer, 90.0))
        .directions[0]
    )
    assert wrapped_result.coverage == CoverageState.COMPLETE
    assert polar_result.coverage == CoverageState.COMPLETE


def test_explicit_json_serialization_preserves_coverage_and_null_uncertainty() -> None:
    subject = observer()
    complete_support = verified_complete(grid_samples(subject, 0.0))
    partial_support = verified_complete((sample(subject, 90.0, 100.0, 0.0),))
    unknown_support = TerrainRaySupport((), CoverageState.UNKNOWN, 0.0)
    profile = HorizonEngine(
        SyntheticProvider({0.0: complete_support, 90.0: partial_support, 180.0: unknown_support})
    ).calculate(HorizonRequest(subject, 0.0, (0.0, 90.0, 180.0), 300.0, 100.0))
    encoded = json.dumps(profile.to_dict(), allow_nan=False, sort_keys=True)
    decoded = json.loads(encoded)
    assert [item["coverage"] for item in decoded["directions"]] == [
        "COMPLETE",
        "PARTIAL",
        "UNKNOWN",
    ]
    assert decoded["directions"][0]["angle_uncertainty_deg"] is None
    assert encoded == json.dumps(profile.to_dict(), allow_nan=False, sort_keys=True)


@pytest.mark.parametrize(
    "native_resolution_m", [float("nan"), float("inf"), float("-inf"), 0.0, -5.0]
)
def test_native_resolution_rejects_nonfinite_or_nonpositive_values(
    native_resolution_m: float,
) -> None:
    subject = observer()
    with pytest.raises(HorizonContractError, match="native resolution"):
        sample(subject, 0.0, 100.0, 0.0, native_resolution_m=native_resolution_m)


def test_native_resolution_accepts_none_or_positive_finite_values() -> None:
    subject = observer()
    unavailable = sample(subject, 0.0, 100.0, 0.0)
    available = sample(subject, 0.0, 100.0, 0.0, native_resolution_m=5.0)
    assert unavailable.native_resolution_m is None
    assert available.native_resolution_m == 5.0


def test_direction_and_profile_strict_json_serialization_rejects_bypassed_nonfinite_values() -> (
    None
):
    subject = observer()
    samples = grid_samples(subject, 0.0)
    support = verified_complete((replace(samples[0], native_resolution_m=5.0),) + samples[1:])
    profile = HorizonEngine(SyntheticProvider({0.0: support})).calculate(short_request(subject))
    direction = profile.directions[0]
    assert json.dumps(direction.to_dict(), allow_nan=False)
    assert json.dumps(profile.to_dict(), allow_nan=False)

    object.__setattr__(direction, "native_resolution_m", float("nan"))
    with pytest.raises(HorizonSerializationError, match="non-finite"):
        direction.to_dict()
    with pytest.raises(HorizonSerializationError, match="non-finite"):
        profile.to_dict()


@pytest.mark.parametrize("field", ["latitude_deg", "longitude_deg", "height_m"])
@pytest.mark.parametrize("invalid_value", [float("nan"), float("inf"), float("-inf")])
def test_strict_json_serialization_rejects_mutated_nested_coordinates(
    field: str, invalid_value: float
) -> None:
    subject = observer()
    profile = HorizonEngine(
        SyntheticProvider({0.0: verified_complete(grid_samples(subject, 0.0))})
    ).calculate(short_request(subject))
    direction = profile.directions[0]
    assert direction.controlling_coordinate is not None
    object.__setattr__(direction.controlling_coordinate, field, invalid_value)
    with pytest.raises(HorizonSerializationError, match="non-finite"):
        direction.to_dict()
    with pytest.raises(HorizonSerializationError, match="non-finite"):
        profile.to_dict()


@pytest.mark.parametrize(
    "field", ["native_resolution_m", "controlling_elevation_m", "angle_uncertainty_deg"]
)
@pytest.mark.parametrize("invalid_value", [float("nan"), float("inf"), float("-inf")])
def test_strict_json_serialization_rejects_mutated_result_metadata(
    field: str, invalid_value: float
) -> None:
    subject = observer()
    profile = HorizonEngine(
        SyntheticProvider({0.0: verified_complete(grid_samples(subject, 0.0))})
    ).calculate(short_request(subject))
    direction = profile.directions[0]
    object.__setattr__(direction, field, invalid_value)
    with pytest.raises(HorizonSerializationError, match="non-finite"):
        direction.to_dict()
    with pytest.raises(HorizonSerializationError, match="non-finite"):
        profile.to_dict()


@pytest.mark.parametrize("invalid_value", [float("nan"), float("inf"), float("-inf")])
def test_recursive_json_boundary_rejects_nonfinite_nested_collections(invalid_value: float) -> None:
    with pytest.raises(HorizonSerializationError, match="non-finite"):
        _json_compatible({"provenance": [{"resolution_m": invalid_value}]})
    with pytest.raises(HorizonSerializationError, match="string keys"):
        _json_compatible({1: "invalid key"})
    with pytest.raises(HorizonSerializationError, match="unsupported"):
        _json_compatible({"unsupported": object()})


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("latitude_deg", float("nan")),
        ("longitude_deg", float("inf")),
        ("height_m", -1.0),
        ("frame", "NOT_MOON_ME"),
    ],
)
def test_engine_rejects_mutated_invalid_observer_contract(
    field: str, invalid_value: float | str
) -> None:
    subject = observer()
    object.__setattr__(subject, field, invalid_value)
    with pytest.raises(HorizonRequestError, match="observer"):
        HorizonEngine(SyntheticProvider({})).calculate(short_request(subject))


def test_engine_rejects_bypassed_invalid_support_metadata() -> None:
    subject = observer()
    samples = grid_samples(subject, 0.0)
    invalid_uncertainty = replace(samples[0], elevation_uncertainty_m=-1.0)
    support = verified_complete((invalid_uncertainty,) + samples[1:])
    with pytest.raises(HorizonRequestError, match="uncertainty"):
        HorizonEngine(SyntheticProvider({0.0: support})).calculate(short_request(subject))

    invalid_coverage = TerrainRaySupport((), "COMPLETE", 0.0)  # type: ignore[arg-type]
    with pytest.raises(HorizonRequestError, match="CoverageState"):
        HorizonEngine(SyntheticProvider({0.0: invalid_coverage})).calculate(short_request(subject))
