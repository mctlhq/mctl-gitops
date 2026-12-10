# Tasks: issue-643-w1b-task-9-canonical-progress-data-layer

One PR on a branch such as `feat/progress-attempt-log`. The PR body uses
`Refs #643`, `Refs #637` and `Refs #634`, and never a closing keyword.

- [ ] 1. `server/db.mjs`: add the internal `compareAttemptLogOrder` (instant of
  `attemptedAt` ASC, then `id` string ASC) and the exported
  `getUserAttemptLog(userId)`.
  - Postgres: `SELECT id, question_id, domain, correct, attempted_at ... WHERE user_id = $1 ORDER BY attempted_at ASC, id ASC`.
  - Memory: filter, copy, sort with the comparator.
  - Rows are `{ id, questionId, domain, correct, attemptedAt }`, with JSDoc
    marking the function read-only and the canonical `shared/progress.mjs`
    input.
  - DoD: the function exists on both stores with identical ordering, and no
    write path is touched.
- [ ] 2. `server/db.mjs`: make `getUserAttempts` deterministic (depends on 1).
  - Postgres: `ORDER BY question_id, attempted_at DESC, id DESC`.
  - Memory: per question, keep the max under `compareAttemptLogOrder` instead
    of the last inserted; return rows ordered by `questionId`.
  - DoD: the response shape of `GET /api/attempts` is unchanged, and the
    existing `tests/attempts.test.mjs` stays green.
- [ ] 3. `shared/progress.mjs`: add the `@typedef DomainProgress` /
  `@typedef OverallProgress` (written out, not imported from
  `progress.d.mts`), the `@type {DomainProgress[]}` on `domainProgress`, and
  `@returns {OverallProgress}` on `calculateProgressStats`. Update the tie-rule
  comment to name `id DESC` and why the projection agrees. DoD: no runtime
  change, and `tests/progress-shared.test.mjs` stays green.
- [ ] 4. `scripts/check-shared-types.mjs`: after the emit, fail if the
  emitted declaration contains the type `any` (comments stripped, offending
  line printed). Keep the emit flags otherwise as they are (depends on 3).
  DoD: `bun run typecheck` is green on the tree and red on each revert in
  task 7.
- [ ] 5. `tests/helpers/auth-test-helper.mjs`: add `authedUser({ githubLogin })`
  returning `{ cookie, userId }`, and make `authedCookie` delegate to it. Add
  `tests/helpers/attempt-log-cases.mjs` (shared cases T1-T7, parametrised by
  store), `tests/attempt-log.test.mjs` (Postgres, explicit-row seeding through
  `authPool`, REST via `GET /api/attempts`) and
  `tests/attempt-log-memory.test.mjs` (imports only `server/db.mjs`, no
  `initDb()`, `mock.timers` for `Date`) (depends on 1, 2).
  DoD: both files pass locally against CI-equivalent Postgres and in memory.
- [ ] 6. `package.json`: append both new test files to `test:server`. Rebase on
  #642 if it lands first (depends on 5). DoD: `bun run test:server` runs them.
- [ ] 7. Verification and PR body (depends on 1-6).
  - Run `format:check`, `lint`, `typecheck` and all suites, and paste the
    parity output (T1-T7) for Postgres and memory.
  - Record the revert matrix, each with its red output, then restore:
    - (a) drop `id DESC` from `getUserAttempts` and/or `id ASC` from
      `getUserAttemptLog` -> T1/T2 red;
    - (b) restore insertion-order memory selection, or remove the memory sort
      -> T1/T2 memory red;
    - (c) remove `@returns` and the `@type` from `shared/progress.mjs` ->
      `typecheck` red;
    - (d) rename or add a `DomainProgress` field in `shared/progress.d.mts` only
      -> `typecheck` red.
  - Include the release readiness note from design.md (Platform impact) and the
    list of deferred T12/T14 parts.
  - DoD: the PR body contains all of the above.

## Tests

T1-T7 run on both stores unless marked otherwise. T1 to T4 are the server
form of the original T12, T5 is T13, and T6 is the server half of T14.

- [ ] T1. Equal-timestamp selection (T12).
  - Setup: for 5 questions, 20 rows each share one `attempted_at`, with mixed
    `correct`. On Postgres the ids are explicit and inserted in an order that
    differs from id order: for some questions max-id first, for others
    max-id last.
  - Assert: for each question, `getUserAttempts` returns the row with the
    greatest `id`, and `calculateProgressStats(bundle, getUserAttemptLog(u))`
    counts that same row's `correct`. On Postgres, `GET /api/attempts` also
    returns it.
  - Memory additionally asserts the discriminating precondition, that
    insertion order differs from id order for at least one question.
- [ ] T2. Stability (T12): repeat T1's reads 100 times. Every repetition gives
  the identical selected row per question and identical
  `calculateProgressStats` output.
- [ ] T3. Sub-millisecond ordering (Postgres only). Two rows on one question:
  - row A at `t + 300µs` with a small id, row B at `t + 700µs` with a larger
    id; both serialise to the same millisecond.
  - Repeat with the ids swapped (A's id larger).
  - Assert: in both cases `getUserAttempts`, `GET /api/attempts` and
    `latestPerQuestion(getUserAttemptLog(u))` select the later-µs row.
- [ ] T4. Log order. `getUserAttemptLog` returns all rows of the user, in
  `attempted_at ASC, id ASC`, checked against a JS sort with
  `compareAttemptLogOrder` semantics. On Postgres this uses fixed ids that
  differ in the first and last hex digits, which proves uuid byte order equals
  lowercase string order.
- [ ] T5. Out-of-bundle attempts (T13): rows for a `questionId` absent from the
  bundle are excluded from every `calculateProgressStats` count. A
  before-and-after `getUserAttemptLog` (and, on Postgres, a raw
  `SELECT ... FROM attempts WHERE user_id = $1`) are deep-equal, so no row
  is changed.
- [ ] T6. Server half of T14: per-user isolation and read-only.
  - A second learner's rows (including equal timestamps on the same question)
    never appear in the first learner's log or `getUserAttempts`.
  - Mutating the returned array or objects does not change a later read
    (memory copies; Postgres trivially).
  - Rows with `user_id IS NULL` (anonymous) never appear (Postgres).
- [ ] T7. The empty log gives `[]` from both functions and the all-unseen stats.
- [ ] T8. `bun run typecheck` stays green, and the revert matrix (c)/(d) in
  task 7 goes red.
- Deferred to task 10 and its client follow-up (not in this PR):
  - T12 through `academy_get_progress` over MCP;
  - T12/T14 agreement after client sync of guest and offline rows
    (`client/src/services/progressStore.ts`);
  - T14's MCP-side scope assertion (`scope: "server_recorded_attempts"`).

## Rollback

- Revert the PR's merge commit, or roll the `labs/mctl-academy` image back to
  the previous tag with `mctl_rollback_service`.
- There is no migration and no data change, so nothing needs cleaning up. The
  only behavioural effect of the rollback is that exact-timestamp ties go back
  to an arbitrary pick.
- `getUserAttemptLog` has no production caller, so removing it affects nothing
  deployed.
