"""Solar geometry, time-series, and event detection for Aurora G4."""

from simulator.geometry.solar.events import SolarEventDetector
from simulator.geometry.solar.position import (
    LocalSolarGeometryService,
    compute_reference_body_normal,
    compute_topocentric_basis,
)
from simulator.geometry.solar.time_series import SolarTimeSeriesService

__all__ = [
    "LocalSolarGeometryService",
    "SolarEventDetector",
    "SolarTimeSeriesService",
    "compute_reference_body_normal",
    "compute_topocentric_basis",
]
