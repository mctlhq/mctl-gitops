# Design: pgx-chi-minor-bumps

## Current state
pgx/v5 5.8, chi/v5 5.2.1 (see `context/architecture.md`).

## Proposed solution
Bump both after the Go toolchain bump. Audit the production DSN against pgx 5.11 libpq-compatible parsing (`+` literal, bracketed IPv6, repeated params, escaped backslashes). Audit any use of ClientIP/RealIP middleware and Retry-After behaviour with httprate. Check chi advisories GO-2026-6823/6824 are resolved.

## Alternatives
- Bump only pgx: leaves chi advisories unchecked.
- Defer: leaves known decoder panics.

## Platform impact
- Migrations: none. Compatibility: DSN parsing is the main risk.
- Resource impact: none; `labs` unaffected.
- Risks: DSN breakage; mitigated by a startup parse test with the real DSN shape.
