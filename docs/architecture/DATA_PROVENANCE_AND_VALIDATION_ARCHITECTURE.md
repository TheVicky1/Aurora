# AURORA — DATA PROVENANCE AND VALIDATION ARCHITECTURE
## End-to-End Cryptographic Lineage Tracking, Five-Tier Verification Hierarchy & Independent Scientific Validation

### 1. Architectural Scope & Context

In scientific decision-support tools for planetary exploration, computational results must be verifiable, reproducible, and legally defensible. A landing site recommendation or solar illumination analysis that cannot prove its exact data lineage or conflates unit test passing with scientific truth cannot be trusted for mission planning.

This document establishes:
1. An **End-to-End Cryptographic Lineage Architecture** linking every horizon angle and solar visibility status back to raw NASA bytes.
2. A strict **Five-Tier Verification & Validation Hierarchy** establishing clear boundaries between software tests, geometric consistency, and empirical scientific truth.

```mermaid
flowchart TD
    subgraph Lineage_Graph ["End-to-End Scientific Lineage Graph"]
        NASA["Raw NASA Source Products<br/>(LOLA GeoTIFFs, LROC DTMs, SPICE Kernels)"] --> HASH["Cryptographic Pinning<br/>(SHA-256 + Exact Byte Size)"]
        HASH --> MANIFEST["Immutable Dataset Manifest<br/>(Source URL, Datum, CRS, Version)"]
        MANIFEST --> SNAPSHOT["Verified Request Snapshot<br/>(Point-in-Time Integrity Lock)"]
        SNAPSHOT --> PIPELINE["Processing Pipeline & Transformations<br/>(Polar Stereographic Warp, Seam Blending)"]
        PIPELINE --> CALC["Scientific Simulation Execution<br/>(Ray-Marching, Celestial Geometry)"]
        CALC --> RECEIPT["Immutable Provenance Receipt<br/>(Attached to API Simulation Result)"]
    end
```

---

### 2. End-to-End Provenance Model

Every simulation execution generates an immutable, digitally verifiable **Scientific Provenance Receipt** embedded in the simulation response or written to an audit store.

#### 2.1 The Provenance Receipt Schema
A complete provenance receipt documents eleven essential lineage dimensions:

```json
{
  "provenance_version": "1.0.0",
  "receipt_id": "urn:aurora:receipt:9f8e7d6c-5b4a-3210-fedc-ba9876543210",
  "simulation_id": "550e8400-e29b-41d4-a716-446655440000",
  "timestamp_utc": "2026-11-11T01:50:00.000Z",
  "software_environment": {
    "aurora_version": "0.3.0",
    "git_commit": "65045fb7fe1d579327e6b742791eb5078a35af22",
    "python_version": "3.12.8",
    "gdal_version": "3.9.2",
    "cspice_version": "N0067"
  },
  "candidate_site": {
    "candidate_id": "CR-01",
    "label": "Connecting Ridge (Site 01)",
    "planetocentric_latitude_deg": -89.450000,
    "positive_east_longitude_deg": 137.250000,
    "observer_mast_height_m": 2.00,
    "frame": "MOON_ME"
  },
  "astrodynamic_ephemeris": {
    "kernel_manifest_id": "km-de421-v1",
    "kernel_manifest_sha256": "7a1b...c98e",
    "kernels_loaded": [
      {"name": "naif0012.tls", "sha256": "25a2...b189"},
      {"name": "moon_080317.tf", "sha256": "8c4e...d21f"},
      {"name": "moon_pa_de421_1900-2050.bpc", "sha256": "4f3a...c890"},
      {"name": "de421.bsp", "sha256": "9a7b...e142"}
    ],
    "target_bodies": ["SUN", "EARTH"],
    "aberration_correction": "LT+S"
  },
  "topographic_sources": [
    {
      "tier": "Tier_1_NearField",
      "status": "APPLIED",
      "product_id": "LOLA_PGDA_81",
      "source_url": "https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/LDEM_875S_5MPP.TIF",
      "source_sha256": "4b91...a12c",
      "nominal_resolution_m": 5.0,
      "support_layer": "LDEC_875S_5MPP.TIF"
    },
    {
      "tier": "Tier_2_Regional",
      "status": "APPLIED",
      "product_id": "LOLA_PGDA_90_40M",
      "source_url": "https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_40MPP_ADJ.TIF",
      "source_sha256": "3a8f...b29c",
      "nominal_resolution_m": 40.0,
      "support_layer": "LDEC_80S_40MPP_ADJ.TIF"
    },
    {
      "tier": "Tier_3_FarField",
      "status": "APPLIED",
      "product_id": "LOLA_PGDA_90_120M",
      "source_url": "https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_60S_120MPP_ADJ.TIF",
      "source_sha256": "8d2e...f45a",
      "nominal_resolution_m": 120.0,
      "effective_resolution_layer": "LDEM_60S_120MPP_ADJ_EFFRES.TIF"
    }
  ],
  "processing_configuration": {
    "vertical_datum_radius_m": 1737400.0,
    "observer_mast_direction": "local_radial_outward_zenith",
    "map_projection": "Custom Lunar Polar Stereographic (Lunar_Polar_Stereographic_South_Pole, Provisional Pending G3 Validation, R=1737400, Lat_0=-90, Lon_0=0, k=1)",
    "tier_blending_margin_m": 200.0,
    "ray_sampling_step_m": 40.0,
    "max_horizon_radius_km": 120.0,
    "azimuth_step_deg": 0.5
  }
}
```

---

### 3. The Five-Tier Verification & Validation Hierarchy

A critical architectural mandate of Aurora is that **software tests, data integrity checks, and unit tests DO NOT constitute scientific validation**:

```mermaid
flowchart TD
    subgraph Level_1 ["Level 1: Software Correctness"]
        L1["Unit & Integration Tests, Schema Validation, Typing (mypy), Linting (ruff)"]
    end
    
    subgraph Level_2 ["Level 2: Data Integrity"]
        L2["SHA-256 Checksum Matching, Byte-Length Audits, GDAL Header & NoData Tags"]
    end
    
    subgraph Level_3 ["Level 3: Coordinate Transformations"]
        L3["Round-Trip Projection Reversibility (x,y <-> lat,lon), SPICE Frame Inverses (R * R^T = I)"]
    end
    
    subgraph Level_4 ["Level 4: Geometric Correctness"]
        L4["Tangent Plane Orthogonality, Haversine Monotonicity, Ray-Marching Derivative Bounds"]
    end
    
    subgraph Level_5 ["Level 5: Scientific Validation"]
        L5["Empirical Comparison Against Independent Published NASA Benchmarks & In-Situ Ground Truth"]
    end
    
    Level_1 --> Level_2 --> Level_3 --> Level_4 --> Level_5
```

#### Level 1: Software Correctness Checks
- **Scope**: Syntax, static typing, contract serialization, memory safety, exception handling.
- **Verification Tools**: `pytest`, `mypy --strict`, `ruff`, Pydantic runtime contract validation.
- **Assertion**: Code executes without crashing and adheres to structural interface definitions.

#### Level 2: Data Integrity Checks
- **Scope**: File payload corruption, network truncation, invalid raster headers.
- **Verification Tools**: Incremental SHA-256 hashing against published PDS manifests, byte count inspection, `rasterio.open()` metadata validation, detection of unhandled `NaN` / `Inf` float values.
- **Assertion**: Binary payloads match the exact byte sequences published by NASA.

#### Level 3: Coordinate Transformation Checks
- **Scope**: Mathematical reversibility of projections, NASA product metadata control-point agreement, and frame conversions.
- **Verification Tools**:
  - Round-trip polar stereographic test: $|(\phi, \lambda) - \operatorname{inv}(\operatorname{fwd}(\phi, \lambda))| < 1.0 \times 10^{-9\circ}$.
  - Representative NASA product metadata control-point check (Gate G3): verify custom WKT2/PROJ forward & inverse transformations reproduce authoritative NASA GeoTIFF geotransforms and PDS3/PDS4 corner bounds (`MAXIMUM_LATITUDE`, `MINIMUM_LATITUDE`, `EASTERNMOST_LONGITUDE`, `WESTERNMOST_LONGITUDE`) within sub-millimetre / micro-degree tolerance before removing provisional CRS status.
  - SPICE rotation matrix orthogonality test: $\|\mathbf{R} \cdot \mathbf{R}^T - \mathbf{I}\| < 1.0 \times 10^{-14}$.
- **Assertion**: Geometric transformations reproduce authoritative NASA raster coordinates and preserve frame geometry without numerical drift.

#### Level 4: Geometric Correctness Checks
- **Scope**: Physical consistency of geometric ray-tracing algorithms.
- **Verification Tools**:
  - Small-angle haversine consistency against Euclidean chords at short distances ($< 1\text{ km}$).
  - Apparent elevation angle monotonicity over convex artificial terrain fixtures.
  - Tangent plane normal orthogonality ($\hat{u}_{\text{Zenith}} \cdot \hat{u}_{\text{South}} = 0$).
- **Assertion**: Analytical algorithms obey the laws of Euclidean and spherical geometry.

#### Level 5: Scientific Validation Checks (Empirical Truth)
- **Scope**: Genuine physical and empirical correctness of environmental predictions.
- **Requirement**: Level 5 CANNOT be satisfied by mock data, unit tests, or self-consistency checks. It requires comparing Aurora's outputs against **independent, peer-reviewed NASA scientific benchmarks**:
  1. **Solar Illumination Benchmark**: Comparison of continuous illumination percentages against the landmark published study by **Mazarico et al. (2011)** (*"Illumination conditions of the lunar polar regions using LOLA topography"*, Icarus) for Shackleton rim and Connecting Ridge.
  2. **Topographic Horizon Benchmark**: Comparison of calculated horizon mask profiles against LOLA polar horizon maps generated by the Goddard Space Flight Center LOLA Science Team.
  3. **Celestial Ephemeris Benchmark**: Comparison of solar and terrestrial topocentric elevation/azimuth angles against **NASA JPL Horizons on-line ephemeris system** across multi-year polar epochs.
- **Assertion**: Aurora's environmental predictions agree with independent NASA peer-reviewed scientific findings within published instrument uncertainty margins.

#### 3.1 Mapping Verification Levels to Milestone M3 Gates

| Verification Level | Primary Focus | Governing Gate | Execution Timing & Gate Exit Criterion |
| :--- | :--- | :--- | :--- |
| **Level 1** | Software Correctness | Continuous (Gates G1–G7) | Pre-commit linting, type-checking, and CI test suite passing 100%. |
| **Level 2** | Data Integrity | Gate G2 & Gate G3 | Cryptographic SHA-256 and byte-length matching upon acquisition staging. |
| **Level 3** | Coordinate Transformations | Gate G3 & Gate G4 | Reversibility checks of custom lunar projection and SPICE rotation matrices. |
| **Level 4** | Geometric Correctness | Gate G3 & Gate G4 | Monotonic apparent elevation checks and tangent plane orthogonality. |
| **Level 5** | Scientific Validation | **Gate G6** | Formal validation sign-off against published Mazarico et al. and JPL Horizons benchmarks prior to Gate G7 public activation. |

---

### 4. Reproducibility & Audit Enforcement

1. **Deterministic Execution**: Given identical input coordinates, simulation instant, kernel manifest, and DEM snapshots, Aurora must produce bit-for-bit identical horizon profiles and celestial vectors across all platforms (Linux, macOS, Windows).
2. **Immutable Audit Trail**: All production simulation requests, responses, and provenance receipts are logged to an append-only JSONL audit ledger.
3. **Fail-Closed Reporting**: If any check in Levels 1–4 fails, the calculation terminates immediately with a typed error. If Level 5 scientific validation has not been performed for a dataset or region, the public API returns `HTTP 503 CapabilityUnavailableResponse`, truthfully disclosing that scientific validation is pending.

