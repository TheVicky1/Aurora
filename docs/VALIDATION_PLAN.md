# Validation plan

| Layer | Test | Metric / acceptance | Status |
|---|---|---|---|
| Contract | coordinate bounds and offset-aware time | invalid values rejected | Implemented, not run on this host (Python absent). |
| API | health and unavailable capabilities | HTTP 200 / explicit false | Implemented, not run on this host. |
| Mathematical | ENU axes, azimuth wrap, poles, disk intersection | angular/area error against analytic cases | Planned. |
| Ephemeris | Sun/Earth directions at selected epochs | angular difference vs independently configured Horizons/SPICE | Planned; kernels/reference cases required. |
| Terrain | slope/horizon on synthetic surfaces | exact or tolerance documented per case | Planned. |
| Scientific | illumination and event boundaries | percentage-point and timing errors vs published/reference product | Planned; product and scenario required. |
| Robustness | timestep/DEM/position sensitivity | published convergence and sensitivity tables | Planned. |

Run commands after Python 3.12 is installed: `uv sync --project services/simulator --extra dev`; then from `services/simulator`, `uv run ruff check src tests` and `uv run pytest`. Record exact command, environment, source versions, cases, metric, and actual result in the decision log before stating validation claims.
