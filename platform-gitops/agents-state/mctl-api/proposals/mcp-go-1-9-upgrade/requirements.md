# Upgrade mark3labs/mcp-go from 0.31 to v1.9.0

## Context
mcp-go v1.9.0 (Dec 11) contains protocol reliability fixes: null request IDs rejected, SSE tool handlers cancelled when sessions end, SSE whitespace preserved, large-int progress tokens, OAuth token refresh. We run 0.31 (ADR 0001). The MCP endpoint serves Claude.ai connectors.

## User stories
- AS an MCP client user I WANT reliable Streamable HTTP sessions SO THAT tool calls don't hang or leak.
- AS an operator I WANT fewer leaked goroutines on disconnect SO THAT memory stays flat.

## Acceptance criteria (EARS)
- WHEN a client sends a request with a null ID THE SYSTEM SHALL reject it with a JSON-RPC error.
- WHEN a session ends during a tool call THE SYSTEM SHALL cancel the handler context.
- WHILE upgraded THE SYSTEM SHALL keep exposing all 24 tools with unchanged names and schemas and MCP spec 2025-06-18 compatibility.
- IF any tool fails MCP Inspector validation THEN THE SYSTEM SHALL NOT be released.

## Out of scope
- Replacing mcp-go (rejected by ADR 0001); rate limiting (separate proposal).
