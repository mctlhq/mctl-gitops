# Design: issue-656-w1b-task-11-revocation-and-connected-app

## Current state

### Server

- `server/routes/account.mjs`: `accountRouter` has one route, `DELETE /` (`DELETE /api/account`). It is guarded by `requireSameOrigin` (`server/middleware/csrf.mjs`), reads the session with `auth.api.getSession`, and runs one statement, `DELETE FROM "user" WHERE id = $1`, on `authPool`. Every user FK cascades.
- `server/middleware/csrf.mjs` `requireSameOrigin`: it rejects `Sec-Fetch-Site: cross-site` and any `Origin` that `originAllowed` (`server/middleware/origin.mjs`) does not match against `PUBLIC_BASE_URL`. When `PUBLIC_BASE_URL` is unset, only loopback is allowed. A request with neither header passes.
- `server/app.mjs`:
  - Mounts `/api/account` at line 164 and `GET /api/sign-in-options` at line 152 (`{ zitadel }`).
  - The `/api/*` catch-all answers `404 {"error":"not_found"}` (line 335).
  - `mountPersonalMcp` and the token-endpoint limiter are mounted only when `mcpAuthConfig` is set (lines 115-131).
- `server/auth.mjs`:
  - Registers `oauthProvider` through `mcpAuthPlugins(mcpAuth.config, ...)` only when `ACADEMY_MCP_AUTH=on` (line 351).
  - `handleAuthRequest` rewrites `MCP_AUTH_INVARIANTS.blockedAuthPaths` and `blockedAuthPrefixes` to `/api/auth/__blocked__` (lines 372-383).
- `server/academy/mcp-auth.mjs` `MCP_AUTH_INVARIANTS`: a frozen object. `blockedAuthPaths` blocks register, the client writes, userinfo, introspect and end-session. It does **not** block `/oauth2/get-consent`, `/oauth2/get-consents`, `/oauth2/update-consent` or `/oauth2/delete-consent`.
- `server/academy/bearer.mjs` `VERIFY_SQL`, one statement:
  - `revoked IS NULL`, `expiresAt > now()`, the exact resource, client not disabled, user present;
  - `(t."refreshId" IS NULL OR r.revoked IS NULL)`;
  - `(t."sessionId" IS NULL OR s."expiresAt" > now())`;
  - `EXISTS` a consent row for (`userId`, `clientId`) with `academy:progress.read`.

  A deleted session therefore passes, because its `sessionId` is NULL. This is G1b-B4, recorded in #650 requirements amendment item 1.

### Schema

`migrations/1755200000000_oauth-provider-schema.mjs` is active and applied in production by `initDb()`:

- `oauthAccessToken`: `sessionId` → `session(id)` **ON DELETE SET NULL**; `userId`, `clientId` and `refreshId` CASCADE.
- `oauthRefreshToken`: `sessionId` SET NULL; `userId` and `clientId` CASCADE.
- `oauthConsent`: `userId` and `clientId` CASCADE. There is no unique index on (`userId`, `clientId`).
- The tables are revoked from `public` and `academy_readonly`. A down migration drops the seven tables.

Authorization codes are not in an OAuth table. They are better-auth `verification` rows (`migrations/1754607600000_better-auth-schema.mjs`: `identifier`, `value text`, `expiresAt`).

### Installed `@better-auth/oauth-provider` 1.7.29

Read from the published tarball (`npm pack @better-auth/oauth-provider@1.7.29`, `dist/authorize-BNRNu0Vn.mjs` and `dist/resource-challenge-C6hgNsuG.mjs`). `node_modules` is not installed in this clone.

- **Codes.** At `:8933-8946` the code is stored with `createVerificationValue`: `identifier` is the hashed code, and `value` is `JSON.stringify({ type: "authorization_code", query: { client_id, ... }, userId, sessionId, ... })`.
- **Code exchange.** `handleAuthorizationCodeGrant` (`:2308`) checks the code, PKCE, the user, and that the code's **session exists and has not expired** (`:2379-2388`). It then calls `consumeVerificationValue` and `createUserTokens`. It does **not** check consent.
- **Refresh grant.** `handleRefreshTokenGrant` (`:2468-2563`) checks the client, the token row, expiry, resource, scopes and the session (`resolveRefreshTokenSession`). It does **not** check consent, which is B3.
  - A revoked row inside the reuse interval is answered from the stored rotation replay. Outside that interval it triggers `invalidateRefreshFamily`.
  - A row that is not found gives `invalid_grant` ("session not found").
- **Rotation is not transactional.** `invalidateRefreshFamily` (`:1784-1831`) carries the comment "TODO(invalidate-family-race): the two deleteMany calls are not atomic". `createUserTokens` (`:2115`) inserts the refresh row and the access row as separate adapter calls.
- **Session-bound refresh tokens.** `isSessionBoundRefreshToken` returns true only without `offline_access`, and 1.7.29 issues a refresh token only with `offline_access` (`:2135`). So an `offline_access` refresh token outlives its session. A refresh that asks for
  `scope=academy:progress.read` only creates a session-bound refresh row, which
  gets `invalid_grant` after its session is deleted (fails closed).
  - `createRefreshToken` copies `originalRefresh.sessionId`.
  - A refresh after the session ended passes `sid` undefined, so the new access token has `sessionId` NULL.
- **Session delete hooks** (`:7591-7615`): `before` reads the access and refresh rows of the session (`prepareBackchannelLogoutPlan`, `:2947`). `after` sets `revoked` on those access rows and on non-`offline_access` refresh rows. A failed update is only logged. A session deleted outside better-auth runs neither hook.
- **Consent endpoints** (`:6769-6795`): `/oauth2/get-consent`, `/oauth2/get-consents`, `/oauth2/update-consent` and `/oauth2/delete-consent`. Consent is also created or updated by `/oauth2/consent` and by the authorize flow (`:255-285`, an `update` that can replace `scopes`).

### Every path that removes or narrows a consent

| Path | Today | After this proposal |
|---|---|---|
| New `DELETE /api/account/connections/:clientId` | does not exist | transaction: delete consent; the trigger deletes the pair's tokens and codes; orphan sweep |
| Provider `POST /oauth2/delete-consent` | deletes consent; refresh still honoured (B3) | blocked while the flag is on; the trigger would cover it anyway |
| Provider `POST /oauth2/update-consent` (narrowing) | narrows consent; tokens survive | blocked; the trigger covers any narrowing |
| Authorize or `/oauth2/consent` re-consent with fewer scopes | updates `scopes`; tokens survive | the update trigger deletes the old pair's tokens |
| `DELETE FROM "user"` (account deletion) cascade | consent and tokens cascade; pending codes remain (the exchange fails "missing user") | the trigger also deletes the pair's pending codes |
| `oauthClient` deletion (operator only; HTTP blocked) cascade | consent and tokens cascade | the trigger also deletes pending codes |
| Direct SQL `DELETE FROM "oauthConsent"` | tokens survive (B3) | the trigger deletes tokens and codes |

### Client

- `client/src/components/UserNav.vue` is the account surface. Its `<details>` menu holds sign-out and "Delete account…", and uses `ConfirmDialog.vue`, which wraps `MModal` from `@mctlhq/ui`.
- It fetches `/api/sign-in-options` once on mount. There is no account page and no `/account` route (`client/src/router`).
- Playwright has two configs:
  - `playwright.config.ts` runs the full server and needs a DB.
  - `playwright.client.config.ts` runs `vite preview` with mocked `/api/*` (`e2e/learning-progress.spec.ts` uses `page.route`).

### Tests that touch what changes

- `tests/oauth-migration.test.mjs`:
  - `EXPECTED_FKS` asserts `oauthAccessToken.sessionId` is `n` (SET NULL).
  - T5 asserts that "deleting a session keeps both token rows with sessionId NULL".
  - T3-T5 insert token rows **without** a consent row.
- `tests/academy-mcp-auth-bearer.test.mjs` (d) says a deleted session "is not" detectable.
- `tests/helpers/oauth-db.mjs` creates throwaway databases (skips locally, and throws under CI without a DB). `tests/helpers/mcp-oauth-flow.mjs` drives a real synthetic code flow.

### Deployed state checked

- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `labs-mctl-academy` Healthy and Synced, updated 2026-11-30T08:50:45Z, image `0.1.106`, host `academy.mctl.ai`, port 8080, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`:
  - `image.tag: "0.1.106"`; limits 500m CPU, 512Mi memory.
  - `env:` holds only `APP_ENV: production` and `MCTL_ACADEMY_STATS_ADMINS`. Neither `ACADEMY_MCP` nor `ACADEMY_MCP_AUTH` is set there.
  - Secrets come from `mctl-academy-secrets` and `labs-mctl-academy-db-creds`. Their contents were not readable here, so a flag value in Vault could not be observed. The issue states both flags are off.
- Production row counts in the OAuth tables could not be observed (no DB access). With the flags off nothing writes them, so they are expected to be empty. The migration is written to be correct for any content (see Platform impact).
- The PostgreSQL server version could not be observed. The migration uses only PL/pgSQL, `jsonb`, `?` and `@>`, which have been available since PostgreSQL 9.5.

## Proposed solution

### 1. Migration `migrations/1755300000000_oauth-revocation.mjs`

The rules live in the database because that is the only layer every path goes through: the provider, cascades, direct SQL and this route. Application code cannot cover a cascade or a direct `DELETE`.

**a. Safe JSON helper.**
`academy_try_jsonb(text) RETURNS jsonb` is `LANGUAGE plpgsql IMMUTABLE`. It
returns `$1::jsonb` and returns NULL on any exception, so a scan of
`verification` never raises and account deletion cannot fail on a bad row.

**b. Pair revocation function.**
`academy_oauth_revoke_pair(p_user text, p_client text) RETURNS void` is
`LANGUAGE plpgsql`, `SECURITY INVOKER`, `SET search_path = public, pg_temp`. In
this order it runs:

```sql
DELETE FROM "oauthRefreshToken" WHERE "userId" = p_user AND "clientId" = p_client;
DELETE FROM "oauthAccessToken"  WHERE "userId" = p_user AND "clientId" = p_client;
DELETE FROM "verification"
 WHERE "expiresAt" > now() - interval '1 day'   -- bounds the scan; expired codes are dead anyway
   AND strpos(value, '"type":"authorization_code"') > 0
   AND CASE WHEN academy_try_jsonb(value) IS NOT NULL THEN
             academy_try_jsonb(value) ->> 'userId' = p_user
             AND academy_try_jsonb(value) -> 'query' ->> 'client_id' = p_client
           ELSE
             strpos(value, '"userId":' || to_json(p_user)::text) > 0
             AND strpos(value, '"client_id":' || to_json(p_client)::text) > 0
           END;
```

- Refresh rows go first (their access rows cascade), then the remaining access
  rows. A session delete updates refresh rows and then cascades access rows; the
  opposite order here deadlocked revoke against sign-out in review.
- `jsonb` rejects `\u0000`. The provider stores the whole authorize query
  (`.passthrough()`), so a client can make its own code unparsable. Such a row is
  matched on the exact `JSON.stringify` text instead, so it cannot survive. The
  text match can over-match only an unparsable row that deliberately embeds
  another user's id, and deleting such a code fails closed. For parsable rows the
  match is on the exact members. Review verified this selection against codes
  issued by the real provider, including two unparsable ones.
- `REVOKE ALL ON FUNCTION ... FROM public` keeps `academy_readonly` from calling it.

**c. Consent triggers.**

- `academy_oauth_consent_deleted()` is an `AFTER DELETE ON "oauthConsent" FOR EACH ROW` trigger. When `OLD."userId"` is not NULL it calls `academy_oauth_revoke_pair(OLD."userId", OLD."clientId")`.
- `academy_oauth_consent_narrowed()` is an `AFTER UPDATE ON "oauthConsent" FOR EACH ROW` trigger. It calls the same function for the OLD pair when any of these holds:
  - `NEW."userId" IS DISTINCT FROM OLD."userId"`;
  - `NEW."clientId" IS DISTINCT FROM OLD."clientId"`;
  - `NOT (NEW.scopes @> OLD.scopes)`.

  Widening a consent keeps the tokens.
- Both run inside the transaction of the statement that fired them, so a failure rolls the consent change back as well.

**d. Insert guard against races.**
`academy_oauth_token_requires_consent()` is a `BEFORE INSERT ON "oauthAccessToken"`
trigger, and also on `"oauthRefreshToken"`, `FOR EACH ROW WHEN (NEW."userId" IS
NOT NULL)`. It runs:

```sql
PERFORM 1 FROM "user" WHERE id = NEW."userId" FOR KEY SHARE;
PERFORM 1 FROM "oauthConsent"
 WHERE "userId" = NEW."userId" AND "clientId" = NEW."clientId"
   AND scopes @> NEW.scopes
 FOR SHARE;
IF NOT FOUND THEN
  RAISE EXCEPTION 'oauth grant revoked' USING ERRCODE = 'P0001';
END IF;
```

- The user row is locked first. Account deletion locks the user and then the
  consent; without this line the guard locked them in the opposite order (the FK
  check) and `DELETE /api/account` failed with `40P01` in review.
- `scopes @> NEW.scopes` stops an in-flight refresh from restoring scopes that a
  narrowing removed. Under READ COMMITTED a waiter re-checks the new row version.

Serialization argument, under the default READ COMMITTED:

- The revocation's `DELETE` on the consent row takes a row lock. An inserter's `FOR SHARE` on the same row waits for it. When the revocation commits, the inserter re-checks, finds the row gone, and raises.
- If the inserter locks first, the revocation's `DELETE` waits until the insert commits. The trigger's token `DELETE`s then run with a fresh snapshot (each PL/pgSQL statement in a volatile function takes one) and see the new row.
- Either order leaves no token without a covering consent. The one window that
  remains needs a new consent from the same learner (requirements.md, "Accepted
  residual"): the guard sees that a consent exists, not that this particular
  grant was never revoked.
- This covers both in-flight cases in the issue:
  - **Code exchange.** If the code is deleted before `consumeVerificationValue`, the result is `invalid_grant`. If the code is consumed first, the token insert raises.
  - **Refresh.** If the old row is deleted first, the result is `invalid_grant` ("session not found"). If the rotation is already past the lookup, the new rows' insert raises.

In both cases the provider's token endpoint answers `500 {}` or `invalid_grant`, never a token. A client that retries then gets `invalid_grant`. The issue asks that a failure be an error, and this is one.

**e. B4: access tokens die with their session.**

```sql
ALTER TABLE "oauthAccessToken" DROP CONSTRAINT <the sessionId FK>;
ALTER TABLE "oauthAccessToken" ADD CONSTRAINT "oauthAccessToken_sessionId_fkey"
  FOREIGN KEY ("sessionId") REFERENCES "session"("id") ON DELETE CASCADE;
```

- The implementer reads the generated constraint name from `pg_constraint` in the migration and does not assume it.
- `oauthRefreshToken.sessionId` stays SET NULL: `offline_access` survives session end (owner decision 2026-11-29).
- What follows from this:
  - Sign-out and any session deletion delete the session-bound access rows in the same statement.
  - The provider's `session.delete.after` update then matches 0 rows, which is harmless. Its `before` read is unchanged.
  - Access tokens minted by a refresh while the session lived inherit that `sessionId`, so they are deleted too.
  - The refresh token survives. Its next use mints an access token with `sessionId` NULL, because `findActiveSessionId` returns undefined.
- A NULL `sessionId` on an access token now means only one thing: "issued after its session had ended". A deleted session can no longer produce one. This is how the two cases are told apart, and `bearer.mjs` needs no change.

**f. Existing rows.**

- One statement deletes access-token rows whose `sessionId` is already NULL **and** whose `refreshId` is NULL: `DELETE FROM "oauthAccessToken" WHERE "sessionId" IS NULL AND "refreshId" IS NULL`. Such a row can only be a code-issued token whose session was deleted before this migration.
- Rows with a `refreshId` are kept by that statement. Their client can refresh.
- A second step deletes access and refresh rows with a `userId` that no consent of
  the pair covers with all their scopes, which the new guard would not allow to be
  stored.
- No consent or `verification` row is touched. The expected production count is
  zero in every table.

**g. `down()`** drops every trigger and function the migration created, and restores the `sessionId` FK to SET NULL. It does not recreate deleted rows (none are expected).

### 2. Route `server/routes/account-connections.mjs`

```js
export function createConnectionsRouter({ pool, getSession, revokeRetries = 1 })
```

The factory exists so tests can inject a pool that fails on the Nth query.

- **`GET /`**: `requireSameOrigin`, then the session (401 if missing), then:
  ```sql
  SELECT p."clientId", c.name AS "clientName", p.scopes, p."consentedAt" FROM (
    SELECT k."clientId",
           coalesce(jsonb_agg(DISTINCT s.scope) FILTER (WHERE s.scope IS NOT NULL), '[]'::jsonb) AS scopes,
           min(k."createdAt") AS "consentedAt"
      FROM "oauthConsent" k
      LEFT JOIN LATERAL jsonb_array_elements_text(k.scopes) AS s(scope) ON true
     WHERE k."userId" = $1
     GROUP BY k."clientId") p
    JOIN "oauthClient" c ON c."clientId" = p."clientId"
   ORDER BY p."consentedAt" DESC, p."clientId"
  ```
  - The mapper builds each item explicitly with exactly the four fields, coercing `scopes` to a string array and `consentedAt` to ISO. It never spreads the row.
  - It sets `Cache-Control: no-store`.
  - A query error gives `500 {"error":"connections_unavailable"}`.
  - `oauthConsent` has no unique (user, client) index. Duplicate rows of a pair,
    which the provider never creates, give one item with the union of their
    scopes and the earliest `createdAt`, so access is never under-reported. A
    revoke removes them all.
- **`DELETE /:clientId`**: `requireSameOrigin`, then `rateLimit({ windowMs: 10 * 60 * 1000, max: 30, store: new Map() })`, then the session (401), then `clientId` validation (400). Then, on one client from `pool.connect()`:
  ```sql
  BEGIN;
  DELETE FROM "oauthConsent" WHERE "userId" = $1 AND "clientId" = $2;  -- trigger revokes tokens and codes
  SELECT academy_oauth_revoke_pair($1, $2);  -- sweeps orphaned tokens of a pair with no consent row
  COMMIT;
  ```
  - On any error it runs `ROLLBACK` and releases the client with the error, so it is destroyed and not reused. It retries once on `40P01` or `40001`, and otherwise answers `500 {"error":"revocation_failed"}`.
  - On success it answers `204`, whatever the row counts. Concurrent revokes of the same pair serialize on the consent row lock. The second deletes 0 rows and also answers `204`.
- No user id is read from the path, query or body. `userId` is always `session.user.id`.
- **Mounting in `server/app.mjs`**: `if (mcpAuthConfig) app.route("/api/account/connections", createConnectionsRouter({ pool: authPool, getSession: ... }))`, placed before `app.route("/api/account", accountRouter)` and the `/api/*` catch-all. With the flag off nothing is mounted, so every request to the path gets today's catch-all 404.
- **`/api/sign-in-options`**: `c.json(mcpAuthConfig ? { zitadel: zitadelSignIn(), connectedApps: true } : { zitadel: zitadelSignIn() })`. With the flag off the body is byte-identical to today's.

### 3. Block the provider's consent endpoints

Append `/oauth2/get-consent`, `/oauth2/get-consents`, `/oauth2/update-consent` and `/oauth2/delete-consent` to `MCP_AUTH_INVARIANTS.blockedAuthPaths`, with a comment.

- These endpoints have no caller. Task 6's consent page uses `/oauth2/consent`, which stays open.
- Without them, a learner has one list and one revoke surface, with Academy's guards.
- The database triggers still make any unblocked or future path safe.
- `tests/academy-mcp-auth-wiring.test.mjs`, or whichever test pins the list, is updated so it asserts the four paths answer the blocked response.

### 4. Client

- **`client/src/components/UserNav.vue`**: read `connectedApps` from the same `/api/sign-in-options` response it already fetches. When it is `true` and the user is signed in, show a "Connected apps…" button in `.account-menu` above `.account-danger`. No extra request is made otherwise.
- **New `client/src/components/ConnectedAppsDialog.vue`**, an `MModal`:
  - It fetches `GET /api/account/connections` when opened. Its states are loading (`role="status"`), error with Retry, empty ("No apps are connected."), and a list (`<ul aria-label="Connected apps">`).
  - Each item shows the client name as text, then the scopes. `academy:progress.read` is shown as "Read your recorded progress" and `offline_access` as "Stay connected after you sign out", each with the raw scope in `<code>`. The consent time is formatted with `Intl.DateTimeFormat` and also shown in a `<time datetime>`.
  - "Disconnect" opens `ConfirmDialog` with "Disconnect {name}? It will stop being able to read your progress. You can connect it again later." It then sends `fetch(..., { method: "DELETE" })` with `encodeURIComponent(clientId)` and checks `res.ok` explicitly, the same pattern as `handleDeleteAccount`.
  - It uses no `v-html`, no inline style, no images and no external URL, so the CSP and frame headers in `server/middleware/security-headers.mjs` are unchanged.
- A client service, `client/src/services/connectedApps.ts`, validates the response shape: an array of objects with string `clientId`, string-or-null `clientName`, a string array `scopes`, and an ISO `consentedAt`. A malformed body is treated as a load failure.

### 5. Tests

Tests are listed in tasks.md. The new server tests use `createThrowawayDb()` and the real synthetic flow helper `makeFlow`, and are added to the `test:server` list. The Playwright UI spec runs under `playwright.client.config.ts`, whose `testMatch` becomes an array, with mocked `/api/*`.

## Alternatives

- **Revoke in application code only: the route deletes consent and tokens, with no triggers.** Dropped:
  - It does not cover the provider's `delete-consent`, cascades or direct SQL. The issue requires "any path".
  - It cannot close the race with an in-flight refresh or code exchange, because the provider's rotation is not transactional (its own TODO). A token minted just after the revoke would survive and come back with a later consent.
- **Add a consent check to the refresh grant through a better-auth `hooks.before` on `/oauth2/token`.** Dropped:
  - The check and the provider's insert are separate steps, so the race stays open.
  - It parses the provider's form body before the provider does, which couples Academy to its internals.
  - It covers neither code exchange nor direct SQL.
- **B4 via a `revokedSession` marker column, or a verifier rule "NULL `sessionId` with `authorizationCodeId` set means revoked".** Dropped:
  - A refresh-issued token also carries `authorizationCodeId` (`createUserTokens` passes it through), so the rule would refuse legitimate `offline_access` tokens.
  - A marker column needs a trigger on `session` anyway.
  - `ON DELETE CASCADE` is one constraint change, needs no verifier change, and makes deletion immediate.
- **Mark tokens `revoked` instead of deleting them.** Dropped:
  - A revoked refresh row inside the provider's reuse interval is answered from the stored rotation replay, which is an extra path to reason about.
  - Keeping hashes after a disconnect adds retained data without a use.
  - The provider itself deletes in `invalidateRefreshFamily` and in `/oauth2/revoke` for access tokens.
- **A separate `/account` page with its own SPA route.** Dropped for now. It would change `server/spa.mjs` routing and the SPA 404 set for a path that must stay unchanged with the flag off. The account menu is the existing account surface.

## Platform impact

### Migration in production with the flags off

`1755300000000_oauth-revocation.mjs` runs at the first boot of the release, through `initDb()`, as every file in `migrations/` does.

- **What it creates.** It creates the functions and triggers of 1a-1d. It replaces one FK on `oauthAccessToken`.
- **Locks.**
  - Dropping and re-adding the foreign key takes `ACCESS EXCLUSIVE` on `session`
    and on `oauthAccessToken` (observed in `pg_locks`). While the migration holds
    or waits for it, session reads queue too, so every authenticated request of
    the old pod can stall.
  - The migration therefore starts with `SET LOCAL lock_timeout = '5s'`. A
    timeout fails the boot of the new pod, which the restart retries; the old pod
    keeps serving.
  - The validation scan runs over `oauthAccessToken`, expected empty.
  - `CREATE TRIGGER` takes `SHARE ROW EXCLUSIVE` on the empty OAuth tables.
- **Existing rows.**
  - Access tokens with both `sessionId` and `refreshId` NULL are deleted. Such a token outlived a deleted session, and 0 rows are expected.
  - Token rows that no consent covers with all their scopes are deleted too (1f),
    0 expected. Nothing else is changed.
- **Runtime cost with the flag off.**
  - The consent triggers fire only when `oauthConsent` changes, which never happens with the flag off.
  - Account deletion fires the consent trigger once per consent row, and there are 0 such rows with the flag off.
  - The `verification` scan inside the function runs only from the trigger or the route.

### Routes and UI with the flags off

- There is no new route: `/api/account/connections` keeps today's 404.
- `/api/sign-in-options` is byte-identical.
- No menu item is shown and no new request is made.
- The only new client code is the dialog component, which is never rendered.

### Account deletion

- It is still one `DELETE FROM "user"`.
- Cascades now also fire the consent trigger, which deletes the pair's tokens. They are already cascading. It also deletes pending codes, which the cascade did not do before.
- The JSON helper cannot raise. T9 proves this with a non-JSON `verification.value`
  with a future `expiresAt` present.

### Backward compatibility

- With the flag on, the provider's consent endpoints become blocked. They have no caller.
- Token issuance now requires a consent row. Every real flow creates one first, and the verifier already required it.
- Test fixtures that insert tokens without a consent must seed one. These are `tests/oauth-migration.test.mjs` T3-T5 and any bearer seeds.

### Resources

There is no new dependency, no new process, and memory is unchanged. Each revoke is one short transaction on `authPool`.

### Risks and mitigations

- **Deadlock.** The lock order is user, then consent, then refresh rows, then
  access rows. R22 holds a token issue and runs account deletion, revoke and
  sign-out against it. The route also retries a deadlock or serialization failure
  once.
- **Provider upgrade changes how codes are stored.** If a later version changes the `verification.value` format, the code sweep would match nothing. The guard is R12c (a pending code is unusable after revoke), which fails on such an upgrade. The insert guard also still blocks token creation without consent.
- **A mistaken trigger blocks issuance for a valid grant.** The synthetic full flow (code exchange, refresh, rotation) must pass with the triggers installed. User-isolation tests cover a second learner and a second client.

### Rollback

- **Image rollback to 0.1.106.** This is safe with the migration applied. 0.1.106 with the flag off never writes the OAuth tables, so the triggers and the CASCADE are inert. Its `initDb()` logs "No migrations to run!", the behaviour verified for #647.
- **Down migration.** It is optional. It drops the triggers and functions and restores SET NULL.
- **Deleted rows.** Rows deleted by step 1f or by revocations are not restored. They are revocations by intent.
