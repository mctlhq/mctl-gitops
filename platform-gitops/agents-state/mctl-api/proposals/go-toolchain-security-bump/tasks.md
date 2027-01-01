# Tasks: go-toolchain-security-bump

- [ ] 1. Bump go.mod go/toolchain directives to 1.26.12 — DoD: `go build ./...` passes.
- [ ] 2. Update Dockerfile base image digest and CI Go version (depends on 1) — DoD: CI green.
- [ ] 3. Add govulncheck CI step (depends on 1) — DoD: step runs and reports no stdlib vulns.
- [ ] 4. Deploy via mctl-gitops/ArgoCD (depends on 2, 3) — DoD: pods healthy, /metrics and MCP smoke test OK.

## Tests
- [ ] T1. Full unit/integration suite.
- [ ] T2. Smoke test of REST auth flows (PAT, Dex JWT, OAuth JWT) and MCP initialize/tools list.

## Rollback
Revert the gitops image tag to the previous digest; ArgoCD sync.
