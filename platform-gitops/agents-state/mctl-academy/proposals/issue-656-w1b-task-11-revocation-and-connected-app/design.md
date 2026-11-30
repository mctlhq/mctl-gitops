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
| New `DELETE /api/account/connections/:clientId` | does not exist | transaction: delete consent; the trigger deletes the pair's grants, codes and tokens; orphan sweep |
| Provider `POST /oauth2/delete-consent` | deletes consent; refresh still honoured (B3) | blocked while the flag is on; the trigger would cover it anyway |
| Provider `POST /oauth2/update-consent` (narrowing) | narrows consent; tokens survive | blocked; the trigger covers any narrowing |
| Authorize or `/oauth2/consent` re-consent with fewer scopes | updates `scopes`; tokens survive | the update trigger deletes the old pair's tokens |
| `DELETE FROM "user"` (account deletion) cascade | consent and tokens cascade; pending codes remain (the exchange fails "missing user") | the grant rows cascade and their trigger deletes the codes |
| `oauthClient` deletion (operator only; HTTP blocked) cascade | consent and tokens cascade | the grant rows cascade and their trigger deletes the codes |
| Direct SQL `DELETE FROM "oauthConsent"` | tokens survive (B3) | the trigger deletes grants, codes and tokens |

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

The rules live in the database because that is the only layer every path goes
through: the provider, cascades, direct SQL and this route.

**The grant fence.** `authorizationCodeId` on every access and refresh row equals
`verification.identifier` of the code (base64url SHA-256 of the code) and survives
every rotation (observed across exchange, four rotations, a refresh after sign-out
and a narrowed-scope refresh; no row had NULL). A ledger row per code is therefore
a grant generation: revocation deletes it, and nothing can be inserted for it
again, whatever consent exists later.

**Lock order:** user, client, consent, ledger, refresh rows, access rows, code row.

`up`, inside the migration transaction. This SQL was prototyped against provider
1.7.29 on PostgreSQL 17 by a non-superuser owner, and applies, reverts and
re-applies on a migrated database:

```sql
SET LOCAL lock_timeout = '5s';

LOCK TABLE "oauthConsent", "oauthRefreshToken", "oauthAccessToken" IN SHARE ROW EXCLUSIVE MODE;
DO $do$ BEGIN
  IF EXISTS (SELECT 1 FROM "oauthConsent") OR EXISTS (SELECT 1 FROM "oauthRefreshToken")
     OR EXISTS (SELECT 1 FROM "oauthAccessToken") THEN
    RAISE EXCEPTION 'oauth-revocation: OAuth rows exist; refusing to migrate';
  END IF;
END $do$;

CREATE TABLE academy_oauth_grant (
  code_id     text PRIMARY KEY,
  "userId"    text NOT NULL REFERENCES "user" (id) ON DELETE CASCADE,
  "clientId"  text NOT NULL REFERENCES "oauthClient" ("clientId") ON DELETE CASCADE,
  "createdAt" timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX academy_oauth_grant_pair_idx ON academy_oauth_grant ("userId", "clientId");
CREATE INDEX academy_oauth_grant_client_idx ON academy_oauth_grant ("clientId");

-- Lock order: user, client, consent. Raises unless a consent covers p_scopes.
CREATE FUNCTION academy_oauth_lock_consent(p_user text, p_client text, p_scopes jsonb)
RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  PERFORM 1 FROM "user" WHERE id = p_user FOR KEY SHARE;
  PERFORM 1 FROM "oauthClient" WHERE "clientId" = p_client FOR KEY SHARE;
  PERFORM 1 FROM "oauthConsent"
   WHERE "userId" = p_user AND "clientId" = p_client AND scopes @> p_scopes
   FOR SHARE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'oauth grant revoked' USING ERRCODE = 'P0001';
  END IF;
END $f$;

CREATE FUNCTION academy_oauth_register_code()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
DECLARE v jsonb; u text; c text; s text;
BEGIN
  BEGIN
    v := NEW.value::jsonb;
    u := v ->> 'userId';
    c := v -> 'query' ->> 'client_id';
    s := v -> 'query' ->> 'scope';
  EXCEPTION WHEN data_exception OR program_limit_exceeded THEN
    -- replaces the parser error, whose CONTEXT quotes the value
    RAISE EXCEPTION 'oauth authorization code rejected: unreadable value' USING ERRCODE = 'P0001';
  END;
  IF u IS NULL OR c IS NULL OR s IS NULL THEN
    RAISE EXCEPTION 'oauth authorization code rejected: incomplete value' USING ERRCODE = 'P0001';
  END IF;
  PERFORM academy_oauth_lock_consent(u, c, to_jsonb(array_remove(string_to_array(s, ' '), '')));
  INSERT INTO academy_oauth_grant (code_id, "userId", "clientId") VALUES (NEW.identifier, u, c);
  RETURN NEW;
END $f$;

CREATE TRIGGER academy_oauth_register_code BEFORE INSERT ON "verification" FOR EACH ROW
WHEN (NEW.identifier ~ '^[A-Za-z0-9_-]{43}$'
      AND starts_with(NEW.value, '{"type":"authorization_code",'))
EXECUTE FUNCTION academy_oauth_register_code();

CREATE FUNCTION academy_oauth_token_requires_grant()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  PERFORM academy_oauth_lock_consent(NEW."userId", NEW."clientId", NEW.scopes);
  PERFORM 1 FROM academy_oauth_grant
   WHERE code_id = NEW."authorizationCodeId" AND "userId" = NEW."userId" AND "clientId" = NEW."clientId"
   FOR SHARE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'oauth grant revoked' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $f$;

CREATE TRIGGER academy_oauth_requires_grant BEFORE INSERT ON "oauthAccessToken" FOR EACH ROW
WHEN (NEW."userId" IS NOT NULL) EXECUTE FUNCTION academy_oauth_token_requires_grant();
CREATE TRIGGER academy_oauth_requires_grant BEFORE INSERT ON "oauthRefreshToken" FOR EACH ROW
WHEN (NEW."userId" IS NOT NULL) EXECUTE FUNCTION academy_oauth_token_requires_grant();

-- A code never outlives its ledger row, on every deletion path.
CREATE FUNCTION academy_oauth_grant_deleted()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  DELETE FROM "verification" WHERE identifier = OLD.code_id;
  RETURN NULL;
END $f$;
CREATE TRIGGER academy_oauth_grant_deleted AFTER DELETE ON academy_oauth_grant
FOR EACH ROW EXECUTE FUNCTION academy_oauth_grant_deleted();

CREATE FUNCTION academy_oauth_revoke_pair(p_user text, p_client text)
RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  DELETE FROM academy_oauth_grant WHERE "userId" = p_user AND "clientId" = p_client;
  DELETE FROM "oauthRefreshToken" WHERE "userId" = p_user AND "clientId" = p_client;
  DELETE FROM "oauthAccessToken"  WHERE "userId" = p_user AND "clientId" = p_client;
END $f$;

CREATE FUNCTION academy_oauth_consent_deleted()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  IF OLD."userId" IS NOT NULL THEN
    PERFORM academy_oauth_revoke_pair(OLD."userId", OLD."clientId");
  END IF;
  RETURN NULL;
END $f$;
CREATE TRIGGER academy_oauth_consent_deleted AFTER DELETE ON "oauthConsent"
FOR EACH ROW EXECUTE FUNCTION academy_oauth_consent_deleted();

CREATE FUNCTION academy_oauth_consent_narrowed()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  IF NEW."userId" IS DISTINCT FROM OLD."userId" OR NEW."clientId" IS DISTINCT FROM OLD."clientId"
     OR NOT (NEW.scopes @> OLD.scopes) THEN
    PERFORM academy_oauth_revoke_pair(OLD."userId", OLD."clientId");
  END IF;
  RETURN NULL;
END $f$;
CREATE TRIGGER academy_oauth_consent_narrowed AFTER UPDATE ON "oauthConsent"
FOR EACH ROW EXECUTE FUNCTION academy_oauth_consent_narrowed();

-- Parent deletions take the consent locks before any cascade touches a token.
CREATE FUNCTION academy_oauth_lock_consents_of_user()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  PERFORM 1 FROM "oauthConsent" WHERE "userId" = OLD.id ORDER BY id FOR UPDATE;
  RETURN OLD;
END $f$;
CREATE TRIGGER academy_oauth_lock_consents BEFORE DELETE ON "user"
FOR EACH ROW EXECUTE FUNCTION academy_oauth_lock_consents_of_user();

CREATE FUNCTION academy_oauth_lock_consents_of_client()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  PERFORM 1 FROM "oauthConsent" WHERE "clientId" = OLD."clientId" ORDER BY id FOR UPDATE;
  RETURN OLD;
END $f$;
CREATE TRIGGER academy_oauth_lock_consents BEFORE DELETE ON "oauthClient"
FOR EACH ROW EXECUTE FUNCTION academy_oauth_lock_consents_of_client();

ALTER TABLE "oauthAccessToken" DROP CONSTRAINT "oauthAccessToken_sessionId_fkey";
ALTER TABLE "oauthAccessToken" ADD CONSTRAINT "oauthAccessToken_sessionId_fkey"
  FOREIGN KEY ("sessionId") REFERENCES "session" ("id") ON DELETE CASCADE;

REVOKE ALL ON academy_oauth_grant FROM public, academy_readonly;
REVOKE ALL ON FUNCTION
  academy_oauth_lock_consent(text, text, jsonb), academy_oauth_register_code(),
  academy_oauth_token_requires_grant(), academy_oauth_grant_deleted(),
  academy_oauth_revoke_pair(text, text), academy_oauth_consent_deleted(),
  academy_oauth_consent_narrowed(), academy_oauth_lock_consents_of_user(),
  academy_oauth_lock_consents_of_client()
FROM public;
```

`down()` (the schema dump is identical to the pre-migration one):

```sql
SET LOCAL lock_timeout = '5s';
DROP TRIGGER academy_oauth_register_code ON "verification";
DROP TRIGGER academy_oauth_requires_grant ON "oauthAccessToken";
DROP TRIGGER academy_oauth_requires_grant ON "oauthRefreshToken";
DROP TRIGGER academy_oauth_consent_deleted ON "oauthConsent";
DROP TRIGGER academy_oauth_consent_narrowed ON "oauthConsent";
DROP TRIGGER academy_oauth_lock_consents ON "user";
DROP TRIGGER academy_oauth_lock_consents ON "oauthClient";
DROP TABLE academy_oauth_grant;
DROP FUNCTION academy_oauth_lock_consent(text, text, jsonb), academy_oauth_register_code(),
  academy_oauth_token_requires_grant(), academy_oauth_grant_deleted(),
  academy_oauth_revoke_pair(text, text), academy_oauth_consent_deleted(), academy_oauth_consent_narrowed(),
  academy_oauth_lock_consents_of_user(), academy_oauth_lock_consents_of_client();
ALTER TABLE "oauthAccessToken" DROP CONSTRAINT "oauthAccessToken_sessionId_fkey";
ALTER TABLE "oauthAccessToken" ADD CONSTRAINT "oauthAccessToken_sessionId_fkey"
  FOREIGN KEY ("sessionId") REFERENCES "session" ("id") ON DELETE SET NULL;
```

Notes:

- **Which rows are codes** is decided in the trigger's `WHEN`: a 43-character
  base64url identifier **and** a value starting with `{"type":"authorization_code",`.
  The identifier test is essential: a client controls the start of sign-in state
  JSON through `additionalData`, and state identifiers are also 43 characters,
  excluded only by their `:`. A row the trigger misses gets no ledger row, so it
  can never yield a token (a hand-reordered code was accepted by the provider and
  got no token).
- **No parsing in revocation.** Codes are deleted by identifier through the ledger's
  `AFTER DELETE` trigger, on every deletion path. No substring matching exists, so
  one learner's revocation cannot touch another learner's code.
- **Unreadable code values** (for example `%00` in `state` or an extra parameter)
  are rejected at issuance: the authorize request answers `500 {}` and stores no
  code. Through the consent submission it also answers 500 but the consent row
  stays; it opens no grant and the learner can disconnect it.
- **Parent deletions lock consents first** (`BEFORE DELETE` on `"user"` and
  `"oauthClient"`). Without it, narrowing or consent deletion against account
  deletion ended in `40P01`.
- The route needs no extra locks of its own.
- **`ON DELETE CASCADE` on `oauthAccessToken.sessionId`** (B4). Sign-out and any
  session deletion delete the session-bound access rows. `oauthRefreshToken.sessionId`
  stays SET NULL: `offline_access` survives session end (owner decision 2026-11-29).
  A NULL `sessionId` on an access row then means only "issued after its session had
  ended".
- **Fail-closed on existing rows.** The migration locks the three OAuth tables and
  raises if any consent, refresh or access row exists. Rows written before it carry
  no grant row, and an older NULL `sessionId` cannot be told apart from a
  legitimate one, so nothing is cleaned up or backfilled: production is expected to
  be empty, and anything else needs a person. An abort leaves the migration
  unrecorded and the FK unchanged.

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

- **Consent existence and scope as the only fence (Amendment 1).** Dropped: it
  does not identify the grant, so old in-flight work succeeds after a revoke and a
  new consent.
- **Matching unreadable code values by substring.** Dropped: it can delete another
  learner's code.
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

`1755300000000_oauth-revocation.mjs` runs at the first boot of the release, through
`initDb()`.

- **Release preflight (mandatory, before a separately authorized release).** Read
  only, counts only: `oauthConsent`, `oauthRefreshToken` and `oauthAccessToken`
  must each hold zero rows on the target database. Anything else stops the release.
- **What it creates.** One table, the functions and triggers above, and one changed
  FK. **One trigger is on `verification`, which every sign-in writes, with the flags
  off too.** Its `WHEN` clause keeps non-code rows out of plpgsql; tested with plain
  sign-in and with forged `additionalData`.
- **Locks.** Replacing the foreign key takes `ACCESS EXCLUSIVE` on `session` and
  `oauthAccessToken`, so session reads queue while it holds or waits. `SET LOCAL
  lock_timeout = '5s'` bounds each **lock wait**, not the migration's total
  duration. With a held read on `session` the migration failed after about 5.3 s and
  a new read waited about 5 s behind it. A failed boot is retried by restart while
  the old pod keeps serving.
- **Account and client deletion** gain the consent-locking trigger and the ledger
  cascade. With the flags off both find no rows.
- **Ledger growth.** One row per issued code, none with the flags off. Before real
  use a cleanup is needed; the rule that passed removes a row older than one day with
  no live refresh row, access row or code naming it. It is not part of this task.
- **Provider coupling.** The fence relies on the plain verification identifier and on
  `type` being the first member of the stored code. A format change stops all
  issuance (fails closed), which the full-flow tests catch.
- **Not guarded:** direct SQL `UPDATE` of token or ledger rows.
- `skipConsent` clients can no longer obtain a code.

### Routes and UI with the flags off

- There is no new route: `/api/account/connections` keeps today's 404.
- `/api/sign-in-options` is byte-identical.
- No menu item is shown and no new request is made.
- The only new client code is the dialog component, which is never rendered.

### Account deletion

- It is still one `DELETE FROM "user"`.
- Consents are locked first, then the cascades run. The consent trigger and the
  grant cascade delete the learner's tokens and pending codes, the latter by
  identifier. No `verification` value is parsed, so an unrelated non-JSON row
  cannot make deletion fail (T9).

### Backward compatibility

- With the flag on, the provider's consent endpoints become blocked. They have no caller.
- Code and token issuance now require a covering consent and a grant row. Every real flow creates the consent first.
- Synthetic fixtures need a consent, a grant row and `authorizationCodeId`; `skipConsent` clients stop working (tasks.md task 1).

### Resources

There is no new dependency, no new process, and memory is unchanged. Each revoke is one short transaction on `authPool`.

### Risks and mitigations

- **Deadlock.** The lock order above held in 2320 forced interleavings of ordered
  operation pairs in SQL, with no deadlock and no broken invariant (every token has
  a grant row, every grant row a consent, every code a grant row), and in 200
  account deletions raced through the app. R22 pins the cases that fail when a part
  is removed. The route also retries a deadlock or serialization failure once.
- **A mistaken trigger blocks issuance for a valid grant.** The synthetic full flow (code exchange, refresh, rotation) must pass with the triggers installed. User-isolation tests cover a second learner and a second client.

### Rollback

- **Re-applying after `down`** aborts if token rows exist by then.
- **Image rollback to 0.1.106.** This is safe with the migration applied. 0.1.106 with the flag off never writes the OAuth tables, so the OAuth triggers and the CASCADE are inert; the `verification` trigger still runs and ignores non-code rows. Its `initDb()` logs "No migrations to run!", the behaviour verified for #647.
- **Down migration.** It is optional. It drops the triggers, functions and the
  grant table and restores SET NULL.
- **Deleted rows.** Rows deleted by revocations are not restored. They are revocations by intent.
