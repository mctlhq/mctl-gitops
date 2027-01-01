# Design: pgx-v5-11-upgrade

## Current state
pgx/v5 5.8 pool for identities and audit logs (context/architecture.md).

## Proposed solution
Depends on go-toolchain-security-bump (Go >= 1.25). Run `go get github.com/jackc/pgx/v5@v5.11.0`, validate the production DSN with a parse test, check stricter date handling for audit-log queries.

## Alternatives
- Stay on 5.8: misses hardening.
- Move to an ORM: rejected per architecture (loss of query control).

## Platform impact
- Migrations: none. Compatibility: DSN parsing and date rejection are the breaking points.
- Resource impact: none for `labs`.
- Risks: DSN mismatch (mitigate with parse test; staged rollout).
