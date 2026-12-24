# Tasks: mcp-go-v1-upgrade-v2

- [ ] 1. Review release notes 0.31→1.10 and list breaking changes — DoD: notes in PR.
- [ ] 2. Bump dependency and fix compile errors (depends on 1) — DoD: build and tests green.
- [ ] 3. Add per-tool context timeouts (depends 2) — DoD: hung tool returns error after limit.
- [ ] 4. Validate 24 tools with MCP Inspector and Claude.ai connector (depends 2) — DoD: checklist complete.
- [ ] 5. Deploy via ArgoCD (depends 3, 4) — DoD: healthy pods, MCP smoke test OK.

## Tests
- [ ] T1. `go test -race ./...`
- [ ] T2. Long-running tool call >30s completes.
- [ ] T3. Tool list snapshot equals pre-upgrade snapshot.

## Rollback
Revert go.mod and gitops image tag to the previous version.
