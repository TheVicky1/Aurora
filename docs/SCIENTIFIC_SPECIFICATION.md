# Scientific specification

## Purpose and status

Aurora is an environmental decision-support prototype for lunar sites (developed by Team Alice in Orbitland), initially south-polar. It must distinguish physical environmental measurements, data quality, mission suitability, and touchdown success probability. Only the first two input-validation capabilities are implemented in this increment; no environmental quantity is currently calculated.

## Baseline conventions

- Site: planetocentric latitude (degrees), positive-east longitude (degrees), height above the dataset vertical datum (m), `MOON_ME` frame.
- Time: offset-aware ISO 8601 input, normalized to UTC before ephemeris calls.
- Internal SI units, except explicitly labelled degrees and kilometres in API fields.
- Observer location is the site plus configurable observer height along the local ellipsoid/surface normal. Terrain datum compatibility is mandatory.

## Required physical pipeline

1. Validate coordinate, time, mission configuration, and data coverage.
2. Obtain Sun/Earth state from a pinned SPICE kernel manifest and transform to site local ENU.
3. Calculate terrain skyline `H(azimuth)` from a DEM in a documented lunar body-fixed frame; include lunar curvature for long rays.
4. Compare apparent celestial disk geometry with the skyline for partial solar/Earth disk visibility.
5. Aggregate time samples into illumination and communication windows. Compute terrain quantities at footprint, ellipse, and surroundings separately.
6. Apply hard mission constraints before normalized preference scoring. Preserve every provenance, warning, and uncertainty term.

No RF link is inferred from geometric Earth visibility. No safe-landing or success probability is inferred from an aggregate score.
