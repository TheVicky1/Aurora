# Terrain coverage semantics

Coverage is a data-availability state, not a terrain or horizon conclusion.

| State | Meaning |
|---|---|
| `COMPLETE` | Validation has no fatal error and the caller has explicitly established required support availability. |
| `PARTIAL` | Validation has no fatal error, but required support is explicitly unavailable for some requested extent. |
| `UNKNOWN` | Validation has no fatal error, but support availability was not established. |
| `INVALID` | A fatal validation finding exists; no coverage conclusion may be used. |

`NaN` designated as nodata is a gap. It never implies flat, clear, illuminated, or communications-visible terrain. These states are intentionally independent of all future horizon, illumination, and communications algorithms.
