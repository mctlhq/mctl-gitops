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
| P2 SQL concurrency | Evidence on PG16 and PG17: no deadlock | Lock order below | matrix, stress, migration tests; M07, M18, M21 |
| P2 OAuth failure semantics | Closed for stale requests and capture failure; listed 500 cases remain | Refusals use the provider's own branches | F1, F2, F11, F12 |
| P2 traceability | Done | requirements.md, "Relation to #634 G1b-B5 and #656 / gitops#3120" | - |

## Proposed solution

**A per-pair change record in the database, and a per-request stamp (random nonce
plus MVCC snapshot) carried in the same statement as every consent write and code
insert.** Postgres decides staleness exactly. No timestamps.

A write is current when the pair's record is empty or visible in this request's
snapshot; a code insert also accepts a record this request wrote itself:

```
consent write: changed_xid IS NULL OR pg_visible_in_snapshot(changed_xid, snap)
code insert:   the same, OR changed_by = nonce
```

The nonce exemption lets a consent submission that creates or narrows the
learner's own consent receive its code. A request writes the consent at most once
(:267-285), so the consent write needs no exemption. Every other grant change
makes older requests stale.

### 1. Stamp capture and carriage

New pure module `server/academy/oauth-fence.mjs` (no I/O, no better-auth import):

- `needsFence(relPath)`: `/oauth2/authorize`, `/oauth2/consent`,
  `/oauth2/continue`, prefixes `/callback/` and `/sign-in/`.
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
- Only when `mcpAuth.config` is set: `databaseHooks.verification.create.before`
  (non-code rows unchanged; a code row with no stamp returns `false`, which
  `createWithHooks` turns into `null`, `dist/db/with-hooks.mjs:18`; otherwise
  stamps the value), and `oauthFencePlugin` after the `mcpAuthPlugins` entry
  (:351).

### 2. Database: migration `1755400000000_oauth-request-fence`

- Table `academy_oauth_pair_fence ("userId", "clientId", changed_xid xid8,
  changed_by text)`, backfilled with an empty record for every consented pair.
  No foreign keys.
- Column `"oauthConsent"."academyFence"`, a transient carrier: the BEFORE trigger
  reads it and always stores NULL, so a statement that does not set it cannot
  inherit an old stamp.
- `academy_oauth_consent_fence` (BEFORE INSERT OR UPDATE): unstamped writes may
  only remove access (else raise) and record a change; a stamped insert first
  takes the pair lock; a stamped write locks the fence row, returns NULL (row
  skipped) when stale, and records a change when the grant differs.
- `academy_oauth_consent_deleted` records a change, then revokes as before.
- `academy_oauth_register_code`: lock user, client, consent rows, then the fence
  row `FOR SHARE`; stale returns NULL (no code, no ledger row); then the #656
  coverage check and ledger insert, unchanged. A covered pair without a fence row
  raises.
- `academy_oauth_lock_pair`: user and client `KEY SHARE`, then
  `pg_advisory_xact_lock(1755400000, hashtext(pair))`.
- `academy_oauth_fence_bump`: records a change; creates the row only while both
  user and client exist.
- Fence rows are deleted with the user (user ids are not reused). Rows of a
  deleted client are kept, so a client recreated under the same id inherits the
  history. The previous revision deleted them, which loses it.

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
  PRIMARY KEY ("userId", "clientId")
);

INSERT INTO academy_oauth_pair_fence ("userId", "clientId")
SELECT DISTINCT "userId", "clientId" FROM "oauthConsent" WHERE "userId" IS NOT NULL;

CREATE FUNCTION academy_oauth_lock_pair(p_user text, p_client text)
RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  PERFORM 1 FROM "user" WHERE id = p_user FOR KEY SHARE;
  PERFORM 1 FROM "oauthClient" WHERE "clientId" = p_client FOR KEY SHARE;
  PERFORM pg_advisory_xact_lock(1755400000, hashtext(p_user || chr(1) || p_client));
END $f$;

CREATE FUNCTION academy_oauth_fence_bump(p_user text, p_client text, p_by text DEFAULT NULL)
RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  UPDATE academy_oauth_pair_fence SET changed_xid = pg_current_xact_id(), changed_by = p_by
   WHERE "userId" = p_user AND "clientId" = p_client;
  IF NOT FOUND THEN
    INSERT INTO academy_oauth_pair_fence ("userId", "clientId", changed_xid, changed_by)
    SELECT p_user, p_client, pg_current_xact_id(), p_by
     WHERE EXISTS (SELECT 1 FROM "user" WHERE id = p_user)
       AND EXISTS (SELECT 1 FROM "oauthClient" WHERE "clientId" = p_client)
    ON CONFLICT ("userId", "clientId")
    DO UPDATE SET changed_xid = excluded.changed_xid, changed_by = excluded.changed_by;
  END IF;
END $f$;

CREATE FUNCTION academy_oauth_consent_fence()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
DECLARE
  stamp text := NEW."academyFence";
  nonce text; snap pg_snapshot; f academy_oauth_pair_fence%ROWTYPE;
  changed boolean := true; same_pair boolean := false;
BEGIN
  NEW."academyFence" := NULL;
  IF TG_OP = 'UPDATE' THEN
    same_pair := NEW."userId" IS NOT DISTINCT FROM OLD."userId" AND NEW."clientId" = OLD."clientId";
    changed := NOT same_pair
      OR NEW."referenceId" IS DISTINCT FROM OLD."referenceId"
      OR NEW.scopes IS DISTINCT FROM OLD.scopes
      OR NEW.resources IS DISTINCT FROM OLD.resources
      OR NEW."requestedUserInfoClaims" IS DISTINCT FROM OLD."requestedUserInfoClaims";
    IF NOT same_pair AND OLD."userId" IS NOT NULL THEN
      PERFORM academy_oauth_fence_bump(OLD."userId", OLD."clientId");
    END IF;
  END IF;
  IF NEW."userId" IS NULL THEN
    RETURN NEW;
  END IF;

  IF stamp IS NULL THEN
    -- Outside a fenced request only a removal of access may happen.
    IF TG_OP = 'INSERT' OR NOT (same_pair
        AND NEW."referenceId" IS NOT DISTINCT FROM OLD."referenceId"
        AND OLD.scopes @> NEW.scopes
        AND coalesce(OLD.resources, '[]') @> coalesce(NEW.resources, '[]')
        AND coalesce(OLD."requestedUserInfoClaims", '[]') @> coalesce(NEW."requestedUserInfoClaims", '[]')) THEN
      RAISE EXCEPTION 'oauth consent rejected: no request fence' USING ERRCODE = 'P0001';
    END IF;
    IF changed THEN
      PERFORM academy_oauth_fence_bump(NEW."userId", NEW."clientId");
    END IF;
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
  IF NOT FOUND OR NOT (f.changed_xid IS NULL OR pg_visible_in_snapshot(f.changed_xid, snap)) THEN
    RETURN NULL; -- stale request: the write does not happen
  END IF;
  IF changed THEN
    PERFORM academy_oauth_fence_bump(NEW."userId", NEW."clientId", nonce);
  END IF;
  RETURN NEW;
END $f$;
CREATE TRIGGER academy_oauth_consent_fence BEFORE INSERT OR UPDATE ON "oauthConsent"
FOR EACH ROW EXECUTE FUNCTION academy_oauth_consent_fence();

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
  PERFORM 1 FROM "user" WHERE id = u FOR KEY SHARE;
  PERFORM 1 FROM "oauthClient" WHERE "clientId" = c FOR KEY SHARE;
  PERFORM 1 FROM "oauthConsent" WHERE "userId" = u AND "clientId" = c ORDER BY id FOR SHARE;
  SELECT * INTO f FROM academy_oauth_pair_fence
   WHERE "userId" = u AND "clientId" = c FOR SHARE;
  fenced := FOUND;
  IF fenced AND NOT (f.changed_xid IS NULL OR coalesce(f.changed_by = nonce, false)
                     OR pg_visible_in_snapshot(f.changed_xid, snap)) THEN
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
-- stay, so a client re-created under the same id inherits its history.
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
  academy_oauth_lock_pair(text, text), academy_oauth_fence_bump(text, text, text),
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
DROP TRIGGER academy_oauth_fence_user_deleted ON "user";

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

DROP FUNCTION academy_oauth_consent_fence(), academy_oauth_fence_user_deleted(),
  academy_oauth_lock_pair(text, text), academy_oauth_fence_bump(text, text, text);
DROP TABLE academy_oauth_pair_fence;
ALTER TABLE "oauthConsent" DROP COLUMN "academyFence";
```

### 3. Route `revokeOnce` (server/routes/account-connections.mjs:34-56)

One transaction, four statements, same 204 contract and the same single retry:

1. `SELECT academy_oauth_lock_pair($1, $2)`
2. the existing `DELETE FROM "oauthConsent"`
3. the existing `SELECT academy_oauth_revoke_pair($1, $2)`
4. `SELECT academy_oauth_fence_bump($1, $2)`

Step 1 closes a window that a row lock cannot: a first-time consent insert that
is uncommitted when the DELETE runs is invisible to it and would survive. Step 4
fences requests in flight when there was no row to delete. The bump comes after
the DELETE so that the order consent, then fence, holds.

### Lock order and why there is no cycle

**user, client, pair advisory lock, consent, pair fence, ledger, refresh rows,
access rows, code row.**

| Operation | Locks, in order |
|---|---|
| code insert | user KS, client KS, consent FOR SHARE, fence FOR SHARE, ledger insert, code row |
| consent insert | user KS, client KS, advisory, fence NO KEY UPDATE, new row |
| consent update | consent row, fence NO KEY UPDATE, then #656 revoke on narrowing |
| route revocation | user KS, client KS, advisory, consent rows, fence, ledger, tokens |
| account / client deletion | parent row, consent rows FOR UPDATE (#656), cascades, fence |
| token insert | unchanged (#656); takes no fence lock |

An update takes no user or client lock after its consent row, so it cannot cycle
with a parent deletion. Only insert and route take the advisory lock, always
before any consent row. A code insert holds the fence `FOR SHARE` before its
coverage check; every consent creation records a change under the same row lock,
so no unlocked consent row can appear after the staleness check has passed. A
transaction takes at most one pair advisory lock; a hash collision only adds
serialization.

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
  ledger and code), or already holds a lock R must wait for (consent row, parent
  row, advisory lock, fence row), after which the first case applies. The one
  path without such a lock is a bare SQL `DELETE` against a concurrent insert
  (D2).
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
| account deletion racing the request | empty 500, nothing stored (client deletion answered `server_error` in the same probe) |
| unstamped consent addition or code (old image, manual SQL) | rejected; empty 500 over HTTP |
| code with no covering consent and a current record (for example `skipConsent` without consent) | empty 500, as in #656 |
| refused exchange or refresh | unchanged from #656 |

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
- `down` takes ACCESS EXCLUSIVE on `"user"` and `"oauthConsent"` at once. A first
  prototype that took a weaker lock and let `DROP TRIGGER` upgrade it deadlocked
  with account deletion on both versions; the two `down` tests reproduce it.
- No zero-row precondition: the backfill is exact.
- Codes stored before the migration are not re-checked.

### Rollout and rollback

- **Activation rule:** `ACADEMY_MCP_AUTH` may be turned on only when every pod
  runs the new image. With mixed images and the flag on, an old pod's consent
  additions and codes are rejected (fail-closed), but its revocation lacks the
  pair lock and the extra record, so a concurrent first-time consent in a new pod
  can survive it. With the flag off there is no such window.
- **Application rollback:** redeploy the previous tag. The schema stays. The old
  image boots on it (node-pg-migrate ignores an applied trailing migration), and
  55 flag-off sign-in, account, attempt and vote tests of f528d1f passed against
  the new schema on both versions. With the flag on, the old image can no longer
  write a consent addition or a code.
- **Schema rollback** is optional and separate. It must be run **from the new
  image**: the old image cannot run it ("Definitions of migrations ... have been
  deleted"). No new-image pod may be serving or restarting, since a new boot
  applies it again. How to run that one-off job in the cluster was not checked.
  The previous revision's "redeploy, then run `migrate.mjs down`" does not work.
- Flag off: no capture query, no hook, no schema field. Account deletion gains one
  trigger that deletes no rows.

### Cost and contention

- One extra query per authorize, consent, continue, callback and sign-in request,
  with the flag on. Latency was not measured.
- A code insert waits on an in-flight grant change of the same pair, or a deletion
  of its user or client. Two code inserts of one pair do not wait on each other
  (tested). Consent writes of one pair serialize.
- One fence row per (user, client) pair that consented or was revoked; a learner
  can create rows only for existing clients, through a rate-limited route. The
  stamp in a code value grows with the number of concurrent transactions; its size
  was not measured.
- The new table holds user and client ids. Public and `academy_readonly` access is
  revoked; rows go with the account. `PRIVACY.md` should be checked in the
  implementation.

## Residual risks

- D1, D2, D3 in requirements.md: owner decisions.
- Provider coupling: the stamp relies on the adapter applying plugin schema fields
  to provider writes, and refusal relies on the provider tolerating a skipped
  write. An upgrade that breaks the first rejects all consent writes
  (fail-closed); the tests catch both.
- A future code-issuing path outside the capture set stores no code.
- Direct SQL on the fence, ledger or token tables is not guarded.
- The snapshot is meaningful only on the primary that runs the triggers. A
  failover between capture and insert was not analysed or tested; transaction ids
  continue on a promoted replica, but a lost asynchronous tail could break the
  comparison for requests in flight at that moment.

## Evidence

All runs used throwaway `postgres:16` (16.16) and `postgres:17` (17.12)
containers, synthetic users and clients, provider 1.7.29 installed from the
f528d1f lockfile, Node 22. GitHub endpoints were faked. The prototype is a local
worktree on f528d1f, not pushed.

| Run | PG16 | PG17 |
|---|---|---|
| `test:server` on unchanged f528d1f | 381/381 | 381/381 |
| `test:server` on the prototype before adapting fixtures | 336 pass, 45 fail | 336 pass, 45 fail |
| `test:server` on the prototype with the adaptations of tasks.md | 381/381 | 381/381 |
| `oauth-fence.test.mjs` on the prototype | 63/63 | 63/63 |
| its first 60 tests on unchanged f528d1f | 40 fail, 20 pass | 40 fail, 20 pass |
| `oauth-fence-locks.test.mjs` | 7/7 | 7/7 |
| its interleaving matrix | 1302 cases, 802 waited, 0 deadlocks, 0 violations, 6 D2 | same |
| stress, 120 s, 24 workers: effective writes / recorded changes | 20247 / 22697 | 19641 / 23211 |
| stress: deadlocks, stale writes, duplicate pairs, orphans | 0, 0, 0, 0 | 0, 0, 0, 0 |
| `oauth-fence-migration.test.mjs` | 9/9 | 9/9 |
| f528d1f flag-off tests against the new schema | 55/55 | 55/55 |
| non-superuser database owner: fence behaviour, fence migration, #656 lock tests | 63/63, 9/9, 6/6 | 63/63, 9/9, 6/6 |

The stress script run against a copy with the consent staleness check removed
(PG17, 30 s) exited non-zero with 1411 stale writes, 80 deadlocks and duplicate
consent rows, so the detector can fail. The matrix, stress, suite and mutation
results are for the final prototype SQL, reproduced in this document; the
unchanged-code and first-60 behaviour runs use f528d1f. The run of f528d1f
against the new schema, the double-submission probe and the deletion probe
predate the last SQL change (removal of an unreachable own-change exemption from
the consent trigger) and were not repeated.

The 20 behaviour tests that pass on f528d1f are cases the #656 fence already
covers, or preserved behaviour. The matrix and the stress script do not run on
f528d1f (they use the new objects); their ability to fail is shown by the
mutations in tasks.md. The stress "stale write" check compares commit timestamps
of every effective write with every recorded change it could not see. In the
stress runs, every P0001 answer to an authorize or consent operation had a
deleted user or client (diagnostic run on PG17).

Probes: the transaction probe (PG17) for the REPEATABLE READ alternative; 30
parallel double submissions (PG17); answers during account and client deletion
(PG17). `eslint` is clean on the prototype; the type check passes for server code
and reports 10 errors in the new prototype test files, to be fixed in the
implementation.

### Not verified

- Any deployed environment, production flags, row counts or runtime
  configuration. Not accessed.
- A ZITADEL callback with an OAuth query (GitHub only); a Google callback.
- The consent UI: none exists at f528d1f.
- Latency cost of the capture, and behaviour under pool exhaustion.
- Failover, replicas, or a connection pooler in front of PostgreSQL.
- How to run `down` from a new image as a one-off job.
- Interleavings of three or more operations beyond the random stress run.
- PostgreSQL minor versions other than the two above (the first investigation
  recorded 17.11 for the shared cluster).
- The full suite ran as a database superuser; only the files named above also ran
  as a non-superuser owner. The CNPG role setup was not reproduced.
- Sign-in with a failing capture: GitHub only.
- Guards with no mutation run of their own: the capture point being at request
  entry, `needsFence` for `/oauth2/authorize`, `/oauth2/consent` and
  `/sign-in/*`, `stampCodeValue`, the clearing of `academyFence`, and the
  `referenceId`, resources and claims comparisons.

## Review

The migration, the hook and the route need independent SQL and security review
pinned to the head SHA before merge, under the repository's review gates.
Approval of this proposal does not activate OAuth, release, merge, decide D1-D3,
or change any other G1b blocker.
