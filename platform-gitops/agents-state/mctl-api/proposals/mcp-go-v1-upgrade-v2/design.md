# Design: mcp-go-v1-upgrade-v2

## Current state
mcp-go 0.31, 24 tools, Streamable HTTP, OAuth PKCE (see `context/architecture.md`, ADR 0001).

## Proposed solution
Bump to v1.10.0, fix API changes across the 0.31→1.x jump (read release notes per minor), keep handler signatures and tool schemas stable, run race tests and MCP Inspector over all 24 tools, and set explicit server/proxy timeouts now that the 30s cut-off is gone.

## Alternatives
- Stepwise bumps through each minor: safer but slower; use only if the direct jump has many breaks.
- Stay on 0.31: keeps known concurrency/timeouts issues.

## Platform impact
- Migrations: none. Backward compatibility: tool names/schemas preserved; verify with Inspector and Claude.ai connector.
- Resource impact: neutral or slightly lower; `labs` unaffected.
- Risks: removed 30s cut-off may let hung handlers linger; mitigate with per-tool context timeouts.
