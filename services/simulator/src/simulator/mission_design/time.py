"""One verified UTC/ET timeline shared by all M4 engines.

No production arithmetic approximation converts UTC into TDB. Tests may inject
an explicitly synthetic oracle; unavailable pinned kernels fail closed.
"""

import math
from typing import Protocol

from simulator.geometry.time.converter import TimeConverter
from simulator.mission_design.contracts import MissionConfiguration, SpacecraftTrajectory


class MissionTimeUnavailable(RuntimeError):
    """Verified UTC/ET conversion is unavailable or inconsistent with supplied states."""


class TimeConversion(Protocol):
    def utc_to_et(self, utc_str: str) -> float: ...
    def et_to_utc(self, et: float, *, precision: int = 6) -> str: ...


def get_verified_converter(trajectory: SpacecraftTrajectory) -> TimeConversion:
    return TimeConverter()


def verified_converter(trajectory: SpacecraftTrajectory) -> TimeConversion:
    try:
        converter = get_verified_converter(trajectory)
        for state in trajectory.states:
            if abs(converter.utc_to_et(state.epoch_utc) - state.epoch_et) > 1e-3:
                raise MissionTimeUnavailable(
                    "Trajectory UTC/ET pair disagrees with verified conversion"
                )
    except MissionTimeUnavailable:
        raise
    except Exception as exc:
        raise MissionTimeUnavailable(
            "Verified UTC/ET conversion requires approved pinned kernels"
        ) from exc
    return converter


def analysis_epochs(config: MissionConfiguration) -> tuple[float, ...]:
    trajectory = config.spacecraft_trajectory
    converter = verified_converter(trajectory)
    try:
        start = max(converter.utc_to_et(config.analysis_start_utc), trajectory.start_epoch_et)
        end = min(converter.utc_to_et(config.analysis_end_utc), trajectory.end_epoch_et)
    except Exception as exc:
        raise MissionTimeUnavailable(
            "Cannot convert analysis interval with verified UTC/ET mapping"
        ) from exc
    if start >= end:
        raise ValueError("Analysis interval does not overlap trajectory")
    sample_intervals = (end - start) / config.analysis_step_sec
    if not math.isfinite(sample_intervals) or sample_intervals > 100_000:
        raise ValueError("Analysis exceeds 100000 samples; increase analysis_step_sec")
    count = int(sample_intervals)
    epochs = [start + index * config.analysis_step_sec for index in range(count + 1)]
    if end - epochs[-1] > 1e-6:
        epochs.append(end)
    else:
        epochs[-1] = end
    return tuple(epochs)
