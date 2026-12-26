# Upgrade mark3labs/mcp-go from 0.31 to 1.10

## Context
v1.10.0 makes SSE tool updates atomic and removes the 30s cut-off of Streamable HTTP handlers, relevant for long-running tools such as get_workflow_logs. ADR 0001 keeps mcp-go as our MCP library and requires re-validating all 24 tools on each bump.

## User stories
- AS an MCP client user I WANT long-running tool calls to complete SO THAT workflow logs are not truncated.

## Acceptance criteria (EARS)
- WHEN the service builds THE SYSTEM SHALL use mcp-go v1.10.0 or newer.
- WHEN a tool call runs longer than 30 seconds THE SYSTEM SHALL keep the Streamable HTTP response open until completion.
- WHEN the MCP Inspector exercises each of the 24 tools THE SYSTEM SHALL return responses matching the pre-upgrade schemas.
- WHILE write tools execute THE SYSTEM SHALL still enforce org membership checks.
- IF validation of any tool fails THEN THE SYSTEM SHALL NOT be promoted beyond staging.

## Out of scope
- Replacing mcp-go, gRPC transport (see ADR 0001).
