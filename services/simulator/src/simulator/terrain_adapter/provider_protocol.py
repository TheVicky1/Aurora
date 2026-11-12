"""Authoritative common terrain-provider protocol bridging synthetic, single-scale, and multi-scale lunar terrain."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from simulator.contracts import LunarCoordinate
from simulator.horizon.models import TerrainRaySupport


@runtime_checkable
class TerrainProvider(Protocol):
    """Authoritative common interface implemented by all single-scale and multi-scale terrain providers."""

    @property
    def source_id(self) -> str:
        """Unique identifier of the underlying terrain dataset, tier, or composite provider."""
        ...

    @property
    def native_resolution_m(self) -> float:
        """Nominal horizontal pixel resolution in metres (e.g. 5.0, 80.0, 240.0)."""
        ...

    def sample_lat_lon(self, latitude_deg: float, longitude_deg: float) -> Any:
        """Sample point elevation and valid/NoData status at spherical lunar (lat, lon) coordinates."""
        ...

    def sample_projected(self, x_m: float, y_m: float) -> Any:
        """Sample point elevation at projected polar stereographic coordinates (x, y) in metres."""
        ...

    def samples_for_ray(
        self,
        observer: LunarCoordinate,
        azimuth_deg: float,
        maximum_distance_m: float,
        sampling_interval_m: float,
    ) -> TerrainRaySupport:
        """Generate geodesic ray elevation samples along a great-circle azimuth and distance."""
        ...

    def get_elevation(
        self,
        bounds: tuple[float, float, float, float] | None = None,
        resolution_m: float | None = None,
    ) -> Any:
        """Return elevation sample or array within bounding box `(min_x, min_y, max_x, max_y)` at given resolution."""
        ...

    def get_uncertainty(
        self,
        bounds: tuple[float, float, float, float] | None = None,
        resolution_m: float | None = None,
    ) -> Any:
        """Return uncertainty/error estimates within bounding box if companion uncertainty raster is available."""
        ...

    def get_metadata(self) -> dict[str, Any]:
        """Return standardized provenance, CRS, resolution, bounds, NoData, and layout metadata."""
        ...

