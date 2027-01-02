# Tasks: go-toolchain-security-bump-v3

- [ ] 1. Bump go.mod, Dockerfile and CI to Go 1.26.12+ — DoD: build passes.
- [ ] 2. Update golang.org/x/net to >=0.64 (depends on 1) — DoD: go.sum updated.
- [ ] 3. Add govulncheck CI gate (depends on 1) — DoD: CI step runs and passes.
- [ ] 4. Canary rollout in admins (depends on 2, 3) — DoD: healthy for 24h.

## Tests
- [ ] T1. Full unit/integration suite passes — DoD: CI green.
- [ ] T2. Smoke test of REST and MCP endpoints on a canary — DoD: no errors, memory within 10% of baseline.

## Rollback
Revert the gitops image tag / go.mod change and let ArgoCD resync.
