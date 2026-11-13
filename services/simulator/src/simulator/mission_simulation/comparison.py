"""Multi-scenario comparison engine for Project Aurora Gate M5.

Compares alternative mission configurations across the five approved categories
(Baseline, Alternative Landing Site, Alternative Rover, Extended Duration,
Constrained Mission), providing transparent multi-metric trade-off explanations
without inventing ungrounded universal black-box scores.
"""

from __future__ import annotations

from typing import Any

from simulator.mission_simulation.contracts import (
    MissionSimulationReport,
    ScenarioComparisonResult,
    ScenarioComparisonRow,
)


class MultiScenarioComparisonEngine:
    """Executes and compares alternative mission scenarios side-by-side."""

    @classmethod
    def generate_comparison_row(cls, report: MissionSimulationReport) -> ScenarioComparisonRow:
        """Extract key metrics from a simulation report into a comparison row."""
        sc = report.scenario
        rb = report.resource_budget
        satisfied_count = sum(1 for c in report.constraints if c.status.value == "SATISFIED")
        violated_count = sum(1 for c in report.constraints if c.status.value == "VIOLATED")
        unknown_count = sum(1 for c in report.constraints if c.status.value == "UNKNOWN")

        # Total distance from traverse events
        total_dist_m = sum(
            float(e.notes.split("Traversed ")[1].split(" m")[0])
            for e in report.timeline
            if "Traversed " in e.notes
        ) + sum(
            float(e.notes.split("return leg (")[1].split(" m")[0])
            for e in report.timeline
            if "return leg (" in e.notes
        )

        total_dur_hours = report.timeline[-1].elapsed_end_sec / 3600.0

        # Construct trade-off explanation
        trade_off_parts: list[str] = []
        if rb.is_battery_reserve_compliant:
            trade_off_parts.append(f"Safe battery margin ({rb.final_soc * 100.0:.1f}% SoC)")
        else:
            trade_off_parts.append(
                f"Violated battery floor (deficit {rb.energy_deficit_wh:.1f} Wh)"
            )

        if rb.return_contingency_viable:
            trade_off_parts.append("Return contingency preserved")
        else:
            trade_off_parts.append("Return contingency compromised")

        return ScenarioComparisonRow(
            scenario_id=sc.scenario_id,
            scenario_name=sc.scenario_name,
            category=sc.scenario_category,
            landing_site_name=sc.landing_site.candidate_name,
            rover_name=sc.rover_profile_id,
            total_distance_m=total_dist_m,
            total_duration_hours=total_dur_hours,
            total_energy_consumed_wh=rb.total_consumed_wh,
            solar_energy_generated_wh=rb.total_solar_generated_wh,
            net_energy_wh=rb.net_energy_wh,
            final_soc=rb.final_soc,
            min_soc_reached=rb.min_soc_reached,
            satisfied_constraints_count=satisfied_count,
            violated_constraints_count=violated_count,
            unknown_conditions_count=unknown_count,
            feasibility_status=report.feasibility_status,
            key_trade_off_notes="; ".join(trade_off_parts),
        )

    @classmethod
    def compare_scenarios(
        cls,
        baseline_report: MissionSimulationReport,
        alternative_reports: list[MissionSimulationReport],
    ) -> ScenarioComparisonResult:
        """Compile comprehensive multi-scenario comparison result."""
        all_reports = [baseline_report] + alternative_reports
        rows = tuple(cls.generate_comparison_row(r) for r in all_reports)

        # Build comparison matrix of differences relative to baseline
        base_row = rows[0]
        matrix: dict[str, Any] = {
            "baseline_scenario_id": base_row.scenario_id,
            "comparisons": {},
        }

        for r in rows[1:]:
            delta_dist_m = r.total_distance_m - base_row.total_distance_m
            delta_dur_hrs = r.total_duration_hours - base_row.total_duration_hours
            delta_energy_wh = r.total_energy_consumed_wh - base_row.total_energy_consumed_wh
            delta_final_soc = r.final_soc - base_row.final_soc

            matrix["comparisons"][r.scenario_id] = {
                "category": r.category.value,
                "delta_distance_m": delta_dist_m,
                "delta_duration_hours": delta_dur_hrs,
                "delta_energy_wh": delta_energy_wh,
                "delta_final_soc": delta_final_soc,
                "feasibility_changed": r.feasibility_status != base_row.feasibility_status,
                "summary": (
                    f"{r.scenario_name}: "
                    f"ΔDistance={delta_dist_m:+.1f}m, "
                    f"ΔDuration={delta_dur_hrs:+.2f}h, "
                    f"ΔEnergy={delta_energy_wh:+.1f}Wh, "
                    f"Status={r.feasibility_status.value}"
                ),
            }

        return ScenarioComparisonResult(
            baseline_scenario_id=base_row.scenario_id,
            scenarios=rows,
            comparison_matrix=matrix,
        )
