# LOLA preprocessing plan

1. Validate immutable raw files against [the proposed manifest](LOLA_PROPOSED_DOWNLOAD_MANIFEST.md).
2. Open raster metadata read-only and emit a provenance report.
3. Create a `NaN`-preserving valid-data mask; intersect this with a 6 km inward edge buffer for initial **near-field** horizon eligibility. Do not label this as complete horizon coverage.
4. Confirm aligned grid geometry of LDEM, LDEC, total-Z uncertainty, slope, and slope uncertainty within each stage. Produce a separate cross-scale overlap diagnostic before any terrain-source handoff.
5. Produce analysis-ready copies only when required by a module, preserving source values and nodata. Reprojection, if needed, is derived data with method, datum, and resampling choice recorded.
6. Use the source slope map only as a comparison/validation layer; calculate any required slope from the specific elevation derivative with an explicit stencil and scale.
7. Before science output, benchmark sensitivity to ray step, azimuth bin, 6 km truncation, low-return/large-uncertainty pixels, and 5 m/80 m/240 m handoff distances.

No raw sample is smoothed, interpolated, or gap-filled by this plan. Any enhanced/SfS comparison enters through a separate source register and alignment validation.
