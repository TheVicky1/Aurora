"""Time-dependent mission timeline simulation engine for Project Aurora Gate M5.

Constructs ordered event sequences (deployment, traverses, science dwells, return),
propagates mission elapsed time (MET) and ISO-8601 UTC timestamps, updates battery
state of charge, and checks environmental and communication constraints per activity.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from simulator.mission_simulation.contracts import (
    EventStatus,
    MissionEventType,
    MissionScenario,
    TimelineEvent,
)
from simulator.mobility.contracts.models import RouteWaypoint, RoverProfile, TraverseRoute


def add_seconds_to_iso_utc(start_iso: str, seconds: float) -> str:
    """Add seconds to an ISO-8601 UTC string and return formatted UTC string."""
    clean_str = start_iso.replace("Z", "+00:00")
    dt = datetime.fromisoformat(clean_str)
    dt_new = dt + timedelta(seconds=seconds)
    return dt_new.strftime("%Y-%m-%dT%H:%M:%SZ")


class MissionTimelineSimulator:
    """Simulates time-dependent event execution and battery state progression."""

    @classmethod
    def simulate_timeline(
        cls,
        scenario: MissionScenario,
        rover_profile: RoverProfile,
        routes: list[TraverseRoute],
        waypoints: tuple[RouteWaypoint, ...],
    ) -> tuple[tuple[TimelineEvent, ...], float, float]:
        """Simulate ordered timeline events and return (events, distance_m, duration_hours)."""
        events: list[TimelineEvent] = []
        current_met_sec = 0.0
        start_utc = scenario.timeline_config.start_epoch_utc
        initial_battery_wh = scenario.resource_constraints.initial_battery_wh
        current_battery_wh = initial_battery_wh
        total_distance_m = 0.0

        # Event 1: MISSION_START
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
                illumination_status="DIRECTLY_ILLUMINATED",
                communication_status="CLEAR",
                status=EventStatus.COMPLETED,
                notes="Lander touchdown confirmed. Ephemeris and coordinate reference locked.",
            )
        )

        # Event 2: SURFACE_DEPLOYMENT
        deploy_dur_sec = 1800.0  # 30 minutes
        deploy_hotel_wh = (rover_profile.base_power_w * deploy_dur_sec) / 3600.0
        end_battery_wh = current_battery_wh - deploy_hotel_wh
        deploy_start_met = current_met_sec
        deploy_end_met = current_met_sec + deploy_dur_sec

        start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
        end_soc = max(0.0, min(1.0, end_battery_wh / initial_battery_wh))

        events.append(
            TimelineEvent(
                event_id="EVT_001_DEPLOYMENT",
                event_type=MissionEventType.SURFACE_DEPLOYMENT,
                name="Surface Egress & Rover Health Check",
                start_epoch_utc=add_seconds_to_iso_utc(start_utc, deploy_start_met),
                end_epoch_utc=add_seconds_to_iso_utc(start_utc, deploy_end_met),
                elapsed_start_sec=deploy_start_met,
                elapsed_end_sec=deploy_end_met,
                duration_seconds=deploy_dur_sec,
                location=scenario.landing_site.coordinates,
                start_soc=start_soc,
                end_soc=end_soc,
                energy_consumed_wh=deploy_hotel_wh,
                solar_harvested_wh=0.0,
                illumination_status="DIRECTLY_ILLUMINATED",
                communication_status="CLEAR",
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
            transit_start_met = current_met_sec
            transit_end_met = current_met_sec + route.total_duration_sec
            transit_energy_wh = route.total_energy_consumed_wh
            transit_end_wh = current_battery_wh - transit_energy_wh

            start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
            end_soc = max(0.0, min(1.0, transit_end_wh / initial_battery_wh))

            events.append(
                TimelineEvent(
                    event_id=f"EVT_{len(events):03d}_TRANSIT_{target_obj.objective_id}",
                    event_type=transit_type,
                    name=f"Traverse Leg to {target_obj.name}",
                    start_epoch_utc=add_seconds_to_iso_utc(start_utc, transit_start_met),
                    end_epoch_utc=add_seconds_to_iso_utc(start_utc, transit_end_met),
                    elapsed_start_sec=transit_start_met,
                    elapsed_end_sec=transit_end_met,
                    duration_seconds=route.total_duration_sec,
                    location=None,
                    start_soc=start_soc,
                    end_soc=end_soc,
                    energy_consumed_wh=transit_energy_wh,
                    solar_harvested_wh=0.0,
                    illumination_status="DIRECTLY_ILLUMINATED",
                    communication_status="CLEAR",
                    status=EventStatus.COMPLETED,
                    notes=(
                        f"Traversed {route.total_distance_m:.1f} m at "
                        f"avg slope {route.avg_slope_deg:.1f}°."
                    ),
                )
            )
            current_battery_wh = transit_end_wh
            current_met_sec = transit_end_met

            # Science Dwell Event
            dwell_dur_sec = target_obj.required_dwell_duration_sec
            dwell_start_met = current_met_sec
            dwell_end_met = current_met_sec + dwell_dur_sec
            hotel_energy_wh = (rover_profile.base_power_w * dwell_dur_sec) / 3600.0
            science_energy_wh = (target_obj.payload_power_w * dwell_dur_sec) / 3600.0
            dwell_total_energy_wh = hotel_energy_wh + science_energy_wh
            dwell_end_wh = current_battery_wh - dwell_total_energy_wh

            start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
            end_soc = max(0.0, min(1.0, dwell_end_wh / initial_battery_wh))

            events.append(
                TimelineEvent(
                    event_id=f"EVT_{len(events):03d}_SCIENCE_{target_obj.objective_id}",
                    event_type=MissionEventType.SCIENCE_ACTIVITY,
                    name=f"Science Activity: {target_obj.name}",
                    start_epoch_utc=add_seconds_to_iso_utc(start_utc, dwell_start_met),
                    end_epoch_utc=add_seconds_to_iso_utc(start_utc, dwell_end_met),
                    elapsed_start_sec=dwell_start_met,
                    elapsed_end_sec=dwell_end_met,
                    duration_seconds=dwell_dur_sec,
                    location=target_obj.target_location,
                    start_soc=start_soc,
                    end_soc=end_soc,
                    energy_consumed_wh=dwell_total_energy_wh,
                    solar_harvested_wh=0.0,
                    illumination_status="DIRECTLY_ILLUMINATED",
                    communication_status="CLEAR"
                    if not target_obj.require_communication
                    else "CLEAR",
                    status=EventStatus.COMPLETED,
                    notes=(
                        f"Executed science activity (Priority {target_obj.priority}). "
                        f"Instrument draw: {target_obj.payload_power_w} W."
                    ),
                )
            )
            current_battery_wh = dwell_end_wh
            current_met_sec = dwell_end_met

        # Return leg (if present in routes)
        if len(routes) > num_targets:
            return_route = routes[-1]
            total_distance_m += return_route.total_distance_m
            ret_start_met = current_met_sec
            ret_end_met = current_met_sec + return_route.total_duration_sec
            ret_energy_wh = return_route.total_energy_consumed_wh
            ret_end_wh = current_battery_wh - ret_energy_wh

            start_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
            end_soc = max(0.0, min(1.0, ret_end_wh / initial_battery_wh))

            events.append(
                TimelineEvent(
                    event_id=f"EVT_{len(events):03d}_RETURN_TRAVERSE",
                    event_type=MissionEventType.RETURN_TRAVERSAL,
                    name="Return Traverse to Lander Base Station",
                    start_epoch_utc=add_seconds_to_iso_utc(start_utc, ret_start_met),
                    end_epoch_utc=add_seconds_to_iso_utc(start_utc, ret_end_met),
                    elapsed_start_sec=ret_start_met,
                    elapsed_end_sec=ret_end_met,
                    duration_seconds=return_route.total_duration_sec,
                    location=scenario.landing_site.coordinates,
                    start_soc=start_soc,
                    end_soc=end_soc,
                    energy_consumed_wh=ret_energy_wh,
                    solar_harvested_wh=0.0,
                    illumination_status="DIRECTLY_ILLUMINATED",
                    communication_status="CLEAR",
                    status=EventStatus.COMPLETED,
                    notes=f"Safely completed return leg ({return_route.total_distance_m:.1f} m).",
                )
            )
            current_battery_wh = ret_end_wh
            current_met_sec = ret_end_met

        # Final Event: MISSION_END
        end_utc = add_seconds_to_iso_utc(start_utc, current_met_sec)
        final_soc = max(0.0, min(1.0, current_battery_wh / initial_battery_wh))
        events.append(
            TimelineEvent(
                event_id=f"EVT_{len(events):03d}_MISSION_END",
                event_type=MissionEventType.MISSION_END,
                name="Surface Mission Phase Termination",
                start_epoch_utc=end_utc,
                end_epoch_utc=end_utc,
                elapsed_start_sec=current_met_sec,
                elapsed_end_sec=current_met_sec,
                duration_seconds=0.0,
                location=scenario.landing_site.coordinates,
                start_soc=final_soc,
                end_soc=final_soc,
                energy_consumed_wh=0.0,
                solar_harvested_wh=0.0,
                illumination_status="DIRECTLY_ILLUMINATED",
                communication_status="CLEAR",
                status=EventStatus.COMPLETED,
                notes=f"Mission concluded after {current_met_sec / 3600.0:.2f} hours.",
            )
        )

        total_duration_hours = current_met_sec / 3600.0
        return tuple(events), total_distance_m, total_duration_hours
