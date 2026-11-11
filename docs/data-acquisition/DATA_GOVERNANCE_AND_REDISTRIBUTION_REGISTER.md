# Data Governance, Licensing, & Reproducibility Register

**Milestone:** M3 Architecture Blueprint  
**Subsystem:** Data Governance & Regulatory Compliance  
**Classification:** NASA Legal & Scientific Citation Register

---

## 1. Legal Status of NASA Planetary Data

All scientific data products produced directly by NASA missions and civil servants are subject to **United States Code, Title 17, Section 105**:
> *"Copyright protection under this title is not available for any work of the United States Government, but the United States Government is not precluded from receiving and holding copyrights transferred to it by assignment, bequest, or otherwise."*

- **Public Domain Status:** LOLA (PGDA 78, 81, 90, 69), LROC NAC DTMs, Diviner L3, GRAIL, and NAIF SPICE kernels are in the worldwide **Public Domain**.
- **Commercial & Scientific Use:** Aurora is fully authorized to ingest, process, reformat, derive products from, and redistribute these datasets without royalty, licensing fee, or non-disclosure agreement.
- **Third-Party / Academic Releases:** Datasets hosted on Zenodo (e.g., PGDA 104 Bertone et al. SfS DEMs) are released under open science licenses (e.g., **Creative Commons Attribution 4.0 International — CC-BY 4.0**). Ingestion requires retaining original author attribution.

---

## 2. Scientific Citation & Attribution Obligations

Whenever Aurora generates analysis reports, comparison metrics, or visualizations derived from NASA products, the following primary citations must be programmatically embedded in the output metadata:

1. **LOLA Topography (PGDA 78, 81, 90):**
   *Smith, D. E., Zuber, M. T., Neumann, G. A., et al. (2010). Initial observations from the Lunar Orbiter Laser Altimeter (LOLA) on the Lunar Reconnaissance Orbiter (LRO). Geophysical Research Letters, 37(18).*
2. **LOLA Polar Illumination (PGDA 69):**
   *Mazarico, E., Neumann, G. A., Smith, D. E., et al. (2011). Illumination conditions of the lunar polar regions using LOLA topography. Icarus, 211(2), 1066–1081.*
3. **LROC NAC Stereo Topography:**
   *Robinson, M. S., Brylow, S. M., Tschimmel, M., et al. (2010). Lunar Reconnaissance Orbiter Camera (LROC) Instrument Overview. Space Science Reviews, 150(1-4), 81–124.*
4. **LROC SfS DEMs (PGDA 104):**
   *Bertone, S., Mazarico, E., Barker, M. K., et al. (2025). High-Resolution Shape-from-Shading Topography for the 13 Artemis III Candidate Landing Regions. The Planetary Science Journal.* DOI: `10.3847/PSJ/ae5b70`.
5. **NAIF SPICE System:**
   *Acton, C., Bachman, N., Semenov, B., & Wright, E. (2018). A look towards the future in the handling and use of planetary navigation and ancillary information: The SPICE system. Planetary and Space Science, 150, 9–12.*

---

## 3. Storage Governance & Repository Policy Compliance

Aurora enforces strict repository hygiene under `scripts/check_repository_policy.py`:
1. **Zero Binary Artifacts in Git:** No GeoTIFF (`.tif`), SPICE binary kernel (`.bsp`, `.bpc`), PDS raster (`.img`), or NetCDF (`.nc`) may ever be staged or committed.
2. **File Size Limit:** Git tracks only code and text documentation files $< 1.0\text{ MB}$.
3. **Reproducibility Guarantee:** Any developer or CI runner can rebuild the local scientific cache from scratch using the deterministic script `scripts/acquire_nasa_lunar_data.py`, which validates SHA-256 hashes against `PRODUCT_LEVEL_ACQUISITION_REGISTER.csv`.
