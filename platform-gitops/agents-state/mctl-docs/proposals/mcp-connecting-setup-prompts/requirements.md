# Document copyable setup prompts and the MCP apps directory

version-status: mctl-web 7.35.2 confirmed in prod via gitops bump 8049837; commits cited from the inbox.

## Context
mctl-web commits 63d6263, c4d3278, 2fc8700, 517754c (2026-12-16..17) added an interactive 3D room to explore MCP apps on mctl.ai, easier MCP setup and copyable setup prompts for connecting MCP clients. ed54e7a (2026-12-14) links the app directory to the interactive release demo. This changes the onboarding path for MCP users, but docs/mcp/connecting.md may not mention it. The page body was not available; exact prompt text, URLs and client list are unknown.

## User stories
- AS a developer connecting an MCP client I WANT to know about the copyable setup prompts SO THAT I connect faster.
- AS a new user I WANT to know the apps directory exists SO THAT I can discover available MCP apps.

## Acceptance criteria (EARS)
- WHEN a reader opens docs/mcp/connecting.md THE SYSTEM SHALL point to the mctl.ai setup flow with copyable setup prompts.
- WHEN a reader wants to discover apps THE SYSTEM SHALL link to the MCP apps directory on mctl.ai `<TODO: confirm URL with author of 63d6263>`.
- THE SYSTEM SHALL mention the interactive 3D room in at most one sentence and not describe its controls.
- IF a client or prompt detail is not confirmed THEN THE SYSTEM SHALL carry a TODO marker.

## Out of scope
- In-depth description of the 3D room.
- Reproducing prompt text in docs (it may change).
- Screenshots or video.
