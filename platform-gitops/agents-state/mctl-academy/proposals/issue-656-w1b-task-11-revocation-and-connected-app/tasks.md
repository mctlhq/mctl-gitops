# Tasks: issue-656-w1b-task-11-revocation-and-connected-app

One PR in mctlhq/mctl-academy. The body uses `Refs #656`, `Refs #637` and `Refs #634`, never a closing keyword.

`ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay off everywhere. The implementer makes no GitOps, Vault, Portal or ZITADEL change and no deploy, registers no real client and issues no real token. Every client, user, session and token in the tests is synthetic, in a throwaway database (`tests/helpers/oauth-db.mjs`).

- [ ] 1. Migration `migrations/1755300000000_oauth-revocation.mjs` (design.md "Proposed solution" 1a-1g). — DoD:
  - It adds `academy_try_jsonb`, `academy_oauth_revoke_pair`, the AFTER DELETE and AFTER UPDATE consent triggers, and the BEFORE INSERT guard on `oauthAccessToken` and `oauthRefreshToken`.
  - It changes `oauthAccessToken.sessionId` to ON DELETE CASCADE. The FK name is looked up in `pg_constraint`, never assumed.
  - It runs the one-off `DELETE ... WHERE "sessionId" IS NULL AND "refreshId" IS NULL`.
  - It runs `REVOKE ALL ON FUNCTION ... FROM public`.
  - `down()` restores the previous schema exactly.
  - A header comment cites the 1.7.29 source lines (`handleRefreshTokenGrant`, `invalidateRefreshFamily` TODO, `createVerificationValue` value shape, `isSessionBoundRefreshToken`).
  - `tests/oauth-migration.test.mjs` is updated:
    - `EXPECTED_FKS["oauthAccessToken.sessionId"]` becomes `c`.
    - T5 becomes "deleting a session deletes the access row and keeps the refresh row with sessionId NULL".
    - T3-T5 seed an `oauthConsent` row before inserting tokens.
    - Up, then down, then up runs clean on a throwaway DB.
- [ ] 2. Block the provider consent endpoints (depends on nothing). — DoD:
  - `MCP_AUTH_INVARIANTS.blockedAuthPaths` in `server/academy/mcp-auth.mjs` gains `/oauth2/get-consent`, `/oauth2/get-consents`, `/oauth2/update-consent` and `/oauth2/delete-consent`, with a comment.
  - `/oauth2/consent` stays open.
  - The test that pins the blocked list asserts each new path answers the blocked response with the flag on.
  - The flag-off route table and probes (`tests/academy-mcp-auth-on.test.mjs`, `tests/auth-options-fingerprint.test.mjs`) are unchanged, or are regenerated only where the frozen invariants are fingerprinted, with the reason stated in the PR.
- [ ] 3. Route `server/routes/account-connections.mjs` with `createConnectionsRouter({ pool, getSession })` (depends on 1). — DoD:
  - `GET /` and `DELETE /:clientId` behave exactly as in requirements.md "List" and "Revoke": same-origin, rate limit on DELETE, 401, 400, one transaction, one retry on `40P01`/`40001`, 204 in every success case, 500 on failure.
  - The GET item mapper emits exactly `clientId`, `clientName`, `scopes` and `consentedAt`.
  - No input names a user.
  - The JSDoc states the field list and the idempotency contract.
- [ ] 4. Wiring in `server/app.mjs` (depends on 3). — DoD:
  - The connections router is mounted only when `mcpAuthConfig` is set, before `/api/account` and the catch-all.
  - `/api/sign-in-options` adds `connectedApps: true` only when the flag is on.
  - With the flag off the route table printed by `tests/helpers/print-app-routes.mjs` and the `/api/sign-in-options` body are byte-identical to 0.1.106.
- [ ] 5. Client "Connected apps" (depends on 4). — DoD:
  - `client/src/services/connectedApps.ts` (fetch, shape validation, revoke), `client/src/components/ConnectedAppsDialog.vue`, and the menu item in `client/src/components/UserNav.vue`, all as in design.md section 4.
  - No `v-html`, no inline style, no image.
  - States for loading, error with Retry, empty and list.
  - Revoke goes through `ConfirmDialog` and checks `res.ok`.
  - Vitest component tests sit next to the existing ones (`client/src/components/__tests__/`).
- [ ] 6. Test wiring (depends on 1-5). — DoD:
  - The new server test files are appended to the `test:server` list in `package.json`.
  - `playwright.client.config.ts` `testMatch` includes `connected-apps.spec.ts`.
  - `format:check`, `lint`, `typecheck`, the client tests, both Playwright configs and the full `test:server` list pass in CI with a database.
  - The PR body contains the revert matrix below.

## Tests

All server tests use a throwaway DB with every migration applied, the flag on in-process, and synthetic clients seeded server-side with their `oauthClientResource` link, as in `tests/helpers/mcp-oauth-flow.mjs`. "Usable" means `/mcp/me` accepts the access token, or `/api/auth/oauth2/token` with `grant_type=refresh_token` returns 200.

- [ ] T6. Token storage: after a Connected-apps revoke and a new grant, no `oauthAccessToken.token` or `oauthRefreshToken.token` equals a bearer value, and the GET body contains no bearer and no stored hash. This asserts on the raw response text.
- [ ] T7. Next-use revocation through Connected apps:
  - Learner A completes a code flow with `offline_access` and holds access token AT1 and refresh token RT1.
  - `DELETE /api/account/connections/<client>` returns 204.
  - Then: AT1 gets 401 at `/mcp/me`; RT1 gets `invalid_grant`; the pair has no rows in `oauthConsent`, `oauthAccessToken` or `oauthRefreshToken`.
  - After A grants the same client again, RT1 and AT1 are **still** refused. This is the B3 revival case.
- [ ] T7b. B3 through paths other than the route: a direct `DELETE FROM "oauthConsent"` (standing in for the provider's `delete-consent`, which task 2 blocks) and a cascade from `oauthClient` deletion each leave RT1 is refused and the pair's tokens are gone. The same holds for a consent `UPDATE` that drops `academy:progress.read`. An `UPDATE` that only widens scopes keeps the tokens usable.
- [ ] T7c. The four provider consent endpoints return the blocked answer with the flag on.
- [ ] T8b. B4:
  - A direct `DELETE FROM "session"` deletes the access row bound to it, at once. Its next use is 401, with no TTL wait.
  - The `offline_access` refresh token survives with `sessionId` NULL.
  - A refresh yields an access token with `sessionId` NULL that is usable.
  - A real `POST /api/auth/sign-out` behaves the same way: the owner decision is unchanged.
- [ ] T9. Account deletion with OAuth rows: a learner with a consent, AT, RT, a pending code, and an unrelated `verification` row whose `value` is not JSON. `DELETE /api/account` returns 200. Every OAuth row of the learner and the pending code are gone. The non-JSON row of another identifier remains.
- [ ] T10. Transactionality: install a test-only `BEFORE DELETE ON "oauthRefreshToken"` trigger that raises, then revoke. The answer is 500 `revocation_failed`, and the consent, AT, RT and pending code are all still present. Repeat with an injected pool whose second query throws (route-level failure): same result, and the pool client is released.
- [ ] T11. Idempotency:
  - A double revoke gives 204 and 204.
  - Revoking an unknown `clientId` gives 204.
  - Revoking a client that only learner B has connected gives 204, and B's grant is still usable.
  - All three bodies are empty and byte-identical.
  - Two concurrent revokes of the same pair (`Promise.all`) both give 204 and leave no rows.
- [ ] T12. Races:
  - (a) Revoke concurrent with refresh. Hold a refresh mid-flight with a test-only `pg_sleep` in a BEFORE INSERT trigger on `oauthRefreshToken`, revoke, then release. The refresh answers non-2xx with no token in the body, or, if it committed first, its new tokens are deleted. In both cases no row of the pair remains, and RT1 and any new RT are refused.
  - (b) Revoke concurrent with code exchange, the same way on `oauthAccessToken`. The same result holds, and the pending code is unusable.
  - (c) A pending code issued before the revoke and exchanged after it gets `invalid_grant`.
- [ ] T13. CSRF and session, for GET and DELETE:
  - A foreign `Origin` gets 403.
  - `Sec-Fetch-Site: cross-site` gets 403.
  - Missing `Origin` with no session gets 401.
  - Missing `Origin` with a session is accepted, which documents the account-deletion parity.
  - `POST`/`PUT`/`PATCH` with `text/plain`, `application/x-www-form-urlencoded` and `multipart/form-data` get the catch-all 404 and revoke nothing.
  - A malformed `clientId` gets 400.
- [ ] T14. IDOR:
  - A's GET lists only A's connections, with exactly the four fields per item.
  - A's DELETE with B's `clientId`, with B's consent id, or with `?userId=`, `?user_id=` or a JSON body `{"userId":B}` leaves B's grant usable.
  - No B data appears in any response.
- [ ] T15. User isolation: revoking (A, C1) leaves (B, C1) and (A, C2) usable through both access and refresh.
- [ ] T16. Flag off:
  - GET and DELETE on `/api/account/connections` and `/api/account/connections/x` get 404 `{"error":"not_found"}`.
  - `/api/sign-in-options` is byte-identical to the 0.1.106 body.
  - `DELETE /api/account` is unchanged.
  - Security headers on these responses are unchanged.
- [ ] T17. List errors: an injected pool that throws on the GET query gets 500 `connections_unavailable`, never 200 `[]`.
- [ ] T18. Client unit tests (Vitest):
  - Shape validation rejects malformed bodies.
  - The dialog shows the error state, not the empty state, on a failed load.
  - The client name `<img src=x onerror=alert(1)>` renders as literal text.
  - The menu item is absent for a guest, for `connectedApps` absent, and for a failed `/api/sign-in-options`.
- [ ] T19. Playwright (`e2e/connected-apps.spec.ts`, client config, mocked `/api/*`):
  - Open the dialog from the account menu using the keyboard only.
  - The list shows the name, plain-language scopes and the consent time.
  - Disconnect asks for confirmation. Cancel keeps the item, and confirm sends DELETE and removes it.
  - A 500 on DELETE shows an alert and keeps the item.
  - A failed GET shows Retry.
  - The flag off (`/api/sign-in-options` without `connectedApps`) shows no item, and no request to `/api/account/connections` is observed.
  - Focus returns to the trigger on close.

### Revert matrix (in the PR body)

For each negative test, the PR lists the check that was removed and shows the resulting failure (test name plus assertion):

| Check removed | Test that must fail |
|---|---|
| AFTER DELETE consent trigger | T7b, T9 (pending code) |
| AFTER UPDATE consent trigger | T7b (narrowing) |
| BEFORE INSERT guard | T12a, T12b |
| Code sweep in `academy_oauth_revoke_pair` | T12c |
| `ON DELETE CASCADE` on `oauthAccessToken.sessionId` | T8b |
| `academy_try_jsonb` exception handler | T9 |
| Transaction (statements in autocommit) | T10 |
| Orphan sweep call in the route | T7 (seed an orphan RT without consent) |
| `requireSameOrigin` on the router | T13 |
| `WHERE "userId" = $1` in GET or DELETE | T14, T15 |
| Field mapper (spread the row instead) | T6, T14 |
| `res.ok` check in the client | T19 (500 on DELETE) |
| Text rendering (switch to `v-html`) | T18 |
| Flag gate on mount | T16 |
| Consent endpoints in `blockedAuthPaths` | T7c |

## Rollback

- Revert the PR, or roll the image back to 0.1.106. Both are safe with the migration applied. With the flags off, 0.1.106 never writes the OAuth tables, so the triggers and the CASCADE FK are inert. Its `initDb()` finds no pending migration and boots, as verified for #647.
- To remove the schema objects as well, run the migration's `down()`. It drops the four triggers and three functions and restores `oauthAccessToken.sessionId` to ON DELETE SET NULL. Rows deleted by revocations or by the one-off NULL-session cleanup (0 expected) are not restored. Those deletions were revocations by intent.
- No configuration, GitOps or Vault state is changed by this task, so there is nothing else to undo.
