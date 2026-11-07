from datetime import datetime

import pytest
from pydantic import ValidationError

from simulator.contracts import LunarCoordinate, MissionKind, MissionProfile, SimulationRequest


def test_coordinate_accepts_polar_site() -> None:
    site = LunarCoordinate(latitude_deg=-89.5, longitude_deg=45.0, height_m=2.0)
    assert site.frame == "MOON_ME"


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
