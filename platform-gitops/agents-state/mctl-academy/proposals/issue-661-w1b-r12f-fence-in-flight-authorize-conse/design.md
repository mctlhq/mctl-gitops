# Design: issue-661-w1b-r12f-fence-in-flight-authorize-conse

## Current state

Pinned source: `mctlhq/mctl-academy` main at
`f528d1fcdf9b271495206da4bd3efafb863b4c91` (release 0.1.107). Provider source:
`@better-auth/oauth-provider@1.7.29`, fetched with `npm pack`. Its sha512
`uY+jUZ+0uKclgaqH0TWbb9/h/O0Pa1S+h6gGH6NFMwF0yVard8kSjAPJcm6px4ox0OHRS215wPX1XBt4oxyjkA==`
matches `bun.lock:47`. `better-auth@1.7.29` and `@better-auth/core@1.7.29` were
fetched the same way. Provider line numbers below are of
`dist/authorize-BNRNu0Vn.mjs`.

### Every path that issues an authorization code

All codes are written by one function, `redirectWithAuthorizationCode`
(:8929-8956). It builds `value = JSON.stringify({type:"authorization_code", query,
userId, sessionId, referenceId, authTime, resource})` (:8937-8945) and calls
`ctx.context.internalAdapter.createVerificationValue` (:8947). It has two callers,
both in `authorizeEndpoint` (:8707):

- the `client.skipConsent` branch (:8890). The current ledger trigger already
  requires a covering consent row, so a skipConsent client still gets no code
  without consent (tests/academy-mcp-auth-provider.test.mjs:134);
- the consented branch (:8909), after `findConsent` (:8899) and the scope, claim
  and resource coverage checks (:8900-8908). `findConsent` is a plain read with no
  lock.

`authorizeEndpoint` is reached through `runOAuth2Authorize` (:7561) from four
entry points:

1. `GET /oauth2/authorize` (`oauth2Authorize`).
2. `POST /oauth2/consent`: `consentEndpoint` (:205-299) re-reads the consent
   (:254), updates or creates it (:267-285), then calls `authorize` (:299), which
   reads the consent again (:8899) and issues the code.
3. `POST /oauth2/continue`: `selected`, `created` and `postLogin` (:302-349) all
   end in `authorize`.
4. The plugin's global `after` hook (:7644-7667). On **any** endpoint that sets a
   session cookie while an OAuth query is pending (from `oauth_query` in the body,
   :7619-7640, or from the social sign-in server context), it calls
   `runOAuth2Authorize` (:7666). In Academy that means the social callbacks
   `/callback/:id` (better-auth `api/routes/callback.mjs:24`; GitHub, Google, and
   ZITADEL after `handleAuthRequest` rewrites `/api/auth/oauth2/callback/zitadel`,
   server/auth.mjs:369-372, server/zitadel.mjs:47) and any `/sign-in/*` that sets
   a cookie directly.

`createVerificationValue` (better-auth `dist/db/internal-adapter.mjs:781-789`)
goes through `createWithHooks(..., "verification")`. That runs every configured
`databaseHooks.verification.create.before`, and a returned `{ data }` replaces
fields before the insert (`dist/db/with-hooks.mjs:7-23`). At exchange the provider
parses the value with `verificationValueSchema`, which is `.passthrough()`
(:556-564, parsed at :2263), so an extra member is tolerated.

### The #656 fence (migration 1755300000000_oauth-revocation)

- `academy_oauth_lock_consent` (migrations/1755300000000_oauth-revocation.mjs:55-66)
  takes `user` KEY SHARE, `oauthClient` KEY SHARE, then FOR SHARE on any consent
  whose scopes cover the request. It raises if none exists.
- The `academy_oauth_register_code` BEFORE INSERT trigger on `verification`
  (:68-92) parses the code value, calls the lock function and inserts the
  `academy_oauth_grant` ledger row.
- `academy_oauth_token_requires_grant` (:94-110) refuses every access and refresh
  insert whose `authorizationCodeId` has no ledger row. This fences exchange and
  refresh.
- `academy_oauth_revoke_pair` (:122-128) deletes the pair's ledger rows (whose
  AFTER DELETE trigger deletes their codes, :113-120), refresh rows and access
  rows. It is called from `academy_oauth_consent_deleted` (:130-139),
  `academy_oauth_consent_narrowed` (:141-151) and directly by the learner route
  (server/routes/account-connections.mjs:34-56, `revokeOnce`, one transaction,
  retried once on 40P01/40001 at :100-109).
- BEFORE DELETE triggers on `user` and `oauthClient` lock their consents FOR
  UPDATE first (:153-170). The lock order stated at :23-24 is user, client,
  consent, ledger, refresh rows, access rows, code row.

### The residual (R12f)

Request R reads consent C1 (:8899, or :254 for consent). Revocation X deletes
C1, then cascades and commits. The learner, through fresh request F, creates
consent C2 with the same scopes. R then inserts its code. The trigger's
`academy_oauth_lock_consent` finds C2, which covers the scopes, and registers a
ledger row. R's code is valid and carries R's PKCE challenge, redirect URI and
session. issue-656 requirements.md:171-180 records this as an open G1b blocker.
The existing test R12d (tests/oauth-revocation-held.test.mjs:300-317) covers
only the narrower re-consent, which the scope check already catches. No test
covers a full-scope re-consent.

### Where the generation can be captured

`handleAuthRequest` (server/auth.mjs:367-388) is the single mount for
`/api/auth/*` (server/app.mjs:144). It already runs each request in a
request-scoped `AsyncLocalStorage` (`githubSignInScope`, :165, :387). That store
is visible to better-auth database hooks (used at :217-222 and :227-246). It runs
before better-auth resolves the session, reads the consent or calls any hook. So
it is the earliest point inside Academy's control, and the only one that covers
all four entry points.

### Tests and harness available

- `tests/helpers/oauth-hold.mjs`: a one-shot hold that pauses the first `pg`
  statement matching a regex before it is sent, so the held request holds no
  lock.
- `tests/helpers/oauth-db.mjs`: a throwaway database per file.
- `tests/helpers/mcp-oauth-flow.mjs`: synthetic clients, `authorize`,
  `authorizeWithConsent` and `token`.
- `tests/oauth-revocation-held.test.mjs` (R12 and R12c-e) and
  `tests/oauth-revocation-locks.test.mjs` (R22a-e, which uses a `test_hold`
  advisory-lock trigger).
- CI runs Postgres 17 (`.github/workflows/ci.yml:127`, `:201`); the image smoke
  test runs Postgres 16 (`:265`).

Deployed state checked:
- `mctl_get_service_config(labs, mctl-academy)`: imageTag `0.1.107`, host
  `academy.mctl.ai`, base-service, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: tag `0.1.107`, no
  `replicaCount` or autoscaling (chart default). Plain `env:` has only `APP_ENV`
  and `MCTL_ACADEMY_STATS_ADMINS`. No `ACADEMY_MCP`/`ACADEMY_MCP_AUTH` key appears
  anywhere in the file. Runtime env was not read, so "flag off in production" is
  inferred, not observed (see Open questions).
- `$MCTL_GITOPS_ROOT/infra-components/data/cnpg/shared/cluster.yaml:31`: shared
  CNPG cluster image `postgresql:17.11`. `pg_snapshot`, `pg_current_snapshot()`,
  `pg_current_xact_id()` and `pg_visible_in_snapshot()` exist from PostgreSQL 13.
- `agents-state/mctl-academy/proposals/issue-656-*/`: status `merged`. Its
  requirements were read for the residual text and Amendment 2.
- Not checked: the #634 G1b-B5 text and the #3120 GitOps amendment. `grep` found
  no "3120" under issue-634's proposal directory, so their exact wording was not
  read. This proposal assumes G1b-B5 is this residual, as #661 states.

## Proposed solution

**A per-pair revocation generation, and a per-request MVCC snapshot captured at
request entry, compared exactly by Postgres.** No timestamps are used.

### 1. Generation (database): `academy_oauth_pair_fence`

New migration `migrations/1755400000000_oauth-request-fence.mjs`:

```sql
CREATE TABLE academy_oauth_pair_fence (
  "userId"     text NOT NULL,
  "clientId"   text NOT NULL,
  revoked_xid  xid8,              -- null: never revoked
  PRIMARY KEY ("userId", "clientId")
);
```

- There are no foreign keys, on purpose. A FK would add KEY SHARE locks on `user`
  and `oauthClient` inside revocation, a new lock edge against account and client
  deletion. Instead, AFTER DELETE triggers on `user` and `oauthClient` delete the
  pair's fence rows. A leftover row is harmless: user ids are random and never
  reused, and the table is bounded by the number of pairs.
- `academy_oauth_consent_fenced()`: an AFTER INSERT, and AFTER UPDATE OF
  `"userId"`, `"clientId"` trigger on `oauthConsent`. It runs
  `INSERT ... ON CONFLICT DO NOTHING` for the NEW pair. Every pair that has ever
  had a consent therefore has a committed fence row. A code insert always finds a
  row to lock, so it can never miss an uncommitted revocation because the row did
  not exist yet.
- `academy_oauth_bump_pair(p_user, p_client)`:
  `UPDATE academy_oauth_pair_fence SET revoked_xid = pg_current_xact_id() WHERE ...`.
  It is called first in `academy_oauth_consent_deleted`. In
  `academy_oauth_consent_narrowed` it is called only when the pair changes. A
  scope-only narrowing does not bump (see below). This is an UPDATE of an existing
  row: it takes a row lock that a concurrent code insert's FOR SHARE waits for.
  `academy_oauth_revoke_pair` itself is unchanged.
- Backfill: under `LOCK TABLE "oauthConsent" IN SHARE ROW EXCLUSIVE MODE` with
  `lock_timeout = '5s'`, insert a fence row (`revoked_xid` null) for every
  distinct (userId, clientId) in `oauthConsent`. Unlike #656, the migration does
  not refuse to run when rows exist: backfilling is exact, because a null
  generation means "never revoked since the fence existed". Codes already stored
  carry no stamp and are not re-checked: the fence acts only on new code inserts,
  and existing codes stay governed by the #656 ledger.

### 2. Check (database): extend `academy_oauth_register_code`

`CREATE OR REPLACE FUNCTION academy_oauth_register_code()` with the #656 body plus:

```sql
-- inside the existing parse block (data_exception is caught, value never echoed)
snap := (v ->> 'academy_fence')::pg_snapshot;
...
IF u IS NULL OR c IS NULL OR s IS NULL OR snap IS NULL THEN RAISE ... 'incomplete value';
PERFORM academy_oauth_lock_consent(u, c, ...);              -- user, client, consent (unchanged)
SELECT revoked_xid INTO r FROM academy_oauth_pair_fence
 WHERE "userId" = u AND "clientId" = c FOR SHARE;           -- pair fence
IF NOT FOUND OR (r IS NOT NULL AND NOT pg_visible_in_snapshot(r, snap)) THEN
  RAISE EXCEPTION 'oauth grant revoked' USING ERRCODE = 'P0001';
END IF;
INSERT INTO academy_oauth_grant ...;                        -- ledger (unchanged)
```

The trigger's `WHEN` clause is unchanged, so non-code `verification` rows are
untouched.

### 3. Capture and stamp (application): `server/academy/oauth-fence.mjs` and `server/auth.mjs`

New pure module `server/academy/oauth-fence.mjs`. It has no better-auth import,
in the same style as `mcp-auth.mjs`, and exports:

- `FENCE_PATHS` and `needsFenceSnapshot(relPath)`: true for `/oauth2/authorize`,
  `/oauth2/consent`, `/oauth2/continue`, and prefixes `/callback/` and
  `/sign-in/`.
- `isAuthorizationCodeRow(data)`: the same identifier regex and value prefix as
  the trigger's `WHEN`.
- `stampFence(value, snapshot)`: checks that `snapshot` matches
  `^\d+:\d+:(\d+(,\d+)*)?$` and that `value` ends in `}`. It then replaces the
  final `}` with `,"academy_fence":"<snapshot>"}`. This is a string splice, not a
  `JSON.parse`/`stringify` round trip, so the provider's serialization (including
  the `\u0000` cases that R12c depends on) stays byte-identical.

In `server/auth.mjs`:

- A new `oauthFenceScope = new AsyncLocalStorage()`, separate from
  `githubSignInScope` so the GitHub login logic is untouched.
- `handleAuthRequest`: when `mcpAuth.config` is set and
  `needsFenceSnapshot(rel)` is true (with `rel` computed after the ZITADEL rewrite
  and the blocked-path rewrite), run
  `SELECT pg_current_snapshot()::text AS s` on `authPool` and run `auth.handler`
  inside `oauthFenceScope.run({ snapshot })`. On a query error, run with `{}`
  and log only the SQLSTATE.
- `databaseHooks.verification.create.before`, registered only when
  `mcpAuth.config` is set (so the flag-off fingerprint is unchanged). Non-code
  rows return `undefined`, unchanged. For a code row with no snapshot it throws
  `Error("authorization code outside a fenced request")`. Otherwise it returns
  `{ data: { ...data, value: stampFence(data.value, snapshot) } }`.

### Why this is exact

Let S be R's start snapshot and X a revocation of the pair.

- **X committed before S was taken.** Every later statement of R, on any pooled
  connection to the same primary, sees X's effects. R's consent read (:8899 or
  :254) is therefore post-revocation, and R is a fresh request.
  `pg_visible_in_snapshot(X, S)` is true, so the code is accepted.
- **X was in progress or not yet started when S was taken.** Then
  `pg_visible_in_snapshot(X, S)` is false. R may have read pre-revocation consent.
  At its code insert R takes FOR SHARE on the fence row. If X has not committed
  yet, R waits for it (X holds the row lock from its UPDATE), then reads X's
  committed `revoked_xid` and refuses. If X committed, R reads it directly and
  refuses. If X aborts, `revoked_xid` keeps its old value and the decision
  depends on that value alone.
- **Several revocations.** They serialize on the fence row lock, so the stored
  xid is the latest. If the latest is visible in S, every earlier one is too:
  it committed before the latest one, which committed before S.
- `xid8` carries the epoch, so there is no wraparound.
- `pg_current_xact_id()` inside a trigger returns the top-level xid, and that
  xid is what a snapshot lists.

A revocation that overlaps R only in time, after R's consent read, also refuses
R. That is a conservative false refusal: the learner retries, and the retry is a
fresh request.

### Why scope-only narrowing does not bump

The consent submission itself narrows the learner's own consent when they untick
a scope (:267-278 run `academy_oauth_consent_narrowed`). A bump there would make
every narrowing consent submission refuse its own code, which blocks genuinely
fresh authorization. A stale request whose scopes are no longer covered is
already refused by `academy_oauth_lock_consent`. That leaves a stale request that
is covered again, after a later fresh widening by the learner. Its scopes are
then all ones the learner has just granted to the same client, and it is bound
to that client's PKCE verifier. Listed as residual R2.

### Lock order and contention

The new order is **user, client, consent, pair fence, ledger, refresh, access,
code**.

- Code insert: KEY SHARE user and client, FOR SHARE consent, FOR SHARE fence,
  then ledger insert.
- Revocation: consent row lock (DELETE), then fence UPDATE in the AFTER trigger,
  then ledger, refresh and access deletes.
- Account and client deletion: their BEFORE DELETE triggers lock consents FOR
  UPDATE first (unchanged). The cascaded consent deletes then bump fence rows,
  and the new AFTER DELETE triggers delete fence rows last.
- No path takes a fence lock before a consent lock, so no new cycle is
  introduced. The R22 tests are extended to prove it (T7).

Contention is bounded: a code insert waits only on a revocation of the **same
pair**, for the remainder of that revocation's single transaction. Concurrent
code inserts of one pair take compatible FOR SHARE locks. The capture adds one
round trip per authorize, consent, continue, callback or sign-in request, and
only while the flag is on.

### Error surface

A refused code goes through the same path as #656: the trigger raises P0001, the
provider's `createVerificationValue` throws, and the request answers 500 with an
empty body. This matches R12d's assertions at
tests/oauth-revocation-held.test.mjs:313-315. No user id, code, value or
snapshot is logged.

## Alternatives

- **A. Advance a global sequence (`nextval`) at request start and stamp it on
  revocation.** Dropped. A revocation can draw its number before R starts but
  commit after R read the old consent, so a number-only comparison accepts a stale
  request. Fixing that needs commit-order knowledge, which is exactly what
  snapshot visibility gives.
- **B. Timestamps: `signedQueryIssuedAt` or session `createdAt` against the
  revocation time.** Dropped. The issue forbids relying on timestamps alone, clock
  skew between replicas and the database is unbounded, and the authorize path
  (:8707) carries no signed issuance time.
- **C. Run each code-issuing request in one REPEATABLE READ transaction**
  (better-auth `runWithTransaction`, `@better-auth/core/dist/context/transaction.mjs:70`).
  A concurrent revoke would then fail the request with 40001. This would also
  close stale consent resurrection. Dropped for now for three reasons. Whether
  the provider's `ctx.context.adapter` calls (:267-285) join that transaction was
  not proven against 1.7.29. It would hold a transaction, and for social
  callbacks a connection, across outbound HTTP to GitHub, Google or ZITADEL. And
  it changes the isolation of ordinary sign-in. Kept as the candidate if the owner
  wants the consent-row residual closed.
- **D. Patch or fork the provider to record the consent id in the code value.**
  Dropped: it modifies provider behaviour, has to be maintained across upgrades,
  and still needs a database check that the consent id is the same incarnation.

## Platform impact

- **Migration** `1755400000000_oauth-request-fence`: one new table, one backfill
  under a 5 s `lock_timeout`, and `CREATE OR REPLACE` of
  `academy_oauth_register_code`, `academy_oauth_consent_deleted` and
  `academy_oauth_consent_narrowed`. It adds the triggers
  `academy_oauth_consent_fenced` (`oauthConsent`) and
  `academy_oauth_pair_fence_gc` (`user`, `oauthClient`), and revokes on the new
  objects from `public` and `academy_readonly`. All of it runs in one transaction
  (node-pg-migrate). `down` restores the three #656 function bodies verbatim and
  drops the new triggers, functions and table.
- **Backward compatibility.** Flag off: no query, no hook, no behaviour change. The
  triggers fire only on OAuth tables, which stay empty with the flag off. Flag on:
  codes stored before the deploy carry no stamp and stay exchangeable, because
  only inserts are checked. During a rolling deploy, an old pod (no hook) that
  inserts a code after the migration ran is refused. This is fail-closed: an
  authorize answers 500 until the rollout finishes. The service runs the chart's
  default replica count and the flag is believed off in production, so the impact
  is nil there.
- **Resources:** one fence row per (user, client) pair that ever consented, and a
  snapshot string of tens of bytes in each code value. Codes expire in 600 s and
  are consumed on exchange. One extra short query on fence paths.
- **Residual risks (explicit):**
  - R1, stale consent resurrection: the consent row only. No code and no token
    result from it. See requirements Open questions; closable by Alternative C.
  - R2, a stale request revived by a fresh widening of a scope-only narrowing.
    Its scopes are fully covered by the learner's latest consent, and it is bound
    to the same client's PKCE verifier.
  - R3: the fence assumes `authPool` talks to a primary. A snapshot taken on a hot
    standby is not comparable with primary xids. Academy writes on this pool, so
    it is the primary today. The capture and the trigger must stay on the same
    cluster.
  - R4: a revocation that only overlaps a fresh request in time refuses that
    request. Retry succeeds. This is a false refusal, never a false acceptance.
  - R5: any future code-issuing path outside the capture set fails closed (500).
    It is never issued unfenced.
- **Review.** The migration and the hook need independent SQL and security review
  (claude-review plus one independent agent review pinned to the head SHA) before
  merge, under the repository's review gates. Approval of this proposal does not
  activate OAuth, release, merge, or change any other G1b blocker.
