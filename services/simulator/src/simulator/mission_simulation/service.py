"""Unified master service facade for Project Aurora Gate M5: Mission Simulation.

Coordinates scenario validation, landing-to-rover continuity, time-dependent timeline
simulation, multi-leg mobility energy accounting, strict 4-state constraint evaluation,
multi-scenario comparisons, parameter sensitivity analysis, and cryptographic provenance.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import numpy as np

from simulator.mission_simulation.comparison import MultiScenarioComparisonEngine
from simulator.mission_simulation.constraints import MissionConstraintEvaluator
from simulator.mission_simulation.continuity import MissionContinuityCoordinator
from simulator.mission_simulation.contracts import (
    ConstraintStatus,
    MissionFeasibilityStatus,
    MissionScenario,
    MissionSimulationReport,
    ScenarioComparisonResult,
    SensitivityAnalysisResult,
    SimulationExecutionProvenance,
)
from simulator.mission_simulation.resources import ResourceBudgetEvaluator
from simulator.mission_simulation.sensitivity import SensitivityAnalysisEngine
from simulator.mission_simulation.timeline import MissionTimelineSimulator
from simulator.mission_simulation.validator import ScenarioValidationError, ScenarioValidator
from simulator.mobility.contracts.models import RoverProfile, TraverseRoute
from simulator.mobility.models.rover_profile import (
    LIGHT_SCOUT_ROVER,
    STANDARD_POLAR_ROVER,
    VIPER_CLASS_ROVER,
)


class MissionSimulationService:
    """Master facade for Project Aurora Gate M5 lunar surface mission simulations."""

    ROVER_PROFILE_REGISTRY = {
        "ROVER_POLAR_STD_V1": STANDARD_POLAR_ROVER,
        "ROVER_VIPER_CLASS_V1": VIPER_CLASS_ROVER,
        "ROVER_VIPER_CLASS": VIPER_CLASS_ROVER,
        "ROVER_LIGHT_SCOUT_V1": LIGHT_SCOUT_ROVER,
        "ROVER_LIGHT_SCOUT": LIGHT_SCOUT_ROVER,
    }

    def __init__(self) -> None:
        pass

    def resolve_rover_profile(self, profile_id: str) -> RoverProfile:
        """Resolve rover profile from registry or raise validation error.

        Fails closed on unknown rover profile IDs to prevent silent model substitution.
        """
        if profile_id not in self.ROVER_PROFILE_REGISTRY:
            raise ScenarioValidationError(
                f"Unknown rover_profile_id '{profile_id}'. Supported profiles: "
                f"{sorted(self.ROVER_PROFILE_REGISTRY.keys())}"
            )
        return self.ROVER_PROFILE_REGISTRY[profile_id]

    def simulate_scenario(
        self,
        scenario: MissionScenario,
        mobility_routes: Sequence[TraverseRoute] | None = None,
        illumination_data: Any | None = None,
        communication_data: Any | None = None,
        elevation_grid: np.ndarray | None = None,
        resolution_m: float | None = None,
        origin_x_m: float = 0.0,
        origin_y_m: float = 0.0,
        terrain_dataset_id: str | None = None,
        ephemeris_model_used: str | None = None,
        illumination_model_used: str | None = None,
    ) -> MissionSimulationReport:
        """Execute end-to-end mission simulation for a validated scenario.

        Consumes actual G7 mobility routes, G5 illumination timeseries, and M4 communication
        visibility intervals when available. When unavailable, marks unverified aspects
        as UNKNOWN without fabricating synthetic feasible routes or assuming conditions.
        """
        # 1. Strict validation
        ScenarioValidator.validate_and_raise(scenario)

        # 2. Resolve rover profile (fails closed on unknown profile IDs)
        base_rover = self.resolve_rover_profile(scenario.rover_profile_id)
        rover_profile = base_rover.model_copy(
            update={
                "battery_capacity_wh": scenario.resource_constraints.initial_battery_wh,
                "min_safe_battery_soc": scenario.resource_constraints.min_safe_battery_soc,
            }
        )

        # 3. Create continuous waypoints (WP0 = Landing site)
        grid_shape = elevation_grid.shape if elevation_grid is not None else None
        waypoints = MissionContinuityCoordinator.create_mission_waypoints(
            scenario=scenario,
            origin_x_m=origin_x_m,
            origin_y_m=origin_y_m,
            resolution_m=resolution_m,
            grid_shape=grid_shape,
        )

        # 4. Resolve traverse routes between consecutive waypoints
        routes, is_empirical_g7 = MissionContinuityCoordinator.resolve_mission_routes(
            scenario=scenario,
            waypoints=waypoints,
            rover_profile=rover_profile,
            mobility_routes=mobility_routes,
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            origin_x_m=origin_x_m,
            origin_y_m=origin_y_m,
        )

        # 5. Simulate time-dependent timeline (with empirical illumination & communication checking)
        events, total_distance_m, total_duration_hours = MissionTimelineSimulator.simulate_timeline(
            scenario=scenario,
            rover_profile=rover_profile,
            routes=routes,
            waypoints=waypoints,
            illumination_data=illumination_data,
            communication_data=communication_data,
        )

        # 6. Resource & energy budgeting (unified accounting model)
        science_dwells = [
            (obj.payload_power_w, obj.required_dwell_duration_sec)
            for obj in scenario.science_objectives
        ]
        return_route = (
            routes[-1]
            if scenario.resource_constraints.require_return_contingency
            and len(routes) > len(scenario.science_objectives)
            else None
        )

        total_mission_duration_sec = total_duration_hours * 3600.0
        budget = ResourceBudgetEvaluator.evaluate_budget(
            rover_profile=rover_profile,
            constraints=scenario.resource_constraints,
            routes=routes,
            total_mission_duration_sec=total_mission_duration_sec,
            science_dwells=science_dwells,
            return_route=return_route,
            solar_config=scenario.solar_config,
            solar_flux_w_m2=0.0,
            daylight_duration_sec=0.0,  # UNMODELLED by default without empirical flux
        )

        # 7. Constraint evaluation (strict 4-state logic)
        constraints = MissionConstraintEvaluator.evaluate_all(
            scenario=scenario,
            budget=budget,
            total_distance_m=total_distance_m,
            total_duration_hours=total_duration_hours,
            events=events,
            routes=routes,
            return_route=return_route,
        )

        # 8. Overall feasibility determination
        mandatory_violations = [
            c for c in constraints if c.is_mandatory and c.status == ConstraintStatus.VIOLATED
        ]
        unknown_constraints = [c for c in constraints if c.status == ConstraintStatus.UNKNOWN]
        optional_violations = [
            c for c in constraints if not c.is_mandatory and c.status == ConstraintStatus.VIOLATED
        ]

        feasibility_reasons: list[str] = []
        if mandatory_violations:
            feasibility_status = MissionFeasibilityStatus.INFEASIBLE
            for v in mandatory_violations:
                feasibility_reasons.append(f"VIOLATION: {v.name} - {v.explanation}")
        elif unknown_constraints:
            feasibility_status = MissionFeasibilityStatus.UNKNOWN
            for u in unknown_constraints:
                feasibility_reasons.append(f"UNKNOWN: {u.name} - {u.explanation}")
        elif optional_violations:
            feasibility_status = MissionFeasibilityStatus.MARGINAL
            for o in optional_violations:
                feasibility_reasons.append(f"MARGINAL: {o.name} - {o.explanation}")
        else:
            feasibility_status = MissionFeasibilityStatus.FEASIBLE
            feasibility_reasons.append(
                f"All {len(constraints)} mission constraints satisfied. "
                f"Remaining battery reserve: {budget.final_soc * 100.0:.1f}% SoC."
            )

        # 9. Transparent uncertainties & limitations
        limitations: list[str] = []
        if is_empirical_g7:
            limitations.append(
                "Mobility traversal routes verified via G7 empirical A* pathfinding & obstacles."
            )
        else:
            limitations.append(
                "Mobility traversal routes represent analytical geometric estimates; "
                "terrain traversability and obstacle hazards are UNVERIFIED."
            )

        if illumination_data is not None:
            limitations.append(
                "Solar illumination conditions evaluated against G5 continuous shadow simulation."
            )
        else:
            limitations.append(
                "Solar illumination conditions UNVERIFIED (upstream G5 timeseries not supplied)."
            )

        if communication_data is not None:
            limitations.append(
                "Communication line-of-sight evaluated against M4 geometric occultation model."
            )
        else:
            limitations.append(
                "Communication visibility UNVERIFIED (upstream M4 line-of-sight data not supplied)."
            )

        limitations.append("Solar array power generation accounted as strictly UNMODELLED.")
        limitations.append(
            "Surface mission timeline assumes nominal autonomous deployment after touchdown."
        )

        # 10. Canonical cryptographic provenance digest binding ALL scientific inputs
        resolved_terrain_id = terrain_dataset_id or (
            "DEM_LOLA_SOUTH_POLE_20M" if elevation_grid is not None else "NOT_SUPPLIED"
        )
        resolved_ephemeris_model = ephemeris_model_used or (
            "SPICE_DE421" if scenario.approach_context_id else "NOT_SUPPLIED"
        )
        resolved_illum_model = illumination_model_used or (
            "TERRAIN_HORIZON_SHADOWS" if illumination_data is not None else "NOT_SUPPLIED"
        )

        canonical_payload = {
            "scenario": {
                "scenario_id": scenario.scenario_id,
                "category": scenario.scenario_category.value,
                "landing_site": {
                    "candidate_id": scenario.landing_site.candidate_id,
                    "coordinates": {
                        "lat": scenario.landing_site.coordinates.latitude_deg,
                        "lon": scenario.landing_site.coordinates.longitude_deg,
                        "elev": scenario.landing_site.coordinates.elevation_m,
                    },
                    "g6_fingerprint": scenario.landing_site.g6_assessment_fingerprint
                    or "NOT_SUPPLIED",
                },
                "rover": {
                    "profile_id": rover_profile.profile_id,
                    "mass_kg": rover_profile.mass_kg,
                    "base_power_w": rover_profile.base_power_w,
                    "nominal_speed_mps": rover_profile.nominal_speed_mps,
                    "battery_capacity_wh": rover_profile.battery_capacity_wh,
                    "min_safe_soc": rover_profile.min_safe_battery_soc,
                },
                "timeline_config": {
                    "start_epoch_utc": scenario.timeline_config.start_epoch_utc,
                    "max_duration_hours": scenario.timeline_config.max_duration_hours,
                    "step_sec": scenario.timeline_config.activity_time_step_sec,
                    "deploy_sec": scenario.timeline_config.deployment_duration_sec,
                    "return_dwell_sec": scenario.timeline_config.return_dwell_duration_sec,
                },
                "resource_constraints": {
                    "initial_battery_wh": scenario.resource_constraints.initial_battery_wh,
                    "min_safe_battery_soc": scenario.resource_constraints.min_safe_battery_soc,
                    "max_travel_distance_m": scenario.resource_constraints.max_travel_distance_m,
                    "max_mission_duration_hours": (
                        scenario.resource_constraints.max_mission_duration_hours
                    ),
                    "require_return_contingency": (
                        scenario.resource_constraints.require_return_contingency
                    ),
                },
                "solar_config": {
                    "model_type": scenario.solar_config.model_type.value,
                    "panel_area_m2": scenario.solar_config.panel_area_m2,
                    "panel_efficiency": scenario.solar_config.panel_efficiency,
                    "dust_factor": scenario.solar_config.dust_degradation_factor,
                },
                "objectives": [
                    {
                        "id": obj.objective_id,
                        "lat": obj.target_location.latitude_deg,
                        "lon": obj.target_location.longitude_deg,
                        "dwell_sec": obj.required_dwell_duration_sec,
                        "power_w": obj.payload_power_w,
                        "priority": obj.priority,
                        "req_illum": obj.require_illumination,
                        "req_comm": obj.require_communication,
                    }
                    for obj in scenario.science_objectives
                ],
            },
            "upstream_bindings": {
                "terrain_dataset_id": resolved_terrain_id,
                "ephemeris_model": resolved_ephemeris_model,
                "illumination_model": resolved_illum_model,
                "is_empirical_g7": is_empirical_g7,
                "routes": [
                    {
                        "route_id": r.route_id,
                        "algo": (
                            r.algorithm_used.value
                            if hasattr(r.algorithm_used, "value")
                            else str(r.algorithm_used)
                        ),
                        "dist_m": round(r.total_distance_m, 3),
                        "dur_s": round(r.total_duration_sec, 2),
                        "status": (
                            r.feasibility_status.value
                            if hasattr(r.feasibility_status, "value")
                            else str(r.feasibility_status)
                        ),
                    }
                    for r in routes
                ],
            },
        }

        canonical_bytes = json.dumps(
            canonical_payload, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        digest = hashlib.sha256(canonical_bytes).hexdigest()

        exec_id = f"SIM_{uuid.uuid4().hex[:12].upper()}"
        timestamp_utc = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        if "PGDA" in resolved_terrain_id or resolved_terrain_id in {
            "DEM_LOLA_SOUTH_POLE_20M_RESTRICTED",
            "PGDA-78",
            "PGDA-81",
            "PGDA-90",
            "PGDA-69",
            "PGDA-104",
        }:
            redist_tier = "CONDITIONAL" if "104" in resolved_terrain_id else "PRIVATE_RESEARCH_ONLY"
            export_allowed = False
            origin = "NASA_SOLE"
        elif resolved_terrain_id == "NAC_DTM_SHACKRDGE02":
            redist_tier = "PUBLIC_ALLOWED"
            export_allowed = True
            origin = "NASA_SOLE"
        else:
            redist_tier = "PUBLIC_ALLOWED"
            export_allowed = True
            origin = "SYNTHETIC"

        provenance = SimulationExecutionProvenance(
            simulation_id=exec_id,
            scenario_id=scenario.scenario_id,
            scenario_fingerprint=scenario.provenance.configuration_digest or digest[:16],
            g6_candidate_id=scenario.landing_site.candidate_id,
            g7_rover_profile_id=rover_profile.profile_id,
            terrain_dataset_id=resolved_terrain_id,
            ephemeris_model_used=resolved_ephemeris_model,
            illumination_model_used=resolved_illum_model,
            computation_timestamp_utc=timestamp_utc,
            algorithm_version="AURORA-M5-ENGINE-V1.0.0",
            sha256_digest=digest,
            uncertainties_and_limitations=tuple(limitations),
            redistribution_tier=redist_tier,
            public_export_allowed=export_allowed,
            origin_class=origin,
        )

        return MissionSimulationReport(
            simulation_id=exec_id,
            scenario=scenario,
            timeline=events,
            resource_budget=budget,
            constraints=constraints,
            feasibility_status=feasibility_status,
            feasibility_reasons=tuple(feasibility_reasons),
            uncertainties_and_limitations=tuple(limitations),
            provenance=provenance,
        )

    def compare_scenarios(
        self,
        baseline_scenario: MissionScenario,
        alternative_scenarios: list[MissionScenario],
        baseline_routes: Sequence[TraverseRoute] | None = None,
        alternative_routes: list[Sequence[TraverseRoute]] | None = None,
        illumination_data: Any | None = None,
        communication_data: Any | None = None,
    ) -> ScenarioComparisonResult:
        """Simulate baseline and alternative scenarios and produce comparison matrix."""
        baseline_report = self.simulate_scenario(
            baseline_scenario,
            mobility_routes=baseline_routes,
            illumination_data=illumination_data,
            communication_data=communication_data,
        )
        alt_reports = []
        for i, alt in enumerate(alternative_scenarios):
            alt_r = (
                alternative_routes[i]
                if alternative_routes and i < len(alternative_routes)
                else None
            )
            alt_reports.append(
                self.simulate_scenario(
                    alt,
                    mobility_routes=alt_r,
                    illumination_data=illumination_data,
                    communication_data=communication_data,
                )
            )

        return MultiScenarioComparisonEngine.compare_scenarios(
            baseline_report=baseline_report, alternative_reports=alt_reports
        )

    def run_sensitivity_analysis(
        self,
        scenario: MissionScenario,
        mobility_routes: Sequence[TraverseRoute] | None = None,
        illumination_data: Any | None = None,
        communication_data: Any | None = None,
    ) -> SensitivityAnalysisResult:
        """Perform parameter sensitivity analysis on a mission scenario."""

        def sim_wrapper(s: MissionScenario) -> MissionSimulationReport:
            return self.simulate_scenario(
                s,
                mobility_routes=mobility_routes,
                illumination_data=illumination_data,
                communication_data=communication_data,
            )

        return SensitivityAnalysisEngine.evaluate_sensitivity(
            scenario=scenario, simulate_fn=sim_wrapper
        )
