# Adopt mcp-go per-session tool-call rate limiting

## Context
mcp-go v1.9.0 adds per-session tool-call rate limiting (#1435). mctl-api limits only at the HTTP layer (httprate), so one authenticated session can issue many expensive write-tool calls within the HTTP limit.

## User stories
- AS a platform operator I WANT per-session tool-call limits SO THAT a single agent cannot flood workflows or gitops writes.

## Acceptance criteria (EARS)
- WHEN a session exceeds the configured tool-call rate THE SYSTEM SHALL return a rate-limit error for that call.
- WHILE a session is within limits THE SYSTEM SHALL execute tools unchanged.
- WHEN a session ends THE SYSTEM SHALL release its limiter state.
- IF limit configuration is absent THEN THE SYSTEM SHALL use a conservative default, with a higher limit for read tools than write tools.

## Out of scope
- Cross-session or per-tenant global quotas.
