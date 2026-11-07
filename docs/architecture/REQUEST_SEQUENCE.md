# Simulator request sequence

```mermaid
sequenceDiagram
 participant U as User
 participant W as Web client
 participant A as API
 participant E as Ephemeris adapter
 participant T as Terrain adapter
 participant M as Mission engine
 U->>W: Coordinate, UTC, mission
 W->>A: POST simulation
 A->>A: Validate units/time
 A->>E: Position time series
 A->>T: DEM + horizon
 E-->>A: celestial geometry
 T-->>A: terrain metrics
 A->>M: physical metrics + uncertainty
 M-->>A: constraints, score, explanations
 A-->>W: result + provenance
 W-->>U: comparison / limitations
```
