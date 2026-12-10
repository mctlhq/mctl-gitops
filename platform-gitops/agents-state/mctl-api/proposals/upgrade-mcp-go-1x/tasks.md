# Tasks: upgrade-mcp-go-1x

- [ ] 1. Read release notes for mcp-go v1.7.x and list breaking changes — DoD: notes in PR description.
- [ ] 2. Bump go.mod and tidy (depends on 1) — DoD: builds cleanly.
- [ ] 3. Fix regressions (depends on 2) — DoD: `go test ./...` green.
- [ ] 4. Run govulncheck (depends 2) — DoD: advisory no longer reported.
- [ ] 5. Release through gitops (depends 3,4) — DoD: ArgoCD app healthy.

## Tests
- [ ] T1. Existing unit/integration tests pass.
- [ ] T2. Smoke test REST and MCP endpoints.

## Rollback
Revert the commit / image tag in mctl-gitops; ArgoCD syncs the previous version.
