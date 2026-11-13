"""Resource and energy budgeting engine for Project Aurora Gate M5.

Tracks power consumption across rover mechanical locomotion, continuous baseline
hotel systems, and active science instrumentation, accounts for battery
state-of-charge (SoC) margins, and verifies return-to-lander energy contingencies.
"""

from __future__ import annotations

from simulator.mission_simulation.contracts import (
    ResourceBudgetSummary,
    ResourceConstraintConfiguration,
    SolarGenerationConfig,
    SolarGenerationModelType,
)
from simulator.mobility.contracts.models import RoverProfile, TraverseRoute


class ResourceBudgetEvaluator:
    """Computes unified energy and resource budgets across a lunar surface mission."""

    @classmethod
    def calculate_mechanical_locomotion_energy_wh(
        cls, routes: list[TraverseRoute], rover_profile: RoverProfile
    ) -> float:
        """Calculate pure mechanical locomotion work across all planned traverse legs.

        If a route's total energy includes baseline hotel power (e.g. from G7 AStarPlanner),
        the hotel component is separated to ensure unified, single-counted avionics accounting.
        """
        total_mech_wh = 0.0
        for r in routes:
            leg_hotel_wh = (rover_profile.base_power_w * r.total_duration_sec) / 3600.0
            if r.total_energy_consumed_wh > leg_hotel_wh:
                mech_wh = r.total_energy_consumed_wh - leg_hotel_wh
            else:
                mech_wh = r.total_energy_consumed_wh
            total_mech_wh += max(0.0, mech_wh)
        return total_mech_wh

    @classmethod
    def calculate_hotel_energy_wh(cls, base_power_w: float, total_duration_sec: float) -> float:
        """Calculate continuous avionics/hotel energy consumption across total duration."""
        return (base_power_w * total_duration_sec) / 3600.0

    @classmethod
    def calculate_science_energy_wh(cls, science_power_draws_w: list[tuple[float, float]]) -> float:
        """Calculate active instrumentation energy: sum(power_w * duration_sec / 3600)."""
        return sum((p_w * dur_sec) / 3600.0 for p_w, dur_sec in science_power_draws_w)

    @classmethod
    def estimate_solar_harvest_wh(
        cls,
        solar_config: SolarGenerationConfig,
        solar_flux_w_m2: float = 0.0,
        daylight_duration_sec: float = 0.0,
    ) -> float:
        """Estimate solar power generation based on validated configuration and upstream solar flux.

        Strictly UNMODELLED (0.0 Wh) unless an explicit solar model and empirical flux exist.
        Never assumes a synthetic 75% daylight fraction.
        """
        if solar_config.model_type == SolarGenerationModelType.UNMODELLED:
            return 0.0

        if daylight_duration_sec <= 0.0 or solar_flux_w_m2 <= 0.0:
            return 0.0

        generation_w = (
            solar_flux_w_m2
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
        solar_flux_w_m2: float = 0.0,
        daylight_duration_sec: float = 0.0,
    ) -> ResourceBudgetSummary:
        """Perform end-to-end unified mission resource accounting."""
        initial_wh = constraints.initial_battery_wh
        initial_soc = 1.0  # Mission begins at full charge

        # 1. Pure mechanical locomotion work across routes
        locomotion_wh = cls.calculate_mechanical_locomotion_energy_wh(routes, rover_profile)

        # 2. Continuous hotel power across full mission timeline duration
        hotel_wh = cls.calculate_hotel_energy_wh(
            rover_profile.base_power_w, total_mission_duration_sec
        )

        # 3. Science payload instrument draw during stationary dwells
        science_wh = cls.calculate_science_energy_wh(science_dwells)

        # Total energy consumed is the exact sum of mechanical work, continuous hotel, and science
        total_consumed_wh = locomotion_wh + hotel_wh + science_wh

        # 4. Solar generation (UNMODELLED by default, 0.0 Wh unless empirical flux supplied)
        cfg_solar = solar_config or SolarGenerationConfig()
        solar_generated_wh = cls.estimate_solar_harvest_wh(
            cfg_solar, solar_flux_w_m2, daylight_duration_sec
        )
        net_energy_wh = solar_generated_wh - total_consumed_wh

        final_battery_wh = initial_wh + net_energy_wh
        final_soc = max(0.0, min(1.0, final_battery_wh / initial_wh))

        # Minimum SoC encountered
        min_soc = final_soc

        min_safe_soc = constraints.min_safe_battery_soc
        min_safe_wh = initial_wh * min_safe_soc

        is_reserve_compliant = final_battery_wh >= min_safe_wh
        deficit_wh = max(0.0, min_safe_wh - final_battery_wh)

        # 5. Return contingency check: requires an explicit return route
        return_viable = True
        if constraints.require_return_contingency:
            if return_route is None:
                # Return route is missing -> fail-closed
                return_viable = False
            else:
                # If return route was already executed as part of routes, final_battery_wh
                # includes it, so compliance requires final_battery_wh >= min_safe_wh
                if return_route in routes:
                    return_viable = is_reserve_compliant
                else:
                    # Return route not yet in routes: calculate required return energy
                    ret_hotel_wh = (
                        rover_profile.base_power_w * return_route.total_duration_sec / 3600.0
                    )
                    ret_mech_wh = max(0.0, return_route.total_energy_consumed_wh - ret_hotel_wh)
                    return_energy_req = ret_mech_wh + ret_hotel_wh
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
