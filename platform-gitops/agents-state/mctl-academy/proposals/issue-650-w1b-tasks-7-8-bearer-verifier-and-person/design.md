# Design: issue-650-w1b-tasks-7-8-bearer-verifier-and-person

## Current state

Repository (clone at `2080e8b`, the 0.1.104 release merge):

- `server/academy/mcp.mjs`: the W1a anonymous adapter. `mountAcademyMcp(app, loadCatalog, env)` calls `app.route("/mcp", createMcpRouter(...))` when `ACADEMY_MCP=on`. The router's handler is `router.all("*")`, so it also matches `/mcp/me` today. `tests/helpers/mcp-auth-probe.mjs` records exactly that: `/mcp/me` is 405 for GET and 406 for POST with `ACADEMY_MCP=on`, and the route fixture `tests/fixtures/app-routes-mcp-on.json` lists `ALL /mcp/*` twice. The guards run in this order:
  1. POST only;
  2. any `Authorization`/`Cookie` gets 400 `credentials_not_accepted`;
  3. Origin via `originAllowed`, with `hostIsLoopback` when no base URL is configured;
  4. `rateLimit` (60/min);
  5. `readBounded` (8 KiB);
  6. JSON parse;
  7. a fresh `McpServer` and `WebStandardStreamableHTTPServerTransport({ enableJsonResponse: true })` per request.

  Logging is `apiErrorLog()` (path, status, code only).
- `server/academy/mcp-auth.mjs`: pure, imports no better-auth. It holds `MCP_ME_PATH = "/mcp/me"` and the frozen `MCP_AUTH_INVARIANTS`:
  - `scopes: ["academy:progress.read", "offline_access"]` and TTLs 900 s and 2592000 s;
  - `blockedAuthPaths` (register, create, update and delete client, rotate-secret, rotate-keys) and `blockedAuthPrefixes: ["/admin/oauth2/"]`.

  `readMcpAuthConfig` returns `{ publicBaseUrl, authBaseUrl, issuerOrigin, resource }`, with `resource = ${PUBLIC_BASE_URL}/mcp/me`. `mcpAuthProviderOptions` passes `resources: [config.resource]`, `storeTokens: "hashed"`, `disableJwtPlugin: true`, and denies session client and resource management.
- `server/auth.mjs`: imports `oauthProvider` and calls `...mcpAuthPlugins(mcpAuth.config, { oauthProvider })`. `handleAuthRequest` rewrites blocked paths to `/api/auth/__blocked__`, so they answer like an unknown path. `mcpAuth` is module-private.
- `server/app.mjs`: boot asserts, then `mountAcademyMcp(app, loadAcademyCatalog)` before `app.on(["POST","GET"], "/api/auth/*", ...)` and before the SPA fallback. Root `/.well-known/*` paths fall through to the SPA handler's 404.
- `server/middleware/rate-limit.mjs`: a fixed-window limiter keyed only by `CF-Connecting-IP` (`clientKey`), with an injectable `store`, `now` and `logger`. It never logs the key.
- `migrations/1755200000000_oauth-provider-schema.mjs`: the seven OAuth tables.
  - `oauthAccessToken(token unique, clientId, sessionId SET NULL, userId CASCADE, resources jsonb, refreshId CASCADE, expiresAt, revoked, confirmation jsonb, scopes jsonb)`;
  - `oauthConsent(clientId, userId CASCADE, scopes)`;
  - `oauthClient(clientId unique, disabled, skipConsent, ...)` with the public-only CHECKs.
- `tests/academy-mcp-auth-provider.test.mjs` already drives a full synthetic code flow: it seeds a public client server-side and uses `authorize()`, `token()` and `fullFlow()` helpers. It asserts `iss = ${BASE}/api/auth` and that the stored hash equals `sha256(bearer)` base64url. Its client uses `skipConsent: true`.
- `server/db.mjs:221` `getUserAttemptLog` exists (task 9 done). It is not used by this slice.

Installed library facts, read from the 1.7.29 and 1.32.2 tarballs (`npm pack`, not executed):

- **Issuer and RFC 8414 path.** `getIssuer` returns `ctx.context.baseURL` when `disableJwtPlugin` is set (`authorize-BNRNu0Vn.mjs:8561`). better-auth's baseURL is `BETTER_AUTH_URL` plus basePath `/api/auth`, which the existing test confirms (`iss = http://localhost:8080/api/auth`). RFC 8414 §3.1 inserts the well-known segment before the issuer path, so the location is **`/.well-known/oauth-authorization-server/api/auth`**, which is also the first URL the MCP spec tells clients to try for an issuer with a path. The plugin's own `getOAuthServerConfig` lives at `/api/auth/.well-known/oauth-authorization-server`. Its `SERVER_ONLY` flag only hides it from the OpenAPI generator (`better-auth/dist/plugins/open-api/generator.mjs:444`), and it is reachable over HTTP. The plugin exports `oauthProviderAuthServerMetadata(auth)` (`:3531`), a request handler that calls `auth.api.getOAuthServerConfig`. The document always contains `introspection_endpoint` and `revocation_endpoint` (`:3414`). It has no `userinfo_endpoint` and no `end_session_endpoint`: those appear only in the OIDC document, which is 404 because `openid` is not configured (`:7692`).
- **Token storage.** Opaque access token = `generateRandomString(32, A-Z a-z)` (`:1722`). Stored as `defaultHasher` = base64url(SHA-256(token)), no padding (`resource-challenge-*.mjs:567`).
- **Revocation.** `/oauth2/revoke` on an access token **deletes** the row (`:7165`). On a refresh token it sets `revoked` and deletes every access token with that `refreshId` (`:7230`). Public clients may revoke with `client_id` only (`:7262`). Session end revokes session-bound access tokens, and also refresh tokens without `offline_access` (`:2936`).
- **Plugin introspection** (`validateOpaqueAccessToken`, `:2654`) calls a token inactive when it is expired or revoked, when its client is missing or disabled, or when it names a session that is no longer active. It does not check consent.
- **Consent.** A client with `skipConsent` gets a code with no `oauthConsent` row (`:8890`).
- **Refresh.** A refresh token is issued only when `offline_access` is in the requested or existing scopes (`:2135`).
- **`/oauth2/userinfo`** (`userInfoEndpoint`, `:1417`) takes the token from the `Authorization` header or a POST `access_token` body field (`getUserInfoAccessToken`, `:1367`), never from a cookie. After token validation it refuses any token without `openid` with 400 `invalid_scope` (`:1458`) before reading the user. Name, e-mail and picture come only from `userNormalClaims` under `profile`/`email`. Academy's `scopes` option has neither `openid`, `profile` nor `email`, so every token Academy can issue gets 400 `invalid_scope` and no claim.
- **`/oauth2/introspect`** (`:2847`) needs `client_secret` or a pre-verified assertion, otherwise it returns 401 `invalid_client`. The CHECK `oauthClient_no_secret` makes every Academy client secret-less. An authorized response would carry `sub` = `user.id`, `client_id`, `scope` and `aud`, with no name or e-mail.
- **`/oauth2/end-session`** (`:8200`) is RP-initiated logout. Without an `id_token_hint` it returns a confirmation page whose POST `/oauth2/end-session/confirm` ends the caller's web session. Academy issues no ID token, so no client can use it legitimately.
- **SDK 1.32.2.**
  - The client scope selection (`client/auth.js:271-274`, SEP-835) is: WWW-Authenticate `scope`, then PRM `scopes_supported`, then client metadata. It adds `prompt=consent` when `offline_access` is requested (`:811`).
  - `McpServer` declared with `capabilities.tools` installs the tool handlers in its constructor (`server/mcp.js:66`), so `tools/list` answers `[]` with no tool.
  - The transport passes `authInfo` **and `requestInfo` (including headers)** to handlers (`webStandardStreamableHttp.js:576`).
- **MCP authorization spec 2025-11-25** (fetched):
  - servers SHOULD send `scope` in the 401 challenge, and clients "MUST treat the scopes provided in the challenge as authoritative";
  - the 403 `insufficient_scope` recommended approach includes the existing relevant scopes;
  - tokens MUST NOT be in the query string;
  - "Invalid or expired tokens MUST receive a HTTP 401".

Deployed state checked:

- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `labs-mctl-academy` Healthy and Synced, updated 2026-11-29T21:47:58Z, image `0.1.104`, host `academy.mctl.ai`, port 8080, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`:
  - `image.tag: "0.1.104"`, with the digest pinned;
  - plain `env` is `APP_ENV: production` and `MCTL_ACADEMY_STATS_ADMINS` only;
  - the ExternalSecret maps exactly `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `PUBLIC_BASE_URL`, `BETTER_AUTH_SECRET` and `BETTER_AUTH_URL`.

  Neither `ACADEMY_MCP` nor `ACADEMY_MCP_AUTH` is set, so `/mcp`, `/mcp/me` and every route in this design are unmounted in production.
- Not observed: the Vault values themselves, and the production OAuth table rows (no read-only DB tool). See Open questions in requirements.md.

## Proposed solution

### 1. Bearer verifier: `server/academy/bearer.mjs` (task 7)

The verifier is pure apart from an injected `pool`. It imports neither better-auth nor the SDK.

- `extractBearer(request)` returns `{ token }`, `{ missing: true }` or `{ invalid: true }`, and it never reads the database:
  - Missing when there is no `Authorization` header.
  - Invalid when the value does not match `^Bearer ([A-Za-z0-9\-._~+/]+=*)$` (scheme case-insensitive, per RFC 6750 §2.1) or is longer than `MCP_AUTH_INVARIANTS.maxBearerLength` (256).
  - A repeated header reaches Fetch as `"Bearer a, Bearer b"`, which fails the pattern. `DPoP`, `Basic` and empty values are invalid.
  - Invalid when the URL query has `access_token`, whatever the header says.
- `bodyCarriesToken(contentType, parsedBody)` is true for `application/x-www-form-urlencoded` or for a top-level `access_token` member. The router calls it after the bounded read.
- `hashBearer(token)` = `createHash("sha256").update(token).digest("base64url")` from `node:crypto`. A test pins it to the row the plugin itself writes, so a plugin change of the hash fails CI.
- `createBearerVerifier({ pool, resource })` returns `verify(token)`. It runs this **one statement**:

  ```sql
  SELECT t.id, t."userId", t."clientId", t.scopes
  FROM "oauthAccessToken" t
  JOIN "oauthClient" c ON c."clientId" = t."clientId" AND c.disabled IS NOT TRUE
  JOIN "user" u ON u.id = t."userId"
  LEFT JOIN "oauthRefreshToken" r ON r.id = t."refreshId"
  LEFT JOIN "session" s ON s.id = t."sessionId"
  WHERE t.token = $1
    AND t.revoked IS NULL
    AND t."expiresAt" > now()
    AND t.confirmation IS NULL
    AND t.resources = jsonb_build_array($2::text)
    AND (t."refreshId" IS NULL OR r.revoked IS NULL)
    AND (t."sessionId" IS NULL OR s."expiresAt" > now())
    AND EXISTS (SELECT 1 FROM "oauthConsent" k
                WHERE k."clientId" = t."clientId" AND k."userId" = t."userId"
                  AND k.scopes ? $3::text)   -- the required scope
  ```

  Zero rows gives `{ ok: false, status: 401, error: "invalid_token" }`. A row whose `scopes` lacks `academy:progress.read` gives `{ ok: false, status: 403, error: "insufficient_scope" }`. Otherwise the result is `{ ok: true, rowId, authInfo }`, with `authInfo = { token: "redacted", clientId, scopes, resource: new URL(resource), extra: { userId } }`.

Why each extra condition is there:
- The issue requires the consent, client, user, revocation, expiry and resource checks.
- `confirmation IS NULL`: the endpoint accepts only the `Bearer` scheme, and RFC 9449 §7.1 forbids accepting a DPoP-bound token as a plain bearer.
- The refresh condition mirrors the plugin's own introspection and cleanup. The session condition catches only an **expired** session: deleting a session row clears `sessionId` (`ON DELETE SET NULL`, observed), so a deleted session passes the SQL. Sign-out is covered because 1.7.29 revokes the session-bound access row in its `session.delete.after` hook. The `offline_access` refresh token survives by design (owner decision).
- The consent scope condition: `POST /oauth2/update-consent` narrows a consent without touching issued tokens (observed).

`resources` must equal exactly the one canonical value. A token for another resource, or for two resources, is refused.

The resource comes from the validated config, not from an `oauthResource` join. 1.7.29 resolves configured resources from options (`authorize-*.mjs:1041`), so a registry row is not guaranteed.

No caching anywhere. Revocation is therefore next-use by construction: deleting the access row, revoking the refresh row, deleting the consent, disabling the client or deleting the user each removes the row from the join.

Errors go back as codes. The verifier logs nothing, and the token, the hash and the SQL parameters never reach a log line.

### 2. Personal transport: `server/academy/mcp-me.mjs` (task 8)

`createPersonalMcpRouter({ verifier, config, registerTools, limits, expectedOrigin })` runs these guards in order, each answering JSON `{ error }`:

1. Method POST only, else 405 with `Allow: POST`. That covers GET too: no SSE, the same as `/mcp`.
2. A `Cookie` header gets 400 `credentials_not_accepted`.
3. Origin and Host: the same `originAllowed` / `hostIsLoopback` logic as `/mcp`. `hostIsLoopback`, `readBounded` and `MAX_BODY_BYTES` move to a small shared module `server/academy/mcp-guards.mjs`, and `mcp.mjs` imports them unchanged.
4. Per-IP `rateLimit` (60/min, own `store`), 429. It runs before any DB read.
5. `extractBearer`: missing gives 401 with a challenge without `error`; invalid gives 401 `invalid_token`.
6. `readBounded`, giving 413 when too large. Then the JSON parse, giving 400 `invalid_json`. Then `bodyCarriesToken`, giving 401 `invalid_token`.
7. `verifier.verify(token)`, which returns 401 or 403.
8. Per-token `rateLimit` (60/min) keyed by `rowId`, 429.
9. A new `McpServer({ name: "mctl-academy-personal", version }, { capabilities: { tools: {} } })`, then `registerTools?.(server)`, then the transport. The request handed to `transport.handleRequest(stripped, { parsedBody, authInfo })` is a copy without `Authorization`, so `extra.requestInfo.headers` cannot leak the bearer to a tool.

The challenge is built by one function, `challenge(config, error?)`:
`Bearer resource_metadata="${publicBaseUrl}/.well-known/oauth-protected-resource/mcp/me", scope="academy:progress.read offline_access"`, plus `, error="invalid_token"` or `, error="insufficient_scope"`. RFC 6750 §3 says to send no error code when no credentials were sent.

The scope attribute names both scopes on 401 and 403 because the SDK and the 2025-11-25 text treat it as authoritative. The 2026-07-28 text says servers SHOULD NOT include `offline_access` there or in the PRM; this is a deliberate deviation, decided by the owner on 2026-11-29 (requirements.md, Open questions). Naming only `academy:progress.read` would make every compliant client lose `offline_access`, and with it the refresh token. The *required* scope stays `academy:progress.read` alone, as #637 set.

In production `registerTools` is undefined, so `tools/list` returns `[]`. Tests inject a synthetic tool, `test_whoami`, with strict `z.object({}).strict()` input. It returns `{ userId: extra.authInfo.extra.userId, extraJson: JSON.stringify(extra) }`. No product tool is added.

Metadata handlers, in the same file:
- `protectedResourceMetadata({ config, issuer })` returns `{ resource, authorization_servers: [issuer], scopes_supported: [...MCP_AUTH_INVARIANTS.scopes], bearer_methods_supported: ["header"] }`. It is built locally rather than with the plugin's `getProtectedResourceMetadata`, which adds `dpop_signing_alg_values_supported` that `/mcp/me` does not honour.
- The `issuer` is read at request time from the same `getOAuthServerConfig` result the AS-metadata route serves, so the two documents cannot disagree.
- The AS-metadata route serves `oauthProviderAuthServerMetadata(auth)`'s body with `introspection_endpoint`, `introspection_endpoint_auth_methods_supported` and `introspection_endpoint_auth_signing_alg_values_supported` removed, because introspection is blocked (section 3).

`mountPersonalMcp(app, deps)` mounts the routes when `deps.config` is set, and otherwise does nothing:
- `app.get("/.well-known/oauth-protected-resource/mcp/me", ...)`.
- `app.get(asMetadataPath, ...)`, where `asMetadataPath = "/.well-known/oauth-authorization-server" + new URL(issuer).pathname`, which is `/.well-known/oauth-authorization-server/api/auth`. The path is fixed in `MCP_AUTH_INVARIANTS.asMetadataPath`, and a test asserts it equals the derivation from the live `issuer`.
- `app.route("/mcp/me", router)`.

`server/app.mjs` calls `mountPersonalMcp` immediately **before** `mountAcademyMcp`, so `/mcp/me` is matched first. It also registers `app.use("/api/auth/oauth2/token", tokenLimiter)` and the same for `/oauth2/revoke` (20/min per IP), before the `/api/auth/*` handler, only when the config is set.

`server/auth.mjs` exports `mcpAuthConfig` (`mcpAuth.config`) and `asServerMetadata()`. The latter is `undefined` with the flag off. It calls `oauthProviderAuthServerMetadata(auth)` only when the provider is registered.

`server/middleware/rate-limit.mjs` gains one optional `keyOf(c)` option, defaulting to today's `clientKey`. The per-token limiter passes `() => c.get("mcpTokenRowId")`. The log text gains a `bucketLabel` option (default "a per-IP bucket"). The per-token limiter logs "a per-token bucket" and still never the key.

### 3. Token-reading provider endpoints (#648 item)

Required behaviour: Academy is an OAuth AS for one resource. It is not an OpenID provider, and its RS verifies in-process. So with the flag on, these paths are added to `MCP_AUTH_INVARIANTS.blockedAuthPaths` and answer as an unknown `/api/auth` path:
- `/oauth2/userinfo`, `/oauth2/introspect`, `/oauth2/end-session` and `/oauth2/end-session/confirm`;
- `/.well-known/oauth-authorization-server`, under basePath. The RFC 8414 location at the root is the single published copy.

The plugin already returns no personal data for Academy tokens. Blocking is defence in depth against a later scope change: a future `openid`/`profile`/`email` scope must also re-open these paths deliberately, and the endpoint-inventory test T16 makes that visible. Tests call the plugin through `auth.handler` directly to pin today's plugin behaviour:
- userinfo: 400 `invalid_scope` and no `name`, `email` or `picture` for a valid Academy token, and 401 for a missing token;
- introspect: 401 `invalid_client` for a public client;
- end-session without `id_token_hint`: no session change on GET.

`revoke` stays open, because T6 needs it and it reads only the token.

### 3a. Required `resource` (#637 gate)

1.7.29 returns an empty resource policy when `resource` is absent (`resolveResourcePolicy`), so it issues a code, an access token with `resources` NULL and a refresh token. The verifier refuses such a token, but the accepted gate requires refusing the request.

New `server/academy/mcp-resource.mjs` exports a small better-auth plugin, `academy-mcp-resource`, with one `hooks.before` entry built with `createAuthMiddleware`. It matches `ctx.path` equal to `/oauth2/authorize` or `/oauth2/token`, reads `resource` from the query for a GET and from the body for a POST, and throws `APIError("BAD_REQUEST", { error: "invalid_target" })` unless there is at least one value and every value equals `config.resource`. It never redirects. `mcpAuthPlugins` appends it after `oauthProvider`, with the factory injected the same way, so `mcp-auth.mjs` still imports no better-auth. The consent step re-runs authorization internally from the signed query, which was checked on the first request; the implementer must prove that the full consent flow still completes. Matching on the endpoint path inside better-auth avoids a second raw-pathname check in `handleAuthRequest`.

### 4. Files touched

New:
- `server/academy/bearer.mjs`
- `server/academy/mcp-me.mjs`
- `server/academy/mcp-guards.mjs`
- `server/academy/mcp-resource.mjs`
- `tests/academy-mcp-auth-bearer.test.mjs`
- `tests/academy-mcp-auth-me.test.mjs`
- `tests/fixtures/app-routes-mcp-auth-on.json`

Changed:
- `server/academy/mcp.mjs`: imports the moved guards; no behaviour change.
- `server/academy/mcp-auth.mjs`: invariants `requiredScope`, `maxBearerLength`, `prmPath`, `asMetadataPath`, `meRateMax`, `meTokenRateMax`, `tokenEndpointRateMax`, the extended `blockedAuthPaths`.
- `server/auth.mjs`: exports.
- `server/app.mjs`: mount order and the token limiter.
- `server/middleware/rate-limit.mjs`: `keyOf`, `bucketLabel`.
- `tests/academy-mcp-auth-on.test.mjs`, `tests/academy-mcp-auth-provider.test.mjs`, `tests/helpers/mcp-auth-probe.mjs`: flag-on expectations.
- `package.json` `test:server`: the two new files.

## Alternatives

- **Use the plugin's `oauthProviderResourceClient().verifyAccessTokenRequest` or the `/oauth2/introspect` path.** Dropped. Introspection over HTTP needs a confidential client, which the public-only CHECK forbids. The resource client verifies JWTs locally or introspects remotely, and neither fits opaque tokens in the same process. The plugin's checks also omit the consent and user rows the issue requires. One SQL join is the smallest thing that checks everything, and it gives next-use revocation without a cache.
- **Use `adapter.findOne` calls through better-auth's internal adapter.** Dropped. Token, client, consent and user would be four reads, against the issue's one read per request, and they are not atomic with respect to a concurrent revoke.
- **Keep the 401/403 challenge `scope="academy:progress.read"` and rely on PRM `scopes_supported` for `offline_access`.** Dropped. The SDK uses the challenge scope first and PRM only when the challenge has none, so every compliant client would request no `offline_access` and receive no refresh token. Omitting `scope` from the 401 would also work with the SDK, but the spec says servers SHOULD include it, and the 403 needs one anyway. Naming both is consistent on both responses.
- **Leave userinfo, introspect and end-session open, since they already return no personal data.** Dropped. It would rest learner privacy on two unrelated plugin conditions (the `openid` check and the public-client CHECK) instead of on an explicit decision. The cost of blocking is one array entry each, plus test updates.
- **Make the anonymous `/mcp` router reject sub-paths instead of mounting `/mcp/me` first.** Dropped. It would change the flag-off status of `/mcp/me` (405/406 today), which T1 requires to stay identical.

## Platform impact

- **Migrations:** none. The verifier only reads the seven existing tables.
- **Backward compatibility:** with `ACADEMY_MCP_AUTH` off, `mountPersonalMcp` returns early, the limiter is not registered, and `handleAuthRequest` blocks nothing new (the block list is consulted only under `mcpAuth.config`). The route table therefore equals `tests/fixtures/app-routes.json` and `app-routes-mcp-on.json` byte for byte, and the probe statuses equal the base. The `mcp.mjs` refactor (moving guards to `mcp-guards.mjs`) is covered by the unchanged `tests/academy-mcp.test.mjs`. The `rateLimit` `keyOf` default keeps `tests/rate-limit.test.mjs` unchanged.
- **Resources:** flag off, there is none. Flag on (tests only), each `/mcp/me` call costs one indexed lookup (`oauthAccessToken.token` unique index) and joins on primary or unique keys. There are three more in-memory rate-limit maps, each bounded by `maxEntries`. There is no outbound HTTP.
- **Risks and mitigations:**
  - The plugin changes its hash or its revocation semantics on an upgrade. Mitigation: the hash test runs against a plugin-minted row; T6 drives the real `/oauth2/revoke`; the versions are pinned exactly.
  - A tool reads the bearer through `extra`. Mitigation: the header is stripped, `authInfo.token` is a placeholder, and a test serialises the whole `extra` and asserts the bearer is absent.
  - Token or hash in logs. Mitigation: `apiErrorLog` only, plus a log scan in T11 across every negative path.
  - Single-replica limiter state. This is the existing documented limitation of `rate-limit.mjs`; the service runs one replica.
  - Flag-on test expectations from #647 change (T14 and T15a). Mitigation: the changes are listed explicitly in tasks.md, and the flag-off tests are untouched.
- **Deployment:** none. No GitOps, Vault, Portal or ZITADEL change, and no client or token in any deployed environment.
