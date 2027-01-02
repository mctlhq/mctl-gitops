# Design: go-toolchain-security-bump-v3

## Current state
See context/architecture.md: Go 1.24, chi 5.2.1, client-go 0.32.

## Proposed solution
Bump go directive, Dockerfile base image and CI toolchain to Go 1.26.12+; update x/net; add a govulncheck CI step.

## Alternatives
- Stay on current version: rejected, leaves known issues open.
- Partial/backport patches: rejected, higher maintenance cost.

## Platform impact
- Migrations: none.
- Backward compatibility: Go 1.x compatibility promise; check client-go 0.32 builds.
- Resource impact: neutral; no expected memory increase in `labs` (flag as risky only if RSS grows in canary).
- Risks and mitigations: staged rollout via ArgoCD with quick revert.
