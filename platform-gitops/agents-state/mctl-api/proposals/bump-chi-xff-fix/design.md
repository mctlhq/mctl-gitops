# Design: bump-chi-xff-fix

## Current state
Currently chi v5.2.1 with httprate 0.15 (see context/architecture.md).

## Proposed solution
Bump the module to chi v5.5.0 (min 5.4.0) in go.mod, run `go mod tidy`, fix compile or behavior changes, run govulncheck, release via mctl-gitops/ArgoCD.

## Alternatives
- Pin a minimal patched version only: smaller diff, but leaves us behind on further fixes.
- Defer: leaves the known issue open.

## Platform impact
- Migrations: none.
- Backward compatibility: review release notes for behavior changes.
- Resource impact: negligible; `admins` only, no added memory for `labs`.
- Risks: behavior changes in upgrade; mitigated by tests and staged rollout.
