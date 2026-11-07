# CI/CD architecture

## Implemented now

`Core CI` runs on pushes and pull requests to `main`: locked dependency install, Ruff lint, Ruff formatting verification, pytest, and Git whitespace validation. It has least-privilege `contents: read`, uses Python 3.12 (the sole supported version in `pyproject.toml`), and pins third-party setup actions to full SHAs. `CodeQL` analyses Python on pushes, pull requests, weekly schedule, and manual dispatch; it uses GitHub's recommended maintained major tag so the security bundle receives updates.

Dependabot proposes weekly Python and GitHub Actions updates as ordinary pull requests. It cannot bypass review or CI. No workflow receives deployment credentials or accesses NASA data.

Local verification parsed all workflow/template YAML and ran the same Python commands as Core CI. `actionlint` is not installed and Go is unavailable on the development host, so no unpinned global tool was installed solely for this review. GitHub-side workflow execution is unverified: the remote has no refs/commits yet, and the local GitHub CLI has no authenticated account. Run `actionlint` from a pinned CI toolchain or install its reviewed release in a later dedicated tooling change.

```mermaid
flowchart LR
  P[Pull request] --> Q[Core CI]
  Q --> L[Ruff lint + format]
  Q --> T[pytest]
  Q --> W[git diff --check]
  P --> S[CodeQL]
  D[Dependabot proposal] --> P
  Q --> G[Required GitHub ruleset — manual configuration]
```

## Deliberately deferred

Type checking is not enabled: this compact Pydantic/FastAPI foundation has no established mypy configuration or baseline. Introduce it with an agreed configuration and fix baseline errors rather than suppressing them. Dataset ingestion validation, scientific-reference tests, regression baselines, Docker, deployment, artifact attestation, staging, and rollback require their corresponding modules/data and are documented in the roadmap.
