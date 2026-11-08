# Parameter catalogue and gap analysis

| Parameter | Definition / unit | Source & method | Status / verification |
|---|---|---|---|
| Site coordinate | planetocentric deg, height m | user input in `MOON_ME` | Input validation implemented; pole tests pending. |
| UTC epoch | ISO 8601 UTC instant (`Z`/`+00:00`) | client local/IANA selection → UTC request → SPICE ET | UTC input validation implemented; ET reference test pending. Local display timezone is a planner preference, not lunar metadata. |
| Sun/Earth azimuth/elevation | local ENU direction, deg | SPICE state + local frame | Requires kernels; compare to independently configured Horizons. |
| Disk visible fraction | fraction [0,1] | disk/terrain-horizon intersection | Requires DEM and angular radii; analytic edge tests pending. |
| Illumination windows | time and duration | time-series aggregation | Requires ephemeris, DEM, sampling sensitivity test. |
| Communication geometry | geometric/terrain/antenna states | Earth visibility + configured elevation mask | RF feasibility deliberately excluded without hardware/link inputs. |
| Slope/roughness/relief | deg / m statistics | DEM at footprint, ellipse, context scales | Requires a declared product/resolution; no boulder inference from DEM. |
| Power potential | W/Wh | `A*eta*I*max(0, cos(theta))` | Requires array geometry, efficiency, losses, load/storage. |
| Suitability | unitless configured score | hard constraints then documented preferences | Cannot mean success probability; weights require team approval. |
| Uncertainty | term/unit/distribution | DEM, interpolation, timestep, mission inputs | Dataset-specific values required; quality label is not a CI. |

Key gaps: planetary shape/datum choice for local frame; kernel set/version; DEM selection/coverage; terrain ray sampling; panel/antenna/thermal hardware; a reference scenario. These block physical output, not input validation.
