# Tasks: argocd-generatename-hook-blacklist-bypass

- [ ] 1. Confirm fixed version and read release/upgrade notes — DoD: version pinned in proposal PR description.
- [ ] 2. Audit AppProjects and hooks using generateName — DoD: findings recorded in the PR.
- [ ] 3. Bump version in gitops manifests (depends on 1, 2) — DoD: PR merged, ArgoCD synced.
- [ ] 4. Verify post-rollout (depends on 3) — DoD: all apps Healthy/Synced, no new errors in logs.

## Tests
- [ ] T1. Render all charts/apps in dry-run against the new version.
- [ ] T2. Attempt a generateName-only delete hook of a blacklisted kind and confirm denial.

## Rollback
Revert the version-bump commit; ArgoCD reconciles to the previous version.
