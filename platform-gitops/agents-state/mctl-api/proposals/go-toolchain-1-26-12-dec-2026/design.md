# Design: go-toolchain-1-26-12-dec-2026

## Current state
Go 1.24 modules (see context/architecture.md); 1.24 no longer receives security fixes.

## Proposed solution
Bump `go` directive/toolchain and Dockerfile builder image (digest-pinned) to 1.26.12 (conservative) and rebuild. Run govulncheck, unit tests and smoke tests of auth flows and /mcp. Roll out via mctl-gitops/ArgoCD in `admins`.

## Alternatives
- Go 1.27.5: newer, more behavior drift; choose if 1.26 line is unacceptable.
- Stay on 1.24 with mitigations: unpatched, rejected.

## Platform impact
- Migrations: none. Compatibility: Go 1 promise; check go.mod dependency minimums.
- Resources: no meaningful change; `labs` unaffected.
- Risks: stricter stdlib parsing may reject odd client headers; mitigate with smoke tests and staged rollout.
