"""Minimal HTTP boundary; unavailable science is explicit rather than mocked."""

from typing import Any

from fastapi import FastAPI, HTTPException

from simulator.contracts import (
    CapabilityResponse,
    CapabilityUnavailableDetail,
    CapabilityUnavailableResponse,
    HealthResponse,
    SimulationRequest,
    SimulationResult,
)
from simulator.mission_design import (
    ApproachCorridorResult,
    MissionConfiguration,
    MissionDesignAnalysisResult,
    MissionGeometryResult,
    OperationalWindowsResult,
)
from simulator.mission_design.service import MissionDesignService

app = FastAPI(title="Aurora Simulator", version="0.1.0")


@app.get("/api/v1/health")
def health() -> HealthResponse:
    return HealthResponse(version="0.1.0")


@app.get("/api/v1/capabilities")
def capabilities() -> CapabilityResponse:
    return CapabilityResponse(
        coordinate_validation=True,
        utc_validation=True,
        spice_ephemeris=False,
        terrain_horizon=False,
        reason="No verified SPICE kernel manifest or terrain dataset is configured.",
    )


@app.post(
    "/api/v1/simulations",
    response_model=SimulationResult,
    status_code=503,
    responses={503: {"model": CapabilityUnavailableResponse}},
)
def create_simulation(request: SimulationRequest) -> SimulationResult:
    """Validate a request and fail closed until its scientific dependencies are loaded."""
    raise HTTPException(
        status_code=503,
        detail=CapabilityUnavailableDetail(
            code="capability_unavailable",
            message="Simulation requires a verified SPICE kernel manifest and terrain dataset.",
            request_coordinate=request.coordinate,
        ).model_dump(mode="json"),
    )


# ---------------------------------------------------------------------------
# M4: Mission Design & Approach Analysis Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/v1/missions/capabilities")
def mission_capabilities() -> dict[str, Any]:
    """Inspect readiness of M4 mission design and approach analysis services."""
    from simulator.geometry.spice.manager import are_canonical_kernels_staged

    return {
        "status": "ONLINE",
        "service": "AURORA_MISSION_DESIGN_ANALYSIS",
        "version": "AURORA-M4-ENGINE-V1.0.0",
        "capabilities": {
            "mission_geometry": True,
            "approach_corridor": True,
            "target_visibility": True,
            "communication_visibility": True,
            "operational_windows": True,
            "spice_ephemeris_available": are_canonical_kernels_staged(),
        },
    }


@app.post("/api/v1/missions/analyze", response_model=MissionDesignAnalysisResult)
def analyze_mission_endpoint(config: MissionConfiguration) -> MissionDesignAnalysisResult:
    """Execute complete end-to-end M4 Mission Design & Approach Analysis."""
    service = MissionDesignService()
    try:
        return service.analyze_mission(config)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


@app.post("/api/v1/missions/geometry", response_model=MissionGeometryResult)
def mission_geometry_endpoint(config: MissionConfiguration) -> MissionGeometryResult:
    """Evaluate M4.1 relative spacecraft-to-site geometry across analysis timeline."""
    service = MissionDesignService()
    try:
        return service.geom_engine.evaluate_mission_geometry(config)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


@app.post("/api/v1/missions/approach-corridor", response_model=ApproachCorridorResult)
def approach_corridor_endpoint(config: MissionConfiguration) -> ApproachCorridorResult:
    """Evaluate M4.2 approach corridor terrain, slopes, roughness, and coverage."""
    service = MissionDesignService()
    try:
        return service.corridor_engine.analyze_mission_corridor(config)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


@app.post("/api/v1/missions/operational-windows", response_model=OperationalWindowsResult)
def operational_windows_endpoint(config: MissionConfiguration) -> OperationalWindowsResult:
    """Synthesize candidate M4.5 operational windows meeting configured constraints."""
    service = MissionDesignService()
    try:
        corridor = service.corridor_engine.analyze_mission_corridor(config)
        target_vis = service.visibility_engine.evaluate_target_visibility(config)
        comm_results = [
            service.comm_engine.evaluate_endpoint_visibility(config, ep)
            for ep in config.communication_endpoints
        ]
        return service.windows_engine.evaluate_operational_windows(
            config, corridor, target_vis, comm_results
        )
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
