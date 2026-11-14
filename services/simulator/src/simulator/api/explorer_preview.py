"""Bounded Explorer previews using server-owned synthetic evidence."""

import math
from functools import lru_cache

from fastapi import APIRouter, HTTPException

from simulator.api.g6 import _SYNTHETIC_EVIDENCE
from simulator.api.mobility import (
    MobilityPlanRequest,
    _create_synthetic_terrain,
    plan_mobility_mission,
)
from simulator.mobility.contracts.models import RouteWaypoint

router = APIRouter(prefix="/api/v1/explorer/previews", tags=["Explorer previews"])

# These waypoints are local to the synthetic grid and deliberately have no lunar coordinates.
_SITE_WAYPOINTS = {
    "CANDIDATE_SHACKLETON_PEAK_A": ((30, 8), (30, 51)),
    "CANDIDATE_MALAPERT_PLATEAU_C": ((28, 8), (32, 51)),
    "CANDIDATE_HAWORTH_DEEP_PSR_D": ((30, 8), (30, 51)),
    "CANDIDATE_AMUNDSEN_TERRACE_E": ((32, 8), (28, 51)),
}


@router.get("/{candidate_id}")
@lru_cache(maxsize=8)
def explorer_preview(candidate_id: str) -> dict:
    evidence = _SYNTHETIC_EVIDENCE.get(candidate_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail={"code": "fixture_not_found"})

    illumination = evidence.illumination_statistics
    terrain = None
    traverse = None
    if points := _SITE_WAYPOINTS.get(candidate_id):
        grid, _ = _create_synthetic_terrain(candidate_id)
        terrain = grid[::3, ::3].round(2).tolist()
        response = plan_mobility_mission(
            MobilityPlanRequest(
                mission_id="EXPLORER-SYNTHETIC-TRAVERSE",
                rover_profile_id="STANDARD_POLAR_ROVER",
                # This public preview owns the site association; the private API
                # has legacy candidate identifiers and receives only synthetic inputs.
                candidate_id=candidate_id
                if candidate_id == "CANDIDATE_HAWORTH_DEEP_PSR_D"
                else None,
                waypoints=tuple(
                    RouteWaypoint(waypoint_id=str(i), label=label, row=row, col=col)
                    for i, (label, (row, col)) in enumerate(
                        zip(("Start", "Goal"), points, strict=True)
                    )
                ),
                max_search_seconds=1.0,
            )
        )
        route = response.plan.primary_route
        traverse = {
            "path": route.path_coords,
            "waypoints": points,
            "status": route.feasibility_status,
            "distance_m": route.total_distance_m,
            "duration_s": route.total_duration_sec,
            "energy_wh": route.total_energy_consumed_wh,
        }

    if candidate_id in {"SYNTHETIC-G6-ALPHA", "SYNTHETIC-G6-STEEP"}:
        # G6 stores summary statistics rather than a raster. Make a separate
        # illustration of the reported maximum slope, not assessment input.
        assert evidence.terrain_statistics is not None
        slope = math.tan(math.radians(evidence.terrain_statistics.max_slope_deg))
        terrain = [[round((col - 9.5) * 60 * slope, 2) for col in range(20)] for _ in range(20)]

    return {
        "candidate_id": candidate_id,
        "source": "SYNTHETIC_EXPLORER_PREVIEW",
        "terrain": terrain,
        "visibility": None
        if illumination is None
        else {
            "epoch_utc": evidence.evidence_timestamp_utc,
            "sun_fraction": illumination.mean_illumination_fraction,
            "darkness_seconds": illumination.max_continuous_darkness_seconds,
            "psr_candidate": illumination.psr_candidate_present,
            "spatially_resolved": illumination.is_spatial_footprint_resolved,
        },
        "traverse": traverse,
    }
