# LOLA data usage and attribution review

## Evidence register (accessed 2026-11-07)

| Source | Issuer / scope | Relevant wording or fact | What it explicitly answers |
|---|---|---|---|
| [PGDA Site01 product 78](https://pgda.gsfc.nasa.gov/products/78) | NASA GSFC PGDA; Site01 suite | public file links and “Please cite” Barker et al. (2021) | availability and requested attribution; no licence/redistribution statement found |
| [PGDA large-area product 90](https://pgda.gsfc.nasa.gov/products/90) | NASA GSFC PGDA; 80 m/240 m files | “Data Usage Policy” contains “Please cite” Barker et al. (2023) and data DOI | requested attribution; no licence/redistribution statement found |
| [NASA SMD SPD-41a FAQ](https://science.nasa.gov/researchers/science-information-policy_faq/) | NASA SMD, general policy | says SMD scientific data should be CC0 if no other restrictions; advises clarification where restrictions may exist | general openness only, not a product-specific grant |
| [NASA Science Information Policy](https://science.nasa.gov/researchers/science-information-policy/) | NASA SMD, general policy | SMD scientific information should be publicly available consistent with policy and Federal requirements | general policy only |
| [NASA NTRS Barker record](https://ntrs.nasa.gov/citations/20205009660) | NASA NTRS; associated manuscript | manuscript is public; may contain copyright-protected portions | paper access only, not raster rights |

The official Site01 curator is Erwan Mazarico; the [NASA GSFC contact card](https://science.gsfc.nasa.gov/sci/bio/erwan.m.mazarico) lists `erwan.m.mazarico@nasa.gov` and identifies him as an LOLA co-investigator. This is the evidence for the unsent clarification recipient.

## Product-by-product permission matrix

`Blocked` means no product-specific permission was located—not that an activity is prohibited.

| Activity | Site01 5 m | 80 m regional | 240 m distant | Evidence / ambiguity |
|---|---|---|---|---|
| Download original | publicly available; local acquisition still held by project gate | publicly available | publicly available | official PGDA links; no terms beyond citation |
| Local scientific/educational use | likely intended, but not explicit licence grant | likely intended, but not explicit licence grant | likely intended, but not explicit licence grant | public research catalogue + requested citation |
| Publish scientific results | citation expected; output class not stated | citation expected | citation expected | PGDA citation notices |
| Publish visualizations | blocked pending whether visualization is a permitted derivative | blocked | blocked | no product-specific derivative terms |
| Redistribute processed/modified rasters | blocked | blocked | blocked | no product-specific permission located |
| Redistribute/mirror original rasters | blocked | blocked | blocked | no product-specific permission located |
| Public GitHub / public API / cloud hosting | blocked | blocked | blocked | no product-specific permission located |
| Required acknowledgement | cite Barker et al. (2021) | cite Barker et al. (2023) | cite Barker et al. (2023) | explicit PGDA request |

## Formal decision framework

| Outcome | Standard | Current result |
|---|---|---|
| APPROVED | product-specific evidence explicitly permits intended acquisition/publication workflow | none |
| APPROVED WITH RESTRICTIONS | product-specific evidence permits local use with stated hosting/redistribution limits | none |
| BLOCKED | a necessary permission is unclear, conflicting, or unavailable | **all three product groups** |

The team will not download under the project acquisition workflow, mirror, host, repackage, serve, or publish original/processed raster payloads until the curator or governing product record answers the relevant questions. Continue with synthetic fixtures and non-payload provenance documentation.

The compliant handling design is [DATA_DISTRIBUTION_ARCHITECTURE.md](DATA_DISTRIBUTION_ARCHITECTURE.md). The unsent request is at [LOLA_CLARIFICATION_REQUEST_DRAFT.md](LOLA_CLARIFICATION_REQUEST_DRAFT.md).
