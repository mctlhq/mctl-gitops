# Tasks: issue-667-w1b-g1b-b1-b2-index-on-attempts-user-id

Implementation needs a separate owner decision. Nothing here runs against
production, enables `ACADEMY_MCP`/`ACADEMY_MCP_AUTH`, or cuts a release.

- [ ] 1. Spike the runner question. On a throwaway branch, add a
  `noTransaction()` migration with an `async up` that uses `pgm.db.query` and
  `CREATE INDEX CONCURRENTLY`, and run it through `server/db.mjs` `initDb()`
  and `scripts/migrate.mjs` (both `singleTransaction: true`) on
  `postgres:16-alpine` and `postgres:17-alpine`. — DoD: a recorded answer of
  "works as is" or "refused, error text X". If refused, the decision is to set
  `singleTransaction: false` in both call sites, and the PR text explains the
  change of batch atomicity.
- [ ] 2. (depends on 1) Add
  `migrations/1755500000000_attempts-user-question-latest-index.mjs`:
  `noTransaction`, `lock_timeout`, drop of an invalid leftover, then
  `CREATE INDEX CONCURRENTLY IF NOT EXISTS attempts_user_question_latest_idx
  ON attempts (user_id, question_id, attempted_at DESC, id DESC) INCLUDE
  (correct, domain)`. `down` is `DROP INDEX CONCURRENTLY IF EXISTS`. If task 1
  requires it, change the runner option in `server/db.mjs` and
  `scripts/migrate.mjs`. — DoD: the migration applies on PG16 and PG17 in CI,
  and the existing migration tests stay green unchanged.
- [ ] 3. Add `getUserLatestAttemptsIn(userId, questionIds)` to
  `server/db.mjs`: a `unnest` with a `CROSS JOIN LATERAL ... ORDER BY
  attempted_at DESC, id DESC LIMIT 1`, plus the memory-store branch (filter
  `getUserAttempts` output to the scope set). — DoD: it returns at most
  `questionIds.length` rows, never duplicates, and has a JSDoc stating the
  rule.
- [ ] 4. (depends on 3) Switch `academy_get_progress` to the bounded read.
  In `server/academy/progress-tool.mjs`, the dep becomes
  `getUserLatestAttemptsIn` and is called with
  `scope.questions.map(q => q.id)`. Update the wiring in
  `server/academy/mcp-me.mjs` and `server/app.mjs`. `validLog`, the typed
  errors and the fixed log line stay unchanged. — DoD: the handler order
  stays identity, scope, read, shape check, stats; there is no change to
  `bearer.mjs` or to the OAuth/fence/revocation code.
- [ ] 5. Add the measurement script `scripts/bench/attempts-progress-plans.mjs`
  and a manual (`workflow_dispatch`) CI job running it on PG16 and PG17. It
  seeds synthetic data (one learner at 10k and at 100k attempts; 1,000
  learners with at least 1M rows), runs `ANALYZE`, and prints `EXPLAIN
  (ANALYZE, BUFFERS)` for the scoped progress read, the old full-log read,
  GET /api/attempts' `DISTINCT ON`, and `DELETE ... WHERE user_id`, each
  before and after the index. It also measures concurrent build time and
  insert latency during the build. — DoD: the output is pasted into the PR,
  with an explicit "not measured" list (production size and distribution,
  CNPG hardware and settings, real concurrent load).
- [ ] 6. (depends on 2-5) Update the docs. Add a short note in `PLAN.md` or
  `docs/` on the index and on the bounded MCP read, and a `CHANGELOG` entry
  through release-please conventional commits. — DoD: no certification
  readiness claims, and English only.

## Tests

- [ ] T1. Migration test (`tests/attempts-index-migration.test.mjs`, added to
  `test:server`). Up creates a valid index with the exact definition
  (`pg_indexes.indexdef`, `pg_index.indisvalid`). Down removes it. Up, down
  and up again is idempotent. A planted INVALID index with the same name is
  replaced. `count(*)` and an `md5(string_agg(...))` checksum of `attempts`
  are identical across all steps.
- [ ] T2. `tests/helpers/attempt-log-cases.mjs` gains cases for
  `getUserLatestAttemptsIn`, run by both `attempt-log.test.mjs` (Postgres) and
  `attempt-log-memory.test.mjs`. The cases are: same-timestamp tie broken by
  `id`; microsecond-distinct timestamps; retired and unknown ids in the
  history; an unanswered scope id; an empty scope; another learner's rows
  never returned.
- [ ] T3. Property parity. For seeded random synthetic logs (fixed seed),
  `calculateProgressStats(scope, await getUserLatestAttemptsIn(u, ids))`
  deep-equals `calculateProgressStats(scope, await getUserAttemptLog(u))` and
  the stats derived from GET /api/attempts.
- [ ] T4. The existing tests pass unmodified: T14 (server parity fixture),
  `client/src/services/__tests__/progressParity.test.ts`, `tretired`,
  `T-fault` (`progress_unavailable`), `T-e2e`, and all OAuth, fence and
  revocation tests. `T-bounds` keeps its assertions and gains only a
  rows-read diagnostic.
- [ ] T5. Plan assertion. With at least 50k synthetic rows and after `ANALYZE`,
  `EXPLAIN (FORMAT JSON)` of the scoped read uses
  `attempts_user_question_latest_idx`, and the plan contains no `Seq Scan` on
  `attempts`.
- [ ] T6. A rows-bound assertion: for a learner with 10,000 attempts over 5
  questions and a scope of N questions, the read returns at most N rows, and
  `EXPLAIN ANALYZE` actual rows on `attempts` is at most N.

## Rollback

- **Code (B2).** Redeploy the previous image tag through
  `mctl_deploy_service` / `mctl_rollback_service`. The old code reads the full
  log and works with or without the index. `academy_get_progress` is dark in
  production anyway (flags off).
- **Index (B1).** Running `npm run migrate:down` once reverts the last
  migration: `DROP INDEX CONCURRENTLY IF EXISTS
  attempts_user_question_latest_idx`. It takes no long lock and touches no
  rows. Leaving the index in place after a code rollback is also safe. If a
  boot fails because the concurrent build timed out, the old ReplicaSet keeps
  serving. A partially built INVALID index is dropped automatically by the
  next `up`, or manually with the same `DROP INDEX CONCURRENTLY`.
- **Runner option** (only if task 1 forced `singleTransaction: false`):
  revert that one-line change in the same rollback PR. Applied migrations stay
  recorded in `pgmigrations`.
