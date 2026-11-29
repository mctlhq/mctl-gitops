# W1b task 9: canonical progress data layer (getUserAttemptLog, deterministic tie-break, memory parity)

## Context

Issue #643 (child of #637 / epic #634, former task 9 of the #637 proposal) asks
for the server-side data layer that a later MCP tool (`academy_get_progress`,
task 10) will feed into `shared/progress.mjs`. Today `getUserAttempts` in
`server/db.mjs` runs `SELECT DISTINCT ON (question_id) ... ORDER BY question_id,
attempted_at DESC`, which has no tie-break. Two rows with an equal
`attempted_at` therefore give an unspecified pick. The in-memory fallback in the
same file keeps the last row inserted, which is not the same rule. There is
also no "all rows, canonically ordered" accessor, so nothing can prove that
`GET /api/attempts` and a projection over the full log
(`calculateProgressStats` -> `latestPerQuestion`) pick the same row.

This proposal adds `getUserAttemptLog(userId)` with the order
`attempted_at ASC, id ASC`. It makes `getUserAttempts` deterministic with
`id DESC`, gives the memory store the same two rules, and proves with tests that
the REST view and the shared projection agree on both stores. It also folds in
the #639 P3: `scripts/check-shared-types.mjs` cannot see a `DomainProgress`
drift today, because `domainProgress` is emitted as `any[]`. The query changes
are read-only. There is no migration, no write-path change and no MCP surface
change.

## User stories

- AS the task-10 MCP tool author I WANT one canonical, ordered attempt log per
  learner SO THAT `calculateProgressStats` over it reproduces exactly what the
  web shows from `GET /api/attempts`.
- AS a learner I WANT the "latest attempt" for a question to be the same on
  every request SO THAT my progress never flips between two equal-timestamp
  answers.
- AS a maintainer I WANT the memory fallback to follow the same ordering rules
  as Postgres SO THAT tests run on memory say something true about production.
- AS a maintainer I WANT a `DomainProgress` field drift between
  `shared/progress.mjs` and `shared/progress.d.mts` to fail `bun run typecheck`
  SO THAT the hand-written declarations cannot silently go stale.

## Acceptance criteria (EARS)

- WHEN `getUserAttemptLog(userId)` is called THE SYSTEM SHALL return every
  attempt row whose `user_id` equals `userId`, and only those rows, ordered by
  `attempted_at ASC, id ASC`. Each row has the shape
  `{ id, questionId, domain, correct, attemptedAt }`.
- WHEN `getUserAttempts(userId)` is called on Postgres THE SYSTEM SHALL order
  by `question_id, attempted_at DESC, id DESC` inside `DISTINCT ON (question_id)`.
  The returned row shape (`questionId, domain, correct, attemptedAt`) and the
  `GET /api/attempts` response stay unchanged.
- WHILE no Postgres pool is configured (memory fallback) THE SYSTEM SHALL
  implement `getUserAttempts` and `getUserAttemptLog` with the same ordering and
  tie-break as Postgres. It compares `attemptedAt` by instant, then `id` by
  lowercase-hex string order, which equals Postgres `uuid` byte order.
- WHILE two or more of a learner's rows for one question share the greatest
  `attempted_at` THE SYSTEM SHALL select the row with the greatest `id`, both
  in `getUserAttempts` and in
  `latestPerQuestion(getUserAttemptLog(userId))`, on both stores.
- WHILE two rows differ only below millisecond precision (Postgres
  `timestamptz` microseconds, which node-pg truncates to a JS `Date`) THE SYSTEM
  SHALL still select the same row in both paths, because the log order keeps
  full database precision.
- IF an attempt's `questionId` is not in the bundle passed to
  `calculateProgressStats` THEN THE SYSTEM SHALL exclude it from every count.
  `getUserAttemptLog` SHALL still return that row unchanged, and no row is
  modified or deleted.
- WHEN `bun run typecheck` runs AND the `DomainProgress` or `OverallProgress`
  shape in `shared/progress.mjs` JSDoc differs from `shared/progress.d.mts` THE
  SYSTEM SHALL fail.
- IF the declarations emitted from `shared/progress.mjs` contain the type
  `any` THEN `scripts/check-shared-types.mjs` SHALL fail. Without this guard,
  removing the `@returns` annotation would fall back to `any[]` and pass
  silently.
- WHILE this change is deployed THE SYSTEM SHALL leave the `attempts` schema,
  all write paths (`recordUserAttempt`, `deleteUserAttempts`), guest and offline
  rows, client sync (`client/src/services/progressStore.ts`) and all MCP, OAuth
  and flag code untouched. `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay unset.

## Out of scope

- The `academy_get_progress` MCP tool (task 10) and any wiring of
  `getUserAttemptLog` into a route or tool. In this PR the function has callers
  only in tests.
- The client half of T12-T14: agreement after client sync, and guest and
  offline rows in `progressStore.ts`. Deferred to task 10 and its client
  follow-up.
- The T12/T14 parts that call `academy_get_progress` over MCP. Deferred to
  task 10.
- Any new index (for example `attempts(user_id, question_id, attempted_at, id)`)
  or migration.
- Turning on `noImplicitAny` or `strict` repo-wide in `tsconfig.check.json`.
- OAuth tables (#642) and any other W1b task.

## Open questions

- The exact wording of T12-T14 in the original #637 `tasks.md` (gitops
  `fb7ca4e04`) could not be read: the gitops checkout is shallow, and the current
  `tasks.md` only points to git history. This proposal reads the
  server-side half of T14 as: the log is per-user isolated and read-only. That
  means another learner's rows never appear, and calling the projection mutates
  no row. If T14 meant something else, adjust the test and keep the rest.
- How plausible ties are in production was reasoned from code, not measured: the
  read-only tools available here cannot run SQL. A one-off read-only
  `SELECT count(*) FROM (SELECT user_id, question_id, attempted_at FROM attempts
  WHERE user_id IS NOT NULL GROUP BY 1,2,3 HAVING count(*) > 1) t` by an
  operator before release would turn "expected zero" into a measured figure.
- The memory store's discriminating test relies on random uuids, with many tied
  rows per question and an asserted precondition (see design.md). If the
  reviewer prefers fully deterministic ids, the fallback is a small test-only id
  generator hook. It is not proposed, because it adds a seam to production code.
