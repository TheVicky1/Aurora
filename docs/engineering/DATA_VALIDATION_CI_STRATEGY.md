# Data-validation CI strategy

The D1-04 pipeline, manifest, registry, GeoTIFF/BigTIFF metadata, and report tests run as ordinary simulator pytest coverage. CI uses tiny generated synthetic GeoTIFF fixtures, never NASA rasters, remote downloads, or committed binary payloads.

Fixture plan: deterministic 4×4 classic GeoTIFFs represent valid near/regional/distant layers; paired variants encode `NaN`, `inf`, missing nodata, wrong sample type, shifted affine registration, mismatched dimensions, missing CRS, disjoint coverage, corrupt bytes, altered checksum, and misaligned uncertainty layers. Fixtures carry `synthetic=true`, a fixed generator version, and no lunar coordinates/values.

| Check | Synthetic fixture / expected assertion | CI status |
|---|---|---|
| Manifest/provenance | known synthetic file and deliberate checksum/size mismatch | D1-03 |
| Readability / dimensions / sample type | valid, corrupt, and mismatched grids | D1-03 |
| CRS / nodata / affine | missing metadata and invalid coverage cases | D1-03 |
| Coverage / layer alignment | valid `NaN`, infinity, and shifted uncertainty grids | D1-03 |
| Multi-scale compatibility | compatible, shifted, and disjoint synthetic tiers | D1-03 |
| Discovery / registry / reports | relative-root resolution, invalid registration, duplicate ID, JSON output | D1-04 |
| BigTIFF metadata | small tiled `BIGTIFF=YES` synthetic fixture where supported | D1-04 |

Fatal failures: checksum/size mismatch, unreadable data, missing approved identity, missing CRS/nodata, incompatible aligned layers, or unapproved vertical/frame definition. Warnings: legacy CRS citation, low coverage, high uncertainty, or terms needing review. Neither warnings nor missing coverage may imply clear terrain.

The structured report has a JSON-ready `to_dict()` representation; workflow presentation/artifacts are deferred until an ingestion command exists. Reference-data/scientific tests remain separate from these deterministic ingestion tests.
