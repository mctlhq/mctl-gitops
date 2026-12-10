# Design: go-1275-security-release-bump

## Current state
See context/architecture.md (Go 1.24 stack, chi router, SQLite, Anthropic diagnose calls; version 1.5.0).

## Proposed solution
After 8 Dec, update go.mod toolchain directive and Dockerfile base image to Go 1.27.5 (or 1.26.12 if on the 1.26 line), rebuild, and review release notes for affected packages.

## Alternatives
- Do nothing: rejected, leaves known risk open.
- Pin only in CI without runtime change: rejected, does not protect the deployed binary.

## Platform impact
- Migrations: none.
- Backward compatibility: preserved.
- Resource impact: negligible; no effect on `labs`.
- Risks and mitigations: regression risk mitigated by CI tests and image rollback.
