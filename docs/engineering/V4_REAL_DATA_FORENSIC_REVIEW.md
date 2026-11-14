# V4 Shackleton Ridge Real-Data Control: Forensic Review

- **Workstream:** V4 — real-data G3 terrain integration
- **Date:** 2026-11-14
- **Status:** **COMPLETE FOR THE BOUNDED CONTROL DELIVERABLE; NOT A SITE ACCEPTANCE**
- **Machine-readable record:**
  [`V4_SHACKLETON_RIDGE_CONTROL_PROVENANCE.json`](../data-acquisition/V4_SHACKLETON_RIDGE_CONTROL_PROVENANCE.json)

## 1. Scope and result

This review records one reproducible, real-data-backed terrain calculation using
the public LROC NAC Shackleton Ridge DTM. It meets the V4 deliverable of an
empirical result for a selected lunar-area control with provenance and clear
limitations. It does **not** claim a landing recommendation, scientific
acceptance, continuous feature detection, or execution over an Explorer
candidate.

The local 100 m-radius circular control footprint produced:

| Metric | Result |
| --- | ---: |
| Terrain coverage | 0.9984 (2,561 / 2,565 cells) |
| Mean / P50 / P95 / maximum slope | 17.368 / 17.533 / 21.938 / 26.821 degrees |
| Cells at or below the 10-degree reporting threshold | 0.0148 |
| RMS / MAD / maximum roughness | 15.318 / 12.764 / 32.755 m |

Four cells in the nominal footprint are missing. The result is therefore an
empirical characterization, not evidence of fully supported terrain or an
eligible landing area.

## 2. Asset identity and validation

The evaluated asset is the public NASA LROC PDS RDR
`NAC_DTM_SHACKRDGE02.TIF`, paired with its PDS3 label. The evaluated file had
the pinned SHA-256
`89d19c6ba6b0c987b503cedc3324606d9fd61d522f83db9788d3314c45f80c8a`; the
label had SHA-256
`cd901f773d194e04bdeca2f9b3b33aaae7e5b88d05be16d32d2fd45a97546e72`.

The label/GeoTIFF cross-validation and baseline-control staging validation
passed. The label declares a 1,754 by 1,434 polar-stereographic raster with
`MAP_SCALE = 3.5 METERS/PIXEL`; V4 therefore calls this a **3.5 m/pixel DTM**.
It must not be described as a 5 m/pixel LOLA Product 78 raster. The LROC NAC
DTM is a separate public control asset.

The complete local real-data verification file was executed with explicit local
opt-in (`AURORA_RUN_REAL_DATA=1`): **26 passed**. The suite also validated the
private Product 90 stage files locally, but this report deliberately contains
no raw PGDA values, derived output, or Product 90 publication claim.

## 3. Calculation boundary and reproducibility

Aurora opened the DTM using `VerifiedRealRasterSession` in
`VERIFIED_READONLY_STORE` mode with the pinned expected digest. The session
performed one SHA-256 check and opened the dataset once. The analysis window was
the deterministic 71 by 71 pixel grid-centre window, evaluated by the existing
`FootprintTerrainEvaluator` with a 100 m circular footprint and a 10-degree
reporting threshold. The detailed affine transform, centre coordinate, window
indices, NoData value, exact methods, and outputs are in the JSON record.

This is intentionally a bounded execution: it exercises a real NASA raster,
the protected local session, NoData handling, slope calculation, roughness
calculation, and coverage reporting without expanding public API behavior.

## 4. Forensic findings

| Finding | Disposition |
| --- | --- |
| GeoTIFF and PDS3 label identity | **PASS.** Pinned digests and label/GeoTIFF cross-validation passed. |
| Raster-grid interpretation | **PASS.** Header gives 3.5 m/pixel, `AREA_OR_POINT=Area`, a lunar polar-stereographic CRS, and a finite explicit NoData sentinel. |
| Calculation integrity binding | **PASS.** The result was repeated through `VerifiedRealRasterSession`, which checked the expected SHA-256 once before evaluation. |
| NoData treatment | **PASS WITH LIMITATION.** The evaluator excludes the four unsupported cells and reports them in coverage; it does not substitute zero elevation. |
| Candidate identity | **FAIL-CLOSED.** The control's grid-centre location is approximately 224.822 degrees east, whereas `CANDIDATE_SHACKLETON_PEAK_A` is 129.785 degrees east. No candidate label, score, or recommendation is emitted. |
| Multi-scale fusion | **NOT PERFORMED.** Local Product 90 overlap diagnostics show discontinuities above the current 5 m threshold; no blended terrain product is used. |

## 5. Known limitations and follow-up gates

1. A 3.5 m DTM grid cannot prove detection of sub-cell terrain features. The
   reported slopes and roughness are grid- and footprint-specific statistics.
2. The central control footprint is not the canonical Explorer candidate. A
   candidate-specific run requires an approved coordinate-to-raster mapping,
   matching footprint geometry, and explicit review of its coverage.
3. Four missing cells prevent treating this run as complete support for the
   entire nominal footprint.
4. The current result has no validated vertical uncertainty input. `null` is
   preserved rather than representing uncertainty as zero.
5. Private PGDA Product 90 data remains outside Git, CI, static assets, and API
   responses. Its local validation does not authorize redistribution.
6. Product 90 80 m / 240 m overlap discontinuities remain an integration gate;
   this V4 control does not fuse those layers.
7. Illumination, Earth visibility, SPICE timing, landing dynamics, and
   vehicle-specific thresholds are out of scope.

## 6. V4 verdict

**V4 is complete for the stated bounded empirical-control deliverable.** The
repository now has an integrity-bound real NASA raster execution record and a
transparent non-acceptance interpretation. Candidate-specific real-data scoring
and multi-scale fused terrain products remain separate, gated work.
