# Tasks: go-toolchain-security-bump

- [ ] 1. Bump go directive and Docker builder image to Go 1.26.12+ — DoD: image builds.
- [ ] 2. Update golang.org/x/net to >= v0.65.0 and tidy (depends on 1) — DoD: go.mod updated, build green.
- [ ] 3. Add govulncheck CI step (depends on 1) — DoD: CI fails on reachable vulns.
- [ ] 4. Deploy via mctl-gitops to admins, observe 24h (depends on 2,3) — DoD: no error-rate increase.

## Tests
- [ ] T1. Full unit/integration suite passes.
- [ ] T2. Smoke test REST auth flows (PAT, Dex JWT, OAuth JWT) and /mcp.

## Rollback
Revert the gitops image tag to the previous version; ArgoCD syncs.
