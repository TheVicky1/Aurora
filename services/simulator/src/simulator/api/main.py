"""Minimal HTTP boundary; unavailable science is explicit rather than mocked."""

from fastapi import FastAPI, HTTPException

from simulator.contracts import SimulationRequest, SimulationResult

app = FastAPI(title="Alice In Orbitland Simulator", version="0.1.0")


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "simulator", "version": "0.1.0"}


@app.get("/api/v1/capabilities")
def capabilities() -> dict[str, object]:
    return {
        "coordinate_validation": True,
        "utc_validation": True,
        "spice_ephemeris": False,
        "terrain_horizon": False,
        "reason": "No verified SPICE kernel manifest or terrain dataset is configured.",
    }


@app.post("/api/v1/simulations", response_model=SimulationResult, status_code=503)
def create_simulation(request: SimulationRequest) -> SimulationResult:
    """Validate a request and fail closed until its scientific dependencies are loaded."""
    raise HTTPException(
        status_code=503,
        detail={
            "code": "capability_unavailable",
            "message": "Simulation requires a verified SPICE kernel manifest and terrain dataset.",
            "request_coordinate": request.coordinate.model_dump(),
        },
    )
