# Data Source Connectivity Architecture: Protocols, Endpoints, & Storage

**Milestone:** M3 Architecture Blueprint  
**Subsystem:** Network Ingestion Client & Asset Cache Manager  
**Classification:** Technical Ingestion & Caching Specification

---

## 1. Network Connectivity Overview

Aurora implements an asynchronous, resilient, content-addressable scientific data acquisition pipeline. All external network interactions follow a zero-trust verification model: every downloaded asset is checked against strict cryptographic hashes, magic-byte format validation, and coordinate reference sanity bounds before being admitted to the local storage tier.

---

## 2. Server Protocols and Endpoint Specification

### 2.1 NASA GSFC PGDA Pipeline
- **Transport Protocol:** HTTPS / TLS 1.3
- **Primary Base URL:** `https://pgda.gsfc.nasa.gov/data/`
- **User-Agent Requirement:** Custom descriptive User-Agent header (e.g., `Aurora-Scientific-Navigator/3.0 (NASA-GSFC-Research; contact@aurora.lunar)`). Standard library default agents occasionally trigger Cloudflare rate-limiting.
- **HTTP Behavior & Soft-404 Handling:**
  - Standard GeoTIFF endpoints (`.tif`) return `HTTP 200` with `Content-Type: image/tiff`.
  - Non-existent files or `.COG.TIF` endpoints return `HTTP 200 OK` but deliver a $3,789\text{ byte}$ HTML document containing `<title>PGDA - Not Found</title>`.
  - **Remediation:** The client inspects the first 4 bytes of the payload:
    - Little-endian TIFF: `0x49 0x49 0x2A 0x00` (`II*\x00`)
    - Big-endian TIFF: `0x4D 0x4D 0x00 0x2A` (`MM\x00*`)
    - Any response beginning with `<!DOCTYPE` or `<html` is flagged as an acquisition failure (`SOFT_404_DETECTED`).

### 2.2 NASA PDS Imaging Node / ASU LROC Pipeline
- **Transport Protocol:** HTTPS / TLS 1.3
- **Primary Data Node:** `https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/`
- **Metadata Inspection:** Every NAC DTM is accompanied by a detached PDS3 label (`.LBL`). The pipeline downloads the label ($< 10\text{ KB}$) first, parses `MAP_PROJECTION_TYPE`, `LINE_PROJECTION_OFFSET`, `SAMPLE_PROJECTION_OFFSET`, and `SCALING_FACTOR`, and confirms product integrity before fetching the large `.TIF` payload.

### 2.3 Zenodo DOI Scientific Asset Pipeline (PGDA 104 SfS)
- **Transport Protocol:** HTTPS REST API (`https://zenodo.org/api/records/17954508`)
- **Direct Download Base:** `https://zenodo.org/records/17954508/files/`
- **Authentication:** Unauthenticated public access. Custom HTTP headers required to avoid automated bot challenge.

### 2.4 NASA NAIF SPICE Node
- **Transport Protocol:** HTTPS direct binary/text streaming
- **Primary Base URL:** `https://naif.jpl.nasa.gov/pub/naif/`
- **Integrity Validation:** NAIF kernels are verified against standard NAIF file headers (`KPL/LSK`, `KPL/FK`, `KPL/PCK`) and MD5/SHA-256 sums maintained in NAIF directory listings.

### 2.5 NASA JPL Horizons REST API
- **Transport Protocol:** HTTPS GET JSON API
- **Endpoint:** `https://ssd.jpl.nasa.gov/api/horizons.api`
- **Query Format:**
  `?format=json&COMMAND='399'&EPHEM_TYPE='OBSERVER'&CENTER='500@301'&START_TIME='2026-01-01'&STOP_TIME='2026-01-02'&STEP_SIZE='1h'`
- **Role:** Independent secondary verification oracle for validating SpiceyPy apparent solar/terrestrial azimuth and elevation calculations.

---

## 3. Local Storage Hierarchy & Cache Layout

In accordance with repository policies (`scripts/check_repository_policy.py`), large raster binaries, ephemeris kernels, and raw scientific products **must never be committed to git**.

Aurora establishes a 4-tier local data directory layout:

```
project_root/
├── data/
│   ├── raw/                  <-- [GIT IGNORED] Direct immutable downloads from archives
│   │   ├── pgda_78/
│   │   ├── pgda_81/
│   │   ├── pgda_90/
│   │   ├── pgda_69/
│   │   ├── lroc_nac_dtm/
│   │   └── diviner_l3/
│   ├── kernels/              <-- [GIT IGNORED] SPICE ephemeris & orientation kernels
│   │   ├── lsk/ (naif0012.tls)
│   │   ├── fk/  (moon_080317.tf)
│   │   ├── pck/ (pck00010.tpc, moon_pa_de421_1900-2050.bpc)
│   │   └── spk/ (de421.bsp, de440.bsp)
│   ├── normalized/           <-- [GIT IGNORED] Standardized GeoTIFFs (reprojected, harmonized NoData)
│   └── derived/              <-- [GIT IGNORED] Precomputed horizon masks, slope maps, solar visibility
└── docs/
    └── data-acquisition/     <-- Versioned metadata registers & documentation (text/CSV only)
```

---

## 4. Checksum Verification & Reproducibility Matrix

Every cached file is tracked by an entry in `data/manifest.json` containing:
1. `source_url`: Canonical download location.
2. `download_timestamp`: UTC ISO 8601 acquisition time.
3. `byte_size`: Exact physical file size.
4. `sha256`: Cryptographic hash.
5. `format_magic`: Verified initial header bytes.
6. `spatial_bounds`: Extracted bounding box $[x_{\min}, y_{\min}, x_{\max}, y_{\max}]$.
