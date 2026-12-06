# Explain "unread" run history in MCP agent-run output

version-status: unverified, see commit SHA (mcp__mctl__* unavailable)

## Context
mctl-api 7df87fa ("fix(mcp): show an unread run history instead of zero run counts", 2026-12-04), with related f02ce68 and 8fe2024, changed MCP agent-run output. When the cluster read fails, the output now shows an explicit "unread" history state instead of misleading zero run counts. Diffs were not available to the spec-writer; the affected tool name, field names and exact wording are unknown.

`docs/mcp/tools-reference.md` may describe run counts; this was not verified. The implementer must read the current page and locate the affected tool before applying.

## User stories
- AS a developer using MCP agent tools I WANT to know what "unread" means SO THAT I do not conclude an agent has never run when the read failed.

## Acceptance criteria (EARS)
- WHEN a reader opens the affected tool entry in `docs/mcp/tools-reference.md` THE SYSTEM SHALL explain that run history can be "unread" when the cluster read fails.
- WHEN history is unread THE SYSTEM SHALL state that zero counts are no longer shown and the state is not "no runs".
- IF a reader sees "unread" THEN THE SYSTEM SHALL advise retrying, with `<TODO: confirm with author of 7df87fa>` for any further guidance.
- WHEN the tool name or output shape is unknown THE SYSTEM SHALL use `<TODO: confirm with author of 7df87fa>` markers rather than guesses.

## Out of scope
- Cluster read failure root causes.
- Other MCP tool output changes.
