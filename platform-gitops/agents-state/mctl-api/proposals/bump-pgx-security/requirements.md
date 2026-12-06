# Upgrade pgx to patched version (>=5.9.2, target 5.11.x)

## Context
pgx 5.8 is affected by critical memory-safety CVE-2026-33815 (fixed in 5.9.0) and low-severity SQLi GHSA-j88v-2chj-qfwx (fixed in 5.9.2). pgx backs identities and audit logs. Related earlier proposals (possible duplicates, reconcile before implementing): pgx-critical-memory-safety-cve, pgx-upgrade-v592, upgrade-pgx-5-11.

## User stories
- AS a platform operator I WANT mctl-api on a patched dependency version SO THAT known vulnerabilities and bugs are not exposed.

## Acceptance criteria (EARS)
- WHEN the build runs THE SYSTEM SHALL resolve the dependency to pgx v5.11.x (min 5.9.2) or newer.
- WHEN the full test suite runs THE SYSTEM SHALL pass without behavior regressions.
- WHILE the service runs in `admins` THE SYSTEM SHALL keep REST and MCP endpoints compatible with current clients.
- IF a post-deploy health check fails THEN THE SYSTEM SHALL be rolled back to the previous image via ArgoCD.
- WHEN a timestamptz is scanned from text THE SYSTEM SHALL return correct values given 5.11 time.Local scan behavior.
- WHEN the DB connection string is parsed THE SYSTEM SHALL connect successfully under libpq-style parsing introduced in 5.11.

## Out of scope
- Other dependency upgrades, router/driver replacement (see architecture.md "What NOT to do").
