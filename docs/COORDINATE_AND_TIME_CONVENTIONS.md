# Coordinate and time conventions

| Item | Required convention | Guardrail |
|---|---|---|
| Lunar site | planetocentric latitude, positive-east longitude, degrees | API rejects latitude outside [-90, 90] and longitude outside [-180, 180]. |
| Body-fixed frame | `MOON_ME`, version tied to loaded SPICE frame kernel | Do not mix with `IAU_MOON` without an explicit transform/version record. |
| Local frame | East-North-Up at observer position | Define East/North numerically from the chosen body model and test poles. |
| Terrain | source CRS retained; explicit transformation to body-fixed/local ENU | Never assume a GeoTIFF CRS. |
| Time input | offset-aware ISO 8601 | Naive timestamps are rejected. |
| Computation epoch | UTC input recorded; convert to SPICE ET only inside adapter | Store both input UTC and conversion/kernel context. |
| Angles | degrees in request/response, radians only within documented calculations | Label every serialized field. |
| Length | metres internally; ephemeris distance explicitly kilometres in `CelestialPosition` | No implicit conversion. |

Kernel-pool state must be explicit and scoped. A simulation records the kernel manifest checksums and frame/kernel versions that generated it.
