from datetime import datetime

import pytest
from pydantic import ValidationError

from simulator.contracts import LunarCoordinate, MissionKind, MissionProfile, SimulationRequest


def test_coordinate_accepts_polar_site() -> None:
    site = LunarCoordinate(latitude_deg=-89.5, longitude_deg=45.0, height_m=2.0)
    assert site.frame == "MOON_ME"
    assert site.resolved_elevation_datum_m() == 2.0


def test_coordinate_supports_signed_datum_elevation_without_arbitrary_bounds() -> None:
    for value in (-4200.0, -9100.0, -20000.0, 0.0, 10786.0):
        site = LunarCoordinate(latitude_deg=-89.9, longitude_deg=120.0, elevation_datum_m=value)
        assert site.resolved_elevation_datum_m() == value


def test_coordinate_rejects_impossible_radius_and_ambiguous_legacy_height() -> None:
    with pytest.raises(ValidationError):
        LunarCoordinate(latitude_deg=-89.5, longitude_deg=45.0, elevation_datum_m=-1_737_400.0)
    with pytest.raises(ValidationError):
        LunarCoordinate(latitude_deg=-89.5, longitude_deg=45.0, height_m=-1.0)
    with pytest.raises(ValidationError, match="conflicting"):
        LunarCoordinate(
            latitude_deg=-89.5,
            longitude_deg=45.0,
            elevation_datum_m=-2500.0,
            height_m=5.0,
        )


def test_coordinate_rejects_invalid_latitude() -> None:
    with pytest.raises(ValidationError):
        LunarCoordinate(latitude_deg=-90.1, longitude_deg=0.0)


def test_simulation_requires_offset_aware_time() -> None:
    with pytest.raises(ValidationError):
        SimulationRequest(
            coordinate=LunarCoordinate(latitude_deg=-89.0, longitude_deg=0.0),
            start_time_utc=datetime(2026, 11, 7),
            mission=MissionProfile(id=MissionKind.SHORT_LANDER, duration_hours=24),
        )
