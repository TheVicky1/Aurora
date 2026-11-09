# Draft clarification request — do not send without authorization

**Recipient:** Erwan Mazarico, NASA GSFC, `erwan.m.mazarico@nasa.gov` (listed as the PGDA product curator on the [official contact page](https://science.gsfc.nasa.gov/sci/bio/erwan.m.mazarico)).

**Subject:** Clarification request: Site01 LOLA 5 m product CRS, vertical reference, and reuse terms

Hello Dr. Mazarico,

We are building Aurora, a research prototype developed by Team Alice in Orbitland that will locally evaluate terrain-dependent solar and Earth visibility at lunar south-polar sites. Before acquiring the products below, we would appreciate confirmation of the following. We will not mirror, publish, or serve raster payloads unless you identify permission to do so.

- Site01 / Connecting Ridge `Site01_final_adj_5mpp_*` suite (product 78)
- `LDEM_80S_80MPP_ADJ` and associated count/effective-resolution/error products (product 90)
- `LDEM_60S_240MPP_ADJ` and associated effective-resolution/error products (product 90)

1. Please identify the authoritative product label/WKT/PROJ definition for Site01 `final_adj_5mpp` rasters, including south-polar stereographic parameters, axis orientation, and the GMT pixel-centre versus GeoTIFF `PixelIsArea` interpretation.
2. Please confirm that Site01 `*_surf.tif` Z values are metres above the 1,737.4 km reference sphere, and whether the same vertical reference applies to the 2023 `LDEM_80S_*MPP_ADJ` and `LDEM_60S_*MPP_ADJ` products.
3. Please identify the recommended DE421-compatible NAIF lunar FK/binary-PCK configuration for transformation to the product's `MOON_ME` body-fixed geometry, or a source that defines it.
4. For each listed product group: may we locally download/use it for scientific and educational work; publicly publish non-raster scientific results and visualizations; redistribute processed/modified rasters; redistribute/mirror original rasters; host the files via a public GitHub repository, API, web application, or cloud storage? If answers differ, please identify the governing record for each.
5. Please confirm required attribution/citation, disclaimer wording, and any derivative-product restrictions.

We have inspected metadata only and will keep the raw source immutable, with checksums and provenance. Thank you for any product label, documentation, or policy link that can resolve these points.

Regards,

Team Alice in Orbitland (Project Aurora)
