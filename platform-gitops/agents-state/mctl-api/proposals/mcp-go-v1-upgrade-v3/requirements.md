# Upgrade mcp-go to 1.10

## Context
mcp-go 0.31 predates the fix for Streamable HTTP handlers being cut off after 30s and SSE concurrency issues, affecting long-running tools like get_workflow_logs. Note: earlier similar proposals exist in the backlog (see proposal-backlog-consolidation); this one supersedes them for the 2027-01-02 state.

## User stories
- AS a platform operator I WANT Upgrade mcp-go to 1.10 SO THAT the service stays secure and supported.

## Acceptance criteria (EARS)
- WHEN the service starts THE SYSTEM SHALL serve all 24 MCP tools using mcp-go v1.10.0.
- WHEN a tool call runs longer than 30 seconds THE SYSTEM SHALL keep the handler running until completion.
- WHEN the Claude.ai connector authenticates THE SYSTEM SHALL complete OAuth PKCE as before.
- WHILE the change rolls out THE SYSTEM SHALL keep /readyz healthy and the `labs` tenant memory usage no higher than before.
- IF any smoke test fails THEN THE SYSTEM SHALL abort the rollout and revert to the previous image.

## Out of scope
- Router replacement, ORM adoption, or MCP transport changes (see context/architecture.md).
