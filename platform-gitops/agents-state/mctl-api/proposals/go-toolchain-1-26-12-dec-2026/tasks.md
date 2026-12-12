# Tasks: go-toolchain-1-26-12-dec-2026

- [ ] 1. Bump go directive and Dockerfile builder digest to 1.26.12 — DoD: builds locally and in CI.
- [ ] 2. Fix any vet/compile breakage (depends on 1) — DoD: `go vet` and `go build ./...` clean.
- [ ] 3. Run govulncheck (depends on 1) — DoD: no reachable stdlib findings.
- [ ] 4. Deploy via gitops to `admins` (depends on 2, 3) — DoD: ArgoCD healthy, /healthz OK, /mcp lists 24 tools.

## Tests
- [ ] T1. Full unit/integration suite passes.
- [ ] T2. Auth smoke: GitHub PAT, Dex JWT, OAuth JWT.
- [ ] T3. Oversized JSON/multipart header requests are handled without CPU/memory spikes.

## Rollback
Revert the gitops image tag to the previous version; ArgoCD resyncs.
