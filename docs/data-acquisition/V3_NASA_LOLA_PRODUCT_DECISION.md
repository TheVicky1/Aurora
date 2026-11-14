# V3 NASA/LOLA Product Decision and Governance Reconciliation

- **Project:** Aurora — Lunar Landing Site Navigator
- **Workstream:** V3 — official NASA/LOLA product investigation and data-governance decision
- **Status:** **PROPOSED — THIS RECORD GRANTS NO NEW ACQUISITION OR REAL-DATA EXECUTION AUTHORITY**
- **Decision date:** 2026-11-14
- **Scope:** Resolve the product-selection record for the first controlled, private
  terrain-ingestion experiment. This is a documentation and governance decision; it
  neither accepts a scientific result nor changes any public API, terrain contract,
  or redistribution status.

> [!CAUTION]
> This document does not replace the per-asset Step 7 decision records. An existing
> owner-approved private-acquisition bundle is tracked at
> `approved-step7-decisions/g3-option-b-stages-1-to-3.json`; it is limited to the
> exact listed assets, private `data/raw` storage, and its conditions. It does not
> make a payload present in every worktree, prove external reuse rights, or permit
> public output. A public HTTPS URL, a successful `HEAD`, or a Project Owner
> decision is not evidence of an external reuse licence. The existing public-output
> prohibition for PGDA products remains in force.

## 1. Decision

**The only implementation-aligned candidate bundle for the next private,
controlled Product 90 gate is the `80 m/px + 240 m/px` bundle below.** It is not
approved for download by this document.

| Role | Product identifier | Required primary asset | Required companions | Authoritative in-repository specification |
| --- | --- | --- | --- | --- |
| Tier 2 regional terrain | `PGDA-90-80M` | `LDEM_80S_80MPP_ADJ.TIF` | `LDEC_80S_80MPP_ADJ.TIF`, `LDEM_80S_80MPP_ADJ_EFFRES.TIF`, `LDEM_80S_80MPP_ADJ_ERR.TIF` | `NASA_DATA_STAGING_MANIFEST.md`, group `stage2-pgda90-80m` |
| Tier 3 far-field terrain | `PGDA-90-240M` | `LDEM_60S_240MPP_ADJ.TIF` | `LDEM_60S_240MPP_ADJ_EFFRES.TIF`, `LDEM_60S_240MPP_ADJ_ERR.TIF` | `NASA_DATA_STAGING_MANIFEST.md`, group `stage3-pgda90-240m` |
| Near-field comparison only | `PGDA-78-5M` | `Site01_final_adj_5mpp_surf.tif` | `ldec`, `toterr`, `slp`, `slperr`; ROI archive only after its conditional approval | `NASA_DATA_STAGING_MANIFEST.md`, group `stage1-site01` |

The source endpoint for Product 90 is the official NASA GSFC Planetary Geodesy
Data Archive [Product 90 page](https://pgda.gsfc.nasa.gov/products/90). The
authoritative mission archive for core LOLA records remains the
[PDS Geosciences LOLA collection](https://pds-geosciences.wustl.edu/missions/lro/lola.htm).
The Product 90 page identifies the candidate special-product family; it is not a
substitute for inspecting each downloaded file's tags, header, byte length, and
integrity record.

## 2. Why this bundle is selected for the next gate

1. It is the only Product 90 selection represented consistently in executable
   staging specifications, expected-byte constraints, fail-closed approval files,
   readiness checks, and real-data verification tests.
2. It carries the layers required to avoid treating nominal pixel spacing as
   scientific support: elevation, shot-count/support (`LDEC`) where staged,
   effective resolution, and elevation error.
3. Its seven-file Product 90 payload is `1,555,651,383` bytes and admits controlled checksum,
   BigTIFF/COG, CRS, alignment, and NoData verification before an assessment is
   allowed to consume it.
4. Product 90 covers the regional and far-field roles without implying that the
   raster spacing proves hazard detectability, local touchdown suitability, or
   continuous terrain-feature detection.

## 3. Rejected as the immediate selection (not rejected scientifically)

| Candidate | Decision for this gate | Reason |
| --- | --- | --- |
| Product 90 `40 m/px + 120 m/px` tables | **Superseded as an executable selection** | Older planning documents list this pair, but no staging group, approval record, expected-byte contract, or real-data test currently executes it. It must not be silently substituted for the selected 80/240 m bundle. |
| Product 81 5 m south-pole mosaic | **Deferred** | It is useful only within its limited polar footprint and must be paired with its count layer. It is not URL/byte-pinned in the automated bundle. |
| Product 78 Site01 suite | **Comparison-only, conditional** | It is a site-specific near-field product, not a universal regional baseline. `Clones/` remain excluded and the ROI archive retains its separate conditional approval. |
| Core PDS LOLA GDR | **Available alternative, manually parameterized** | It has stronger archive/licence evidence for the pure LOLA path, but the exact tiles and labels have not been selected for this experiment. `sldem2015/` remains excluded. |

## 4. Required evidence before the bundle can be acquired

Every asset must pass the existing 16-step workflow. In addition, V3 requires the
following product-specific evidence to be attached to the Step 7 decision and
subsequent receipt:

1. Exact official URL, product identifier, filename, last-modified value, and
   expected byte length from the approved manifest; no mirror or directory
   browsing may add siblings.
2. A signed, per-asset Step 7 decision whose asset IDs and permitted purpose
   exactly match the staging request.
3. Written confirmation of private-use terms or an explicit decision to keep the
   product blocked. PGDA Product 90 remains **private-research-only** under
   `G2-DEC-002` Option A, while all PGDA-derived public outputs remain blocked
   under `G2-DEC-003` Option A pending `G2-OQ-001`.
4. Controlled, access-restricted storage outside Git, CI artifacts, containers,
   static web assets, and public APIs.
5. Repeatable SHA-256 evidence from two independent fetch streams because the
   official Product 90 directory does not publish the required per-file SHA-256
   manifest. `HEAD` byte size is provisional evidence, not a checksum.
6. Base-IFD (not overview) BigTIFF/COG verification; exact CRS, `AREA_OR_POINT`,
   affine transform, units, vertical datum, NoData tags, and pixel registration.
7. Companion-grid congruence for dimensions, transform, bounds, CRS, and source
   version. A companion layer from a different release or grid is a hard failure.
8. A negative-control plan proving that NoData, unsupported cells, unsupported
   transitions, and non-finite values result in incomplete/unknown coverage rather
   than fabricated terrain evidence.

### Existing evidence versus local readiness

The repository contains an owner-approved Step 7 bundle and a metadata-only
`data/manifests/staging_receipt.json` recording the controlled acquisition event.
On 2026-11-14, the approved local data root contained the matching payloads and
the controlled staging validator passed all 16 manifest assets across the
baseline-control, Site01, 80 m, and 240 m groups. That local result enables only
the bounded, access-controlled execution documented in
`V4_SHACKLETON_RIDGE_CONTROL_PROVENANCE.json`; it does not relax the private
storage, redistribution, or public-output restrictions for PGDA assets. A receipt
must never be copied to make missing files appear ready in another worktree.

## 5. Mandatory interpretation rules

- `LDEC` is support/count information. A positive value is not proof that a
  specific terrain feature is directly resolved, and a zero value must never be
  converted into elevation support or a safe interpolation claim.
- `EFFRES` describes effective sampling/resolution information; it is not a
  universal uncertainty confidence interval and cannot replace the error layer.
- Error rasters and uncertainty values remain product-specific. They must not be
  combined with a horizon confidence claim until their units, datum, and statistical
  meaning are verified from product metadata.
- A `COMPLETE` terrain-provider result means the engine has support under its
  documented discrete sampling contract. It does not establish continuous terrain
  observability between samples or certify a landing site.
- Raw, normalized, derived, and rendered PGDA Product 90 outputs must remain out
  of public Git, CI, Docker, CDN, and API responses while `G2-OQ-001` is open.

## 6. Source-of-truth and correction queue

The executable record remains `NASA_DATA_STAGING_MANIFEST.md`,
`simulator.acquisition.staging`, the approved Step 7 decision file, and their
associated tests. The principal architecture and readiness records have been
reconciled to the 80/240 m controlled selection. Historical catalog entries for
40/120 m products remain descriptive alternatives only; no operator may infer
that such an entry authorizes a different download, blend, or public output.

## 7. Current execution boundary

The owner-approved Step 7 records and the 2026-11-14 local validation establish
only private, controlled staging. The bounded public-NAC control execution is
recorded separately in `V4_SHACKLETON_RIDGE_CONTROL_PROVENANCE.json`. Neither
record activates public simulation, public data serving, Product 90 blending,
SPICE execution, candidate-specific scientific acceptance, or a landability
claim.
