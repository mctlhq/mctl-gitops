# Design: mcp-run-history-unread-state

version-status: unverified, see commit SHA

## Source commits
- mctl-api:7df87fa — fix(mcp): show an unread run history instead of zero run counts
- mctl-api:f02ce68 — related (subject not captured in inbox)
- mctl-api:8fe2024 — related (subject not captured in inbox)

## Current state of documentation
- Existing page: `docs/mcp/tools-reference.md`. Whether it documents run counts for an agent-run tool was not verified. If it shows zero counts as a valid value, that text is outdated.

## Proposed solution
Update `docs/mcp/tools-reference.md`: add a note/subsection under the affected agent-run tool entry describing the "unread" state. Remove or adjust any statement implying zero counts on read failure. No sidebar change.

## Alternatives
- Troubleshooting page entry: dropped, a note beside the tool is where readers look.
- Generic "error handling" section covering all tools: dropped, only one tool is known to be affected.

## Impact
- No sidebar/nav change; no diagrams.
- Versioning: main; unverified in production.
