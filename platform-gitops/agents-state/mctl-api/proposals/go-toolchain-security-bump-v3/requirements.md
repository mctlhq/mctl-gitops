# Upgrade Go toolchain and x/net

## Context
Go 1.24 is unsupported and lacks fixes from the Nov and Dec 2026 Go security releases (18 CVEs, incl. net/http DoS and form parsing). Note: earlier similar proposals exist in the backlog (see proposal-backlog-consolidation); this one supersedes them for the 2027-01-02 state.

## User stories
- AS a platform operator I WANT Upgrade Go toolchain and x/net SO THAT the service stays secure and supported.

## Acceptance criteria (EARS)
- WHEN the service is built THE SYSTEM SHALL use Go 1.26.12 or newer.
- WHEN dependencies are resolved THE SYSTEM SHALL use golang.org/x/net v0.64 or newer.
- WHEN CI runs THE SYSTEM SHALL execute govulncheck and fail on reachable vulnerabilities.
- WHILE the change rolls out THE SYSTEM SHALL keep /readyz healthy and the `labs` tenant memory usage no higher than before.
- IF any smoke test fails THEN THE SYSTEM SHALL abort the rollout and revert to the previous image.

## Out of scope
- Router replacement, ORM adoption, or MCP transport changes (see context/architecture.md).
