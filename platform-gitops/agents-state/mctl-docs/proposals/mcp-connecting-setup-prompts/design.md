# Design: mcp-connecting-setup-prompts

version-status: mctl-web 7.35.2 in prod (gitops 8049837)

## Source commits
- mctl-web:63d6263, c4d3278, 2fc8700, 517754c — interactive 3D MCP apps room, easier MCP setup, copyable setup prompts
- mctl-web:ed54e7a — connect the app directory to the interactive release demo

## Current state of documentation
- docs/mcp/connecting.md exists per docs-tree; body not verified, likely lacks the mctl.ai setup prompts and apps directory.

## Proposed solution
UPDATE docs/mcp/connecting.md: add a short tip near the top pointing to the mctl.ai setup flow and a "Discover apps" subsection. Link out rather than duplicate prompt text. No sidebar change.

## Alternatives
- New page for the apps directory: dropped, it lives on mctl.ai and would go stale.
- Embed prompts in docs: dropped, duplication drifts.

## Impact
- No sidebar/nav change; no mermaid.
- Depends on the auth proposal if connecting.md also mentions PAT bearer (see auth-github-bearer-deprecation).
