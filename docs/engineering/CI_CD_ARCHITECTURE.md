# CI/CD architecture

This is the authoritative workflow guide. It distinguishes repository controls from GitHub settings and local validation from remote execution.

## Implemented workflows

| Workflow | Purpose and triggers | Permissions and dependency controls | Required outcome |
|---|---|---|---|
| Core CI | Pull requests targeting `main`, pushes to `main`, and manual dispatch. It performs locked dependency installation, lockfile verification, repository data-policy validation, Ruff lint/format checks, pytest, and Git whitespace validation. | `contents: read`; SHA-pinned checkout, Python setup, and uv setup actions; Python 3.12 and uv 0.5.14; cache key depends on `services/simulator/uv.lock`; checkout credentials are not persisted. | Job: `Simulator quality (Python 3.12)`. Any required command failure fails the job. |
| CodeQL | Pull requests targeting `main`, pushes to `main`, Monday schedule, and manual dispatch. It analyses the Python source with `build-mode: none`. | Job-level `actions: read`, `contents: read`, and `security-events: write`; SHA-pinned checkout with non-persisted credentials. CodeQL v4 intentionally uses GitHub's maintained major tag so its analysis bundle is updated. | Check: `Analyze Python (python)`. Analysis or SARIF reporting failure fails the job. |

Core CI deliberately does not run the complete suite on every feature-branch push: a normal pull request already runs it, and duplicating the suite would increase cost without preventing the preceding push. GitHub Actions detects violations after upload; it is not GitHub push protection. A maintainer may add a reviewed local pre-push hook later if earlier local feedback is needed.

Dependabot opens at most five weekly pull requests for each actual ecosystem: Python in `services/simulator` and GitHub Actions at the repository root. It does not auto-merge. A dependency update must include a committed reproducible lockfile update when required; CI uses `uv sync --locked --extra dev` and `uv lock --check` and never repairs it automatically.

## Repository data-policy guard

`scripts/check_repository_policy.py` receives every path returned by `git ls-files -z`, so it includes files that remain tracked after an `.gitignore` rule is added and does not rely on complete Git history. It rejects protected data directories (`data/raw`, `data/normalized`, `data/derived`, and `data/kernels`), listed case-insensitive raster/NetCDF/HDF/point-cloud/SPICE extensions, Git LFS pointer signatures, symlinks, non-regular objects, unsafe path aliases, missing tracked paths, and files larger than 1 MiB. A `.gitkeep` is permitted only if it is a regular zero-byte file after all other filesystem checks.

This is a conservative repository-hygiene control, not a licence decision or a universal binary classifier. An unknown small binary outside a protected directory can evade extension detection. The guard neither downloads LFS objects nor uploads data. Scientific data permissions, GitHub secret scanning, and GitHub push protection are separate controls.

## Local validation

From `services/simulator`:

```powershell
uvx --from "uv==0.5.14" uv sync --locked --extra dev
uv lock --check
uv run python ../../scripts/check_repository_policy.py
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest
git diff --check
```

Small generated synthetic fixtures exercise structural raster, manifest, registration, coverage, uncertainty, and multi-scale validation behaviour. They do not establish real-world lunar accuracy. Reference validation for coordinate transforms, ephemerides, horizons, illumination, Earth visibility, communications, vertical datum, and numerical convergence remains blocked until independent, documented references and permitted inputs exist.

## Manual GitHub configuration

The following are not established by workflow files. A maintainer must verify them in **Settings → Code security and analysis**, **Settings → Actions → General**, and **Settings → Rules → Rulesets**:

1. Code scanning is enabled and CodeQL results are visible.
2. Secret scanning, push protection, Dependabot security updates, and the dependency graph are enabled where available.
3. The `main` ruleset requires the exact successful checks `Simulator quality (Python 3.12)` and `Analyze Python (python)`, requires an up-to-date branch or an agreed merge strategy, and requires resolved conversations.
4. Fork pull-request workflow policy does not expose secrets or privileged tokens to untrusted code.
5. Code-owner review is enabled only after `.github/CODEOWNERS` has confirmed identities and ownership is reviewed.

The forensic audit records evidence available at the time of inspection; the implementation record lists local checks. Neither document makes an unverified GitHub-settings claim.

## Deferred by design

No deployment workflow, release workflow, container build, frontend CI, automatic dependency merge, artifacts, or scientific reference gate exists. The frontend is a placeholder without a lockfile or established build/test commands. Type checking is not a required gate because no reliable configured baseline exists; establish one and resolve its errors in a focused task before enabling it. See `CI_CD_ROADMAP.md` and `SCIENTIFIC_CI_STRATEGY.md` for prerequisites.
