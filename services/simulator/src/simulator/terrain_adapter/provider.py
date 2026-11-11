"""Deterministic M1 synthetic-grid terrain provider; not real lunar support."""

from __future__ import annotations

import math
from pathlib import Path

import rasterio
from rasterio.errors import RasterioError
from rasterio.windows import Window

from simulator.contracts import LunarCoordinate
from simulator.data_validation.models import CoverageState
from simulator.horizon.engine import LUNAR_REFERENCE_RADIUS_M, _expected_sample_distances
from simulator.horizon.models import (
    DistanceInterval,
    RaySupportInterval,
    TerrainRaySample,
    TerrainRaySupport,
)
from simulator.terrain_adapter.binding import (
    SYNTHETIC_COORDINATE_MODEL,
    SyntheticRasterBinding,
    SyntheticRasterLease,
)
from simulator.terrain_adapter.snapshot import SyntheticRasterSnapshot

_DISTANCE_TOLERANCE_M = 1e-3


class SyntheticAdapterError(RuntimeError):
    """Raised for fail-closed M1 raster metadata or mapping failures."""


class SyntheticDatasetIntegrityError(SyntheticAdapterError):
    """A typed shared fixture failure safe for M1 callers to classify."""


def _destination(
    observer: LunarCoordinate, azimuth_deg: float, distance_m: float
) -> LunarCoordinate:
    """Return the synthetic longitude/latitude path from D1-05 spherical geometry."""
    angular_distance = distance_m / LUNAR_REFERENCE_RADIUS_M
    latitude = math.radians(observer.latitude_deg)
    longitude = math.radians(observer.longitude_deg)
    bearing = math.radians(azimuth_deg)
    target_latitude = math.asin(
        math.sin(latitude) * math.cos(angular_distance)
        + math.cos(latitude) * math.sin(angular_distance) * math.cos(bearing)
    )
    target_longitude = longitude + math.atan2(
        math.sin(bearing) * math.sin(angular_distance) * math.cos(latitude),
        math.cos(angular_distance) - math.sin(latitude) * math.sin(target_latitude),
    )
    longitude_deg = math.degrees(target_longitude)
    latitude_deg = math.degrees(target_latitude)
    if not -180.0 < longitude_deg < 180.0 or abs(latitude_deg) >= 90.0:
        raise SyntheticAdapterError("synthetic fixture rays must not cross poles or antimeridian")
    return LunarCoordinate(latitude_deg=latitude_deg, longitude_deg=longitude_deg, height_m=0.0)


def _evidence_cells(
    distances: tuple[float, ...], maximum_distance_m: float
) -> tuple[tuple[float, float], ...]:
    """Partition [0, range] into endpoint-inclusive midpoint evidence cells."""
    cells: list[tuple[float, float]] = []
    for index, distance in enumerate(distances):
        start = 0.0 if index == 0 else (distances[index - 1] + distance) / 2.0
        end = (
            maximum_distance_m
            if index == len(distances) - 1
            else (distance + distances[index + 1]) / 2.0
        )
        if end <= start:
            raise SyntheticAdapterError("synthetic evidence partition is invalid")
        cells.append((start, end))
    return tuple(cells)


def _merged_intervals(
    cells: list[tuple[float, float]],
    *,
    source_id: str | None,
    valid: bool,
) -> tuple[DistanceInterval, ...] | tuple[RaySupportInterval, ...]:
    """Merge adjacent same-kind midpoint cells without inventing support."""
    if not cells:
        return ()
    merged: list[tuple[float, float]] = []
    for start, end in cells:
        if merged and start <= merged[-1][1] + _DISTANCE_TOLERANCE_M:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    if valid:
        return tuple(RaySupportInterval(start, end, source_id) for start, end in merged)
    return tuple(DistanceInterval(start, end) for start, end in merged)


class RegisteredRasterTerrainProvider:
    """M1 provider reading exactly one verified request-local synthetic snapshot."""

    def __init__(
        self,
        binding: SyntheticRasterBinding,
        lease: SyntheticRasterLease,
        snapshot: SyntheticRasterSnapshot,
    ) -> None:
        """Bind a synthetic terrain provider to an active lease and snapshot."""
        if lease.binding != binding:
            raise SyntheticAdapterError("synthetic provider binding and lease do not match")
        self._binding = binding
        self._lease = lease
        self._snapshot = snapshot

    @property
    def binding(self) -> SyntheticRasterBinding:
        return self._binding

    def invalidate(self) -> None:
        """Close this provider's lifecycle; it owns no persistent Rasterio handle."""
        self._lease.invalidate()

    def _verified_path(self) -> Path:
        """Re-verify lease activity and snapshot checksum integrity before raster reads."""
        self._lease.require_active()
        try:
            self._snapshot.verify()
            return self._snapshot.path
        except Exception as error:
            if isinstance(error, SyntheticAdapterError):
                raise
            raise SyntheticDatasetIntegrityError(
                "verified synthetic snapshot is unavailable"
            ) from None

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
    ) -> TerrainRaySupport:
        """Sample exact D1-05 grid positions using approved synthetic cell containment."""
        path = self._verified_path()
        distances = _expected_sample_distances(maximum_distance_m, sampling_interval_m)
        cells = _evidence_cells(distances, maximum_distance_m)
        samples: list[TerrainRaySample] = []
        valid_cells: list[tuple[float, float]] = []
        missing_cells: list[tuple[float, float]] = []
        try:
            with rasterio.open(path) as dataset:
                tags = dataset.tags()
                transform = dataset.transform
                if (
                    tags.get("SYNTHETIC") != "true"
                    or tags.get("SYNTHETIC_COORDINATE_MODEL") != SYNTHETIC_COORDINATE_MODEL
                    or tags.get("AREA_OR_POINT") != "Area"
                    or transform.b != 0
                    or transform.d != 0
                    or transform.a <= 0
                    or transform.e >= 0
                    or dataset.width != self._binding.width
                    or dataset.height != self._binding.height
                ):
                    raise SyntheticDatasetIntegrityError("unsupported synthetic raster metadata")
                for distance, (start, end) in zip(distances, cells, strict=True):
                    coordinate = _destination(observer, azimuth_deg, distance)
                    column_float = (coordinate.longitude_deg - transform.c) / transform.a
                    row_float = (coordinate.latitude_deg - transform.f) / transform.e
                    # Half-open bounds: left/top are included; right/bottom are excluded.
                    if not (
                        0.0 <= column_float < dataset.width and 0.0 <= row_float < dataset.height
                    ):
                        missing_cells.append((start, end))
                        continue
                    column = math.floor(column_float)
                    row = math.floor(row_float)
                    value = float(dataset.read(1, window=Window(column, row, 1, 1))[0, 0])
                    if not math.isfinite(value) or (
                        dataset.nodata is not None and value == dataset.nodata
                    ):
                        missing_cells.append((start, end))
                        continue
                    # Pass raster sample elevation through explicit signed elevation_datum_m.
                    samples.append(
                        TerrainRaySample(
                            distance,
                            coordinate.model_copy(update={"elevation_datum_m": value}),
                            source_id=self._binding.manifest_identity,
                        )
                    )
                    valid_cells.append((start, end))
        except SyntheticAdapterError:
            raise
        except RasterioError:
            raise SyntheticDatasetIntegrityError(
                "unable to read verified synthetic raster"
            ) from None

        missing_intervals = _merged_intervals(missing_cells, source_id=None, valid=False)
        support_intervals = _merged_intervals(
            valid_cells, source_id=self._binding.manifest_identity, valid=True
        )
        if not samples:
            return TerrainRaySupport(
                (),
                CoverageState.UNKNOWN,
                maximum_distance_m,
                missing_intervals,
                (),
                support_intervals,
            )
        coverage = CoverageState.COMPLETE if not missing_intervals else CoverageState.PARTIAL
        return TerrainRaySupport(
            tuple(samples),
            coverage,
            maximum_distance_m,
            missing_intervals,
            (self._binding.manifest_identity,),
            support_intervals,
        )
