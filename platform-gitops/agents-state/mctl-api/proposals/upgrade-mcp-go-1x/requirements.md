# Upgrade mark3labs/mcp-go from 0.31 to 1.7.x

## Context
v1.7.0 brings Streamable HTTP lifecycle, session lost-update and validation fixes, progress notifications and OTel tracing. Consistent with ADR 0001; stage after the security bumps. Also verify no use of OAuthHandler client path (GHSA-xf6j-693p-wqxx). Related earlier proposals (possible duplicates, reconcile before implementing): mcp-go-v1-upgrade, upgrade-mcp-go-v1, upgrade-mcp-go-v1-v2.

## User stories
- AS a platform operator I WANT mctl-api on a patched dependency version SO THAT known vulnerabilities and bugs are not exposed.

## Acceptance criteria (EARS)
- WHEN the build runs THE SYSTEM SHALL resolve the dependency to mcp-go v1.7.x or newer.
- WHEN the full test suite runs THE SYSTEM SHALL pass without behavior regressions.
- WHILE the service runs in `admins` THE SYSTEM SHALL keep REST and MCP endpoints compatible with current clients.
- IF a post-deploy health check fails THEN THE SYSTEM SHALL be rolled back to the previous image via ArgoCD.
- WHEN the MCP Inspector lists tools THE SYSTEM SHALL expose all 24 tools with unchanged schemas.
- WHEN a client negotiates spec 2025-06-18 THE SYSTEM SHALL accept it over Streamable HTTP, and the Claude.ai connector OAuth PKCE flow SHALL continue to work.

## Out of scope
- Other dependency upgrades, router/driver replacement (see architecture.md "What NOT to do").
