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
    vertical_uncertainty_m: float | None = None,
    max_vertical_uncertainty_m: float | None = None,
) -> float:
    """Normalize evidence completeness and uncertainty into [0.0, 1.0].

    Penalizes incomplete terrain/illumination coverage and scales penalty continuously
    based on the magnitude of vertical measurement uncertainty relative to mission tolerance:
    - If unmeasured: 25% penalty (0.25) reflecting lack of empirical error bounds.
    - If measured: continuous penalty in [0.0, 0.20] proportional to
      (vertical_uncertainty_m / max_vertical_uncertainty_m).
    """
    min_cov = min(terrain_coverage_fraction, illumination_coverage_fraction)
    if not has_measured_uncertainty or vertical_uncertainty_m is None:
        penalty = 0.25
    else:
        if max_vertical_uncertainty_m is not None and max_vertical_uncertainty_m > 0.0:
            ratio = min(1.0, max(0.0, vertical_uncertainty_m / max_vertical_uncertainty_m))
            penalty = 0.20 * ratio
        else:
            penalty = 0.05
    score = min_cov * (1.0 - penalty)
    return float(max(0.0, min(1.0, score)))
