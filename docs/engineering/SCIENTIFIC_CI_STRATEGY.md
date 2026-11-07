# Scientific CI strategy

Scientific checks are not substitutes for physical validation. Every future check must identify an independent reference, fixture provenance, units/frame/time convention, metric, tolerance rationale, expected limitations, and merge-blocking status.

| Domain | Future reference/check | Status |
|---|---|---|
| Coordinates | analytic ENU and pole/azimuth-wrap fixtures; verified DEM transform | planned |
| Ephemeris | independently configured Horizons/SPICE cases | planned; kernels needed |
| Terrain horizon | synthetic sphere/ridge cases then approved DEM cross-check | planned |
| Illumination | disk-intersection analytics and published/reference timing cases | planned |
| Earth visibility | independent geometry/window cases; no RF inference | planned |
| Uncertainty | clone/ensemble reproducibility and declared sampling tests | planned; clone strategy required |
| Mission scoring | hard-constraint/explanation fixtures, never success probability | planned |

Unit tests may run on synthetic fixtures. Reference validation must never silently download a large NASA dataset, and no threshold is declared until an experiment is executed and recorded.
