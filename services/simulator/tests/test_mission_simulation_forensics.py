"""Forensic analysis and edge-case verification test suite for Project Aurora Gate M5."""

from __future__ import annotations

import pytest

from simulator.mission_simulation import (
    ConstraintStatus,
    LunarSurfaceCoordinate,
    MissionEventType,
    MissionFeasibilityStatus,
    MissionScenario,
    MissionSimulationService,
    ResourceConstraintConfiguration,
    ScenarioCategory,
    ScenarioProvenance,
    ScenarioValidationError,
    ScenarioValidator,
    ScienceObjective,
    SelectedCandidateReference,
    SolarGenerationConfig,
    SolarGenerationModelType,
    TimelineConfiguration,
)


@pytest.fixture
def base_scenario() -> MissionScenario:
    return MissionScenario(
        scenario_id="SCENARIO_FORENSIC_BASE",
        scenario_name="Forensic Base Exploration Scenario",
        scenario_category=ScenarioCategory.BASELINE,
        description="Forensic baseline scenario.",
        landing_site=SelectedCandidateReference(
            candidate_id="CANDIDATE_PRIME_MERIDIAN",
            candidate_name="Prime Meridian Test Candidate",
            coordinates=LunarSurfaceCoordinate(
                latitude_deg=0.0,  # Zero latitude (equator)
                longitude_deg=0.0,  # Zero longitude (prime meridian)
                elevation_m=0.0,
            ),
        ),
        rover_profile_id="ROVER_POLAR_STD_V1",
        science_objectives=(
            ScienceObjective(
                objective_id="OBJ_01",
                name="Equatorial Soil Assay",
                target_location=LunarSurfaceCoordinate(
                    latitude_deg=0.001,
                    longitude_deg=0.001,
                    elevation_m=0.0,
                ),
                required_dwell_duration_sec=1200.0,
                priority=1,
                require_illumination=True,
                require_communication=False,
                payload_power_w=15.0,
            ),
        ),
        timeline_config=TimelineConfiguration(
            start_epoch_utc="2026-11-13T00:00:00Z",
            max_duration_hours=24.0,
        ),
        resource_constraints=ResourceConstraintConfiguration(
            initial_battery_wh=1000.0,
            min_safe_battery_soc=0.20,
            require_return_contingency=True,
        ),
        solar_config=SolarGenerationConfig(
            model_type=SolarGenerationModelType.UNMODELLED,
        ),
        provenance=ScenarioProvenance(
            created_at_utc="2026-11-13T00:00:00Z",
            configuration_digest="DIGEST_FORENSIC",
        ),
    )


def test_zero_valued_coordinates_preserved(base_scenario: MissionScenario):
    """Verify equator and prime meridian (0.0, 0.0) coordinates are preserved."""
    service = MissionSimulationService()
    report = service.simulate_scenario(base_scenario)

    start_evt = report.timeline[0]
    assert start_evt.location is not None
    assert start_evt.location.latitude_deg == 0.0
    assert start_evt.location.longitude_deg == 0.0


def test_solar_generation_cosine_zenith_model(base_scenario: MissionScenario):
    """Verify SIMPLIFIED_ZENITH_COSINE harvests positive solar energy."""
    service = MissionSimulationService()

    # Unmodelled baseline
    rep_unmodelled = service.simulate_scenario(base_scenario)
    assert rep_unmodelled.resource_budget.total_solar_generated_wh == 0.0

    # Solar enabled scenario
    solar_scenario = base_scenario.model_copy(
        update={
            "solar_config": SolarGenerationConfig(
                model_type=SolarGenerationModelType.SIMPLIFIED_ZENITH_COSINE,
                panel_area_m2=2.0,
                panel_efficiency=0.30,
            )
        }
    )
    rep_solar = service.simulate_scenario(solar_scenario)
    assert rep_solar.resource_budget.total_solar_generated_wh > 0.0
    assert rep_solar.resource_budget.net_energy_wh > rep_unmodelled.resource_budget.net_energy_wh


def test_return_contingency_toggle_behavior(base_scenario: MissionScenario):
    """Verify disabling return contingency omits return traverse leg and saves locomotion energy."""
    service = MissionSimulationService()

    # With return contingency (default)
    rep_with_return = service.simulate_scenario(base_scenario)
    return_events = [
        e for e in rep_with_return.timeline if e.event_type == MissionEventType.RETURN_TRAVERSAL
    ]
    assert len(return_events) == 1

    # Without return contingency
    no_return_scenario = base_scenario.model_copy(
        update={
            "resource_constraints": base_scenario.resource_constraints.model_copy(
                update={"require_return_contingency": False}
            )
        }
    )
    rep_no_return = service.simulate_scenario(no_return_scenario)
    no_return_events = [
        e for e in rep_no_return.timeline if e.event_type == MissionEventType.RETURN_TRAVERSAL
    ]
    assert len(no_return_events) == 0
    assert (
        rep_no_return.resource_budget.locomotion_energy_wh
        < rep_with_return.resource_budget.locomotion_energy_wh
    )


def test_max_duration_violation_triggers_infeasible(base_scenario: MissionScenario):
    """Verify exceeding configured max_duration_hours flags violation and INFEASIBLE."""
    service = MissionSimulationService()

    # Set unrealistically short max duration (e.g. 0.1 hours = 6 mins)
    short_scenario = base_scenario.model_copy(
        update={
            "timeline_config": base_scenario.timeline_config.model_copy(
                update={"max_duration_hours": 0.1}
            )
        }
    )
    report = service.simulate_scenario(short_scenario)

    assert report.feasibility_status == MissionFeasibilityStatus.INFEASIBLE
    dur_constraint = next(
        c for c in report.constraints if c.constraint_id == "MAX_MISSION_DURATION"
    )
    assert dur_constraint.status == ConstraintStatus.VIOLATED


def test_max_travel_distance_violation(base_scenario: MissionScenario):
    """Verify exceeding max_travel_distance_m flags violation."""
    service = MissionSimulationService()

    # Set very tight distance limit (e.g. 10 meters)
    tight_dist_scenario = base_scenario.model_copy(
        update={
            "resource_constraints": base_scenario.resource_constraints.model_copy(
                update={"max_travel_distance_m": 10.0}
            )
        }
    )
    report = service.simulate_scenario(tight_dist_scenario)

    dist_constraint = next(
        c for c in report.constraints if c.constraint_id == "MAX_TRAVEL_DISTANCE"
    )
    assert dist_constraint.status == ConstraintStatus.VIOLATED
    # Since max_travel_distance is optional (non-mandatory), status is MARGINAL
    assert report.feasibility_status == MissionFeasibilityStatus.MARGINAL


def test_empty_science_objectives_rejected(base_scenario: MissionScenario):
    """Verify scenario with empty science objectives fails validation."""
    empty_scenario = base_scenario.model_copy(update={"science_objectives": ()})
    with pytest.raises(ScenarioValidationError):
        ScenarioValidator.validate_and_raise(empty_scenario)
