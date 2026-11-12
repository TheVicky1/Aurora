"""Mechanistic energy budget model evaluating drive, hotel, and solar generation."""

from __future__ import annotations

from simulator.mobility.contracts.models import (
    EnergyBudgetResult,
    RoverProfile,
    TraverseRoute,
)
from simulator.mobility.energy.energy_model import EnergyModel


class SimplifiedEnergyModel(EnergyModel):
    """Mechanistic rover power model with rolling resistance, gravity work, and solar recharge."""

    def evaluate_route_energy(
        self,
        route: TraverseRoute,
        rover: RoverProfile,
        initial_soc: float = 1.0,
        solar_flux_w_m2: float = 0.0,
        dwell_time_sec: float = 0.0,
    ) -> EnergyBudgetResult:
        """Calculate transit and dwell energy budget across route segments."""
        if initial_soc < 0.0 or initial_soc > 1.0:
            raise ValueError(f"initial_soc must be between 0.0 and 1.0, got {initial_soc}")

        capacity = rover.battery_capacity_wh
        current_battery = initial_soc * capacity
        initial_battery = current_battery

        total_drive_wh = 0.0
        total_hotel_wh = 0.0
        total_solar_wh = 0.0

        min_soc_reached = initial_soc

        # 1. Evaluate transit along segments
        for seg in route.segments:
            seg_drive = seg.estimated_energy_wh  # includes drive + transit hotel
            # Extract baseline hotel portion for transit duration
            hotel_wh = rover.base_power_w * (seg.estimated_duration_sec / 3600.0)
            drive_wh = max(0.0, seg_drive - hotel_wh)

            solar_wh = seg.solar_generation_wh

            total_drive_wh += drive_wh
            total_hotel_wh += hotel_wh
            total_solar_wh += solar_wh

            # Net segment battery change
            net_delta = solar_wh - (drive_wh + hotel_wh)
            current_battery = min(capacity, current_battery + net_delta)
            soc = current_battery / capacity
            if soc < min_soc_reached:
                min_soc_reached = soc

        # 2. Evaluate stationary dwell at destination
        if dwell_time_sec > 0.0:
            dwell_hotel_wh = rover.base_power_w * (dwell_time_sec / 3600.0)
            dwell_solar_power = (
                solar_flux_w_m2 * rover.solar_panel_area_m2 * rover.solar_panel_efficiency
            )
            dwell_solar_wh = dwell_solar_power * (dwell_time_sec / 3600.0)

            total_hotel_wh += dwell_hotel_wh
            total_solar_wh += dwell_solar_wh

            dwell_net = dwell_solar_wh - dwell_hotel_wh
            current_battery = min(capacity, current_battery + dwell_net)
            soc = current_battery / capacity
            if soc < min_soc_reached:
                min_soc_reached = soc

        final_soc = current_battery / capacity
        total_consumed = total_drive_wh + total_hotel_wh
        net_delta = total_solar_wh - total_consumed

        is_viable = min_soc_reached >= rover.min_safe_battery_soc
        deficit_wh = (
            max(0.0, (rover.min_safe_battery_soc - min_soc_reached) * capacity)
            if not is_viable
            else 0.0
        )
        margin_pct = (min_soc_reached - rover.min_safe_battery_soc) * 100.0

        return EnergyBudgetResult(
            initial_battery_wh=round(initial_battery, 3),
            initial_soc=round(initial_soc, 4),
            drive_energy_consumed_wh=round(total_drive_wh, 4),
            hotel_energy_consumed_wh=round(total_hotel_wh, 4),
            total_energy_consumed_wh=round(total_consumed, 4),
            solar_energy_generated_wh=round(total_solar_wh, 4),
            net_energy_delta_wh=round(net_delta, 4),
            final_battery_wh=round(current_battery, 3),
            final_soc=round(final_soc, 4),
            min_soc_reached=round(min_soc_reached, 4),
            is_budget_viable=is_viable,
            deficit_wh=round(deficit_wh, 3),
            margin_percentage=round(margin_pct, 2),
        )
