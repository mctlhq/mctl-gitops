# Upgrade Go toolchain and golang.org/x/net to patched versions

## Context
mctl-api runs on Go 1.24, which no longer receives security fixes. Go 1.27.5/1.26.12 (2026-12-08) fixed six CVEs (net/http form parsing allocations, IDNA CPU, ReverseProxy trailers, HTTPS proxy leak, encoding/json) and x/net v0.60-0.65 fixed HTTP/2 DoS/smuggling CVEs. The API is public (api.mctl.ai).

## User stories
- AS a platform operator I WANT a supported, patched Go toolchain SO THAT the public API is not exposed to known DoS CVEs.

## Acceptance criteria (EARS)
- WHEN the service is built THE SYSTEM SHALL use Go 1.26.12 or newer and golang.org/x/net v0.65.0 or newer.
- WHEN CI runs THE SYSTEM SHALL run govulncheck and fail on reachable vulnerabilities.
- WHILE deployed THE SYSTEM SHALL keep all existing REST and MCP endpoints behaviorally unchanged.
- IF a regression is detected after rollout THEN THE SYSTEM SHALL be rolled back to the previous image via ArgoCD.

## Out of scope
- Dependency upgrades other than x/net and those forced by the Go bump (pgx, mcp-go have separate proposals).
