# Uncertainty methodology

Every result must carry: source dataset/version/checksum; effective resolution; coverage; interpolation rule; timestep; kernel configuration; mission inputs; and known limitations.

Uncertainty contributors are retained by domain rather than collapsed into an unjustified percentage: DEM vertical/horizontal error, interpolation, observer position/height, horizon sampling, temporal discretization, ephemeris/frame configuration, and mission hardware inputs. Missing coverage remains missing—not zero height, safe terrain, or full visibility.

Where a source provides DEM clones or covariance-compatible uncertainty, run a documented ensemble with a fixed seed, number of realizations, spatial-correlation assumption, and summary quantiles. Independent pixel noise is prohibited unless scientifically justified. Until that implementation exists, responses must say `not_computed`; a data-quality label is not a statistical confidence interval.
