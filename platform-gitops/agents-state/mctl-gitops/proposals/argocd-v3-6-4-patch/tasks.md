# Tasks: argocd-v3-6-4-patch

- [ ] 1. Audit `resource.selectors` and app names — DoD: report lists no affected resources.
- [ ] 2. Bump pin to v3.6.4 (depends on 1) — DoD: PR merged, admins synced.
- [ ] 3. Verify all Apps Healthy/Synced (depends on 2) — DoD: no OutOfSync caused by upgrade.

## Tests
- [ ] T1. Post-change health and sync status green for all Applications.
- [ ] T2. Compare `labs` memory before/after; no increase.

## Rollback
Git revert the version-pin commit and let ArgoCD resync.
