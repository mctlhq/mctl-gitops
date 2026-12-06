# Design: anthropic-sdk-v218-upgrade

## Current state
See context/architecture.md (Go 1.24 stack, chi router, SQLite, Anthropic diagnose calls; version 1.5.0).

## Proposed solution
First verify the SDK is used (go.mod). If not, close as no-op. Otherwise bump to v2.18.0 and replace type assertions on *url.Error with errors.As.

## Alternatives
- Do nothing: rejected, leaves known risk open.
- Pin only in CI without runtime change: rejected, does not protect the deployed binary.

## Platform impact
- Migrations: none.
- Backward compatibility: preserved.
- Resource impact: negligible; no effect on `labs`.
- Risks and mitigations: regression risk mitigated by CI tests and image rollback.
