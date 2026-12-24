# Bump pgx to 5.11 and chi to 5.5

## Context
pgx 5.11 hardens startup parameters (NUL bytes), redacts passwords in connection-string errors and fixes decoder panics; chi 5.5 has small middleware fixes. We are on pgx 5.8 and chi 5.2.1. pgx 5.11 requires Go 1.25+, so this follows the toolchain bump. Existing similar slugs: `upgrade-pgx-5-11`, `upgrade-chi-5-5-realip-audit`; deduplicate at triage.

## User stories
- AS an operator I WANT current DB driver and router SO THAT known panics and leaks are fixed.

## Acceptance criteria (EARS)
- WHEN the service starts THE SYSTEM SHALL parse the existing Postgres DSN identically to before.
- WHEN a DB error includes connection details THE SYSTEM SHALL NOT expose the password.
- WHILE handling requests THE SYSTEM SHALL keep rate limiting and client-IP middleware behaviour unchanged.
- IF DSN parsing differs (libpq-compat changes) THEN THE SYSTEM SHALL fail CI before deployment.

## Out of scope
- ORM adoption, router replacement, pool re-tuning.
