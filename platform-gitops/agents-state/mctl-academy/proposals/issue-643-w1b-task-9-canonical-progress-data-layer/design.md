# Design: issue-643-w1b-task-9-canonical-progress-data-layer

## Current state

- `server/db.mjs`
  - A module-level `pool` (`pg.Pool`) is set by `initDb()`. `initDb()` throws
    when `DATABASE_URL` is unset, in every environment. It sets `pool = null`
    (the memory fallback) only when the migration fails outside production.
    The memory fallback is therefore reachable in exactly two ways: that failed
    migration, or a process that imports `server/db.mjs` without calling
    `initDb()`. The second is how a test can reach it.
  - `memAttempts` is a plain array. `recordUserAttempt` pushes
    `{ id: randomUUID(), userId, questionId, domain, correct, attemptedAt: new Date().toISOString() }`.
  - `getUserAttempts(userId)` (around line 162):
    - Postgres: `SELECT DISTINCT ON (question_id) question_id, domain, correct, attempted_at FROM attempts WHERE user_id = $1 ORDER BY question_id, attempted_at DESC;`.
      No tie-break, so the row picked on equal `attempted_at` is unspecified.
    - Memory: filters by user and does `map.set(questionId, a)` in insertion
      order. The last inserted row wins, whatever its timestamp, which already
      disagrees with Postgres for rows inserted out of time order.
  - No function returns a learner's full log.
- `migrations/1754596800000_initial-schema.mjs`: `attempts.id` is
  `uuid DEFAULT gen_random_uuid()` (v4, random, **not** insertion order).
  `attempted_at` is `timestamptz NOT NULL DEFAULT now()`, so it has
  microsecond precision and is the transaction start time. Later migrations
  changed `user_id` to text (better-auth) and added then dropped `course_id`.
  Neither touches `id` or `attempted_at`.
- `server/routes/attempts.mjs`: `GET /api/attempts` returns
  `getUserAttempts(user.id).map(serializeAttempt)`. `POST` grades on the server
  and calls `recordUserAttempt` once per request. node-pg turns `attempted_at`
  into a JS `Date`, which keeps only millisecond precision.
- `shared/progress.mjs`: `latestPerQuestion` keeps one row per question,
  replacing it when `new Date(a.attemptedAt) >= existing`. On equal timestamps
  the later item in the input wins. `calculateProgressStats(bundle, attempts,
  domainTitles)` counts only attempts whose `questionId` is in `bundle`. The
  JSDoc has no `@returns`, and `const domainProgress = []` is untyped.
- `shared/progress.d.mts`: hand-written `DomainProgress`, `OverallProgress`
  and the two function signatures.
- `scripts/check-shared-types.mjs`: emits declarations from
  `shared/progress.mjs` with `tsc --allowJs --declaration` and no
  `--strict`/`--noImplicitAny`. It then checks each export with
  `Eq<A,B> = [A] extends [B] ? [B] extends [A] ...` under `--strict`. With
  implicit any, the emitted return type carries `domainProgress: any[]`.
  `any[]` is mutually assignable with `DomainProgress[]`, so any field change
  in `DomainProgress` stays green. This is the #639 P3.
- `tests/attempts.test.mjs` and `tests/progress-shared.test.mjs` are in the
  `test:server` list in `package.json`. `tests/helpers/auth-test-helper.mjs`
  `authedCookie()` inserts a user and session through `authPool` and returns
  only the cookie (the user id stays internal). CI (`.github/workflows/ci.yml`)
  runs the suites against a Postgres service on `localhost:5432`. Node `>=22`
  (`package.json` `engines`).
- `client/src/services/progressStore.ts` backfills by sending one
  `POST /api/attempts` per row. The server stamps `now()`, so client clocks
  never reach `attempted_at`.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: tenant `labs`.
  Image `ghcr.io/mctlhq/mctl-academy:0.1.102` pinned by digest. Hosts
  `academy.mctl.ai` and `labs-mctl-academy.mctl.ai`. `env` holds only
  `APP_ENV: production` and `MCTL_ACADEMY_STATS_ADMINS`. DB credentials come
  from Vault `teams/labs/mctl-academy/database`. No `ACADEMY_MCP` or
  `ACADEMY_MCP_AUTH` is set, which matches the constraint that they stay unset.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-academy/proposals/issue-637-.../design.md`
  items 7-8 and `tasks.md` (task 9 row) confirm the intended
  `getUserAttemptLog` and tie-break semantics. The original T12-T14 text sits
  at gitops commit `fb7ca4e04`, which is **not available**: the checkout is
  shallow and `git show` fails. See Open questions.
- Production `attempts` data (the actual tie count and stored precision):
  **not observed**. The read-only mctl tools cannot run SQL, and I made no
  service log or status call because none bears on query order. The
  plausibility statement below is reasoned from the schema and code, not
  measured.

Prod plausibility of ties: `attempted_at` is `timestamptz` with microsecond
precision, set by `now()` in the single-statement transaction of each `POST`.
An exact tie needs two `POST /api/attempts` for the same learner and question
to start their transactions in the same microsecond. That is not reachable by
a human answering, and very unlikely even under the client's parallel backfill.
Expected production impact: zero rows today. A tie that does occur would
previously have resolved arbitrarily and now resolves to the greater `id`.

## Proposed solution

### 1. `server/db.mjs`

- **Shared comparator.** Add an internal `compareAttemptLogOrder(a, b)`:
  - first by `new Date(attemptedAt).getTime()` ascending;
  - then by `id` with plain string comparison (`<`/`>`), ascending.

  Postgres orders `uuid` by its 16 bytes. For a lowercase canonical uuid, that
  equals lexical order of the hex string, which is what both `gen_random_uuid()`
  and `crypto.randomUUID()` produce. A Postgres test asserts this equivalence on
  fixed ids (T4).
- **`getUserAttemptLog(userId)`** (new export). The Postgres query:
  `SELECT id, question_id, domain, correct, attempted_at FROM attempts WHERE user_id = $1 ORDER BY attempted_at ASC, id ASC;`
  maps each row to `{ id, questionId, domain, correct, attemptedAt }`, the
  same mapping as `recordUserAttempt`. The memory version is
  `memAttempts.filter(a => a.userId === userId).map(copy).sort(compareAttemptLogOrder)`.
  It returns copies, so a caller cannot mutate the store. A JSDoc comment
  states that the function is read-only and is the canonical input for
  `shared/progress.mjs`.
- **`getUserAttempts(userId)`**:
  - Postgres: `ORDER BY question_id, attempted_at DESC, id DESC`. The select
    list, mapping and response shape do not change.
  - Memory: walk the user's rows and keep, per question, the row with the
    greatest `compareAttemptLogOrder`. This replaces the insertion-order
    `map.set`.
  - The output order of the memory store is aligned to Postgres (by
    `questionId`, using code-unit order). It has no consumer today. Postgres
    sorts `question_id` by collation, but `DISTINCT ON` output order is not part
    of the REST contract, and tests compare by `questionId` lookup, not by
    position.
  - Update the comment in `shared/progress.mjs` that mirrors the server rule to
    `... ORDER BY attempted_at DESC, id DESC`, with one sentence explaining why
    the projection picks the same row: the log is ordered `id ASC`, and with
    `>=` the last input row wins.

Why the two paths agree: `getUserAttemptLog` is sorted by the full key at
database precision. `latestPerQuestion` keeps the last of the rows whose
`attemptedAt` is greatest at millisecond precision. Within one question, that
last row is the one with the greatest `(attempted_at µs, id)`, which is exactly
the row `DISTINCT ON ... attempted_at DESC, id DESC` picks. This holds even when
two rows differ only below the millisecond, because the input order already
encodes that difference (T3).

### 2. `shared/progress.mjs` + `scripts/check-shared-types.mjs` (#639 P3)

- In `shared/progress.mjs`, add JSDoc `@typedef` blocks `DomainProgress` and
  `OverallProgress`, written out field by field (not imported from
  `progress.d.mts`, which would make the check vacuous). Then:
  - annotate `const domainProgress` with `/** @type {DomainProgress[]} */`;
  - add `@returns {OverallProgress}` to `calculateProgressStats`.

  Typedefs are type-only, so the `keyof typeof Impl` export-name comparison is
  unaffected.
- In `scripts/check-shared-types.mjs`, after the emit, read the emitted
  `progress.d.mts` and fail if it contains the type `any`. The check matches
  `/\bany\b/` after stripping comments, and the error names the line.
  - This guard makes "`@returns` removed -> red" true. Without it, the
    inferred `any[]` passes `Eq`.
  - The existing `Eq` check then makes "`DomainProgress` field changed on
    either side -> red" true.
  - Keep `--strict` off for the emit step. Turning on `--noImplicitAny` there
    would make an un-annotated return infer a correct structural type, which is
    green and defeats the "`@returns` removed -> red" proof the issue asks for.
    The `any` guard already covers what `noImplicitAny` would catch in the
    emitted surface.

### 3. Tests

The memory store and Postgres cannot share one process cleanly: `pool` is
module state, and `app.mjs` calls `initDb()` at import. So the cases live in one
helper and two thin test files run them:

- `tests/helpers/attempt-log-cases.mjs` exports
  `attemptLogCases({ store, seed, getUserAttempts, getUserAttemptLog, restAttempts })`.
  It registers `node:test` cases (T1-T7) against an injected seeding function:
  - `seed(userId, rows)` inserts rows with explicit
    `{ id?, questionId, domain, correct, attemptedAt }`;
  - `restAttempts` is optional, the route-level reader.
- `tests/attempt-log.test.mjs` (Postgres): imports `server/app.mjs` (which runs
  `initDb()` against CI Postgres) and the db functions.
  - `seed` runs `INSERT ... (id, user_id, question_id, domain, correct, attempted_at)`
    with explicit values through `authPool`. `authPool` is already exported
    from `server/auth.mjs` and used by the auth helper, and the DB is the same.
  - `restAttempts` calls `GET /api/attempts` with a cookie.
  - The test needs the user id, so add `authedUser({ githubLogin })` to
    `tests/helpers/auth-test-helper.mjs`. It returns `{ cookie, userId }`, and
    `authedCookie` becomes a wrapper around it.
- `tests/attempt-log-memory.test.mjs` (memory): imports only `server/db.mjs`
  and never calls `initDb()`, so `pool` stays `null`.
  - `seed` calls `recordUserAttempt` under `mock.timers.enable({ apis: ["Date"], now })`
    from `node:test` (Node 22) to force equal or chosen `attemptedAt`. Ids stay
    `randomUUID()`.
  - `restAttempts` is absent, because auth needs Postgres. The REST half is
    covered by `getUserAttempts`, the exact function the route returns.
  - The test asserts a stated precondition: with 20 tied rows per question
    across 5 questions, insertion order differs from id order for at least one
    question. Otherwise the run fails loudly as non-discriminating instead of
    passing vacuously. The chance of a non-discriminating draw is about
    (1/20)^5.
- Both files are appended to `test:server` in `package.json`. #642 also edits
  this list; whichever PR lands second rebases.

## Alternatives

1. **Order by `attempted_at` only and make `latestPerQuestion` strict (`>`).**
   This picks the first input row on ties, but the input order on ties would
   still be unspecified on Postgres. It also changes the documented shared tie
   rule that the client relies on. Dropped.
2. **Add a monotonic `seq bigserial` column as the tie-break.** This gives true
   insertion order, but it needs a migration and a backfill with no meaningful
   order for existing rows, and the issue forbids migrations. Dropped. `id` is
   deterministic, which is all the issue asks for. Insertion-order semantics on
   a microsecond tie have no product meaning.
3. **Fix #639 P3 by emitting with `--noImplicitAny`/`--strict` instead of
   `@returns`.** This catches implicit any, but it lets an un-annotated return
   infer a correct type, so "`@returns` removed" would stay green and the
   requested revert matrix could not be shown. It may also surface unrelated
   emit errors. Dropped in favour of `@typedef` + `@returns` + the `any` guard.
4. **A test-only id generator hook in `server/db.mjs` for deterministic memory
   ids.** This adds a production seam for a test-quality concern that the
   asserted precondition already covers. Not proposed.

## Platform impact

- **Migrations:** none. **Schema:** unchanged. **Write paths:**
  `recordUserAttempt`, `deleteUserAttempts` and votes/reports are unchanged.
- **API:** the `GET /api/attempts` shape is unchanged. The only observable
  change is that an exact `attempted_at` tie now resolves to the greater `id`
  instead of arbitrarily. Expected production frequency is zero (see Current
  state).
- **Performance:** adding `id DESC` to the `DISTINCT ON` sort costs nothing
  measurable at per-user row counts. `getUserAttemptLog` has no production
  caller yet. There is no new index; one is a task-10 decision, measured first.
- **MCP/OAuth/flags:** untouched. `ACADEMY_MCP` / `ACADEMY_MCP_AUTH` stay
  unset in `labs` (`values.yaml` checked).
- **Release coupling / readiness note:** the tie-break ships with the next
  release-please tag (after `0.1.102`). Readiness:
  - no data migration;
  - no config change;
  - rollback is an image revert;
  - optional before release: the operator runs the duplicate-timestamp count
    in requirements.md Open questions to confirm zero affected rows.
- **Risks:**
  - The `any` guard trips on a future legitimate `any` in `shared/`. Mitigation:
    the error names the line, and the fix is an explicit type, which is the
    point.
  - Memory-test randomness. Mitigation: the asserted discriminating
    precondition.
  - A `test:server` merge conflict with #642. Mitigation: rebase the second PR.
