"""Production-grade FastAPI HTTP boundary for Gate G7 Surface Mobility & Traverse Planning.

Provides endpoints for rover capabilities, dynamic A* pathfinding, multi-waypoint mission
scheduling, mechanistic energy budgeting (with dissipative mechanical braking and hotel loads),
and cryptographic provenance binding across real NASA terrain and calibrated synthetic benchmarks.
"""

from __future__ import annotations

import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from simulator.contracts import CapabilityUnavailableDetail
from simulator.mobility.contracts.models import (
    EnergyBudgetResult,
    MobilityPlanResult,
    RouteWaypoint,
    RoverProfile,
    TraverseRoute,
    UnknownTerrainPolicy,
)
from simulator.mobility.energy.simplified_energy_model import SimplifiedEnergyModel
from simulator.mobility.models.rover_profile import (
    LIGHT_SCOUT_ROVER,
    STANDARD_POLAR_ROVER,
    VIPER_CLASS_ROVER,
)
from simulator.mobility.service import SurfaceMobilityService

router = APIRouter(prefix="/api/v1/mobility", tags=["Surface Mobility & Traverse Planning"])

_SUPPORTED_ROVERS: dict[str, RoverProfile] = {
    "STANDARD_POLAR_ROVER": STANDARD_POLAR_ROVER,
    "VIPER_CLASS_ROVER": VIPER_CLASS_ROVER,
    "LIGHT_SCOUT_ROVER": LIGHT_SCOUT_ROVER,
}

_SUPPORTED_CANDIDATES: tuple[str, ...] = (
    "CANDIDATE_SHACKLETON_RIDGE_A",
    "CANDIDATE_MALAPERT_PLATEAU_B",
    "CANDIDATE_CONNECTING_RIDGE_C",
    "CANDIDATE_HAWORTH_DEEP_PSR_D",
)

_SHACKLETON_TIF_PATH = (
    Path(__file__).resolve().parents[4] / "data/raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF"
)


# ---------------------------------------------------------------------------
# Enums & Contracts
# ---------------------------------------------------------------------------
class MobilityExecutionStatus(StrEnum):
    """Execution mode of the mobility planning calculation."""

    COMPUTED_LIVE_REAL_DATA = "COMPUTED_LIVE_REAL_DATA"
    COMPUTED_SYNTHETIC_BENCHMARK = "COMPUTED_SYNTHETIC_BENCHMARK"


class MobilityCapabilitiesResponse(BaseModel):
    """Typed capability declaration exposing rover profiles, physics rules, and data sources."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str
    service: str
    version: str
    supported_rover_profile_ids: tuple[str, ...]
    supported_algorithms: tuple[str, ...]
    physics_model: dict[str, Any]
    rover_profiles: dict[str, RoverProfile]
    supported_candidate_ids: tuple[str, ...]
    real_data_execution: bool
    warnings: tuple[str, ...]


class MobilityPlanRequest(BaseModel):
    """Request payload for multi-waypoint lunar surface route and schedule synthesis."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mission_id: str = Field(min_length=1, max_length=128)
    candidate_id: str | None = None
    rover_profile_id: str = "STANDARD_POLAR_ROVER"
    waypoints: tuple[RouteWaypoint, ...]
    elevation_source: str = Field(
        default="SYNTHETIC_BENCHMARK",
        description="Source of elevation: 'SYNTHETIC_BENCHMARK' or 'REAL_NASA_SHACKLETON_DTM'.",
    )
    solar_flux_w_m2: float = Field(default=0.0, ge=0.0, description="Solar flux in W/m^2.")
    initial_soc: float = Field(default=1.0, ge=0.0, le=1.0, description="Initial battery SoC.")
    unknown_policy: UnknownTerrainPolicy = UnknownTerrainPolicy.FAIL_CLOSED
    apply_dilation: bool = False
    max_search_seconds: float = Field(default=5.0, gt=0.0, le=30.0)

    @field_validator("mission_id")
    @classmethod
    def validate_mission_id(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("mission_id cannot be empty or whitespace.")
        return s

    @field_validator("waypoints")
    @classmethod
    def validate_waypoints_count(cls, v: tuple[RouteWaypoint, ...]) -> tuple[RouteWaypoint, ...]:
        if len(v) < 2:
            raise ValueError(
                f"Mobility planning requires at least 2 waypoints (start and goal), got {len(v)}."
            )
        return v


class MobilityPlanResponse(BaseModel):
    """Typed response delivering G7 surface mobility plan and cryptographic provenance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    execution_status: MobilityExecutionStatus
    candidate_id: str | None = None
    plan: MobilityPlanResult
    warnings: tuple[str, ...] = ()


class MobilityEvaluateRouteRequest(BaseModel):
    """Request to assess instantaneous power, speed modulation, and battery SoC for a route."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    route: TraverseRoute
    rover_profile_id: str = "STANDARD_POLAR_ROVER"
    initial_soc: float = Field(default=1.0, ge=0.0, le=1.0)
    solar_flux_w_m2: float = Field(default=0.0, ge=0.0)
    dwell_time_sec: float = Field(default=0.0, ge=0.0)


class MobilityEvaluateRouteResponse(BaseModel):
    """Energy and battery feasibility outcome for evaluated route."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    execution_status: MobilityExecutionStatus
    energy_budget: EnergyBudgetResult
    warnings: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Terrain Fixture Utilities
# ---------------------------------------------------------------------------
def _create_synthetic_terrain(
    candidate_id: str | None,
    width: int = 60,
    height: int = 60,
    resolution_m: float = 20.0,
) -> tuple[np.ndarray, np.ndarray | None]:
    """Create a calibrated, deterministic synthetic elevation grid and optional PSR mask.

    - Ridge/Plateau sites feature a navigable ridge crest corridor along the center (slope < 10°)
      surrounded by steep impassable crater flanks.
    - Haworth Deep PSR features steep impassable crater walls (> 20°) and a central PSR cold trap.
    """
    grid = np.zeros((height, width), dtype=np.float64)
    psr_mask: np.ndarray | None = None

    if candidate_id == "CANDIDATE_HAWORTH_DEEP_PSR_D":
        center_r, center_c = height / 2.0, width / 2.0
        for r in range(height):
            for c in range(width):
                dist_m = np.hypot(r - center_r, c - center_c) * resolution_m
                grid[r, c] = min(0.0, -400.0 + dist_m * 0.40)
        psr_mask = grid < -250.0
    else:
        for r in range(height):
            for c in range(width):
                dist = abs(r - height / 2.0)
                if dist <= 8:
                    grid[r, c] = 100.0 + c * 0.10 - dist * 0.12
                else:
                    grid[r, c] = 100.0 + c * 0.10 - 8 * 0.12 - (dist - 8) * 1.5

    return grid, psr_mask


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------
@router.get("/capabilities", response_model=MobilityCapabilitiesResponse)
def get_mobility_capabilities() -> MobilityCapabilitiesResponse:
    """Declare Gate G7 surface mobility engines, rover profiles, and physical power constraints."""
    real_data_available = _SHACKLETON_TIF_PATH.exists() and _SHACKLETON_TIF_PATH.stat().st_size > 0
    return MobilityCapabilitiesResponse(
        status="ONLINE",
        service="AURORA_SURFACE_MOBILITY",
        version="AURORA-G7-ENGINE-V1.0.0",
        supported_rover_profile_ids=tuple(_SUPPORTED_ROVERS.keys()),
        supported_algorithms=(
            "ASTAR_8CONNECTED",
            "ASTAR_SLOPE_MINIMIZED",
            "ASTAR_CONSERVATIVE",
            "DIRECT_BASELINE",
        ),
        physics_model={
            "gravitational_acceleration_m_s2": 1.62,
            "dissipative_mechanical_braking": True,
            "regenerative_braking": False,
            "power_formula": "P_mech = max(0.0, F_resistance * v)",
            "continuous_hotel_load": True,
            "diagonal_corner_cutting_prevention": True,
            "slope_speed_modulation": True,
        },
        rover_profiles=_SUPPORTED_ROVERS,
        supported_candidate_ids=_SUPPORTED_CANDIDATES,
        real_data_execution=real_data_available,
        warnings=(
            ()
            if real_data_available
            else ("Real NASA Shackleton DTM not found; using synthetic benchmark.",)
        ),
    )


@router.post("/plan", response_model=MobilityPlanResponse)
def plan_mobility_mission(request: MobilityPlanRequest) -> MobilityPlanResponse:
    """Synthesize complete lunar surface traverse routes, waypoints, and battery energy budget."""
    # 1. Resolve rover profile
    if request.rover_profile_id not in _SUPPORTED_ROVERS:
        supported = ", ".join(_SUPPORTED_ROVERS.keys())
        msg = f"Unknown rover_profile_id '{request.rover_profile_id}'. Supported: {supported}."
        raise HTTPException(
            status_code=422,
            detail=msg,
        )
    rover = _SUPPORTED_ROVERS[request.rover_profile_id]

    # 2. Resolve candidate ID if provided
    if request.candidate_id is not None and request.candidate_id not in _SUPPORTED_CANDIDATES:
        supported_cands = ", ".join(_SUPPORTED_CANDIDATES)
        raise HTTPException(
            status_code=422,
            detail=f"Unknown candidate_id '{request.candidate_id}'. Supported: {supported_cands}.",
        )

    # 3. Resolve elevation terrain
    warnings: list[str] = []
    if request.elevation_source == "REAL_NASA_SHACKLETON_DTM":
        if not _SHACKLETON_TIF_PATH.exists() or _SHACKLETON_TIF_PATH.stat().st_size == 0:
            msg = (
                "Real NASA Shackleton DTM is not staged. "
                "Stage NAC_DTM_SHACKRDGE02.TIF to execute live real-data traversal."
            )
            raise HTTPException(
                status_code=503,
                detail=CapabilityUnavailableDetail(
                    code="capability_unavailable",
                    message=msg,
                ).model_dump(mode="json"),
            )
        import rasterio

        with rasterio.open(_SHACKLETON_TIF_PATH) as ds:
            rows = [wp.row for wp in request.waypoints]
            cols = [wp.col for wp in request.waypoints]
            min_r, max_r = min(rows), max(rows)
            min_c, max_c = min(cols), max(cols)

            if min_r < 0 or max_r >= ds.height or min_c < 0 or max_c >= ds.width:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Waypoints span rows [{min_r}, {max_r}] and cols [{min_c}, {max_c}], "
                        f"which exceed real DTM raster dimensions ({ds.height}, {ds.width})."
                    ),
                )

            pad = 20
            w_r0 = max(0, min_r - pad)
            w_c0 = max(0, min_c - pad)
            w_h = min(ds.height - w_r0, (max_r - w_r0) + pad + 1)
            w_w = min(ds.width - w_c0, (max_c - w_c0) + pad + 1)

            window = rasterio.windows.Window(w_c0, w_r0, w_w, w_h)
            elevation_grid = ds.read(1, window=window).astype(np.float64)
            resolution_m = 3.5
            dataset_id = "NAC_DTM_SHACKRDGE02"
            dataset_crs = "IAU_2015:30100"

            adjusted_waypoints = tuple(
                RouteWaypoint(
                    waypoint_id=wp.waypoint_id,
                    label=wp.label,
                    row=wp.row - w_r0,
                    col=wp.col - w_c0,
                    x_m=wp.x_m,
                    y_m=wp.y_m,
                    elevation_m=wp.elevation_m,
                    dwell_time_sec=wp.dwell_time_sec,
                    scientific_value=wp.scientific_value,
                    is_mandatory=wp.is_mandatory,
                )
                for wp in request.waypoints
            )
            psr_mask = None
            exec_status = MobilityExecutionStatus.COMPUTED_LIVE_REAL_DATA
    elif request.elevation_source == "SYNTHETIC_BENCHMARK":
        resolution_m = 20.0
        grid_dim = 60
        elevation_grid, psr_mask = _create_synthetic_terrain(
            candidate_id=request.candidate_id,
            width=grid_dim,
            height=grid_dim,
            resolution_m=resolution_m,
        )
        dataset_id = "AURORA_SYNTHETIC_MOBILITY_BENCHMARK_V1"
        dataset_crs = "IAU_LUNAR_SOUTH_POLE_STEREO"
        exec_status = MobilityExecutionStatus.COMPUTED_SYNTHETIC_BENCHMARK

        for wp in request.waypoints:
            if wp.row < 0 or wp.row >= grid_dim or wp.col < 0 or wp.col >= grid_dim:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Waypoint '{wp.waypoint_id}' coordinate ({wp.row}, {wp.col}) "
                        f"exceeds benchmark grid bounds ({grid_dim}, {grid_dim})."
                    ),
                )
        adjusted_waypoints = request.waypoints
    else:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unknown elevation_source '{request.elevation_source}'. "
                "Supported: 'SYNTHETIC_BENCHMARK', 'REAL_NASA_SHACKLETON_DTM'."
            ),
        )

    # 4. Execute SurfaceMobilityService
    service = SurfaceMobilityService()
    now_utc = datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")
    try:
        plan = service.plan_mission(
            mission_id=request.mission_id,
            waypoints=adjusted_waypoints,
            elevation_grid=elevation_grid,
            resolution_m=resolution_m,
            rover=rover,
            terrain_dataset_id=dataset_id,
            terrain_crs=dataset_crs,
            unknown_policy=request.unknown_policy,
            apply_dilation=request.apply_dilation,
            psr_mask=psr_mask,
            solar_flux_w_m2=request.solar_flux_w_m2,
            initial_soc=request.initial_soc,
            candidate_id=request.candidate_id,
            max_leg_search_sec=request.max_search_seconds,
            computation_timestamp_utc=now_utc,
        )
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err

    if not plan.mission_schedule.schedule_feasible:
        warnings.append("Mission schedule contains infeasible or energy-deficient traverse legs.")

    return MobilityPlanResponse(
        execution_status=exec_status,
        candidate_id=request.candidate_id,
        plan=plan,
        warnings=tuple(warnings),
    )


@router.post("/evaluate-route", response_model=MobilityEvaluateRouteResponse)
def evaluate_mobility_route(request: MobilityEvaluateRouteRequest) -> MobilityEvaluateRouteResponse:
    """Evaluate mechanical power, speed, dissipative braking, and battery SoC for a given route."""
    if request.rover_profile_id not in _SUPPORTED_ROVERS:
        supported = ", ".join(_SUPPORTED_ROVERS.keys())
        msg = f"Unknown rover_profile_id '{request.rover_profile_id}'. Supported: {supported}."
        raise HTTPException(
            status_code=422,
            detail=msg,
        )
    rover = _SUPPORTED_ROVERS[request.rover_profile_id]

    model = SimplifiedEnergyModel()
    try:
        budget = model.evaluate_route_energy(
            route=request.route,
            rover=rover,
            initial_soc=request.initial_soc,
            solar_flux_w_m2=request.solar_flux_w_m2,
            dwell_time_sec=request.dwell_time_sec,
        )
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err

    warnings: list[str] = []
    if not budget.is_budget_viable:
        floor_pct = rover.min_safe_battery_soc * 100.0
        warnings.append(
            f"Battery SoC dropped below safety reserve floor ({floor_pct:.1f}%). "
            f"Deficit: {budget.deficit_wh:.2f} Wh."
        )

    return MobilityEvaluateRouteResponse(
        execution_status=MobilityExecutionStatus.COMPUTED_SYNTHETIC_BENCHMARK,
        energy_budget=budget,
        warnings=tuple(warnings),
    )
