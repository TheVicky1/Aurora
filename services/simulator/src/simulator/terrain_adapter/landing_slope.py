"""Configurable, uncertainty-aware landing slope assessment module over real lunar terrain."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.windows import Window

from simulator.contracts import LunarCoordinate
from simulator.geodesy import (
    forward_polar_stereographic,
    normalize_longitude_east_deg,
    parse_lunar_polar_stereographic_crs,
)


class SlopeSafetyClassification(str, Enum):
    """Uncertainty-aware slope classification category for individual terrain cells."""

    CLEARLY_ACCEPTABLE = "CLEARLY_ACCEPTABLE"
    NEAR_THRESHOLD_UNCERTAIN = "NEAR_THRESHOLD_UNCERTAIN"
    CLEARLY_HAZARDOUS = "CLEARLY_HAZARDOUS"


class FootprintSafetyDetermination(str, Enum):
    """Overall safety verdict for an entire landing footprint area."""

    SUITABLE_UNDER_CONFIGURED_SLOPE_CRITERIA = "SUITABLE_UNDER_CONFIGURED_SLOPE_CRITERIA"
    SUITABLE = "SUITABLE_UNDER_CONFIGURED_SLOPE_CRITERIA"
    MARGINAL_UNCERTAIN = "MARGINAL_UNCERTAIN"
    UNACCEPTABLE_HAZARDOUS = "UNACCEPTABLE_HAZARDOUS"


@dataclass(frozen=True)
class LandingSlopeConfig:
    """Mission-specific landing slope assessment parameters."""

    nominal_max_slope_deg: float = 10.0  # Standard mission landing limit (degrees)
    critical_max_slope_deg: float = 15.0  # Abort / structural tip-over limit (degrees)
    footprint_radius_m: float = 25.0  # Evaluation circle radius around landing center (metres)
    confidence_k: float = 1.96  # Gaussian multiplier for confidence (1.96 for 95% two-sided)
    required_acceptable_fraction: float = 0.95  # Required fraction of clearly acceptable area
    max_hazardous_fraction: float = 0.01  # Maximum allowable hazardous fraction (1%)

    def __post_init__(self) -> None:
        """Validate positive thresholds, finite geometry, and monotonic limits."""
        if not (0.0 < self.nominal_max_slope_deg < self.critical_max_slope_deg < 90.0):
            raise ValueError("Slope limits must satisfy 0 < nominal < critical < 90 degrees.")
        if self.footprint_radius_m <= 0.0 or not math.isfinite(self.footprint_radius_m):
            raise ValueError("Footprint radius must be strictly positive and finite.")
        if not (0.5 <= self.confidence_k <= 5.0):
            raise ValueError("Confidence multiplier k must be in [0.5, 5.0].")
        if not (0.0 < self.required_acceptable_fraction <= 1.0):
            raise ValueError("required_acceptable_fraction must be in (0.0, 1.0].")
        if not (0.0 <= self.max_hazardous_fraction < 1.0):
            raise ValueError("max_hazardous_fraction must be in [0.0, 1.0).")


@dataclass(frozen=True)
class LandingFootprintAssessment:
    """Quantitative assessment output for a candidate landing footprint."""

    center_coordinate: LunarCoordinate
    footprint_radius_m: float
    evaluated_cell_count: int
    mean_slope_deg: float
    median_slope_deg: float
    max_slope_deg: float
    p95_slope_deg: float
    mean_slope_error_deg: float
    max_slope_error_deg: float
    clearly_acceptable_fraction: float
    uncertain_fraction: float
    clearly_hazardous_fraction: float
    safety_determination: FootprintSafetyDetermination
    nominal_threshold_deg: float
    critical_threshold_deg: float
    confidence_k: float

    def to_dict(self) -> dict[str, Any]:
        """Convert assessment result to JSON-serializable dictionary."""
        return {
            "center_coordinate": {
                "latitude_deg": float(self.center_coordinate.latitude_deg),
                "longitude_deg": float(self.center_coordinate.longitude_deg),
                "elevation_datum_m": self.center_coordinate.elevation_datum_m,
            },
            "footprint_radius_m": self.footprint_radius_m,
            "evaluated_cell_count": self.evaluated_cell_count,
            "mean_slope_deg": self.mean_slope_deg,
            "median_slope_deg": self.median_slope_deg,
            "max_slope_deg": self.max_slope_deg,
            "p95_slope_deg": self.p95_slope_deg,
            "mean_slope_error_deg": self.mean_slope_error_deg,
            "max_slope_error_deg": self.max_slope_error_deg,
            "clearly_acceptable_fraction": self.clearly_acceptable_fraction,
            "uncertain_fraction": self.uncertain_fraction,
            "clearly_hazardous_fraction": self.clearly_hazardous_fraction,
            "safety_determination": self.safety_determination.value,
            "nominal_threshold_deg": self.nominal_threshold_deg,
            "critical_threshold_deg": self.critical_threshold_deg,
            "confidence_k": self.confidence_k,
        }


class LandingSlopeAssessor:
    """Evaluates spatial slope safety over landing footprints using LOLA rasters."""

    def __init__(self, slope_raster_path: Path, slope_error_raster_path: Path) -> None:
        self.slope_path = Path(slope_raster_path)
        self.slope_err_path = Path(slope_error_raster_path)
        if not self.slope_path.is_file():
            raise FileNotFoundError(f"Slope raster not found: {self.slope_path}")
        if not self.slope_err_path.is_file():
            raise FileNotFoundError(f"Slope error raster not found: {self.slope_err_path}")

    def assess_footprint(
        self,
        center: LunarCoordinate,
        config: LandingSlopeConfig | None = None,
    ) -> LandingFootprintAssessment:
        """Evaluate terrain slope and slope error within footprint radius around coordinate."""
        cfg = config or LandingSlopeConfig()
        lat = float(center.latitude_deg)
        lon = normalize_longitude_east_deg(float(center.longitude_deg))

        with rasterio.open(self.slope_path) as ds_slp, rasterio.open(self.slope_err_path) as ds_err:
            crs_params = parse_lunar_polar_stereographic_crs(ds_slp.crs)
            center_x, center_y = forward_polar_stereographic(lat, lon, crs_params)

            # Determine spatial window enclosing the footprint disk
            r = cfg.footprint_radius_m
            inv_trans = ~ds_slp.transform
            col_min, row_max = inv_trans @ (center_x - r, center_y - r)
            col_max, row_min = inv_trans @ (center_x + r, center_y + r)

            c0 = max(0, int(math.floor(min(col_min, col_max))))
            c1 = min(ds_slp.width, int(math.ceil(max(col_min, col_max))))
            r0 = max(0, int(math.floor(min(row_min, row_max))))
            r1 = min(ds_slp.height, int(math.ceil(max(row_min, row_max))))

            if c1 <= c0 or r1 <= r0:
                raise ValueError(
                    f"Candidate coordinate ({lat}, {lon}) is outside slope raster extent."
                )

            win = Window(c0, r0, c1 - c0, r1 - r0)
            slp_block = ds_slp.read(1, window=win, masked=False)
            err_block = ds_err.read(1, window=win, masked=False)

            # Build pixel coordinate grids in projected metres (pixel center convention)
            t = ds_slp.transform
            cols = np.arange(c0, c1) + 0.5
            rows = np.arange(r0, r1) + 0.5
            grid_x = t.c + cols * t.a
            grid_y = t.f + rows * t.e
            gx, gy = np.meshgrid(grid_x, grid_y)

            # Distance from footprint center
            dist_sq = (gx - center_x) ** 2 + (gy - center_y) ** 2
            mask = dist_sq <= (r * r)

            valid_mask = mask & np.isfinite(slp_block) & np.isfinite(err_block)
            if ds_slp.nodata is not None:
                valid_mask &= slp_block != ds_slp.nodata
            if ds_err.nodata is not None:
                valid_mask &= err_block != ds_err.nodata

            slp_vals = slp_block[valid_mask]
            err_vals = err_block[valid_mask]

            if len(slp_vals) == 0:
                raise ValueError(f"No valid slope pixels found inside footprint radius of {r}m.")

            k = cfg.confidence_k
            nom = cfg.nominal_max_slope_deg
            crit = cfg.critical_max_slope_deg

            # Uncertainty bounds:
            # theta_upper = theta + k*sigma, theta_lower = max(0, theta - k*sigma)
            upper_bounds = slp_vals + k * err_vals
            lower_bounds = np.maximum(0.0, slp_vals - k * err_vals)

            # Uncertainty-aware classification
            is_acceptable = upper_bounds <= nom
            is_hazardous = (lower_bounds > nom) | (slp_vals > crit)
            is_uncertain = ~is_acceptable & ~is_hazardous

            total = float(len(slp_vals))
            f_acc = float(np.sum(is_acceptable)) / total
            f_haz = float(np.sum(is_hazardous)) / total
            f_unc = float(np.sum(is_uncertain)) / total

            # Overall determination
            max_slp = float(np.max(slp_vals))
            if f_haz > cfg.max_hazardous_fraction or max_slp > crit:
                verdict = FootprintSafetyDetermination.UNACCEPTABLE_HAZARDOUS
            elif f_acc >= cfg.required_acceptable_fraction:
                verdict = FootprintSafetyDetermination.SUITABLE
            else:
                verdict = FootprintSafetyDetermination.MARGINAL_UNCERTAIN

            return LandingFootprintAssessment(
                center_coordinate=center,
                footprint_radius_m=r,
                evaluated_cell_count=len(slp_vals),
                mean_slope_deg=float(np.mean(slp_vals)),
                median_slope_deg=float(np.median(slp_vals)),
                max_slope_deg=max_slp,
                p95_slope_deg=float(np.percentile(slp_vals, 95)),
                mean_slope_error_deg=float(np.mean(err_vals)),
                max_slope_error_deg=float(np.max(err_vals)),
                clearly_acceptable_fraction=f_acc,
                uncertain_fraction=f_unc,
                clearly_hazardous_fraction=f_haz,
                safety_determination=verdict,
                nominal_threshold_deg=nom,
                critical_threshold_deg=crit,
                confidence_k=k,
            )
