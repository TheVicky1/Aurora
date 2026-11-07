# CI/CD hardening implementation

## Summary

This increment strengthens the existing two-workflow design rather than adding fragmented workflows. Core CI now runs a deterministic repository data-policy guard before Python linting and tests. The guard protects the public repository from raw/derived terrain payloads, SPICE kernels, listed scientific binary formats, Git LFS pointers, symlinks, and files above a configurable 1 MiB limit.

The forensic audit remains historical evidence. Its P0 finding that branch protection lacks required checks is still a GitHub-settings change, not something workflow YAML can enforce.

## Implemented controls

| Control | Implementation | Verification |
|---|---|---|
| Prohibited data / large files | `scripts/check_repository_policy.py`, invoked by `quality.yml` | Unit tests cover sentinels, protected paths, scientific extensions, LFS pointers, symlinks, path aliases, and size boundaries. |
| Deterministic dependency validation | Existing `uv sync --locked --extra dev` retained | Locked sync and `uv lock --check`. |
| CodeQL workflow metadata access | Existing job-level `actions: read`, `contents: read`, `security-events: write` retained | Fresh PR #8 CodeQL success is recorded in the forensic audit. |
| Scientific structural regression | Existing synthetic terrain suite retained in Core CI | Raster metadata, coverage, uncertainty, integrity and multi-scale tests execute through pytest. |

The policy enumerates the complete checkout's Git-tracked paths with `git ls-files -z`; it does not depend on Git history and therefore also examines files that remain tracked after being added to `.gitignore`. It rejects any tracked symlink or non-regular path without following it, rejects the canonical Git LFS pointer prefix without downloading an LFS object, and rejects paths in `data/raw`, `data/normalized`, `data/derived`, and `data/kernels`. A `.gitkeep` is accepted only when it is a regular, zero-byte file after all filesystem and LFS checks pass; this is the protected-directory sentinel exception. Small synthetic fixtures remain allowed outside protected directories.

Extension matching is case-insensitive and covers the repository-relevant raster, NetCDF/HDF, point-cloud, and SPICE formats. This is defense in depth, not universal binary identification: an unknown scientific binary outside a protected directory can evade extension checks if it is below the size limit and is not an LFS pointer. The guard never uploads data or artifacts.

Core CI intentionally remains triggered for pull requests targeting `main`, pushes to `main`, and manual dispatch. Adding every feature-branch push would provide earlier *post-push* detection, but would duplicate the full lint/test suite for normal PRs. GitHub Actions cannot prevent the push itself; use GitHub push protection or a pre-push hook when pre-receive prevention is required. No such GitHub setting is claimed enabled here.

## Manual GitHub settings required

The active main ruleset is verified to require PRs, one approval, stale-review dismissal, thread resolution, squash-only merging, linear history, and no deletion/non-fast-forward updates. Configure these remaining settings manually:

1. Add required status checks using their exact successful names: `Simulator quality (Python 3.12)` and `Analyze Python (python)`.
2. Require the branch to be up to date before merge. A merge queue is not justified yet for a three-person team; reconsider if merge contention becomes frequent.
3. Enable required CODEOWNER review only after the three real GitHub identities are supplied. Do not invent owners. At minimum assign CI/workflows, simulator/contracts, data governance, and frontend ownership.
4. Enable Secret Scanning, Push Protection, and Dependabot security updates if available for this repository. Verify Actions' default token remains restricted.
5. Verify Code Scanning remains enabled after the fresh PR #8 CodeQL success.

## Deferred P1 work

No frontend application or package-manager lockfile exists, so frontend CI is intentionally not activated. A Pyright baseline experiment found unresolved environment imports and genuine optional-path/type issues; it is not added as a superficial failing or broadly-suppressed gate. Establish Pyright configuration and fix the baseline in a dedicated type-safety task.

Existing production scientific engines for coordinate transforms, horizon, illumination, Earth visibility, and communications do not exist. The current synthetic raster validation tests remain structural regression tests; future numerical/analytical reference tests must be added beside each implemented scientific module with documented units, frame, derivation, and tolerance.

## Re-rating

The policy guard improves accidental-data containment and Core CI failure detection, but it is not remotely verified until this branch runs. The maturity score remains **Developing**: approximately 5.2/10 locally, pending required-check enforcement, real ownership, secret scanning, type checking, and scientific reference validation.
