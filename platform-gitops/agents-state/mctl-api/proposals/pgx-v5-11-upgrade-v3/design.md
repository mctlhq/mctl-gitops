# Design: pgx-v5-11-upgrade-v3

## Current state
See context/architecture.md: pgx/v5 5.8 for identities and audit logs.

## Proposed solution
Upgrade pgx to 5.11 after the Go bump (min Go 1.25); audit DSN format (escapes, bracketed IPv6, + in query values); verify date/timestamptz handling in audit queries.

## Alternatives
- Stay on current version: rejected, leaves known issues open.
- Partial/backport patches: rejected, higher maintenance cost.

## Platform impact
- Migrations: none.
- Backward compatibility: DSN parsing and timestamptz location (time.Local) change; audit queries.
- Resource impact: neutral; no expected memory increase in `labs` (flag as risky only if RSS grows in canary).
- Risks and mitigations: staged rollout via ArgoCD with quick revert.
