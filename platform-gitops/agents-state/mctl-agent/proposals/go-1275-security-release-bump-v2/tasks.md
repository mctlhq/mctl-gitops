# Tasks: go-1275-security-release-bump-v2

- [ ] 1. Bump go/toolchain directive and Dockerfile base image to the patched release — DoD: build succeeds.
- [ ] 2. (depends on 1) Update golang.org/x/net to v0.64.0 and tidy — DoD: go.sum updated.
- [ ] 3. (depends on 2) Run govulncheck — DoD: no reachable findings for the listed advisories.

## Tests
- [ ] T1. Full `go test ./...` passes.
- [ ] T2. /healthz and /readyz return 200 after deploy.

## Rollback
Revert the PR / redeploy the previous image tag via ArgoCD.
