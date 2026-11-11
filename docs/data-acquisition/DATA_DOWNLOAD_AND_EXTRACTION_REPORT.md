# Data Download and Extraction Report: Controlled Live Extraction Test

**Milestone:** M3 Architecture Blueprint  
**Subsystem:** Scientific Acquisition Engine  
**Classification:** Empirical Extraction & Verification Test Log

---

## 1. Test Overview & Execution Context

A live, controlled scientific data extraction test was executed on the host system to demonstrate end-to-end data acquisition feasibility, network latency, cryptographic verification, format integrity, and geospatial metadata extraction.

- **Execution Environment:** Windows 11 / Python 3.12 (`services/simulator/.venv`)
- **Isolation Directory:** `scratch/downloads/` (persisted in session scratch storage)
- **Scope Note:** Successful extraction of candidate files validates connectivity, transfer performance, and parser compatibility. It does not constitute final kernel manifest approval or error clone validation.

---

## 2. Extraction Results & Cryptographic Verification

| Asset File Name | Product Family | Source URL | Size (Bytes) | Latency (s) | SHA-256 Checksum | Extraction Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`naif0012.tls`** | NAIF SPICE LSK (Candidate) | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/lsk/naif0012.tls` | $5,257$ | $0.92\text{ s}$ | `678e32bdb5a744117a467cd9601cd6b373f0e9bc9bbde1371d5eee39600a039b` | **EXTRACTED_VERIFIED** |
| **`moon_080317.tf`**| NAIF SPICE FK (Candidate) | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/fk/satellites/moon_080317.tf` | $21,437$ | $1.16\text{ s}$ | `78732477b96f9863e7b0d65bcee3c22b8707ca5ed0db56d1173319cb2e8c7993` | **EXTRACTED_VERIFIED** |
| **`NAC_DTM_SHACKRDGE02.LBL`** | LROC NAC Metadata | `https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/SHACKRDGE02/NAC_DTM_SHACKRDGE02.LBL` | $3,590$ | $1.79\text{ s}$ | `cd901f773d194e04bdeca2f9b3b33aaae7e5b88d05be16d32d2fd45a97546e72` | **EXTRACTED_VERIFIED** |
| **`NAC_DTM_SHACKRDGE02.TIF`** | LROC NAC Stereo DTM | `https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/SHACKRDGE02/NAC_DTM_SHACKRDGE02.TIF` | $10,073,090$ | $3.92\text{ s}$ | `89d19c6ba6b0c987b503cedc3324606d9fd61d522f83db9788d3314c45f80c8a` | **EXTRACTED_VERIFIED** |
| **`LPSR_85S_060M_201608.TIF`**| LOLA Polar PSR (PGDA 69) | `https://pgda.gsfc.nasa.gov/data/MoonIllumination/LPSR_85S_060M_201608.TIF` | $656,183$ | $8.06\text{ s}$ | `e9544c081dd4e36f079e92bc3a376d0913857a61a4a53c209175c081762de43c` | **EXTRACTED_VERIFIED** |
| **`Site01_README.txt`**| LOLA PGDA 78 Text | `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/Site01_README.txt` | $3,789$ | $1.12\text{ s}$ | `57b3ff09e0141ddd81444f6fc4693cf03ebd8bb8ed05739b732d21376f3d2da0` | **SOFT_404_DETECTED** |

---

## 3. Geospatial Metadata Inspection via Rasterio

Both downloaded GeoTIFF raster products were parsed using `rasterio` inside the active Python 3.12 virtual environment:

### 3.1 LROC NAC DTM: `NAC_DTM_SHACKRDGE02.TIF`
- **CRS:** `PROJCS["PolarStereographic Moon", GEOGCS["GCS_Moon", DATUM["D_Moon", SPHEROID["Moon_polarRadius", 1737400, 0]]]]`
- **Projection Parameters:** Polar Stereographic, Center Latitude: $-90.0^\circ\text{S}$, Central Meridian: $0.0^\circ$
- **Raster Dimensions:** $1,754\text{ columns} \times 1,434\text{ rows}$ ($2,515,236\text{ pixels}$)
- **Pixel Resolution:** $(3.50\text{ m}, 3.50\text{ m})$
- **Spatial Bounding Box:** $[-13,718.25\text{ m}, -13,228.25\text{ m}, -7,579.25\text{ m}, -8,209.25\text{ m}]$
- **Data Type:** `float32`
- **NoData Value:** `-3.4028226550889045e+38`
- **Verification Assessment:** Successfully extracted and validated. Micro-topography tied to LOLA geodetic datum.

### 3.2 LOLA Polar PSR Mask: `LPSR_85S_060M_201608.TIF`
- **CRS:** `PROJCS["Moon2000_spole", GEOGCS["GCS_Moon", DATUM["D_Moon_2000", SPHEROID["Moon_2000_IAU_IAG", 1737400, 0]]]]`
- **Projection Parameters:** Polar Stereographic, Center Latitude: $-90.0^\circ\text{S}$, Central Meridian: $0.0^\circ$
- **Raster Dimensions:** $5,058\text{ columns} \times 5,058\text{ rows}$ ($25,583,364\text{ pixels}$)
- **Pixel Resolution:** $(60.0\text{ m}, 60.0\text{ m})$
- **Spatial Bounding Box:** $[-151,740.0\text{ m}, -151,740.0\text{ m}, +151,740.0\text{ m}, +151,740.0\text{ m}]$
- **Data Type:** `int16`
- **NoData Value:** `-32768.0`
- **Verification Assessment:** Successfully extracted and validated. Complete polar cap coverage from $-85^\circ\text{S}$ to $-90^\circ\text{S}$.

---

## 4. Failure Mode Analysis: GSFC PGDA Soft 404

When attempting to download `Site01_README.txt` from `https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/Site01/`, the GSFC server returned `HTTP 200 OK` but transmitted an HTML error document:
```html
<!DOCTYPE html><html><head><title>PGDA - Not Found</title>...
<div class="container"><h1>404</h1><h2>The cosmic object you are looking for has disappeared beyond the event horizon.</h2></div>
```
- **Root Cause:** Certain non-raster auxiliary links in older PGDA listings are orphaned.
- **Architectural Safeguard:** Aurora's download client validates magic bytes and MIME types, rejecting any response whose initial bytes indicate HTML formatting (`<!DOC` or `<htm`).
