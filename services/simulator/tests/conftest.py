"""Explicit synthetic time oracle for legacy M4 mathematical fixtures.

These fixtures' arbitrary ET anchors are NOT SPICE/reference time evidence.
Production and temporal-hardening tests are never patched by this fixture.
"""

from datetime import timedelta

import pytest

from simulator.mission_design import time as mission_time
from simulator.mission_design.contracts import parse_mission_utc


class SyntheticTrajectoryClock:
    def __init__(self, trajectory):
        self.utc = parse_mission_utc(trajectory.states[0].epoch_utc)
        self.et = trajectory.states[0].epoch_et

    def utc_to_et(self, utc_str):
        return self.et + (parse_mission_utc(utc_str) - self.utc).total_seconds()

    def et_to_utc(self, et, *, precision=6):
        return (self.utc + timedelta(seconds=et - self.et)).isoformat().replace("+00:00", "Z")


@pytest.fixture(autouse=True)
def legacy_m4_synthetic_clock(request, monkeypatch):
    if request.module.__name__.split(".")[-1] in {
        "test_mission_design_acceptance",
        "test_mission_design_api",
        "test_mission_design_communication",
        "test_mission_design_corridor",
        "test_mission_design_forensics",
        "test_mission_design_geometry",
        "test_mission_design_visibility",
        "test_mission_design_windows",
    }:
        monkeypatch.setattr(mission_time, "get_verified_converter", SyntheticTrajectoryClock)
