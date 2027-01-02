# Design: mcp-public-url-in-workspace-access

## Source commits
- mctl-portal:807fe08 - fix(tenant): show customers the public MCP URL (touches `plugins/tenant-backend/src/workspaceAccess.ts` and mctl-portal `docs/workspace-access.md`)

version-status: unverified, see commit SHA. Sibling clones were unavailable; facts are from the inbox only.

## Current state of documentation
- `docs/mcp/connecting.md` (exists): may or may not quote an MCP URL; not read.
- `docs/getting-started/index.md` (exists): same.

## Proposed solution
First grep both pages for the MCP URL and any in-cluster address. If stale, apply the UPDATE in `proposed-content.md`; if already correct, close as not needed (only add the optional note).

## Alternatives
- New page on workspace access: dropped, too small.
- Skip entirely: rejected until the pages are checked.

## Impact
- Sidebar/nav: none. Mermaid: not needed.
- Versioning: portal >= 4.32.2 once deployment is confirmed.
