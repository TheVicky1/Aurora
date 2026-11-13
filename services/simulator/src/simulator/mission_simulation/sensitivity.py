"""Sensitivity and uncertainty analysis engine for Project Aurora Gate M5.

Performs controlled parameter variation (battery reserve floors, science dwell times,
hotel power draw) to identify operational threshold boundaries and sensitivity gradients
while preserving upstream scientific uncertainty.
"""

from __future__ import annotations

from collections.abc import Callable

from simulator.mission_simulation.contracts import (
    MissionScenario,
    MissionSimulationReport,
    SensitivityAnalysisResult,
    SensitivityParameter,
)


class SensitivityAnalysisEngine:
    """Evaluates how mission outcomes vary with changes in configurable parameters."""

    @classmethod
    def analyze_battery_reserve_sensitivity(
        cls,
        scenario: MissionScenario,
        simulate_fn: Callable[[MissionScenario], MissionSimulationReport],
    ) -> SensitivityParameter:
        """Evaluate mission feasibility across varying minimum safe battery reserve floors."""
        baseline_soc = scenario.resource_constraints.min_safe_battery_soc
        test_socs = (0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40)
        feasible_socs: list[float] = []

        for soc in test_socs:
            # Clone scenario with modified reserve floor
            modified_res = scenario.resource_constraints.model_copy(
                update={"min_safe_battery_soc": soc}
            )
            modified_scenario = scenario.model_copy(update={"resource_constraints": modified_res})
            report = simulate_fn(modified_scenario)
            if report.feasibility_status.value == "FEASIBLE":
                feasible_socs.append(soc)

        feasible_range = (min(feasible_socs), max(feasible_socs)) if feasible_socs else None
        max_feasible = max(feasible_socs) if feasible_socs else 0.0

        return SensitivityParameter(
            parameter_name="min_safe_battery_soc",
            baseline_value=baseline_soc,
            tested_values=test_socs,
            feasible_range=feasible_range,
            impacted_metrics=("battery_reserve_compliance", "return_contingency_viability"),
            notes=(
                f"Mission remains feasible for battery reserve floors up to "
                f"{max_feasible * 100.0:.0f}%. Tighter reserve floors trigger violations."
                if feasible_range
                else "Mission is infeasible across all evaluated battery reserve floors."
            ),
        )

    @classmethod
    def analyze_dwell_time_sensitivity(
        cls,
        scenario: MissionScenario,
        simulate_fn: Callable[[MissionScenario], MissionSimulationReport],
    ) -> SensitivityParameter:
        """Evaluate mission feasibility across scaling factors of science dwell duration."""
        multipliers = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)
        feasible_mults: list[float] = []

        for mult in multipliers:
            scaled_objectives = tuple(
                obj.model_copy(
                    update={"required_dwell_duration_sec": obj.required_dwell_duration_sec * mult}
                )
                for obj in scenario.science_objectives
            )
            modified_scenario = scenario.model_copy(
                update={"science_objectives": scaled_objectives}
            )
            report = simulate_fn(modified_scenario)
            if report.feasibility_status.value == "FEASIBLE":
                feasible_mults.append(mult)

        feasible_range = (min(feasible_mults), max(feasible_mults)) if feasible_mults else None
        max_mult = max(feasible_mults) if feasible_mults else 0.0

        return SensitivityParameter(
            parameter_name="science_dwell_duration_scale",
            baseline_value=1.0,
            tested_values=multipliers,
            feasible_range=feasible_range,
            impacted_metrics=("total_mission_duration_hours", "hotel_energy_wh", "final_soc"),
            notes=(
                f"Mission tolerates up to {max_mult:.1f}x baseline dwell duration "
                f"without violating configured duration or energy reserve limits."
                if feasible_range
                else "Mission cannot tolerate baseline dwell durations."
            ),
        )

    @classmethod
    def evaluate_sensitivity(
        cls,
        scenario: MissionScenario,
        simulate_fn: Callable[[MissionScenario], MissionSimulationReport],
    ) -> SensitivityAnalysisResult:
        """Perform multi-parameter sensitivity analysis on a mission scenario."""
        p_soc = cls.analyze_battery_reserve_sensitivity(scenario, simulate_fn)
        p_dwell = cls.analyze_dwell_time_sensitivity(scenario, simulate_fn)

        summary = (
            f"Sensitivity analysis completed across 2 primary operational variables. "
            f"Reserve floor boundary: {p_soc.feasible_range}. "
            f"Dwell scaling boundary: {p_dwell.feasible_range}."
        )

        return SensitivityAnalysisResult(
            scenario_id=scenario.scenario_id,
            tested_parameters=(p_soc, p_dwell),
            feasibility_boundary_summary=summary,
        )
