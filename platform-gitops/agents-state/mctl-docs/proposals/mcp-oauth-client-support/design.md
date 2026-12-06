# Design: mcp-oauth-client-support

version-status: unverified, see commit SHA

## Source commits
- mctl-gitops:391d716 — mctl-alice: admit opencode.ai OAuth client
- mctl-gitops:9517826 — limit OAuth client hosts
- mctl-gitops:525e271 — mctl-api allows Grok connector OAuth callback

(Subjects paraphrased from the 2026-12-05 inbox; commit diffs not inspected.)

## Current state of documentation
- Existing page: `docs/mcp/connecting.md`. Per `context/docs-tree.md` (2026-04-27 snapshot) it covers connecting to the MCP server; it has no list of supported OAuth clients. Current text was not re-read in this run, so the insertion point is a TODO for the implementer.

## Proposed solution
Update `docs/mcp/connecting.md`: add a "Supported OAuth clients" section (table: client, status, notes) and a short note that OAuth client hosts are restricted. No sidebar change.

## Alternatives
- New standalone "clients" page: dropped, only two entries and a short note.
- Wait for authors to confirm before documenting: partially adopted via TODO markers rather than blocking the proposal.

## Impact
- No sidebar/nav change; no diagrams.
- Versioning: applies to main; unverified in production.
