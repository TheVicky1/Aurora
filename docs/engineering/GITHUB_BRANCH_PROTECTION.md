# Required GitHub branch-protection configuration

Repository metadata confirms the connected account has administrative permission, but the available integration cannot configure rulesets. No branch protection has been changed.

Configure a ruleset targeting `main`:

1. Require a pull request before merging; require one approving review.
2. Dismiss stale approvals when new commits are pushed.
3. Require review from Code Owners **only after** `.github/CODEOWNERS` is updated with the two other confirmed GitHub identities.
4. Require status checks after successful GitHub runs establish their exact names: `Simulator quality (Python 3.12)` and `Analyze Python (python)`.
5. Require branches to be up to date before merge; require conversation resolution.
6. Block force pushes and branch deletion; restrict bypass to repository administrators only if the team explicitly accepts that exception.
7. Require signed commits only after all contributors can meet that requirement.

GitHub-side configuration, first-run check names, repository visibility, and access policy must be verified manually. Do not mark this document's recommendations as enabled configuration.
