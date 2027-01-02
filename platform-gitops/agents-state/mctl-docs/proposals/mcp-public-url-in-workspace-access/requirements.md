# Public MCP URL shown to customers

version-status: unverified, see commit SHA (mctl-portal 4.32.2 deployment not confirmed)

## Context
mctl-portal commit 807fe08 (2026-12-29) changed the workspace access page and the "ready" email to show the public MCP URL (`tenantManagement.mcpUrl`, falling back to `https://api.<platform.domain>/mcp`) instead of the in-cluster Service address. Docs that quote an MCP URL must match what customers now see.

The inbox did not read the page bodies. This item must start with a check: if `docs/mcp/connecting.md` and `docs/getting-started/index.md` already show the public URL, drop the item.

## User stories
- AS a new tenant user I WANT the docs to show the same MCP URL as my workspace access page SO THAT onboarding is consistent.
- AS a developer I WANT to know where the URL comes from SO THAT I can find it if my platform uses another domain.

## Acceptance criteria (EARS)
- WHEN a reader opens `docs/mcp/connecting.md` THE SYSTEM SHALL show the public MCP URL form `https://api.<platform.domain>/mcp` and never an in-cluster Service address.
- WHEN a reader opens `docs/getting-started/index.md` AND it quotes an MCP URL THEN THE SYSTEM SHALL show the same form.
- IF the reader's platform overrides the URL THEN THE SYSTEM SHALL say the workspace access page and ready email show the configured value.
- WHILE the portal deployment is unconfirmed THE SYSTEM SHALL mark the change version-status: unverified.

## Out of scope
- Operator configuration of `tenantManagement.mcpUrl`.
- Changes to the email template.
- Localisation.
