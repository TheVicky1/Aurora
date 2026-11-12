"""Thread-safe LRU cache for computed terrain horizon profiles with full provenance keys."""

from __future__ import annotations

from collections import OrderedDict
from threading import Lock

from simulator.simulation.contracts import TerrainHorizonProfile

HorizonCacheKey = tuple[str, str, float, float, float, float, float, float, str]


class HorizonProfileCache:
    """Thread-safe in-memory cache for TerrainHorizonProfile instances."""

    def __init__(self, maxsize: int = 128) -> None:
        self._maxsize = maxsize
        self._cache: OrderedDict[HorizonCacheKey, TerrainHorizonProfile] = OrderedDict()
        self._lock = Lock()

    def _make_key(
        self,
        lat_deg: float,
        lon_deg: float,
        height_m: float,
        max_dist_m: float,
        az_step_deg: float,
        dataset_id: str,
        crs: str,
        ref_radius_m: float,
        fingerprint: str = "",
    ) -> HorizonCacheKey:
        return (
            dataset_id,
            crs,
            round(ref_radius_m, 1),
            round(lat_deg, 6),
            round(lon_deg, 6),
            round(height_m, 3),
            round(max_dist_m, 1),
            round(az_step_deg, 3),
            fingerprint,
        )

    def get(
        self,
        lat_deg: float,
        lon_deg: float,
        height_m: float = 0.0,
        max_dist_m: float = 20_000.0,
        az_step_deg: float = 1.0,
        dataset_id: str | None = None,
        crs: str | None = None,
        ref_radius_m: float = 1_737_400.0,
        fingerprint: str = "",
    ) -> TerrainHorizonProfile | None:
        with self._lock:
            if dataset_id is not None and crs is not None:
                key = self._make_key(
                    lat_deg=lat_deg,
                    lon_deg=lon_deg,
                    height_m=height_m,
                    max_dist_m=max_dist_m,
                    az_step_deg=az_step_deg,
                    dataset_id=dataset_id,
                    crs=crs,
                    ref_radius_m=ref_radius_m,
                    fingerprint=fingerprint,
                )
                if key in self._cache:
                    self._cache.move_to_end(key)
                    return self._cache[key]
                return None

            # Fallback when dataset_id/crs are omitted: match by geometric observer coordinates
            target = (
                round(lat_deg, 6),
                round(lon_deg, 6),
                round(height_m, 3),
                round(max_dist_m, 1),
                round(az_step_deg, 3),
            )
            for k, profile in reversed(self._cache.items()):
                if (k[3], k[4], k[5], k[6], k[7]) == target:
                    self._cache.move_to_end(k)
                    return profile
            return None

    def put(
        self,
        profile: TerrainHorizonProfile,
        ref_radius_m: float = 1_737_400.0,
        fingerprint: str = "",
    ) -> None:
        dataset_id = profile.provenance.terrain_dataset_id or "DEFAULT"
        crs = profile.provenance.terrain_crs or "IAU_2015:30100"
        key = self._make_key(
            lat_deg=profile.observer_lat_deg,
            lon_deg=profile.observer_lon_deg,
            height_m=profile.observer_height_m,
            max_dist_m=profile.maximum_distance_m,
            az_step_deg=profile.azimuth_step_deg,
            dataset_id=dataset_id,
            crs=crs,
            ref_radius_m=ref_radius_m,
            fingerprint=fingerprint,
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
