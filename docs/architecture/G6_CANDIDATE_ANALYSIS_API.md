# G6 Candidate-Analysis HTTP API

## Initial execution scope

`POST /api/v1/assessments/g6/candidates/evaluate` is the first HTTP adapter
for Aurora's existing G6 hard-constraint and scoring engine. It uses only
server-owned synthetic fixtures in this initial release.

The API accepts a stable `candidate_id` and the six currently supported
thresholds: maximum slope, maximum roughness, minimum illumination fraction,
maximum continuous darkness, minimum terrain coverage, and minimum
illumination coverage. The server selects candidate coordinates, footprint,
terrain statistics, illumination statistics, evidence timestamp, and
provenance. Clients cannot submit rasters, temporal samples, provenance, or
coordinates.

This prevents a request from claiming that arbitrary client data is scientific
evidence and prevents a candidate identifier from being evaluated using another
candidate's evidence.

## Explicitly unsupported inputs

The initial contract rejects unknown fields. It does not accept or claim to
apply Earth-visibility thresholds, observer height, footprint-radius changes,
analysis windows, or real-data product selection. Those require separately
validated G3/G5 inputs and an approved scientific contract.

The capabilities endpoint documents these boundaries:

`GET /api/v1/assessments/g6/capabilities`

## Response interpretation

Every successful response includes:

- `execution_status=COMPUTED_SYNTHETIC_VERIFICATION`
- `scientific_validity=SYNTHETIC_VERIFICATION_ONLY`
- `data_source_mode=SERVER_OWNED_SYNTHETIC_FIXTURE`

These labels are mandatory. A successful response is not a NASA observation,
real lunar site qualification, terrain-safety certification, communication-link
assessment, or mission approval.

Mandatory constraint failure produces `UNSUITABLE` with a null suitability
score. Missing terrain or temporal evidence produces `INSUFFICIENT_DATA` with
a null suitability score. Unknown evidence is never converted to a pass or
numerical score.

## Promotion gate for real data

No real-data path may be enabled until a governed source product has a verified
identifier/version, checksum, access and redistribution decision, coordinate
reference system and vertical datum validation, NoData behavior, resolution,
coverage, uncertainty, and reproducible registration in Aurora's terrain data
workflow. G4/G5 reference evidence and coverage semantics must also be
validated before time-dependent or Earth-visibility inputs are accepted.
