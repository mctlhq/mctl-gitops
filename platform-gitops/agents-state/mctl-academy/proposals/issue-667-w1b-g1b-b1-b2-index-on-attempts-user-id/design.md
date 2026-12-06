# Design: issue-667-w1b-g1b-b1-b2-index-on-attempts-user-id

## Current state

### Schema of `attempts` on `main` (merge b6d28de, image 0.1.107)

- `migrations/1754596800000_initial-schema.mjs` creates `attempts(id uuid PK
  default gen_random_uuid(), user_id, question_id varchar(255) NOT NULL, domain
  varchar(255) NOT NULL, correct boolean NOT NULL, attempted_at timestamptz NOT
  NULL default now())`. No secondary index.
- `migrations/1754607600000_better-auth-schema.mjs` changes `user_id` to `text`
  and adds `attempts_user_id_fkey` referencing `"user"(id) ON DELETE CASCADE`.
  PostgreSQL does not index the referencing side of a foreign key
  automatically.
- `migrations/1754700000000_multicourse_schema.mjs` creates
  `attempts_user_course_question_idx (user_id, course_id, question_id)`.
- `migrations/1754800000000_drop_attempt_course_id.mjs` **drops that index**
  together with `course_id`. The issue's premise that this index exists is
  outdated: on `main`, `attempts` has only `attempts_pkey`.
- `migrations/1755100000000_academy_readonly_role.mjs` grants
  `SELECT (domain, correct, attempted_at)` to `academy_readonly`. Adding an
  index needs no grant change.
- Migrations `1755000000000` to `1755400000000` (votes, readonly role, OAuth
  provider, revocation, fence) do not touch `attempts` indexes.

### Learner-scoped statements on `attempts` (`server/db.mjs`)

| Function | SQL | Caller |
|---|---|---|
| `getUserAttempts` | `SELECT DISTINCT ON (question_id) question_id, domain, correct, attempted_at FROM attempts WHERE user_id=$1 ORDER BY question_id, attempted_at DESC, id DESC` | GET /api/attempts (`server/routes/attempts.mjs`), so the web dashboard via `client/src/services/progressStore.ts` `syncFromServer` |
| `getUserAttemptLog` | `SELECT id, question_id, domain, correct, attempted_at FROM attempts WHERE user_id=$1 ORDER BY attempted_at ASC, id ASC` | `academy_get_progress` (`server/academy/progress-tool.mjs`, wired in `server/app.mjs` through `mountPersonalMcp`) |
| `deleteUserAttempts` | `DELETE FROM attempts WHERE user_id=$1` | DELETE /api/attempts ("Clear history") |
| (FK cascade) | implicit `DELETE ... WHERE user_id=$1` | DELETE /api/account (`server/routes/account.mjs`, `DELETE FROM "user"`) |

With no index, all four are sequential scans of the whole table. The
`getUserAttempts` and `getUserAttemptLog` reads also sort the learner's rows.

### How progress is computed

- `shared/progress.mjs` is the single projection. `latestPerQuestion` keeps,
  per `questionId`, the last row by `attemptedAt` with `>=`, so on a timestamp
  tie the later input row wins. `calculateProgressStats(bundle, attempts,
  domainTitles)` walks the course scope (`bundle`): attempts outside it never
  count, which gives per-course isolation and the exclusion of retired or
  unknown questions. It returns accuracy, solved percentage, unseen and
  mistakes overall and per domain.
- The MCP tool: `registerProgressTool` does identity from
  `authInfo.extra.userId`, then `catalog.progressScope(courseId)`, then
  `getUserAttemptLog(userId)` (the whole history), then `validLog`, then
  `calculateProgressStats(scope.questions, log, scope.domainTitles)`.
  `progressScope` (`server/academy/catalog.mjs`) contains only eligible bundle
  questions of that course.
- The web: GET /api/attempts returns already-latest rows. The client merges
  them into its local log and calls the same `calculateProgressStats`
  (re-exported through `progressStore.ts`).
- Parity: `tests/fixtures/progress-parity.json` drives both the server test
  "T14" in `tests/academy-mcp-progress.test.mjs` and
  `client/src/services/__tests__/progressParity.test.ts`. The `tretired` test
  covers retired and unknown questions. `T-bounds` measures a 10,000-row learner:
  the response size is constant, but `getUserAttemptLog` returns all 10,000
  rows. That read is the #654 finding.
- The in-memory store (`memAttempts`) mirrors the SQL order with
  `compareAttemptLogOrder` (instant, then `id` string order).
  `tests/helpers/attempt-log-cases.mjs` runs the same cases against both stores
  (`attempt-log.test.mjs`, `attempt-log-memory.test.mjs`).

### Migration runner

`server/db.mjs` `initDb()` and `scripts/migrate.mjs` both call node-pg-migrate
`runner` with `singleTransaction: true` and `advisoryLockMode: "wait"`.
Migrations run at pod boot, and other pods wait on the advisory lock.
`CREATE INDEX CONCURRENTLY` is illegal inside a transaction block, so with
today's runner configuration a plain `pgm.createIndex` would take a `SHARE`
lock and block every `INSERT` into `attempts` for the whole build.

### CI databases

`.github/workflows/ci.yml` runs server tests against `postgres:17-alpine`, and
the image smoke test (`scripts/ci-image-smoke.sh`) against `postgres:16-alpine`.
`e2e.yml` uses 17. Both target majors in the issue are already present in CI.

### Deployed state checked

- `mctl_get_service_status(team=labs, service=mctl-academy)`: ArgoCD app
  `labs-mctl-academy`, Healthy and Synced, image tag `0.1.107`, host
  `academy.mctl.ai`, port 8080, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: image
  `ghcr.io/mctlhq/mctl-academy:0.1.107` pinned by digest. Resources: requests
  200m CPU and 256Mi, limits 500m and 512Mi. `env` holds only `APP_ENV` and
  `MCTL_ACADEMY_STATS_ADMINS`, so `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` are not
  set (off) in production. DB credentials come from
  `teams/labs/mctl-academy/database` through `labs-mctl-academy-db-creds`.
  The replica count is not set in this file (chart default; not observed).
- **Not observed:** the PostgreSQL major version of the shared CNPG cluster;
  the actual production index list on `attempts`; the row count and
  per-learner distribution; the server settings (`maintenance_work_mem`,
  `statement_timeout`). This run has no read-only SQL access. See Open
  questions.

## Proposed solution

Two independent changes, shipped in one PR or two (B1 first). B2 depends on B1
for its performance, not for its correctness.

### B1: one covering index, built concurrently

New migration `migrations/1755500000000_attempts-user-question-latest-index.mjs`:

```js
export const shorthands = undefined;

const NAME = "attempts_user_question_latest_idx";

export async function up(pgm) {
  pgm.noTransaction();
  pgm.sql(`SET lock_timeout = '5s';`);
  // A failed CONCURRENTLY build leaves an INVALID index under this name, and
  // IF NOT EXISTS would then skip it. Drop an invalid leftover first; this
  // must be a top-level statement (DROP INDEX CONCURRENTLY cannot run in DO).
  const { rows } = await pgm.db.query(
    `SELECT i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid
      WHERE c.relname = $1`, [NAME]);
  if (rows.length === 1 && !rows[0].indisvalid) {
    pgm.sql(`DROP INDEX CONCURRENTLY IF EXISTS ${NAME};`);
  }
  pgm.sql(`CREATE INDEX CONCURRENTLY IF NOT EXISTS ${NAME}
           ON attempts (user_id, question_id, attempted_at DESC, id DESC)
           INCLUDE (correct, domain);`);
  pgm.sql(`RESET lock_timeout;`);
}

export function down(pgm) {
  pgm.noTransaction();
  pgm.sql(`DROP INDEX CONCURRENTLY IF EXISTS attempts_user_question_latest_idx;`);
}
```

The snippet is illustrative. Task 1 confirms that node-pg-migrate 9 supports
an `async up` with `pgm.db.query` and `noTransaction()` in this runner
configuration. It also confirms the `lock_timeout` value: 5s is a starting
point, not a measured figure.

Why this key: `(user_id, question_id, attempted_at DESC, id DESC)` is exactly
the `PARTITION`/`ORDER` of the latest-attempt rule, so:

- `getUserAttempts`' `DISTINCT ON (question_id) ... ORDER BY question_id,
  attempted_at DESC, id DESC` becomes an index(-only) scan in output order with
  no sort.
- The per-question "latest attempt" lookup in B2 becomes one index descent
  with `LIMIT 1`.
- `DELETE ... WHERE user_id=$1` and the FK cascade from `"user"` use the
  leading column.
- `INCLUDE (correct, domain)` lets the reads be index-only scans. `attempts` is
  append-only apart from learner erasure, so the visibility map stays mostly
  set after autovacuum.

`getUserAttemptLog` (`ORDER BY attempted_at, id` for a single user) can also
use the leading column and then sorts only that learner's rows. After B2 it no
longer has a production caller on the hot path, but it stays: it is the
canonical-log contract that `tests/helpers/attempt-log-cases.mjs` asserts.

Runner compatibility. `CREATE INDEX CONCURRENTLY` needs the migration outside
a transaction. Task 1 verifies, against node-pg-migrate 9 in CI on PG16 and
PG17, whether a `noTransaction()` migration runs under `singleTransaction:
true`. The decision:

1. If the library allows it, nothing else changes.
2. If it refuses, set `singleTransaction: false` in both `server/db.mjs` and
   `scripts/migrate.mjs`. Every other migration still runs in its own
   transaction by default, and only this one runs outside one. The change
   affects atomicity across a batch of pending migrations, not within one. The
   PR must say so, and must show that all existing migration tests
   (`oauth-migration*.test.mjs`, `oauth-revocation-migration.test.mjs`,
   `oauth-fence-migration.test.mjs`) stay green. Those tests cover migration
   mechanics only and touch no OAuth code.

Boot behaviour. The build runs at the boot of the first pod. Other pods wait
on the advisory lock, as they do today. Throughout the build,
`INSERT`/`SELECT`/`DELETE` on `attempts` keep working (`SHARE UPDATE
EXCLUSIVE` lock). The concurrent build does wait for transactions already
open on the table before it starts. `lock_timeout` bounds that wait: if a long
transaction holds the table, the migration fails fast. In production that is
fatal to boot by design (`initDb` throws), the old ReplicaSet keeps serving,
and a retry succeeds once the table is quiet.

### B2: bounded, scope-restricted latest-per-question read for the MCP tool

New function in `server/db.mjs`:

```js
/**
 * The latest attempt (attempted_at DESC, id DESC) for each of `questionIds`
 * that this learner has answered: at most questionIds.length rows, each one
 * index descent on attempts_user_question_latest_idx. Same rule as
 * getUserAttempts, restricted to a scope.
 */
export async function getUserLatestAttemptsIn(userId, questionIds) {
  if (pool) {
    const res = await pool.query(
      `SELECT q.question_id, a.domain, a.correct, a.attempted_at
         FROM unnest($2::text[]) AS q(question_id)
         CROSS JOIN LATERAL (
           SELECT domain, correct, attempted_at
             FROM attempts
            WHERE user_id = $1 AND question_id = q.question_id
            ORDER BY attempted_at DESC, id DESC
            LIMIT 1) a
        ORDER BY q.question_id;`,
      [userId, questionIds],
    );
    return res.rows.map(r => ({ questionId: r.question_id, domain: r.domain,
                                correct: r.correct, attemptedAt: r.attempted_at }));
  }
  // memory store: getUserAttempts(userId) filtered to the scope set
}
```

`progress-tool.mjs` changes its dependency from `getUserAttemptLog(userId)` to
`getUserLatestAttemptsIn(userId, scope.questions.map(q => q.id))` (renamed in
deps and in `mcp-me.mjs`/`app.mjs` wiring). The rest of the handler is
unchanged: identity, scope, read, `validLog`, `calculateProgressStats`,
typed errors.

Why the results cannot change:

- `calculateProgressStats` first applies `latestPerQuestion`. On input that
  already has one row per question, that is the identity. The rows chosen are
  the ones `latestPerQuestion` would choose from the full log: the full log is
  ordered `attempted_at ASC, id ASC` and the last row wins with `>=`, while
  the new query picks `attempted_at DESC, id DESC LIMIT 1`. That is the same
  row, including the microsecond and `id` tie-break, because the comparison is
  done in PostgreSQL in both cases.
- Attempts on questions outside `scope.questions` (other courses, retired or
  unknown ids) are never counted by `calculateProgressStats`. Not reading them
  changes nothing.
- Each duplicate-free scope id yields at most one row. Domain and correctness
  come from the stored row, exactly as today.

Cost: at most |scope| index descents (|scope| is a course's eligible question
count, in the hundreds), independent of the learner's attempt count. Without
B1 the query is still correct but slow (a scan per scope id). That is why B1
must ship first or in the same release.

The arithmetic stays in `shared/progress.mjs`. SQL only selects rows, so there
is still exactly one projection.

### GET /api/attempts

It is unchanged in SQL and response, and it benefits from B1 (no sort, no full
table scan). Its rows read remain proportional to the learner's attempts. That
cost is bounded by I/O on a narrow covering index, not by a table scan, and the
PR measures it. A loose-index-scan rewrite is a possible later step (see
Alternatives).

### Tests and measurement

- `tests/helpers/attempt-log-cases.mjs` gains cases for
  `getUserLatestAttemptsIn`, run on both stores: equal-timestamp ties broken by
  `id`, microsecond-different timestamps, retired and foreign ids in the
  history, scope ids never answered, an empty scope, and duplicates never
  returned. A property check asserts that, for random synthetic logs,
  `calculateProgressStats(scope, getUserLatestAttemptsIn(u, ids))` deep-equals
  `calculateProgressStats(scope, getUserAttemptLog(u))`.
- The existing T14 parity test, the client parity test, `tretired` and
  `T-bounds` stay unchanged and must pass. `T-bounds` gains one new
  diagnostic: the rows the tool read (at most |scope|). It keeps its existing
  assertions.
- A migration test (`tests/attempts-index-migration.test.mjs`) checks:
  up creates a valid index with the expected definition (`pg_indexes`,
  `pg_index.indisvalid`); down removes it; up again is idempotent; an
  artificially invalid leftover is replaced; and row counts and checksums of
  `attempts` are unchanged across up, down and up.
- A plan check: `EXPLAIN (FORMAT JSON)` of the scoped read shows
  `attempts_user_question_latest_idx` and no `Seq Scan` on `attempts` once
  the table has enough rows to make a seq scan unattractive. It uses a
  `SET enable_seqscan` guard only for the assertion; it is never set in
  application code.
- A measurement script, `scripts/bench/attempts-progress-plans.mjs`, which is
  not part of CI gating. On a disposable database it seeds synthetic data
  (one learner at 10,000 and at 100,000 attempts; 1,000 learners totalling
  1,000,000 or more rows). It runs `ANALYZE`, then prints `EXPLAIN (ANALYZE,
  BUFFERS)` for the four statements before and after the index. It runs as a
  manual CI job against `postgres:16-alpine` and `postgres:17-alpine`, and the
  output goes into the PR description. It also records the concurrent build
  time at 1,000,000 rows while a parallel insert loop runs, and the insert
  latency during the build.

## Alternatives

1. **Compute the statistics in SQL (`GROUP BY` domain, `COUNT FILTER`).** This
   is the most literal reading of "SQL aggregation". It was dropped because it
   creates a second implementation of accuracy, solved and unseen beside
   `shared/progress.mjs`, which breaks the single-projection constraint.
   It would also need the scope's question-to-domain map passed into SQL, and
   rounding differences between SQL and JS become a parity risk. The chosen
   design puts the aggregation that matters for cost (reducing N attempts to
   one per question) in SQL and leaves the arithmetic shared.
2. **Reuse `getUserAttempts` (`DISTINCT ON`) for the tool.** This is simpler,
   and the input is literally the web's. With B1 it is an index-only scan, but
   it still visits every attempt of the learner, across all courses. Rows
   returned are bounded by the questions answered, while rows read are not, so
   it does not meet "bounded cost". It is kept as the test oracle.
3. **Plain `CREATE INDEX` in the normal transactional migration.** This needs
   no runner question. It was dropped because it holds a `SHARE` lock that
   blocks POST /api/attempts for the whole build. The issue rules out a long
   write lock, and the production table size is unknown.
4. **A narrower index `(user_id)` only.** This fixes the scans for delete and
   cascade, but every progress read still sorts and the bounded `LIMIT 1`
   lookup is impossible. The covering key serves all four statements.
5. **A loose index scan (recursive CTE) for GET /api/attempts.** This would
   bound the web read too, but it changes a hot, user-facing query for a gain
   not yet measured as needed. It is left as an optional follow-up, gated on
   the measurements.

## Platform impact

- **Migration.** One additive, non-destructive index, and `down` drops only
  it. No row is touched, so attempt immutability holds. The build is
  concurrent, so writes continue. The cost is roughly two table scans plus a
  sort, bounded by `maintenance_work_mem`. Expected index size per 1,000,000
  rows is about 80-120 MB (text `user_id` and `question_id` dominate); the
  benchmark records the actual figure.
- **Runner.** If `singleTransaction` must become `false`, it is a
  cross-cutting change to migration semantics: a failure midway through
  several pending migrations leaves the earlier ones applied. node-pg-migrate
  records each one in `pgmigrations`, so a retry resumes correctly.
  Mitigation: today's only pending migration would be this one, and the
  existing migration tests run on both PG majors.
- **Writes.** Each `INSERT` updates one more index. The overhead is negligible
  at practice-app write rates; the benchmark records insert latency.
- **Backward compatibility.** The API contracts are unchanged: GET
  /api/attempts byte-identical, and the `academy_get_progress` output schema
  identical. The new code also runs correctly before the index exists, just
  slower, so a rollback of the image without `down` is safe, and so is the
  reverse.
- **Flags.** `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay off in production
  (values.yaml). B2 affects only a surface that is currently dark, while B1
  benefits production web traffic immediately.
- **Untouched.** The OAuth fence, consent, revocation and grant ledger
  (`server/academy/bearer.mjs`, the revocation and fence migrations and their
  tests), and the `academy_readonly` grants.
- **Risks.**
  - The concurrent build fails halfway (lock timeout, or a deadlock with a
    long transaction) and leaves an INVALID index. Mitigation: the
    invalid-leftover guard on the next boot, and the migration test that
    covers it.
  - The planner keeps choosing a seq scan on a tiny table. That is harmless,
    and the plan test forces the case.
  - A parity regression. Mitigation: the property test against the
    full-log oracle, plus the unchanged T14 and client parity tests.

## Open questions

These are mirrored in requirements.md.

- The production index list, row count and PostgreSQL major of the CNPG
  cluster were not observable from this run. They need a read-only check
  before rollout.
- Whether node-pg-migrate 9 runs a `noTransaction()` migration under
  `singleTransaction: true`. Task 1 settles it, and the fallback is described
  above.
- Whether to bound GET /api/attempts further (loose index scan). This is
  deferred until the measurements are in.
