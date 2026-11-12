"""Explicit, versioned scoring criterion normalization functions for Project Aurora Gate G6."""

from __future__ import annotations


def normalize_slope_score(observed_slope_deg: float, max_allowed_slope_deg: float) -> float:
    """Normalize slope preference into [0.0, 1.0], where lower slope yields a higher score."""
    if max_allowed_slope_deg <= 0.0:
        return 0.0
    val = 1.0 - (observed_slope_deg / max_allowed_slope_deg)
    return float(max(0.0, min(1.0, val)))


def normalize_roughness_score(observed_roughness_m: float, max_allowed_roughness_m: float) -> float:
    """Normalize roughness into [0.0, 1.0], where lower roughness yields a higher score."""
    if max_allowed_roughness_m <= 0.0:
        return 0.0
    val = 1.0 - (observed_roughness_m / max_allowed_roughness_m)
    return float(max(0.0, min(1.0, val)))


def normalize_illumination_score(
    observed_illum_fraction: float, required_illum_fraction: float
) -> float:
    """Normalize solar illumination into [0.0, 1.0], where higher sunlight yields higher score."""
    if required_illum_fraction <= 0.0:
        return 1.0
    # Reaching or exceeding required fraction achieves 1.0
    val = observed_illum_fraction / required_illum_fraction
    return float(max(0.0, min(1.0, val)))


def normalize_shadow_duration_score(
    observed_darkness_seconds: float, max_allowed_darkness_seconds: float
) -> float:
    """Normalize continuous darkness into [0.0, 1.0], where shorter darkness yields higher score."""
    if max_allowed_darkness_seconds <= 0.0:
        return 0.0 if observed_darkness_seconds > 0.0 else 1.0
    val = 1.0 - (observed_darkness_seconds / max_allowed_darkness_seconds)
    return float(max(0.0, min(1.0, val)))


def normalize_data_confidence_score(
    terrain_coverage_fraction: float,
    illumination_coverage_fraction: float,
    has_measured_uncertainty: bool = True,
) -> float:
    """Normalize data confidence into [0.0, 1.0], penalizing missing coverage."""
    min_cov = min(terrain_coverage_fraction, illumination_coverage_fraction)
    penalty = 0.0 if has_measured_uncertainty else 0.10
    score = min_cov * (1.0 - penalty)
    return float(max(0.0, min(1.0, score)))
