# Design: issue-637-w1b-investigation-personal-oauth-and-rea

## Current state

Repository (clone at `8505754`, merge of #635):

- `server/academy/mcp.mjs`: the W1a anonymous adapter. It is mounted at `/mcp` by `mountAcademyMcp` only when `ACADEMY_MCP === "on"` (`server/app.mjs:102`, before the SPA fallback). Each request gets a fresh `McpServer` and a stateless `WebStandardStreamableHTTPServerTransport` with `enableJsonResponse`. The guards run in this order: POST only, then any `Authorization`/`Cookie` refused with 400 `credentials_not_accepted`, then `originAllowed`, a 60/min rate limit (`server/middleware/rate-limit.mjs`) and an 8 KiB body limit. Logging is path and status only (`apiErrorLog`). It exposes two tools and no resources or `_meta.ui`.
- `docs/mcp-local-adapter.md` records the pins: `@modelcontextprotocol/sdk` 1.32.2 exact and `zod` 4.6.7, with revision `2025-11-25`. The 2026-07-28 revision is explicitly not claimed.
- `server/auth.mjs`: better-auth 1.7.15 (`bun.lock`), backed by `authPool`. GitHub and Google are `socialProviders`. ZITADEL is optional through `genericOAuth`, with PKCE, `requireIdTokenVerification`, and `accountSubject` = verified ID-token `sub`. Session `ipAddress`/`userAgent` are scrubbed. `githubLogin` is written by hooks, never by user input. `handleAuthRequest` serves `/api/auth/*` (`server/app.mjs:113`).
- `server/zitadel.mjs`: verifies the ZITADEL ID token a second time (RS256, iss, aud, azp, exp/iat/sub). `refuseZitadelCrossLink` forbids e-mail linking across the ZITADEL boundary in both directions. Unverified e-mail is refused. A Academy user is therefore keyed by better-auth `user.id`. A ZITADEL subject exists only for users who signed in with ZITADEL, and GitHub and Google users have none.
- `server/routes/account.mjs`: `DELETE /api/account` runs `DELETE FROM "user" WHERE id = $1`. It relies on `ON DELETE CASCADE` from `session`, `account`, `attempts.user_id` and `question_reports.reporter_user_id` (`migrations/1754607600000_better-auth-schema.mjs`).
- `server/routes/attempts.mjs` + `server/db.mjs`: `getUserAttempts` (`db.mjs:162`) runs `SELECT DISTINCT ON (question_id) ... ORDER BY question_id, attempted_at DESC`. There is **no tie-break**, so two rows with equal `attempted_at` give an unspecified pick. `attempts.id` is a random uuid (`migrations/1754596800000_initial-schema.mjs`), so it is not insertion order. `attempted_at` is server `now()`. `recordUserAttempt` grades on the server (`gradeAttempt`).
- `shared/progress.mjs`: `latestPerQuestion` (later input item wins on equal timestamps, `>=`) and `calculateProgressStats(bundle, attempts, domainTitles)`. Counts come from intersecting attempts with the bundle's question ids, so attempts on questions outside the bundle (retired or unknown) never count.
- `client/src/services/progressStore.ts`: the web dashboard projects the **local** per-owner log (`<base>:guest` / `<base>:user:<id>`). That log can hold rows the server never has: guest rows, pre-#208 rows with no `optionId`, `serverRejected` rows, and unsynced offline rows. `syncFromServer` appends only server rows strictly newer than local and backfills unsynced rows. Web output is therefore a projection over server ∪ local-only rows. A server-side projection can equal it only for the server-recorded subset.
- `PRIVACY.md`: lists e-mail, names, ZITADEL id, attempts, reports and votes, all "until account deletion", with backups for about 14 days. It covers session cookies. It mentions no OAuth grants issued **by** Academy, no third-party MCP hosts, and no consent for them.
- Migrations are hand-written node-pg-migrate files (`migrations/`). The better-auth tables were created by hand in `1754607600000_better-auth-schema.mjs`.

Deployed state checked:

- `mctl_get_service_config(labs, mctl-academy)`: image tag `0.1.101`, host `academy.mctl.ai`, port 8080, base-service, `hasDatabase: true`.
- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `labs-mctl-academy` Healthy / Synced, updated 2026-11-29T00:14:59Z.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: `env` has only `APP_ENV`, `MCTL_ACADEMY_STATS_ADMINS`. There is **no `ACADEMY_MCP`** in env. The ExternalSecret keys are `GITHUB_CLIENT_ID/SECRET`, `PUBLIC_BASE_URL`, `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`, and there are no `ZITADEL_*` keys. Vault contents and `mctl-academy-secrets` were not read, so whether ZITADEL is configured in production is **not observed**.
- ZITADEL's deployment manifest and version were not found under `$MCTL_GITOPS_ROOT/services` or `tenants`, so they were **not observed**. The latest upstream release is `v4.20.6` (2026-11-25, `gh release view -R zitadel/zitadel`).
- mctlhq/.github#44 (closed): Phase 0 GO 2026-09-10. Portal-to-upstream OAuth uses the pre-registered public client `cloudflare-portal-mcp` (`none` + PKCE S256) against **each upstream's own AS**. CIMD PASS on 2026-09-12, DCR is compatibility only, and the allowlist is `default_disabled: true`.
- mctlhq/.github#35 (open, **paused 2026-10-12** by owner decision): the private aggregate `mcp.mctl.ai/mcp`, gated by Cloudflare Access identities, with upstreams `tg`, `seerrsense`, `api`.
- mctlhq/mctl-portal#35 and #44 are an unrelated security fix and a release PR. The issue's "Portal #35/#44" resolves to mctlhq/.github#35/#44, consistent with the #634 design ("platform #44").

Upstream versions checked (npm registry, GitHub, 2026-11-29):

- MCP authorization spec: `https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization` (HTTP 200). It requires RFC 9728 PRM, RFC 8707 `resource` in authorization and token requests, audience validation, 401 on invalid or expired tokens, and a client ID through CIMD, pre-registration or DCR. The transport is pinned at `2025-11-25` (`https://modelcontextprotocol.io/specification/2025-11-25`).
- MCP SDK: `@modelcontextprotocol/sdk` latest is `1.32.2` (2026-10-23), with `LATEST_PROTOCOL_VERSION = '2025-11-25'`. The v2 split `@modelcontextprotocol/core`/`server` 2.4.0 is also at `2025-11-25`. `WebStandardStreamableHTTPServerTransport.handleRequest(req, { authInfo })` passes `authInfo` to handlers (`dist/esm/server/webStandardStreamableHttp.js`). Release notes: https://github.com/modelcontextprotocol/typescript-sdk/releases
- AS library: `@better-auth/oauth-provider` latest `1.7.29` (2026-11-28), peer `better-auth ^1.7.29`, docs https://www.better-auth.com/docs/plugins/oauth-provider. The tarball was inspected without execution. It has `/oauth2/authorize`, `/token`, `/revoke`, `/introspect`, `/consent`, `/.well-known/oauth-authorization-server`, and `/.well-known/oauth-protected-resource` helpers. `code_challenge_methods_supported: ["S256"]`, `authorization_response_iss_parameter_supported` (RFC 9207), RFC 8707 resource registry with `invalid_target`, opaque tokens with `disableJwtPlugin`, `revoked` columns on access and refresh tokens, `rotatedAt` with replay-response grace, DPoP. `allowDynamicClientRegistration` defaults to false. CIMD is a separate `@better-auth/cimd` plugin (1.7.29) that is not installed.
- ZITADEL: open issues zitadel/zitadel#12710 "Support OAuth 2.0 Resource Indicators (RFC 8707)", #10139 "Restrict issuance of `urn:zitadel:iam:org:project:id:{projectid}:aud` tokens to pre-authorized project IDs", and #9810 "Implement OAuth 2.0 Dynamic Client Registration (RFC 7591)". No CIMD issue or support was found.

## Proposed solution

### AS verdicts

Each gate is marked A (better-auth oauth-provider, in-process), B1 (ZITADEL as AS) or B2 (Cloudflare Portal path).

- **PRM (RFC 9728).** Academy (the RS) must serve PRM under every option. For A, plugin helpers exist (ok). For B1 the RS serves it (ok). For B2 the Portal needs the upstream's PRM and AS anyway.
- **RFC 8707 resource / audience binding.** A has a resource registry with `invalid_target` (ok). B1 fails: there is no `resource` support (#12710), and project-aud scopes are not restricted per client (#10139). For B2, the upstream AS decides.
- **PKCE S256.** A supports S256 only (ok). B1 supports it (ok). For B2, the Portal uses S256 against the upstream AS.
- **Strict issuer, signature, expiry and scope.** For A, the token is checked by local DB lookup in the same process, with RFC 9207 iss (ok). B1 could do this through JWT plus introspection, but audience is not bindable. For B2, the upstream AS decides.
- **Client registration without DCR.** A has pre-registration, with DCR off by default (ok). B1 has pre-registration in zitadel-iac only, and per-host IaC changes are outside Academy. B2 uses Portal pre-registration or CIMD toward the upstream AS (Portal only).
- **Next-use revocation for access and refresh tokens.** A has a `revoked` row check on every use (ok). B1 needs a network introspection call on every request, and Academy account deletion does not revoke ZITADEL grants. For B2, the upstream AS decides.
- **Refresh rotation.** A has `rotatedAt` and replay grace (ok). B1 rotates in ZITADEL. For B2, the upstream AS decides.
- **Deletion across systems.** A uses one DB with FK cascade (ok once the migration declares it). B1 fails: two systems, and no deletion hook from Academy to ZITADEL. B2 fails: three systems (Access, Portal, Academy).
- **Covers every learner.** A covers all users: GitHub, Google and ZITADEL (ok). B1 covers ZITADEL users only, and linking is forbidden by `refuseZitadelCrossLink`. B2 covers only Cloudflare Access identities, which are private and keyed by e-mail.
- **Availability of the path.** A runs in-process. B1 needs external IaC per host. B2's epic has been paused since 2026-10-12.
- **Verdicts.**
  - **A: CONDITIONAL GO.** The condition is the synthetic proof in tasks.md, with issuance off.
  - **B1: NO-GO.**
  - **B2: NO-GO as an AS.** It is a possible later distribution channel under G6/G7, and as an upstream Academy would still use A.

B1 fails a MUST of the authorization spec. The spec requires the `resource` parameter to be included and audience-validated per RFC 8707, and ZITADEL can only express audience through project scopes that any client can request. It would also exclude GitHub and Google learners, unless the forbidden implicit linking is reintroduced. B2 is not an AS: in #44 the Portal acted as an OAuth **client** of each upstream's own AS (cells 3 and 4), so choosing it does not remove the AS decision.

The overall verdict: personal tools stay disabled. Option A may enter one bounded, flag-gated synthetic-proof slice (W1b-impl). Issuance in any deployed environment is a later owner decision (G1b-issue).

### W1b-impl: the smallest slice if approved

1. **Dependencies (preparatory PR).** Pin `better-auth` and `@better-auth/oauth-provider` exactly at `1.7.29` and update `bun.lock`. The full existing auth suite must stay green: `tests/auth.test.mjs`, `tests/zitadel*.test.mjs`, `tests/github-signin.test.mjs`, `tests/account.test.mjs`. This PR adds no plugin registration.
2. **Second flag.** Add `ACADEMY_MCP_AUTH`. When it is not exactly `on`, the `oauthProvider` plugin is not passed to `betterAuth`, so `plugins` stays as today. `/mcp/me` and the well-known routes are not mounted. `ACADEMY_MCP_AUTH=on` without `ACADEMY_MCP=on`, or without `PUBLIC_BASE_URL`/`BETTER_AUTH_URL`, is a boot error, in the same style as `assertZitadelConfigValid`.
3. **AS configuration (`server/auth.mjs`).**
   - `oauthProvider({...})` with `disableJwtPlugin: true`, so access tokens are always opaque and there is no offline-verifiable JWT that could outlive revocation.
   - `allowDynamicClientRegistration: false` and no `@better-auth/cimd`.
   - Public clients only (`token_endpoint_auth_method: none`), PKCE S256 required, and exact redirect URI match.
   - One registered resource: `${PUBLIC_BASE_URL}/mcp/me`. The only scope is `academy:progress.read`, and `openid`/`profile`/`email` are not offered to MCP clients.
   - Access TTL 15 min and refresh TTL 30 days, with rotation on every use.
   - A consent page in the Vue client that names the client, the scope and the host disclosure.
   - The login step reuses the existing better-auth session cookie **at the AS only** (`/api/auth/oauth2/authorize`). The MCP resource never reads cookies.
   - Clients are created only by an operator script (`scripts/oauth-client.mjs create|disable`) against the AS API. W1b-impl tests use synthetic clients, and no deployed client is created.
4. **Migration (`migrations/<ts>_oauth_provider.mjs`).** Hand-written tables `oauthClient`, `oauthResource`, `oauthClientResource`, `oauthAccessToken`, `oauthRefreshToken` and `oauthConsent`, mirroring the plugin schema of 1.7.29. Every `userId` gets **explicit `ON DELETE CASCADE`** to `"user"(id)` and `sessionId` gets `ON DELETE SET NULL`. Token values are stored hashed, which the implementation must verify against the plugin option and fail the PR if it does not hold. There is a down migration. `DELETE /api/account` stays one statement, and the cascade removes grants.
5. **Transport separation (`server/academy/mcp.mjs`).**
   - `/mcp` is unchanged and still refuses `Authorization`.
   - A new `createPersonalMcpRouter` is mounted at `/mcp/me` with its own `McpServer`. It lists only `academy_get_progress`, and `academy_catalog`/`academy_course` are not duplicated there. It refuses `Cookie`. It applies the same Origin, body and rate guards plus a per-token-row limiter. A missing or invalid bearer gets 401 with `WWW-Authenticate: Bearer resource_metadata=".../.well-known/oauth-protected-resource/mcp/me"`, and insufficient scope gets 403 `error="insufficient_scope", scope="academy:progress.read"`.
   - PRM is served at `/.well-known/oauth-protected-resource/mcp/me` (RFC 9728 path-suffixed form).
   - AS metadata is served at the RFC 8414 location for the better-auth issuer. The implementation verifies the exact path for issuer `BETTER_AUTH_URL/api/auth`.
   - The anonymous `/mcp` advertises no PRM and returns no `WWW-Authenticate`.
6. **Verifier (`server/academy/bearer.mjs`).** It extracts exactly one `Bearer` token from the header, and rejects tokens in the query string or body. It performs one DB read per request through the plugin API, or a SQL join, of `oauthAccessToken` ⋈ `oauthClient` ⋈ `oauthConsent` ⋈ `"user"`. It checks: not revoked, `expiresAt > now()`, the canonical resource present, the scope present, the client enabled, the consent present and the user present. It produces `authInfo = { clientId, scopes, extra: { userId } }`, which is handed to `transport.handleRequest(req, { parsedBody, authInfo })`. Tool handlers read `userId` only from `extra.authInfo`. HTTP introspection is not used, because the AS is the same process and DB. Errors are logged as a code only, never a token or claims.
7. **Tool `academy_get_progress({ courseId })`.** It uses a strict zod input (`courseId` regex `COURSE_ID_PATTERN`, `additionalProperties: false`) with read-only annotations. It loads `getUserAttemptLog(userId)`, a new function in `server/db.mjs` that returns all of the user's rows `ORDER BY attempted_at ASC, id ASC`. It then calls `calculateProgressStats(eligibleBundleFor(courseId), log, domainTitles)` from `shared/progress.mjs`, using the same validated internal bundle as `server/academy/catalog.mjs` and never `server/questions.mjs`. It returns the stats plus `{ scope: "server_recorded_attempts" }`. The output has no e-mail, name, ids of other users or question text.
8. **Canonical tie-break (`server/db.mjs:getUserAttempts`).** Change the order to `ORDER BY question_id, attempted_at DESC, id DESC`. `latestPerQuestion` over the `(attempted_at ASC, id ASC)` log then picks the max `(attempted_at, id)`, which is exactly the row `DISTINCT ON` picks. The web (after sync) and MCP agree on the server-recorded subset. The only observable REST change is that a previously unspecified tie becomes deterministic.
9. **Revocation UI.** Add an account-page "Connected apps" list. A new same-origin, CSRF-guarded `GET`/`DELETE /api/account/connections` deletes the (user, client) consent and marks every access and refresh token of that pair revoked in one transaction.
10. **Docs.** Extend `docs/mcp-local-adapter.md` with an "Authenticated endpoint" section. Draft the PRIVACY.md changes in the same PR, under the "not yet issued" heading below. They must be merged before G1b-issue.

### Parity definition

Parity is claimed **only** for server-recorded attempts:
`academy_get_progress(c)` must equal `calculateProgressStats(bundle_c, serverLog)` and must equal the web dashboard after a completed `syncFromServer` on a device with no local-only rows.

- Tied timestamps resolve through `id`, as in item 8.
- Retired or unknown questions are excluded by bundle intersection on both sides, and the attempt rows are untouched, which preserves attempt immutability as defined in CLAUDE.md.
- Guest rows, pre-#208 rows, `serverRejected` rows and unsynced offline rows are invisible to MCP by construction, and the `scope` label says so.
- The synthetic test builds the same rows for both paths and compares deep-equal output.

### Privacy preconditions (before any grant is issued)

PRIVACY.md must add the following:

- A row "Connected MCP apps", recording the client name, scopes, resource, consent time and token hashes. The rows are kept until revoked, expired (refresh at most 30 days) or the account is deleted, and backups keep them for about 14 days.
- A statement that progress returned to a host leaves Academy and is then governed by that host's own terms. The host may pass it to its model provider.
- That consent is per client, explicit, and revocable from "Connected apps".
- That account deletion removes every grant immediately.
- That no e-mail or name is sent to MCP clients.
- That tokens are not used to call any other service.

The consent page must show the same text. The host disclosure must be reviewed per pre-registered host under LEGAL.md at G1b-issue.

## Alternatives

- **ZITADEL as the AS (B1).** Rejected as described above: there is no RFC 8707 support, audience confusion is possible through unrestricted project-aud scopes, it covers only ZITADEL learners, every host needs external IaC, and deletion spans two systems. It can be revisited if zitadel#12710 and #10139 ship and an Academy-to-ZITADEL grant revocation hook exists.
- **Register Academy as an upstream behind the Cloudflare Portal (B2).** Rejected for W1b. The Portal needs an upstream AS anyway (the Portal acts as a client, per #44 cell 3). It is private and gated by Access, which does not suit public learners. Its epic is paused, and it adds Cloudflare as a third system in deletion. It stays an option for G6/G7 distribution, with Academy's A-based AS as the upstream.
- **One `/mcp` endpoint with the tool list conditional on a token.** Rejected. It changes the W1a anonymous contract, which refuses credentials, it mixes anonymous and authenticated discovery, and it makes the "no personal tool discovery anonymously" negative test depend on header handling instead of routing.
- **JWT access tokens verified offline with a short TTL.** Rejected. Gate R4 of #634 forbids TTL-only revocation. Opaque tokens with a same-request DB check give next-use revocation at negligible cost (one indexed lookup on an existing pool).
- **Accept the better-auth web session cookie on `/mcp/me`.** Rejected. Cookie auth is forbidden by the gates and is CSRF-prone from host webviews.

## Platform impact

- **Migrations.** One new additive migration (OAuth tables) with a down migration. Nothing is applied to production until the slice is deployed under a separate decision. Existing tables are unchanged. The `getUserAttempts` tie-break is a query change only, and an index on `attempts(user_id, question_id, attempted_at, id)` is optional and measured first.
- **Backward compatibility.** With both flags unset, behaviour is byte-identical to today, which a flag-off test proves. The only dependency effect is the better-auth bump 1.7.15 to 1.7.29, which ships in a preparatory PR with the full auth regression suite.
- **Resources.** In-process, with no new service, gateway, account or paid inference. Each authenticated call costs one extra DB read and does no outbound HTTP. The image delta is recorded against the 512Mi limit.
- **Risks and mitigations.**
  - The better-auth bump could regress sign-in. Mitigation: a separate PR and the existing tests.
  - The plugin's default FK `onDelete` could block account deletion. Mitigation: explicit cascade in our own migration and test T9.
  - Token leakage in logs. Mitigation: path and status logging plus a log-scan test.
  - IDOR. Mitigation: no id arguments, with userId taken only from the token row.
  - Host data disclosure. Mitigation: issuance off until the privacy precondition is met and owner GO.
  - SDK protocol lag (`2025-11-25`). Mitigation: recorded as an open question, with no claim of `2026-07-28`.
- **Deployment.** None authorized. `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay unset in `services/labs/mctl-academy/values.yaml`. No client is registered.
