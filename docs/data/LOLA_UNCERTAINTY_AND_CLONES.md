# LOLA Site01 uncertainty and clone review

## Verified facts

The [NASA-hosted Barker et al. manuscript](https://ntrs.nasa.gov/api/citations/20205009660/downloads/Mike%20Barker_%20Paper_%20Improved%20Lola.pdf) states that gaps between LOLA tracks/spots require interpolation. Its Site01 process generates a terrain realization by simulating fractal short-scale topography, sampling it at perturbed LOLA points, gridding/interpolating it by the source method, calculating its error relative to the simulated truth, then adding that error to the LDEM. It supplies 100 clones as an ensemble with approximately the data's error properties.

The cited paper says its total-Z uncertainty maps include interpolation, orbital, range, and sampling error; interpolation dominates the many empty/interpolated pixels. LDEC is the number of LOLA returns per pixel, and effective resolution is treated as an inverse-square-root point-density proxy. LDEC alone does **not** label a pixel as a direct observation, does not recover sub-pixel terrain, and does not form a calibrated confidence probability.

The ensemble preserves spatial structure through its terrain/error-generation process; it must not be treated as 100 independent per-pixel errors. The publication does not establish that an arbitrary small clone sample provides a statistically representative interval for every downstream metric.

## Required handling

- Retain elevation, LDEC, total-Z RMS, slope, and slope-RMS as separate aligned layers.
- Identify only `NaN` as known absent raster coverage; report return density and uncertainty continuously rather than applying invented “good/bad” thresholds.
- Preserve source error fields and record an uncertainty budget separately from numerical ray/azimuth/timestep convergence error.
- Do not infer boulders, local obstacles, or exact direct-observation provenance from the gridded layers.
- When a future horizon ray crosses nodata or raster edge, emit unknown coverage instead of clear visibility.

## Staged clone strategy

| Stage | Action | Permitted conclusion |
|---|---|---|
| A | Primary LDEM plus aligned RMS/LDEC diagnostics; deterministic calculations | nominal result and input-data limitations only |
| B | Acquire a documented, non-randomly justified exploratory set after measuring clone sizes and checking identifiers; compare against nominal with fixed scenarios | sensitivity exploration, never a calibrated interval |
| C | Use all available accepted clones or a formally justified sampling design after compute/storage assessment | ensemble quantiles for the modelled source-error ensemble, with assumptions and sample count |

For B/C, report nominal skyline/window metric, all selected clone values, method, clone IDs, and quantiles only when the sample design supports them. Call these **source-model ensemble variation**, not mission-success confidence. The current manifest intentionally excludes clones.
