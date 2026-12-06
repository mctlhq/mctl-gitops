# Bump Go toolchain to 1.27.5

## Context
The Go team pre-announced Go 1.27.5/1.26.12 for 8 Dec 2026 fixing six private stdlib CVEs (CVE-2026-97044, -97047, -97048, -97049, -97050, -97053). The service is an HTTP server exposed to webhooks and MCP.

## User stories
- AS a platform operator I WANT the Go toolchain bumped promptly after release SO THAT the service stays secure and stable.

## Acceptance criteria (EARS)
- WHEN the change is merged THE SYSTEM SHALL build and pass all existing tests.
- WHEN Go 1.27.5 is published THE SYSTEM SHALL behave as described in design.md.
- IF the change causes a test or health-check regression THEN THE SYSTEM SHALL be rolled back to the previous image.
- WHILE running in tenant `admins` THE SYSTEM SHALL not increase memory usage noticeably (`labs` is memory constrained and is not affected).

## Out of scope
- Changes to circuit breaker thresholds, SQLite, or skill architecture.
