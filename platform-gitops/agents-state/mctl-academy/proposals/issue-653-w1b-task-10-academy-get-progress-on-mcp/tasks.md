# Tasks: issue-653-w1b-task-10-academy-get-progress-on-mcp

All work is one PR in `mctlhq/mctl-academy`, on a branch such as `feat/academy-get-progress`, closed by a merge commit. The PR body uses `Refs #637`, `Refs #634` and `Refs #653`, and never a closing keyword. Hard limits:

- `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay off in every deployed environment.
- No GitOps, Vault, Portal or ZITADEL change, no migration and no deploy.
- No real client is registered and no real token is issued.
- No change to web guest, offline or sync behaviour.

Stop and report rather than widen scope.

- [ ] 1. Move `READ_ONLY`, `ok(payload)` and `typedError(code)` from `server/academy/mcp.mjs` into a new `server/academy/mcp-result.mjs`, and import them back into `mcp.mjs`. — DoD: `tests/academy-mcp.test.mjs` passes unchanged. `academy_catalog` and `academy_course` responses are byte-identical on the fixture (recorded before and after).
- [ ] 2. Add `progressScope(courseId)` to the frozen projection returned by `loadAcademyCatalog` in `server/academy/catalog.mjs`. It returns a frozen `{ questions: [{ id, domain }], domainTitles }`, built from the already validated bundle and `mock.domains`. It fails closed on a missing or duplicate question id. `listCourses` and `getCourse` are untouched. — DoD: `tests/academy-catalog.test.mjs` covers the scope of a known course, of a course with zero questions, and of an unknown id (`undefined`), plus the duplicate-id and missing-id failures. A deep-equal test shows `listCourses()`/`getCourse()` unchanged and free of any question id.
- [ ] 3. Widen `attemptedAt` to `string | Date` in the JSDoc of `latestPerQuestion` and `calculateProgressStats` in `shared/progress.mjs` and in `shared/progress.d.mts`, and update the module header (the server is now a consumer). — DoD: `bun run typecheck` (including `scripts/check-shared-types.mjs`) passes. `tests/progress-shared.test.mjs` gains a case where `Date` and ISO-string logs give deep-equal stats, including a tie. The PR body states that no consumer behaves differently for a `Date`, with the reasoning in design.md section 4.
- [ ] 4. (depends on 1, 2, 3) Write `server/academy/progress-tool.mjs` with `registerProgressTool(server, { catalog, getUserAttemptLog })` and `PROGRESS_SCOPE`. It has the strict input and the read-only annotations. The handler runs the steps in the order of design.md section 2: identity, then `not_found`, then the read with `progress_unavailable` on a throw, then the shape check, then `calculateProgressStats`, then `ok({ ...stats, scope })`. — DoD: unit tests with a stub `McpServer` call the handler directly and cover each branch. The only `console.*` call in the file is the fixed `progress_unavailable` line; a test asserts it is written exactly once per failed call and carries no value.
- [ ] 5. (depends on 4) Register the tool in production. `mountPersonalMcp` takes `catalog` and `getUserAttemptLog` and registers `academy_get_progress` unless the test-only `deps.registerTools` override is given. `server/app.mjs` loads `loadAcademyCatalog()` once when `ACADEMY_MCP=on`, passes it to `mountPersonalMcp`, and calls `mountAcademyMcp(app, () => academyCatalog)`, all inside the existing fatal try block. Update the header comments in `mcp-me.mjs`. — DoD: on `/mcp/me`, `tools/list` returns exactly `["academy_get_progress"]` with the four annotations and an input schema with `additionalProperties: false`. On `/mcp`, it returns exactly `["academy_catalog", "academy_course"]`. The T2 assertion in `tests/academy-mcp-auth-me.test.mjs` is updated from `[]` to that list. Mounting with auth on and without a catalogue or `registerTools` throws. `tests/academy-flag-off.test.mjs`, `academy-flag-on.test.mjs` and `academy-mcp-auth-boot.test.mjs` pass unchanged.
- [ ] 6. (depends on 5) Write `tests/academy-mcp-progress.test.mjs` with T10-T14, T-fault, T-e2e and T-bounds below, using a throwaway database (`createThrowawayDb`; it throws under CI rather than skipping). Add it to the `test:server` list in `package.json`. — DoD: the suite passes locally and in CI.
- [ ] 7. (depends on 6) Revert matrix. For every negative test, temporarily remove the check it guards, run the test, show it fails, and restore the check. Record the results as a table in the PR body (check removed -> test -> observed failure). — DoD: every row in "Revert matrix" below is filled in with an observed failure.
- [ ] 8. (depends on 6) Bounds measurement. On the throwaway database, seed a synthetic learner with 10,000 attempt rows across two courses and record the rows read, the heap delta, the median latency over 20 calls and the response bytes for one `tools/call`. State whether the per-IP and per-token limits (60/min each) and the 8 KiB body limit are enough. Record the `attempts(user_id)` index and the row cap or SQL aggregation as G1b-issue prerequisites. — DoD: the numbers and the statement are in the PR body.
- [ ] 9. Gate. — DoD: `format:check`, `lint`, `typecheck`, the client tests (vitest) and the full `test:server` list pass. The PR body confirms that no deploy, GitOps change, migration or real client was made.

## Tests

All tests use synthetic users, clients and tokens on a throwaway database and the hand-built fixture from `tests/helpers/academy-generated-fixture.mjs`. Where needed, the fixture gains a second course and question ids that are deliberately absent from the eligible bundle.

- [ ] T-list. On `/mcp/me` with a valid synthetic token, `tools/list` returns exactly `academy_get_progress`, read-only annotations and a strict schema. On `/mcp`, it returns exactly `academy_catalog` and `academy_course`, and their outputs deep-equal the 0.1.105 outputs.
- [ ] T-shape.
  - A learner with attempts gets exactly the `OverallProgress` keys plus `scope: "server_recorded_attempts"`.
  - The `domainTitle` values come from the catalogue.
  - The serialized response contains no user id (own or foreign), e-mail, name, question id, fixture stem, option, explanation or source text.
  - A learner with no rows gets zero counts and `isError` absent.
  - An unknown but pattern-valid `courseId` gets `not_found`, and a reader spy shows no attempt read.
  - A pattern-invalid `courseId` is an input error.
  - Two courses: attempts of one learner in the second course change no number of the first.
- [ ] T10 (IDOR, foreign tokens, extra arguments).
  - Learners A and B each have their own synthetic token, and each token returns only that learner's stats, distinct by construction.
  - `{ courseId, userId: B }`, `{ courseId, email }` and `{ courseId, accountId }` with A's token are refused with no read.
  - A token minted for a foreign resource, a revoked token, an expired token and a token of a disabled client are refused at the transport (401/403), and the tool never runs.
  - A stub verifier that returns `authInfo` without `extra.userId` gets `unauthorized` with no read.
  - A token whose user row was deleted gets 401 and the tool never runs.
  - A user with a `zitadel` account row and a user with a `github` account row each get only their own data, and `tests/zitadel.test.mjs` (the `refuseZitadelCrossLink` suite) passes unchanged.
- [ ] T11 (no outbound request, nothing secret or personal in logs). Across the whole suite, the `globalThis.fetch` call count is 0 while the tool is served. No captured console line contains a token, a token hash, an authorization code, a code verifier, a user id, an e-mail, a `courseId` argument, the serialized stats or fixture question text (the flow helper's `secrets` list covers the credentials).
- [ ] T12 (tied `attempted_at`).
  - Seed two rows of one question with an identical `attempted_at`, one correct and one incorrect, so the larger `id` decides. Also seed a pair that differs only in microseconds.
  - The MCP stats count the same row that `GET /api/attempts` (`getUserAttempts`) returns for that question.
  - Insert the larger `id` row of the tied pair first, so physical order cannot stand in for `ORDER BY id`. In the microsecond pair give the later row the smaller `id`, so only `attempted_at` order explains the result.
  - 100 repeated calls give deep-equal output. The default limits are 60/min, so run them through the handler with the real database reader, or through a router with injected `limits`; do not change the production limits.
- [ ] T13 (retired or unknown questions).
  - Seed rows for a question id absent from the eligible bundle (retired) and for a fully unknown id.
  - Both are excluded from every count, and the web `calculateProgressStats(questionsForCourse(c), rows, domainTitlesFor(c))` excludes them the same way.
  - A raw `SELECT` before and after the calls shows the `attempts` rows unchanged.
- [ ] T14 (local-only rows do not leak).
  - Build a client log containing the server rows plus a guest row, a pre-#208 row (no `optionId`), a `serverRejected` row and an unsynced row. The MCP output does not depend on them, because they are not in `attempts`.
  - Run the client's `syncFromServer` against `GET /api/attempts` for the same learner, with a device log that holds only server rows. Then the web `calculateProgressStats(courseBundle, getStoredAttempts(), domainTitles)` deep-equals the MCP output without `scope`.
  - Both sides assert against one committed fixture (synthetic rows, the `GET /api/attempts` body they produce, the question scope, domain titles and expected stats). The node test seeds the rows and asserts that `GET /api/attempts` and the tool match the fixture. A vitest test in `client/src/services/__tests__/` runs the real `syncFromServer` over that body and asserts that `calculateProgressStats(scope, getStoredAttempts(), titles)` equals the same expected stats. A node-only test of the shared projection is not enough: it never runs `syncFromServer`.
- [ ] T-fault. With a reader injected through `registerProgressTool`, each of the following gives `progress_unavailable` and never zero counts: a read that throws, a read that returns a non-array, a row with a non-boolean `correct`, and a row with an unparseable `attemptedAt`. On the real database, renaming the `attempts` table in a dedicated throwaway database (the token verification does not read it) gives `progress_unavailable` through `tools/call`; `server/db.mjs` exports no way to end its pool. In each failing case, the injected reader and the renamed table alike, assert that the fixed line is written exactly once and that no console line carries the error message.
- [ ] T-e2e. On a throwaway database, through the real app with both flags on in-process only:
  1. Create a synthetic user and a synthetic public client (PKCE S256, exact redirect).
  2. Run the authorize code flow with consent through `makeFlow`.
  3. Exchange the code for a token with `resource=/mcp/me`.
  4. Call `tools/list`, then `tools/call academy_get_progress` and get the expected stats.
  5. Revoke the token through `/api/auth/oauth2/revoke`. The next `tools/call` is refused with 401 `invalid_token`, with the challenge header.
- [ ] T-bounds. The response for the 10,000-row learner is the same size as for a 10-row learner with the same course shape, which shows it is independent of history.
- [ ] T-flag-off. With both flags unset, `/mcp`, `/mcp/me`, `/.well-known/oauth-protected-resource*`, `/.well-known/oauth-authorization-server*` and `/api/auth/oauth2/*` answer the 0.1.105 statuses, and `loadAcademyCatalog` is not called.

### Revert matrix (filled in by task 7)

| Check removed | Test that must fail |
|---|---|
| `.strict()` on the input | T10 extra arguments |
| `userId` presence check | T10 missing identity |
| identity read from `authInfo.extra` (read an argument instead, with `.strict()` removed) | T10 IDOR |
| `not_found` branch | T-shape unknown course |
| `try/catch` around the read | T-fault throw |
| row shape check | T-fault malformed rows |
| bundle intersection (pass all rows' ids as scope) | T13 |
| per-course filter in `progressScope` | T-shape two courses |
| fixed failure log line (removed, or given the error message) | T-fault |
| catalogue-missing boot check | task 5 mount test |
| `id ASC` in `getUserAttemptLog` ORDER BY (in a scratch copy) | T12 |
| `scope` field | T-shape |
| Authorization stripping in `stripped()` | existing T10 in `academy-mcp-auth-me.test.mjs` |

## Rollback

The change is code-only and ships with both flags off, so production behaviour does not depend on it. To roll back, revert the PR's merge commit, and release-please produces the next patch tag. There is no data, schema, GitOps or secret change to undo, and no real client or token exists to revoke. If a later flag-on environment misbehaves, unsetting `ACADEMY_MCP_AUTH` unmounts `/mcp/me` entirely.
