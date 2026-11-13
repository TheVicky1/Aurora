"""Resource and energy budgeting engine for Project Aurora Gate M5.

Tracks power consumption across rover locomotion, baseline hotel systems, and
active science instruments, models validated solar generation, and accounts for
battery state-of-charge (SoC) margins and return-to-lander energy contingencies.
"""

from __future__ import annotations

import math

from simulator.mission_simulation.contracts import (
    ResourceBudgetSummary,
    ResourceConstraintConfiguration,
    SolarGenerationConfig,
    SolarGenerationModelType,
)
from simulator.mobility.contracts.models import RoverProfile, TraverseRoute


class ResourceBudgetEvaluator:
    """Computes comprehensive energy and resource budgets across a lunar surface mission."""

    @classmethod
    def calculate_locomotion_energy_wh(cls, routes: list[TraverseRoute]) -> float:
        """Sum total locomotion energy consumed across all planned traverse legs."""
        return sum(r.total_energy_consumed_wh for r in routes)

    @classmethod
    def calculate_hotel_energy_wh(cls, base_power_w: float, total_duration_sec: float) -> float:
        """Calculate continuous baseline avionics and hotel energy consumption in Wh."""
        return (base_power_w * total_duration_sec) / 3600.0

    @classmethod
    def calculate_science_energy_wh(cls, science_power_draws_w: list[tuple[float, float]]) -> float:
        """Calculate active instrumentation energy: sum(power_w * duration_sec / 3600)."""
        return sum((p_w * dur_sec) / 3600.0 for p_w, dur_sec in science_power_draws_w)

    @classmethod
    def estimate_solar_harvest_wh(
        cls,
        solar_config: SolarGenerationConfig,
        daylight_duration_sec: float,
        mean_solar_elevation_deg: float = 1.5,
    ) -> float:
        """Estimate solar power generation based on validated configuration."""
        if solar_config.model_type == SolarGenerationModelType.UNMODELLED:
            return 0.0

        if daylight_duration_sec <= 0.0:
            return 0.0

        # Lunar solar irradiance ~ 1361 W/m^2
        solar_constant_w_m2 = 1361.0
        elevation_rad = math.radians(max(0.0, mean_solar_elevation_deg))
        # At lunar south pole, low grazing angles prevail
        incident_flux = solar_constant_w_m2 * math.sin(elevation_rad)

        generation_w = (
            incident_flux
            * solar_config.panel_area_m2
            * solar_config.panel_efficiency
            * solar_config.dust_degradation_factor
        )
        return (generation_w * daylight_duration_sec) / 3600.0

    @classmethod
    def evaluate_budget(
        cls,
        rover_profile: RoverProfile,
        constraints: ResourceConstraintConfiguration,
        routes: list[TraverseRoute],
        total_mission_duration_sec: float,
        science_dwells: list[tuple[float, float]],  # (power_w, duration_sec)
        return_route: TraverseRoute | None = None,
        solar_config: SolarGenerationConfig | None = None,
        daylight_duration_sec: float = 0.0,
    ) -> ResourceBudgetSummary:
        """Perform end-to-end mission resource accounting."""
        initial_wh = constraints.initial_battery_wh
        initial_soc = 1.0  # Mission begins at full charge

        locomotion_wh = cls.calculate_locomotion_energy_wh(routes)
        hotel_wh = cls.calculate_hotel_energy_wh(
            rover_profile.base_power_w, total_mission_duration_sec
        )
        science_wh = cls.calculate_science_energy_wh(science_dwells)
        total_consumed_wh = locomotion_wh + hotel_wh + science_wh

        cfg_solar = solar_config or SolarGenerationConfig()
        solar_generated_wh = cls.estimate_solar_harvest_wh(cfg_solar, daylight_duration_sec)
        net_energy_wh = solar_generated_wh - total_consumed_wh

        final_battery_wh = initial_wh + net_energy_wh
        final_soc = max(0.0, min(1.0, final_battery_wh / initial_wh))

        # Minimum SoC encountered (for now monotonic draw without recharge spikes)
        min_soc = final_soc

        min_safe_soc = constraints.min_safe_battery_soc
        min_safe_wh = initial_wh * min_safe_soc

        is_reserve_compliant = final_battery_wh >= min_safe_wh
        deficit_wh = max(0.0, min_safe_wh - final_battery_wh)

        # Return contingency check
        return_viable = True
        if constraints.require_return_contingency and return_route is not None:
            # Need energy for return leg + hotel during return
            return_energy_req = return_route.total_energy_consumed_wh + (
                rover_profile.base_power_w * return_route.total_duration_sec / 3600.0
            )
            # Must be able to complete return and remain at or above safe floor
            if (final_battery_wh - return_energy_req) < min_safe_wh:
                return_viable = False

        return ResourceBudgetSummary(
            initial_battery_wh=initial_wh,
            initial_soc=initial_soc,
            locomotion_energy_wh=locomotion_wh,
            hotel_energy_wh=hotel_wh,
            science_energy_wh=science_wh,
            total_consumed_wh=total_consumed_wh,
            total_solar_generated_wh=solar_generated_wh,
            net_energy_wh=net_energy_wh,
            final_battery_wh=final_battery_wh,
            final_soc=final_soc,
            min_soc_reached=min_soc,
            min_safe_soc_threshold=min_safe_soc,
            is_battery_reserve_compliant=is_reserve_compliant,
            return_contingency_viable=return_viable,
            energy_deficit_wh=deficit_wh,
        )
