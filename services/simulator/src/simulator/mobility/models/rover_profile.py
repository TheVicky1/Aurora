"""Standard rover profiles and cryptographic parameter hashing."""

from __future__ import annotations

import hashlib
import json

from simulator.mobility.contracts.models import RoverProfile


def compute_rover_profile_hash(profile: RoverProfile) -> str:
    """Compute deterministic SHA-256 fingerprint for a rover profile's physical limits."""
    payload = {
        "profile_id": profile.profile_id,
        "mass_kg": round(profile.mass_kg, 4),
        "max_incline_deg": round(profile.max_incline_deg, 4),
        "caution_incline_deg": round(profile.caution_incline_deg, 4),
        "max_roughness_m": round(profile.max_roughness_m, 4),
        "caution_roughness_m": round(profile.caution_roughness_m, 4),
        "clearance_m": round(profile.clearance_m, 4),
        "wheel_diameter_m": round(profile.wheel_diameter_m, 4),
        "nominal_speed_mps": round(profile.nominal_speed_mps, 4),
        "min_speed_mps": round(profile.min_speed_mps, 4),
        "base_power_w": round(profile.base_power_w, 4),
        "drive_efficiency": round(profile.drive_efficiency, 4),
        "rolling_resistance_coeff": round(profile.rolling_resistance_coeff, 4),
        "battery_capacity_wh": round(profile.battery_capacity_wh, 4),
        "min_safe_battery_soc": round(profile.min_safe_battery_soc, 4),
        "solar_panel_area_m2": round(profile.solar_panel_area_m2, 4),
        "solar_panel_efficiency": round(profile.solar_panel_efficiency, 4),
        "safety_margin_cells": profile.safety_margin_cells,
    }
    encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


# ---------------------------------------------------------------------------
# Standard Canonical Rover Presets
# ---------------------------------------------------------------------------
STANDARD_POLAR_ROVER = RoverProfile(
    profile_id="ROVER_POLAR_STD_V1",
    name="Standard Lunar Polar Exploration Rover",
    mass_kg=250.0,
    max_incline_deg=15.0,
    caution_incline_deg=10.5,
    max_roughness_m=0.35,
    caution_roughness_m=0.25,
    clearance_m=0.25,
    wheel_diameter_m=0.50,
    nominal_speed_mps=0.05,
    min_speed_mps=0.01,
    base_power_w=60.0,
    drive_efficiency=0.75,
    rolling_resistance_coeff=0.05,
    battery_capacity_wh=1000.0,
    min_safe_battery_soc=0.20,
    solar_panel_area_m2=1.20,
    solar_panel_efficiency=0.28,
    safety_margin_cells=1,
)

VIPER_CLASS_ROVER = RoverProfile(
    profile_id="ROVER_VIPER_CLASS_V1",
    name="VIPER-Class Volatiles Prospecting Rover",
    mass_kg=450.0,
    max_incline_deg=15.0,
    caution_incline_deg=10.0,
    max_roughness_m=0.30,
    caution_roughness_m=0.20,
    clearance_m=0.30,
    wheel_diameter_m=0.50,
    nominal_speed_mps=0.04,
    min_speed_mps=0.01,
    base_power_w=90.0,
    drive_efficiency=0.70,
    rolling_resistance_coeff=0.06,
    battery_capacity_wh=1200.0,
    min_safe_battery_soc=0.25,
    solar_panel_area_m2=1.50,
    solar_panel_efficiency=0.28,
    safety_margin_cells=1,
)

LIGHT_SCOUT_ROVER = RoverProfile(
    profile_id="ROVER_LIGHT_SCOUT_V1",
    name="Lightweight Fast Surface Scout",
    mass_kg=60.0,
    max_incline_deg=18.0,
    caution_incline_deg=12.0,
    max_roughness_m=0.25,
    caution_roughness_m=0.18,
    clearance_m=0.18,
    wheel_diameter_m=0.30,
    nominal_speed_mps=0.10,
    min_speed_mps=0.02,
    base_power_w=25.0,
    drive_efficiency=0.80,
    rolling_resistance_coeff=0.04,
    battery_capacity_wh=450.0,
    min_safe_battery_soc=0.15,
    solar_panel_area_m2=0.60,
    solar_panel_efficiency=0.30,
    safety_margin_cells=0,
)
