# Move build toolchain to Go 1.26.12 (or 1.27.5)

## Context
Go 1.26.12 and 1.27.5 (Dec 8, 2026) fix six stdlib CVEs in net/http, mime/multipart and encoding/json (CVE-2026-97044/47/48/49/50/53), plus CVE-2026-56853 for h2c. mctl-api (Go 1.24) parses untrusted JSON, headers and multipart on a public endpoint.

## User stories
- AS a platform operator I WANT the service built with a patched Go toolchain SO THAT public endpoints are not DoS-able via known stdlib flaws.

## Acceptance criteria (EARS)
- WHEN the image is built THE SYSTEM SHALL use Go 1.26.12 or later (or 1.27.5 or later).
- WHEN govulncheck runs in CI THE SYSTEM SHALL report no reachable stdlib vulnerabilities.
- WHILE the service runs THE SYSTEM SHALL keep all existing REST and MCP endpoints behaviorally unchanged.
- IF the test suite fails on the new toolchain THEN THE SYSTEM SHALL NOT be deployed.

## Out of scope
- Dependency bumps (chi, pgx, mcp-go) — separate proposals.
