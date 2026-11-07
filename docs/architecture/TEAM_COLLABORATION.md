# Team collaboration

```mermaid
flowchart TD
 S[Scientific specification + contracts] --> D1[Developer 1: data & ephemeris]
 S --> D2[Developer 2: terrain & scientific simulation]
 S --> D3[Developer 3: app & mission intelligence]
 D1 --> I[Integration tests and PR review]
 D2 --> I
 D3 --> I
 I --> M[Stable main]
```

Contract changes require a decision-log entry and review before dependent modules merge.
