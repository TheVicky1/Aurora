# Terrain horizon model

```mermaid
flowchart TD
 O[Observer and height] --> E[MOON_ME Cartesian / local ENU]
 D[DEM pixels + source CRS] --> E
 E --> R[Sample rays by azimuth and distance]
 R --> K[Account for lunar curvature]
 K --> H[Maximum apparent elevation H(azimuth)]
 S[Sun disk] --> V[Compare disk against skyline]
 X[Earth disk] --> V
 H --> V
 V --> Z[Visible fraction and event windows]
```

Sampling distance, azimuth step, nodata behavior, observer datum, and interpolation must be stored with each result.

## D1-05 engine boundary

The D1-05 engine is a deterministic geometric component, not a raster-ingestion or visibility system. It consumes a terrain-ray provider constructed from D1-04-validated terrain. The provider supplies samples, native source identity/resolution, nodata or missing-support information, and coverage state for a requested observer, azimuth, range, and sampling interval. The engine never discovers files, validates manifests, opens rasters, merges DEMs, or infers missing samples.

The first implementation operates on `MOON_ME` planetocentric/positive-east sample coordinates and heights above the lunar reference sphere. Real Site01 projected-raster to body-fixed/ENU conversion remains blocked until the D1-04 acceptance gate has a pinned DE421-compatible kernel set and verified pixel-transform behaviour. Synthetic providers are therefore the only exercised terrain source in D1-05.

## Geometry and units

- Reference sphere radius: **1,737,400 m**.
- Public angles: degrees; internal geometry: radians.
- Distances and elevations: metres.
- Azimuth: north-clockwise (`0°` north, `90°` east, `180°` south, `270°` west).

For observer radial distance `r_o = R + z_o`, terrain radial distance `r_t = R + z_t`, and body-centre angular separation `delta`, the apparent elevation is `atan2(r_t cos(delta) - r_o, r_t sin(delta))`.

`delta` is derived from the two planetocentric coordinates on the reference sphere; projected Euclidean distance is not substituted. A terrain sample at the exact observer location is not a horizon obstruction and is ignored.

## Coverage, source, and uncertainty behaviour

The terrain-ray contract supplies each sample's explicit along-ray distance and one or more continuous support intervals. The engine derives each sample's spherical distance and initial bearing independently, then checks them against the supplied distance and requested north-clockwise azimuth. The numerical tolerances are **1 mm** for distance and **1e-5 degrees** for bearing. Bearing tolerance has range-dependent cross-track distance: at 20 km, `1e-5°` is about 3.5 mm (`range × angle in radians`); it accommodates floating-point spherical reconstruction while remaining materially smaller than the intended terrain sampling scale.

A provider declaration of `COMPLETE` is necessary but not sufficient. The engine verifies an endpoint-inclusive sample grid at `sampling_interval_m` over `(0, maximum_distance_m]`, continuous support intervals from 0 through the requested endpoint, no unsupported or invalid samples, no missing intervals, and an `evaluated_distance_m` value equal to the verified continuous extent. Adjacent intervals may change source only when they meet without a gap. A gap, absent endpoint, missing grid position, inconsistent declared distance, invalid sample, or wrong-bearing/distance evidence cannot yield `COMPLETE`.

`COMPLETE` therefore means that the requested **discrete sampled support** is verified; it does not claim discovery of every physical terrain feature between sample locations. Known valid samples with incomplete evidence produce `PARTIAL` and a provisional horizon. Unknown provider support or no valid samples produces `UNKNOWN` with no fabricated zero-degree result. Structurally invalid support, including an all-invalid directional response, produces `INVALID`.

The controlling sample is the valid sample with the greatest apparent elevation; exact numerical ties retain the nearer sample because samples are sorted by spherical distance. If both angle and distance are equal, the lexically earlier source identifier wins, then provider order. Result provenance includes the provider's source identifier and native resolution. When a provider supplies independent terrain-height uncertainty, D1-05 exposes a first-order apparent-angle uncertainty while holding geometry and observer height fixed. It does not combine sampling, interpolation, datum, support, or observer uncertainty into a confidence score.

`native_resolution_m` is optional provenance: when supplied it must be finite and strictly positive. `HorizonDirectionResult.to_dict()` and `HorizonProfileResult.to_dict()` are the explicit serialization boundary. They recursively convert the current dataclass, enum, Pydantic coordinate, dictionary, list, and tuple values to deterministic strict JSON data. Every nested float is required to be finite; unsupported values or non-finite values raise a horizon serialization error rather than being emitted, converted to zero, or silently dropped. Coverage/provenance and unit-bearing field names are retained, and unavailable uncertainty remains `null`, never zero.

## Limitations

Discrete directional or range sampling can miss unresolved terrain features. Multi-resolution support is provider-dependent; D1-05 neither resamples nor certifies seams. Synthetic tests verify mathematical and coverage behaviour only: no LOLA data, real-lunar horizon accuracy, solar visibility, Earth visibility, communications, landing suitability, or mission probability is established.
