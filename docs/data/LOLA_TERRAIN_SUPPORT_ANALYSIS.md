# Site01 terrain-support analysis

## Decision

The 6 km radius is **not** a scientifically complete horizon-search distance. It is an initial, geometry-constrained **near-field support radius** for Site01. Full Sun/Earth terrain visibility requires a coarser, independently accepted regional/far-field DEM.

This corrects the earlier shorthand in `INITIAL_STUDY_REGION.md`: a Site01-only simulation must report `near_field_complete_to_m=6000`, `far_field_coverage=missing`, and must not report an unqualified total terrain horizon or visibility result.

## Evidence

In the [Barker et al. 2021 NASA manuscript](https://ntrs.nasa.gov/api/citations/20205009660/downloads/Mike%20Barker_%20Paper_%20Improved%20Lola.pdf), the published Site01 illumination calculation used 5 m terrain below 5 km, 80 m terrain from 5–100 km, and 240 m terrain beyond that; sight lines were 0.5 degrees apart. It describes the near field as commonly roughly 100 m (but tens of metres to about 1 km) and the far field as roughly 50–200 km. That method is source evidence that Site01 cannot independently establish a complete far-field horizon.

## Geometry

For spherical-body radius `R`, observer radius `r_o = R + h_o`, terrain radius `r_t = R + z_t`, and central angular separation `gamma = s/R`, the radial-plane apparent elevation is:

`e(s) = atan2(r_t cos(gamma) - r_o, r_t sin(gamma))`.

For each azimuth, the terrain horizon is the maximum valid `e(s)` over all sampled terrain. With equal observer/terrain height and small `s`, curvature alone contributes about `-s/(2R)` radians. It therefore suppresses level distant terrain but cannot prove a distant ridge irrelevant: a sufficiently elevated rim can still exceed the current skyline. Required radius depends on the observer height, ridge height, local topography, target elevation, and desired angular error—there is no universal threshold.

## Initial experimental design — not yet executed

| Item | Design |
|---|---|
| Inputs | verified Site01 LDEM, valid-data mask, LDEC, total-Z uncertainty, fixed local frame and radial body model |
| Sites | published ROI centroids plus stratified points by slope/return density; heights 1 m and 5 m |
| Radii | 1, 2, 4, and 6 km where every ray retains valid coverage |
| Azimuth resolution | 0.5° baseline, then 0.25° convergence subset |
| Metric | per-azimuth delta elevation between consecutive radii; max/median/95th percentile; azimuth of maximum; resulting Sun/Earth disk-event time changes |
| Unknowns | any ray touching nodata/edge is excluded from comparison and makes that site's radius incomplete; never fill terrain |
| Acceptance evidence | only after a regional reference is available: compare Site01+far-field versus far-field baseline, document whether omitted terrain changes horizon/event metrics at the stated tolerance |

Accepting 6 km for *near-field processing* only requires geometry/coverage validation. Accepting it as a complete horizon requires a regional reference experiment and an explicit mission angular/timing tolerance; neither currently exists.

## Consequence for study region

The central 4 × 4 km core is geometrically suitable for a 6 km near-field buffer within the 16 km square. It is not yet a scientifically endorsed landing subset, and it cannot support a full-horizon claim without the deferred regional DEM layer.
