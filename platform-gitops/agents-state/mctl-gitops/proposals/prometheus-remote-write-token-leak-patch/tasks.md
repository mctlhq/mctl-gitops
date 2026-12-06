# Tasks: prometheus-remote-write-token-leak-patch

- [ ] 1. Scope check of version and remote_write config — DoD: affected/N-A recorded.
- [ ] 2. If affected, bump pin and adjust external-url settings (depends on 1) — DoD: PR merged.
- [ ] 3. Verify scrape targets and alerts (depends on 2) — DoD: no target down.

## Tests
- [ ] T1. Post-change health and sync status green for all Applications.
- [ ] T2. Compare `labs` memory before/after; no increase.

## Rollback
Git revert the version-pin commit and let ArgoCD resync.
