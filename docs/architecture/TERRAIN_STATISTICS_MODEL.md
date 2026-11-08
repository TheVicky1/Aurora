# D2-04 terrain statistics and uncertainty model

## Scope

`simulator.terrain_statistics` is a synthetic, provider-driven D2-04 contract for descriptive terrain-elevation statistics. It does not open rasters, ingest data, merge DEMs, calculate a terrain horizon, perform SPICE work, estimate a landing probability, or rank a site.

The boundary has one request per non-interchangeable scope:

- `FOOTPRINT`
- `LANDING_ELLIPSE`
- `CONTEXT`

An assessment requires exactly one request for each scope and returns results in that fixed order. It intentionally does not create a combined value across scopes.

The scope label preserves the caller's declared footprint, ellipse, or context identity; this package does not receive or validate a geometric boundary, sample membership, area weights, or raster traversal. Those concerns remain at a future reviewed adapter boundary.

## Evidence, source, and scale

Every request contains one `TerrainSourceProvenance` value with a source identifier, dataset version, validation reference, vertical reference, interpolation rule, optional native resolution in metres, a synthetic-only declaration, and optional provenance metadata. A request accepts one source only. Consequently, it cannot silently merge observations from different datasets, resolutions, vertical references, or interpolation rules.

Different scopes may use different sources/scales, but their results remain separate. A future cross-source or cross-scale merge requires an explicit compatibility rule, source/vertical-reference evidence, and dedicated review.

Each `TerrainStatisticSample` is either:

- valid, with one finite non-negative elevation in metres above the established lunar reference sphere and optional finite non-negative vertical-uncertainty metadata; or
- invalid, with no numerical measurement and a non-empty reason.

Zero is a valid elevation or uncertainty value. It is never used to represent nodata, missing support, or unknown uncertainty.

## Coverage behavior

The input coverage is the D1-03/D1-04 `CoverageState`; D2-04 does not redefine it.

| Evidence condition | Result coverage | Statistics |
|---|---|---|
| Declared `COMPLETE`, at least one valid sample, no invalid sample | `COMPLETE` | Minimum, maximum, arithmetic mean, and range for the discrete supplied evidence. |
| Declared `PARTIAL`, or an invalid sample accompanies valid evidence | `PARTIAL` | Same summary, marked provisional. |
| Declared `UNKNOWN`, or no valid sample is available | `UNKNOWN` | No numeric statistic. |
| Declared `INVALID` | `INVALID` | No numeric statistic. |

`COMPLETE` means complete declared synthetic support for this discrete evidence set only. It is not proof of continuous terrain coverage or detection of sub-resolution features.

## Deterministic aggregation

Valid samples are sorted by unique `sample_id` before aggregation. The arithmetic mean uses `math.fsum`, so result ordering is deterministic. The mean is unweighted over the supplied discrete samples; it is not an area-weighted footprint/ellipse/context estimate. Minimum, maximum, mean, and range are descriptive elevation statistics in metres; no safety or probability interpretation is attached.

## Uncertainty behavior

`maximum_reported_vertical_uncertainty_m` is the maximum of available **per-sample vertical-uncertainty metadata** among valid samples. It has three metadata states:

- `AVAILABLE`: every valid sample supplied the metadata;
- `PARTIAL`: only some valid samples supplied it;
- `UNAVAILABLE`: no valid sample supplied it, or the coverage result is `UNKNOWN`/`INVALID`.

This value is not uncertainty of the mean, a confidence interval, or a spatially propagated error model. D2-04 does not assume independent pixel errors, a spatial covariance model, datum uncertainty, interpolation uncertainty, observer uncertainty, or source compatibility. Those terms remain unavailable until separately supported and reviewed.

## Validation and serialization

All numerical contract fields that represent physical values are validated as finite, with native resolution strictly positive and elevations/vertical uncertainty non-negative. Source identity fields and invalid-sample reasons must be non-empty. Duplicate sample identifiers and non-synthetic sources are rejected.

`to_dict()` recursively validates all nested result and provenance content. Non-finite values, unsupported objects, or non-string dictionary keys raise `TerrainStatisticsSerializationError`; unavailable values remain `None` and serialize as JSON `null`. A valid result must succeed with `json.dumps(result.to_dict(), allow_nan=False)`.

## Limitations

This implementation does not establish real LOLA accuracy, raster-conversion accuracy, continuous feature detection, spatial error correlation, terrain safety, mission suitability, or an operational recommendation. See the [limitations register](../LIMITATIONS_AND_ASSUMPTIONS.md) for the governing blockers.
