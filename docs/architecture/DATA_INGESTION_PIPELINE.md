# Data ingestion pipeline

```mermaid
flowchart LR
 A[NASA / JPL / PDS catalogue] --> B[Inspect metadata, licence, size, CRS, uncertainty]
 B --> C{Approved and subset justified?}
 C -- no --> D[Decision log]
 C -- yes --> E[Download to immutable raw store]
 E --> F[Checksum and manifest]
 F --> G[CRS / units / coverage validation]
 G --> H[Normalized or derived products]
 H --> I[Dataset catalogue + provenance]
 I --> J[Scientific adapters]
```

No download proceeds until a product-specific entry includes file size, coverage, checksum plan, storage location, and consuming module.
