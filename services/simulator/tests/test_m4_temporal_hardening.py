"""Synthetic regression evidence; not SPICE/kernel reference acceptance."""

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from simulator.api.main import app
from simulator.mission_design import MissionConfiguration, MissionGeometryEngine
from simulator.mission_design import time as mission_time
from simulator.mission_design.service import MissionDesignService

from .conftest import SyntheticTrajectoryClock
from .test_mission_design_api import sample_config_dict as sample_config_dict


@pytest.fixture
def raw(sample_config_dict):
    return sample_config_dict


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(mission_time, "get_verified_converter", SyntheticTrajectoryClock)


@pytest.mark.parametrize(
    "start,end,first,last",
    [
        ("00:05:30", "00:20:15", 330, 1215),
        ("00:00:00", "00:30:00", 0, 1800),
        ("00:20:00", "00:40:00", 1200, 1800),
        ("00:00:00", "00:05:00", 0, 300),
    ],
)
def test_effective_interval(raw, clock, start, end, first, last):
    raw["analysis_start_utc"] = f"2026-11-13T{start}Z"
    raw["analysis_end_utc"] = f"2026-11-13T{end}Z"
    config = MissionConfiguration.model_validate(raw)
    epochs = mission_time.analysis_epochs(config)
    assert epochs[0] == 847843200 + first
    assert epochs[-1] == 847843200 + last
    result = MissionDesignService().analyze_mission(config)
    samples = MissionGeometryEngine().evaluate_mission_geometry(config).samples
    assert tuple(s.epoch_et for s in samples) == epochs
    converter = SyntheticTrajectoryClock(config.spacecraft_trajectory)
    assert all(converter.utc_to_et(s.epoch_utc) == s.epoch_et for s in samples)
    assert result.operational_windows.analysis_interval_hours == round((last - first) / 3600, 2)
    for visibility in (result.target_visibility, *result.communication):
        for interval in visibility.intervals:
            assert epochs[0] <= interval.start_epoch_et <= interval.end_epoch_et <= epochs[-1]
    assert "Effective analysis interval" in result.provenance.uncertainties_and_limitations[0]
    for interval in (
        *result.operational_windows.candidate_windows,
        *result.operational_windows.rejected_intervals,
    ):
        assert epochs[0] <= converter.utc_to_et(interval.start_epoch_utc) <= epochs[-1]
        assert epochs[0] <= converter.utc_to_et(interval.end_epoch_utc) <= epochs[-1]


@pytest.mark.parametrize(
    "field,value",
    [
        ("reference_epoch_utc", "malformed"),
        ("analysis_start_utc", "2026-11-13T00:00:00"),
        ("analysis_end_utc", "2026-11-12T00:00:00Z"),
        ("analysis_start_utc", "2026-11-14T00:00:00Z"),
    ],
)
def test_invalid_time_is_422(raw, field, value):
    raw[field] = value
    assert TestClient(app).post("/api/v1/missions/analyze", json=raw).status_code == 422


@pytest.mark.parametrize("mutation", ["reverse", "duplicate", "utc_order", "bounds"])
def test_inconsistent_trajectory_rejected(raw, mutation):
    trajectory = raw["spacecraft_trajectory"]
    if mutation == "reverse":
        trajectory["states"].reverse()
    if mutation == "duplicate":
        trajectory["states"][1] = trajectory["states"][0].copy()
    if mutation == "utc_order":
        trajectory["states"][1]["epoch_utc"] = trajectory["states"][0]["epoch_utc"]
    if mutation == "bounds":
        trajectory["end_epoch_et"] += 1
    with pytest.raises(ValidationError):
        MissionConfiguration.model_validate(raw)


def test_inconsistent_utc_et_fails_closed(raw, clock):
    raw["spacecraft_trajectory"]["states"][1]["epoch_et"] += 1
    response = TestClient(app).post("/api/v1/missions/analyze", json=raw)
    assert response.status_code == 503
    assert response.json()["detail"]["capability"] == "verified_utc_et_conversion"


def test_unavailable_converter_is_explicit(raw, monkeypatch):
    def unavailable(_):
        raise RuntimeError("No approved kernels")

    monkeypatch.setattr(mission_time, "get_verified_converter", unavailable)
    response = TestClient(app).post("/api/v1/missions/analyze", json=raw)
    assert response.status_code == 503
    assert "pinned kernels" in response.json()["detail"]["message"]


def test_exported_contract_matches_python():
    root = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location(
        "export_m4", root / "services/simulator/scripts/export_m4_contract.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (
        json.loads((root / "packages/shared-contracts/mission-design.schema.json").read_text())
        == module.contract_catalog()
    )


def test_no_overlap_and_malformed_states_are_422(raw):
    raw["analysis_start_utc"] = "2026-11-13T00:40:00Z"
    raw["analysis_end_utc"] = "2026-11-13T00:50:00Z"
    client = TestClient(app)
    assert client.post("/api/v1/missions/analyze", json=raw).status_code == 422
    raw["spacecraft_trajectory"]["states"] = None
    assert client.post("/api/v1/missions/analyze", json=raw).status_code == 422


def test_corridor_uses_existing_physical_frame_conversion(raw, clock, monkeypatch):
    from simulator.mission_design import ApproachCorridorEngine, CoordinateFrame

    raw["spacecraft_trajectory"]["frame"] = "MOON_PA"
    for state in raw["spacecraft_trajectory"]["states"]:
        state["frame"] = "MOON_PA"
    converted = []

    def convert(self, state):
        converted.append(state)
        return state.model_copy(update={"frame": CoordinateFrame.MOON_ME})

    monkeypatch.setattr(MissionGeometryEngine, "transform_state_to_moon_me", convert)
    result = ApproachCorridorEngine().analyze_mission_corridor(
        MissionConfiguration.model_validate(raw)
    )
    assert len(converted) == 3
    assert all(state.frame == CoordinateFrame.MOON_PA for state in converted)
    assert result.unknown_terrain_encountered


def test_g5_samples_outside_m4_interval_remain_unknown(raw, clock):
    from simulator.simulation.contracts import HorizonSample, TerrainHorizonProfile
    from simulator.simulation.temporal.engine import TemporalIlluminationEngine

    from .test_simulation_g5_acceptance import make_dummy_provenance, make_dummy_sun_vector

    profile = TerrainHorizonProfile(
        observer_lat_deg=-89.54,
        observer_lon_deg=129.78,
        observer_elevation_m=0,
        maximum_distance_m=10000,
        azimuth_step_deg=90,
        samples=tuple(
            HorizonSample(azimuth_deg=az, horizon_elevation_deg=0, distance_m=1000, elevation_m=0)
            for az in [0, 90, 180, 270]
        ),
        provenance=make_dummy_provenance(),
    )

    class Geometry:
        def get_sun_vector_for_terrain(self, **kwargs):
            return make_dummy_sun_vector(5, 0, epoch_utc=kwargs["utc_time"])

    illumination = TemporalIlluminationEngine(Geometry()).simulate(
        profile, "2026-11-12T00:00:00Z", "2026-11-12T00:30:00Z", 300
    )
    raw["constraints"] = [
        {
            "constraint_id": "SUN",
            "constraint_type": "MIN_ILLUMINATION_DURATION",
            "threshold_value": 1,
            "unit": "boolean",
            "is_mandatory": True,
        }
    ]
    result = MissionDesignService().analyze_mission(
        MissionConfiguration.model_validate(raw), illumination_result=illumination
    )
    assert not result.operational_windows.candidate_windows
    for interval in result.operational_windows.rejected_intervals:
        detail = interval.evaluated_constraints[0]
        assert detail.status == "UNKNOWN"
        assert detail.observed_value is None
