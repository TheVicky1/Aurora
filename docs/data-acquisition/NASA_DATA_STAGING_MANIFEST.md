# NASA Data Staging Manifest (`NASA_DATA_STAGING_MANIFEST.md`)

- **Document Status:** Authoritative Pre-Acquisition & Pre-Pipeline Staging Manifest (Phase 2)
- **Executable Registry Counterpart:** [`services/simulator/src/simulator/acquisition/staging.py`](../../services/simulator/src/simulator/acquisition/staging.py) and [`services/simulator/src/simulator/acquisition/readiness.py`](../../services/simulator/src/simulator/acquisition/readiness.py)
- **Live Acquisition Execution State:** **DISABLED BY DEFAULT** (`NOT_EXECUTED_IN_REPO` — zero real NASA terrain rasters or SPICE kernels have been downloaded in this workspace; all `data/raw/` and `data/kernels/` directories contain only `.gitkeep`).
- **Governance Precedence:** Subject to [`G2_DECISION_REGISTER.md`](../data-governance/G2_DECISION_REGISTER.md), [`DATA_ACQUISITION_APPROVAL_WORKFLOW.md`](../data-governance/DATA_ACQUISITION_APPROVAL_WORKFLOW.md), and [`DATA_LICENSING_AND_REDISTRIBUTION_MATRIX.md`](../data-governance/DATA_LICENSING_AND_REDISTRIBUTION_MATRIX.md).

> [!IMPORTANT]
> **Fail-Closed Automation Rule:** HTTP `200 OK` never grants redistribution rights, scientific fitness, or automatic download permission. [`AutomatedNasaStagingService`](../../services/simulator/src/simulator/acquisition/staging.py) refuses every download unless **all** of the following hold:
> 1. `network_execution_enabled=True` is explicitly set (defaults `False`).
> 2. Structured per-asset Step-7 approval records (`Step7DecisionRecord` JSON passed via `--decision-file` -> `ProductAcquisitionApproval.decision_records`) match each requested asset across `decision_id`, `product_identifier`, `asset_ids`, `approved_source_urls`, `permitted_acquisition_method`, `approved_storage_scope`, `permitted_processing_purpose`, `redistribution_restriction`, `approver_identity`, `approval_date_utc`, and non-expired `expiry_or_review_condition` (bare `owner_signoff_ref` tokens alone fail closed).
> 3. Explicit conditional/deferred opt-in flags are supplied where required (`--allow-conditional-roi` for `stage1-site01-rois` / `PGDA-78-ROI-ANCILLARY`; `--allow-conditional-zenodo` for conditional Zenodo records; `--allow-deferred-spice` for Gate G4 SPICE kernels).
> 4. Execution is not inside CI (`CI` / `GITHUB_ACTIONS` blocked by default).
> 5. Dataset passes HTTPS host allowlist, catalog governance, dependency readiness, and local disk headroom checks (`payload + 512 MiB` default headroom).

---

## 1. Local Staging Layout & Protected Boundaries

All downloaded assets live strictly inside `.gitignore`-excluded runtime directories enforced by [`scripts/check_repository_policy.py`](../../scripts/check_repository_policy.py):

| Staging Bucket | Local Root Directory (relative to repo root) | Contents | Committed to Git? |
| :--- | :--- | :--- | :--- |
| `raw` | `data/raw/` | Approved immutable (`chmod 0444` / read-only) NASA DEMs, companions, masks, PDS3 `.LBL` headers, ROI `.tgz` archives | **NEVER** (`.gitkeep` only) |
| `kernels` | `data/kernels/` | Candidate SPICE kernels (`lsk/`, `fk/`, `pck/`, `spk/`) — deferred pending Gate G4 (`G2-DEC-011`) | **NEVER** (`.gitkeep` only) |
| `manifests` | `data/manifests/` | Metadata-only JSON staging receipts (`<= 1 MiB`, `aurora.staging_receipt.v1`), **no** elevation arrays or binary payloads | Optional metadata JSON only |

---

## 2. Dataset Dependencies & Multi-Scale Execution Graph

```mermaid
flowchart LR
    BC["baseline-control<br/>(NAC_DTM_SHACKRDGE02 LBL+TIF + PGDA-69 LPSR)<br/>Calibration & PDS3 Check"]
    S3["stage3-pgda90-240m<br/>(PGDA-90 240 m/px 60S..90S)<br/>Tier 3 Far-Field Base"]
    S2["stage2-pgda90-80m<br/>(PGDA-90 80 m/px 80S..90S)<br/>Tier 2 Mid-Field"]
    S1["stage1-site01<br/>(PGDA-78 Site01 5 m/px + Companions)<br/>Tier 1 Near-Field"]
    SP["spice-candidate-baseline<br/>(LSK/FK/PCK/SPK)<br/>Deferred Gate G4 (G2-DEC-011)"]

    S3 -->|"Required far-field horizon context"| S2
    S2 -->|"Required mid-field overlap + height continuity"| S1
    S3 -->|"Required outer horizon support"| S1
    BC -.->|"Validates PDS3 offset/Area-Point & PSR sanity"| S1
    SP -.->|"Future ephemeris/Sun vector coupling (Gate G4)"| BC
```

### Companion & Inter-Dataset Dependency Rules

1. **Stage 1 (`stage1-site01`) -> Stage 2 (`stage2-pgda90-80m`) + Stage 3 (`stage3-pgda90-240m`):** Site01 covers only a local near-field footprint (`3200 x 3200` at `5 m/px`). Full 100 km lunar horizon raycasting requires Tier 2 (`80 m/px`) and Tier 3 (`240 m/px`) overlapping South Pole coverage with monotonic resolution (`5 m < 80 m < 240 m`) and compatible provisional `MOON_ME` Polar Stereographic CRS.
2. **Stage 2 (`stage2-pgda90-80m`) -> Stage 3 (`stage3-pgda90-240m`):** Tier 2 mid-field requires Tier 3 far-field coverage (`60S..90S`) to close long-range ridge horizons.
3. **Intra-Group Companion Alignment (Mandatory before Pipeline Runs):**
   - `Site01_final_adj_5mpp_surf.tif` (`BandRole.ELEVATION`) **requires** `Site01_final_adj_5mpp_ldec.tif` (`BandRole.LDEC`), `Site01_final_adj_5mpp_toterr.tif` (`BandRole.UNCERTAINTY`), `Site01_final_adj_5mpp_slp.tif` (`BandRole.SLOPE`), `Site01_final_adj_5mpp_slperr.tif` (`BandRole.UNCERTAINTY`), and `Site01_ROIs.tgz` (`PGDA-78-ROI-ANCILLARY`). Every raster companion must match exact grid dimensions (`3200 x 3200`), affine transform, bounds, `MOON_ME` CRS, and `PixelIsArea`/`PixelIsPoint` consistency.
   - `LDEM_80S_80MPP_ADJ.TIF` (`BandRole.ELEVATION`) **requires** `LDEC_80S_80MPP_ADJ.TIF`, `LDEM_80S_80MPP_ADJ_EFFRES.TIF`, and `LDEM_80S_80MPP_ADJ_ERR.TIF` on identical `7600 x 7600` geometry.
   - `LDEM_60S_240MPP_ADJ.TIF` (`BandRole.ELEVATION`) **requires** `LDEM_60S_240MPP_ADJ_EFFRES.TIF` and `LDEM_60S_240MPP_ADJ_ERR.TIF` on identical `7760 x 7760` geometry.
   - `NAC_DTM_SHACKRDGE02.TIF` **requires** `NAC_DTM_SHACKRDGE02.LBL` (validated jointly via [`cross_validate_pds_label_with_geotiff`](../../services/simulator/src/simulator/acquisition/pds_labels.py)).
4. **Control Pair (`baseline-control`):** Must pass standalone PDS3 cross-validation (`NAC_DTM_SHACKRDGE02.LBL` vs `.TIF`) and non-elevation mask separation (`PGDA-69-PSR` `int16` NoData `-32768`) before Phase 2 end-to-end verification is claimed complete.

---

## 3. Core Automated Real-Data Staging Manifest (16 Core Assets)

### 3.1 Baseline Control Samples (`baseline-control` -> `data/raw/`)

*Subtotal: `10,732,863 B` (`~10.24 MiB`, 3 files)*

| Asset ID | Product ID & Version | Required Filename & Local Staging Path | Official Source URL | Expected Size (B) | Upstream SHA-256 | Alternative Integrity Requirement | Companions & Metadata | Acq. & Approval Status | Automation Mode | Dependencies |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| `control-nac-dtm-lbl` | `NAC_DTM` (`NAC_DTM_SHACKRDGE02`) / `LRO-L-LROC-5-RDR-V1.0 (LROLRC_2001)` | `data/raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.LBL` | `https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/SHACKRDGE02/NAC_DTM_SHACKRDGE02.LBL` | `3,590` | `cd901f773d194e04bdeca2f9b3b33aaae7e5b88d05be16d32d2fd45a97546e72` | N/A (upstream SHA-256 pinned) + `PDS_VERSION_ID` syntax + no NUL/HTML bytes | Requires `.TIF`; cross-validated via `parse_pds3_label` | `NOT_STAGED`; `APPROVED_PUBLIC` (`CC0-1.0`, Step-7 gate needed) | `AUTOMATED_DIRECT_HTTPS` | None (self-contained with `.TIF`) |
| `control-nac-dtm-tif` | `NAC_DTM` (`NAC_DTM_SHACKRDGE02`) / `LRO-L-LROC-5-RDR-V1.0 (LROLRC_2001)` | `data/raw/lroc/nac_dtm/NAC_DTM_SHACKRDGE02.TIF` | `https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/SHACKRDGE02/NAC_DTM_SHACKRDGE02.TIF` | `10,073,090` | `89d19c6ba6b0c987b503cedc3324606d9fd61d522f83db9788d3314c45f80c8a` | N/A (upstream SHA-256 pinned) + TIFF magic + `1754 x 1434` IFD0 decode | Requires `.LBL`; `BandRole.ELEVATION`; `2.0 m/px` | `NOT_STAGED`; `APPROVED_PUBLIC` (`CC0-1.0`, Step-7 gate needed) | `AUTOMATED_DIRECT_HTTPS` | Paired `.LBL` |
| `control-pgda69-lpsr` | `PGDA-69-PSR` / `201608 (PGDA COG 2025-03-20 release)` | `data/raw/lola/pgda69/LPSR_85S_060M_201608.TIF` | `https://pgda.gsfc.nasa.gov/data/MoonIllumination/LPSR_85S_060M_201608.TIF` | `656,183` | `e9544c081dd4e36f079e92bc3a376d0913857a61a4a53c209175c081762de43c` *(G0 observed; `G0_OBSERVED_DUAL_FETCH`)* | Dual-fetch stability + pinned G0 SHA-256 + TIFF magic + `5058 x 5058` `int16` NoData `-32768` + `MOON_ME` CRS | Standalone mask (`BandRole.MASK`, `60 m/px`, integer/bool dtype required) | `NOT_STAGED`; `APPROVED_PRIVATE_RESEARCH_ONLY` (`G2-DEC-002` Opt A, Step-7 decision needed) | `AUTOMATED_DIRECT_HTTPS` | None (control mask) |

---

### 3.2 Stage 1 — Near-Field Tier 1: PGDA Product 78 Site01 (`stage1-site01` -> `data/raw/lola/site01/`)

*Subtotal: `204,906,884 B` (`~195.41 MiB`, 6 files). Upstream directory publishes **no** SHA-256 manifest; dual-fetch SHA-256 pinning and receipt recording are mandatory.*

| Asset ID | Product ID & Version | Required Filename & Local Staging Path | Official Source URL | Expected Size (B) | Upstream Checksum | Alternative Integrity Requirement | Companions & Metadata | Acq. & Approval Status | Automation Mode | Dependencies |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| `stage1-site01-surf` | `PGDA-78-5M` / `final_adj (Last-Modified 2020-06-05T18:39:35Z)` | `data/raw/lola/site01/Site01_final_adj_5mpp_surf.tif` | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_surf.tif` | `40,980,810` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 stability + exact `40,980,810 B` + TIFF/BigTIFF magic + `3200 x 3200` IFD0 full decode + positive lunar radius | Primary DEM (`BandRole.ELEVATION`, `5 m/px`); requires `_ldec`, `_toterr`, `_slp`, `_slperr`, `Site01_ROIs.tgz` | `NOT_STAGED`; `APPROVED_PRIVATE_ONLY` (`G2-DEC-002`, Step-7 needed) | `AUTOMATED_DIRECT_HTTPS` | `stage2-pgda90-80m`, `stage3-pgda90-240m` |
| `stage1-site01-ldec` | `PGDA-78-5M` / `final_adj (2020-06-05)` | `data/raw/lola/site01/Site01_final_adj_5mpp_ldec.tif` | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_ldec.tif` | `40,980,744` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `40,980,744 B` + TIFF magic + `3200 x 3200` full decode + values `>= 0` | Companion (`BandRole.LDEC`); must align to `_surf.tif` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `_surf.tif` + Stages 2–3 |
| `stage1-site01-toterr` | `PGDA-78-5M` / `final_adj (2020-06-05)` | `data/raw/lola/site01/Site01_final_adj_5mpp_toterr.tif` | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_toterr.tif` | `40,980,810` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `40,980,810 B` + TIFF magic + `3200 x 3200` full decode + values `>= 0` | Companion (`BandRole.UNCERTAINTY`); must align to `_surf.tif` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `_surf.tif` + Stages 2–3 |
| `stage1-site01-slp` | `PGDA-78-5M` / `final_adj (2020-06-05)` | `data/raw/lola/site01/Site01_final_adj_5mpp_slp.tif` | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_slp.tif` | `40,980,776` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `40,980,776 B` + TIFF magic + `3200 x 3200` full decode + domain `[0, 90] deg` | Companion (`BandRole.SLOPE`); must align to `_surf.tif` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `_surf.tif` + Stages 2–3 |
| `stage1-site01-slperr` | `PGDA-78-5M` / `final_adj (2020-06-05)` | `data/raw/lola/site01/Site01_final_adj_5mpp_slperr.tif` | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_final_adj_5mpp_slperr.tif` | `40,980,810` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `40,980,810 B` + TIFF magic + `3200 x 3200` full decode + values `>= 0` | Companion (`BandRole.UNCERTAINTY`); must align to `_surf.tif` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `_surf.tif` + Stages 2–3 |
| `stage1-site01-rois` | `PGDA-78-ROI-ANCILLARY` / `final_adj ROI bundle (2020-06-05)` | `data/raw/lola/site01/Site01_ROIs.tgz` | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_ROIs.tgz` | `2,934` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + exact `2,934 B` + gzip CRC decode + tar path-traversal/symlink/hardlink/bomb rejection | Ancillary shapefile archive; paired with `_surf.tif` | `NOT_STAGED`; `CONDITIONAL_BLOCKED_PENDING_OWNER_REVIEW` (requires `--allow-conditional-roi` + Step-7 decision) | `AUTOMATED_DIRECT_HTTPS` | `_surf.tif` + Stages 2–3 |

> **Explicit Site01 Exclusions:** Never fetch `Site01_README.txt` (returns an HTTP 404 HTML portal page) or anything under `LOLA_5mpp/Site01/Clones/` (deprecated by `G2-DEC-005` / `PGDA-78-CLONES`).

---

### 3.3 Stage 2 — Mid-Field Tier 2: PGDA Product 90 at 80 m/px (`stage2-pgda90-80m` -> `data/raw/lola/pgda90/`)

*Subtotal: `809,853,466 B` (`~772.34 MiB`, 4 BigTIFF COGs). Upstream directory publishes **no** SHA-256 manifest.*

| Asset ID | Product ID & Version | Required Filename & Local Staging Path | Official Source URL | Expected Size (B) | Upstream Checksum | Alternative Integrity Requirement | Companions & Metadata | Acq. & Approval Status | Automation Mode | Dependencies |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| `stage2-pgda90-80m-ldem` | `PGDA-90-80M` / `ADJ 2023-06/2023-07 BigTIFF COG` | `data/raw/lola/pgda90/LDEM_80S_80MPP_ADJ.TIF` | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_80MPP_ADJ.TIF` | `189,158,392` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `189,158,392 B` + BigTIFF magic + `7600 x 7600` IFD0 full decode + `MOON_ME` CRS | Primary DEM (`BandRole.ELEVATION`, `80 m/px`); requires `LDEC`, `EFFRES`, `ERR` | `NOT_STAGED`; `APPROVED_PRIVATE_ONLY` (`G2-DEC-002`, Step-7 needed) | `AUTOMATED_DIRECT_HTTPS` | `stage3-pgda90-240m` |
| `stage2-pgda90-80m-ldec` | `PGDA-90-80M` / `ADJ 2023-06/2023-07 BigTIFF COG` | `data/raw/lola/pgda90/LDEC_80S_80MPP_ADJ.TIF` | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEC_80S_80MPP_ADJ.TIF` | `115,657,642` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `115,657,642 B` + BigTIFF magic + `7600 x 7600` full decode + values `>= 0` | Companion (`BandRole.LDEC`); aligned to `LDEM_80S_80MPP_ADJ.TIF` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `LDEM_80S_80MPP_ADJ.TIF`, `stage3-pgda90-240m` |
| `stage2-pgda90-80m-effres` | `PGDA-90-80M` / `ADJ 2023-06/2023-07 BigTIFF COG` | `data/raw/lola/pgda90/LDEM_80S_80MPP_ADJ_EFFRES.TIF` | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_80MPP_ADJ_EFFRES.TIF` | `250,228,467` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `250,228,467 B` + BigTIFF magic + `7600 x 7600` full decode + values `>= 0` | Companion (`BandRole.EFFRES`); aligned to `LDEM_80S_80MPP_ADJ.TIF` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `LDEM_80S_80MPP_ADJ.TIF`, `stage3-pgda90-240m` |
| `stage2-pgda90-80m-err` | `PGDA-90-80M` / `ADJ 2023-06/2023-07 BigTIFF COG` | `data/raw/lola/pgda90/LDEM_80S_80MPP_ADJ_ERR.TIF` | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_80MPP_ADJ_ERR.TIF` | `254,808,965` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `254,808,965 B` + BigTIFF magic + `7600 x 7600` full decode + values `>= 0` | Companion (`BandRole.UNCERTAINTY`); aligned to `LDEM_80S_80MPP_ADJ.TIF` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `LDEM_80S_80MPP_ADJ.TIF`, `stage3-pgda90-240m` |

---

### 3.4 Stage 3 — Far-Field Tier 3: PGDA Product 90 at 240 m/px (`stage3-pgda90-240m` -> `data/raw/lola/pgda90/`)

*Subtotal: `745,797,917 B` (`~711.25 MiB`, 3 BigTIFF COGs). Upstream directory publishes **no** SHA-256 manifest.*

| Asset ID | Product ID & Version | Required Filename & Local Staging Path | Official Source URL | Expected Size (B) | Upstream Checksum | Alternative Integrity Requirement | Companions & Metadata | Acq. & Approval Status | Automation Mode | Dependencies |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| `stage3-pgda90-240m-ldem` | `PGDA-90-240M` / `ADJ 2023-06/2023-07 BigTIFF COG` | `data/raw/lola/pgda90/LDEM_60S_240MPP_ADJ.TIF` | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_60S_240MPP_ADJ.TIF` | `218,961,039` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `218,961,039 B` + BigTIFF magic + `7760 x 7760` IFD0 full decode + `MOON_ME` CRS | Primary DEM (`BandRole.ELEVATION`, `240 m/px`); requires `EFFRES`, `ERR` | `NOT_STAGED`; `APPROVED_PRIVATE_ONLY` (`G2-DEC-002`, Step-7 needed) | `AUTOMATED_DIRECT_HTTPS` | None (base Tier 3) |
| `stage3-pgda90-240m-effres` | `PGDA-90-240M` / `ADJ 2023-06/2023-07 BigTIFF COG` | `data/raw/lola/pgda90/LDEM_60S_240MPP_ADJ_EFFRES.TIF` | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_60S_240MPP_ADJ_EFFRES.TIF` | `259,831,703` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `259,831,703 B` + BigTIFF magic + `7760 x 7760` full decode + values `>= 0` | Companion (`BandRole.EFFRES`); aligned to `LDEM_60S_240MPP_ADJ.TIF` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `LDEM_60S_240MPP_ADJ.TIF` |
| `stage3-pgda90-240m-err` | `PGDA-90-240M` / `ADJ 2023-06/2023-07 BigTIFF COG` | `data/raw/lola/pgda90/LDEM_60S_240MPP_ADJ_ERR.TIF` | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_60S_240MPP_ADJ_ERR.TIF` | `267,005,175` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `267,005,175 B` + BigTIFF magic + `7760 x 7760` full decode + values `>= 0` | Companion (`BandRole.UNCERTAINTY`); aligned to `LDEM_60S_240MPP_ADJ.TIF` | Same as above | `AUTOMATED_DIRECT_HTTPS` | `LDEM_60S_240MPP_ADJ.TIF` |

**Combined Stage 1 + Stage 2 + Stage 3 Core Real-Data Subtotal:** `204,906,884 + 809,853,466 + 745,797,917 = 1,760,558,267 B` (`~1.64 GiB`).

---

## 4. SPICE Candidate Kernel Baseline (`spice-candidate-baseline` -> `data/kernels/`, Deferred Pending Gate G4 / `G2-DEC-011`)

SPICE ephemeris downloads remain **deferred and fail-closed** until `allow_deferred_spice_kernels=True` plus explicit per-kernel product approvals are supplied for Gate G4.

| Asset ID | Product ID & Version | Required Filename & Local Staging Path | Official Source URL | Expected Size (B) | Upstream SHA-256 | Alternative Integrity Requirement | Companions & Metadata | Acq. & Approval Status | Automation Mode | Dependencies |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| `spice-lsk-naif0012` | `SPICE-NAIF0012` / `naif0012 (historical TAI-UTC through 2017-01-01; verify latest LSK for post-2026 epoch at Gate G4)` | `data/kernels/lsk/naif0012.tls` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls` | `5,257` | `678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b` | Pinned SHA-256 + `KPL/LSK` header + no `KERNELS_TO_LOAD` directive (`<= 1 MiB`) | Standalone LSK (`BandRole.UNSPECIFIED`) | `NOT_STAGED`; `DEFERRED_PENDING_GATE_G4` (`G2-DEC-011`) | `AUTOMATED_DIRECT_HTTPS` (once Gate G4 unlocked) | Required by FK/PCK/SPK epoch conversion |
| `spice-fk-moon-080317` | `SPICE-MOON-FK` / `moon_080317` | `data/kernels/fk/moon_080317.tf` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/fk/satellites/moon_080317.tf` | `21,437` | `78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993` | Pinned SHA-256 + `KPL/FK` header + no `KERNELS_TO_LOAD` directive (`<= 1 MiB`) | Paired with `moon_pa_de421_1900-2050.bpc` | Same as above | `AUTOMATED_DIRECT_HTTPS` (once Gate G4 unlocked) | `naif0012.tls`, `moon_pa_de421_1900-2050.bpc` |
| `spice-pck-pck00010` | `SPICE-PCK00010` / `pck00010` | `data/kernels/pck/pck00010.tpc` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00010.tpc` | `126,143` | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + exact `126,143 B` + `KPL/PCK` header + `<= 32 MiB` | Standalone text PCK | Same as above | `AUTOMATED_DIRECT_HTTPS` (once Gate G4 unlocked) | `naif0012.tls` |
| `spice-pck-moon-pa-de421` | `SPICE-MOON-PA-DE421` / `moon_pa_de421_1900-2050` | `data/kernels/pck/moon_pa_de421_1900-2050.bpc` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/moon_pa_de421_1900-2050.bpc` | `UNRESOLVED_PIN` *(docs cite `1,770,496 B` vs G1 `15 MiB`; reconcile HTTP header at Gate G4)* | `NONE_PUBLISHED_UPSTREAM` | Dual-fetch SHA-256 + `DAF/PCK` binary prefix + HTTP `Content-Length` match (`<= 32 MiB`) | Paired with `moon_080317.tf` (`MOON_ME` frame) | Same as above | `AUTOMATED_DIRECT_HTTPS` (once Gate G4 unlocked) | `moon_080317.tf` |
| `spice-spk-de421` | `SPICE-DE421` / `de421` | `data/kernels/spk/de421.bsp` | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de421.bsp` | `16,846,848` | `NONE_PUBLISHED_UPSTREAM` *(`UPSTREAM_MD5_BRIDGE_DUAL_FETCH` via NAIF `aa_checksums.txt`)* | Dual-fetch SHA-256 + NAIF `aa_checksums.txt` MD5 match (`ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH`) + `DAF/SPK` binary prefix + `16,846,848 B` | Ephemeris SPK | Same as above | `AUTOMATED_DIRECT_HTTPS` (once Gate G4 unlocked) | `naif0012.tls` |

*SPICE Known Subtotal: `16,999,685 B` (`~16.21 MiB`, 4 size-pinned files + `moon_pa_de421_1900-2050.bpc` unpinned). **All 5 Registry Groups Combined:** `21` assets, `1,788,290,815 B` known (`baseline-control` `10,732,863` + `Stage 1–3` `1,760,558,267` + `SPICE` `16,999,685` + `moon_pa_de421_1900-2050.bpc` unpinned).*

---

## 5. Extended, Conditional, Manual-Selection, and Permanently Excluded Catalog Datasets

These products exist in [`NASA_DATA_SOURCE_REGISTER.md`](./NASA_DATA_SOURCE_REGISTER.md) and [`NASA_LUNAR_PRODUCT_CATALOG`](../../services/simulator/src/simulator/terrain_adapter/real_store.py) but are **not** included in the automated Stage 1–3 core staging bundle until their specific prerequisites are resolved:

| Product ID / Family | Exact Known Files / Identifiers | Official Source URL | Size / Checksum State | Companion Requirements | Staging Directory | Governance Status | Automation vs Manual Classification | Dependency / Blocker |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `PGDA-81-5M` | `ldem_87s_5mpp.tif`, `ldec_87s_5mpp.tif` | `https://pgda.gsfc.nasa.gov/` *(Product 81 87.5S–90S)* | Size & SHA-256 **not yet HTTP-pinned** in repo | Pair `_5mpp.tif` with `ldec_87s_5mpp.tif`; `<= -87.5 deg` boundary | `data/raw/lola/pgda81/` | `APPROVED_PRIVATE_ONLY` (`G2-DEC-002` Opt A) | Manual URL/byte pinning before automated fetch | Requires Step-7 pinning + Tier 2/3 far-field |
| `PGDA-69-60M-VISIB` | `AVGVISIB_85S_060M_201608.TIF`, `AVGVISIB_85S_060M_201608_EARTH.TIF` | `https://pgda.gsfc.nasa.gov/data/MoonIllumination/` | Size & SHA-256 **not yet HTTP-pinned**; verify `AVGVISIB` headers | Illumination validation only (`BandRole.UNSPECIFIED`, never height) | `data/raw/lola/pgda69/` | `APPROVED_PRIVATE_ONLY` | Dual-fetch + HTTP `Content-Length` pinning needed | Calibration control alongside `LPSR_85S_060M_201608.TIF` |
| `PGDA-90-40M` / `PGDA-90-120M` *(and alt PGDA-90)* | Alternate PGDA-90 resolutions noted in register (observed aggregate candidate COG sizes `716,299,920`, `386,669,623`, `821,504,895`, `484,698,084`, `1,047,700,755 B` awaiting explicit filename-to-role split) | `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/` | Sizes unmapped per-file in automated spec (`Stage 2/3` selected 80m + 240m) | `LDEM` + `LDEC` + `EFFRES` + `ERR` alignment | `data/raw/lola/pgda90/` | `APPROVED_PRIVATE_ONLY` | Optional manual extension (not needed for Stage 1–3) | Independent alternative to 80m/240m tiers |
| `PGDA-104` *(Artemis III Candidate Sites)* | Zenodo DOI `10.5281/zenodo.17954508` (v1.0.0 API MD5 vs v1.3 CC-BY-4.0 / non-military check) | `https://zenodo.org/records/17954508` | Upstream Zenodo MD5 published; SHA-256 unpinned in repo | Site-specific companion TIFFs per Artemis III site | `data/raw/lola/pgda104/` *(reserved)* | `CONDITIONAL_REVIEW` (`G2-OQ-003` open) | `BLOCKED_OR_MANUAL_REVIEW_ONLY` | Blocked on Project Owner resolution of `G2-OQ-003` |
| `LOLA-4-GDR-PURE` | Pure NASA PDS LRO-L-LOLA-4-GDR tiles (site-dependent `.IMG`/GeoTIFF + paired `.LBL`) | `https://pds-geosciences.wustl.edu/` | Tile-dependent sizes & upstream LBL metadata | Every `.IMG`/raster requires paired PDS3 `.LBL` | `data/raw/lola/gdr_pure/` *(reserved)* | `APPROVED_PUBLIC` | `MANUAL_PARAMETERIZATION_REQUIRED` (owner must specify tile IDs + URLs) | Never substitute `SLDEM2015` |
| **Excluded Products** (`SLDEM2015`, `PGDA-78-CLONES`, `DLR-WAC-GLD100`, `DLR-WAC-CSHADE`, `IKI-LEND`, `ISRO-M3`, `ISRO-MINISAR`, `JAXA-KAGUYA`, `ROBBINS`, `USGS-LGRS`, `LROC-CURATED-WEB-MEDIA`) | Any matching filename or URL pattern | Mixed / non-NASA / JAXA / DLR / IKI / ISRO / MIT / ASU web media | **Rejected** | N/A | **Forbidden** | `EXCLUDED_REJECTED` | **Permanently Blocked** (`AcquisitionGovernanceError` / `StagingValidationError`) | Enforced by `real_store.py` & `staging.py` |

---

## 6. Automated Workflow & Pre-Pipeline Validation Commands

All commands run from `services/simulator` with `PYTHONPATH=src`:

1. **Inspect Manifest & Approval Posture (No Network, No Disk Mutation):**
   ```powershell
   uv run python -m simulator.acquisition.staging list
   ```
2. **Pre-Pipeline Staging Validation (Runs Before Any Real-Data Simulation or `pytest -m real_data`):**
   ```powershell
   uv run python -m simulator.acquisition.staging validate --groups baseline-control stage1-site01 stage2-pgda90-80m stage3-pgda90-240m --receipt ../../data/manifests/staging_receipt.json
   ```
   Verifies:
   - File presence and containment inside `data/raw/` / `data/kernels/` (rejects path traversal).
   - Product governance against `NASA_LUNAR_PRODUCT_CATALOG` and `EXCLUDED_NON_NASA_OR_BLOCKED_PRODUCTS`.
   - Exact byte counts against Section 3 tables.
   - Payload signatures & container integrity (`TIFF`/`BigTIFF`, `PDS_VERSION_ID`, `gzip` CRC + `tar` traversal/symlink/bomb checks, `KPL/*`/`DAF/*` SPICE headers).
   - Cryptographic SHA-256 (pinned digest or dual-fetch receipt digest; `--require-receipt` defaults `True` and validates the receipt signature `receipt_sha256`).
   - Bounded-RAM full-band `IFD 0` raster decoding, explicit NoData handling (never coerced to `0`), provisional `MOON_ME` Polar Stereographic CRS verification, and `BandRole`-specific physical domain & dtype checks (`min_physical_radius_m > 0`, `LDEC >= 0` with float caveat, `EFFRES > 0`, `UNCERTAINTY >= 0` with RMS caveat, `MASK` integer/bool dtype `>= 0`, `SLOPE [0, 90] deg`).
   - Companion grid alignment (`width`, `height`, `transform`, `bounds`, `CRS`, `AREA_OR_POINT`) and `NAC_DTM_SHACKRDGE02.LBL` <-> `.TIF` PDS3 cross-validation.
   - Multi-scale resolution monotonicity (`5 m < 80 m < 240 m`), spatial overlap compatibility, and inter-group dependency completeness.
3. **Owner-Approved Automated Download & Staging (Strictly Opt-In, Fail-Closed by Default):**
   ```powershell
   uv run python -m simulator.acquisition.staging acquire `
     --groups baseline-control stage1-site01 stage2-pgda90-80m stage3-pgda90-240m `
     --decision-file path/to/step7_decisions.json `
     --allow-conditional-roi `
     --enable-network-execution `
     --receipt ../../data/manifests/staging_receipt.json
   ```
   Every downloaded asset streams to `.part`, enforces byte limits, dual-fetch SHA-256 stability (`ETag` / `Last-Modified` agreement) and NAIF `aa_checksums.txt` MD5 bridge checks where applicable, atomically commits read-only (`chmod 0444`), writes a signed (`receipt_sha256`) bounded (`<= 1 MiB`) metadata receipt, and executes `StagingValidator` before returning exit code `0`.
