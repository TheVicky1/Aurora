"""Minimal HTTP boundary; unavailable science is explicit rather than mocked."""

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from simulator.api.g6 import (
    G6CandidateAssessmentRequest,
    G6CandidateAssessmentResponse,
    G6CapabilitiesResponse,
    evaluate_synthetic_g6,
    g6_capabilities,
)
from simulator.api.mobility import router as mobility_router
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
from simulator.mission_design.time import MissionTimeUnavailable
from simulator.mission_simulation import (
    MissionScenario,
    MissionSimulationReport,
    MissionSimulationService,
    ScenarioComparisonResult,
    ScenarioValidationError,
    ScenarioValidator,
    SensitivityAnalysisResult,
)

app = FastAPI(title="Aurora Simulator", version="0.1.0")


@app.exception_handler(MissionTimeUnavailable)
def mission_time_unavailable_handler(request: Any, exc: MissionTimeUnavailable) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "capability_unavailable",
                "message": str(exc),
                "capability": "verified_utc_et_conversion",
            }
        },
    )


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
# G6: Candidate Landing-Site Assessment (synthetic verification only)
# ---------------------------------------------------------------------------
@app.get("/api/v1/assessments/g6/capabilities")
def g6_assessment_capabilities() -> G6CapabilitiesResponse:
    """Expose the exact evidence and input boundary of the initial G6 HTTP API."""
    return g6_capabilities()


@app.post(
    "/api/v1/assessments/g6/candidates/evaluate",
    response_model=G6CandidateAssessmentResponse,
)
def evaluate_g6_candidate_endpoint(
    request: G6CandidateAssessmentRequest,
) -> G6CandidateAssessmentResponse:
    """Evaluate server-owned synthetic evidence under supported mission thresholds."""
    return evaluate_synthetic_g6(request)


# ---------------------------------------------------------------------------
# M4: Mission Design & Approach Analysis Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/v1/missions/capabilities")
def mission_capabilities() -> dict[str, Any]:
    """Inspect readiness of M4 mission design and approach analysis services."""
    from simulator.geometry.spice.manager import are_canonical_kernels_staged

    spice_staged = are_canonical_kernels_staged()

    return {
        "status": "ONLINE",
        "service": "AURORA_MISSION_DESIGN_ANALYSIS",
        "version": "AURORA-M4-ENGINE-V1.0.0",
        "engines_installed": {
            "mission_geometry": True,
            "approach_corridor": True,
            "target_visibility": True,
            "communication_visibility": True,
            "operational_windows": True,
        },
        "capabilities": {
            "mission_geometry": True,
            "approach_corridor": True,
            "target_visibility": True,
            "communication_visibility": True,
            "operational_windows": True,
            "spice_ephemeris_available": spice_staged,
        },
        "live_data_readiness": {
            "spice_de421_staged": spice_staged,
            "lola_20m_dem_staged": False,
        },
        "operational_capability_status": {
            "mission_geometry": "ACTIVE_SPICE" if spice_staged else "ACTIVE_LOCAL_KINEMATICS",
            "approach_corridor": "FAIL_CLOSED_WHEN_DEM_UNSTAGED",
            "target_visibility": "ACTIVE_RAY_SPHERE_OCCULTATION",
            "communication_visibility": (
                "ACTIVE_SPICE_DE421" if spice_staged else "APPROXIMATE_ANALYTICAL_MODEL"
            ),
            "operational_windows": "ACTIVE_MULTI_CONSTRAINT_INTERSECTION",
        },
        "ephemeris_model_default": (
            "SPICE_DE421" if spice_staged else "APPROXIMATE_ANALYTICAL_MODEL"
        ),
        "notes": (
            "Code engines are fully installed. Live scientific readiness is governed by "
            "SPICE DE421 kernel and LOLA 20m raster DEM staging status."
        ),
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


# ---------------------------------------------------------------------------
# M5: Mission Simulation & Scenario Evaluation Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/v1/simulation/scenarios/capabilities")
def simulation_capabilities() -> dict[str, Any]:
    return {
        "status": "ONLINE",
        "service": "AURORA_MISSION_SIMULATION_SCENARIO_EVALUATION",
        "version": "AURORA-M5-ENGINE-V1.0.0",
        "capabilities": {
            "scenario_validation": True,
            "timeline_simulation": True,
            "resource_budgeting": True,
            "constraint_evaluation": True,
            "multi_scenario_comparison": True,
            "sensitivity_analysis": True,
        },
        "supported_categories": [
            "BASELINE",
            "ALTERNATIVE_LANDING_SITE",
            "ALTERNATIVE_ROVER",
            "EXTENDED_DURATION",
            "CONSTRAINED_MISSION",
        ],
        "notes": "Gate M5 mission simulation and scenario evaluation service ready.",
    }


@app.post("/api/v1/simulation/scenarios/validate")
def validate_scenario_endpoint(scenario: MissionScenario) -> dict[str, Any]:
    errors = ScenarioValidator.validate(scenario)
    return {
        "scenario_id": scenario.scenario_id,
        "is_valid": len(errors) == 0,
        "errors": errors,
    }


@app.post("/api/v1/simulation/scenarios/simulate", response_model=MissionSimulationReport)
def simulate_scenario_endpoint(scenario: MissionScenario) -> MissionSimulationReport:
    service = MissionSimulationService()
    try:
        return service.simulate_scenario(scenario)
    except ScenarioValidationError as err:
        raise HTTPException(status_code=422, detail=err.errors) from err
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


class CompareScenariosRequest(BaseModel):
    baseline: MissionScenario
    alternatives: list[MissionScenario]


@app.post("/api/v1/simulation/scenarios/compare", response_model=ScenarioComparisonResult)
def compare_scenarios_endpoint(payload: CompareScenariosRequest) -> ScenarioComparisonResult:
    service = MissionSimulationService()
    try:
        return service.compare_scenarios(payload.baseline, payload.alternatives)
    except ScenarioValidationError as err:
        raise HTTPException(status_code=422, detail=err.errors) from err
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


@app.post("/api/v1/simulation/scenarios/sensitivity", response_model=SensitivityAnalysisResult)
def scenario_sensitivity_endpoint(scenario: MissionScenario) -> SensitivityAnalysisResult:
    service = MissionSimulationService()
    try:
        return service.run_sensitivity_analysis(scenario)
    except ScenarioValidationError as err:
        raise HTTPException(status_code=422, detail=err.errors) from err
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


# ---------------------------------------------------------------------------
# G7: Surface Mobility & Traverse Planning Endpoints
# ---------------------------------------------------------------------------
app.include_router(mobility_router)
