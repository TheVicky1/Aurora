# Limitations and assumptions

- No DEM or SPICE kernels have been downloaded or validated; the simulator cannot calculate positions, horizons, illumination, terrain, communication, or suitability.
- NASA catalogue entry LEW-20529-1 describes terrain-mask analysis but is U.S.-release-only; this project will not reuse its source unless a separate permission review allows it.
- Geometric Earth visibility is not RF link availability. A link budget requires antenna, RF, pointing, ground-network, and propagation inputs.
- DEMs cannot establish boulder hazard below their effective resolution; terrain coverage and datum compatibility are mandatory.
- Surface illumination alone is not a thermal model. Use a dedicated thermal model or observed/reference products with their constraints.
- Recommendations must be generated from available geographic data and constraints, never fixed “best sites.”
