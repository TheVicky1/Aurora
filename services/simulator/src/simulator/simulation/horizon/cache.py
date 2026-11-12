"""Thread-safe LRU cache for computed terrain horizon profiles."""

from __future__ import annotations

from collections import OrderedDict
from threading import Lock

from simulator.simulation.contracts import TerrainHorizonProfile


class HorizonProfileCache:
    """Thread-safe in-memory cache for TerrainHorizonProfile instances."""

    def __init__(self, maxsize: int = 128) -> None:
        self._maxsize = maxsize
        self._cache: OrderedDict[
            tuple[float, float, float, float, float], TerrainHorizonProfile
        ] = OrderedDict()
        self._lock = Lock()

    def _make_key(
        self,
        lat_deg: float,
        lon_deg: float,
        height_m: float,
        max_dist_m: float,
        az_step_deg: float,
    ) -> tuple[float, float, float, float, float]:
        # Quantize to 6 decimal places (~0.03m on Moon)
        return (
            round(lat_deg, 6),
            round(lon_deg, 6),
            round(height_m, 3),
            round(max_dist_m, 1),
            round(az_step_deg, 3),
        )

    def get(
        self,
        lat_deg: float,
        lon_deg: float,
        height_m: float,
        max_dist_m: float,
        az_step_deg: float,
    ) -> TerrainHorizonProfile | None:
        key = self._make_key(lat_deg, lon_deg, height_m, max_dist_m, az_step_deg)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
            return None

    def put(self, profile: TerrainHorizonProfile) -> None:
        key = self._make_key(
            profile.observer_lat_deg,
            profile.observer_lon_deg,
            profile.observer_height_m,
            profile.maximum_distance_m,
            profile.azimuth_step_deg,
        )
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = profile
            if len(self._cache) > self._maxsize:
                self._cache.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
