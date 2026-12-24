# Upgrade mark3labs/mcp-go from 0.31 to 1.10

## Context
mcp-go v1.10.0 (2026-12-16) makes SSE session tool updates atomic, removes the 30s cut-off on Streamable HTTP request handlers, and improves tool listing performance. We are on 0.31, far behind. An earlier proposal with slug `mcp-go-v1-upgrade` exists; this is a refreshed version targeting 1.10. Consistent with ADR 0001 (library stays).

## User stories
- AS an MCP client user I WANT long-running tools (e.g. get_workflow_logs) not cut off SO THAT results are complete.
- AS a maintainer I WANT a current mcp-go SO THAT we receive fixes.

## Acceptance criteria (EARS)
- WHEN a tool call runs longer than 30s THE SYSTEM SHALL keep the Streamable HTTP response open until completion or client cancel.
- WHEN the client lists tools THE SYSTEM SHALL return all 24 tools with unchanged names and schemas.
- WHILE concurrent sessions update tools THE SYSTEM SHALL pass `go test -race`.
- IF a tool fails MCP Inspector validation THEN THE SYSTEM SHALL block the release.

## Out of scope
- New tools, replacing the library, transport changes (ADR 0001).
