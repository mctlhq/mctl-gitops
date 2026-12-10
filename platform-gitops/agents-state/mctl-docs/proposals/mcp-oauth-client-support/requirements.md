# Document supported MCP/OAuth clients (opencode.ai, Grok connector)

version-status: unverified, see commit SHA (mcp__mctl__* unavailable; production versions not confirmed)

## Context
Between 2026-12-03 and 2026-12-04 platform changes shipped (not flag-gated per the inbox) that let additional MCP clients authenticate: mctl-gitops 391d716 (mctl-alice admits the opencode.ai OAuth client), 9517826 (limit OAuth client hosts) and mctl-api 525e271 (allow the Grok connector OAuth callback). The exact diffs were not available to the spec-writer (no sibling clones); details below come from the inbox summary only.

`docs/mcp/connecting.md` ("Connecting to MCTL MCP Server") does not list these clients, so users trying to connect them have no guidance.

## User stories
- AS a developer I WANT to know which MCP clients can connect to mctl SO THAT I can pick a supported client and authenticate on the first try.
- AS a platform admin I WANT to know that OAuth client hosts are restricted SO THAT I understand why an unlisted client may be refused.

## Acceptance criteria (EARS)
- WHEN a reader opens `docs/mcp/connecting.md` THE SYSTEM SHALL list opencode.ai and the Grok connector as clients that can authenticate via OAuth.
- WHEN a reader looks at the client list THE SYSTEM SHALL state that OAuth client hosts are limited (9517826) and that unlisted clients may be rejected.
- IF a reader wants to connect opencode.ai or Grok THEN THE SYSTEM SHALL provide connection steps, with `<TODO: confirm with author of 391d716 / 525e271>` markers wherever the exact URL, callback or config is unconfirmed.
- WHILE behaviour is unverified in production THE SYSTEM SHALL mark the section as pending author confirmation until the TODOs are resolved.

## Out of scope
- Academy personal MCP pilot (ec07a51, 23c7d0f, e3a3afe): pilot, client disabled.
- Operator procedures for admitting OAuth clients.
- Per-client screenshots or video tutorials; localisation.
