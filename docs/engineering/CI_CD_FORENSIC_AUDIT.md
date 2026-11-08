# CI/CD forensic audit

**Audit date:** 2026-11-07. **Scope:** repository configuration, Git history, GitHub Actions diagnostics, and active repository ruleset. This is an audit artifact; it does not alter the execution configuration.

## Executive summary

The repository has a credible early-stage Python quality gate, an active main-branch PR rule, lockfile enforcement, synthetic terrain tests, and a least-privilege CodeQL workflow. It is **Developing**, not production-ready. The strongest evidence is the fresh successful PR #8 run: [Core CI](https://github.com/TheVicky1/Alice-In-Orbitland/actions/runs/42392017215/job/128461385773) and [CodeQL](https://github.com/TheVicky1/Alice-In-Orbitland/actions/runs/42392017284/job/128461386119) both succeeded after the CI fix.

The main weaknesses are absent required status checks, no frontend CI/build, no type checking, no independent secret/large-file guard, no coverage or scientific-reference gate, and CODEOWNERS that does not enforce team ownership. The project must not treat a passing structural terrain suite as scientific validation or data-use authorization.

## Evidence taxonomy and limitations

- **VERIFIED:** inspected repository file, Git object, GitHub API response, or workflow diagnostic.
- **INFERRED:** strongly indicated by configuration but not exercised in every GitHub execution context.
- **UNVERIFIED:** needs a GitHub setting, external service, or future module that was not available.
- **NOT APPLICABLE:** no deployment, database, container, or production artifact exists yet.

The local checkout is on `fix/ci-codeql-workflows` at `61916f5`; remote `main` advanced to `4c9c2d5` (merged PR #8) during the audit. No conclusion below assumes local execution proves a remote workflow.

## Workflow inventory

| Workflow | Trigger / scope | Jobs and validation | Permissions / supply chain | Concurrency, artifacts, limitations |
|---|---|---|---|---|
| Core CI ([quality.yml](../../.github/workflows/quality.yml#L1-L44)) | `push` and `pull_request` to `main`, manual | Python 3.12; repository data-policy guard; locked uv sync; Ruff lint/format; pytest; whitespace check | **VERIFIED:** `contents: read`; checkout, setup-python, setup-uv are full-SHA pinned | **VERIFIED:** per-ref cancellation. No artifacts, type check, coverage, frontend validation, or secret scan. |
| CodeQL ([codeql.yml](../../.github/workflows/codeql.yml#L1-L38)) | `push`/PR to `main`, weekly, manual | Python only, `build-mode: none`, init/analyze v4 | **VERIFIED:** job has `actions: read`, `contents: read`, `security-events: write`; checkout SHA-pinned. CodeQL uses maintained v4 tags intentionally. | No concurrency, artifact, dependency-vulnerability scan, workflow self-governance, or non-Python analysis. |

There is no deployment workflow, release workflow, container build, frontend CI, database migration CI, or artifact-attestation workflow. This is appropriate while those deployable components do not exist, but it means there is no production release gate.

## Workflow technical audit

### Core CI

- **VERIFIED — reproducibility:** `uv sync --locked --extra dev` at [quality.yml:77](../../.github/workflows/quality.yml#L77) rejects dependency/lock divergence. Python is restricted to 3.12 in [pyproject.toml:5](../../services/simulator/pyproject.toml#L5). The workflow pins uv 0.5.14 at [quality.yml:73](../../.github/workflows/quality.yml#L73).
- **VERIFIED — test scope:** only `services/simulator` runs. The existing tests cover API/contracts and synthetic terrain validation/pipeline cases; they do not prove real LOLA validity, reference ephemerides, horizons, units beyond existing contracts, or frontend behavior. Synthetic fixtures are deliberate and contain no NASA payloads ([DATA_VALIDATION_CI_STRATEGY.md](DATA_VALIDATION_CI_STRATEGY.md)).
- **VERIFIED — cancellation limitation:** concurrency includes `${{ github.ref }}`. It cancels obsolete runs on the *same* PR/ref but cannot ensure a PR remains green after another PR merges. There is no merge queue or post-merge integration suite beyond the push-to-main run.
- **INFERRED — cache risk:** setup-uv cache keys include `uv.lock`, which is appropriate. A corrupt cache should be invalidated by uv's hashes, but no cache-poisoning exercise was performed.
- **Resolved by D3-03:** at the time of this audit, `apps/web` had only a reserved README and root `package.json` exposed `web:lint`; no lockfile, install, lint, type-check, test, or build executed in Actions. D3-03 adds the locked pnpm workspace, generated-contract verification, lint, type-check, test, and build to Core CI. This historical audit finding is no longer open.

### CodeQL and the incident

- **VERIFIED:** PR #7 (`74a51a2`) changed Ruff in `pyproject.toml` but not `uv.lock`; Core CI failed at locked sync. The prevention mechanism existed, but Dependabot did not update the uv lockfile. PR #8 (`61916f5`, merged as `4c9c2d5`) regenerated it using the CI-pinned uv and passed fresh remote Core CI.
- **VERIFIED:** PR #7 CodeQL logged a failure for `GET /repos/.../actions/runs/{run_id}`: `Resource not accessible by integration`. The job lacked `actions: read`; PR #8 added it at [codeql.yml:21](../../.github/workflows/codeql.yml#L21). The fresh PR #8 CodeQL run succeeded, so this is a confirmed fix for that failure path.
- **VERIFIED:** `security-events: write` remains at [codeql.yml:23](../../.github/workflows/codeql.yml#L23), preserving SARIF upload; `actions: read` is not a substitute for it.
- **INFERRED — forks/Dependabot:** GitHub may downgrade tokens for untrusted/fork/Dependabot contexts. CodeQL's successful PR #8 indicates the configured pull-request path works for this repository; re-evaluate if triggers change to `pull_request_target` (do not do so for untrusted code).
- **UNVERIFIED:** earlier diagnostics warned Code Scanning was unavailable. PR #8 produced a successful CodeQL check and branch-alert link, but administrators should verify Code Scanning remains enabled in repository settings.

### Dependabot and governance

- **VERIFIED:** [dependabot.yml](../../.github/dependabot.yml) checks Python and GitHub Actions weekly, allows five open PRs per ecosystem, and has no grouping, ignore policy, auto-merge, or lockfile-specific handling. It creates isolated dependency PRs, including the Ruff incident.
- **VERIFIED:** the active `Protect Main Branch` ruleset requires a PR, one approval, stale-review dismissal, resolved threads, squash-only merges, linear history, deletion prevention, and non-fast-forward prevention. No bypass actors are configured.
- **VERIFIED gap:** no required status checks are configured in that ruleset. Thus a PR can satisfy review/thread rules without Core CI or CodeQL being green. This is a P0 gap.
- **VERIFIED gap:** `require_code_owner_review` is false. [CODEOWNERS](../../.github/CODEOWNERS) maps all paths to one interim owner and leaves several critical paths (notably workflow files and most `data_validation`) without specialist ownership. It documents intent but does not enforce it.
- **UNVERIFIED:** repository-level default workflow-token settings, secret scanning/push protection, private-vulnerability reporting, and Actions fork policy require settings-page confirmation.

## Collaboration threat model

| Scenario | Current control | Assessment and needed control |
|---|---|---|
| Shared Python conflict | Git conflict + PR review | Detected, not prevented; required CI checks and scoped ownership help. |
| API contract/frontend drift | Pydantic tests only | Weak detection; add generated OpenAPI/schema compatibility and frontend contract tests when UI exists. |
| Database migration mismatch | No database/migrations | NOT APPLICABLE now; add migration CI before adoption. |
| Dependency update/function work race | Locked sync catches lock drift | Detection is good; require checks and group/label Dependabot updates. |
| Individually green PRs fail combined | Push-to-main CI only | Detection after merge, not prevention; use merge queue or require up-to-date branches. |
| Secret/dataset/binary committed | `.gitignore`, PR template, review | Documentation only; add secret scanning/push protection and a repository data-size/path guard. |
| Workflow weakened | One approval; no CODEOWNER enforcement | Insufficient; require platform/CI owner approval and status checks. |
| Unit/frame/datum changed | Documentation + synthetic tests | Partial detection; add scientific contract/reference tests. |
| Breaking API change | API tests | Partial detection; add schema snapshot/consumer checks. |
| Lint passes, tests weak | pytest | No coverage/meaningfulness measure; add targeted regression suites before a threshold. |
| Older CI becomes stale | Same-ref cancellation | Partial; enable merge queue or require branch update before merge. |

Prevention controls stop merge; detection controls report failures; recovery currently relies on revert/review and has no tested rollback or artifact provenance process.

## Scientific and data safeguards

**VERIFIED strengths:** the test suite generates tiny synthetic GeoTIFFs; terrain validation covers corruption, NaN/infinity, CRS/nodata, grid alignment, uncertainty pairs, multiscale metadata, and report serialization. Raw/derived NASA terrain and kernels are ignored by [.gitignore](../../.gitignore), and documentation repeatedly preserves the unresolved redistribution block.

**Gaps:** current CI cannot establish real coordinate transforms, vertical datum equivalence, numerical convergence, horizon/illumination correctness, reference ephemerides, terrain seam behavior, or scientific suitability. Future formula changes can pass structural tests without independent analytical/reference cases. No raw NASA data should be added to CI, artifacts, Git, API hosting, or deployment until product-specific permission is resolved.

Recommended scientific controls: analytical coordinate/unit fixtures (P1); deterministic numerical regression baselines with justified tolerances (P1); property-based validation of transforms/masks (P2); manifest/provenance schema checks in CI (P1, largely implemented but should be an explicit named test target); and a diff guard requiring decision-log/spec updates for changes to scientific contracts (P2).

## Scorecard

| Category | Score / 10 | Basis |
|---|---:|---|
| Workflow architecture | 5 | Small and understandable; Python-only coverage. |
| Test reliability | 5 | Deterministic synthetic tests; no type/coverage/reference gate. |
| Dependency reproducibility | 7 | Locked uv and pinned version; Dependabot lock incident exposed. |
| Security and permissions | 6 | Least-privilege jobs and fixed CodeQL; settings unverified. |
| Supply-chain security | 4 | SHA-pinned setup actions and Dependabot; no dependency/SBOM/license/secret workflow. |
| Pull request protection | 6 | One approval, stale dismissal, threads, squash/linear history; no required checks. |
| Branch governance | 5 | Active ruleset; CODEOWNERS not required and interim single owner. |
| Developer collaboration safety | 4 | No merge queue/up-to-date requirement or component CI. |
| Scientific correctness safeguards | 4 | Good structural terrain validation; no scientific reference validation. |
| Failure detection/reporting | 5 | Clear checks; no artifacts, coverage, notifications, or dashboards. |
| Deployment readiness | 1 | No build/release/deploy artifact model. |
| Maintainability | 6 | Compact workflows/docs; tool-version and config drift risk. |

**Overall: 4.8/10 — Developing.** Strongest aspects: locked Python dependencies, synthetic data policy, and active PR review/linear-history rules. Biggest weaknesses: missing required checks, incomplete monorepo coverage, unenforced ownership, insufficient scientific regression testing, and missing secret/data guard.

## Prioritized roadmap

| Priority | Problem / solution | Likely files or settings | Cost / verification |
|---|---|---|---|
| P0 | PRs can merge without green CI. Require `Simulator quality` and `Analyze Python` status checks; require branch up to date or merge queue. | Main ruleset settings | Low; verify blocked failing-check PR. |
| P0 | Secret/data payload controls are documentation-only. Enable GitHub secret scanning + push protection; add a small tracked-file path/size policy check rejecting `data/raw`, `data/derived`, kernels, and oversized binaries. | Repository settings; new focused workflow/script | Medium; test synthetic forbidden path. |
| P0 | CI/workflow edits lack specialist approval. Replace interim owners; require code-owner review for `.github/**`, contracts, simulator validation, and data docs. | CODEOWNERS; main ruleset | Low; test review-request behavior. |
| P1 | Frontend can become unvalidated. Add path-aware frontend install/lint/type/build job only when a real lockfile/app exists. | `quality.yml`, app config | Medium; PR fixture proves failure. |
| P1 | No type or scientific reference gate. Introduce an agreed type-check baseline and separate analytical/regression scientific suite; do not add a meaningless coverage threshold. | `pyproject.toml`, tests, workflow | Medium/high; reference fixtures and tolerances reviewed. |
| P1 | Dependabot can produce stale locks. Add Dependabot grouping for compatible dev tools or a PR check that asserts `uv lock --check`; keep locked sync mandatory. | `dependabot.yml`, existing CI | Low; recreate dependency PR. |
| P2 | No link/document or manifest job visibility. Add docs-link and manifest-schema checks once stable. | Focused CI script/workflow | Low; broken fixture fails. |
| P2 | Weak observability/recovery. Upload test/coverage reports only if they are useful and free of payloads; document revert and incident procedure. | workflow/docs | Medium. |
| P3 | SBOM/license/SCA and artifact attestation. Add when releases or deployable artifacts exist. | release workflow/settings | Medium/high; validate provenance. |

## Manual settings checklist

Verify in GitHub: Code Scanning enabled; secret scanning and push protection enabled; Dependabot security updates enabled; Actions default token remains restricted; fork PR workflow policy is reviewed; required status checks and code-owner review are enabled as described above. The ruleset itself is **VERIFIED** via API; these settings are **UNVERIFIED** unless stated.

## Implementation status (2026-11-07)

P0 prohibited-data/large-file policy was implemented locally in `scripts/check_repository_policy.py` and integrated into Core CI; see [the implementation record](CI_CD_HARDENING_IMPLEMENTATION.md). It scans all tracked checkout paths, denies protected data locations, listed extensions, LFS pointers, symlinks, non-regular files, and oversized files. It is not a universal file-content classifier and does not prevent an upload before GitHub Actions starts. Required status checks, secret-scanning settings, GitHub push protection, and CODEOWNER enforcement remain GitHub settings/manual-identity blockers.

## Final verdict

If three developers work here for several weeks, the current system is reasonably likely to **detect** basic Python breakage and lockfile drift before merge *when reviewers wait for CI*, but it is not configured to **prevent** bypass of failing/missing checks, and it cannot contain workflow, secret/data, frontend, or scientific-regression mistakes reliably. Implement first: (1) required status checks/up-to-date merging, (2) secret and prohibited-data guard, (3) real CODEOWNERS plus required owner review, (4) frontend/type/scientific-reference gates as components mature, and (5) Dependabot lockfile/grouping control.
