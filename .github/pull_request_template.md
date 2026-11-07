## Summary

<!-- What changed and why? Link the task/issue when available. -->

## Contract and scientific impact

- [ ] No scientific/API/data contract changed.
- [ ] Contract change is documented in the specification and decision log.
- [ ] Units, coordinate frame, time scale, assumptions, and limitations are explicit.
- [ ] This change does not claim unexecuted validation or accuracy.

## Data and provenance

- [ ] No raw scientific data, kernels, secrets, or `.env` files are included.
- [ ] Dataset/version/CRS/nodata/provenance impact is documented, if applicable.
- [ ] No missing terrain/data is interpreted as zero or clear visibility.

## Verification

- [ ] `uv run ruff check src tests`
- [ ] `uv run ruff format --check src tests`
- [ ] `uv run pytest`
- [ ] Additional tests or reason not run:

## Review and follow-up

- [ ] Relevant owner review requested for data/ephemeris, scientific engine, or mission/API change.
- [ ] Risks, regressions, and follow-up work are listed below.
