# Mission scoring and uncertainty flow

```mermaid
flowchart TD
 A[Physical measurements] --> B[Data coverage / uncertainty checks]
 B --> C{Mandatory constraints pass?}
 C -- no --> D[Infeasible with reasons]
 C -- yes --> E[Normalize independent preferences]
 E --> F[Configured mission weights]
 F --> G[Detect correlated inputs]
 G --> H[Score + sensitivity / ensemble summary]
 H --> I[Evidence, warnings, trade-offs]
```

The score is a configurable decision aid, not a probability of success or confidence interval.
