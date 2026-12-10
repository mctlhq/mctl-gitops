# Tasks: argo-rollouts-v1-10-2-security-patch

- [ ] 1. Determine current version and diff changelog/CRDs — DoD: notes recorded.
- [ ] 2. Bump pin to v1.10.2 (depends on 1) — DoD: PR merged.
- [ ] 3. Verify Rollouts in admins then other tenants (depends on 2) — DoD: all Healthy.

## Tests
- [ ] T1. Post-change health and sync status green for all Applications.
- [ ] T2. Compare `labs` memory before/after; no increase.

## Rollback
Git revert the version-pin commit and let ArgoCD resync.
