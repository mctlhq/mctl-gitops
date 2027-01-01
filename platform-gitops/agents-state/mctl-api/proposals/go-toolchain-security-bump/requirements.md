# Move build toolchain to a patched Go release

## Context
The Go security release of 2026-12-08 (1.27.5 / 1.26.12) fixes six stdlib issues (CVE-2026-97044/47/48/49/50/53) in net/http, mime/multipart, httputil and encoding/json. mctl-api is on Go 1.24, which is out of upstream support, so no patch exists on that line.

Note: similar proposals exist (e.g. `go-toolchain-1-26-12-dec-2026`); this one should be merged/deduplicated with them at triage.

## User stories
- AS a platform operator I WANT mctl-api built with a patched Go SO THAT public endpoints are not exposed to known DoS issues.

## Acceptance criteria (EARS)
- WHEN the service image is built THE SYSTEM SHALL use Go 1.26.12 or newer (or 1.27.5+).
- WHEN CI runs THE SYSTEM SHALL run `govulncheck ./...` and fail on stdlib findings.
- WHILE the service runs in `admins` THE SYSTEM SHALL pass all existing REST and MCP tests.
- IF the upgrade breaks a build or test THEN THE SYSTEM SHALL keep the previous image deployed until fixed.

## Out of scope
- Dependency bumps (separate proposals), router or framework changes.
