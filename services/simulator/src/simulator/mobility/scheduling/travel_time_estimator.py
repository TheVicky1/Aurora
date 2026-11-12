"""Speed modulation and transit duration estimation under terrain incline and roughness."""

from __future__ import annotations

from simulator.mobility.contracts.models import RoverProfile


def estimate_traverse_speed(
    slope_deg: float,
    roughness_m: float,
    rover: RoverProfile,
) -> float:
    """Modulate traverse speed based on terrain slope and surface roughness.

    Speed is reduced as slope approaches rover.max_incline_deg or roughness approaches
    rover.max_roughness_m, down to rover.min_speed_mps.
    """
    s_ratio = min(1.0, max(0.0, slope_deg / rover.max_incline_deg))
    r_ratio = min(1.0, max(0.0, roughness_m / rover.max_roughness_m))

    speed_factor = max(0.2, 1.0 - 0.5 * s_ratio - 0.3 * r_ratio)
    speed = rover.nominal_speed_mps * speed_factor
    return max(rover.min_speed_mps, min(rover.nominal_speed_mps, speed))


def estimate_segment_duration(
    length_m: float,
    slope_deg: float,
    roughness_m: float,
    rover: RoverProfile,
) -> float:
    """Calculate segment transit duration in seconds."""
    speed = estimate_traverse_speed(slope_deg, roughness_m, rover)
    if speed <= 0.0:
        return float("inf")
    return length_m / speed
