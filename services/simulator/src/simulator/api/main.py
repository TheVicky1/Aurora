"""Minimal HTTP boundary; unavailable science is explicit rather than mocked."""

from fastapi import FastAPI, HTTPException

from simulator.contracts import (
    CapabilityResponse,
    CapabilityUnavailableDetail,
    CapabilityUnavailableResponse,
    HealthResponse,
    SimulationRequest,
    SimulationResult,
)

app = FastAPI(title="Alice In Orbitland Simulator", version="0.1.0")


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
