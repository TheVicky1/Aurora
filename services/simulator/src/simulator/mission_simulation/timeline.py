"""Time-dependent mission timeline simulation engine for Project Aurora Gate M5.

Constructs ordered event sequences (deployment, traverses, science dwells, return),
propagates mission elapsed time (MET) and ISO-8601 UTC timestamps, updates battery
state of charge, checks environmental and communication constraints per activity,
and reconciles timeline energy totals with the unified aggregate resource budget.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from simulator.mission_simulation.contracts import (
    EventStatus,
    MissionEventType,
    MissionScenario,
    TimelineEvent,
)
from simulator.mobility.contracts.models import (
    RouteFeasibilityStatus,
    RouteWaypoint,
    RoverProfile,
    TraverseRoute,
)


def add_seconds_to_iso_utc(start_iso: str, seconds: float) -> str:
    """Add seconds to an ISO-8601 UTC string and return formatted UTC string."""
    clean_str = start_iso.replace("Z", "+00:00")
    dt = datetime.fromisoformat(clean_str)
    dt_new = dt + timedelta(seconds=seconds)
    return dt_new.strftime("%Y-%m-%dT%H:%M:%SZ")


def check_interval_illumination(
    start_utc_str: str,
    end_utc_str: str,
    illumination_data: Any | None,
) -> str:
    """Evaluate whether [start_utc, end_utc] is illuminated, shadowed, or unknown.

    Consumes G5 TemporalIlluminationResult or continuous sunlit/shadow interval tuples.
    If no empirical G5 data is supplied, returns strictly UNKNOWN.
    """
    if illumination_data is None:
        return "UNKNOWN"

    dt_start = datetime.fromisoformat(start_utc_str.replace("Z", "+00:00"))
    dt_end = datetime.fromisoformat(end_utc_str.replace("Z", "+00:00"))

    # Check G5 TemporalIlluminationResult or object with interval tuples
    sunlit = getattr(illumination_data, "continuous_sunlit_intervals", ())
    shadow = getattr(illumination_data, "continuous_shadow_intervals", ())

    if isinstance(illumination_data, (list, tuple)):
        # Sequence of intervals
        sunlit = [i for i in illumination_data if getattr(i, "interval_type", "") == "DAYLIGHT"]
        shadow = [i for i in illumination_data if getattr(i, "interval_type", "") == "DARKNESS"]

    for interval in sunlit:
        i_start_str = getattr(interval, "start_utc", None)
        i_end_str = getattr(interval, "end_utc", None)
        if i_start_str and i_end_str:
            i_start = datetime.fromisoformat(i_start_str.replace("Z", "+00:00"))
            i_end = datetime.fromisoformat(i_end_str.replace("Z", "+00:00"))
            if i_start <= dt_start and dt_end <= i_end:
                return "DIRECTLY_ILLUMINATED"

    for interval in shadow:
        i_start_str = getattr(interval, "start_utc", None)
        i_end_str = getattr(interval, "end_utc", None)
        if i_start_str and i_end_str:
            i_start = datetime.fromisoformat(i_start_str.replace("Z", "+00:00"))
            i_end = datetime.fromisoformat(i_end_str.replace("Z", "+00:00"))
            if i_start <= dt_start and dt_end <= i_end:
                return "SHADOWED"

    return "UNKNOWN"


def check_interval_communication(
    start_utc_str: str,
    end_utc_str: str,
    communication_data: Any | None,
) -> str:
    """Evaluate whether [start_utc, end_utc] has clear line-of-sight communication.

    Consumes M4 CommunicationVisibilityResult or visibility interval sequences.
    If no empirical M4 data is supplied, returns strictly UNKNOWN.
    """
    if communication_data is None:
        return "UNKNOWN"

    dt_start = datetime.fromisoformat(start_utc_str.replace("Z", "+00:00"))
    dt_end = datetime.fromisoformat(end_utc_str.replace("Z", "+00:00"))

    intervals = getattr(communication_data, "intervals", communication_data)
    if isinstance(intervals, (list, tuple)):
        for interval in intervals:
            i_start_str = getattr(interval, "start_epoch_utc", None)
            i_end_str = getattr(interval, "end_epoch_utc", None)
            if i_start_str and i_end_str:
                i_start = datetime.fromisoformat(i_start_str.replace("Z", "+00:00"))
                i_end = datetime.fromisoformat(i_end_str.replace("Z", "+00:00"))
                status = getattr(interval, "status", None)
                status_val = status.value if hasattr(status, "value") else str(status)
                if i_start <= dt_start and dt_end <= i_end:
                    if status_val == "CLEAR":
                        return "CLEAR"
                    elif status_val == "OBSTRUCTED":
                        return "OBSTRUCTED"
                    else:
                        return "UNKNOWN"

    return "UNKNOWN"


class MissionTimelineSimulator:
    """Simulates time-dependent event execution and battery state progression."""

    @classmethod
    def simulate_timeline(
        cls,
        scenario: MissionScenario,
        rover_profile: RoverProfile,
        routes: list[TraverseRoute],
        waypoints: tuple[RouteWaypoint, ...],
        illumination_data: Any | None = None,
        communication_data: Any | None = None,
    ) -> tuple[tuple[TimelineEvent, ...], float, float]:
        """Simulate ordered timeline events and return (events, distance_m, duration_hours)."""
        events: list[TimelineEvent] = []
        current_met_sec = 0.0
        start_utc = scenario.timeline_config.start_epoch_utc
        initial_battery_wh = scenario.resource_constraints.initial_battery_wh
        current_battery_wh = initial_battery_wh
        total_distance_m = 0.0

        # Event 1: MISSION_START
        start_illum = check_interval_illumination(start_utc, start_utc, illumination_data)
        start_comm = check_interval_communication(start_utc, start_utc, communication_data)
        events.append(
            TimelineEvent(
                event_id="EVT_000_MISSION_START",
                event_type=MissionEventType.MISSION_START,
                name="Mission Initialization & Ephemeris Lock",
                start_epoch_utc=start_utc,
                end_epoch_utc=start_utc,
                elapsed_start_sec=0.0,
                elapsed_end_sec=0.0,
                duration_seconds=0.0,
                location=scenario.landing_site.coordinates,
                start_soc=1.0,
                end_soc=1.0,
                energy_consumed_wh=0.0,
                solar_harvested_wh=0.0,
                illumination_status=start_illum,
                communication_status=start_comm,
                status=EventStatus.COMPLETED,
                notes="Lander touchdown confirmed. Ephemeris and coordinate reference locked.",
            )
        )

        # Event 2: SURFACE_DEPLOYMENT (Configurable duration from timeline_config)
        deploy_dur_sec = scenario.timeline_config.deployment_duration_sec
        deploy_hotel_wh = (rover_profile.base_power_w * deploy_dur_sec) / 3600.0
        end_battery_wh = current_battery_wh - deploy_hotel_wh
        deploy_start_met = current_met_sec
        deploy_end_met = current_met_sec + deploy_dur_sec
        deploy_start_utc = add_seconds_to_iso_utc(start_utc, deploy_start_met)
        deploy_end_utc = add_seconds_to_iso_utc(start_utc, deploy_end_met)

        deploy_illum = check_interval_illumination(
            deploy_start_utc, deploy_end_utc, illumination_data
        )
        deploy_comm = check_interval_communication(
            deploy_start_utc, deploy_end_utc, communication_data
        )

        start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
        end_soc = max(0.0, min(1.0, end_battery_wh / initial_battery_wh))

        events.append(
            TimelineEvent(
                event_id="EVT_001_DEPLOYMENT",
                event_type=MissionEventType.SURFACE_DEPLOYMENT,
                name="Surface Egress & Rover Health Check",
                start_epoch_utc=deploy_start_utc,
                end_epoch_utc=deploy_end_utc,
                elapsed_start_sec=deploy_start_met,
                elapsed_end_sec=deploy_end_met,
                duration_seconds=deploy_dur_sec,
                location=scenario.landing_site.coordinates,
                start_soc=start_soc,
                end_soc=end_soc,
                energy_consumed_wh=deploy_hotel_wh,
                solar_harvested_wh=0.0,
                illumination_status=deploy_illum,
                communication_status=deploy_comm,
                status=EventStatus.COMPLETED,
                notes="Rover egress down ramp and health telemetry verified.",
            )
        )
        current_battery_wh = end_battery_wh
        current_met_sec = deploy_end_met

        # Iterate over science targets
        num_targets = len(scenario.science_objectives)
        for i in range(num_targets):
            route = routes[i]
            target_obj = scenario.science_objectives[i]
            total_distance_m += route.total_distance_m

            # Transit Event
            transit_type = (
                MissionEventType.OUTBOUND_TRAVERSAL
                if i == 0
                else MissionEventType.INTER_TARGET_TRAVERSAL
            )
            transit_dur_sec = route.total_duration_sec
            transit_start_met = current_met_sec
            transit_end_met = current_met_sec + transit_dur_sec
            transit_start_utc = add_seconds_to_iso_utc(start_utc, transit_start_met)
            transit_end_utc = add_seconds_to_iso_utc(start_utc, transit_end_met)

            # Unify leg energy: mechanical locomotion work + baseline hotel power during transit
            leg_hotel_wh = (rover_profile.base_power_w * transit_dur_sec) / 3600.0
            if route.total_energy_consumed_wh > leg_hotel_wh:
                leg_mech_wh = route.total_energy_consumed_wh - leg_hotel_wh
            else:
                leg_mech_wh = route.total_energy_consumed_wh
            transit_total_wh = leg_mech_wh + leg_hotel_wh
            transit_end_wh = current_battery_wh - transit_total_wh

            start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
            end_soc = max(0.0, min(1.0, transit_end_wh / initial_battery_wh))

            leg_illum = check_interval_illumination(
                transit_start_utc, transit_end_utc, illumination_data
            )
            leg_comm = check_interval_communication(
                transit_start_utc, transit_end_utc, communication_data
            )

            # Status derivation based on route feasibility
            if route.feasibility_status == RouteFeasibilityStatus.FEASIBLE:
                transit_status = EventStatus.COMPLETED
                transit_notes = (
                    f"Traversed {route.total_distance_m:.1f} m at avg slope "
                    f"{route.avg_slope_deg:.1f}°."
                )
            elif route.feasibility_status == RouteFeasibilityStatus.UNKNOWN:
                transit_status = EventStatus.UNKNOWN
                transit_notes = (
                    f"Traverse leg unverified: G7 terrain traversability unknown "
                    f"({route.total_distance_m:.1f} m)."
                )
            else:
                transit_status = EventStatus.FAILED
                transit_notes = f"Traverse leg failed: {route.feasibility_status.value}."

            events.append(
                TimelineEvent(
                    event_id=f"EVT_{len(events):03d}_TRANSIT_{target_obj.objective_id}",
                    event_type=transit_type,
                    name=f"Traverse Leg to {target_obj.name}",
                    start_epoch_utc=transit_start_utc,
                    end_epoch_utc=transit_end_utc,
                    elapsed_start_sec=transit_start_met,
                    elapsed_end_sec=transit_end_met,
                    duration_seconds=transit_dur_sec,
                    location=None,
                    start_soc=start_soc,
                    end_soc=end_soc,
                    energy_consumed_wh=transit_total_wh,
                    solar_harvested_wh=0.0,
                    illumination_status=leg_illum,
                    communication_status=leg_comm,
                    status=transit_status,
                    notes=transit_notes,
                )
            )
            current_battery_wh = transit_end_wh
            current_met_sec = transit_end_met

            # Science Dwell Event
            dwell_dur_sec = target_obj.required_dwell_duration_sec
            dwell_start_met = current_met_sec
            dwell_end_met = current_met_sec + dwell_dur_sec
            dwell_start_utc = add_seconds_to_iso_utc(start_utc, dwell_start_met)
            dwell_end_utc = add_seconds_to_iso_utc(start_utc, dwell_end_met)

            dwell_hotel_wh = (rover_profile.base_power_w * dwell_dur_sec) / 3600.0
            dwell_science_wh = (target_obj.payload_power_w * dwell_dur_sec) / 3600.0
            dwell_total_energy_wh = dwell_hotel_wh + dwell_science_wh
            dwell_end_wh = current_battery_wh - dwell_total_energy_wh

            start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
            end_soc = max(0.0, min(1.0, dwell_end_wh / initial_battery_wh))

            dwell_illum = check_interval_illumination(
                dwell_start_utc, dwell_end_utc, illumination_data
            )
            dwell_comm = check_interval_communication(
                dwell_start_utc, dwell_end_utc, communication_data
            )

            # Strict derivation of science activity completion:
            # Missing or unverified conditions must remain UNKNOWN, never assumed completed
            sci_status = EventStatus.COMPLETED
            sci_notes = (
                f"Executed science activity: {target_obj.name} (Priority {target_obj.priority}). "
                f"Instrument draw: {target_obj.payload_power_w} W."
            )

            if target_obj.require_illumination:
                if dwell_illum == "SHADOWED":
                    sci_status = EventStatus.BLOCKED
                    sci_notes = (
                        f"Science activity blocked: {target_obj.name} requires direct solar "
                        f"illumination but location is SHADOWED."
                    )
                elif dwell_illum == "UNKNOWN":
                    sci_status = EventStatus.UNKNOWN
                    sci_notes = (
                        f"Science activity unverified: illumination conditions UNKNOWN "
                        f"for {target_obj.name}."
                    )

            if target_obj.require_communication:
                if dwell_comm == "OBSTRUCTED":
                    sci_status = EventStatus.BLOCKED
                    sci_notes = (
                        f"Science activity blocked: {target_obj.name} requires communication link "
                        f"but line-of-sight is OBSTRUCTED."
                    )
                elif dwell_comm == "UNKNOWN":
                    sci_status = EventStatus.UNKNOWN
                    sci_notes = (
                        f"Science activity unverified: communication visibility UNKNOWN "
                        f"for {target_obj.name}."
                    )

            events.append(
                TimelineEvent(
                    event_id=f"EVT_{len(events):03d}_SCIENCE_{target_obj.objective_id}",
                    event_type=MissionEventType.SCIENCE_ACTIVITY,
                    name=f"Science Activity: {target_obj.name}",
                    start_epoch_utc=dwell_start_utc,
                    end_epoch_utc=dwell_end_utc,
                    elapsed_start_sec=dwell_start_met,
                    elapsed_end_sec=dwell_end_met,
                    duration_seconds=dwell_dur_sec,
                    location=target_obj.target_location,
                    start_soc=start_soc,
                    end_soc=end_soc,
                    energy_consumed_wh=dwell_total_energy_wh,
                    solar_harvested_wh=0.0,
                    illumination_status=dwell_illum,
                    communication_status=dwell_comm,
                    status=sci_status,
                    notes=sci_notes,
                )
            )
            current_battery_wh = dwell_end_wh
            current_met_sec = dwell_end_met

        # Return leg (if present in routes)
        if len(routes) > num_targets:
            return_route = routes[-1]
            total_distance_m += return_route.total_distance_m
            ret_dur_sec = return_route.total_duration_sec
            ret_start_met = current_met_sec
            ret_end_met = current_met_sec + ret_dur_sec
            ret_start_utc = add_seconds_to_iso_utc(start_utc, ret_start_met)
            ret_end_utc = add_seconds_to_iso_utc(start_utc, ret_end_met)

            ret_hotel_wh = (rover_profile.base_power_w * ret_dur_sec) / 3600.0
            if return_route.total_energy_consumed_wh > ret_hotel_wh:
                ret_mech_wh = return_route.total_energy_consumed_wh - ret_hotel_wh
            else:
                ret_mech_wh = return_route.total_energy_consumed_wh
            ret_total_wh = ret_mech_wh + ret_hotel_wh
            ret_end_wh = current_battery_wh - ret_total_wh

            start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
            end_soc = max(0.0, min(1.0, ret_end_wh / initial_battery_wh))

            ret_illum = check_interval_illumination(ret_start_utc, ret_end_utc, illumination_data)
            ret_comm = check_interval_communication(ret_start_utc, ret_end_utc, communication_data)

            if return_route.feasibility_status == RouteFeasibilityStatus.FEASIBLE:
                ret_status = EventStatus.COMPLETED
                ret_notes = f"Safely completed return leg ({return_route.total_distance_m:.1f} m)."
            elif return_route.feasibility_status == RouteFeasibilityStatus.UNKNOWN:
                ret_status = EventStatus.UNKNOWN
                ret_notes = (
                    f"Return traverse unverified: G7 traversability unknown "
                    f"({return_route.total_distance_m:.1f} m)."
                )
            else:
                ret_status = EventStatus.FAILED
                ret_notes = f"Return traverse failed: {return_route.feasibility_status.value}."

            events.append(
                TimelineEvent(
                    event_id=f"EVT_{len(events):03d}_RETURN_TRAVERSE",
                    event_type=MissionEventType.RETURN_TRAVERSAL,
                    name="Return Traverse to Lander Base Station",
                    start_epoch_utc=ret_start_utc,
                    end_epoch_utc=ret_end_utc,
                    elapsed_start_sec=ret_start_met,
                    elapsed_end_sec=ret_end_met,
                    duration_seconds=ret_dur_sec,
                    location=scenario.landing_site.coordinates,
                    start_soc=start_soc,
                    end_soc=end_soc,
                    energy_consumed_wh=ret_total_wh,
                    solar_harvested_wh=0.0,
                    illumination_status=ret_illum,
                    communication_status=ret_comm,
                    status=ret_status,
                    notes=ret_notes,
                )
            )
            current_battery_wh = ret_end_wh
            current_met_sec = ret_end_met

        # Final Event: MISSION_END (with explicit return dwell if configured)
        end_dwell_sec = scenario.timeline_config.return_dwell_duration_sec
        end_hotel_wh = (rover_profile.base_power_w * end_dwell_sec) / 3600.0
        final_battery_wh = current_battery_wh - end_hotel_wh
        end_start_met = current_met_sec
        end_end_met = current_met_sec + end_dwell_sec
        end_start_utc = add_seconds_to_iso_utc(start_utc, end_start_met)
        end_end_utc = add_seconds_to_iso_utc(start_utc, end_end_met)

        end_illum = check_interval_illumination(end_start_utc, end_end_utc, illumination_data)
        end_comm = check_interval_communication(end_start_utc, end_end_utc, communication_data)

        start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
        final_soc = max(0.0, min(1.0, final_battery_wh / initial_battery_wh))

        events.append(
            TimelineEvent(
                event_id=f"EVT_{len(events):03d}_MISSION_END",
                event_type=MissionEventType.MISSION_END,
                name="Surface Mission Phase Termination",
                start_epoch_utc=end_start_utc,
                end_epoch_utc=end_end_utc,
                elapsed_start_sec=end_start_met,
                elapsed_end_sec=end_end_met,
                duration_seconds=end_dwell_sec,
                location=scenario.landing_site.coordinates,
                start_soc=start_soc,
                end_soc=final_soc,
                energy_consumed_wh=end_hotel_wh,
                solar_harvested_wh=0.0,
                illumination_status=end_illum,
                communication_status=end_comm,
                status=EventStatus.COMPLETED,
                notes=f"Mission concluded after {end_end_met / 3600.0:.2f} hours.",
            )
        )

        total_duration_hours = end_end_met / 3600.0
        return tuple(events), total_distance_m, total_duration_hours
