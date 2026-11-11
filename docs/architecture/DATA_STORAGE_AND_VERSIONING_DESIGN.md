# AURORA — DATA STORAGE AND VERSIONING DESIGN
## Tiered Storage Hierarchy, Content-Addressable Identity, Cache Lifecycle & Lineage Tracking

### 1. Storage Architecture Overview

Aurora manages multi-gigabyte planetary rasters, SPICE ephemeris kernels, and derived terrain matrices across both local development environments and future cloud deployments.

To maintain strict scientific reproducibility, enforce repository data quarantine policies, and prevent data corruption, storage is organized into a **seven-tier logical hierarchy**. Each tier enforces distinct mutability, retention, and verification rules:

```mermaid
flowchart TD
    subgraph Storage_Hierarchy ["Aurora Seven-Tier Storage Hierarchy"]
        T1["Tier 1: raw/<br/>(Immutable NASA Source Files)"]
        T2["Tier 2: snapshots/<br/>(Request-Local Verified Copies)"]
        T3["Tier 3: normalized/<br/>(Preprocessed Tiled COGs / GeoTIFFs)"]
        T4["Tier 4: derived/<br/>(Horizon Masks, Slopes, Illumination)"]
        T5["Tier 5: runtime/<br/>(Memory-Mapped Ray Arrays & Caches)"]
        T6["Tier 6: manifests/<br/>(Cryptographic Lineage & Catalog JSON)"]
        T7["Tier 7: scratch/<br/>(Ephemeral Processing Artifacts)"]
    end
    
    T1 -->|Read-Only Verified Read| T2
    T1 -->|Standardize Projection & CRS| T3
    T3 -->|Execute Topographic Transforms| T4
    T3 & T4 -->|Fast Spatial Slicing| T5
    T6 -.->|Tracks & Audits| T1 & T3 & T4
    T7 -.->|Auto-Purged on Exit| Storage_Hierarchy
```

---

### 2. The Seven-Tier Storage Hierarchy

| Storage Tier | Root Path (Local) | Mutability | Retention Policy | Primary Contents & Formats |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1: Raw** | `data/raw/` | **Strictly Immutable** | Permanent (Quarantined from Git) | Byte-for-byte exact NASA files as downloaded (`.TIF`, `.IMG`, `.LBL`, `.bsp`, `.bpc`). |
| **Tier 2: Snapshots** | `data/snapshots/` | **Strictly Immutable** | Ephemeral (Per-Request Lease) | Hard-links or isolated temporary copies of raw files bound to active simulation jobs. |
| **Tier 3: Normalized** | `data/normalized/` | **Immutable once built** | Managed Cache | Standardized Cloud-Optimized GeoTIFFs (COG), Polar Stereographic rasters with consistent nodata tags. |
| **Tier 4: Derived** | `data/derived/` | **Immutable once built** | Long-term Cache | Computed slope rasters, aspect maps, precomputed horizon masks, and multi-scale blended grids. |
| **Tier 5: Runtime** | `data/runtime/` | Mutable (Cache) | Process Lifecycle | Memory-mapped NumPy arrays, tile cache entries, and SPICE kernel pool locks. |
| **Tier 6: Manifests** | `data/manifests/` | Version-Controlled / Git | Permanent | Machine-readable JSON/JSONL manifests tracking file identities, SHA-256 hashes, and audit trails. |
| **Tier 7: Scratch** | `data/scratch/` | Fully Mutable | Ephemeral (< 24 hr TTL) | Incomplete downloads (`.download.tmp`), intermediate warp tiles, decompression buffers. |

---

### 3. Identity Architecture: Dataset, Product, File & Lineage

Aurora implements a multi-level hierarchical identity scheme to prevent ambiguity across raw archives, versions, and derived products:

```mermaid
classDiagram
    class DatasetIdentity {
        +String dataset_id
        +String mission
        +String instrument
        +String provider
    }
    class ProductIdentity {
        +String product_id
        +String nominal_resolution
        +String spatial_coverage
        +String vertical_datum
    }
    class FileIdentity {
        +String filename
        +Int byte_size
        +String sha256_hash
        +DateTime acquired_utc
    }
    class DerivedProductIdentity {
        +String derived_id
        +String pipeline_version
        +String source_file_hash
        +String parameter_hash
    }
    DatasetIdentity *-- ProductIdentity
    ProductIdentity *-- FileIdentity
    FileIdentity *-- DerivedProductIdentity
```

1. **Dataset Identity (`dataset_id`)**: High-level family of products sharing common scientific lineage (e.g., `LOLA_PGDA_90`, `LOLA_PGDA_81`, `LOLA_PGDA_104`, `LOLA_PGDA_78`, `LROC_NAC_DTM`).
2. **Product Identity (`product_id`)**: A specific spatial/temporal product within a dataset (e.g., `LDEM_80S_40MPP_ADJ`, `NAC_DTM_SHACKRDGE02`).
3. **File Identity (`file_identity`)**: Exact physical payload identified by its content-addressable cryptographic signature:
   $$\text{FileID} = \text{SHA256}(\text{bytes})$$
   Paired with its exact byte count and canonical filename.
4. **Derived Product Identity (`derived_id`)**: Generated products (e.g., blended multi-scale elevation grids) are identified by hashing their lineage:
   $$\text{DerivedID} = \text{SHA256}\Big(\text{SourceFileIDs} \ \Vert \ \text{PipelineVersion} \ \Vert \ \text{ConfigParameters}\Big)$$
   This ensures that any modification to an upstream NASA file, pipeline transformation, or algorithm configuration automatically forces a new derived identity.

---

### 4. Local Development Storage vs. Production Object Storage

Aurora is engineered to operate seamlessly across two distinct physical deployment targets without altering application interfaces:

#### 4.1 Local Development Storage (Quarantined Filesystem)
- **Directory Layout**:
  ```text
  data/
  ├── raw/                  <-- Quarantined NASA GeoTIFFs & SPICE kernels (> 1 MB, ignored by Git)
  ├── normalized/           <-- Local converted COGs
  ├── derived/              <-- Local processed tiles
  ├── manifests/            <-- Committed JSON manifests (< 1 MB, tracked in Git)
  └── scratch/              <-- Ephemeral temp space
  ```
- **Git Quarantine Enforcement**: Governed strictly by `scripts/check_repository_policy.py`. Any binary raster or file $> 1\text{ MB}$ committed to Git fails CI pre-commit checks immediately.

#### 4.2 Production Cloud Storage (Content-Addressable Object Store)
In production/cloud deployment (e.g., AWS S3 or Google Cloud Storage), storage maps to bucket keys structured by content hash:
```text
gs://aurora-lunar-data/
├── raw/sha256/3a/8f/3a8fb29c...tif
├── normalized/sha256/7c/1d/7c1d4e...cog
├── derived/sha256/9e/02/9e023f...bin
└── manifests/dataset_registry_v1.json
```
- **Benefits**:
  - Deduplication across identical files.
  - Immutability guarantees (objects are write-once, read-many).
  - High-throughput parallel reads for distributed ray-marching workers.

---

### 5. Runtime Cache Architecture & Memory Mapping

Loading multi-gigabyte GeoTIFFs into RAM on every simulation request is computationally prohibitive. Aurora employs a two-tier memory caching strategy:

```mermaid
flowchart LR
    Disk["Normalized COG<br/>(data/normalized/*.tif)"] -->|POSIX mmap| OS_Page["OS Kernel Page Cache<br/>(Virtual Memory Mapping)"]
    OS_Page -->|Window Read| LRU["Application LRU Tile Cache<br/>(512x512 Spatial Tiles)"]
    LRU -->|Direct Slice| Worker["Ray-Marching Horizon Engine"]
```

1. **Virtual Memory Mapping (`mmap`)**:
   - `rasterio` / GDAL is configured to use memory-mapped I/O (`VSI_CACHE=TRUE`, `GDAL_CACHEMAX=512MB`).
   - The operating system kernel manages physical memory paging, loading only the specific spatial pages intersected by directional rays.
2. **Application LRU Tile Cache**:
   - High-density polar core tiles ($512 \times 512$ pixels) are held in an in-memory Least-Recently-Used (LRU) cache.
   - Cache keys: `(product_id, tile_col, tile_row)`.
   - Max memory budget: Configurable via `AURORA_TILE_CACHE_MB` (default: $1,024\text{ MiB}$).

---

### 6. Retention, Garbage Collection & Cleanup Policy

To prevent uncontrolled disk growth during long-running batch analyses, automated lifecycle rules govern non-raw storage:

1. **Tier 7 (Scratch)**:
   - Evaluated on application startup and worker shutdown.
   - Any file with an age $> 24\text{ hours}$ or orphaned `.tmp` suffix is automatically unlinked.
2. **Tier 2 (Snapshots)**:
   - Governed by the `SyntheticRasterLease` / `RasterSnapshot` lifecycle.
   - Temporary file leases expire automatically when the request context exits (via Python context managers `__enter__` / `__exit__`).
3. **Tier 4 (Derived Products)**:
   - Governed by a Least-Recently-Used eviction policy when derived cache size exceeds the configured quota (`AURORA_MAX_DERIVED_GB`, default: $20\text{ GB}$).

---

### 7. End-to-End Lineage & Reproducibility Receipts

A derived elevation reading or horizon mask angle must be forensically traceable back to the raw NASA payload. Every calculation produces an immutable **Provenance Receipt**:

```json
{
  "receipt_id": "rcpt-550e8400-e29b-41d4-a716-446655440000",
  "created_at_utc": "2026-11-11T01:45:30Z",
  "derived_product": {
    "product_id": "MULTI_SCALE_SOUTH_POLE_ELEVATION",
    "tier_composition": [
      {
        "tier": "Tier_1_NearField",
        "product_id": "LOLA_PGDA_81",
        "source_file": "LDEM_875S_5MPP.TIF",
        "source_sha256": "4b91...a12c",
        "resolution_m": 5.0
      },
      {
        "tier": "Tier_2_Regional",
        "product_id": "LOLA_PGDA_90_40M",
        "source_file": "LDEM_80S_40MPP_ADJ.TIF",
        "source_sha256": "3a8f...b29c",
        "resolution_m": 40.0
      }
    ],
    "processing_pipeline": {
      "version": "aurora-pipeline-0.1.0",
      "git_commit": "65045fb7fe1d579327e6b742791eb5078a35af22",
      "blending_margin_m": 200.0,
      "resampling_method": "bilinear"
    }
  }
}
```

This ensures that any scientific result generated by Aurora can be independently recomputed, verified, and audited across space agency peer-review workflows.

