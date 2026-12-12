# Tasks: argocd-v3-6-6-helm-schema-patch

- [ ] 1. Confirm fixed version and read release/upgrade notes — DoD: version pinned in proposal PR description.
- [ ] 2. Audit all charts for external $ref in values.schema.json — DoD: findings recorded in the PR.
- [ ] 3. Bump version in gitops manifests (depends on 1, 2) — DoD: PR merged, ArgoCD synced.
- [ ] 4. Verify post-rollout (depends on 3) — DoD: all apps Healthy/Synced, no new errors in logs.

## Tests
- [ ] T1. Render all charts/apps in dry-run against the new version.
- [ ] T2. Confirm an app with same-document $ref still renders.

## Rollback
Revert the version-bump commit; ArgoCD reconciles to the previous version.
