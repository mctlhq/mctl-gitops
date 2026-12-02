# Design: issue-669-w1b-g1b-b6-bounded-oauth-grant-ledger-li

## Current state

Baseline: `mctlhq/mctl-academy` main `b6d28de209fdd5dac9c97779b6e2e2c63612d13c`
("Merge pull request #663"), package version 0.1.107. Provider code read from
the published npm tarballs `@better-auth/oauth-provider@1.7.29`
(`dist/authorize-BNRNu0Vn.mjs`) and `better-auth@1.7.29`
(`dist/db/internal-adapter.mjs`), the versions pinned in `package.json:42,47`.

### What the ledger and token tables store

| Table | Defined at | Written by | Removed today by |
|---|---|---|---|
| `academy_oauth_grant` (`code_id` PK, `userId`, `clientId`, `createdAt`) | `migrations/1755300000000_oauth-revocation.mjs:45-52` | `academy_oauth_register_code` BEFORE INSERT on `verification`, one row per issued code (`1755400000000_oauth-request-fence.mjs:235-271`, insert at :269) | `academy_oauth_revoke_pair` (:122-128 of 1755300000000), through the consent delete and narrow triggers (:130-151) and the connections route (`server/routes/account-connections.mjs:34-48`); FK cascade on user and client deletion. **No age-based removal.** |
| `verification` code rows (`identifier` = hashed code) | `migrations/1754607600000_better-auth-schema.mjs:81-93` | provider `redirectWithAuthorizationCode` (authorize-BNRNu0Vn.mjs:8929-8947), expiry `codeExpiresIn` default 600 s (:7367, :8932) | consumed at exchange (:2398); better-auth's throttled global sweep of expired rows, at most once per 60 s and only when `findVerificationValue` runs (internal-adapter.mjs:19, :835-850); `academy_oauth_grant_deleted` trigger (1755300000000:113-120) |
| `oauthRefreshToken` | `migrations/1755200000000_oauth-provider-schema.mjs:98-117` | exchange with `offline_access`; each rotation inserts a new row and marks the old one `revoked`/`rotatedAt` (authorize :1872-1894); `expiresAt = iat + refreshTokenExpiresIn` (:1845-1847), 2,592,000 s (`server/academy/mcp-auth.mjs:47`) | `invalidateRefreshFamily` on reuse (:1795-1826, called at :2538), revocation, user and client cascade. **A rotated or expired row is never deleted.** |
| `oauthAccessToken` | `1755200000000:121-137`; `refreshId` FK ON DELETE CASCADE (:131); `sessionId` FK changed to CASCADE by 1755300000000:172-183 | each exchange and each rotation; TTL 900 s (`mcp-auth.mjs:46`) | session deletion (cascade), refresh deletion (cascade), revocation, `invalidateRefreshFamily`. **An expired row is never deleted.** |
| `academy_oauth_pair_fence` | `1755400000000:64-72` | consent writes, revocation (`academy_oauth_fence_bump`) | account deletion only (:276-283). Must never be deleted by a cleanup job (`docs/mcp-oauth-request-fence.md:46-47`). One row per pair, so bounded by pairs. Out of scope. |

Existing indexes cover `userId`, `clientId`, `sessionId`, `authorizationCodeId`
and `refreshId` on the token tables (`1755200000000:162-176`), the pair and
client on the ledger (1755300000000:51-52), and `verification.identifier`
(better-auth schema :93). Nothing indexes `expiresAt` or ledger `createdAt`.

### Growth per event (derived from the code above; to be measured by task 7)

| Event | Rows added | Rows that remain forever today |
|---|---|---|
| Authorize refused by the fence (stale or no consent) | 0 (the trigger returns NULL or raises before the ledger insert, 1755400000000:259-263) | 0 |
| Authorize whose code is never exchanged | 1 verification + 1 ledger | 1 ledger. The verification row is removed by better-auth's sweep, which has no ledger trigger. |
| Exchange without `offline_access` | consumes the code; +1 access | 1 ledger + 1 access (expired after 900 s) |
| Exchange with `offline_access` | consumes the code; +1 refresh +1 access | 1 ledger + 1 refresh + 1 access |
| Each refresh rotation | +1 refresh +1 access; the old refresh is marked revoked | both, plus the old rotated row |
| Reuse of a rotated token (`refreshTokenReuseInterval` 0, :7371) | `invalidateRefreshFamily` deletes the pair's refresh rows and their access rows | 1 ledger row per code of the pair (orphans) |
| Sign-out (session deletion) | access rows of the session are deleted (cascade); refresh `sessionId` is set NULL | refresh chain (the `offline_access` decision, #634 G1b-B4) |

So without cleanup, an active family that refreshes every *r* seconds adds
2/*r* rows per second without bound. An abandoned authorize adds one ledger row
that is never removed. There is no retention today.

### Locking that a cleanup must respect

- Recorded lock order: user, client, pair advisory lock, consent, pair record,
  ledger, refresh rows, access rows, code row (`1755400000000:43-49`). The pair
  lock is `pg_advisory_xact_lock[_shared](1755400000, hashtext(user || chr(1) || client))`
  (`academy_oauth_lock_pair`, :79-89). It is shared for code and token inserts
  and exclusive for revocation and consent inserts.
- Token inserts (exchange and rotation) run `academy_oauth_token_requires_grant`,
  which locks the ledger row `FOR SHARE` after the shared pair lock and the
  consent (1755300000000:94-110 with the 1755400000000:101-111 body of
  `academy_oauth_lock_consent`). A missing ledger row makes the insert fail
  `oauth grant revoked`. That is fail-closed, but it would break a live
  exchange.
- The exchange consumes the code (:2398) and inserts tokens in separate adapter
  calls. Rotation marks the old row (`incrementOne`, :1879-1891) and inserts the
  new row (:1892-1894) separately. In both windows the ledger row exists with
  neither a code row nor a new token naming it.
- Known deadlocks (`docs/mcp-oauth-request-fence.md:135-148`, #666): case 1,
  PostgreSQL granting `KEY SHARE` on a parent row while a deletion holds it
  `FOR UPDATE`; case 2, sign-out against "anything that deletes a pair's
  refresh rows and then its access rows", depending on the foreign-key trigger
  order. #666 is open and asks for no fence SQL change without a reviewed
  amendment.
- Test technique for deterministic interleavings: a `test_hold()` trigger that
  blocks on an observer-held advisory lock at a chosen trigger point
  (`tests/oauth-fence-locks.test.mjs:38-46`). Throwaway databases come from
  `tests/helpers/oauth-db.mjs:22-53`.
- CI runs `npm run test:server` against `postgres:17-alpine` (`.github/workflows/ci.yml:127,183,201`). PostgreSQL 16 runs only the image smoke job (:255-275). No server test runs on 16 today.

### Scheduling surface

There is no scheduler, timer or cron anywhere in `server/` (a grep for
`setInterval`, `cron` and `schedule` finds nothing). The OAuth provider is
registered only when `mcpAuthConfig` is defined (`server/auth.mjs:99-109`,
`server/app.mjs:115-119,169`), and the database is initialised at boot by
`initDb()` (`server/app.mjs:95`, `server/db.mjs:32`) with node-pg-migrate.

### Deployed state checked

- `mctl_get_service_config(labs, mctl-academy)`: image tag `0.1.107`, host `academy.mctl.ai`, port 8080, `base-service`, `hasDatabase: true`.
- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `labs-mctl-academy` Synced and Healthy, updated 2026-12-02T00:02:56Z, image `0.1.107`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: image `0.1.107` pinned by digest; plain `env:` is only `APP_ENV`, `MCTL_ACADEMY_STATS_ADMINS`; resources 200m/256Mi requests, 500m/512Mi limits; **no `replicaCount` key**, so the replica count was not observed.
- `CHANGELOG.md:3-15`: 0.1.107 contains #656 (the ledger) but not #661/#663 (the request fence). Inferred, not observed in the database: production has migration 1755300000000 but not 1755400000000.
- Not observable: the secret-backed env (whether `ACADEMY_MCP`/`ACADEMY_MCP_AUTH` are set) and row counts in the production database. The issue states both flags are off and #656 required zero OAuth rows before release. No database read was performed, by design (synthetic data only).
- gitops `agents-state/mctl-academy/proposals/issue-656-.../design.md:428-430`: "Before real use a cleanup is needed; the rule that passed removes a row older than one day with no live refresh row, access row or code naming it."

## Proposed solution

### 1. Retention rules (what is dead, and why deleting it is safe)

| Class | Deletable when | Why safe |
|---|---|---|
| A. access row | `expiresAt < now() - TOKEN_GRACE` | An expired access token is already rejected. Introspection answers inactive either way. |
| R. refresh row (rotated or not) | `expiresAt < now() - TOKEN_GRACE` and no access row references it | The provider rejects an expired refresh token before its reuse check (:2501 before :2524), so reuse detection loses nothing. A live chain's head is unexpired by definition, so it is never selected. |
| G. ledger row | `createdAt < now() - GRANT_MIN_AGE`, and no refresh or access row names `code_id`, and no `verification` row with `identifier = code_id` has `expiresAt >= now() - TOKEN_GRACE` | No unexpired code means no exchange can start (`consumeVerificationValue` treats expired rows as invalid). No token means no rotation can name it. The age floor is far beyond the 600 s code TTL, which covers the window between consume and token insert. |
| C. expired code row | deleted only as a side effect of G, through the existing `academy_oauth_grant_deleted` trigger, after the sweep has locked it itself | Same as G. |

A live refresh chain therefore always keeps its head refresh row and its ledger
row. That follows from the selection rules, with no extra check needed.
`oauthConsent` and `academy_oauth_pair_fence` are never touched.

Proposed constants, frozen in a new `server/academy/oauth-ledger-sweep.mjs`:
`GRANT_MIN_AGE = 1 day`, `TOKEN_GRACE = 1 hour`, `PAIRS_PER_RUN = 100`,
`ROWS_PER_PAIR = 500`, `SWEEP_INTERVAL = 15 min` (with up to 20% jitter), and
per-pair `statement_timeout = 5s`. A unit test asserts
`GRANT_MIN_AGE > 600 s + TOKEN_GRACE` and `TOKEN_GRACE >= 0`.

### 2. Database function: a sweep that never waits

New migration `migrations/1755600000000_oauth-ledger-lifecycle.mjs`:

```sql
SET LOCAL lock_timeout = '5s';
CREATE INDEX "oauthAccessToken_expiresAt_idx"  ON "oauthAccessToken"  ("expiresAt");
CREATE INDEX "oauthRefreshToken_expiresAt_idx" ON "oauthRefreshToken" ("expiresAt");
CREATE INDEX academy_oauth_grant_createdAt_idx ON academy_oauth_grant ("createdAt");

-- Candidate pairs, bounded; no locks taken.
CREATE FUNCTION academy_oauth_sweep_candidates(p_grant_min_age interval, p_token_grace interval, p_limit int)
RETURNS TABLE ("userId" text, "clientId" text) ...
  -- UNION of: LIMITed expired access pairs (by expiresAt), LIMITed expired
  -- refresh pairs (by expiresAt), LIMITed old ledger rows with no token and
  -- no unexpired code (by createdAt); userId IS NOT NULL; LIMIT p_limit.

-- One pair; caller runs it in its own transaction.
CREATE FUNCTION academy_oauth_sweep_pair(p_user text, p_client text,
    p_grant_min_age interval, p_token_grace interval, p_row_limit int)
RETURNS TABLE (outcome text, access_deleted int, refresh_deleted int, grants_deleted int)
LANGUAGE plpgsql SET search_path = public, pg_temp AS $f$
BEGIN
  -- argument guard: min age >= 1 hour, grace >= 0, 1 <= row limit <= 10000; else RAISE
  -- 1-2. parents, NOWAIT (55P03 propagates; the caller counts "busy")
  PERFORM 1 FROM "user" WHERE id = p_user FOR KEY SHARE NOWAIT;          IF NOT FOUND -> 'gone'
  PERFORM 1 FROM "oauthClient" WHERE "clientId" = p_client FOR KEY SHARE NOWAIT; IF NOT FOUND -> 'gone'
  -- 3. the pair's existing advisory key, exclusive, without waiting
  IF NOT pg_try_advisory_xact_lock(1755400000, hashtext(p_user || chr(1) || p_client)) THEN
    RETURN QUERY SELECT 'busy', 0, 0, 0; RETURN;
  END IF;
  -- 4-7. lock candidates in the documented order, each FOR UPDATE SKIP LOCKED,
  --      LIMIT p_row_limit: ledger rows past min age -> refresh rows expired
  --      past grace -> access rows expired past grace -> expired code rows of
  --      the locked ledger rows.  Ids go into local arrays.
  -- 8. DELETE access rows WHERE id = ANY(locked_access)
  -- 9. DELETE refresh rows WHERE id = ANY(locked_refresh)
  --      AND NOT EXISTS (access row with refreshId = id)   -- no cascade wait
  -- 10. DELETE ledger rows WHERE code_id = ANY(locked_grants)
  --      AND NOT EXISTS (refresh/access row naming code_id)
  --      AND NOT EXISTS (verification row identifier = code_id
  --                      AND (expiresAt >= now() - grace OR NOT identifier = ANY(locked_codes)))
  --      -- the existing AFTER DELETE trigger removes the already-locked code row
  RETURN QUERY SELECT 'swept', ...;
END $f$;
REVOKE ALL ON FUNCTION academy_oauth_sweep_candidates(...), academy_oauth_sweep_pair(...) FROM public;
```

Each statement of a volatile plpgsql function in READ COMMITTED takes a new
snapshot. Steps 8 to 10 therefore see everything committed before the pair lock
was taken. They also see rows deleted by other transactions that have not yet
committed as still present. A row that someone else is deleting therefore keeps
its dependants in place, and nothing waits.

**Why this cannot deadlock (the central property).** A deadlock needs every
transaction in the cycle to be waiting. The sweep never waits on a lock:

- the parent rows use `NOWAIT`, and `55P03` skips the pair;
- the pair lock uses `pg_try_advisory_xact_lock`, and a busy pair is skipped;
- every ledger, token and code row is taken `FOR UPDATE SKIP LOCKED`;
- every row it deletes, including the rows reached by the `refreshId` cascade
  and by the `academy_oauth_grant_deleted` trigger, is a row it already holds,
  or a row that the `NOT EXISTS` guards prove absent.

The only waits that remain are on internal resources such as buffer pins,
which are not lock waits. Other transactions may wait *for* the sweep, but its
transaction is short and always ends. This holds whatever the foreign-key
trigger order of the deployed database is (#666), and whatever the PostgreSQL
`KEY SHARE` race does (known case 1). The sweep does not fix those cases. It
only stays out of them.

**Race outcomes, by construction:**

- *Exchange.* Before the pair lock, the shared pair lock of the token insert
  makes `pg_try_advisory_xact_lock` fail, so the pair is busy. Between consume
  and token insert, nothing holds the pair lock. The ledger row is younger than
  `GRANT_MIN_AGE`, because the code was unexpired at consume, so it is not
  selected. Even in the impossible case that it were, the token insert would
  fail closed with `oauth grant revoked`; no token is ever issued without a
  ledger row.
- *Rotation.* The old row is unexpired: a rotation of an expired row is
  rejected at :2501. So the old row and its ledger row are not selected, and the
  new insert finds its ledger row.
- *Revocation.* The exclusive pair lock (route, `account-connections.mjs:39`)
  makes the sweep skip the pair. If the sweep holds the pair first, the
  revocation waits for one short transaction. The sweep holds nothing the
  revocation already has. Revocation without the pair lock (consent-delete
  trigger from a bare `DELETE`, account or client deletion) may wait on rows the
  sweep locked. The sweep never waits back.
- *Code insert (authorize).* A new ledger row is younger than the age floor,
  and its insert holds the shared pair lock.

### 3. Application runner

New `server/academy/oauth-ledger-sweep.mjs`:

- `runLedgerSweep({ pool, now?, limits? })`: takes a dedicated client and tries
  a session-level run lease `pg_try_advisory_lock(1755500000, 0)`. If the lease
  is held, it returns `{ skipped: "lease" }`. Otherwise it reads the candidate
  pairs and runs, for each pair,
  `BEGIN; SET LOCAL statement_timeout = '5s'; SELECT * FROM academy_oauth_sweep_pair(...); COMMIT;`.
  It maps `55P03` to `busy`, maps `40P01`/`40001`/`57014` to `errors` (these
  should never occur; the tests assert zero), releases the lease in `finally`,
  and logs one count-only line `[oauth-sweep] pairs=.. access=.. refresh=.. grants=.. busy=.. gone=.. errors=..`.
- `startLedgerSweep({ pool, config })`: returns `undefined` and creates no timer
  when `config` (that is, `mcpAuthConfig`) is undefined. Otherwise it schedules
  `runLedgerSweep` on an unref'd `setTimeout` chain with jitter and never
  overlaps runs. It is called once from the boot path in `server/app.mjs`
  after `initDb()` (:95), inside the existing `mcpAuthConfig` gate, with
  `authPool`.
- `scripts/oauth-ledger-sweep.mjs`: an operator tool, dry run by default. It
  prints candidate counts only, and `--apply` runs one bounded sweep. It is not
  wired into CI deploys, and running it against production needs separate
  approval.

### 4. Documentation

Add a "Ledger lifecycle" section to `docs/mcp-oauth-request-fence.md` with the
retention table, the never-wait rule ("a cleanup job never waits on a pair
lock, a parent row or a token row"), the constants, how to read the log line,
the operator script, and a cross-reference to #666 stating that the sweep is
not a participant there. Rules for future writers: any new cleanup must use
`academy_oauth_sweep_pair`, and must never use a bare `DELETE` on the ledger.

### 5. Tests (detailed in tasks.md)

These are deterministic interleavings built with the `test_hold()` technique,
and growth or retention assertions on synthetic rows that have backdated
`createdAt`/`expiresAt`. They also cover the flag-off contract and migration
up/down/up. They run on PostgreSQL 17 (the existing job) and on PostgreSQL 16
(a new CI job). The "red without the fix" proof has two parts. (a) The
retention tests fail on current main, because no sweep exists and dead rows
remain. (b) The interleaving tests are parameterised over a reference *naive*
sweep, kept in the test file as the counter-example: one `DELETE ... WHERE NOT
EXISTS` statement that takes no pair lock and waits on row locks. The tests
assert that the naive sweep breaks at least one invariant: it deletes the
ledger row during an in-flight exchange with the age floor at its minimum, or
it blocks behind a held sign-out. The proposed function passes them all.

## Alternatives

1. **Naive periodic `DELETE ... WHERE NOT EXISTS` (or the #656 rule run as one
   statement).** Dropped. It waits on row locks held by sign-out, revocation and
   account deletion, so it becomes a new participant in the #666 and
   known-case-1 deadlocks. It can delete a ledger row between consume and token
   insert if the age floor is ever lowered. One unbounded statement also has
   no batch size.
2. **Mark-then-delete with a tombstone column, or `academy_oauth_lock_pair`
   (blocking) per pair.** Dropped. A blocking pair lock while holding parent
   `KEY SHARE` can join the known-case-1 cycle (deletion, then a token insert
   waiting on consent, then the sweep, then the deletion). A tombstone column
   changes the #656 tables and the fence SQL, which #666 forbids without an
   amendment, and buys nothing over `SKIP LOCKED`.
3. **Out-of-process scheduling (Kubernetes CronJob or `pg_cron`).** Dropped for
   now. Both need gitops or cluster changes outside the MCP-only deployment
   rule (`CLAUDE.md`, "Deployment"), and `pg_cron` needs an extension on the
   shared CNPG cluster. The in-process timer is gated by the same flag that
   creates the rows. The SQL function is scheduler-agnostic, so moving to a
   CronJob later changes only the caller.
4. **Shorter retention of rotated refresh rows, or deleting them right after
   rotation.** Dropped as the default. It weakens refresh-token reuse
   detection: a replayed old token would get `invalid_grant` without
   invalidating a stolen family. It is recorded as an open question for the
   owner.

## Platform impact

- **Migration.** `1755600000000_oauth-ledger-lifecycle.mjs` creates three
  indexes and two functions and revokes `EXECUTE` from `public`. It reads,
  changes and backfills no row. `CREATE INDEX` (not `CONCURRENTLY`, because
  node-pg-migrate runs in one transaction) takes a `SHARE` lock on the token
  tables and the ledger. These tables are expected empty with the flags off,
  as #656's release preflight requires, so the lock is momentary and bounded
  by `lock_timeout = '5s'`. If the lock times out, the boot fails and the
  restart retries, while the old pod keeps serving, as in #656. It runs at
  boot with the flags off, like every migration.
- **Down.** It drops the two functions and three indexes. Later images must
  keep the file, for the same reason given in
  `docs/mcp-oauth-request-fence.md:98-104`. An earlier image ignores the
  functions, so an application rollback needs no schema change.
- **Flags off.** No timer, no query, no route, no log line. Existing flag-off
  suites (`tests/academy-flag-off.test.mjs`, `tests/oauth-fence-off.test.mjs`,
  `tests/oauth-revocation-flag-off.test.mjs`) stay unchanged, and a new
  assertion checks that `startLedgerSweep` creates no timer.
- **Flags on (future, separately approved).** One run every ~15 min, up to 100
  short pair transactions of at most 4 bounded statements each, on `authPool`.
  It uses one extra pooled connection for the run lease while a run is active.
  CPU and memory are negligible next to the 200m/256Mi requests. The indexed
  candidate query is bounded by `LIMIT`. The ledger arm's `NOT EXISTS` scan
  grows with the number of live families older than one day (see residual
  risks).
- **Steady state with the sweep.** Per active family refreshing every *r*
  seconds: about (2,592,000 + 3,600) / *r* refresh rows (rotated rows kept to
  expiry) and about (900 + 3,600) / *r* access rows. Abandoned authorizes are
  kept for at most about 1 day plus one sweep interval. Without the sweep,
  growth is linear and unbounded. Absolute sizes come from task 7, and none are
  claimed here.
- **Privacy.** It reduces retained token hashes. Logs contain counts only.

### Residual risks

1. **Busy-pair starvation.** A pair whose lock is always held is skipped every
   run, so its dead rows wait. Only an active pair can be that busy, and its
   rows are bounded by the retention rules once it goes quiet. The `busy`
   count is logged.
2. **Ledger-arm scan cost.** `academy_oauth_sweep_candidates` checks
   `NOT EXISTS` for old ledger rows that still have live tokens, which costs
   O(live families). This is acceptable at pre-release scale. Task 7 measures
   it, and a keyset cursor is the follow-up if needed.
3. **Provider coupling.** Safety relies on four 1.7.29 facts: expiry is checked
   before reuse (:2501, :2524), `consumeVerificationValue` rejects expired
   rows, codes expire after 600 s, and rotation never extends an expired row.
   An upgrade must re-verify them. Task 1 pins them in the migration header,
   and the full-flow test catches a change in the first.
4. **Rotated-row retention of about 30 days** is deliberate (open question).
5. **Not covered:** a direct SQL `UPDATE` of `expiresAt` or `createdAt` by an
   operator, which is already "not guarded" per #656 design.md, and the #666
   and known-case-1 deadlocks between *other* operations, which stay as they
   are.
6. **Hash collisions on the pair advisory key** (`hashtext`) only cause a
   spurious `busy`, never a wrong deletion.

## Amendment 2026-12-02 (independent review, mctlhq/mctl-academy#669 comment 7330292184)

Binding for the implementer; text-only change to this proposal.

1. **Migration timestamp.** The migration file is named
   `migrations/1755600000000_oauth-ledger-lifecycle.mjs`. `1755500000000` is taken by
   the #667 work (`1755500000000_attempts-user-question-latest-index.mjs`, confirmed
   by its owner). Rule at implementation time: use the next free timestamp after the
   highest one on main, never below `1755600000000`, and rebase when main moves.
   node-pg-migrate refuses a pending migration that sorts before an applied one, so
   this migration must not be merged or released before the #667 migration has
   landed, or the order check fails at boot. A test fails when two files under
   `migrations/` share a timestamp prefix or when the names are not strictly sorted.
2. **Flag-off effects and release gate.** The three `CREATE INDEX` statements take a
   write-blocking lock on the token tables, and the functions are created whatever
   `ACADEMY_MCP_AUTH` says (as the #663 triggers are). Release prerequisites, to be
   checked read-only immediately before any release, with its own owner GO:
   zero rows in `oauthConsent`, `oauthAccessToken` and `oauthRefreshToken`;
   `has_function_privilege(<app role>, 'pg_control_system()', 'execute')`; migration
   up, down, up on PostgreSQL 17.11 and 16 with a non-superuser owner role; and the
   interplay with any change of `singleTransaction` in the #667 work. Observed on
   2026-12-02 (release 0.1.108 live, PG 17.11): the three tables hold 0 rows, the
   application role is the table owner and has the privilege, one pod runs.
3. **Pair key from one source.** The sweep derives the pair advisory key exactly as
   `academy_oauth_lock_pair` does (`1755400000`, `hashtext(user || chr(1) || client)`).
   A test holds the key through `academy_oauth_lock_pair` in one session and asserts
   the sweep reports `busy` for that pair in another, so a later change to either side
   breaks a test.
4. **Connection assumption.** The run lease is a session-level advisory lock and is
   valid only on a direct connection to PostgreSQL. State the assumption in
   `docs/mcp-oauth-request-fence.md`; release in `finally` is covered by T13.
5. **Deployed state (updated).** The earlier "not observable" notes are superseded by
   the 2026-12-02 read-only check above; secret-backed flag values are still not read,
   and `/mcp`, `/mcp/me`, PRM and AS metadata answer 404 publicly.
