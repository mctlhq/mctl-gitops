# Tasks: pgx-v5-11-upgrade-v3

- [ ] 1. Audit current DSN against libpq parsing rules — DoD: documented OK.
- [ ] 2. Bump pgx to 5.11 (depends on go-toolchain-security-bump-v3) — DoD: build passes.
- [ ] 3. Verify timestamp handling in audit log code — DoD: tests cover UTC round-trip.
- [ ] 4. Canary rollout — DoD: no DB errors for 24h.

## Tests
- [ ] T1. Full unit/integration suite passes — DoD: CI green.
- [ ] T2. Smoke test of REST and MCP endpoints on a canary — DoD: no errors, memory within 10% of baseline.

## Rollback
Revert the gitops image tag / go.mod change and let ArgoCD resync.
