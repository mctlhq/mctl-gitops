# Tasks: issue-637-w1b-investigation-personal-oauth-and-rea

This proposal (issue #637) is the investigation deliverable. It is complete when
the verdicts in design.md are accepted. The tasks below are the W1b-impl slice.
They run only after a separate owner approval of this proposal, and they never
include issuing tokens, registering a real client, enabling a flag in a deployed
environment, or any GitOps change.

- [ ] 1. Preparatory PR: pin `better-auth` and `@better-auth/oauth-provider` exactly at `1.7.29` and update `bun.lock`. Make no plugin registration and no behaviour change. — DoD: the full `test:server` list (including `tests/auth.test.mjs`, `tests/zitadel.test.mjs`, `tests/zitadel-signin.test.mjs`, `tests/github-signin.test.mjs`, `tests/account.test.mjs`), `typecheck`, `lint` and the e2e suites pass unchanged. The PR records upstream release-note links, and `claude-review.yml` shows no open P1/P2.
- [ ] 2. Add the `ACADEMY_MCP_AUTH` flag and its boot assertions (requires `ACADEMY_MCP=on`, `PUBLIC_BASE_URL` and `BETTER_AUTH_URL`) in `server/auth.mjs`/`server/app.mjs` (depends on 1). — DoD: when the flag is off, `plugins` is unchanged and no OAuth or well-known route exists. A misconfiguration fails the boot with a clear message.
- [ ] 3. Migration `migrations/<ts>_oauth_provider.mjs` for the plugin tables, with explicit `ON DELETE CASCADE` on every `userId`, `SET NULL` on `sessionId`, hashed token storage verified, and a down migration (depends on 1). — DoD: scratch up/down/up passes, the schema matches the plugin's 1.7.29 model, and `DELETE FROM "user"` succeeds with live grant rows present.
- [ ] 4. Configure `oauthProvider` in `server/auth.mjs`: `disableJwtPlugin: true`, DCR off, no CIMD, public clients with PKCE S256 only, exact redirect URIs, one resource `${PUBLIC_BASE_URL}/mcp/me`, scope `academy:progress.read`, TTLs and refresh rotation (depends on 2, 3). — DoD: the AS metadata document advertises only S256, has no `registration_endpoint`, and reports `authorization_response_iss_parameter_supported: true`. A synthetic flow issues opaque tokens bound to the resource.
- [ ] 5. Operator script `scripts/oauth-client.mjs create|disable|list` for pre-registered clients (depends on 4). — DoD: it is used only by tests in this slice, and the docs state that registering a deployed client needs a G1b-issue decision.
- [ ] 6. Consent page in the Vue client (client name, scope, host disclosure text, approve or deny) wired to the plugin's consent endpoint (depends on 4). — DoD: Playwright covers approve and deny, accessibility is preserved, and CSP/frame headers in `server/middleware/security-headers.mjs` are unchanged.
- [ ] 7. Bearer verifier `server/academy/bearer.mjs`: one-header extraction and a single DB check of the token, client, consent and user, with resource, scope and expiry checks. Errors are code only (depends on 4). — DoD: unit tests for every rejection reason, and no token text in any log line.
- [ ] 8. Personal transport `createPersonalMcpRouter` at `/mcp/me` plus PRM at `/.well-known/oauth-protected-resource/mcp/me`. It refuses cookies, uses the existing guards plus a per-token limiter, and answers 401/403 with `WWW-Authenticate`. `/mcp` is unchanged (depends on 7). — DoD: the official SDK client completes initialize, tools/list and tools/call with a synthetic token. `tools/list` on `/mcp/me` shows only `academy_get_progress`.
- [ ] 9. `getUserAttemptLog` (`ORDER BY attempted_at ASC, id ASC`) and the `getUserAttempts` tie-break `attempted_at DESC, id DESC` in `server/db.mjs`, including in the in-memory fallback (depends on 1). — DoD: the parity tests T12-T14 pass, and existing attempts tests are unchanged apart from the deterministic tie.
- [ ] 10. Tool `academy_get_progress({courseId})` using `shared/progress.mjs` and the validated internal bundle, with the `scope: "server_recorded_attempts"` label (depends on 8, 9). — DoD: strict schema, typed `not_found`, zero counts for an empty log, and no personal identifiers in the output.
- [ ] 11. "Connected apps": `GET`/`DELETE /api/account/connections` (same-origin, CSRF) plus an account-page list. Revoking deletes the consent and revokes the pair's tokens in one transaction (depends on 4). — DoD: T7 passes, and the UI is covered by Playwright.
- [ ] 12. Docs: `docs/mcp-local-adapter.md` "Authenticated endpoint", and PRIVACY.md and consent copy per design.md "Privacy preconditions", marked as not yet issued (depends on 6, 11). — DoD: reviewed under LEGAL.md naming rules, with the explicit statement that no grant is issued in any deployed environment.
- [ ] 13. Add every new test file to the explicit `test:server` list in `package.json` (depends on all). — DoD: CI runs them, which a deliberately failing local test proves before it is reverted.

## Tests

Synthetic identities and clients only. No production host, account or token.

- [ ] T1. Flag-off baseline: with `ACADEMY_MCP_AUTH` unset (and with `ACADEMY_MCP` on or off), every route matches the recorded W1a baseline, including `/mcp/me`, `/.well-known/oauth-*` and `/api/auth/oauth2/*`.
- [ ] T2. Anonymous separation: `/mcp` still refuses `Authorization: Bearer <valid token>` with 400 and lists only the two catalog tools. `/mcp/me` without a token gets 401 with `resource_metadata` and lists no tools. Neither endpoint advertises the other's tools.
- [ ] T3. Authorization request negatives: no PKCE, `plain`, a missing `resource`, a foreign `resource`, an unknown or disabled `client_id`, and a non-exact `redirect_uri` are all refused, and a DCR POST is refused or absent.
- [ ] T4. Token negatives on `/mcp/me` all get 401 `invalid_token` and execute no tool:
  - a malformed token;
  - a token from a foreign issuer, and a JWT signed by another key;
  - an expired token;
  - a token bound to another resource (a second synthetic resource);
  - a token in the query string;
  - two `Authorization` headers.
- [ ] T5. Scope: a token without `academy:progress.read` gets 403 `insufficient_scope`.
- [ ] T6. Revocation at next use: revoke the access token through `/oauth2/revoke`, then the next call gets 401. Revoke the refresh token, then the refresh fails and existing access tokens of that grant are rejected.
- [ ] T7. Connected-apps revoke: after `DELETE /api/account/connections`, both the access and the refresh token get 401 or `invalid_grant` on next use, before TTL expiry.
- [ ] T8. Refresh rotation: the old refresh token is rejected after rotation outside the replay grace, and an identical replay inside the grace returns the stored response without minting a new family.
- [ ] T9. Account deletion: with live grants, `DELETE /api/account` succeeds. Every OAuth row of the user is gone, and both token types get 401 on next use. No row of another user is touched.
- [ ] T10. Identity and IDOR: user A's token always returns A's data. Extra input properties such as `userId` and `email` are rejected by the strict schema. A token whose user row was deleted gets 401. A ZITADEL synthetic user and a GitHub synthetic user with the same e-mail remain two accounts (the `refuseZitadelCrossLink` regression).
- [ ] T11. No passthrough and no logging: an outbound-fetch spy sees zero calls during authenticated tool calls, and captured logs contain no token, code or verifier strings.
- [ ] T12. Tie parity: two server rows for one question with equal `attempted_at` and different `id` give the same selected row from `GET /api/attempts` and from `academy_get_progress`, and the result is stable over 100 repetitions.
- [ ] T13. Retired-question parity: attempts on a question absent from the eligible bundle are excluded from MCP and web stats alike, and the attempt rows are unchanged afterwards.
- [ ] T14. Guest and offline scope: a client log with guest, pre-#208, `serverRejected` and unsynced rows does not change MCP output. After `syncFromServer` on a device with only server rows, the web stats deep-equal the MCP stats.
- [ ] T15. Abuse bounds: per-token and per-IP rate limits on `/mcp/me` and the token endpoint return 429, and the body-size limit returns 413.

## Rollback

This step changes nothing at runtime, so there is nothing to roll back. For
W1b-impl, the first step is to unset `ACADEMY_MCP_AUTH`, which is already unset
everywhere and is never set by this slice. That removes every OAuth and personal
route without a deploy. The next step is a code-only revert of the
implementation PR. The OAuth migration has a down migration that drops only the
new tables, and existing user, attempt and session data are untouched. If the
better-auth bump (task 1) regresses sign-in, revert that preparatory PR on its
own. The tie-break query change reverts with the code and changes no stored
data.
