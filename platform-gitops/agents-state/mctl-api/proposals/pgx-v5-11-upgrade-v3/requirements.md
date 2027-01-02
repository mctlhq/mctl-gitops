# Upgrade pgx to 5.11

## Context
pgx 5.8 lacks credential redaction in errors, NUL-byte rejection and panic-free codecs added in 5.11. Note: earlier similar proposals exist in the backlog (see proposal-backlog-consolidation); this one supersedes them for the 2027-01-02 state.

## User stories
- AS a platform operator I WANT Upgrade pgx to 5.11 SO THAT the service stays secure and supported.

## Acceptance criteria (EARS)
- WHEN the service connects to Postgres THE SYSTEM SHALL use pgx v5.11.0 or newer.
- WHEN a connection string error occurs THE SYSTEM SHALL NOT include the password in logs.
- WHEN the configured DSN is parsed THE SYSTEM SHALL connect successfully under libpq-compatible parsing.
- WHILE the change rolls out THE SYSTEM SHALL keep /readyz healthy and the `labs` tenant memory usage no higher than before.
- IF any smoke test fails THEN THE SYSTEM SHALL abort the rollout and revert to the previous image.

## Out of scope
- Router replacement, ORM adoption, or MCP transport changes (see context/architecture.md).
