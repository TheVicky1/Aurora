"""Mission constraint evaluation engine for Project Aurora Gate M5.

Evaluates operational constraints using strict 4-state logic (SATISFIED, VIOLATED,
UNKNOWN, NOT_EVALUATED) across battery state-of-charge floors, return contingency,
maximum travel distance, timeline horizons, illumination, communication links,
and empirical G7 terrain traversability.
"""

from __future__ import annotations

from simulator.mission_simulation.contracts import (
    ConstraintEvaluationDetail,
    ConstraintStatus,
    EventStatus,
    MissionEventType,
    MissionScenario,
    ResourceBudgetSummary,
    TimelineEvent,
)
from simulator.mobility.contracts.models import RouteFeasibilityStatus, TraverseRoute


class MissionConstraintEvaluator:
    """Evaluates mission-level operational constraints against simulation evidence."""

    @classmethod
    def evaluate_all(
        cls,
        scenario: MissionScenario,
        budget: ResourceBudgetSummary,
        total_distance_m: float,
        total_duration_hours: float,
        events: tuple[TimelineEvent, ...],
        routes: list[TraverseRoute] | tuple[TraverseRoute, ...] = (),
        return_route: TraverseRoute | None = None,
    ) -> tuple[ConstraintEvaluationDetail, ...]:
        """Evaluate all configured mission constraints and return detailed results."""
        results: list[ConstraintEvaluationDetail] = []
        res_cfg = scenario.resource_constraints

        # 1. Minimum Safe Battery Reserve (Mandatory)
        safe_floor_wh = budget.initial_battery_wh * budget.min_safe_soc_threshold
        margin_wh = budget.final_battery_wh - safe_floor_wh
        reserve_status = (
            ConstraintStatus.SATISFIED
            if budget.is_battery_reserve_compliant
            else ConstraintStatus.VIOLATED
        )
        results.append(
            ConstraintEvaluationDetail(
                constraint_id="MIN_SAFE_BATTERY_RESERVE",
                name="Minimum Safe Battery Reserve",
                status=reserve_status,
                threshold_value=budget.min_safe_soc_threshold * 100.0,
                observed_value=budget.min_soc_reached * 100.0,
                unit="%",
                margin=margin_wh,
                is_mandatory=True,
                explanation=(
                    f"Final battery state-of-charge is {budget.final_soc * 100.0:.1f}%, against "
                    f"minimum reserve floor of {budget.min_safe_soc_threshold * 100.0:.1f}%."
                    if budget.is_battery_reserve_compliant
                    else (
                        f"Battery reserve floor violated! Minimum reached "
                        f"{budget.min_soc_reached * 100.0:.1f}%, deficit of "
                        f"{budget.energy_deficit_wh:.1f} Wh."
                    )
                ),
            )
        )

        # 2. Return-to-Lander Contingency
        if res_cfg.require_return_contingency:
            if return_route is None:
                return_status = ConstraintStatus.UNKNOWN
                return_obs = None
                return_expl = (
                    "Return route not supplied; cannot verify return contingency viability."
                )
            elif return_route.feasibility_status == RouteFeasibilityStatus.UNKNOWN:
                return_status = ConstraintStatus.UNKNOWN
                return_obs = None
                return_expl = (
                    "Return route traversability is UNKNOWN; "
                    "return contingency cannot be certified."
                )
            elif return_route.feasibility_status != RouteFeasibilityStatus.FEASIBLE:
                return_status = ConstraintStatus.VIOLATED
                return_obs = 0.0
                return_expl = (
                    f"Return route is infeasible ({return_route.feasibility_status.value}); "
                    f"return contingency violated."
                )
            elif not budget.return_contingency_viable:
                return_status = ConstraintStatus.VIOLATED
                return_obs = 0.0
                return_expl = (
                    "Insufficient battery capacity to safely execute return traverse while "
                    "maintaining safe reserve floor."
                )
            else:
                return_status = ConstraintStatus.SATISFIED
                return_obs = 1.0
                return_expl = (
                    "Sufficient battery energy remains to execute return traverse to lander."
                )

            results.append(
                ConstraintEvaluationDetail(
                    constraint_id="RETURN_CONTINGENCY_VIABLE",
                    name="Return-to-Lander Contingency Viability",
                    status=return_status,
                    threshold_value=1.0,
                    observed_value=return_obs,
                    unit="boolean",
                    margin=None,
                    is_mandatory=True,
                    explanation=return_expl,
                )
            )

        # 3. Maximum Mission Duration
        max_dur_hours = (
            res_cfg.max_mission_duration_hours or scenario.timeline_config.max_duration_hours
        )
        dur_margin = max_dur_hours - total_duration_hours
        dur_status = ConstraintStatus.SATISFIED if dur_margin >= 0.0 else ConstraintStatus.VIOLATED
        results.append(
            ConstraintEvaluationDetail(
                constraint_id="MAX_MISSION_DURATION",
                name="Maximum Mission Duration Limit",
                status=dur_status,
                threshold_value=max_dur_hours,
                observed_value=total_duration_hours,
                unit="hours",
                margin=dur_margin,
                is_mandatory=True,
                explanation=(
                    f"Total mission elapsed time ({total_duration_hours:.2f} hrs) is within "
                    f"configured limit ({max_dur_hours:.2f} hrs)."
                    if dur_status == ConstraintStatus.SATISFIED
                    else (
                        f"Mission elapsed time ({total_duration_hours:.2f} hrs) exceeds "
                        f"configured limit ({max_dur_hours:.2f} hrs)."
                    )
                ),
            )
        )

        # 4. Maximum Travel Distance (if configured)
        if res_cfg.max_travel_distance_m is not None:
            dist_margin = res_cfg.max_travel_distance_m - total_distance_m
            dist_status = (
                ConstraintStatus.SATISFIED if dist_margin >= 0.0 else ConstraintStatus.VIOLATED
            )
            results.append(
                ConstraintEvaluationDetail(
                    constraint_id="MAX_TRAVEL_DISTANCE",
                    name="Maximum Allowable Travel Distance",
                    status=dist_status,
                    threshold_value=res_cfg.max_travel_distance_m,
                    observed_value=total_distance_m,
                    unit="meters",
                    margin=dist_margin,
                    is_mandatory=False,
                    explanation=(
                        f"Cumulative distance ({total_distance_m:.1f} m) within limit "
                        f"({res_cfg.max_travel_distance_m:.1f} m)."
                        if dist_status == ConstraintStatus.SATISFIED
                        else (
                            f"Cumulative travel distance ({total_distance_m:.1f} m) exceeds "
                            f"configured limit ({res_cfg.max_travel_distance_m:.1f} m)."
                        )
                    ),
                )
            )

        # 5. Science Objective Completion
        science_events = [e for e in events if e.event_type == MissionEventType.SCIENCE_ACTIVITY]
        failed_science = [
            e for e in science_events if e.status in (EventStatus.FAILED, EventStatus.BLOCKED)
        ]
        unknown_science = [e for e in science_events if e.status == EventStatus.UNKNOWN]

        if failed_science:
            obj_status = ConstraintStatus.VIOLATED
            obj_expl = (
                f"{len(failed_science)} science objective(s) failed or "
                "were blocked during execution."
            )
        elif unknown_science:
            obj_status = ConstraintStatus.UNKNOWN
            obj_expl = (
                f"{len(unknown_science)} science objective(s) could not be certified due to "
                f"UNKNOWN environmental (illumination/communication) or route conditions."
            )
        else:
            obj_status = ConstraintStatus.SATISFIED
            obj_expl = (
                f"All {len(science_events)} planned science objectives executed and "
                f"verified successfully."
            )

        results.append(
            ConstraintEvaluationDetail(
                constraint_id="SCIENCE_OBJECTIVES_EXECUTED",
                name="Mandatory Science Objectives Execution",
                status=obj_status,
                threshold_value=float(len(scenario.science_objectives)),
                observed_value=float(
                    len(science_events) - len(failed_science) - len(unknown_science)
                )
                if obj_status == ConstraintStatus.SATISFIED
                else None,
                unit="objectives",
                margin=float(len(failed_science) + len(unknown_science)),
                is_mandatory=True,
                explanation=obj_expl,
            )
        )

        # 6. G7 Terrain Traversability & Hazard Verification
        if routes:
            unverified_routes = [
                r for r in routes if r.feasibility_status == RouteFeasibilityStatus.UNKNOWN
            ]
            infeasible_routes = [
                r
                for r in routes
                if r.feasibility_status
                not in (RouteFeasibilityStatus.FEASIBLE, RouteFeasibilityStatus.UNKNOWN)
            ]
            if infeasible_routes:
                trav_status = ConstraintStatus.VIOLATED
                trav_obs = 0.0
                trav_expl = (
                    f"{len(infeasible_routes)} traverse leg(s) impassable across lunar terrain."
                )
            elif unverified_routes:
                trav_status = ConstraintStatus.UNKNOWN
                trav_obs = None
                trav_expl = (
                    f"{len(unverified_routes)} traverse leg(s) have UNKNOWN terrain traversability "
                    f"(empirical G7 DEM A* uninvoked)."
                )
            else:
                trav_status = ConstraintStatus.SATISFIED
                trav_obs = 1.0
                trav_expl = (
                    f"All {len(routes)} traverse leg(s) verified traversable via G7 A* pathfinding."
                )

            results.append(
                ConstraintEvaluationDetail(
                    constraint_id="TERRAIN_TRAVERSABILITY_VERIFIED",
                    name="G7 Terrain Traversability & Hazard Verification",
                    status=trav_status,
                    threshold_value=1.0,
                    observed_value=trav_obs,
                    unit="boolean",
                    margin=None,
                    is_mandatory=True,
                    explanation=trav_expl,
                )
            )

        return tuple(results)
