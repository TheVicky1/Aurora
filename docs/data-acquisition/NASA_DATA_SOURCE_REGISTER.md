# NASA Data Source Register: Lunar Scientific Data & Archives

**Milestone:** M3 Preparation & Architecture Blueprint  
**Subsystem:** Scientific Data Acquisition & Ingestion Pipeline  
**Classification:** Forensically Verified NASA Scientific Data Register  
**Data Policy:** Strictly NASA-Originated Data Only (Public Domain / US Government Work)

---

## 1. Executive Overview

This register documents all NASA-originated lunar datasets, archives, repositories, and data systems evaluated for ingestion into **Aurora — Lunar Landing Site Navigator**. Aurora requires multi-scale terrain elevation, high-precision ephemeris, illumination and shadow dynamics, thermal constraints, surface roughness, regolith composition, gravity anomalies, and radiation environments to model and compare candidate landing sites in the lunar south polar region ($> 80^\circ\text{S}$).

In accordance with strict project guidelines, this investigation enforces a non-negotiable data boundary: **NASA-originated data only**. Products with mixed provenance, foreign spacecraft host platforms (e.g., JAXA SELENE, ISRO Chandrayaan-1), or third-party academic origin without primary NASA instrument calibration are explicitly isolated, classified, and excluded from core ingestion.

---

## 2. NASA Archive Nodes & Access Portals

Aurora connects to three primary NASA planetary data distribution nodes:

### 2.1 NASA Planetary Geodynamics Data Archive (PGDA)
- **Host Institution:** NASA Goddard Space Flight Center (GSFC), Planetary Geology, Geophysics and Geochemistry Laboratory (Code 698).
- **Core Role:** Primary distributor of high-level processed LOLA products, polar DEM mosaics, slope maps, and illumination models.
- **Base Endpoints:**
  - **Product 78 (Targeted Site Suites):** `https://pgda.gsfc.nasa.gov/products/78` (`/data/LOLA_5mpp/`). Collection of site-specific LOLA products for individual regions of interest (`Site01`, `Site04`, `Site06`, `Site07`, `Site11`, `Site20`, `Site23`, `Site42`, `DM1`). Each site includes digital elevation models (`_ldem`), observation counts (`_ldec`), surface slopes (`_slp`), total errors (`_toterr`), and 100 files designated by NASA as "clones" (`_0001_err.tif` through `_0100_err.tif`). The statistical generation methodology of these clones is pending review and must not be assumed to represent independent Monte Carlo error realizations.
  - **Product 81 (South Pole Mosaic):** `https://pgda.gsfc.nasa.gov/products/81` (`/data/LOLA_5mpp/87S/`). A regional high-resolution mosaic covering latitudes from $87.5^\circ\text{S}$ to $90.0^\circ\text{S}$, constructed from 97 individual $20 \times 20\text{ km}$ sub-fields (Barker et al.). It fills unmeasured data voids through interpolation. Pixels with zero laser shot count (`ldec_87s_5mpp.tif` $= 0$) represent interpolated estimates and must be distinguished from directly supported laser measurements. Product 81 does not cover candidate regions located north of $87.5^\circ\text{S}$.
  - **Product 90 (Regional & Far-Field Polar DEMs):** `https://pgda.gsfc.nasa.gov/products/90` (`/data/LOLA_20mpp/`). Continuous polar elevation models at $20\text{ m}$, $30\text{ m}$, $40\text{ m}$, $60\text{ m}$, $80\text{ m}$, $120\text{ m}$, and $240\text{ m/pixel}$ extending down to $60^\circ\text{S}$ and $80^\circ\text{S}$.
  - **Product 69 (Lunar Polar Illumination Models):** `https://pgda.gsfc.nasa.gov/products/69` (`/data/MoonIllumination/`). Multi-year solar illumination visibility, Earth direct-line visibility, and binary Permanently Shadowed Region (PSR) masks ($85^\circ\text{S}$ to $90^\circ\text{S}$, $60\text{ m/pixel}$).
- **Protocol:** Unauthenticated direct HTTPS downloads.
- **Operational Discovery:** PGDA endpoints returning `_COG.TIF` or missing text README files return soft 404 HTML pages (`HTTP 200` with HTML content `<title>PGDA - Not Found</title>`). Production ingestion pipelines must validate magic bytes (`II*\x00` or `MM\x00*` for TIFF) rather than relying solely on HTTP response codes.

### 2.2 NASA Planetary Data System (PDS) Cartography and Imaging Sciences Node (IMG)
- **Host Institution:** NASA Jet Propulsion Laboratory (JPL) / USGS Astrogeology Science Center / Arizona State University (ASU).
- **Core Role:** Master repository for LROC (NAC DTMs, WAC global/polar mosaics), Mini-RF SAR grids, and LAMP UV albedo products.
- **Base Endpoints:**
  - LROC PDS Archive: `https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/`
  - ASU LROC WMS/RDR Interface: `https://wms.lroc.asu.edu/lroc/view_rdr_product/`
  - PDS Imaging Direct Storage: `https://pds-imaging.jpl.nasa.gov/data/lro/`
- **Protocol:** Direct HTTPS file downloads, PDS3/PDS4 labels, OGC WMS/WCS services.

### 2.3 NASA Navigation and Ancillary Information Facility (NAIF) SPICE Node
- **Host Institution:** NASA Jet Propulsion Laboratory (JPL).
- **Core Role:** Geodetic reference frames, planetary constants, high-precision lunar physical libration, and celestial ephemerides.
- **Base Endpoints:**
  - Operational Generic Kernels: `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/`
  - LRO Mission Specific Kernels: `https://naif.jpl.nasa.gov/pub/naif/LRO/kernels/`
- **Protocol:** High-speed unauthenticated HTTPS / FTP mirror.
- **Candidate Evaluation Status:** Evaluated generic kernels (`naif0012.tls`, `moon_080317.tf`, `pck00010.tpc`, `moon_pa_de421_1900-2050.bpc`, `de421.bsp`) represent a candidate baseline evaluation set. Full operational approval requires version matching, epoch coverage verification, and reproducible transformation tests.

---

## 3. Contributing NASA Missions & Flight Instruments

### 3.1 Lunar Reconnaissance Orbiter (LRO) — NASA GSFC
Launched in June 2009 into a lunar polar orbit ($50\text{ km}$ circular, later modified to an elliptical frozen orbit with periapsis at the South Pole).
- **LOLA (Lunar Orbiter Laser Altimeter):**
  - *Measurement:* Pulse time-of-flight from a 5-beam 1064 nm Nd:YAG laser firing at 28 Hz.
  - *Data Products:* Along-track shots (EDR/RDR), gridded digital elevation models (GDR, PGDA 78, 81, 90), count maps (LDEC), slope maps (SLP), vertical uncertainty (ERR), and surface roughness (DOP/ROUGH).
  - *Product Distinction:*
    * **Product 78:** Targeted ROI suites for individual high-priority sites. Includes 100 auxiliary clone files whose statistical generation methodology must be established before use in uncertainty propagation.
    * **Product 81:** Regional polar cap mosaic ($87.5^\circ\text{S}\text{--}90^\circ\text{S}$) constructed from 97 individual $20 \times 20\text{ km}$ fields, with interpolated data voids identified by zero shot counts.
  - *Geodetic Control:* Provides the definitive absolute geodetic datum for all modern lunar cartography ($R_{\text{ref}} = 1,737,400\text{ m}$).
- **LROC (Lunar Reconnaissance Orbiter Camera):**
  - *NAC (Narrow Angle Camera):** Dual line-scan panchromatic cameras ($0.5\text{ m/pixel}$ at $50\text{ km}$ altitude). NAC DTMs are generated via photogrammetric stereo bundle adjustment and tied geodetically to LOLA tracks.
  - *WAC (Wide Angle Camera):** 7-color multispectral push-frame camera providing regional context ($100\text{ m/pixel}$) and multi-temporal illumination mosaics.
- **Diviner (Lunar Radiometer Experiment - DLRE):**
  - *Measurement:* 9-channel push-broom filter radiometer (thermal IR from $0.35\,\mu\text{m}$ to $400\,\mu\text{m}$).
  - *Data Products:* Surface bolometric brightness temperature ($T_{\min}, T_{\max}$), rock abundance fraction (areal coverage of boulders $> 1\text{ m}$), and regolith thermal inertia.
- **LAMP (Lyman Alpha Mapping Project):**
  - *Measurement:* Far-ultraviolet spectrograph ($57\text{--}196\text{ nm}$) utilizing interplanetary Lyman-alpha glow and starlight to illuminate permanently shadowed regions.
  - *Data Products:* PSR surface albedo and surface water-ice frost indicators.
- **LEND (Lunar Exploration Neutron Detector):**
  - *Measurement:* Collimated and uncollimated thermal and epithermal neutron spectrometers.
  - *Data Products:* Epithermal neutron count rate suppression grids (proxy for bulk hydrogen content in the upper $1\text{ meter}$ of regolith).
- **Mini-RF (Miniature Radio Frequency):**
  - *Measurement:* Synthetic Aperture Radar (SAR) operating at S-band ($13\text{ cm}$) and X-band ($4.2\text{ cm}$).
  - *Data Products:* Circular Polarization Ratio (CPR) mosaics, sensitive to wavelength-scale surface/subsurface roughness and coherent backscatter from volumetric ice deposits.
- **CRaTER (Cosmic Ray Telescope for the Effects of Radiation):**
  - *Measurement:* Thin and thick silicon semiconductor detector telescope measuring linear energy transfer (LET) spectra.
  - *Data Products:* Galactic cosmic ray (GCR) and solar particle event (SPE) absorbed radiation dose rates at the lunar surface.

### 3.2 Gravity Recovery and Interior Laboratory (GRAIL) — NASA JPL
Twin spacecraft (*Ebb* and *Flow*) orbiting in low lunar orbit ($25\text{--}55\text{ km}$) in 2012.
- **LGRS (Lunar Gravity Ranging System):** Ka-band inter-spacecraft dual-one-way ranging system measuring gravitational field perturbations.
- **Data Products:** Spherical harmonic models of the lunar gravitational potential (GL0420A, GL0660B, GL0900D) up to spherical harmonic degree and order 900, yielding global free-air and Bouguer gravity anomaly grids at $\sim 2\text{ km}$ horizontal resolution.

---

## 4. Strict Provenance Audit & Exclusion Register

To maintain scientific integrity and adhere to the NASA-only mandate, the following prominent lunar datasets were scrutinized and rejected for primary ingestion:

| Dataset Identifier | Contributing Entities | Rejection / Exclusion Reason |
| :--- | :--- | :--- |
| **SLDEM2013 / SLDEM2015** | JAXA (SELENE/Kaguya) + NASA (LRO LOLA) | **Co-developed with foreign agency (JAXA)**. Blends Kaguya Terrain Camera (TC) stereo matching with LOLA altimetry. Coverage truncates at $\pm 60^\circ$ latitude, completely missing the South Pole ($> 80^\circ\text{S}$). |
| **GLD100 (WAC Stereo DEM)** | German Aerospace Center (DLR) + NASA | **DLR processed product**. Derived by DLR using stereo-photogrammetry from LROC WAC imagery. Truncates at $\pm 79^\circ$, excluding polar terrain. |
| **Moon Mineralogy Mapper ($M^3$)** | ISRO (Chandrayaan-1) + NASA JPL | **Foreign spacecraft host platform**. Built by NASA JPL but flown on ISRO's Chandrayaan-1 spacecraft. Under strict provenance rules, data collected aboard non-NASA platforms is rejected. |
| **ISRO Mini-SAR** | ISRO (Chandrayaan-1) + NASA | **Foreign spacecraft host platform**. S-band SAR flown on Chandrayaan-1. Replaced by NASA's own LRO Mini-RF. |
| **Robbins Lunar Crater Database** | SwRI / Independent Academic | **Mixed provenance / Third-party curation**. Synthesizes multiple manual and semi-automated inputs across foreign and historical missions without official NASA instrument team geodetic validation. |
| **USGS Artemis III LGRS Grids** | USGS Astrogeology ScienceBase | **Non-NASA scientific origin**. Cartographic indexing generated by USGS rather than official NASA mission flight pipelines. Official candidate site locations must be ingested directly from NASA Lunar Landing Site Selection Board releases. |

---

## 5. Summary of Recommended Product Families

1. **Near-Field Micro-Topography (Tier 1):**
   - LOLA PGDA 78: Targeted $5\text{ m/pixel}$ site suites for specific regions of interest.
   - LOLA PGDA 81: Regional high-resolution mosaic ($87.5^\circ\text{S}\text{--}90^\circ\text{S}$, 97 sub-fields, interpolated voids distinguished via shot count).
   - LROC NAC DTMs: Targeted stereo DTMs ($1.5\text{--}3.5\text{ m/pixel}$, tied to LOLA geodetic datum).
   - LROC PGDA 104: Targeted Shape-from-Shading SDEMs ($5\text{ m/pixel}$) for the 13 Artemis III candidate landing regions ($84^\circ\text{S}\text{--}90^\circ\text{S}$).
2. **Regional Topography (Tier 2):** LOLA PGDA 90 ($20\text{ m}, 40\text{ m}, 80\text{ m}$ polar DEMs).
3. **Far-Field Horizon Topography (Tier 3):** LOLA PGDA 90 ($120\text{ m}, 240\text{ m}$ DEMs extending to $60^\circ\text{S}$).
4. **Ephemeris & Geodesy (Candidate Baseline):** NAIF SPICE kernels (`naif0012.tls`, `moon_080317.tf`, `pck00010.tpc`, `moon_pa_de421_1900-2050.bpc`, `de421.bsp`) evaluated and cross-checked against NASA JPL Horizons API.
5. **Environmental Layers:** LOLA PGDA 69 (Illumination & PSR), Diviner L3 GDR (Thermal $T_{\min}/T_{\max}$, Rock Abundance), LEND L3 (Hydrogen), Mini-RF (SAR CPR), GRAIL GL0900D (Gravity).
