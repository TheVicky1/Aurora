# AURORA — DATA ACQUISITION ARCHITECTURE
## Automated Source Discovery, Metadata Extraction, Resumable Retrieval & Integrity Verification

### 1. Architectural Scope & Context

Aurora requires automated, robust, and verifiable acquisition of scientific lunar datasets from official NASA repositories. This subsystem bridges external NASA data dissemination systems and Aurora's internal processing pipeline.

The acquisition subsystem adheres to three foundational tenets:
1. **Source Discovery vs. Payload Retrieval Decoupling**: Querying product catalogs, spatial footprints, and version metadata is strictly isolated from large binary payload downloads.
2. **Heterogeneous Adapter Pattern**: NASA does not provide a single universal download API; distinct adapters handle the unique access protocols of each archive.
3. **Fail-Closed Verification & Atomic Staging**: Files are never considered acquired or exposed to consumers until cryptographic checksums and size bounds match authoritative published metadata.

```mermaid
flowchart TD
    subgraph Discovery_Phase ["1. Discovery & Metadata Retrieval"]
        Q["Spatial / Temporal Query<br/>(ROI Footprint, Epoch, Tier)"] --> ODE["NASA Orbital Data Explorer API"]
        Q --> PGDA_IDX["GSFC PGDA Index Map"]
        Q --> NAIF_IDX["NAIF Kernel Directory Index"]
        
        ODE --> META["Authoritative Metadata Record<br/>(URL, Size, Checksum, CRS, Version)"]
        PGDA_IDX --> META
        NAIF_IDX --> META
    end
    
    subgraph Ingestion_Phase ["2. Ingestion & Download Orchestration"]
        META --> ADAPT{"Source Adapter Router"}
        ADAPT -->|HTTP Range| PGDA_A["PGDA Adapter"]
        ADAPT -->|REST / HTTP| ODE_A["ODE Adapter"]
        ADAPT -->|Direct HTTPS| LROC_A["LROC Archive Adapter"]
        ADAPT -->|HTTPS / FTP| NAIF_A["NAIF SPICE Adapter"]
        
        PGDA_A & ODE_A & LROC_A & NAIF_A --> STREAM["Resumable Chunked Streamer<br/>(HTTP Range, 4MB Chunks)"]
    end
    
    subgraph Verification_Phase ["3. Integrity & Atomic Staging"]
        STREAM --> TMP[".download.tmp File<br/>(Quarantined Staging)"]
        STREAM --> HASH["Incremental SHA-256 Digest"]
        
        TMP & HASH --> AUDIT{"Integrity Check"}
        AUDIT -->|Mismatch| DROP["Purge Temp File & Log Error"]
        AUDIT -->|Pass| ATOMIC["Atomic Rename to raw/ Store"]
        ATOMIC --> LOG["Append to acquisition_audit.jsonl"]
        ATOMIC --> REG["Register in Product Manifest"]
    end
```

---

### 2. NASA Source Ecosystem & Protocols

Aurora interfaces with five distinct NASA scientific repositories, each presenting distinct access protocols:

| Repository | Host Institution | Data Products Held | Access Protocol | Key Characteristics & Constraints |
| :--- | :--- | :--- | :--- | :--- |
| **GSFC PGDA** | NASA Goddard Space Flight Center | LOLA Products 90, 81, 78, 69, 104 | Direct HTTP/HTTPS Directory Listing | Fast, high-bandwidth server; static directory structure; supports HTTP `HEAD` and `Range`; no query API. |
| **Lunar ODE** | Washington University in St. Louis (PDS Geosciences) | LRO Cross-Instrument Products, LOLA, LROC, Diviner | REST API (ODE REST v2.0) | Rich spatial (bounding box / polygon) and product filtering; returns XML/JSON product metadata and direct download URLs. |
| **LROC Archive** | Arizona State University / NASA PDS | LROC NAC Stereo DTMs, RDRs, EDRs | HTTPS Direct Object Storage / WMS | High-resolution DEMs; large files ($1\text{--}10\text{ GB}$); strict rate-limiting policies. |
| **NAIF SPICE** | NASA Jet Propulsion Laboratory (JPL) | Generic Kernels (LSK, PCK, SPK), LRO Mission Kernels | HTTPS / FTP Directory Structure | Static versioned files; definitive astrodynamic ephemeris; immutable releases. |
| **PDS Cartography & Imaging (IMG)** | USGS Astrogeology Science Center | PDS4 Labels, ISIS Cubes, Mosaic Products | HTTPS / WebDAV | Authoritative PDS4 metadata repository and detached label sources. |

---

### 3. Source Discovery vs. Payload Retrieval

To preserve computational bandwidth and prevent inadvertent multi-gigabyte downloads during routine testing or CI runs, source discovery is architecturally distinct from payload ingestion:

#### 3.1 Discovery Phase (`discover`)
- **Objective**: Identify candidate products matching a spatial region of interest (ROI), nominal resolution, and instrument type without pulling raster arrays.
- **Mechanism**:
  - For **LROC NAC DTMs**: Query the Lunar ODE REST API using bounding box coordinates:
    ```http
    GET https://oderest.rsl.wustl.edu/live2/?target=moon&query=product&pt=DTM&latmin=-90&latmax=-80&lonmin=-180&lonmax=180&output=json
    ```
  - For **Product 104 (LOLA/LROC SDEM)**: Query GSFC PGDA and Lunar ODE for high-resolution 5 m shape-from-shading DTMs covering selected Artemis candidate regions (e.g. Connecting Ridge, Shackleton, de Gerlache).
  - For **Product 78 (LOLA Site DEM Suites)**: Inspect GSFC PGDA directory indexes for site-specific 20 m polar DEM suites for targeted landing sites (Faustini, Malapert, Shackleton).
  - For **LOLA Regional Products (Product 90)**: Consult internal curated index manifests compiled from GSFC PGDA directory audits (matching required latitude bands, e.g., `80S` or `60S`).
  - For **NAIF SPICE Kernels**: Read kernel directory manifests (`https://naif.jpl.nasa.gov/pub/naif/generic_kernels/`) and match candidate kernel filenames.
- **Output**: An immutable `ProductMetadataRecord` containing:
  - Canonical `product_id` and `source_url`.
  - Authoritative byte size (from HTTP `Content-Length` or PDS label).
  - Authoritative checksum (MD5 or SHA-256) where available.
  - Coordinate reference system (`horizontal_crs`, `datum`).
  - Spatial bounding footprint and pixel resolution.

#### 3.2 Acquisition Phase (`acquire`)
- **Objective**: Stream the verified binary payload to local or cloud quarantine storage.
- **Trigger**: Explicit invocation by data-management scripts (e.g., `scripts/acquire_nasa_lunar_data.py`) following formal authorization under **Gate G2 (Data Governance and Acquisition Approval)**. Never triggered implicitly by horizon calculation requests.

---

### 4. Source Adapter Interface Design

The subsystem defines a universal `SourceAdapter` protocol in Python, implemented by specialized archive adapters:

```python
from typing import Protocol, BinaryIO
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class ProductMetadataRecord:
    product_id: str
    source_url: str
    byte_size: int
    expected_sha256: str | None
    crs_wkt: str
    resolution_m: float
    bounds: tuple[float, float, float, float]  # min_lat, max_lat, min_lon, max_lon

@dataclass(frozen=True)
class AcquisitionReceipt:
    product_id: str
    local_path: Path
    actual_byte_size: int
    actual_sha256: str
    download_duration_s: float
    resumed: bool

class SourceAdapter(Protocol):
    """Universal protocol for external scientific data acquisition."""

    def discover(self, roi_bounds: tuple[float, float, float, float]) -> list[ProductMetadataRecord]:
        """Query external catalog for available products matching spatial bounds."""
        ...

    def fetch_metadata(self, product_url: str) -> ProductMetadataRecord:
        """Retrieve authoritative metadata, byte size, and headers without payload."""
        ...

    def acquire_payload(
        self,
        metadata: ProductMetadataRecord,
        destination_dir: Path,
        progress_callback: callable | None = None,
    ) -> AcquisitionReceipt:
        """Stream payload with resumable HTTP range handling and cryptographic verification."""
        ...
```

#### 4.1 Implemented Adapters
1. **`PgdaHttpAdapter`**: Connects to `pgda.gsfc.nasa.gov`. Uses HTTP `HEAD` to inspect file availability and `Content-Length`. Implements range streaming for controlled DEM rasters (`LDEM_80S_80MPP_ADJ.TIF`).
2. **`OdeRestAdapter`**: Interfaces with Washington University Lunar ODE REST endpoints. Parses XML/JSON query responses, extracting direct PDS archive URLs.
3. **`LrocHttpAdapter`**: Interacts with the ASU LROC DTM repository, downloading GeoTIFF and detached PDS labels.
4. **`NaifSpiceAdapter`**: Fetches binary (`.bpc`, `.bsp`) and text (`.tls`, `.tf`) kernels from NAIF JPL servers with strict version pinning.

---

### 5. Download Orchestration, Resumption & Resilience

#### 5.1 Chunked Streaming & Memory Bounding
Scientific DEM files range from $386\text{ MB}$ to over $1.0\text{ GB}$. The acquisition engine streams data in fixed **$4\text{ MiB}$ chunks** (`4,194,304 bytes`), ensuring resident memory consumption remains bounded under $20\text{ MiB}$ regardless of file size.

#### 5.2 Resumable Downloads via HTTP `Range`
Network interruptions over multi-gigabyte transfers are mitigated using HTTP RFC 7233 range requests:
1. When downloading `filename.ext`, the adapter creates `filename.ext.download.tmp`.
2. If interrupted, the adapter inspects the existing byte length of `.tmp`:
   $$S_{\text{existing}} = \text{os.path.getsize}(\text{path})$$
3. If $S_{\text{existing}} < S_{\text{expected}}$, the adapter issues:
   ```http
   Range: bytes=S_existing-
   ```
4. If the server returns `HTTP 206 Partial Content`, the stream appends to the `.tmp` file.
5. If the server does not support ranges (returns `HTTP 200 OK`), the file is restarted from byte 0.

#### 5.3 Retry Policy & Polite Crawling
- **Backoff Strategy**: Exponential backoff with full jitter:
  $$t_{\text{wait}} = \min(t_{\text{max}}, t_{\text{base}} \times 2^{\text{attempt}}) + \text{uniform}(0, t_{\text{jitter}})$$
  Where $t_{\text{base}} = 1.0\text{ s}$, $t_{\text{max}} = 30.0\text{ s}$, and max retries $= 5$.
- **HTTP Status Handling**:
  - `429 Too Many Requests` & `503 Service Unavailable`: Trigger backoff and honor `Retry-After` headers.
  - `404 Not Found` & `403 Forbidden`: Fail immediately without retry (fail-closed).
- **Concurrency Rate Limiting**: NASA servers enforce polite crawling. Aurora limits concurrent requests to **maximum 2 parallel transfers** per domain, with a mandatory $\ge 1.0\text{ s}$ delay between consecutive metadata discovery queries.

---

### 6. Integrity Verification & Atomic Staging

To prevent partially downloaded, corrupted, or tampered rasters from being processed by downstream scientific modules, a strict three-tier verification protocol is enforced:

```mermaid
stateDiagram-v2
    [*] --> Discovered: Metadata Fetched
    Discovered --> Staging: Begin Range Stream
    Staging --> StagedTmp: Stream Complete
    
    state StagedTmp {
        [*] --> CheckByteLength
        CheckByteLength --> CheckSha256: Size Matches Content-Length
        CheckByteLength --> Failed: Size Mismatch
        CheckSha256 --> Verified: Digest Matches Metadata
        CheckSha256 --> Failed: Digest Mismatch
    }
    
    StagedTmp --> Failed: Integrity Check Failed
    Failed --> [*]: Delete .tmp & Log Error
    
    StagedTmp --> Committed: Atomic Rename (Move to raw/)
    Committed --> [*]: Append to Manifest & Audit Log
```

1. **Size Verification**: The total bytes written to `.tmp` must match the server's `Content-Length` header byte-for-byte.
2. **Incremental SHA-256 Digest**: The SHA-256 hash is computed on-the-fly during streaming. When complete, the digest is checked against:
   - The authoritative hash from the PDS label or PGDA catalogue.
   - If no upstream hash exists, the computed hash is permanently pinned in the Aurora dataset manifest as the reference hash for all subsequent runs.
3. **Atomic Commit**:
   - The verified `.tmp` file is moved to its destination path using an atomic rename operation (`os.replace` on POSIX / Windows).
   - This guarantees that consumers never observe a partial or unverified file.

---

### 7. Acquisition Audit Logging

Every network operation generates an immutable audit record appended to `data/manifests/acquisition_audit.jsonl`:

```json
{
  "timestamp_utc": "2026-11-11T01:45:00Z",
  "product_id": "LDEM_80S_80MPP_ADJ",
  "source_url": "https://pgda.gsfc.nasa.gov/data/LOLA_20mpp/LDEM_80S_80MPP_ADJ.TIF",
  "http_status": 200,
  "bytes_transferred": 189158392,
  "sha256": "3a8f...b29c",
  "elapsed_seconds": 34.2,
  "client_version": "aurora-ingest-0.1.0",
  "resumed": false,
  "status": "VERIFIED_COMMITTED"
}
```

This log provides full forensic traceability for scientific auditing, mission verification, and dataset governance.

