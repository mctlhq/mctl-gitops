# Design: mcp-go-1-9-upgrade

## Current state
mcp-go 0.31 serves 24 tools over Streamable HTTP (context/architecture.md, ADR 0001).

## Proposed solution
Bump to v1.9.0 and adapt to API changes across the 0.x→1.x jump (server constructors, handler signatures, session hooks). Keep tool schemas identical; diff the tools/list output before and after. Validate with MCP Inspector and a Claude.ai connector test. Check that tool handlers honor context cancellation.

## Alternatives
- Stay on 0.31: misses reliability fixes; leaves backlog growing.
- Custom JSON-RPC / gRPC: rejected by ADR 0001.

## Platform impact
- Migrations: none. Compatibility: tools/list snapshot must match.
- Resources: session cleanup should lower memory; `labs` unaffected.
- Risks: API breakage across a large jump; mitigate with snapshot tests and staged rollout.
