"""Real NASA polar stereographic raster terrain provider with bounded IFD-0 tile caching."""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any

import numpy as np
from rasterio.windows import Window

from simulator.contracts import LunarCoordinate
from simulator.data_validation.inspector import source_nodata_mask
from simulator.data_validation.models import BandRole
from simulator.geodesy import (
    forward_polar_stereographic,
    normalize_longitude_east_deg,
    ray_point_on_sphere,
    validate_signed_elevation_datum_m,
)
from simulator.geodesy.datum import DatumValidationError
from simulator.horizon.engine import _expected_sample_distances
from simulator.horizon.models import (
    CoverageState,
    DistanceInterval,
    RaySupportInterval,
    TerrainRaySample,
    TerrainRaySupport,
)
from simulator.terrain_adapter.real_store import (
    RealTerrainIntegrityError,
    VerifiedRealRasterSession,
)


class SamplingMode(str, Enum):
    """Explicit intra-cell elevation interpolation policy."""

    BILINEAR = "bilinear"
    NEAREST = "nearest"


class BoundaryEdgePolicy(str, Enum):
    """How bilinear queries inside outer AREA cells but outside cell-center hull behave."""

    CLAMP_WITHIN_AREA = "clamp_within_area"
    STRICT_CENTER_HULL = "strict_center_hull"


@dataclass(frozen=True)
class PointSampleOutcome:
    """Result of querying one projected `(x_m, y_m)` point against a raster."""

    elevation_m: float | None
    reason: str | None = None
    in_bounds: bool = True

    @property
    def valid(self) -> bool:
        return self.elevation_m is not None


class _BaseIfdTileCache:
    """Thread-safe bounded LRU tile cache reading strictly from base IFD 0."""

    def __init__(
        self,
        session: VerifiedRealRasterSession,
        tile_size: int = 256,
        max_cached_tiles: int = 32,
    ) -> None:
        """Initialize bounded LRU tile cache aligned with base IFD 0 block shapes."""
        if tile_size < 16 or max_cached_tiles < 1:
            raise RealTerrainIntegrityError(
                "Tile cache dimensions must be positive (tile_size >= 16)."
            )
        self._session = session
        ds = session.dataset
        block_shapes = ds.block_shapes
        if block_shapes and ds.profile.get("tiled", False):
            bh, bw = block_shapes[0]
            if 16 <= bh <= 512 and 16 <= bw <= 512:
                self._tile_w = int(bw)
                self._tile_h = int(bh)
            else:
                self._tile_w = tile_size
                self._tile_h = tile_size
        else:
            self._tile_w = min(tile_size, ds.width) if ds.width > 16 else tile_size
            self._tile_h = min(tile_size, ds.height) if ds.height > 16 else tile_size
        self._max_tiles = max_cached_tiles
        self._raw_nodata = ds.nodata
        self._width = ds.width
        self._height = ds.height
        self._tiles: OrderedDict[tuple[int, int], tuple[int, int, np.ndarray]] = OrderedDict()
        self._lock = threading.RLock()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def _load_tile(self, tile_col: int, tile_row: int) -> tuple[int, int, np.ndarray]:
        """Decode one base-IFD tile, mask NoData in source dtype, and return read-only float64."""
        col0 = tile_col * self._tile_w
        row0 = tile_row * self._tile_h
        col_w = min(self._tile_w, self._width - col0)
        row_h = min(self._tile_h, self._height - row0)
        window = Window(col0, row0, col_w, row_h)
        raw = self._session.dataset.read(1, window=window, masked=False)
        nodata_mask = source_nodata_mask(raw, self._raw_nodata)
        arr = raw.astype(np.float64, copy=True)
        if np.any(nodata_mask):
            arr[nodata_mask] = np.nan
        arr[~np.isfinite(arr)] = np.nan
        arr.setflags(write=False)
        return col0, row0, arr

    def get_pixel(self, col: int, row: int) -> float:
        """Return float64 elevation or NaN at `(col, row)` using thread-safe tile LRU cache."""
        tile_col = col // self._tile_w
        tile_row = row // self._tile_h
        key = (tile_col, tile_row)
        with self._lock:
            entry = self._tiles.get(key)
            if entry is not None:
                self.hits += 1
                self._tiles.move_to_end(key)
            else:
                self.misses += 1
                entry = self._load_tile(tile_col, tile_row)
                self._tiles[key] = entry
                if len(self._tiles) > self._max_tiles:
                    self._tiles.popitem(last=False)
                    self.evictions += 1
        col0, row0, arr = entry
        return float(arr[row - row0, col - col0])

    def memory_usage_bytes(self) -> int:
        """Return total memory consumed by decoded tile arrays in bytes."""
        with self._lock:
            return sum(entry[2].nbytes for entry in self._tiles.values())

    def stats(self) -> dict[str, Any]:
        """Return snapshot of tile cache metrics."""
        with self._lock:
            total_queries = self.hits + self.misses
            hit_ratio = (self.hits / total_queries) if total_queries > 0 else 0.0
            return {
                "hits": self.hits,
                "misses": self.misses,
                "evictions": self.evictions,
                "cached_tiles": len(self._tiles),
                "max_tiles": self._max_tiles,
                "memory_bytes": sum(entry[2].nbytes for entry in self._tiles.values()),
                "hit_ratio": hit_ratio,
            }

    def clear(self) -> None:
        """Evict all decoded raster tiles from memory under lock."""
        with self._lock:
            self._tiles.clear()


def build_ray_support(
    distances: Sequence[float],
    samples_by_index: dict[int, TerrainRaySample],
    missing_indices: Sequence[int],
    source_span_ids: Sequence[str | None],
    maximum_distance_m: float,
    ordered_source_ids: Sequence[str],
) -> TerrainRaySupport:
    """Assemble sorted samples, missing intervals, and per-source support intervals."""

    def _span_start(idx: int) -> float:
        """Return interval start distance along the ray for sample index `idx`."""
        return 0.0 if idx == 0 else distances[idx - 1]

    samples = tuple(samples_by_index[idx] for idx in sorted(samples_by_index))
    missing_intervals: list[DistanceInterval] = []
    if missing_indices:
        sorted_missing = sorted(missing_indices)
        span_start = _span_start(sorted_missing[0])
        prev_idx = sorted_missing[0]
        for idx in sorted_missing[1:]:
            if idx == prev_idx + 1:
                prev_idx = idx
            else:
                missing_intervals.append(DistanceInterval(span_start, distances[prev_idx]))
                span_start = _span_start(idx)
                prev_idx = idx
        missing_intervals.append(DistanceInterval(span_start, distances[prev_idx]))

    support_intervals: list[RaySupportInterval] = []
    valid_indices = sorted(samples_by_index)
    if valid_indices:
        run_start_idx = valid_indices[0]
        run_prev_idx = valid_indices[0]
        run_source = source_span_ids[run_start_idx]
        for idx in valid_indices[1:]:
            src = source_span_ids[idx]
            if idx == run_prev_idx + 1 and src == run_source:
                run_prev_idx = idx
            else:
                support_intervals.append(
                    RaySupportInterval(
                        _span_start(run_start_idx), distances[run_prev_idx], run_source
                    )
                )
                run_start_idx = idx
                run_prev_idx = idx
                run_source = src
        support_intervals.append(
            RaySupportInterval(_span_start(run_start_idx), distances[run_prev_idx], run_source)
        )

    if not samples:
        return TerrainRaySupport(
            samples=(),
            coverage=CoverageState.UNKNOWN,
            evaluated_distance_m=maximum_distance_m,
            missing_intervals=tuple(missing_intervals),
            source_ids=(),
            support_intervals=tuple(support_intervals),
        )

    coverage = CoverageState.COMPLETE if not missing_intervals else CoverageState.PARTIAL
    dedup_sources: list[str] = []
    for src_id in ordered_source_ids:
        if src_id and src_id not in dedup_sources:
            dedup_sources.append(src_id)
    return TerrainRaySupport(
        samples=samples,
        coverage=coverage,
        evaluated_distance_m=maximum_distance_m,
        missing_intervals=tuple(missing_intervals),
        source_ids=tuple(dedup_sources),
        support_intervals=tuple(support_intervals),
    )


class RealRasterTerrainProvider:
    """Real GeoTIFF ray provider using explicit geodesic stepping and IFD-0 LRU tiles."""

    def __init__(
        self,
        session: VerifiedRealRasterSession,
        *,
        sampling_mode: SamplingMode = SamplingMode.BILINEAR,
        boundary_edge_policy: BoundaryEdgePolicy = BoundaryEdgePolicy.CLAMP_WITHIN_AREA,
        tile_size: int = 256,
        max_cached_tiles: int = 32,
        band_role: BandRole = BandRole.ELEVATION,
    ) -> None:
        self._session = session
        self._sampling_mode = sampling_mode
        self._boundary_edge_policy = boundary_edge_policy
        self._band_role = band_role
        self._cache = _BaseIfdTileCache(
            session, tile_size=tile_size, max_cached_tiles=max_cached_tiles
        )
        self._invalidated = False
        self._state_lock = threading.RLock()
        self.sample_count = 0
        self.nodata_count = 0
        self.oob_count = 0

    @property
    def session(self) -> VerifiedRealRasterSession:
        return self._session

    @property
    def source_id(self) -> str:
        return self._session.spec.source_id

    @property
    def native_resolution_m(self) -> float:
        """Return configured or transform-derived planar pixel resolution in metres."""
        spec_res = self._session.spec.native_resolution_m
        if spec_res is not None:
            return spec_res
        return float(abs(self._session.grid.transform.a))

    @property
    def tile_cache_hits(self) -> int:
        return self._cache.hits

    @property
    def tile_cache_misses(self) -> int:
        return self._cache.misses

    def invalidate(self) -> None:
        """Disable sampling and clear decoded tile memory."""
        with self._state_lock:
            self._invalidated = True
            self._cache.clear()

    def _require_active(self) -> None:
        """Fail closed if the provider has been invalidated or its backing lease closed."""
        if self._invalidated or self._session.closed:
            raise RealTerrainIntegrityError(
                f"RealRasterTerrainProvider for '{self.source_id}' is closed or invalidated."
            )

    def sample_projected(self, x_m: float, y_m: float) -> PointSampleOutcome:
        """Sample elevation in metres at planar `(x_m, y_m)` without mutating NoData/OOB."""
        self._require_active()
        grid = self._session.grid
        if not grid.contains_projected(x_m, y_m):
            self.oob_count += 1
            return PointSampleOutcome(None, "out_of_bounds", in_bounds=False)

        if self._sampling_mode is SamplingMode.NEAREST:
            idx = grid.projected_to_pixel_index(x_m, y_m)
            if idx is None:
                self.oob_count += 1
                return PointSampleOutcome(None, "out_of_bounds", in_bounds=False)
            self.sample_count += 1
            elev = self._cache.get_pixel(idx[0], idx[1])
            if not math.isfinite(elev):
                self.nodata_count += 1
                return PointSampleOutcome(None, "nodata", in_bounds=True)
            self._validate_physical_elevation(elev)
            return PointSampleOutcome(elev, None, in_bounds=True)

        center_coords = grid.projected_to_bilinear_grid(x_m, y_m)
        if center_coords is None:
            if self._boundary_edge_policy is BoundaryEdgePolicy.STRICT_CENTER_HULL:
                self.oob_count += 1
                return PointSampleOutcome(None, "outside_bilinear_hull", in_bounds=False)
            col_f, row_f = grid.projected_to_cell_coords(x_m, y_m)
            cc = min(max(col_f - 0.5, 0.0), float(grid.width - 1))
            rc = min(max(row_f - 0.5, 0.0), float(grid.height - 1))
        else:
            cc, rc = center_coords

        self.sample_count += 1

        c0 = math.floor(cc)
        r0 = math.floor(rc)
        fc = cc - c0
        fr = rc - r0
        c1 = c0 if fc == 0.0 or c0 >= grid.width - 1 else c0 + 1
        r1 = r0 if fr == 0.0 or r0 >= grid.height - 1 else r0 + 1

        weights_and_cells = (
            ((1.0 - fr) * (1.0 - fc), c0, r0),
            ((1.0 - fr) * fc, c1, r0),
            (fr * (1.0 - fc), c0, r1),
            (fr * fc, c1, r1),
        )
        total = 0.0
        for weight, col_i, row_i in weights_and_cells:
            if weight <= 0.0:
                continue
            corner_val = self._cache.get_pixel(col_i, row_i)
            if not math.isfinite(corner_val):
                # Never interpolate across NoData corners or fill gaps silently with zero.
                self.nodata_count += 1
                return PointSampleOutcome(None, "nodata", in_bounds=True)
            total += weight * corner_val

        self._validate_physical_elevation(total)
        return PointSampleOutcome(total, None, in_bounds=True)

    def _validate_physical_elevation(self, elevation_m: float) -> None:
        """Ensure sampled elevation respects lunar radius or companion band domain."""
        if not math.isfinite(elevation_m):
            raise RealTerrainIntegrityError(
                f"Sampled {self._band_role.value} value {elevation_m} must be finite."
            )
        if self._band_role in {BandRole.LDEC, BandRole.UNCERTAINTY, BandRole.EFFRES}:
            if elevation_m < 0.0:
                raise RealTerrainIntegrityError(
                    f"Sampled {self._band_role.value} value {elevation_m} must be >= 0."
                )
            return
        if self._band_role is BandRole.MASK:
            return
        try:
            validate_signed_elevation_datum_m(elevation_m, self._session.crs_params.radius_m)
        except DatumValidationError as error:
            raise RealTerrainIntegrityError(
                f"Sampled elevation {elevation_m} m violates physical lunar radius constraint."
            ) from error

    def sample_lat_lon(self, latitude_deg: float, longitude_deg: float) -> PointSampleOutcome:
        """Project `(lat_deg, lon_deg)` into the raster's polar stereographic plane and sample."""
        self._require_active()
        x_m, y_m = forward_polar_stereographic(
            latitude_deg, longitude_deg, self._session.crs_params
        )
        return self.sample_projected(x_m, y_m)

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
    ) -> TerrainRaySupport:
        """Sample DEM elevations along one spherical great-circle ray in `MOON_ME`."""
        self._require_active()
        distances = _expected_sample_distances(maximum_distance_m, sampling_interval_m)
        obs_lat = float(observer.latitude_deg)
        obs_lon = normalize_longitude_east_deg(float(observer.longitude_deg))
        radius_m = self._session.crs_params.radius_m
        resolution_m = self.native_resolution_m
        uncertainty_m = self._session.spec.elevation_uncertainty_m

        samples_by_idx: dict[int, TerrainRaySample] = {}
        missing_indices: list[int] = []
        source_spans: list[str | None] = [None] * len(distances)

        for idx, dist_m in enumerate(distances):
            target_lat, target_lon = ray_point_on_sphere(
                obs_lat,
                obs_lon,
                azimuth_deg,
                dist_m,
                reference_radius_m=radius_m,
            )
            outcome = self.sample_lat_lon(target_lat, target_lon)
            if not outcome.valid or outcome.elevation_m is None:
                missing_indices.append(idx)
                continue
            coord = LunarCoordinate(
                latitude_deg=target_lat,
                longitude_deg=target_lon,
                elevation_datum_m=outcome.elevation_m,
            )
            samples_by_idx[idx] = TerrainRaySample(
                distance_m=dist_m,
                coordinate=coord,
                source_id=self.source_id,
                native_resolution_m=resolution_m,
                elevation_uncertainty_m=uncertainty_m,
                valid=True,
            )
            source_spans[idx] = self.source_id

        used_sources = (self.source_id,) if samples_by_idx else ()
        return build_ray_support(
            distances=distances,
            samples_by_index=samples_by_idx,
            missing_indices=missing_indices,
            source_span_ids=source_spans,
            maximum_distance_m=maximum_distance_m,
            ordered_source_ids=used_sources,
        )

    def get_elevation(
        self,
        bounds: tuple[float, float, float, float] | None = None,
        resolution_m: float | None = None,
    ) -> Any:
        """Return elevation sample or array within bounding box `(min_x, min_y, max_x, max_y)`."""
        self._require_active()
        ds = self._session.dataset
        if bounds is None:
            return ds.read(1, masked=False)
        min_x, min_y, max_x, max_y = bounds
        transform = ds.transform
        inv_transform = ~transform
        c_min, r_max = inv_transform @ (min_x, min_y)
        c_max, r_min = inv_transform @ (max_x, max_y)
        col_start = max(0, min(ds.width - 1, int(math.floor(min(c_min, c_max)))))
        col_end = max(1, min(ds.width, int(math.ceil(max(c_min, c_max)))))
        row_start = max(0, min(ds.height - 1, int(math.floor(min(r_min, r_max)))))
        row_end = max(1, min(ds.height, int(math.ceil(max(r_min, r_max)))))
        window = Window(
            col_start,
            row_start,
            max(1, col_end - col_start),
            max(1, row_end - row_start),
        )
        return ds.read(1, window=window, masked=False)

    def get_uncertainty(
        self,
        bounds: tuple[float, float, float, float] | None = None,
        resolution_m: float | None = None,
    ) -> Any:
        """Return uncertainty/error estimates if companion uncertainty raster is available."""
        self._require_active()
        if self._band_role is BandRole.UNCERTAINTY:
            return self.get_elevation(bounds=bounds, resolution_m=resolution_m)
        return None

    def get_metadata(self) -> dict[str, Any]:
        """Return standardized provenance, CRS, resolution, bounds, NoData, and layout metadata."""
        self._require_active()
        ds = self._session.dataset
        return {
            "source_id": self.source_id,
            "band_role": self._band_role.value,
            "native_resolution_m": self.native_resolution_m,
            "sampling_mode": self._sampling_mode.value,
            "boundary_edge_policy": self._boundary_edge_policy.value,
            "crs_wkt": ds.crs.to_wkt() if ds.crs else "",
            "bounds": (ds.bounds.left, ds.bounds.bottom, ds.bounds.right, ds.bounds.top),
            "dimensions": (ds.width, ds.height),
            "nodata": ds.nodata,
            "dtypes": tuple(ds.dtypes),
            "transform": tuple(ds.transform[:6]),
        }

    def cache_stats(self) -> dict[str, Any]:
        """Return tile cache statistics (hits, misses, evictions, memory bytes)."""
        self._require_active()
        return self._cache.stats()

    def clear_cache(self) -> None:
        """Evict all cached tiles and reset query counters."""
        self._require_active()
        self._cache.clear()
        self._cache.hits = 0
        self._cache.misses = 0
        self._cache.evictions = 0
