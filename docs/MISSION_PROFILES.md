# Mission profiles

Profiles are configuration templates, not assertions about a real vehicle.

| ID | Focus | Hard constraints (to be team-configured) | Preferences |
|---|---|---|---|
| `solar_rover` | mobility and recurring energy | maximum footprint/route slope; maximum dark interval; required energy inputs | sunlight continuity, communication, roughness |
| `short_lander` | local touchdown and short operations | footprint/ellipse slope; mission duration | illumination, Earth geometry, relief |
| `polar_lander` | survival over long polar operation | darkness/thermal survival and energy configuration | stable illumination, communication outage |
| `science_resource` | target access with safety | data coverage and safety limits | science layers, illumination, communication |

Numeric thresholds and weights are intentionally absent until vehicle requirements are supplied and reviewed. Profiles must expose exclusions and trade-offs separately.
