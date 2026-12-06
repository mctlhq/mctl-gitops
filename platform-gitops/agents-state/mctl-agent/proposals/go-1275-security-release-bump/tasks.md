# Tasks: go-1275-security-release-bump

- [ ] 1. Confirm release published; bump go.mod and Dockerfile — DoD: change prepared and reviewed.
- [ ] 2. Run full test suite and build (depends on 1) — DoD: CI green.
- [ ] 3. Open PR and deploy via ArgoCD (depends on 2) — DoD: /healthz and /readyz OK after rollout.

## Tests
- [ ] T1. Existing table-driven tests pass.
- [ ] T2. govulncheck reports no stdlib findings.

## Rollback
Revert the PR and let ArgoCD redeploy the previous image.
