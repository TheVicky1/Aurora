# Mathematical methodology

The current code implements no celestial or terrain formula. This is the approved method specification for implementation and tests.

## Geometry

Transform the observer-centred target vector to ENU: `u = R_ENU<-MOON_ME (r_target - r_observer)`. Azimuth is `atan2(u_E, u_N)` normalized to [0, 360); elevation is `atan2(u_U, sqrt(u_E²+u_N²))`. Record aberration and frame options from the SPICE call.

For each azimuth `α`, terrain horizon is `H(α) = max_i atan2(u_i,U, sqrt(u_i,E² + u_i,N²))` over valid DEM samples after body-fixed-to-ENU transformation. Ray traversal must account for lunar curvature by using Cartesian body geometry, not a planar long-range approximation.

For a disk with apparent angular radius `ρ`, its visible fraction is the area of the disk above the local horizon; evaluate an analytic horizontal-horizon segment model first, then a locally interpolated skyline. Binary visibility is derived only as a separately labelled thresholded output.

## Aggregation and scoring

Power, only with configuration, is `P(t)=A η I(t) max(0, cos θ(t))`; energy is numerical integral of `P(t)`. Mission evaluation is: validate data → hard feasibility constraints → normalize independent preferences → weighted score → flag correlated/double-counted variables → attach evidence and uncertainty. No score is probability.

Time-step convergence, terrain-resolution sensitivity, and independent reference comparison are release gates.
