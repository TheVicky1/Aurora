"""Scenario validation engine for Project Aurora Gate M5.

Performs strict fail-closed validation of scenario parameters, coordinate systems,
temporal bounds, resource constraints, and computes deterministic configuration digests.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from simulator.mission_simulation.contracts import (
    LunarSurfaceCoordinate,
    MissionScenario,
)


class ScenarioValidationError(ValueError):
    """Raised when a mission scenario configuration fails validation."""

    def __init__(self, message: str, errors: list[str] | None = None) -> None:
        self.message = message
        self.errors = errors or [message]
        super().__init__(f"ScenarioValidationError: {message}")


def compute_scenario_digest(scenario_dict: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 digest of a scenario configuration dictionary."""
    normalized = json.dumps(scenario_dict, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class ScenarioValidator:
    """Validates mission scenarios before execution."""

    @classmethod
    def validate_coordinate(
        cls, coord: LunarSurfaceCoordinate, field_name: str = "coordinate"
    ) -> list[str]:
        errors: list[str] = []
        if not (-90.0 <= coord.latitude_deg <= 90.0):
            errors.append(
                f"{field_name}.latitude_deg ({coord.latitude_deg}) must be between -90 and 90°."
            )
        if not (-180.0 <= coord.longitude_deg <= 360.0):
            errors.append(
                f"{field_name}.longitude_deg ({coord.longitude_deg}) must be between -180 and 360°."
            )
        return errors

    @classmethod
    def validate_utc_iso8601(
        cls, epoch_str: str, field_name: str = "start_epoch_utc"
    ) -> tuple[bool, str | None]:
        try:
            # Handle trailing Z
            clean_str = epoch_str.replace("Z", "+00:00")
            datetime.fromisoformat(clean_str)
            return True, None
        except Exception as ex:
            return False, f"Invalid ISO-8601 UTC timestamp for {field_name}: '{epoch_str}' ({ex})"

    @classmethod
    def validate(cls, scenario: MissionScenario) -> list[str]:
        """Perform comprehensive validation and return list of validation errors."""
        errors: list[str] = []

        # 1. Identity validation
        if not scenario.scenario_id or not scenario.scenario_id.strip():
            errors.append("scenario_id must not be empty.")
        if not scenario.scenario_name or not scenario.scenario_name.strip():
            errors.append("scenario_name must not be empty.")

        # 2. Landing site validation
        if not scenario.landing_site.candidate_id:
            errors.append("landing_site.candidate_id must not be empty.")
        errors.extend(
            cls.validate_coordinate(scenario.landing_site.coordinates, "landing_site.coordinates")
        )

        # 3. Science objectives
        if not scenario.science_objectives:
            errors.append("Scenario must specify at least one ScienceObjective.")
        objective_ids = set()
        for idx, obj in enumerate(scenario.science_objectives):
            if not obj.objective_id:
                errors.append(f"science_objectives[{idx}].objective_id must not be empty.")
            elif obj.objective_id in objective_ids:
                errors.append(f"Duplicate objective_id '{obj.objective_id}' at index {idx}.")
            objective_ids.add(obj.objective_id)

            errors.extend(
                cls.validate_coordinate(
                    obj.target_location, f"science_objectives[{idx}].target_location"
                )
            )
            if obj.required_dwell_duration_sec < 0.0:
                errors.append(
                    f"science_objectives[{idx}].required_dwell_duration_sec must be non-negative."
                )

        # 4. Timeline config
        valid_utc, utc_err = cls.validate_utc_iso8601(scenario.timeline_config.start_epoch_utc)
        if not valid_utc and utc_err:
            errors.append(utc_err)

        if scenario.timeline_config.max_duration_hours <= 0.0:
            errors.append("timeline_config.max_duration_hours must be positive.")
        if scenario.timeline_config.max_duration_hours > 720.0:  # Max 30 days
            errors.append(
                "timeline_config.max_duration_hours exceeds maximum limit of 720 hours (30 days)."
            )

        # 5. Resource constraints
        res = scenario.resource_constraints
        if res.initial_battery_wh <= 0.0:
            errors.append("resource_constraints.initial_battery_wh must be positive.")
        if not (0.05 <= res.min_safe_battery_soc <= 0.50):
            errors.append(
                "resource_constraints.min_safe_battery_soc must be between 0.05 and 0.50."
            )

        if res.max_travel_distance_m is not None and res.max_travel_distance_m <= 0.0:
            errors.append(
                "resource_constraints.max_travel_distance_m must be positive when configured."
            )
        if res.max_mission_duration_hours is not None and res.max_mission_duration_hours <= 0.0:
            errors.append(
                "resource_constraints.max_mission_duration_hours must be positive when configured."
            )

        return errors

    @classmethod
    def validate_and_raise(cls, scenario: MissionScenario) -> None:
        """Validate scenario and raise ScenarioValidationError if any rule fails."""
        errors = cls.validate(scenario)
        if errors:
            err_summary = "; ".join(errors)
            raise ScenarioValidationError(
                f"Scenario '{scenario.scenario_id}' has {len(errors)} validation failure(s): "
                f"{err_summary}",
                errors=errors,
            )
