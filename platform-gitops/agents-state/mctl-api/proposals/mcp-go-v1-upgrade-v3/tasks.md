# Tasks: mcp-go-v1-upgrade-v3

- [ ] 1. Read 0.31→1.10 migration notes and list API breaks — DoD: list in PR.
- [ ] 2. Bump and adapt code (depends on 1) — DoD: build passes.
- [ ] 3. Add long-running tool test >30s (depends on 2) — DoD: test passes.
- [ ] 4. Validate 24 tools with MCP Inspector — DoD: all respond as before.
- [ ] 5. Staged rollout — DoD: healthy 24h.

## Tests
- [ ] T1. Full unit/integration suite passes — DoD: CI green.
- [ ] T2. Smoke test of REST and MCP endpoints on a canary — DoD: no errors, memory within 10% of baseline.

## Rollback
Revert the gitops image tag / go.mod change and let ArgoCD resync.
