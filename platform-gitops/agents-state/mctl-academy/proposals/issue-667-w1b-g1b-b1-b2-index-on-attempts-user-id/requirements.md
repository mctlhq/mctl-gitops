# Index attempts by learner and bound the cost of the progress read (G1b-B1/B2)

## Context

Issue #667 (scope G1b-B1 and G1b-B2 of epic #634; source finding #654) asks for
a proposal, not an implementation. It covers two problems on `mctl-academy`'s
`attempts` table:

- **B1.** No index serves `attempts.user_id`. On current `main` the problem is
  wider than the issue says. The issue names `attempts_user_course_question_idx`
  (migration `1754700000000_multicourse_schema.mjs`) as the only attempts index,
  but migration `1754800000000_drop_attempt_course_id.mjs` drops it again. The
  other migrations under `migrations/` create no index on `attempts`, so the
  table has only its primary key. Every learner-scoped statement in
  `server/db.mjs` filters on `user_id = $1` with no index to use:
  `getUserAttempts` (GET /api/attempts), `getUserAttemptLog` (the MCP
  `academy_get_progress` tool), `deleteUserAttempts` ("Clear history"), and the
  `ON DELETE CASCADE` from `"user"` that runs on account deletion. Each one does
  a sequential scan of the whole table, which costs more as all learners add
  attempts.
- **B2.** `academy_get_progress` (`server/academy/progress-tool.mjs`) loads the
  learner's full attempt log through `getUserAttemptLog`: every row, ordered
  `attempted_at ASC, id ASC`. `shared/progress.mjs` then reduces it in memory.
  The existing `T-bounds` test in `tests/academy-mcp-progress.test.mjs`
  confirms #654: a learner with 10,000 attempts costs 10,000 rows per call. The
  issue asks to bound that cost without changing any result, keeping the single
  shared projection and web/MCP parity.

## User stories

- AS a learner with a long practice history I WANT progress (web and MCP) to
  load at a cost that does not grow with how many times I re-answered questions
  SO THAT the dashboard and the assistant stay responsive.
- AS the platform operator I WANT learner-scoped reads and erasures on
  `attempts` to use an index SO THAT one learner's request does not scan every
  other learner's rows.
- AS the owner deciding on this proposal I WANT measured query plans on
  synthetic data for PostgreSQL 16 and 17 SO THAT the decision rests on
  evidence, not on claims.
- AS a maintainer I WANT the web and MCP surfaces to keep using one projection
  (`shared/progress.mjs`), checked by a parity test on the same rows, SO THAT
  the two cannot drift apart.

## Acceptance criteria (EARS)

Index (B1)

- WHEN the new migration is applied THE SYSTEM SHALL have exactly one new
  index on `attempts`, named `attempts_user_question_latest_idx`, on
  `(user_id, question_id, attempted_at DESC, id DESC)` and including
  `(correct, domain)`.
- WHEN the index is built on a populated table THE SYSTEM SHALL build it with
  `CREATE INDEX CONCURRENTLY`, so that concurrent `INSERT`s into `attempts`
  (POST /api/attempts) are not blocked for the duration of the build.
- IF a previous concurrent build left an `INVALID` index under that name THEN
  the migration SHALL drop it (`DROP INDEX CONCURRENTLY IF EXISTS`) and rebuild
  it, rather than treating the name as already present.
- WHEN the migration is rolled back (`down`) THE SYSTEM SHALL drop only that
  index (`DROP INDEX CONCURRENTLY IF EXISTS`) and SHALL leave every row and
  every other schema object unchanged.
- THE SYSTEM SHALL NOT delete, update or rewrite any `attempts` row in the
  migration (no destructive migration).
- WHILE the migration runs THE SYSTEM SHALL set a bounded `lock_timeout`, so
  that a lock wait behind a long transaction fails the migration rather than
  queueing application traffic behind it.

Bounded progress read (B2)

- WHEN `academy_get_progress` is called for course C THE SYSTEM SHALL read at
  most one attempt row per eligible question of C (the course scope from
  `catalog.progressScope(C).questions`). It SHALL fetch each row with an
  index lookup, so that the number of rows read and returned does not depend on
  how many attempts the learner has.
- THE SYSTEM SHALL select, for each question, the latest attempt by
  `attempted_at DESC, id DESC`, the same rule as `getUserAttempts` and
  `latestPerQuestion` in `shared/progress.mjs`.
- THE SYSTEM SHALL compute every number in the response (accuracy, coverage
  or attempted, solved percentage, unseen, mistakes, per-domain values) with
  `calculateProgressStats` from `shared/progress.mjs` only. No SQL statement
  SHALL compute those figures.
- WHEN the same attempt rows are seeded THE SYSTEM SHALL return from
  `academy_get_progress` statistics deep-equal to the statistics the web client
  derives from GET /api/attempts for the same course. The existing parity
  fixture `tests/fixtures/progress-parity.json` (server test T14, client test
  `client/src/services/__tests__/progressParity.test.ts`) SHALL pass unchanged.
- WHILE a question is retired, unknown or belongs to another course THE SYSTEM
  SHALL NOT count its attempts: retired-question exclusion and per-course
  isolation stay exactly as they are today (test T-retired, "tretired", stays
  green).
- IF the bounded read fails or returns malformed rows THEN THE SYSTEM SHALL
  return the typed `progress_unavailable` error, exactly as today, and SHALL
  NOT return zero progress.
- THE SYSTEM SHALL keep GET /api/attempts' response body byte-for-byte
  unchanged for the same rows.
- WHILE no `DATABASE_URL` pool is present (the in-memory store) THE SYSTEM
  SHALL give results identical to the Postgres path for the same rows.

Measurement

- WHEN the implementation PR is opened THE SYSTEM's PR SHALL include
  `EXPLAIN (ANALYZE, BUFFERS)` output before and after the index for the
  per-course progress read, GET /api/attempts, and `DELETE FROM attempts WHERE
  user_id = $1`. The plans SHALL cover synthetic data of 10,000 and 100,000
  attempts for one learner, and a many-learner table of at least 1,000,000
  rows, on PostgreSQL 16 and on PostgreSQL 17.
- THE PR SHALL state explicitly what was not measured. At minimum: production
  table size and row distribution, the CNPG cluster's hardware and settings,
  and concurrent write load during the index build.

Invariants

- THE SYSTEM SHALL NOT change the OAuth fence, consent, revocation or grant
  ledger code (#656, #661), and SHALL NOT weaken, delete or loosen any existing
  test.
- THE SYSTEM SHALL keep guest-to-user adoption, "Clear history" (`DELETE
  /api/attempts`), and account-deletion cascade behaviour unchanged.
- THE SYSTEM SHALL NOT change the default of `ACADEMY_MCP` or
  `ACADEMY_MCP_AUTH`, and SHALL NOT claim certification readiness anywhere.

## Out of scope

- G1b-B3, G1b-B4 (consent, session revocation), G1b-B6 (grant ledger
  lifecycle), the sign-out deadlock (#666), and MCP Apps/A2UI work (W2-W7 of
  #634).
- Enabling `ACADEMY_MCP` / `ACADEMY_MCP_AUTH`, connecting real accounts or
  clients, releasing, or running anything against production. This proposal
  authorizes nothing; implementation needs a separate owner decision.
- Changing what GET /api/attempts returns, or moving the web client to a
  server-side aggregate.
- Computing progress statistics in SQL (see design.md, Alternatives).
- Pagination, truncation or time-windowing of attempt history.
- Indexes for the admin statistics (`getAdminStats`) or the `academy_readonly`
  Grafana panels.

## Open questions

- **Issue premise.** The issue calls `attempts_user_course_question_idx`
  "the only known attempts index". Migration `1754800000000` drops it, so on
  `main` the table has no secondary index at all. The proposal proceeds on the
  code as it is. The owner should confirm that production has no manually
  created index outside the migrations. That needs a read-only `\d attempts` on
  the CNPG database, which this run could not observe.
- **Migration runner and CONCURRENTLY.** Both `server/db.mjs` (`initDb`) and
  `scripts/migrate.mjs` run node-pg-migrate with `singleTransaction: true`.
  `CREATE INDEX CONCURRENTLY` cannot run inside a transaction block. The design
  needs this migration to opt out with `pgm.noTransaction()`. It is not
  verified whether node-pg-migrate 9 honours `noTransaction` under
  `singleTransaction: true` or refuses it; `node_modules` is not present in the
  clone. Task 1 settles this by experiment. If the library refuses, the design
  falls back to switching the runner to per-migration transactions; see
  design.md.
- **Production table size.** It is unknown, so the expected build duration of
  the index is unknown. The 100,000 and 1,000,000-row measurements give an
  upper-bound estimate only.
- **Scope of B2 for the web path.** GET /api/attempts already returns one row
  per question (`DISTINCT ON`). It benefits from the index (an ordered index
  scan with no sort), but it still reads every attempt of the learner through
  the index. The proposal leaves its rows unchanged. Bounding it further (a
  loose index scan) is listed as an optional follow-up, not required here.
