# Scientific calculation pipeline

```mermaid
flowchart TD
 A[Coordinate, UTC, mission] --> B[Validate units and coverage]
 B --> C[UTC to ET through configured SPICE]
 C --> D[Sun and Earth state in body-fixed frame]
 B --> E[Load verified DEM]
 D --> F[Transform to local ENU]
 E --> G[Curvature-aware terrain horizon]
 F --> H[Disk / horizon visibility]
 G --> H
 H --> I[Illumination and communication windows]
 E --> J[Terrain scales: footprint / ellipse / context]
 I --> K[Uncertainty and provenance]
 J --> K
 K --> L[Hard constraints then preferences]
 L --> M[Explained simulation result]
```

The current implementation stops after validation and reports unavailable physical capabilities until data are configured.
