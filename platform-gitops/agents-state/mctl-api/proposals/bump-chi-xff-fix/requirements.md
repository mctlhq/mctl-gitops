# Upgrade chi to >=5.4.0 and audit client-IP handling

## Context
chi <=5.3.2 has X-Forwarded-For spoofing in ClientIPFromXFF (GHSA-j6qf-3m9c-vwj3). If rate limiting or audit logs use client IP, they can be evaded or forged. Related earlier proposals (possible duplicates, reconcile before implementing): chi-security-patch, chi-upgrade-v525, upgrade-chi-5-5-realip-audit, pgx-chi-bumps-realip-audit.

## User stories
- AS a platform operator I WANT mctl-api on a patched dependency version SO THAT known vulnerabilities and bugs are not exposed.

## Acceptance criteria (EARS)
- WHEN the build runs THE SYSTEM SHALL resolve the dependency to chi v5.5.0 (min 5.4.0) or newer.
- WHEN the full test suite runs THE SYSTEM SHALL pass without behavior regressions.
- WHILE the service runs in `admins` THE SYSTEM SHALL keep REST and MCP endpoints compatible with current clients.
- IF a post-deploy health check fails THEN THE SYSTEM SHALL be rolled back to the previous image via ArgoCD.
- WHEN a request carries a spoofed X-Forwarded-For THE SYSTEM SHALL derive client IP only from trusted proxy headers.
- WHEN rate limiting is applied THE SYSTEM SHALL key on the validated client IP.

## Out of scope
- Other dependency upgrades, router/driver replacement (see architecture.md "What NOT to do").
