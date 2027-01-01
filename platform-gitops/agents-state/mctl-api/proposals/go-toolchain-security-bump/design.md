# Design: go-toolchain-security-bump

## Current state
Go 1.24 per `context/architecture.md`; no upstream patches.

## Proposed solution
Set `go` directive and `toolchain` in go.mod to 1.26.12, update Dockerfile base image (pin by digest) and CI setup-go. Fix any vet/compile issues from the 1.24→1.26 jump. Add govulncheck to CI.

## Alternatives
- Go 1.27.5: newer, but shorter soak time; revisit later.
- Stay on 1.24 with mitigations (body size limits): does not fix all issues and the line is unsupported.

## Platform impact
- Migrations: none. Backward compatibility: none expected.
- Resource impact: negligible; `labs` not affected (mctl-api runs in `admins`).
- Risks: behaviour changes in net/http defaults; mitigated by test suite and staged rollout via ArgoCD.
