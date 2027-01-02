# OAuth client registration limits and CIMD callback rules

version-status: mctl-api 4.191.0 bumped in mctl-gitops 72be360 (MCP surface unverified, see commit SHA)

## Context
Between 2026-12-26 and 2026-12-31, mctl-api changed how dynamic OAuth clients (used by MCP clients) are registered and retained. `POST /oauth/register` is limited to 60 new clients per hour per public address (HTTP 429 afterwards), unused registrations are dropped after 24h, and CIMD (client ID metadata document) clients can no longer use the callback shared by all Cloudflare accounts (mctl-api 6931908, b040e46 and follow-ups).

`docs/security/authentication.md` and `docs/mcp/connecting.md` are not known to mention any of this. Users who script client registration, or who sign in through an MCP portal, can hit a 429 or a refused callback with no explanation.

## User stories
- AS a developer connecting an MCP client I WANT to know the registration rate limit and what a 429 means SO THAT I can retry correctly.
- AS a developer building an MCP client I WANT to know how long a registration is kept SO THAT I know when I must re-register.
- AS a tenant owner using an MCP portal I WANT to know which callback URLs are accepted for CIMD clients SO THAT sign-in does not fail.

## Acceptance criteria (EARS)
- WHEN a reader opens `docs/security/authentication.md` THE SYSTEM SHALL show a "Dynamic client registration" section stating the limit of 60 new clients per hour per public address and the HTTP 429 response.
- WHEN a reader looks for retention THE SYSTEM SHALL state that a registration that never completed a token exchange is dropped after 24h unseen, and clients that completed one are kept 90 days.
- WHEN a reader looks for repeated registrations THE SYSTEM SHALL state that repeating a stored registration does not count toward the limit.
- WHEN a reader opens the CIMD callback rules THE SYSTEM SHALL state that the callback shared by all Cloudflare accounts is refused and the per-hostname `/servers-callback` is accepted.
- IF a client receives 429 from `/oauth/register` THEN `docs/mcp/connecting.md` SHALL tell the reader to wait and link to the authentication page.
- IF a detail is not confirmed by the commits (Retry-After header, exact error body, non-ASCII host wording) THEN the page SHALL carry a `TODO: confirm with author` marker until resolved.

## Out of scope
- Proxy-trust / client-address hardening (103866e series), dropped as operator-internal.
- Operator configuration of the limit.
- Localisation.
