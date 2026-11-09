# M1 synthetic horizon service

## Scope

M1 provides an internal, synthetic-only application boundary for a terrain
horizon calculation. `SyntheticHorizonApplicationService.calculate()` accepts
an existing D1-05 `HorizonRequest` and an authoritative manifest identifier,
then returns the unchanged D1-05 `HorizonProfileResult`.

It is deliberately not wired into FastAPI. The public simulation endpoint
remains unavailable. M1 neither loads NASA/LOLA data nor realizes a real lunar
coordinate transformation, activates SPICE, establishes terrain accuracy, or
authorizes data redistribution.

## Authority and fixture eligibility

The service accepts a resolver dependency, not a caller-provided manifest.
The resolver is the application trust boundary. The resolved fixture must be
synthetic, `ELEVATION`, locally available, structurally validated, approved for
M1 use, tagged with `AURORA_SYNTHETIC_LON_LAT_DEG_V1`, and declare a relative
storage reference, dimensions, byte size, and SHA-256.

Only scalar manifest identity is copied into a frozen request binding. Later
registry changes or mutation of nested manifest metadata cannot alter an active
calculation.

## Snapshot and lifecycle

Every calculation creates a unique temporary snapshot beneath the configured
temporary parent. The source must be a regular non-symlink file below the data
root. Observable source identity is recorded before and after streaming copy;
the snapshot is then checked against the pinned size and SHA-256. The provider
reads only that verified snapshot and rechecks it for every ray.

This detects observable replacement or modification, but cannot detect every
transient mutation restored before the final identity check. The guarantee is
that the bytes consumed by the provider match the pinned manifest identity.

Each calculation owns a fresh binding lease, provider, snapshot, and engine.
Cleanup invalidates the provider/lease before deleting its snapshot. Invalidated
providers cannot be reused. Cleanup is idempotent; a failed cleanup never
reactivates a binding. If calculation and cleanup fail together, the internal
service raises a Python `ExceptionGroup` preserving both errors.

Internal logging records safe IDs, checksum, lifecycle outcome, duration, and
aggregate counts. It does not log raster values or absolute filesystem paths.

## Synthetic raster behavior

The fixture convention maps X directly to positive-east longitude degrees and
Y directly to planetocentric latitude degrees. It is not a real `MOON_ME`
transformation. M1 accepts only north-up, non-rotated `AREA_OR_POINT=Area`
rasters. At each existing D1-05 endpoint-inclusive sample distance it computes
the approved spherical ray position, then uses direct affine cell containment.
Left/top edges are included and right/bottom edges are excluded. Unsupported
transforms, pole crossings, and antimeridian crossings fail closed; valid ray
locations outside coverage become missing evidence without clamping or wrapping.

No interpolation is performed. NoData, NaN, and infinity are missing evidence.
M1 does not independently reject a signed elevation: D1-05 remains authoritative
for its existing height semantics.

## Support semantics and limits

The requested range is partitioned at midpoints between exact D1-05 sample
distances. Valid evidence cells merge into support intervals; missing cells
merge into missing intervals, including the first and final half-step regions.
Those intervals describe discrete sample evidence only. They do not prove that
all terrain features between samples have been detected or establish scientific
certainty.

M1 still requires cross-platform CI validation and independent engineering
review before any engineering acceptance. Scientific validation, real lunar
accuracy, and NASA data-policy decisions remain separate gates.
