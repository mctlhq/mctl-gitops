# Design: mcp-per-session-rate-limit

## Current state
Only httprate on HTTP requests (context/architecture.md). No tool-level limiting.

## Proposed solution
After the mcp-go 1.9.0 upgrade, enable the built-in per-session limiter, keyed by session ID (optionally tenant+user as custom key). Limits via env vars; separate read/write budgets. Denials return an MCP tool error and increment a Prometheus counter `mcp_tool_ratelimited_total`.

## Alternatives
- Custom middleware: duplicates library feature.
- Rely on httprate only: no per-tool granularity.

## Platform impact
- Migrations: none. Backward compatible; defaults permissive enough for normal use.
- Resources: small in-memory state per session; negligible for `labs`.
- Risks: legitimate bursts throttled; mitigate via metrics and tunable env vars.
