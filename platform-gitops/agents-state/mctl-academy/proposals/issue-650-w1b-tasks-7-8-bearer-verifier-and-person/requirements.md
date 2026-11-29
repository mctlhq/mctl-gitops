# W1b tasks 7+8: bearer verifier and personal /mcp/me transport (flag off, synthetic only)

## Context

Issue mctlhq/mctl-academy#650 (child of #637, epic #634) asks for W1b tasks 7 and 8 in one slice. Task 7 is the bearer verifier `server/academy/bearer.mjs`. Task 8 is the personal MCP transport `/mcp/me`, its Protected Resource Metadata (RFC 9728) and the authorization server metadata at the RFC 8414 location. The issue also closes the #648 review item on `/oauth2/userinfo` and the other token-reading provider endpoints. Tasks 1-4 and 9 are done: 0.1.104 is live, the seven OAuth tables are empty, `ACADEMY_MCP_AUTH` is off, the `oauthProvider` plugin is registered only under the flag, and `getUserAttemptLog` exists in `server/db.mjs`.

The binding gates are the accepted #637 proposal (design.md "W1b-impl" items 5-6, T1-T15 at mctl-gitops `fb7ca4e`) and the amended #647 proposal, which added `offline_access` because `@better-auth/oauth-provider` 1.7.29 issues a refresh token only for that scope. This slice adds no product tool (`academy_get_progress` stays in task 10), registers no real client, issues no real token, and changes nothing in any deployed environment: with `ACADEMY_MCP_AUTH` off, every route behaves exactly as on 0.1.104.

Amendment 2026-11-29 (operator review before approval, probed against the installed 1.7.29 with a throwaway database):

1. Deleting a session row clears `sessionId` on the access token (`ON DELETE SET NULL`), so a session condition in the verifier cannot detect a deleted session. It detects an expired one. Real sign-out is covered by the provider revoking the access row.
2. 1.7.29 accepts an authorization request and a token request with no `resource` and issues a token with `resources` NULL. The #637 gate requires both to be refused, and no existing test covers a missing `resource`. This slice enforces it.
3. A signed-in user can narrow a consent through `POST /oauth2/update-consent`; the issued token keeps its scope. The verifier therefore requires the consent to still contain `academy:progress.read`.
4. Owner decisions (2026-11-29): `offline_access` stays in the challenge and in the PRM; an `offline_access` grant survives web sign-out.

## User stories

- AS a learner I WANT a token issued to an MCP host to reach only my own data, and to stop working as soon as I revoke it or delete my account, SO THAT a connected app cannot outlive my consent.
- AS an MCP host developer I WANT `/mcp/me` to answer a missing or bad token with a standard RFC 9728 challenge SO THAT my SDK client can discover the authorization server and request the right scopes, including `offline_access`.
- AS the maintainer I WANT the anonymous `/mcp` contract to stay byte-for-byte as W1a defined it SO THAT anonymous and personal discovery can never mix.
- AS a reviewer I WANT every negative check to have a test that fails when the check is removed SO THAT the security claims are mechanically proven, not asserted.

## Acceptance criteria (EARS)

Flag and isolation
- WHILE `ACADEMY_MCP_AUTH` is not exactly `on` THE SYSTEM SHALL mount no `/mcp/me` router, no PRM route, no root AS-metadata route and no token-endpoint rate limiter, and every path in `tests/helpers/mcp-auth-probe.mjs` `PROBE_PATHS` SHALL keep its recorded base status (`/mcp/me` reaching the anonymous adapter with 405/406 when `ACADEMY_MCP=on`, 404 otherwise).
- WHILE `ACADEMY_MCP_AUTH=on` THE SYSTEM SHALL route `/mcp/me` to the personal router before the anonymous `/mcp` router can match it.
- WHILE `ACADEMY_MCP_AUTH=on` THE SYSTEM SHALL keep `/mcp` refusing any `Authorization` or `Cookie` header with 400 `credentials_not_accepted`, listing only `academy_catalog` and `academy_course`, and sending no `WWW-Authenticate` header.
- THE SYSTEM SHALL serve no root `/.well-known/oauth-protected-resource`, no `/.well-known/oauth-protected-resource/mcp`, and no PRM that names `/mcp`.

Bearer extraction (task 7)
- WHEN a `/mcp/me` request carries no `Authorization` header THE SYSTEM SHALL answer 401 with `WWW-Authenticate: Bearer resource_metadata="<PUBLIC_BASE_URL>/.well-known/oauth-protected-resource/mcp/me", scope="academy:progress.read offline_access"` and no `error` attribute, without any database read.
- IF the `Authorization` value is not exactly one `Bearer` credential matching the RFC 6750 `b64token` syntax and at most 256 characters long (two headers, a comma-joined list, another scheme such as `DPoP` or `Basic`, empty, or overlong) THEN THE SYSTEM SHALL answer 401 with `error="invalid_token"` in the challenge, without any database read.
- IF a request carries `access_token` in the query string, a form-encoded body, or an `access_token` member in the top-level JSON body THEN THE SYSTEM SHALL answer 401 `invalid_token` and SHALL NOT look the value up.
- IF a `/mcp/me` request carries a `Cookie` header THEN THE SYSTEM SHALL answer 400 `credentials_not_accepted`, the same code `/mcp` uses.

Bearer verification (task 7)
- WHEN a syntactically valid bearer is presented THE SYSTEM SHALL decide its validity with exactly one SQL statement on `authPool` that requires all of: an `oauthAccessToken` row whose `token` equals the 1.7.29 stored hash (base64url SHA-256, no padding) of the bearer; `revoked IS NULL`; `expiresAt > now()`; `confirmation IS NULL` (not DPoP-bound); `resources` equal to exactly the one-element array holding the canonical resource `config.resource`; a joined `oauthClient` with `disabled IS NOT TRUE`; a joined `"user"` row for `userId`; an `oauthConsent` row for the same (`userId`, `clientId`) whose `scopes` contain `academy:progress.read`; when `refreshId` is set, a refresh row that is not revoked; when `sessionId` is set, a session row that has not expired.
- IF any of those conditions fails THEN THE SYSTEM SHALL answer 401 with `error="invalid_token"` and SHALL NOT run any tool.
- IF the token passes every condition but its `scopes` do not contain `academy:progress.read` THEN THE SYSTEM SHALL answer 403 with `WWW-Authenticate: Bearer error="insufficient_scope", scope="academy:progress.read offline_access", resource_metadata="..."`.
- WHEN an access token is revoked through `/api/auth/oauth2/revoke`, its refresh token is revoked, its consent row is deleted or no longer contains `academy:progress.read`, its client is disabled, or its user is deleted THE SYSTEM SHALL refuse the very next `/mcp/me` request with that token, because no verification result is cached.
- WHEN the learner signs out of the web session THE SYSTEM SHALL refuse the access token bound to that session on its next use (the provider revokes the row), and SHALL keep the `offline_access` refresh token usable, so the client can obtain a new access token.

Resource parameter (#637 gate)
- WHILE `ACADEMY_MCP_AUTH=on` IF a request to `/oauth2/authorize` (GET or POST) or to `/oauth2/token` (every grant type) carries no `resource`, or any `resource` value other than `config.resource`, THEN THE SYSTEM SHALL answer 400 `invalid_target` and issue no code or token. The check SHALL run inside better-auth on the matched endpoint, not on the raw request path.

Identity and logging
- THE SYSTEM SHALL take identity only from the token row's `userId`, pass it to the MCP transport only as `authInfo.extra.userId`, and SHALL NOT accept a user id, e-mail or account argument anywhere.
- THE SYSTEM SHALL strip the `Authorization` header from the request handed to the MCP transport and SHALL set `authInfo.token` to a fixed placeholder, so no tool handler can read the bearer through `extra`.
- THE SYSTEM SHALL make no outbound HTTP request while verifying a token or serving `/mcp/me`, and SHALL never forward a token to another service.
- THE SYSTEM SHALL never write a bearer, authorization code, PKCE verifier, refresh token or token hash to any log line; failures are logged by `apiErrorLog` as method, path, status and error code only.

Personal transport and metadata (task 8)
- WHEN a valid token with `academy:progress.read` is presented THE SYSTEM SHALL serve a fresh `McpServer` per request, declared with the `tools` capability, through a stateless `WebStandardStreamableHTTPServerTransport` (`enableJsonResponse`, 8 KiB body limit), with `transport.handleRequest(request, { parsedBody, authInfo })`.
- WHILE no tool registrar is injected (production in this slice) THE SYSTEM SHALL list zero tools on `/mcp/me`.
- WHEN `GET /.well-known/oauth-protected-resource/mcp/me` is requested THE SYSTEM SHALL return `{ resource: config.resource, authorization_servers: [<issuer>], scopes_supported: ["academy:progress.read", "offline_access"], bearer_methods_supported: ["header"] }`, where `<issuer>` is the `issuer` of the provider's own metadata, and no `dpop_signing_alg_values_supported`.
- WHEN `GET /.well-known/oauth-authorization-server/api/auth` is requested THE SYSTEM SHALL return the provider's metadata (from `auth.api.getOAuthServerConfig`) with `issuer` equal to `${BETTER_AUTH_URL origin}/api/auth`, and without the `introspection_endpoint*` members.
- THE SYSTEM SHALL apply to `/mcp/me` the same method (POST only), Origin and body-size guards as `/mcp`, a per-IP limit (60 per minute) before any database read, and a per-token limit (60 per minute, keyed by the access-token row id, never by the token value) after verification, each answering 429.
- WHILE `ACADEMY_MCP_AUTH=on` THE SYSTEM SHALL rate-limit `POST /api/auth/oauth2/token` and `POST /api/auth/oauth2/revoke` per IP (20 per minute) with 429.

Token-reading provider endpoints (#648 open item)
- WHILE `ACADEMY_MCP_AUTH=on` THE SYSTEM SHALL answer `/api/auth/oauth2/userinfo`, `/api/auth/oauth2/introspect`, `/api/auth/oauth2/end-session`, `/api/auth/oauth2/end-session/confirm` and `/api/auth/.well-known/oauth-authorization-server` exactly as an unknown `/api/auth` path, with no name, e-mail, image or user id in any response.
- THE SYSTEM SHALL pin, with tests that call the plugin directly through `auth.handler` (bypassing the block), that a token Academy can issue gets 400 `invalid_scope` from `/oauth2/userinfo` and no claim, and that `/oauth2/introspect` refuses a public client with 401 `invalid_client`.

Tests
- THE SYSTEM SHALL cover T1-T11 and T15 of the #637 plan as applied, adapted or deferred in tasks.md, and each negative test SHALL be shown in the PR body to fail when its check is removed.

## Out of scope

- Tasks 5 (operator client script), 6 (consent page), 10 (`academy_get_progress`), 11 (connected apps), 12 (docs and PRIVACY.md), 13, and the parity tests T12-T14 that need task 10.
- Any GitOps, Vault, Portal or ZITADEL change, any deploy, turning `ACADEMY_MCP` or `ACADEMY_MCP_AUTH` on anywhere, registering a real client, issuing a real token.
- DPoP support on `/mcp/me` (DPoP-bound tokens are refused), CIMD, DCR, JWT access tokens, HTTP introspection.
- A shared (multi-replica) rate-limit store.
- MCP protocol revision 2026-07-28; the SDK stays at 1.32.2 (`2025-11-25`).

## Open questions

- Decided 2026-11-29 (owner). The #637 design wrote the 403 challenge as `scope="academy:progress.read"`. This proposal sends `scope="academy:progress.read offline_access"` on both 401 and 403. The MCP authorization spec 2025-11-25 says clients "MUST treat the scopes provided in the challenge as authoritative", and the pinned SDK uses the challenge scope first (`client/auth.js:274`). If the challenge named only `academy:progress.read`, a compliant client would never get a refresh token from 1.7.29 (`authorize-*.mjs:2135`). The required scope is still only `academy:progress.read`. The 2026-07-28 authorization text says MCP servers SHOULD NOT include `offline_access` in the challenge scope or in PRM `scopes_supported`, and lets a client add it when the AS metadata lists it. SDK 1.32.2 does not add it: it takes the challenge scope, then PRM. This proposal deviates from that SHOULD NOT on purpose, because otherwise an SDK 1.32.2 client gets no refresh token and re-authorizes every 15 minutes. Revisit when the SDK implements 2026-07-28, and before G1b.
- The verifier is stricter than the issue's list: it refuses DPoP-bound tokens, tokens whose refresh token is revoked, tokens whose web session has expired, and tokens whose consent no longer contains the required scope.
- Decided 2026-11-29 (owner): an `offline_access` grant survives web sign-out (1.7.29 behaviour, OIDC Back-Channel Logout 1.0 section 2.7). The consent copy and PRIVACY.md (tasks 6 and 12) must say that signing out does not disconnect an app; disconnecting is task 11 or account deletion. The sign-out revocation of the access row is awaited, but 1.7.29 only logs a failed update, in which case the access token lasts until its 900 s TTL.
- Carry-forward for task 11: after `POST /oauth2/delete-consent` the provider still honours the refresh token (observed 200). `/mcp/me` refuses the resulting access tokens while no consent exists, but a later consent would revive them. Task 11 must revoke the refresh and access tokens in the same transaction as the consent.
- Carry-forward for G1b: the per-IP limits are shared by every learner behind one hosted MCP client's egress address. Size them for the first real host before issuance.
- A client with `skipConsent=true` gets a code from 1.7.29 without any `oauthConsent` row (`authorize-*.mjs:8890`), so its tokens are refused by the consent check. Task 5's operator script must therefore create clients with `skipConsent` false. This is recorded, not changed here.
- Blocking `/api/auth/.well-known/oauth-authorization-server` and `/oauth2/introspect` changes the flag-on expectations of the #647 tests T14 and T15a. T15a moves to the server-side `auth.api` call. The flag-off expectations do not change.
- Not observed: the Vault values behind `mctl-academy-secrets`. The ExternalSecret maps only five keys, none of which is an MCP flag, so the flags cannot arrive from there. The production OAuth table contents were also not observed, because no read-only DB tool is available. Neither gap matters for a slice that deploys nothing.
