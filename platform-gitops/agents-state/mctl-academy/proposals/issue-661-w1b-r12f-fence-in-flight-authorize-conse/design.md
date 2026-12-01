# Design: issue-661-w1b-r12f-fence-in-flight-authorize-conse

## Current state

Pinned source: `mctlhq/mctl-academy` at
`f528d1fcdf9b271495206da4bd3efafb863b4c91` (release 0.1.107). Provider:
`@better-auth/oauth-provider` 1.7.29 (integrity pinned at bun.lock:47). Provider
line numbers below are of `dist/authorize-BNRNu0Vn.mjs`.

### Writers of consent and of codes

- `consentEndpoint` (:205-299) reads the consent (`findConsent`, :254), then in a
  separate statement either updates it by id (:267) or creates it (:279), then
  calls `authorize` (:299). Neither write goes through better-auth database hooks:
  both are direct `ctx.context.adapter` calls. `/oauth2/update-consent` and
  `/oauth2/delete-consent` are blocked (server/academy/mcp-auth.mjs:59-82).
- Every code is written by `redirectWithAuthorizationCode` (:8929), through
  `internalAdapter.createVerificationValue` (:8947; better-auth
  `dist/db/internal-adapter.mjs:781`). If that returns a falsy value the provider
  redirects to the registered `redirect_uri` with `error=server_error` (:8947).
- Its callers are the `skipConsent` branch (:8890) and the consented branch after
  `findConsent` (:8899) in `authorizeEndpoint` (:8707).
- `authorizeEndpoint` is entered from `/oauth2/authorize`, `/oauth2/consent`,
  `/oauth2/continue`, and the plugin's `after` hook for any endpoint that sets a
  session cookie with a pending OAuth query (`runOAuth2Authorize`, :7561,
  :7666), which in Academy means the social callbacks.
- At exchange the stored value is parsed with `verificationValueSchema` (:555,
  :2263); an extra member is tolerated (verified by exchanging stamped codes).

### The #656 fence and its gap

Migration `1755300000000_oauth-revocation` requires, for a code insert, some
consent covering the scopes (`academy_oauth_lock_consent`, :55-66;
`academy_oauth_register_code`, :68-92). Revocation deletes the ledger, refresh
and access rows (`academy_oauth_revoke_pair`, :122-128), from the consent delete
and narrowing triggers (:130-151) and from the route
(server/routes/account-connections.mjs:34-56). Lock order (:23-24): user, client,
consent, ledger, refresh, access, code. Nothing records which state a request
read, and nothing fences a consent write at all.

### Reproduced on unchanged code (PostgreSQL 16.16 and 17.12, identical)

| Request, hold point | Action while held | Result at f528d1f |
|---|---|---|
| consent POST, before `findConsent` | revoke (with or without a fresh consent) | consent recreated or kept wide, **code issued**; next authorize returns a code, no consent page |
| consent POST, before consent update | revoke | 0 rows updated, consent page; no resurrection |
| consent POST, before consent update | revoke, fresh narrow consent | consent page; fresh consent unchanged |
| consent POST, before consent update | revoke, fresh full consent | **code issued** under the later consent |
| first-time POST, before consent insert | other tab consents, learner revokes | consent recreated, **code issued** |
| first-time POST, before consent insert | revoke while no consent exists | consent created, code issued |
| consent POST or authorize, before code insert | revoke | empty 500, nothing stored |
| broad consent POST, before update | learner narrows | **consent widened again, code issued** |
| authorize, before code insert | narrow then widen | **code issued** |
| first-time broad POST, before insert | narrow first-time consent wins | two consent rows for the pair |

So the `create` branch resurrects consent and issues a code without any later
consent, the `update` branch cannot recreate a deleted row, and a later
authorize does skip the consent page after a resurrection.

## How the R2 findings are closed

| Finding (comment 7292029560) | Verdict | Mechanism | Tests |
|---|---|---|---|
| P1 R1 stale consent resurrection | Closed for every application path. D2 (bare SQL delete) and D1 (a request that starts after the revocation) are owner decisions | Consent writes are fenced in the database; route takes a pair lock and records the change even with no row | F1, F3, F4, F9, matrix; mutations M01, M05, M06r, M07 |
| P1 R2 narrow to widen, stale reactivation | Closed | Every grant change, narrowing and widening included, makes older requests stale; issued tokens stay governed by the #656 ledger | F1, F2, F15, matrix; M02, M03, M14 |
| P2 SQL concurrency | No deadlock between application paths in the matrix on PG16 and PG17. Older cases remain: bare SQL, sign-out trigger order, and a PostgreSQL row-lock race seen under stress, to which this change newly exposes revocation (below) | Lock order and argument below | matrix, L8-L11, stress, migration tests; M07, M18, M21, M24-M28 |
| P2 OAuth failure semantics | Closed for stale requests and capture failure; listed 500 cases remain | Refusals use the provider's own branches | F1, F2, F11, F12 |
| P2 traceability | Done | requirements.md, "Relation to #634 G1b-B5 and #656 / gitops#3120" | - |

## Proposed solution

**A per-pair change record in the database, and a per-request stamp (random nonce
plus MVCC snapshot) carried in the same statement as every consent write and code
insert.** Postgres decides staleness exactly. No timestamps.

A write is current when the pair's record is empty, was written by another
database cluster, or is visible in this request's snapshot; a code insert also
accepts a record this request wrote itself:

```
seen:          changed_xid IS NULL
               OR changed_cluster <> this cluster's system identifier
               OR pg_visible_in_snapshot(changed_xid, snap)
consent write: seen
code insert:   seen OR changed_by = nonce
```

The nonce exemption lets a consent submission that creates or narrows the
learner's own consent receive its code. A request writes the consent at most once
(:267-285), so the consent write needs no exemption. Every other grant change
makes older requests stale.

### 1. Stamp capture and carriage

New pure module `server/academy/oauth-fence.mjs` (no I/O, no better-auth import):

- `needsFence(relPath)`: `/oauth2/authorize`, `/oauth2/consent`,
  `/oauth2/continue`, prefixes `/callback/` and `/sign-in/`. `relPath` is the URL
  pathname without the `/api/auth` prefix and without trailing slashes, the same
  normalization the blocked-path check uses. Percent-encoding is not decoded, so an
  encoded spelling such as `/oauth2/%63onsent` gets no stamp. If better-auth served
  one, it would fail closed: the database refuses an unstamped consent insert or
  widening and the hook stores no unstamped code (a pure removal is written and
  recorded). Whether the router serves such a spelling was not tested.
- `isAuthorizationCodeRow(row)`: the identifier regex and value prefix of the
  trigger's `WHEN` clause.
- `stampCodeValue(value, stamp)`: validates the stamp
  (`^[0-9a-f-]{36}/\d+:\d+:(\d+(,\d+)*)?$`) and the trailing `}`, then splices
  `,"academy_fence":"<stamp>"` before it. No JSON round trip.
- `oauthFencePlugin(currentStamp)`: a plugin that only declares
  `schema.oauthConsent.fields.academyFence = { type: "string", required: false,
  input: false, returned: false, defaultValue, onUpdate }`, both returning
  `currentStamp() ?? null`. better-auth merges plugin schema fields per model
  (`@better-auth/core` `dist/db/get-tables.mjs:19`) and applies them in the
  adapter factory (`dist/db/adapter/factory.mjs:125`, `utils.mjs:2-8`), so the
  provider's own `create` and `update` carry the stamp. Verified end to end.

`server/auth.mjs`:

- `oauthFenceScope` (AsyncLocalStorage), separate from `githubSignInScope`
  (:165).
- `handleAuthRequest` (:367-388): after both path rewrites, when
  `mcpAuth.config` is set and the path needs it, run
  `SELECT pg_current_snapshot()::text` on `authPool`, build
  `<randomUUID>/<snapshot>`, and run the handler in the scope. On failure log
  only the SQLSTATE; answer 503 for `/oauth2/consent`, otherwise continue with
  no stamp.
- The capture runs before better-auth, so before better-auth's own rate limiter:
  Academy's own limiter covers only the token and revoke endpoints
  (server/app.mjs, `tokenLimiter`). `authPool` sets no connection or statement
  timeout (server/auth.mjs:44-47), so under pool exhaustion the capture waits like
  every better-auth query on that pool. Neither is changed here; see residual
  risks.
- Only when `mcpAuth.config` is set: `databaseHooks.verification.create.before`
  (non-code rows unchanged; a code row with no stamp returns `false`, which
  `createWithHooks` turns into `null`, `dist/db/with-hooks.mjs:18`; otherwise
  stamps the value), and `oauthFencePlugin` after the `mcpAuthPlugins` entry
  (:351).

### 2. Database: migration `1755400000000_oauth-request-fence`

- Table `academy_oauth_pair_fence ("userId", "clientId", changed_xid xid8,
  changed_by text, changed_cluster bigint)`, backfilled with an empty record for
  every consented pair. No foreign keys. `changed_cluster` is
  `pg_control_system().system_identifier` of the cluster that assigned
  `changed_xid`; both are NULL or neither is (CHECK). `pg_control_system()` was
  executable by a plain role on both test versions.
- Column `"oauthConsent"."academyFence"`, a transient carrier: the BEFORE trigger
  reads it and always stores NULL, so a statement that does not set it cannot
  inherit an old stamp.
- `academy_oauth_consent_fence` (BEFORE INSERT OR UPDATE): an update that changes
  `userId` or `clientId` is rejected, stamped or not; an unstamped write may only
  remove access (arrays only, else raise); a stamped insert first takes the pair
  lock; a stamped write locks the record, returns NULL (row skipped) when stale,
  and records a change when the grant differs. **Constraint:** a stamped write
  touches one row per pair in a transaction. Once a row has changed, the record
  names this transaction, which the stamp's snapshot cannot see and no own-change
  exemption covers, so a second duplicate row of a stamped multi-row `UPDATE` is
  skipped without an error and keeps its old scopes, after being locked while the
  record is held, against the lock order (read from the SQL; the matrix runs
  stamped multi-row updates only where the pair has one row). The provider writes
  one row by id (:267-278, :6756-6766).
- `academy_oauth_consent_changed` (AFTER UPDATE): records a change made without a
  stamp, after every row of the statement is locked. It skips only a record that
  this transaction wrote **in this cluster**: a record carried over from another
  cluster may name the same transaction id, and skipping it let a stale code pass
  (F23, M45). Recording it in the BEFORE
  trigger would hold the record while another row of the pair is still to be
  locked, which deadlocks with a single-row update of that row (M28).
- `academy_oauth_consent_deleted` records a change, then revokes as before.
- `academy_oauth_register_code`: pair lock **shared** (user and client `KEY SHARE`
  first), consent rows `FOR SHARE`, then the record `FOR SHARE`; stale returns
  NULL (no code, no ledger row); then the #656 coverage check and ledger insert.
  A covered pair without a record raises.
- `academy_oauth_lock_consent` (#656, used by code and token inserts) is replaced:
  it takes the pair lock shared before it locks consent rows.
- `academy_oauth_lock_pair(user, client, shared default false)`: user and client
  `KEY SHARE`, then `pg_advisory_xact_lock[_shared](1755400000, hashtext(pair))`.
- `academy_oauth_fence_bump`: records a change; creates the record only while both
  user and client exist.
- `academy_oauth_change_seen`: the `seen` predicate above.
- Records are deleted with the user (user ids are not reused). Records of a deleted
  client are kept, so a client recreated under the same id inherits the history of
  **every pair that had a record**. A pair that never had one has no history to
  inherit: if a client is deleted and recreated under the same id during a
  first-time request of that pair, the request writes its consent and code under
  the new client. Client creation is not reachable by any session
  (server/academy/mcp-auth.mjs:24, :59-82, :179), so this needs an operator.
  Residual, not closed.

Prototyped SQL, `up`:

```sql
SET LOCAL lock_timeout = '5s';

-- Same order as the application takes them: parents first, then consent.
LOCK TABLE "user", "oauthClient" IN SHARE ROW EXCLUSIVE MODE;
LOCK TABLE "oauthConsent" IN ACCESS EXCLUSIVE MODE;

-- Transient carrier: the BEFORE trigger reads it and always stores NULL.
ALTER TABLE "oauthConsent" ADD COLUMN "academyFence" text;

CREATE TABLE academy_oauth_pair_fence (
  "userId"    text NOT NULL,
  "clientId"  text NOT NULL,
  changed_xid xid8,          -- null: unchanged since this migration
  changed_by  text,          -- request nonce of that change; null: not a fenced request
  changed_cluster bigint,    -- system identifier of the cluster that assigned changed_xid
  PRIMARY KEY ("userId", "clientId"),
  CHECK ((changed_xid IS NULL) = (changed_cluster IS NULL))
);

INSERT INTO academy_oauth_pair_fence ("userId", "clientId")
SELECT DISTINCT "userId", "clientId" FROM "oauthConsent" WHERE "userId" IS NOT NULL;

-- Parents first, then the pair's advisory lock: shared by code and token
-- inserts, exclusive for whoever creates or removes consent rows of the pair.
CREATE FUNCTION academy_oauth_lock_pair(p_user text, p_client text, p_shared boolean DEFAULT false)
RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  PERFORM 1 FROM "user" WHERE id = p_user FOR KEY SHARE;
  PERFORM 1 FROM "oauthClient" WHERE "clientId" = p_client FOR KEY SHARE;
  IF p_shared THEN
    PERFORM pg_advisory_xact_lock_shared(1755400000, hashtext(p_user || chr(1) || p_client));
  ELSE
    PERFORM pg_advisory_xact_lock(1755400000, hashtext(p_user || chr(1) || p_client));
  END IF;
END $f$;

-- Was the recorded change seen by this snapshot? A transaction id assigned by
-- another cluster (a logical restore) says nothing here: that record is history.
CREATE FUNCTION academy_oauth_change_seen(p_xid xid8, p_cluster bigint, p_snap pg_snapshot)
RETURNS boolean LANGUAGE sql STABLE SET search_path = public, pg_temp AS $f$
  SELECT p_xid IS NULL
      OR p_cluster IS DISTINCT FROM (SELECT system_identifier FROM pg_control_system())
      OR pg_visible_in_snapshot(p_xid, p_snap)
$f$;

-- Replaces the #656 body: the shared pair lock comes before the consent rows.
CREATE OR REPLACE FUNCTION academy_oauth_lock_consent(p_user text, p_client text, p_scopes jsonb)
RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  PERFORM academy_oauth_lock_pair(p_user, p_client, true);
  PERFORM 1 FROM "oauthConsent"
   WHERE "userId" = p_user AND "clientId" = p_client AND scopes @> p_scopes
   FOR SHARE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'oauth grant revoked' USING ERRCODE = 'P0001';
  END IF;
END $f$;

CREATE FUNCTION academy_oauth_fence_bump(p_user text, p_client text, p_by text DEFAULT NULL)
RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
DECLARE cluster bigint := (SELECT system_identifier FROM pg_control_system());
BEGIN
  UPDATE academy_oauth_pair_fence
     SET changed_xid = pg_current_xact_id(), changed_by = p_by, changed_cluster = cluster
   WHERE "userId" = p_user AND "clientId" = p_client;
  IF NOT FOUND THEN
    INSERT INTO academy_oauth_pair_fence ("userId", "clientId", changed_xid, changed_by, changed_cluster)
    SELECT p_user, p_client, pg_current_xact_id(), p_by, cluster
     WHERE EXISTS (SELECT 1 FROM "user" WHERE id = p_user)
       AND EXISTS (SELECT 1 FROM "oauthClient" WHERE "clientId" = p_client)
    ON CONFLICT ("userId", "clientId")
    DO UPDATE SET changed_xid = excluded.changed_xid, changed_by = excluded.changed_by,
                  changed_cluster = excluded.changed_cluster;
  END IF;
END $f$;

CREATE FUNCTION academy_oauth_consent_fence()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
DECLARE
  stamp text := NEW."academyFence";
  nonce text; snap pg_snapshot; f academy_oauth_pair_fence%ROWTYPE;
  changed boolean := true;
BEGIN
  NEW."academyFence" := NULL;
  IF TG_OP = 'UPDATE' THEN
    -- Nothing moves a consent to another pair; one row, one pair, one record.
    IF NEW."userId" IS DISTINCT FROM OLD."userId" OR NEW."clientId" IS DISTINCT FROM OLD."clientId" THEN
      RAISE EXCEPTION 'oauth consent rejected: the pair cannot change' USING ERRCODE = 'P0001';
    END IF;
    changed := NEW."referenceId" IS DISTINCT FROM OLD."referenceId"
      OR NEW.scopes IS DISTINCT FROM OLD.scopes
      OR NEW.resources IS DISTINCT FROM OLD.resources
      OR NEW."requestedUserInfoClaims" IS DISTINCT FROM OLD."requestedUserInfoClaims";
  END IF;
  IF NEW."userId" IS NULL THEN
    RETURN NEW;
  END IF;

  IF stamp IS NULL THEN
    -- Outside a fenced request only a removal of access may happen.
    IF TG_OP = 'INSERT' OR NOT (
        NEW."referenceId" IS NOT DISTINCT FROM OLD."referenceId"
        -- jsonb lets an array "contain" a bare scalar: require arrays.
        AND jsonb_typeof(NEW.scopes) = 'array'
        AND coalesce(jsonb_typeof(NEW.resources), 'array') = 'array'
        AND coalesce(jsonb_typeof(NEW."requestedUserInfoClaims"), 'array') = 'array'
        AND OLD.scopes @> NEW.scopes
        AND coalesce(OLD.resources, '[]') @> coalesce(NEW.resources, '[]')
        AND coalesce(OLD."requestedUserInfoClaims", '[]') @> coalesce(NEW."requestedUserInfoClaims", '[]')) THEN
      RAISE EXCEPTION 'oauth consent rejected: no request fence' USING ERRCODE = 'P0001';
    END IF;
    -- Recorded by academy_oauth_consent_changed, after every row of the
    -- statement is locked: the record is never held while a consent row is
    -- still to be locked.
    RETURN NEW;
  END IF;

  BEGIN
    nonce := nullif(split_part(stamp, '/', 1), '');
    snap := split_part(stamp, '/', 2)::pg_snapshot;
  EXCEPTION WHEN data_exception THEN
    RAISE EXCEPTION 'oauth consent rejected: unreadable request fence' USING ERRCODE = 'P0001';
  END;
  IF nonce IS NULL OR snap IS NULL THEN
    RAISE EXCEPTION 'oauth consent rejected: unreadable request fence' USING ERRCODE = 'P0001';
  END IF;

  IF TG_OP = 'INSERT' THEN
    -- No consent row is locked yet: serialize with a revocation of the pair.
    PERFORM academy_oauth_lock_pair(NEW."userId", NEW."clientId");
  END IF;
  INSERT INTO academy_oauth_pair_fence ("userId", "clientId")
  VALUES (NEW."userId", NEW."clientId") ON CONFLICT DO NOTHING;
  SELECT * INTO f FROM academy_oauth_pair_fence
   WHERE "userId" = NEW."userId" AND "clientId" = NEW."clientId" FOR NO KEY UPDATE;
  -- No own-change exemption here: a request writes the consent at most once.
  IF NOT FOUND OR NOT academy_oauth_change_seen(f.changed_xid, f.changed_cluster, snap) THEN
    RETURN NULL; -- stale request: the write does not happen
  END IF;
  IF changed THEN
    PERFORM academy_oauth_fence_bump(NEW."userId", NEW."clientId", nonce);
  END IF;
  RETURN NEW;
END $f$;
CREATE TRIGGER academy_oauth_consent_fence BEFORE INSERT OR UPDATE ON "oauthConsent"
FOR EACH ROW EXECUTE FUNCTION academy_oauth_consent_fence();

-- Records a change made by a writer without a stamp (a stamped write has
-- recorded its own already). Its name sorts before academy_oauth_consent_narrowed,
-- so the record is locked before the ledger.
CREATE FUNCTION academy_oauth_consent_changed()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM academy_oauth_pair_fence
                  WHERE "userId" = NEW."userId" AND "clientId" = NEW."clientId"
                    AND changed_xid = pg_current_xact_id()
                    -- another cluster's id may repeat this one: not our record
                    AND changed_cluster = (SELECT system_identifier FROM pg_control_system())) THEN
    PERFORM academy_oauth_fence_bump(NEW."userId", NEW."clientId");
  END IF;
  RETURN NULL;
END $f$;
CREATE TRIGGER academy_oauth_consent_changed AFTER UPDATE ON "oauthConsent"
FOR EACH ROW WHEN (NEW."userId" IS NOT NULL AND (
  NEW."referenceId" IS DISTINCT FROM OLD."referenceId"
  OR NEW.scopes IS DISTINCT FROM OLD.scopes
  OR NEW.resources IS DISTINCT FROM OLD.resources
  OR NEW."requestedUserInfoClaims" IS DISTINCT FROM OLD."requestedUserInfoClaims"))
EXECUTE FUNCTION academy_oauth_consent_changed();

CREATE OR REPLACE FUNCTION academy_oauth_consent_deleted()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  IF OLD."userId" IS NOT NULL THEN
    PERFORM academy_oauth_fence_bump(OLD."userId", OLD."clientId");
    PERFORM academy_oauth_revoke_pair(OLD."userId", OLD."clientId");
  END IF;
  RETURN NULL;
END $f$;

CREATE OR REPLACE FUNCTION academy_oauth_register_code()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
DECLARE v jsonb; u text; c text; s text; nonce text; snap pg_snapshot; f academy_oauth_pair_fence%ROWTYPE;
  fenced boolean;
BEGIN
  BEGIN
    v := NEW.value::jsonb;
    u := v ->> 'userId';
    c := v -> 'query' ->> 'client_id';
    s := v -> 'query' ->> 'scope';
    nonce := nullif(split_part(v ->> 'academy_fence', '/', 1), '');
    snap := split_part(v ->> 'academy_fence', '/', 2)::pg_snapshot;
  EXCEPTION WHEN data_exception OR program_limit_exceeded THEN
    -- replaces the parser error, whose CONTEXT quotes the value
    RAISE EXCEPTION 'oauth authorization code rejected: unreadable value' USING ERRCODE = 'P0001';
  END;
  IF u IS NULL OR c IS NULL OR s IS NULL OR nonce IS NULL OR snap IS NULL THEN
    RAISE EXCEPTION 'oauth authorization code rejected: incomplete value' USING ERRCODE = 'P0001';
  END IF;
  PERFORM academy_oauth_lock_pair(u, c, true);
  PERFORM 1 FROM "oauthConsent" WHERE "userId" = u AND "clientId" = c FOR SHARE;
  SELECT * INTO f FROM academy_oauth_pair_fence
   WHERE "userId" = u AND "clientId" = c FOR SHARE;
  fenced := FOUND;
  IF fenced AND NOT (coalesce(f.changed_by = nonce, false)
                     OR academy_oauth_change_seen(f.changed_xid, f.changed_cluster, snap)) THEN
    -- Stale: no row is stored; the provider answers its own server_error redirect.
    RETURN NULL;
  END IF;
  PERFORM academy_oauth_lock_consent(u, c, to_jsonb(array_remove(string_to_array(s, ' '), '')));
  IF NOT fenced THEN
    -- Every consented pair has a fence row; without one nothing can be proven.
    RAISE EXCEPTION 'oauth grant revoked' USING ERRCODE = 'P0001';
  END IF;
  INSERT INTO academy_oauth_grant (code_id, "userId", "clientId") VALUES (NEW.identifier, u, c);
  RETURN NEW;
END $f$;

-- Account deletion removes the learner's fence rows. Rows of a deleted client
-- stay: a client re-created under the same id inherits the history of every
-- pair that had a record.
CREATE FUNCTION academy_oauth_fence_user_deleted()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  DELETE FROM academy_oauth_pair_fence WHERE "userId" = OLD.id;
  RETURN NULL;
END $f$;
CREATE TRIGGER academy_oauth_fence_user_deleted AFTER DELETE ON "user"
FOR EACH ROW EXECUTE FUNCTION academy_oauth_fence_user_deleted();

REVOKE ALL ON academy_oauth_pair_fence FROM public, academy_readonly;
REVOKE ALL ON FUNCTION
  academy_oauth_lock_pair(text, text, boolean), academy_oauth_fence_bump(text, text, text),
  academy_oauth_change_seen(xid8, bigint, pg_snapshot), academy_oauth_consent_changed(),
  academy_oauth_consent_fence(), academy_oauth_fence_user_deleted()
FROM public;
```

`down`:

```sql
SET LOCAL lock_timeout = '5s';
-- DROP TRIGGER needs ACCESS EXCLUSIVE: taken at once, never upgraded to.
LOCK TABLE "user" IN ACCESS EXCLUSIVE MODE;
LOCK TABLE "oauthConsent" IN ACCESS EXCLUSIVE MODE;
DROP TRIGGER academy_oauth_consent_fence ON "oauthConsent";
DROP TRIGGER academy_oauth_consent_changed ON "oauthConsent";
DROP TRIGGER academy_oauth_fence_user_deleted ON "user";

CREATE OR REPLACE FUNCTION academy_oauth_lock_consent(p_user text, p_client text, p_scopes jsonb)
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

CREATE OR REPLACE FUNCTION academy_oauth_register_code()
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

CREATE OR REPLACE FUNCTION academy_oauth_consent_deleted()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  IF OLD."userId" IS NOT NULL THEN
    PERFORM academy_oauth_revoke_pair(OLD."userId", OLD."clientId");
  END IF;
  RETURN NULL;
END $f$;

DROP FUNCTION academy_oauth_consent_fence(), academy_oauth_consent_changed(),
  academy_oauth_fence_user_deleted(), academy_oauth_lock_pair(text, text, boolean),
  academy_oauth_change_seen(xid8, bigint, pg_snapshot), academy_oauth_fence_bump(text, text, text);
DROP TABLE academy_oauth_pair_fence;
ALTER TABLE "oauthConsent" DROP COLUMN "academyFence";
```

### 3. Route `revokeOnce` (server/routes/account-connections.mjs:34-56)

One transaction, four statements, same 204 contract and the same single retry:

1. `SELECT academy_oauth_lock_pair($1, $2)`
2. the existing `DELETE FROM "oauthConsent"`
3. the existing `SELECT academy_oauth_revoke_pair($1, $2)`
4. `SELECT academy_oauth_fence_bump($1, $2)`

Step 1 also takes `KEY SHARE` on the user and client rows, which the #656 route did
not, and so exposes revocation to the race of "Not covered (3)". The retry covers a
revocation that is the victim, not a deletion that is.

Step 1 closes a window that a row lock cannot: a first-time consent insert that
is uncommitted when the DELETE runs is invisible to it and would survive. Step 4
fences requests in flight when there was no row to delete. The bump comes after
the DELETE so that the order consent, then fence, holds.

### Lock order and why there is no cycle

**user, client, pair advisory lock, consent, pair record, ledger, refresh rows,
access rows, code row.**

| Operation | Locks, in order |
|---|---|
| code insert | user KS, client KS, pair **shared**, consent rows FOR SHARE, record FOR SHARE, ledger insert, code row |
| token insert (#656) | user KS, client KS, pair **shared**, covering consent rows FOR SHARE, ledger FOR SHARE, token row |
| consent insert (stamped) | user KS, client KS, pair exclusive, record NO KEY UPDATE, new row |
| consent update (stamped, one row by id) | that row, record NO KEY UPDATE, then the #656 revocation on narrowing |
| consent update (unstamped) | its rows, then record, then the #656 revocation on narrowing |
| route revocation | user KS, client KS, pair exclusive, consent rows, record, ledger, tokens |
| account deletion | user row; every consent row of the user FOR UPDATE by id (#656 BEFORE trigger); then the foreign-key cascades in creation order, which delete refresh and access rows **before** the consent rows, whose AFTER trigger records the change and revokes; ledger; then the record cleanup |
| client deletion | client row; its consent rows FOR UPDATE by id; cascades: refresh, access, consent (AFTER trigger), ledger |

The two deletions therefore do not follow the order in bold after the consent
rows. For code and token inserts and for a revocation this does not matter as long
as the parent `KEY SHARE` they take first conflicts with the deleter's `FOR
UPDATE`; PostgreSQL has a race in which it does not ("Not covered (3)"). A
refresh-family delete, a code-replay delete
and a sign-out take no parent lock; that they do not deadlock with a deletion
rests on the matrix, not on an ordering argument, and for sign-out it depends on
the database (second case under "Not covered" below, which also covers
revocation).

**Several consent rows of one pair** (only rows left by parallel first
submissions before this migration; afterwards a stale first-time insert is
skipped). Row order among them must not matter, because the planner and updates
decide it. It does not, for every application path, because no two of them that
need conflicting row locks can be locking rows at the same time:

- code and token inserts take `FOR SHARE` only, so they never block each other on
  rows; they hold the pair lock shared;
- the route takes exclusive row locks and holds the pair lock exclusive, so it
  runs entirely before or after each of those inserts;
- a parent deletion takes exclusive row locks and holds the parent row, which
  every holder of the pair lock has already locked `KEY SHARE` (same race
  excepted);
- the provider updates one row by id. Such a writer holds one consent row and then
  the record, never waits for a second consent row, and takes no pair lock;
- whoever holds the record never then waits for a consent row: a consent insert
  holds no other row, an unstamped update and both delete triggers record after
  all rows of the statement are locked, and an insert of a code or token holds all
  its rows before it asks for the record.

A transaction takes at most one pair lock; a hash collision only adds
serialization. Pair-lock waits are made while holding parent `KEY SHARE` only. One
transaction that took the lock shared and then asked for it exclusive (a code
insert followed by a consent insert) could deadlock with a second one; no
application path does that.

This replaces a defect of the previous revision: its code insert locked the rows
`ORDER BY id` against the route's physical-order `DELETE`, which deadlocked in 20
of 20 runs on both versions when the two orders differed (probe in "Evidence").
L8 (the case that holds the row the two orders disagree on), L9 and L11 are red on
that code (run against the previous SQL on both versions, and M26). L10 stays green
there: the #656 token check never ordered the rows.

**Not covered (1): bare SQL over several rows of a pair.** A multi-row `UPDATE` or
`DELETE` on `oauthConsent` that takes no pair lock has no ordering guarantee when
the pair has duplicate rows:

- against an account or client deletion (which locks the rows by id) it can
  deadlock. This is older than this migration (#656 locks by id, a bare statement
  does not); the matrix reproduces it in its duplicated seed and counts it
  separately (6 cases), while the 20-run probe, with one fixed interleaving, did
  not hit it;
- against a code or token insert, a revocation or another such statement it is free
  of deadlock only as long as both visit the rows in the same order. The matrix
  observed none. With the code insert forced into id order (R02) the two bare
  statements deadlock with it, while every application pairing stays green.

The operator rule of D2 removes both: `academy_oauth_lock_pair` takes the parent
`KEY SHARE` and the exclusive pair lock.

**Not covered (2): sign-out against a token sweep, older than this change.** A
sign-out deletes the session; its foreign keys delete the session's access rows
and clear `sessionId` on refresh rows. PostgreSQL fires cascades in the byte order
of the internal trigger **names**, which embed object ids and sort as text, so the
order depends on the database (a later constraint, or ids that cross a digit
boundary between two migrations). As created, none of the cases below deadlocks.

| Other side | Deadlocks when |
|---|---|
| account deletion | the `user` to `session` cascade sorts after the `user` to refresh or access cascade |
| revocation, consent deletion, narrowing update (each deletes refresh rows, then access rows) | the `session` to access cascade sorts before the `session` to refresh cascade |
| client deletion | its refresh and access cascades are ordered unlike the session's |

Either side can be the victim. Observed on the #656 schema and on this one, 10 of
10 for account deletion and for revocation on both versions: the sign-out was the
victim in one probe of the account case, the deletion or revocation in the
independent review's. A refresh-family delete, whose access rows follow by
cascade, takes the same order as a revocation; it was not exercised. This change
adds no foreign key to either path and does not fix this; it gets its own issue
(tasks.md). The matrix (L1) reads the order from the catalog and counts these
cases separately only where the order is unfavourable. The order in any deployed
database was not read.

**Not covered (3): a PostgreSQL row-lock race. The defect is older than this
change; the exposure of revocation to it is not.** A parent
deletion locks the `user` or `oauthClient` row `FOR UPDATE`, its #656 trigger
locks the consent rows, and only then is the parent row deleted. A code or token
insert takes the parent `KEY SHARE` before it locks consent rows, so the two should
exclude each other. Rarely they do not: the insert gets `KEY SHARE` although the
deleter holds the row, waits for a consent row, and the deletion waits for the
insert when it deletes the parent row. One of the two gets `40P01`.

- **Mechanism** (read in `src/backend/access/heap/heapam.c`, `heap_lock_tuple`,
  branches `REL_16_16`, `REL_17_12` and `master` on 2026-12-01): a `KEY SHARE`
  request on a row that has another compatible locker releases the buffer lock,
  takes it again and starts over only if the row is no longer "only locked"
  (`!HeapTupleHeaderIsOnlyLocked(...) && (...)`). A `FOR UPDATE` taken in that
  window is also only a lock, so `KEY SHARE` is granted over it.
- **Without this application:** `pgbench`, 64 clients on one row, `FOR KEY SHARE`
  against `FOR UPDATE`, each holder checking an advisory lock that only a `FOR
  UPDATE` holder takes. The two held the row together: 16.16, 0 times in 120 s and
  once in 420 s; 17.12, twice in 120 s and once in 420 s. With `FOR SHARE` instead
  of `FOR KEY SHARE`: never in 420 s on either. These counts were read from the
  `violations` table after each run and no output holding them was saved. The
  independent security review also reproduced the window deterministically under
  `gdb` on both versions. The scripts, run 20 to 1 on a
  table `p (id int primary key)` with one row and `violations (pid int)`:

  ```text
  -- insert side (control: FOR SHARE)
  BEGIN;
  SELECT 1 FROM p WHERE id = 1 FOR KEY SHARE;
  INSERT INTO violations SELECT pg_backend_pid() WHERE NOT pg_try_advisory_xact_lock_shared(7);
  COMMIT;
  -- deleter side
  BEGIN;
  SELECT 1 FROM p WHERE id = 1 FOR UPDATE;
  SELECT pg_advisory_lock(7); SELECT pg_sleep(0.001); SELECT pg_advisory_unlock(7);
  COMMIT;
  ```
- **On the #656 schema alone** (PG16, the same stress mix without the fence, 8 runs
  of 600 s, 813151 effective operations, 32492 parent deletions): two deadlocks
  between a code insert and an account or client deletion, the insert the victim,
  waiting in `academy_oauth_lock_consent`. The other 841 deadlocks of those runs
  were not between an insert and a parent deletion; that schema lets the stress
  create duplicate consent rows.
- **On this schema** (PG16): one such deadlock in 8 runs of 600 s (503419
  effective operations, 27014 parent deletions), the insert the victim, and two in
  twelve earlier runs: once the victim was the code insert in
  `academy_oauth_register_code`, once the account deletion, "while deleting tuple"
  of `user`, which is the deleter's side of the cycle. Those two ran on a variant
  of this SQL (detaching allowed, no cluster condition in
  `academy_oauth_consent_changed`) that differs only in behaviour the stress never
  exercises: it never moves or detaches a consent and has one cluster identifier.
  None in five PG17 runs.

**Who is exposed.**

| Transaction that takes the parent `KEY SHARE` | Under the race | Where it comes from |
|---|---|---|
| code insert | waits for a consent row, deadlock | #656 already; observed |
| token insert | same | #656 already; by reading the code only |
| route revocation of a pair with a consent row | its `DELETE` waits for the consent row, deadlock | **added by this change**: the #656 route takes no parent row lock, `academy_oauth_lock_pair` does. Reproduced by the independent review on both versions against account deletion, the deletion the victim; client deletion by reading the code |
| manual write under the D2 operator rule | as a revocation | **added by this change**; by reading the code |
| consent insert | waits for no lock the deletion holds: it commits, the deletion's cascade removes the row, no deadlock (independent review) | harmless |

So for code and token inserts this design does not cause it: both schemas take the
parent `KEY SHARE` and then the consent row, and the counts are too small to say
whether it changes their frequency. For revocation and the operator rule it does
create the exposure. The route retries once on `40P01`
(server/routes/account-connections.mjs), which helps only when the revocation is
the victim; account deletion is one `DELETE` with no retry
(server/routes/account.mjs:27). Dropping the parent locks from the pair lock is not
a fix as prototyped: the matrix then deadlocks with deletions (M23). This proposal
does not fix the race. The victim's transaction rolls back: a request fails, or an
account or client deletion fails and has to be repeated. Nothing stale passes: see
"Soundness"; no stale write, duplicate or orphan was seen on this schema.
PostgreSQL 17.11 was not tested.

A code insert holds the record `FOR SHARE` before its coverage check; every consent
creation records a change under the same row lock, so no unlocked consent row can
appear after the staleness check has passed.

### Soundness

Let a request R have snapshot S and X be a committed grant change of its pair by
another actor, not visible in S.

- X's effects: any change visible in S committed before S, so every later read of
  R sees it. Only changes outside S can make R's reads stale.
- R's write checks the record under a row lock held to its commit. If X committed
  first, the record is X, or a later change Y. A later Y committed after X, so Y
  is not visible in S either. R is therefore refused unless Y is R's own consent
  write and R is inserting a code. That consent write ran the consent check after X
  had committed, with no exemption, and was refused. So Y cannot be R's own, and R
  is refused.
- If X has not committed when R checks, X either waits for R's lock (so X is
  ordered after R, and a deletion X then removes what R wrote, including the
  ledger and code), or already holds a lock R must wait for (consent row, advisory
  lock, fence row, and normally the parent row), after which the first case
  applies. One path without such a lock is a bare SQL `DELETE` against a
  concurrent insert (D2). The other is the parent row under the race of "Not
  covered (3)": R can be admitted while a deletion X holds it. The conclusion still
  holds, because X's delete of the parent row waits for R's lock on it (the
  observed deadlocks and the review's reproduction), so R ends first or one of the
  two is aborted, and X's cascades run after that delete and remove what R wrote.
- An unstamped update records after its rows are locked and before it commits. A
  stamped write or code insert of the same rows waits for those row locks, so it
  runs after the record exists. With duplicate rows, a stamped update of another
  row of the pair may commit between the two; it is then ordered before the bare
  statement, which does not remove that other row.
- A record written by another cluster names a transaction id that means nothing
  here, and no request that predates a logical restore survives it (the
  application is stopped, see "Restore"), so treating it as history is exact.
- A rolled-back change leaves no record.
- `pg_current_xact_id()` is the top-level id that snapshots list; `xid8` does not
  wrap. The capture and the triggers must run on the same primary.

### Answers

All observed on the prototype:

| Case | Answer |
|---|---|
| stale consent write, no current consent covers | provider redirect to the consent page |
| stale request, a current consent covers | `redirect_uri` with `error=server_error`, `state`, `iss` |
| code insert with no stamp (capture failed) | same `server_error` redirect |
| capture failed on `/oauth2/consent` | 503 `temporarily_unavailable` |
| account deletion racing the request | empty 500 at most hold points, a login or consent-page redirect at others; nothing left |
| client deletion racing the request | empty 500 for a first-time consent held before its session read, consent read or insert; otherwise consent page, `server_error` or `invalid_client`; nothing left |
| unstamped consent addition or code (old image, manual SQL) | rejected; empty 500 over HTTP |
| code with no covering consent and a current record (for example `skipConsent` without consent) | empty 500, as in #656 |
| refused exchange or refresh | unchanged from #656 |

Every empty 500 of the two deletion rows also occurred on unchanged f528d1f at the
same hold point (probe run on PG17); the fence turns four of f528d1f's client
deletion 500s into protocol answers.

A skipped write is returned to the adapter as "no row"; better-auth's Kysely
adapter (`returningAll().executeTakeFirst()`, `@better-auth/kysely-adapter`
`dist/index.mjs:434`) and the provider tolerated it on both versions. This is a
coupling to the provider ignoring the write result at :267-285; F1 to F9 fail if
an upgrade changes it. Silently skipping is safe because the provider re-reads
the database afterwards and the code insert is fenced independently.

## Alternatives

- **The previous revision: a snapshot stamped on codes only, narrowing not
  recorded.** Dropped: it cannot stop a consent row from being recreated or
  widened, so the next authorize skips the consent page and receives a code, and
  it accepts "narrow then widen".
- **One REPEATABLE READ transaction per request (`runWithTransaction`).** Does not
  work with 1.7.29. Probed: inside `runWithTransaction`, a write through the base
  adapter (`ctx.context.adapter`, which the provider uses for consent) was visible
  to another connection before commit and survived the rollback, while a write
  through `getCurrentAdapter()` did neither. It would also hold a transaction
  across outbound identity-provider calls.
- **A pool or adapter wrapper that sets a transaction-local setting.** Needs each
  consent statement wrapped in its own transaction, recognised by SQL text at the
  pool, or an adapter proxy around the provider's calls. More coupling to Kysely
  internals than a declared column, and a session-level setting could leak between
  pooled requests. Not prototyped.
- **better-auth database hooks for consent writes.** The provider's consent writes
  do not pass through them (:267-285).
- **Trigger raises on a stale write.** Fail-closed but answers an empty 500.
- **A unique index on (userId, clientId)** would remove multi-row ordering
  altogether, but needs the migration to delete or refuse existing duplicates (a
  boot failure or a silent revocation). Not prototyped.
- **Dropping the `ORDER BY` only.** Removes the observed deadlock, but then relies
  on two statements visiting rows in the same order, which nothing guarantees.
- **For a restored database: a mandatory manual reset**, which an operator can
  forget while the symptom is silent; **or treating an id this cluster has not yet
  assigned as foreign**, which rests on when plpgsql takes its snapshot after a
  lock wait. The cluster identifier is deterministic.
- **Record only removals.** Leaves stale widening and duplicate consent rows from
  parallel first-time submissions to separate rules. Recording every change is one
  rule; its cost is D3.
- **Global sequence, or timestamps.** A number drawn before commit does not give
  commit order; timestamps are excluded by the issue.
- **Patching or forking the provider.** Excluded.

## Platform impact

### Migration

- Runs at the first boot of the release through `initDb()` (server/db.mjs:83-90),
  in one transaction.
- Locks, taken up front in application order: `"user"` and `"oauthClient"` in
  SHARE ROW EXCLUSIVE, `"oauthConsent"` in ACCESS EXCLUSIVE, `lock_timeout` 5 s per
  wait. Writes to `"user"` (sign-in) queue while it waits or runs.
- `down` takes ACCESS EXCLUSIVE on `"user"` and `"oauthConsent"` at once. A
  weaker lock upgraded by `DROP TRIGGER` deadlocks with account deletion (M42).
- It replaces three #656 functions (`academy_oauth_lock_consent`,
  `academy_oauth_register_code`, `academy_oauth_consent_deleted`); `down` restores
  them byte for byte (M2 compares definitions).
- No zero-row precondition: the backfill is exact.
- Codes stored before the migration are not re-checked.
- **Behaviour change of #656:** a consent can no longer be moved to another user or
  client. #656 R21 asserted that a move revokes the old pair; it is inverted: the
  move is rejected and the old pair is untouched. Setting `userId` to NULL is
  rejected too. No application path moves or detaches a consent (the provider's
  update never sets `userId` or `clientId`, :267-278, and the `userId` foreign
  key is `ON DELETE CASCADE`). Forbidding it removes a write that would need two
  records in a canonical order and the new pair's lock; with hand-made SQL and a
  self-made stamp a move also deadlocked with an opposite move and left a consent
  after a revocation of the new pair (independent review). The #656 AFTER
  trigger's pair-change branch
  becomes unreachable. The full list of replaced #656 behaviour is in
  requirements.md, "Relation to #634 G1b-B5 and #656 / gitops#3120".
- Flag-off effect: the user, consent, verification and token triggers exist and act
  with the flag off. Account deletion also removes the learner's records.

### Release gate (not an activation GO)

In addition to #634 "Task 11 release prerequisite", before any separately approved
release that carries this migration: independent SQL and security review on the
head SHA; real synthetic sign-in regressions (GitHub, Google, ZITADEL as
configured); migration up, down, up; lock-timeout and contention evidence; the
existing suite green without dropped assertions apart from the inversions named in
tasks.md (R12f, R21); a read-only count of consent rows and of pairs with more than
one row; `has_function_privilege('<application role>', 'pg_control_system()',
'execute')` true on the target database (without it, a revocation and the deletion
of an account with a consent row fail with `42501`, reproduced with the privilege
revoked on both versions; a client with consent rows by the same path; account
deletion also with the flag off, where the revocation route is not mounted);
`ACADEMY_MCP_AUTH` off; the residual of "Not covered (3)" reported to the owner
with the gate, including that this change newly exposes revocation and the D2
operator rule to it; the major-upgrade rule ("Restore") written into the
operator documentation; the rollout and rollback plan below.
#634 should also record, with G1b-B6, that ledger cleanup must never delete
`academy_oauth_pair_fence` rows. This proposal edits neither entry.

### Rollout and rollback

- **Activation rule:** `ACADEMY_MCP_AUTH` may be `on` only while **every** pod runs
  an image with this change. With mixed images and the flag on, an old pod's
  consent additions and codes are rejected (fail-closed), but its revocation lacks
  the pair lock and the extra record, so a concurrent first-time consent written by
  a new pod can survive it. With the flag off there is no such window.
- **Application rollback**, in this order:
  1. set `ACADEMY_MCP_AUTH` off;
  2. observe it off on **every** pod (rollout complete, no pod of an earlier
     configuration serving);
  3. only then redeploy the previous tag. The schema stays. The flag stays off
     while any old image serves.
  The old image boots on the new schema (node-pg-migrate ignores an applied
  trailing migration), and 55 flag-off sign-in, account, attempt and vote tests of
  f528d1f passed against it on both versions.
- **A revert of the code must keep the migration file.** Without it the image still
  boots, but the next new migration fails at boot ("Not run migration ... is
  preceding already run migration 1755400000000_oauth-request-fence").
- **Schema rollback** is optional and separate. It must be run from an image that
  has the migration: the old image cannot run it ("Definitions of migrations ...
  have been deleted"). No pod of that image may be serving or restarting, since a
  boot applies it again. How to run that one-off job in the cluster was not
  checked.

### Restore

- GitOps documents physical recovery only for `shared-pg`: CloudNativePG
  `bootstrap.recovery` from the barman archive, with optional point-in-time target
  (mctl-gitops `docs/runbooks/restore.md`, section 1;
  `platform-gitops/infra-components/data/cnpg/shared/cluster.yaml`, PostgreSQL
  17.11). It keeps the system identifier and restores records and the transaction
  counter together, so records stay consistent. The application must be restarted
  after it: a request in flight across a rewind holds a snapshot of a lost
  timeline.
- No logical restore or logical import of the academy database is documented there;
  whether one would be used to restore a single database out of the shared cluster
  was not verified. A logical restore keeps `changed_xid` while the target
  cluster's counter may be lower. On the previous revision this was reproduced
  with `pg_dump` between two clusters: every fresh write on a recorded pair was
  silently skipped, including a new consent for a revoked pair, until the counter
  caught up. With `changed_cluster`, the same restore into **another** cluster
  accepts fresh writes (PG16 and PG17).
- **Limit:** a logical copy into a cluster with the **same** system identifier and a
  lower counter (for example into an older physical clone of the source) is not
  detected. Remedy, with the application stopped:
  `UPDATE academy_oauth_pair_fence SET changed_xid = NULL, changed_by = NULL,
  changed_cluster = NULL;`. F21 pins both the handled case and this limit.
- **Major version upgrade.** `pg_upgrade` creates a cluster with a new system
  identifier and keeps the transaction counter (from PostgreSQL's upgrade
  procedure; not run here). Every record then reads as another cluster's, that is
  as history, so a request captured before a change and writing after the upgrade
  would not be refused (with a changed identifier, a stale first consent and its
  code were written). Keep the application stopped for the upgrade, or
  `ACADEMY_MCP_AUTH` off on every pod with no earlier request still in flight.
  Changes after the upgrade are recorded and seen as usual.
- A data-only restore into an already migrated schema is rejected by the triggers
  (unstamped consent additions, as #656 already rejects tokens without a grant).

### Cost and contention

- One extra query per authorize, consent, continue, callback and sign-in request,
  with the flag on. Latency was not measured.
- A code or token insert waits on an in-flight revocation or consent insert of the
  same pair, or a deletion of its user or client; it queues behind a revocation
  that is itself waiting. Two code inserts of one pair do not wait on each other
  (tested). Consent writes of one pair serialize. Each code and token insert takes
  one more advisory lock, and each check of a non-empty record reads
  `pg_control_system()`; neither cost was measured.
- One fence row per (user, client) pair that consented or was revoked; a learner
  can create rows only for existing clients, through a rate-limited route. The
  stamp in a code value grows with the number of concurrent transactions; its size
  was not measured.
- The new table holds user and client ids. Public and `academy_readonly` access is
  revoked; rows go with the account. `PRIVACY.md` should be checked in the
  implementation.

## Residual risks

- D1, D2, D3 in requirements.md: owner decisions.
- Bare multi-row SQL on duplicate rows against a parent deletion (above).
- Sign-out against account or client deletion or a token sweep, on an unfavourable
  trigger order (above).
- The PostgreSQL row-lock race: a code or token insert, a revocation or an operator
  write against a parent deletion (above).
- A stamped multi-row consent update would skip duplicate rows (constraint above).
- A major upgrade done with the application serving and the flag on.
- The capture adds a database query ahead of better-auth's rate limiter, on a pool
  with no timeout. It is the same pool and the same unbounded wait every
  better-auth query has; bounding it is not part of this change.
- A client deleted and recreated under the same id during a first-time request of a
  never-recorded pair (operator only).
- A logical copy into the same system identifier with a lower counter (above).
- Provider coupling: the stamp relies on the adapter applying plugin schema fields
  to provider writes, and refusal relies on the provider tolerating a skipped
  write. An upgrade that breaks the first rejects all consent writes
  (fail-closed); the tests catch both.
- A future code-issuing path outside the capture set stores no code.
- Direct SQL on the record, ledger or token tables is not guarded.
- The snapshot is meaningful only on the primary that runs the triggers. A
  failover between capture and insert was not analysed or tested; transaction ids
  continue on a promoted replica, but a lost asynchronous tail could break the
  comparison for requests in flight at that moment.

## Evidence

All runs used throwaway `postgres:16` (16.16) and `postgres:17` (17.12)
containers, synthetic users and clients, provider 1.7.29 installed from the
f528d1f lockfile, Node 22. GitHub endpoints were faked. The prototype is a local
worktree on f528d1f, not pushed. All runs below used the SQL reproduced in this
document, except the rows that name unchanged code or the previous revision, and
the stress totals ("Not covered (3)").

| Run | PG16 | PG17 |
|---|---|---|
| `test:server` on unchanged f528d1f (first investigation) | 381/381 | 381/381 |
| `test:server` on the prototype with the adaptations of tasks.md | 381/381 | 381/381 |
| `oauth-fence.test.mjs` | 68/68 | 68/68 |
| the same file on unchanged f528d1f | 48 fail, 20 pass | 48 fail, 20 pass |
| `oauth-fence-off.test.mjs` | 1/1 | 1/1 |
| `oauth-fence-locks.test.mjs` | 13/13 | 13/13 |
| its matrix: counted cases / violations / D2 / bare bulk vs deletion | 2464 / 0 / 12 / 6 | 2464 / 0 / 12 / 6 |
| its duplicate-row and pair-lock tests against the previous revision's SQL | 3 of 6 fail | 3 of 6 fail |
| `oauth-fence-migration.test.mjs` | 9/9 | 9/9 |
| stress, 120 s, 24 workers: effective writes / recorded changes | 20252 / 23571 | 28642 / 34007 |
| the same run: deadlocks, stale writes, duplicate pairs, orphans | 0, 0, 0, 0 | 0, 0, 0, 0 |
| all stress runs on this schema, see "Not covered (3)": runs / deadlocks / stale writes | 20 / **3** / 0 | 5 / 0 / 0 |
| the same mix on the #656 schema, 8 runs of 600 s: deadlocks insert vs parent deletion / others | 2 / 841 | not run |
| `FOR KEY SHARE` held together with `FOR UPDATE` (pure SQL, 120 s + 420 s) | 0 + 1 | 2 + 1 |
| the same with `FOR SHARE` (420 s) | 0 | 0 |
| matrix with both unfavourable trigger orders forced: violations / known sign-out cases | 0 / 15 | 0 / 15 |
| the same without the classification: violations | 30 | not run |
| sign-out against account deletion, and against revocation, unfavourable order, #656 and this schema | 10 of 10 deadlock | same |
| unfenced change over a foreign record with the same transaction id: stale code | skipped | skipped |
| f528d1f flag-off sign-in, account, attempt and vote tests on the new schema | 55/55 | 55/55 |
| non-superuser database owner: fence, flag-off, migration, #656 locks, connections, #656 held | 68/68, 1/1, 9/9, 6/6, 18/18, 13/13 | same |
| duplicate rows, code insert vs revocation, 20 runs with the disagreeing row held: #656 / previous revision / this one | 0 / 20 / 0 deadlocks | 0 / 20 / 0 |
| logical restore into another cluster, fresh writes on recorded pairs: previous revision / this one | all skipped / all written | all skipped / all written |
| first-time double submission, 30 runs | 30 x one code + one `server_error` | same |
| re-approval double submission, 30 runs | 30 x two codes | same |
| a later migration without this file / with it kept | boot fails / applies | same |

The stress script against a copy without the consent staleness check (PG17, 30 s)
exited non-zero with 7901 stale writes and duplicate consent rows, so the detector
can fail. The mutation table is in tasks.md.

The 20 behaviour tests that pass on f528d1f are cases the #656 fence already
covers, or preserved behaviour (listed in tasks.md). The matrix and the stress
script do not run on f528d1f (they use the new objects); their ability to fail is
shown by the mutations. The stress "stale write" check compares commit timestamps
of every effective write with every recorded change it could not see. Its P0001
answers to consent and authorize operations all had a deleted user or client.

Also probed: answers during account and client deletion on this prototype (both
versions) and on f528d1f (PG17); on f528d1f 29 of 30 first-time double
submissions left two consent rows (PG17); the REPEATABLE READ alternative (PG17,
first investigation). `npm run lint`, `format:check` and `typecheck` (including
`check-shared-types`) are clean on the prototype.

Several runs failed under host load or when two full suites ran side by side
(spawn timeouts in `db-hard-fail`, a container-name clash in `readyz-live`, an
access-token TTL assertion, one #656 hold that was not reached, and one forced
database drop refused to the non-superuser owner). Each passed when run alone; the
suite rows above are those runs. One earlier suite run also failed on #656 R21,
which is the intended inversion and was adapted.

### Not verified

- Any deployed environment, production flags, row counts, trigger ids or runtime
  configuration. Not accessed.
- A ZITADEL callback with an OAuth query (GitHub only); a Google callback.
- The consent UI: none exists at f528d1f.
- Latency of the capture, of the extra advisory lock and of `pg_control_system()`,
  and behaviour under pool exhaustion. CI duration of the matrix.
- Failover, replicas, or a connection pooler in front of PostgreSQL.
- A major version upgrade (`pg_upgrade`) itself.
- Whether the row-lock race of "Not covered (3)" is known upstream, or occurs on
  17.11.
- Whether the router serves a percent-encoded spelling of a fenced path.
- A stamped multi-row update over duplicate rows (read from the SQL only).
- A refresh-family delete with its cascade to access rows against a sign-out.
- CloudNativePG recovery itself; only `pg_dump` between two local clusters was
  run. Whether a logical restore of this database would ever be used.
- Whether the CNPG role may execute `pg_control_system()` if a managed setup
  revoked the default grant.
- How to run `down` from a new image as a one-off job.
- Interleavings of three or more operations beyond the stress run, which does not
  create duplicate rows.
- Refusal of a signed query after its `exp` (read in the provider, not run).
- PostgreSQL minor versions other than the two above (GitOps pins 17.11 for the
  shared cluster).
- Sign-in with a failing capture: GitHub only.
- Guards without a mutation of their own: see tasks.md.

## Review

The migration, the hook and the route need independent SQL and security review
pinned to the head SHA before merge, under the repository's review gates.
Approval of this proposal does not activate OAuth, release, merge, decide D1-D3,
or change any other G1b blocker.
