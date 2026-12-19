# Tasks: argocd-v3-6-7-secondary-hardening

- [ ] 1. Grep manifests for the four behaviours — DoD: findings listed.
- [ ] 2. Migrate any dependent config (depends on 1) — DoD: none remain.
- [ ] 3. Check repo-server logs after rollout (depends on argocd-v3-6-7-rce-patch task 3) — DoD: no new errors.

## Tests
- [ ] T1. Sync a Kustomize app and a Helm app in admins successfully.

## Rollback
Revert the version-pin commit in this repo; ArgoCD/Argo Workflows reconcile back to the previous version.
