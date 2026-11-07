# CI/CD roadmap

| Milestone | Add | Merge policy |
|---|---|---|
| Now (D1-02B) | Core CI, CodeQL, Dependabot, governance templates | all Core CI checks must pass after branch protection is configured |
| D1-03 | ingestion-validator unit tests using synthetic tiny GeoTIFF fixtures; manifest-schema tests | data-pipeline changes require data owner review |
| D1-04 | checksum/metadata acceptance tests against approved manifests; no remote large-data download in ordinary CI | failed metadata/contract checks block merge |
| Scientific modules | independent coordinate/ephemeris/terrain/illumination/communication fixtures and tolerances | only validated reference tests become required |
| Release stage | build, artifact provenance, deployment/staging/rollback | separate reviewed release policy |

Do not add a coverage threshold until test scope measures meaningful scientific behaviour. Do not place real terrain products, kernels, or credentials in CI fixtures.
