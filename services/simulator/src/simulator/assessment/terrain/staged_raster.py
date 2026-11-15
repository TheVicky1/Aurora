"""Internal terrain evidence extraction from an admitted, verified elevation raster."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from rasterio.windows import Window

from simulator.assessment.candidate.models import LandingFootprint
from simulator.assessment.contracts import FootprintShape, FootprintTerrainStatistics
from simulator.assessment.terrain.evaluator import FootprintTerrainEvaluator
from simulator.data_validation.models import BandRole
from simulator.geodesy import forward_polar_stereographic
from simulator.terrain_adapter.real_store import VerifiedRealRasterSession

_MAX_WINDOW_CELLS = 100_000


@dataclass(frozen=True)
class StagedTerrainEvidence:
    """Private evidence record; publish only through a separately approved policy."""

    footprint: LandingFootprint
    projected_center_m: tuple[float, float]
    source_id: str
    source_sha256: str
    pixel_size_m: float
    slope_threshold_deg: float
    statistics: FootprintTerrainStatistics


def extract_staged_terrain(
    session: VerifiedRealRasterSession,
    footprint: LandingFootprint,
    slope_threshold_deg: float,
) -> StagedTerrainEvidence:
    """Sample an approved planetocentric footprint from a pinned elevation source.

    The caller must establish candidate identity and coordinate frame. This function
    accepts an internal raster lease, never a path obtained from an HTTP request.
    """
    if session.spec.band_role is not BandRole.ELEVATION or session.sha256_check_count == 0:
        raise ValueError("A checksum-verified elevation source is required.")
    if (
        session.spec.expected_sha256 is None
        or session.spec.expected_sha256.lower() != session.dataset_checksum_sha256
    ):
        raise ValueError("The elevation source must match its approved digest.")
    if footprint.shape is not FootprintShape.CIRCULAR or footprint.radius_m is None:
        raise ValueError("Only circular footprints are supported for staged terrain.")
    if not 0 < slope_threshold_deg < 90:
        raise ValueError("Slope threshold must be between zero and ninety degrees.")

    dataset = session.dataset
    geometry = session.grid
    resolution = float(geometry.transform.a)
    if not math.isclose(resolution, -geometry.transform.e, rel_tol=1e-10):
        raise ValueError("Staged terrain requires square pixels.")
    scale, offset = dataset.scales[0], dataset.offsets[0]
    if not math.isfinite(scale) or scale <= 0 or not math.isfinite(offset):
        raise ValueError("Invalid elevation scale or offset.")

    x, y = forward_polar_stereographic(
        footprint.center_latitude_deg, footprint.center_longitude_deg, session.crs_params
    )
    col, row = geometry.projected_to_cell_coords(x, y)
    radius_pixels = footprint.radius_m / resolution
    if not math.isfinite(radius_pixels) or radius_pixels > math.sqrt(_MAX_WINDOW_CELLS):
        raise ValueError("Footprint exceeds the terrain sampling budget.")
    # The halo ensures all selected cells use central differences.
    c0, c1 = math.floor(col - radius_pixels) - 1, math.ceil(col + radius_pixels) + 1
    r0, r1 = math.floor(row - radius_pixels) - 1, math.ceil(row + radius_pixels) + 1
    if (r1 - r0) * (c1 - c0) > _MAX_WINDOW_CELLS:
        raise ValueError("Footprint exceeds the terrain sampling budget.")

    dx = np.arange(c0, c1) + 0.5 - col
    dy = np.arange(r0, r1) + 0.5 - row
    footprint_mask = np.hypot(dx[None, :], dy[:, None]) <= radius_pixels
    elevation = np.full(footprint_mask.shape, np.nan)
    left, right = max(c0, 0), min(c1, geometry.width)
    top, bottom = max(r0, 0), min(r1, geometry.height)
    if left < right and top < bottom:
        pixels = dataset.read(
            1,
            window=Window(left, top, right - left, bottom - top),
            masked=True,
            out_dtype="float64",
        )
        elevation[top - r0 : bottom - r0, left - c0 : right - c0] = (
            pixels.filled(np.nan) * scale + offset
        )

    stats = FootprintTerrainEvaluator().evaluate_grid(
        elevation,
        resolution,
        footprint,
        slope_threshold_deg,
        session.spec.elevation_uncertainty_m,
        footprint_cell_mask=footprint_mask,
    )
    session.verify_unchanged_before_commit()
    return StagedTerrainEvidence(
        footprint=footprint,
        projected_center_m=(x, y),
        source_id=session.spec.source_id,
        source_sha256=session.dataset_checksum_sha256,
        pixel_size_m=resolution,
        slope_threshold_deg=slope_threshold_deg,
        statistics=stats,
    )
