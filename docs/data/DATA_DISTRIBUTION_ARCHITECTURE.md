# Data-distribution architecture

## Default posture: provenance public, raster payloads private/unapproved

Until a product-specific licence or curator clarification authorizes redistribution, raw and terrain-derived raster payloads remain outside Git, outside public object storage, and outside application responses. This architecture does not prevent reproducible software or publishable non-raster scientific results.

```mermaid
flowchart LR
  R[Original NASA rasters<br/>local/private immutable store] --> N[Normalized files<br/>local/private derived store]
  N --> D[Horizon caches / derived rasters<br/>local/private unless approved]
  N --> S[Simulation engine]
  S --> O[Metrics, windows, warnings<br/>public only after review]
  P[Manifest, checksums, source URLs,<br/>methods, attribution] --> S
  P --> G[Public Git repository]
  G --> A[Application code and synthetic fixtures]
```

| Asset class | Default location | Public distribution status | Required provenance |
|---|---|---|---|
| Original NASA files | configured local/private data root; immutable | prohibited pending terms | source URL, retrieval UTC, byte count, SHA-256, product metadata |
| Normalized terrain | private derived-data root | prohibited unless terms explicitly cover it | raw hash, command/version, transform, nodata handling |
| Horizon/illumination rasters | private cache/object storage | prohibited unless terms explicitly cover it | upstream hashes, algorithm/configuration, coverage/uncertainty |
| Numeric summaries/windows | application response or publication | review before release; do not expose recoverable raster tiles | inputs, methodology, limitations, source attribution |
| Visualizations | public only after source/derivative terms are established | currently treat as review-required | attribution and non-raster/non-extractable policy |
| Metadata/manifests/docs | Git repository | permitted | source URL, no payload/checksum-only records |
| Synthetic fixtures | Git repository | permitted; must be labelled synthetic | generator/version/seed |

The application consumes a configurable `ALICE_DATA_ROOT`; public code contains only manifests and adapters. A dataset can be replaced through a versioned provenance record without changing domain contracts. The API must never proxy unapproved source files or return raw tiles.

## Repository guard boundary

Core CI scans every Git-tracked checkout path and rejects protected data directories, a case-insensitive list of relevant raster/NetCDF/HDF/point-cloud/SPICE extensions, Git LFS pointer signatures, symlinks, non-regular files, and files over the configured size limit. A `.gitkeep` is accepted only when it is a regular zero-byte file; that permits empty protected directories. These are repository hygiene controls, not a determination of licence compliance or a universal scientific-binary detector; unknown small binaries outside protected directories may not be recognized. GitHub secret scanning and push protection are separate repository settings and are not asserted as enabled by this document.

## Distribution and pipeline boundary

The D1-04 manifest pipeline stores only relative local storage references in its typed manifests and strips absolute local paths from exported validation reports. Registration is a structural local-record operation; it neither publishes a payload nor alters the governing acquisition or redistribution decision.
