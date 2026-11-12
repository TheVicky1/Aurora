"""Energy model interface protocol for replaceable rover power architectures."""

from __future__ import annotations

from typing import Protocol

from simulator.mobility.contracts.models import (
    EnergyBudgetResult,
    RoverProfile,
    TraverseRoute,
)


class EnergyModel(Protocol):
    """Protocol for calculating mechanical power, solar generation, and battery state-of-charge."""

    def evaluate_route_energy(
        self,
        route: TraverseRoute,
        rover: RoverProfile,
        initial_soc: float = 1.0,
        solar_flux_w_m2: float = 0.0,
        dwell_time_sec: float = 0.0,
    ) -> EnergyBudgetResult:
        """Calculate complete energy budget, final SoC, and viability for a route."""
        ...
