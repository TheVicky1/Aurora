# H10 synthetic demo release

## Scope and ownership

Release scope is the synthetic Explorer workflow. Harshita owns the web
release candidate and walkthrough. Vicky owns scientific evidence, backend
execution and redistribution decisions. Record the reviewed Git SHA, artifact
identifier, host, owner, rollback target and evidence in the release decision
before promotion. The pull request head identifies the review candidate.
Reverify the merged artifact before promoting it.

| Browser surface | Method and outcome |
|---|---|
| /api/v1/health, /api/v1/capabilities | GET, public liveness and gated capabilities |
| /api/v1/assessments/g6/capabilities | GET, validated synthetic capability |
| /api/v1/assessments/g6/candidates/evaluate | POST, validated synthetic result |
| /api/v1/simulations | POST, validated Planner input and typed unavailable |
| /api/explorer/preview/{candidateId} | GET, fixed candidate-bound synthetic elevation, Sun/PSR evidence, and a G7 traverse on server-owned waypoints. No caller-supplied grids or routes. |
| /api/explorer/mobility | GET, benchmark catalog. POST returns 503 without reading the request or calling FastAPI |
| Local Explorer and M4/M5 benchmark adapters | GET, attributed presets. Existing M4/M5 execution gates apply |
| Other /api/v1 families | Unlisted paths return 404. Private FastAPI and its documentation require private network access |

## Build and verify

Use the pinned workspace toolchain and frozen lockfiles. Run web lint, types,
tests, production build, generated contracts, repository policy, Ruff, Python
tests and whitespace checks. Run the production web build against private
FastAPI and run `scripts/verify_correctness_http.py` and the two existing Chrome
workflows. See [development commands](../DEVELOPMENT_GUIDE.md). Record real-data
test skips and synthetic results separately. Check the final package, logs,
configuration, screenshots and recordings for raw datasets, kernels, restricted
derivatives, credentials and private origin details.

## Hosting and go/no-go

Before deploying, record approved account, host, HTTPS ingress, runtime
configuration, responsible operator and safe rollback artifact. Configure
`SIMULATOR_INTERNAL_ORIGIN` on the server. Keep the simulator on loopback or a
private service network. Avoid scientific data and kernel mounts in the
synthetic deployment. Verify request size, timeout, concurrency and rate
controls at the actual ingress. Inspect access logs and cache headers.
Review the marketing font and contact destinations with the release owner,
including consent and failure behavior. Leave contact out of the walkthrough.

From the intended user network, run this against the authorized synthetic
release origin:

```bash
python3 scripts/verify_hosted_explorer.py https://YOUR-EXPLORER-HOST
```

It checks exact G6 catalog and fixture response parity, public execution gates,
and selected private routes through the web origin. Record both deployed
revisions and check the backend's direct network exposure separately. The
smoke tool does not discover infrastructure or modify deployments.

For scientific acceptance, stage approved terrain and kernels on the private
runner and run the suite from `services/simulator`:

```bash
AURORA_RUN_REAL_DATA=1 uv run --locked pytest -ra --junitxml=/tmp/aurora-real-data.xml
```

Record the tested Git revision, dataset and kernel IDs and hashes, CRS and
units, scenario parameters, independent reference and tolerance, observed
result, and disposition. Include failure and skip reasons. Treat a skipped
required case as outstanding. Require separate evidence for terrain masks and
edges, geometry and UTC conversion, G6 to G7 ownership and mobility, M4/M5
feasibility, and M6 export provenance. Keep public live execution gated
until the capability's evidence and release decision are recorded.

After authorized staging, verify the running revision, HTTPS, representative
valid requests, gated methods and unsupported routes from the intended user
network. Check platform-generated hostnames, old previews, and private
FastAPI and docs reachability. Rehearse a bounded G6 comparison and verify safe
behavior when the simulator is down. Promote only after the tested artifact,
remaining advisories and exposure scope are accepted. After promotion rerun
the smoke checks. On exposed private routes, unexpected data or incorrect
attribution, disable exposure or restore the verified safe artifact and
repeat verification. M6 and authorizations for real scientific outputs remain
separate gates.

## Walkthrough and fallback recording

1. Open Explorer and identify the synthetic evidence label.
2. Run SYNTHETIC-G6-ALPHA with Explorer defaults. Show maximum slope, its
   threshold, and coverage. Apply a 1° maximum slope, rerun, and show the
   mandatory failure and withheld score.
3. Reset requirements, select SYNTHETIC-G6-NODATA, run it, and open Terrain.
   Show insufficient data and unavailable terrain measurements.
4. Compare ALPHA, the advertised Shackleton candidate fixture, and NODATA
   with the same applied requirements. Show the eligible ordering and NODATA
   outside it. Mention the distinction between fixture evidence and
   geographic benchmarks.
5. Explain NASA terrain and geometry relevance, the current evidence
   boundary, and the next independent validation case.

Record from the verified build with legible labels, readable units and clean
audio. Keep a local fallback copy. Review the recording for private
information and unapproved outputs before sharing.

## Submission draft

**Aurora** is an interactive lunar south-pole decision-support prototype.
Mission planners can compare candidates under a common set of requirements,
inspect observed values and coverage, and see why an outcome is unsuitable
or insufficiently supported. Its creative focus is an evidence-linked
Explorer, with mandatory constraints assessed before eligible scores. The
demo runs real FastAPI evaluations using fixed synthetic fixtures. NASA
LOLA informs the terrain design, QuickMap and Moon Trek provide spatial
context, and SPICE and JPL Horizons belong to the geometry and reference
validation plan. A short walkthrough shows one successful assessment,
one changed requirement and one missing-evidence result.

Before submitting, confirm event-specific deadline, formats, length,
permissions and link access against the official submission page. Add
approved demo or recording URL, team credits, repository link and resource
attribution. Record the submission owner and confirmation.
