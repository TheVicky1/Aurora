# Proposed LOLA multi-scale download manifest — approval required

**Status: BLOCKED; do not execute.** All sizes below are actual HTTP `Content-Length` values checked on 2026-11-07. SHA-256 values are intentionally blank until files are downloaded and independently hashed. The canonical product-by-product permission decision is [LOLA_DATA_USAGE_AND_ATTRIBUTION.md](LOLA_DATA_USAGE_AND_ATTRIBUTION.md): raw/derived raster redistribution clarification remains an acquisition blocker for every stage.

| Order | Source file | Destination | Size | Required for |
|---:|---|---|---:|---|
| 1 | `Site01_final_adj_5mpp_surf.tif` | `data/raw/lola/site01/` | 40,980,810 B | terrain/horizon elevation |
| 2 | `Site01_final_adj_5mpp_ldec.tif` | same | 40,980,744 B | coverage / interpolation diagnostics |
| 3 | `Site01_final_adj_5mpp_toterr.tif` | same | 40,980,810 B | height-uncertainty propagation |
| 4 | `Site01_final_adj_5mpp_slp.tif` | same | 40,980,776 B | supplied-slope comparison |
| 5 | `Site01_final_adj_5mpp_slperr.tif` | same | 40,980,810 B | slope-uncertainty propagation |
| 6 | `Site01_ROIs.tgz` | same | 2,934 B | ROI metadata / masks |

**Exact raw total:** 204,906,884 bytes (195.41 MiB). This corrects no manifest discrepancy: the prior estimate is verified by current official HTTP metadata. Reserve at least **1.0 GiB free disk** before acquisition: raw source, immutable checksums/metadata, derived COG/analysis copies, temporary validation work, and future clones must not contend for the only copy. This is a planning reserve, not a measured processed size. Initial processing is expected to preserve the raw 195.41 MiB and create a separately measured derived subset; no compression ratio is assumed.

Download from the NASA URLs listed in [the assessment](LOLA_DATASET_ASSESSMENT.md), with TLS, an atomic `*.partial` transfer, source URL, ETag, `Last-Modified`, byte length, retrieval timestamp, and SHA-256 captured in a JSON manifest. Stop on any mismatch. No files in this manifest are to be committed to Git.

## Stage 2 — regional 80 m candidate

Source directory: `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/`; coverage 80–90°S; BigTIFF COG; `MOON_ME`/DE421 catalogue context; header citation `Moon (2015) - Sphere / Ocentric / South Polar`. This stage is **not approved**.

| File | Purpose | Exact size (HTTP verified) |
|---|---|---:|
| `LDEM_80S_80MPP_ADJ.TIF` | regional elevation | 189,158,392 B |
| `LDEC_80S_80MPP_ADJ.TIF` | return count / density diagnostic | 115,657,642 B |
| `LDEM_80S_80MPP_ADJ_EFFRES.TIF` | effective-resolution diagnostic | 250,228,467 B |
| `LDEM_80S_80MPP_ADJ_ERR.TIF` | surface-height error | 254,808,965 B |

**Stage 2 total:** 809,853,466 B (772.34 MiB). Do not acquire elevation alone if the resulting terrain horizon would be represented as uncertainty-aware.

## Stage 3 — distant 240 m candidate

Source directory: `https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/`; coverage 60–90°S; BigTIFF COG; same catalogue frame context. This stage is **not approved**.

| File | Purpose | Exact size (HTTP verified) |
|---|---|---:|
| `LDEM_60S_240MPP_ADJ.TIF` | distant elevation | 218,961,039 B |
| `LDEM_60S_240MPP_ADJ_EFFRES.TIF` | effective-resolution diagnostic | 259,831,703 B |
| `LDEM_60S_240MPP_ADJ_ERR.TIF` | surface-height error | 267,005,175 B |

**Stage 3 total:** 745,797,917 B (711.25 MiB).

## Controlled acquisition policy

All three stages total **1,760,558,267 B (1.64 GiB)** before metadata/derived copies. Reserve **at least 6 GiB** free storage for raw immutability, derived products, validation temporary files, and logs; this is a capacity reserve, not a measured processed size. Perform stages independently: Stage 1 validates Site01 ingestion; Stage 2 proves regional compatibility; Stage 3 follows only after an angular-convergence plan justifies distant extent/resolution. Every stage requires the same checksum/provenance gate and a renewed approval.
