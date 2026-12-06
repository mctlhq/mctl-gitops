# Design: upgrade-mcp-go-1x

## Current state
Currently mcp-go v0.31, 24 tools (ADR 0001) (see context/architecture.md).

## Proposed solution
Bump the module to mcp-go v1.7.x in go.mod, run `go mod tidy`, fix compile or behavior changes, run govulncheck, release via mctl-gitops/ArgoCD.

## Alternatives
- Pin a minimal patched version only: smaller diff, but leaves us behind on further fixes.
- Defer: leaves the known issue open.

## Platform impact
- Migrations: none.
- Backward compatibility: review release notes for behavior changes.
- Resource impact: negligible; `admins` only, no added memory for `labs`.
- Risks: behavior changes in upgrade; mitigated by tests and staged rollout.
