"""Tests for configurable, uncertainty-aware landing slope assessment module."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from simulator.contracts import LunarCoordinate
from simulator.geodesy import canonical_south_pole_crs
from simulator.terrain_adapter.landing_slope import (
    FootprintSafetyDetermination,
    LandingSlopeAssessor,
    LandingSlopeConfig,
)


def _write_polar_tif(
    path: Path,
    arr: np.ndarray,
    origin_x: float = -100.0,
    origin_y: 100.0 = 100.0,
    pixel_size_m: float = 5.0,
) -> Path:
    profile = {
        "driver": "GTiff",
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "count": 1,
        "dtype": "float32",
        "crs": canonical_south_pole_crs(),
        "transform": from_origin(origin_x, origin_y, pixel_size_m, pixel_size_m),
        "nodata": -9999.0,
        "tiled": False,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr.astype(np.float32), 1)
    return path


def test_landing_slope_config_validation() -> None:
    """Verify input validation for mission-specific slope thresholds and footprint parameters."""
    cfg = LandingSlopeConfig(
        nominal_max_slope_deg=10.0,
        critical_max_slope_deg=15.0,
        footprint_radius_m=30.0,
        confidence_k=2.0,
    )
    assert cfg.nominal_max_slope_deg == 10.0
    assert cfg.critical_max_slope_deg == 15.0

    with pytest.raises(ValueError, match="Slope limits must satisfy"):
        LandingSlopeConfig(nominal_max_slope_deg=20.0, critical_max_slope_deg=10.0)

    with pytest.raises(ValueError, match="Footprint radius must be strictly positive"):
        LandingSlopeConfig(footprint_radius_m=-5.0)

    with pytest.raises(ValueError, match="Confidence multiplier k"):
        LandingSlopeConfig(confidence_k=10.0)


def test_synthetic_footprint_clearly_acceptable_suitable(tmp_path: Path) -> None:
    """Flat terrain (3 deg slope, 0.2 deg error) must be classified SUITABLE."""
    # 40x40 grid (200m x 200m at 5m resolution)
    slp_path = _write_polar_tif(tmp_path / "slp.tif", np.full((40, 40), 3.0))
    err_path = _write_polar_tif(tmp_path / "err.tif", np.full((40, 40), 0.2))

    assessor = LandingSlopeAssessor(slp_path, err_path)
    center = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=0.0)
    cfg = LandingSlopeConfig(nominal_max_slope_deg=10.0, footprint_radius_m=25.0)

    res = assessor.assess_footprint(center, cfg)
    assert res.safety_determination == FootprintSafetyDetermination.SUITABLE
    assert res.clearly_acceptable_fraction == 1.0
    assert res.clearly_hazardous_fraction == 0.0
    assert res.uncertain_fraction == 0.0
    assert res.mean_slope_deg == pytest.approx(3.0)
    assert res.mean_slope_error_deg == pytest.approx(0.2)
    assert res.evaluated_cell_count > 50


def test_synthetic_footprint_clearly_hazardous_unacceptable(tmp_path: Path) -> None:
    """Steep terrain (18 deg slope, 0.5 deg error) must be classified UNACCEPTABLE."""
    slp_path = _write_polar_tif(tmp_path / "slp.tif", np.full((40, 40), 18.0))
    err_path = _write_polar_tif(tmp_path / "err.tif", np.full((40, 40), 0.5))

    assessor = LandingSlopeAssessor(slp_path, err_path)
    center = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=0.0)
    cfg = LandingSlopeConfig(nominal_max_slope_deg=10.0, critical_max_slope_deg=15.0)

    res = assessor.assess_footprint(center, cfg)
    assert res.safety_determination == FootprintSafetyDetermination.UNACCEPTABLE_HAZARDOUS
    assert res.clearly_hazardous_fraction == 1.0
    assert res.clearly_acceptable_fraction == 0.0


def test_synthetic_footprint_near_threshold_uncertain_marginal(tmp_path: Path) -> None:
    """Slope near nominal limit must be classified MARGINAL_UNCERTAIN."""
    slp_path = _write_polar_tif(tmp_path / "slp.tif", np.full((40, 40), 9.5))
    err_path = _write_polar_tif(tmp_path / "err.tif", np.full((40, 40), 1.5))

    assessor = LandingSlopeAssessor(slp_path, err_path)
    center = LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=0.0)
    cfg = LandingSlopeConfig(nominal_max_slope_deg=10.0, confidence_k=1.96)

    res = assessor.assess_footprint(center, cfg)
    assert res.safety_determination == FootprintSafetyDetermination.MARGINAL_UNCERTAIN
    assert res.uncertain_fraction == 1.0
    assert res.clearly_acceptable_fraction == 0.0
    assert res.clearly_hazardous_fraction == 0.0


def test_real_site01_landing_slope_assessment_if_staged() -> None:
    """Empirically evaluate real 5m Site 01 slope and slope-error products if available."""
    repo_root = Path(__file__).resolve().parents[3]
    slp_path = repo_root / "data" / "raw" / "lola" / "site01" / "Site01_final_adj_5mpp_slp.tif"
    err_path = repo_root / "data" / "raw" / "lola" / "site01" / "Site01_final_adj_5mpp_slperr.tif"

    if not slp_path.is_file() or not err_path.is_file():
        pytest.skip("Site 01 real slope products not staged.")

    assessor = LandingSlopeAssessor(slp_path, err_path)
    # Connecting Ridge Summit coordinates
    center = LunarCoordinate(
        latitude_deg=-89.46316,
        longitude_deg=-137.48955,
        elevation_datum_m=1944.83,
    )
    cfg = LandingSlopeConfig(
        nominal_max_slope_deg=10.0,
        critical_max_slope_deg=15.0,
        footprint_radius_m=25.0,
        confidence_k=1.96,
    )
    assessment = assessor.assess_footprint(center, cfg)
    assert assessment.evaluated_cell_count > 60
    assert 0.0 <= assessment.mean_slope_deg <= 45.0
    assert 0.0 <= assessment.mean_slope_error_deg <= 10.0
    assert assessment.safety_determination in {
        FootprintSafetyDetermination.SUITABLE,
        FootprintSafetyDetermination.MARGINAL_UNCERTAIN,
        FootprintSafetyDetermination.UNACCEPTABLE_HAZARDOUS,
    }
    d = assessment.to_dict()
    assert "safety_determination" in d
    assert d["footprint_radius_m"] == 25.0
