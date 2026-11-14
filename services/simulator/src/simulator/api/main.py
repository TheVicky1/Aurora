"""Minimal HTTP boundary; unavailable science is explicit rather than mocked."""

from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from simulator.api.egress import (
    EgressMissingProvenanceError,
    EgressPolicyMiddleware,
    EgressViolationError,
)
from simulator.api.g6 import (
    G6CandidateAssessmentRequest,
    G6CandidateAssessmentResponse,
    G6CapabilitiesResponse,
    evaluate_synthetic_g6,
    g6_capabilities,
)
from simulator.api.mobility import router as mobility_router
from simulator.api.sanitizer import install_sanitizing_logger
from simulator.api.trade_study import trade_study_router
from simulator.contracts import (
    CapabilityResponse,
    CapabilityUnavailableDetail,
    CapabilityUnavailableResponse,
    HealthResponse,
    SimulationRequest,
    SimulationResult,
)
from simulator.geodesy import forward_polar_stereographic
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
from simulator.mission_simulation.export import MissionDossierExporter

install_sanitizing_logger()

app = FastAPI(title="Aurora Simulator", version="0.1.0")
app.add_middleware(EgressPolicyMiddleware)


@app.exception_handler(EgressViolationError)
def egress_violation_handler(request: Any, exc: EgressViolationError) -> JSONResponse:
    return JSONResponse(
        status_code=403,
        content=exc.detail,
        headers={
            "Cache-Control": "no-store, private",
            "X-Content-Type-Options": "nosniff",
            "X-Aurora-Egress-Policy": "M6-REJECTED",
            "X-Aurora-Provenance-Verified": "false",
        },
    )


@app.exception_handler(EgressMissingProvenanceError)
def egress_missing_provenance_handler(
    request: Any, exc: EgressMissingProvenanceError
) -> JSONResponse:
    return JSONResponse(
        status_code=403,
        content=exc.detail,
        headers={
            "Cache-Control": "no-store, private",
            "X-Content-Type-Options": "nosniff",
            "X-Aurora-Egress-Policy": "M6-REJECTED",
            "X-Aurora-Provenance-Verified": "false",
        },
    )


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
_SHACKLETON_TIF_PATH = (
    Path(__file__).resolve().parents[4] / "data/raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF"
)


def _load_real_shackleton_dtm_if_applicable(
    target_x_m: float, target_y_m: float
) -> tuple[np.ndarray | None, float, float, float, str]:
    """Check if target point falls within staged real NASA Shackleton DTM bounds."""
    if not _SHACKLETON_TIF_PATH.exists() or _SHACKLETON_TIF_PATH.stat().st_size == 0:
        return None, 20.0, 0.0, 0.0, "DEM_LOLA_SOUTH_POLE_20M"
    try:
        import rasterio

        with rasterio.open(_SHACKLETON_TIF_PATH) as ds:
            b = ds.bounds
            if b.left <= target_x_m <= b.right and b.bottom <= target_y_m <= b.top:
                raw_data = np.array(ds.read(1), dtype=np.float64)
                grid = np.ascontiguousarray(np.flipud(raw_data))
                return (
                    grid,
                    float(ds.res[0]),
                    float(b.left),
                    float(b.bottom),
                    "NAC_DTM_SHACKRDGE02",
                )
    except Exception:
        pass
    return None, 20.0, 0.0, 0.0, "DEM_LOLA_SOUTH_POLE_20M"


@app.get("/api/v1/missions/capabilities")
def mission_capabilities() -> dict[str, Any]:
    """Inspect readiness of M4 mission design and approach analysis services."""
    from simulator.geometry.spice.manager import are_canonical_kernels_staged

    spice_staged = are_canonical_kernels_staged()
    shackleton_staged = _SHACKLETON_TIF_PATH.exists() and _SHACKLETON_TIF_PATH.stat().st_size > 0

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
            "shackleton_dtm_staged": shackleton_staged,
            "lola_20m_dem_staged": False,
        },
        "operational_capability_status": {
            "mission_geometry": "ACTIVE_SPICE" if spice_staged else "ACTIVE_LOCAL_KINEMATICS",
            "approach_corridor": (
                "ACTIVE_REAL_DATA_DTM" if shackleton_staged else "FAIL_CLOSED_WHEN_DEM_UNSTAGED"
            ),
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
            "SPICE DE421 kernel and staged NASA Shackleton Ridge 3.5m DTM."
        ),
    }


@app.post("/api/v1/missions/analyze", response_model=MissionDesignAnalysisResult)
def analyze_mission_endpoint(config: MissionConfiguration) -> MissionDesignAnalysisResult:
    """Execute complete end-to-end M4 Mission Design & Approach Analysis."""
    service = MissionDesignService()
    try:
        grid, res_m, orig_x, orig_y, dataset_id = _load_real_shackleton_dtm_if_applicable(
            config.target_polar_stereo_x_m, config.target_polar_stereo_y_m
        )
        return service.analyze_mission(
            config,
            elevation_grid=grid,
            grid_resolution_m=res_m,
            grid_origin_x_m=orig_x,
            grid_origin_y_m=orig_y,
            terrain_dataset_id=dataset_id,
        )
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
        grid, res_m, orig_x, orig_y, _ = _load_real_shackleton_dtm_if_applicable(
            config.target_polar_stereo_x_m, config.target_polar_stereo_y_m
        )
        return service.corridor_engine.analyze_mission_corridor(
            config,
            elevation_grid=grid,
            grid_resolution_m=res_m,
            grid_origin_x_m=orig_x,
            grid_origin_y_m=orig_y,
        )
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
        landing_coords = scenario.landing_site.coordinates
        lx, ly = forward_polar_stereographic(
            landing_coords.latitude_deg, landing_coords.longitude_deg
        )
        if _SHACKLETON_TIF_PATH.exists() and _SHACKLETON_TIF_PATH.stat().st_size > 0:
            import rasterio

            with rasterio.open(_SHACKLETON_TIF_PATH) as ds:
                b = ds.bounds
                if b.left <= lx <= b.right and b.bottom <= ly <= b.top:
                    pts_x = [lx] + [
                        forward_polar_stereographic(
                            o.target_location.latitude_deg, o.target_location.longitude_deg
                        )[0]
                        for o in scenario.science_objectives
                    ]
                    pts_y = [ly] + [
                        forward_polar_stereographic(
                            o.target_location.latitude_deg, o.target_location.longitude_deg
                        )[1]
                        for o in scenario.science_objectives
                    ]
                    min_x, max_x = min(pts_x), max(pts_x)
                    min_y, max_y = min(pts_y), max(pts_y)
                    res_m = float(ds.res[0])
                    c_min = max(0, int(round((min_x - b.left) / res_m)) - 20)
                    c_max = min(ds.width - 1, int(round((max_x - b.left) / res_m)) + 20)
                    r_min = max(0, int(round((b.top - max_y) / res_m)) - 20)
                    r_max = min(ds.height - 1, int(round((b.top - min_y) / res_m)) + 20)
                    win_w = max(10, c_max - c_min + 1)
                    win_h = max(10, r_max - r_min + 1)
                    window = rasterio.windows.Window(c_min, r_min, win_w, win_h)
                    patch = np.array(ds.read(1, window=window), dtype=np.float64)
                    transform = rasterio.windows.transform(window, ds.transform)
                    return service.simulate_scenario(
                        scenario,
                        elevation_grid=patch,
                        resolution_m=res_m,
                        origin_x_m=float(transform.c),
                        origin_y_m=float(transform.f),
                        terrain_dataset_id="NAC_DTM_SHACKRDGE02",
                    )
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
# M6: Mission Dossier & Flight Packet Export Endpoints
# ---------------------------------------------------------------------------
class MissionExportRequest(BaseModel):
    scenario: MissionScenario
    report: MissionSimulationReport


@app.post("/api/v1/simulation/scenarios/export/json")
def export_scenario_json_endpoint(payload: MissionExportRequest) -> JSONResponse:
    """Generate verified machine-readable flight packet JSON with SHA-256 digest."""
    packet = MissionDossierExporter.export_flight_packet_json(payload.scenario, payload.report)
    scenario_id = payload.scenario.scenario_id
    filename = f"aurora_flight_package_{scenario_id}.json"
    return JSONResponse(
        content=packet,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, private",
            "X-Content-Type-Options": "nosniff",
            "X-Aurora-Provenance-Verified": "true",
        },
    )


@app.post("/api/v1/simulation/scenarios/export/markdown")
def export_scenario_markdown_endpoint(payload: MissionExportRequest) -> Response:
    """Generate verified human-readable Markdown flight dossier."""
    dossier = MissionDossierExporter.export_flight_dossier_markdown(
        payload.scenario, payload.report
    )
    scenario_id = payload.scenario.scenario_id
    filename = f"aurora_mission_dossier_{scenario_id}.md"
    return Response(
        content=dossier,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, private",
            "X-Content-Type-Options": "nosniff",
            "X-Aurora-Provenance-Verified": "true",
        },
    )


# ---------------------------------------------------------------------------
# G7: Surface Mobility & Traverse Planning Endpoints
# ---------------------------------------------------------------------------
app.include_router(mobility_router)

# ---------------------------------------------------------------------------
# Gate M7: Multi-Candidate Pareto Trade Study Endpoints
# ---------------------------------------------------------------------------
app.include_router(trade_study_router)
