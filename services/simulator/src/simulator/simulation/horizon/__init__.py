"""Terrain horizon profiling engine and profile cache for G5."""

from simulator.simulation.horizon.cache import HorizonProfileCache
from simulator.simulation.horizon.engine import (
    HorizonProfileCalculator,
    calculate_apparent_elevation_deg,
)

__all__ = [
    "HorizonProfileCache",
    "HorizonProfileCalculator",
    "calculate_apparent_elevation_deg",
]
