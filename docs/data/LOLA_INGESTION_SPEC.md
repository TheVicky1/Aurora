# LOLA ingestion and reproducible preprocessing specification

## Immutable ingestion

1. Create `data/raw/lola/site01/` and a dated staging directory outside Git.
2. Download only the approved manifest, one file at a time to `*.partial`; verify HTTP status, expected byte length, and final SHA-256 before rename.
3. Save `manifest.json` with source URL, ETag, `Last-Modified`, retrieved UTC, byte count, SHA-256, local relative path, citation, and tool version.
4. Make raw files read-only after validation. Never reproject, fill, resample, or rename the sole raw copy.

## Validation gates

Use GDAL/rasterio in a reproducible environment to record: driver, width/height, data type, band count, affine transform, CRS WKT/GeoTIFF keys, pixel registration, nodata, min/max excluding nodata, finite-pixel count, full-coverage mask, and checksums. Reject a suite if grids/affines/CRS differ, if height/slope units conflict with product documentation, or if nodata is silently converted to numeric terrain.

Verify every selected layer against its stage-specific manifest: Site01 is 3,200 × 3,200 at 5 m; the verified regional candidate is 7,600 × 7,600 at 80 m; the verified distant candidate is 7,760 × 7,760 at 240 m. All inspected inputs declare `NaN` nodata. Verify uncertainty/effective-resolution/count layers align exactly within their own source group. Compute return-density summaries from LDEC but do not invent a universal “minimum safe count” threshold; that threshold needs a validation study.

### Strict acceptance decision

The validator emits both JSON and Markdown with `fatal_failures`, `warnings`, `accepted_limitations`, `evidence`, and `decision` (`accepted` or `rejected`). It fails closed on: unapproved URL/file identity; byte count or SHA mismatch; unreadable/corrupt raster; missing/mismatched grid, affine, nodata, dimensions, sample type or layer alignment; absent CRS/coordinate metadata; or a CRS/vertical convention not approved in [the coordinate-reference specification](LOLA_COORDINATE_REFERENCE.md). Cross-scale use has an additional compatibility report; it does not silently convert/merge layers.

Warnings cover: no explicit semantic product version; return-density/uncertainty distributions requiring scientific review; source licence clarification; and low-density/high-uncertainty areas. Accepted limitations include known interpolation and the intentionally absent clone/far-field layers. A warning cannot turn nodata, edge terrain, or missing far-field coverage into clear terrain.

## Derived products

Generate only reproducible derivatives under `data/derived/lola/site01/<manifest-sha>/`: a valid-data mask, analysis eligibility mask, terrain tiles/pyramids, and any horizon cache. Each derivative records command, source hashes, software versions, parameters, creation UTC, and its own SHA-256. Do not preprocess by filling gaps. Results touching edges/nodata carry coverage failure.

## Reproducible execution plan

The future `scripts/ingest_lola.py` command will accept only a manifest path and output root, log JSON-lines, and write no raw input. It must fail on a checksum, CRS, units, affine, dimension, nodata, or alignment mismatch. It will be implemented and tested after download approval; no terrain-horizon algorithm is included in D1-01.
