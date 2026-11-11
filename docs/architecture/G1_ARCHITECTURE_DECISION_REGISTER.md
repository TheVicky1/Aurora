# AURORA — GATE G1 ARCHITECTURE DECISION REGISTER
## Formal Record of System Architectural Decisions, Trade-Off Analyses & Project Owner Review Interface

### 1. Register Overview & Governance

This document records all foundational architectural decisions governing Gate G1 (Coordinate, Datum, Data Ingestion, SPICE & Multi-Scale Terrain Architecture).

In accordance with strict project governance:
- **No decision is marked ACCEPTED on behalf of the Project Owner.**
- All proposed architectural directions are classified as **`PROPOSED`**, **`CONDITIONAL`**, **`DEFERRED`**, or **`UNRESOLVED`** for formal Project Owner review and sign-off.
- The sole exception is Decision **G1-10**, which records the inherited Gate G0 constraint excluding Product 78 clone files from current ingestion and uncertainty propagation while deferring reconsideration pending methodology evidence.
- All gate references and responsibilities conform strictly to the authoritative Milestone M3 roadmap (G0 through G7).

```mermaid
flowchart TD
    subgraph Status_Legend ["Decision Status Categories"]
        P["PROPOSED<br/>(Architecturally Recommended; Awaiting Owner Approval)"]
        C["CONDITIONAL<br/>(Approved Pending Empirical Test Validation)"]
        D["DEFERRED<br/>(Scheduled for Future Milestone or Gate)"]
        A["ACCEPTED<br/>(Formally Approved by Project Owner)"]
        R["REJECTED<br/>(Formally Rejected by Project Owner)"]
    end
```

---

### 2. Architectural Decision Register

---

#### Decision G1-01: Seven-Tier Storage Hierarchy & Content-Addressable Quarantine
- **Status**: **`PROPOSED`**
- **Decision Statement**: Adopt a strict seven-tier storage hierarchy (`raw`, `snapshots`, `normalized`, `derived`, `runtime`, `manifests`, `scratch`) utilizing content-addressable SHA-256 storage keys and quarantine boundaries.
- **Context**: Large scientific DEMs and binary SPICE kernels cannot be committed to Git under repository policies. Local development and future cloud deployments require a unified, reproducible storage pattern.
- **Options Considered**:
  1. *Flat Local Folder*: Store all files in a single unversioned `data/` directory.
  2. *Direct S3/GCS Cloud Streaming*: Stream rasters over HTTP without local persistent storage.
  3. *Seven-Tier Content-Addressable Hierarchy (Recommended)*: Distinguishes immutable raw NASA downloads from preprocessed COGs, runtime caches, and ephemeral scratch buffers.
- **Reasoning**: Eliminates raster corruption, enforces Git data quarantine ($< 1\text{ MB}$ check), and enables deterministic content-hash verification.
- **Trade-offs**: Slightly higher initial disk footprint for normalized COG intermediate caches.
- **Dependencies**: Subsystem B (`DATA_STORAGE_AND_VERSIONING_DESIGN.md`).
- **Risks**: Disk exhaustion during large multi-tile batch processing. Mitigated by automated 24-hour scratch TTL and derived cache quotas.
- **Validation Required**: Verification of directory auto-creation, permissions, and `scripts/check_repository_policy.py` compliance in Gate G2.

---

#### Decision G1-02: Heterogeneous Source Adapters with Resumable HTTP Range Streaming
- **Status**: **`PROPOSED`**
- **Decision Statement**: Implement distinct source adapters (`PgdaHttpAdapter`, `OdeRestAdapter`, `LrocHttpAdapter`, `NaifSpiceAdapter`) with $4\text{ MiB}$ chunked streaming, HTTP `Range` resumption, exponential backoff, and polite crawl rate limits.
- **Context**: External NASA archives (PGDA, ODE, ASU LROC, NAIF) utilize wildly different APIs, directory structures, and throttling behaviors. Network interruptions during multi-gigabyte DEM downloads cause corrupted files if transfers cannot resume.
- **Options Considered**:
  1. *Generic Wget / Curl Scripts*: Shell out to external CLI downloaders.
  2. *Monolithic Ingestion Script*: Hardcode single download logic for all sources.
  3. *Universal SourceAdapter Protocol with Resumable Streaming (Recommended)*: Typed Python adapters with RFC 7233 byte-range resumption.
- **Reasoning**: Decouples API discovery from binary streaming, guarantees memory usage $< 20\text{ MiB}$ via chunking, and eliminates corrupted partial files via atomic rename staging.
- **Dependencies**: Subsystem A (`DATA_ACQUISITION_ARCHITECTURE.md`).
- **Validation Required**: Live network test suite simulating partial transfer resumption against PGDA and ODE in Gate G2.

---

#### Decision G1-03: Decoupling of Observer Mast Height ($h_{\text{mast}}$), Measurement Direction & Signed Terrain Elevation ($h_{\text{terrain}}$)
- **Status**: **`PROPOSED`** (Carries Forward G0 Decision A)
- **Decision Statement**: Split the spatial vertical dimension into two distinct quantities: non-negative observer mast height measured along the **local radial outward zenith direction** ($\hat{u}_{\text{Zenith}}$, $h_{\text{mast}} \ge 0.0\text{ m}$) and signed terrain elevation relative to the concentric lunar reference sphere ($h_{\text{terrain}} \in \mathbb{R}$). Physical radial distances ($r_{\text{terrain}} = R_{\text{ref}} + h_{\text{terrain}} > 0$ and $r_{\text{obs}} = r_{\text{terrain}} + h_{\text{mast}} > 0$) must remain strictly positive, verified from geometry and input raster metadata without any assumed global minimum elevation.
- **Context**: In M1–M2.5, `LunarCoordinate.height_m` enforced `ge=0.0`. Real lunar topography includes negative signed elevations below the $1,737,400.0\text{ m}$ datum sphere. Furthermore, on sloped terrain ($\beta > 0$), a leveled radial mast ($\hat{u}_{\text{Zenith}}$) differs trigonometrically from an unleveled mast normal to local terrain slope ($\hat{n}_{\text{surface}}$).
- **Options Considered**:
  1. *Retain `height_m >= 0` with Arbitrary Vertical Offset*: Add a constant positive offset to all lunar elevations.
  2. *Terrain-Normal Mast Alignment in M3*: Couple mast height directly to local raster gradient slopes before terrain ingestion is validated.
  3. *Explicit Radial-Zenith Mast Separation and Signed Datum Elevation (Recommended)*: Measure $h_{\text{mast}} \ge 0$ along local radial zenith ($\hat{u}_{\text{Zenith}}$) matching leveled lander sensors and `HorizonEngine`, while deferring sloped vehicle attitude coupling to Milestone M4.
- **Reasoning**: Option 1 introduces non-standard coordinate confusion and falsifies ray-marching geometry. Option 2 introduces circular slope-dependency in M3 before terrain stability modeling begins. Option 3 preserves mathematical clarity, honors G0 requirements, and removes all global elevation lower-bound assumptions.
- **Dependencies**: Subsystem C (`LUNAR_COORDINATE_AND_DATUM_ARCHITECTURE.md`).
- **Validation Required**: Verification of negative signed elevation handling and radial positivity checks against actual raster metadata in Gate G3.

---

#### Decision G1-04: Removal of Arbitrary Global Elevation Bounds from Domain Contracts
- **Status**: **`PROPOSED`**
- **Decision Statement**: Reject hardcoding arbitrary synthetic elevation limits (such as $[-9500, +11000]\text{ m}$) in domain schemas; derive validation bounds strictly from ingested raster metadata.
- **Context**: Premature engineering models often enforce hardcoded elevation bounds that either arbitrarily reject valid topographic extremes or mask nodata corruption.
- **Options Considered**:
  1. *Hardcoded Bounds $[-9500, +11000]\text{ m}$*: Restrict elevations in Pydantic models.
  2. *Unbounded Float (`float`)*: Allow any finite float.
  3. *Metadata-Derived Runtime Validation Bounds (Recommended)*: Pydantic enforces finite numbers; dataset ingestion enforces raster-specific min/max bounds.
- **Reasoning**: Prevents artificial schema constraints while catching true corruption during raster ingestion validation.
- **Dependencies**: Subsystem C (`LUNAR_COORDINATE_AND_DATUM_ARCHITECTURE.md`).
- **Validation Required**: Ingestion bounds derivation tests against LOLA Product 90 metadata in Gate G3.

---

#### Decision G1-05: Provisional Custom Lunar Polar Stereographic Projected CRS (`Lunar_Polar_Stereographic_South_Pole`)
- **Status**: **`PROPOSED`** (Exact WKT2/PROJ Definition Marked **`PROVISIONAL`** Pending Gate G3 Validation)
- **Decision Statement**: Reject terrestrial EPSG identifiers (e.g., EPSG:3032) and establish a custom Lunar Polar Stereographic Coordinate Reference System architecture (`Lunar_Polar_Stereographic_South_Pole`, $R_{\text{ref}} = 1,737,400.0\text{ m}$, $\phi_0 = -90.0^\circ$, $\lambda_0 = 0.0^\circ$). Use Polar Stereographic Variant A ($k_0 = 1.0$ at pole) for pole-scaled rasters and Variant B where an off-pole standard parallel ($\phi_{\text{ts}}$) is explicitly specified. Designate the exact WKT2 and PROJ string definitions strictly **`PROVISIONAL`** until validated numerically and against authoritative NASA raster geotransforms and PDS labels in Gate G3.
- **Context**: Earth EPSG codes (like EPSG:3032) impose WGS 84 terrestrial ellipsoid parameters that are invalid for the Moon. Furthermore, PROJ documents Polar Stereographic Variant A ($\phi_0, k_0$) and Variant B ($\phi_{\text{ts}}$) as distinct parameterizations; specifying conflicting `+lat_ts=-90` and `+k=1` parameters simultaneously is invalid, and real NASA GeoTIFF headers and PDS3 labels remain the binding control for spatial coordinates.
- **Options Considered**:
  1. *Earth EPSG:3032 Variant*: Use Earth Antarctic code. (Rejected: scientifically invalid).
  2. *Fixed Unverified Variant B WKT2 at $-90^\circ$*: Assume Variant B parameterization without NASA control verification. (Rejected: parameter mismatch risk).
  3. *Provisional Custom Lunar Polar Stereographic Architecture Validated Against NASA Metadata (Recommended)*: Adopt custom lunar CRS architecture (Variant A at pole / Variant B off-pole), subject to Gate G3 numerical round-trip and control-point verification against actual NASA GeoTIFFs and PDS labels.
- **Reasoning**: Eliminates Earth CRS contamination, resolves PROJ Variant A/B parameterization rigor, and binds final WKT2/PROJ locking to empirical verification against authoritative NASA product metadata.
- **Dependencies**: Subsystem C (`LUNAR_COORDINATE_AND_DATUM_ARCHITECTURE.md`).
- **Validation Required**: Numerical forward/inverse round-trip tests ($< 1.0 \times 10^{-9\circ}$) AND Ground Control Point (GCP) coordinate reproduction directly against NASA LOLA (Products 90/81/78/104) and LROC NAC DTM metadata in Gate G3.

---

#### Decision G1-06: Cross-Platform Process-Isolated CSPICE / SpiceyPy Subsystem
- **Status**: **`PROPOSED`**
- **Decision Statement**: Replace the dormant POSIX-only ephemeris runner with a cross-platform (Windows, Linux, macOS) CSPICE/SpiceyPy subsystem running in isolated worker processes.
- **Context**: Existing D1-02 ephemeris code contained POSIX-specific system calls (`O_NOFOLLOW`, UID checks) causing 153 skipped tests on Windows. Furthermore, CSPICE's internal C kernel pool uses global static memory, making multi-threaded execution inherently unsafe.
- **Options Considered**:
  1. *Retain POSIX-Only Architecture*: Restrict SPICE calculations to Linux production containers.
  2. *Thread Mutex around CSPICE*: Use a global threading lock around all SpiceyPy calls.
  3. *Multi-Process Worker Pool (Recommended)*: Standard Python `ProcessPoolExecutor` with pre-loaded kernel pools in dedicated worker memory.
- **Reasoning**: Enables native Windows development, prevents CSPICE global state thread collision, and delivers high-performance parallel candidate evaluation.
- **Trade-offs**: Slightly higher baseline RAM overhead (worker process duplication, $\sim 30\text{ MB}$ per process).
- **Dependencies**: Subsystem D (`SPICE_INTEGRATION_ARCHITECTURE.md`).
- **Validation Required**: Cross-platform unit tests executing identical SPICE queries on Windows and Linux in Gate G4.

---

#### Decision G1-07: Candidate DE421 Astrodynamics Kernel Baseline (Subject to Gate G4 Approval)
- **Status**: **`PROPOSED`**
- **Decision Statement**: Designate the DE421 kernel set (`naif0012.tls`, `moon_080317.tf`, `moon_pa_de421_1900-2050.bpc`, `de421.bsp`) as a **candidate kernel baseline**, deferring final baseline approval to empirical coverage and Horizons validation across the 2026–2035 Artemis window in Gate G4.
- **Context**: A downloaded and version-pinned kernel set is not automatically a validated compatible baseline for Aurora's multi-year polar mission requirements. Binary PCK and SPK ephemeris coverage must be verified across 2026–2035.
- **Options Considered**:
  1. *Pre-Approve DE421 as Final Production Baseline*: Declare DE421 approved based on G0 research. (Rejected: premature).
  2. *Dynamic Kernel Selection*: Allow caller to specify arbitrary kernel files. (Rejected: breaks reproducibility).
  3. *Candidate Baseline with Formal Gate G4 Verification Protocol (Recommended)*: Verify coverage and accuracy against JPL Horizons before locking production baseline.
- **Reasoning**: Preserves scientific rigor by requiring empirical verification of ephemeris continuity before final baseline approval.
- **Dependencies**: Subsystem D (`SPICE_INTEGRATION_ARCHITECTURE.md`).
- **Validation Required**: Ephemeris continuity checks and Horizons comparison across 2026–2035 in Gate G4.

---

#### Decision G1-08: Concentric Three-Tier Topography Architecture Incorporating Products 104 and 78
- **Status**: **`PROPOSED`**
- **Decision Statement**: Implement a concentric three-tier topography engine properly allocating all G0-approved sources: Tier 1 Near-Field ($0\text{--}5\text{ km}$; LROC NAC DTMs, Product 104 SDEM, Product 81), Tier 2 Regional ($5\text{--}25\text{ km}$; Product 90 `80S_40M`, Product 78 site suites), and Tier 3 Far-Field ($25\text{--}120\text{ km}$; Product 90 `60S_120M`). Explicitly distinguish nominal pixel spacing from physical resolving power.
- **Context**: Product 104 (5 m shape-from-shading SDEM for Artemis candidate regions) and Product 78 (20 m site-specific LOLA suites) provide high-density topography that must be utilized where available. Furthermore, nominal pixel spacing ($5\text{ m}$) does not equal independent resolving power due to laser spot spacing and interpolation.
- **Options Considered**:
  1. *Uniform Single-Resolution Grid*: Resample entire $120\text{ km}$ to $5\text{ m}$. (Rejected: computational explosion).
  2. *Omit Products 104 and 78*: Rely only on Product 81 and 90. (Rejected: loses valuable Artemis region DTMs).
  3. *Concentric Three-Tier Model with Explicit Product Allocation (Recommended)*: Prioritizes Product 104 / NAC DTMs for candidate regions, falling back gracefully to regional baselines.
- **Reasoning**: Maximizes topographic fidelity in high-priority candidate regions while maintaining bounded computation.
- **Dependencies**: Subsystem E (`TERRAIN_MULTI_SCALE_ARCHITECTURE.md`).
- **Validation Required**: Multi-source resolution and fallback validation tests in Gate G3.

---

#### Decision G1-09: Annular Cosine Transition Blending for Grid Seam Harmonization (Gate G3)
- **Status**: **`CONDITIONAL`** (Pending Gate G3 Validation)
- **Decision Statement**: Apply an annular cosine weighting taper across a transition margin of width $\delta = 200\text{ m}$ at tier boundaries ($r = 5\text{ km}$ and $r = 25\text{ km}$) to enforce continuous derivatives for ray-marching.
- **Context**: Elevation rasters with different resolutions and filtering characteristics exhibit small vertical step discontinuities ($\Delta z$) at tile boundaries, creating artificial horizon spikes.
- **Approval Condition**: Approved conditionally pending empirical confirmation in Gate G3 that unblended step errors are $\le 5.0\text{ m}$ and cosine blending introduces no elevation inversion artifacts.
- **Dependencies**: Subsystem E (`TERRAIN_MULTI_SCALE_ARCHITECTURE.md`).
- **Validation Required**: 6-step Gate G3 validation suite on real overlapping Product 90 tiles.

---

#### Decision G1-10: Inherited Gate G0 Constraint — Exclusion of Product 78 Clone Files Pending Methodology Resolution
- **Status**: **`ACCEPTED`** *(Inherited Gate G0 Governance Constraint; Reconsideration **DEFERRED** Pending Authoritative Methodology Evidence)*
- **Decision Statement**: Record and enforce the inherited Gate G0 constraint governing the 100 clone files associated with LOLA Product 78:
  1. Excluded from current data ingestion and uncertainty propagation.
  2. Generation methodology remains unresolved.
  3. Reconsideration is deferred pending authoritative NASA methodology evidence.
- **Context**: During Gate G0 evaluation, the exact generation methodology and mathematical basis for the Product 78 clone files could not be independently verified from authoritative NASA documentation. Gate G0 excluded them from initial ingestion and uncertainty workflows while leaving future reconsideration open if authoritative methodology evidence becomes available.
- **Reasoning**: Scientific integrity requires that error models consume only layers whose generation methodology and physical covariance are explicitly documented. Because the generation methodology of these files remains unresolved, exclusion is scoped strictly to current ingestion and uncertainty propagation with reconsideration deferred pending authoritative methodology evidence.
- **Dependencies**: Subsystem E (`TERRAIN_MULTI_SCALE_ARCHITECTURE.md`).
- **Validation Required**: None in G1 (reconsideration requires authoritative NASA methodology evidence before any future ingestion proposal).

---

#### Decision G1-11: Output-Specific Validation Tolerances for NASA JPL Horizons Comparison (Gate G4)
- **Status**: **`PROPOSED`**
- **Decision Statement**: Replace fixed arbitrary comparison tolerances with output-specific, application-justified validation tolerances against NASA JPL Horizons: Solar elevation $\le 0.005^\circ$, Azimuth/Earth angles $\le 0.010^\circ$, Earth range $\le 10.0\text{ m}$, and Ephemeris Time delta $\le 1.0 \times 10^{-4}\text{ s}$.
- **Context**: Different celestial outputs have fundamentally different sensitivities (e.g. solar grazing illumination at $1.5^\circ$ requires $\ll 0.05^\circ$ precision, while Earth range error of $10\text{ m}$ is $< 3 \times 10^{-8}$ relative error).
- **Options Considered**:
  1. *Blanket $\le 0.001^\circ$ Tolerance*: Unjustified and overly restrictive for high-latitude azimuths.
  2. *Output-Specific Physical Tolerances (Recommended)*: Derived directly from solar semi-diameter ($0.26^\circ$), antenna beamwidths, and mission illumination requirements.
- **Reasoning**: Provides a scientifically defensible validation protocol tailored to mission planning realities.
- **Dependencies**: Subsystem D (`SPICE_INTEGRATION_ARCHITECTURE.md`).
- **Validation Required**: Multi-epoch regression suite comparing SpiceyPy with JPL Horizons in Gate G4.

---

#### Decision G1-12: Preservation of M1–M2.5 Synthetic Engine as Permanent Regression Suite
- **Status**: **`PROPOSED`**
- **Decision Statement**: Retain the complete M1–M2.5 synthetic terrain provider, fixtures, and batch comparison test suite as a permanent, standalone regression harness.
- **Context**: Introducing real NASA rasters creates external dataset dependencies. Rapid CI/CD execution and developer offline workflows require fast, deterministic synthetic test fixtures that execute in seconds without network access.
- **Reasoning**: Guarantees zero regression on existing functionality, allows continuous testing without downloading gigabytes of rasters, and preserves M1–M2.5 investments.
- **Validation Required**: Core CI pipeline continuing to pass 100% of existing synthetic tests alongside new real-data tests.

---

#### Decision G1-13: LDEC as an Observation-Support Indicator, Not a Definitive Interpolation Mask
- **Status**: **`PROPOSED`** (Carries Forward G0 Finding)
- **Decision Statement**: Treat LOLA `LDEC` strictly as an observation-support indicator recording laser return counts, not as a standalone binary interpolation flag. Independent quality classifications require corroborating metadata or error rasters.
- **Context**: Previous drafts claimed cells with $\text{LDEC} = 0.0$ are classified as interpolated fallback. This is too strong; mosaic feathering across overlapping sub-fields produces non-integer values, and LDEC is an observation density metric, not a discrete boolean mask.
- **Reasoning**: Prevents premature or invalid classification of terrain pixels as unobserved based solely on non-integer or zero return counts.
- **Dependencies**: Subsystem E (`TERRAIN_MULTI_SCALE_ARCHITECTURE.md`).
- **Validation Required**: Verification of LDEC extraction and support interval generation in Gate G3.

---

#### Decision G1-14: Reaffirmation of Authoritative Milestone M3 Roadmap (G0–G7)
- **Status**: **`PROPOSED`**
- **Decision Statement**: Strictly align all architecture documentation and future task planning with the Project Owner's agreed milestone sequence: Gate G0 (Approved), Gate G1 (Active Architecture), Gate G2 (Acquisition Approval), Gate G3 (Terrain Integration), Gate G4 (SPICE & Geometry Correctness), Gate G5 (Secondary Datasets), Gate G6 (Scientific Validation), Gate G7 (Public Activation).
- **Context**: Previous drafts erroneously reassigned gate responsibilities. This decision restores the agreed governance framework.
- **Reasoning**: Enforces strict project management discipline and alignment with stakeholder expectations.
- **Dependencies**: Master Blueprint (`G1_ARCHITECTURE_OVERVIEW.md`).
- **Validation Required**: None.
