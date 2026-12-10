# Design: issue-653-w1b-task-10-academy-get-progress-on-mcp

## Current state

The code was read from a clone of `mctlhq/mctl-academy` at `a02e79c` (package version 0.1.105).

- **Personal transport.** `server/academy/mcp-me.mjs` defines `createPersonalMcpRouter({ verifier, config, registerTools, limits, expectedOrigin })`. It runs these guards in order:
  1. Method: POST only.
  2. Any Cookie is refused.
  3. Origin.
  4. Per-IP limiter (`meRateMax` 60/min).
  5. Exactly one `Bearer` token (`extractBearer`).
  6. Bounded body (`readBounded`, `MAX_BODY_BYTES` = 8 KiB in `server/academy/mcp-guards.mjs`), with any token in the body refused.
  7. `verifier.verify(token)` (one DB read in `server/academy/bearer.mjs`).
  8. Per-token-row limiter (`meTokenRateMax` 60/min, keyed by `mcpTokenRowId`).

  It then builds a fresh `McpServer({ name: "mctl-academy-personal" }, { capabilities: { tools: {} } })`, calls `registerTools?.(server)` and hands `stripped(request)` (Authorization removed) to `transport.handleRequest(..., { parsedBody, authInfo })`. `registerTools` is a test seam only. `mountPersonalMcp(app, deps)` does not pass one in production, so `tools/list` answers `[]`. `tests/academy-mcp-auth-me.test.mjs` "T2 ... lists no tool in production" asserts exactly that, and T10 tests identity with the injected `test_whoami`.
- **Anonymous transport.** `server/academy/mcp.mjs` provides `createAcademyMcpServer(catalog)` with exactly `academy_catalog` and `academy_course`, the `READ_ONLY` annotations, the strict zod `courseInput` built on `COURSE_ID_PATTERN`, and the helpers `ok(payload)` / `typedError(code)`. `mountAcademyMcp(app, loadCatalog, env)` calls `loadCatalog()` itself when `ACADEMY_MCP=on`.
- **Catalogue projection.** `loadAcademyCatalog(dir)` in `server/academy/catalog.mjs` reads `server/generated/{eligible-bundle.json, course-catalog.json, manifest.json}` and checks SHA-256 and size against the manifest, then the counts. It fails closed. The frozen projection exposes only `listCourses()` and `getCourse(id)`, and deliberately carries no question id. So today nothing exposes the eligible question ids with their domains, which `calculateProgressStats` needs as its scope. The bundle is parsed inside `loadAcademyCatalog` and then discarded.
- **Boot wiring.** In `server/app.mjs`, `mountPersonalMcp(app, { config: mcpAuthConfig, verifier: createBearerVerifier(...), asServerMetadata })` runs first, then `mountAcademyMcp(app, loadAcademyCatalog)`. Both are inside a try block that exits the process on failure. `assertMcpAuthConfigValid()` makes `ACADEMY_MCP_AUTH=on` without `ACADEMY_MCP=on` a boot error, so a loaded catalogue always exists when `/mcp/me` is mounted.
- **Attempt reads** (`server/db.mjs`).
  - `getUserAttemptLog(userId)` runs `SELECT id, question_id, domain, correct, attempted_at FROM attempts WHERE user_id = $1 ORDER BY attempted_at ASC, id ASC`. Its JSDoc already says `attemptedAt: Date | string`, because `pg` returns a `Date` for `timestamptz` and the memory store holds strings. Errors from `pool.query` propagate.
  - `getUserAttempts(userId)` (behind `GET /api/attempts`, `server/routes/attempts.mjs`) runs `DISTINCT ON (question_id) ... ORDER BY question_id, attempted_at DESC, id DESC`, so ties resolve to the larger `id`.
  - `tests/helpers/attempt-log-cases.mjs` (run by `attempt-log.test.mjs` and `attempt-log-memory.test.mjs`) already proves that `latestPerQuestion` over the log picks the `DISTINCT ON` row.
- **Shared projection.** `shared/progress.mjs`:
  - `latestPerQuestion` compares `new Date(a.attemptedAt).getTime()` with `>=`, so the later input row wins a tie.
  - `calculateProgressStats(bundle, attempts, domainTitles)` intersects with the bundle ids and returns `OverallProgress`.
  - The JSDoc and `shared/progress.d.mts` type `attemptedAt` as `string` only. `scripts/check-shared-types.mjs` (part of `typecheck`) requires the two to be mutually assignable.
- **Web side.**
  - `client/src/dashboard/DashboardScreen.vue` computes `calculateProgressStats(questionsForCourse(id), getStoredAttempts(), domainTitlesFor(id))`.
  - `questionsForCourse` (`client/src/services/contentBundle.ts`) filters `client/src/content-bundle.json` by `course_id`.
  - `domainTitlesFor` (`client/src/services/courseCatalog.ts`) maps `mock.domains[].id -> title` of the course catalogue.
  - `scripts/build-content-bundle.mjs` writes the client bundle and the `server/generated/` copy from the same bytes. So the server projection and the web scope are the same set by construction.
  - Local rows can be guest rows, rows without `optionId` (pre-#208), `serverRejected` rows or unsynced rows (`client/src/services/progressStore.ts`). The server never sees any of them.
- **Grading.** `POST /api/attempts` grades with `server/questions.mjs` (`gradeAttempt`), the all-status bank. Rows for later-retired questions therefore exist in `attempts` and must be excluded at read time by the bundle intersection.
- **Indexes and limits.** `migrations/1754800000000_drop_attempt_course_id.mjs` dropped the only composite index on `attempts(user_id, ...)`, and no other migration indexes `attempts.user_id`. `POST /api/attempts` has no rate limit (`server/app.mjs` limits only `/api/reports` and the OAuth token and revoke endpoints), so the number of attempt rows per learner is unbounded.

Deployed state checked:

- `mctl_get_service_status(team=labs, service=mctl-academy)` showed image tag `0.1.105`, host `academy.mctl.ai`, Argo CD Healthy/Synced, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml` showed `image.tag: "0.1.105"`, memory request 256Mi and limit 512Mi. The `env:` block holds only `MCTL_ACADEMY_STATS_ADMINS`, and `PUBLIC_BASE_URL` comes from a secret key. No `ACADEMY_MCP` or `ACADEMY_MCP_AUTH` entry is present, so both flags are off in the deployed environment.
- The #637 proposal (`agents-state/mctl-academy/proposals/issue-637-.../design.md`, "W1b-impl" item 7 and "Parity definition") and the #650 proposal (`issue-650-.../`, which defers T12-T14 to task 10) were read in the local gitops checkout.
- **Gap:** mctl-gitops commit `fb7ca4e0463bf547b61c0089a4914b474049f66f` is not in the local checkout (`git cat-file` failed), so the original T10-T14 text could not be read. The definitions in issue #653 are used instead (see Open questions in requirements.md).

## Proposed solution

### 1. Internal progress scope on the catalogue projection (`server/academy/catalog.mjs`)

While the bundle is already being iterated inside `loadAcademyCatalog`, build a second frozen, internal map: `courseId -> { questions: Object.freeze([{ id, domain }, ...]), domainTitles: Object.freeze({ [domainId]: title }) }`.

- `domainTitles` comes from the same validated `mock.domains` used for `getCourse`.
- Each question entry holds only `id` and `domain`. No stem, option or source.
- Validate `q.id` as a non-empty string and reject duplicate ids (fail closed, like the other checks).

Expose it as `progressScope(courseId)`, which returns the frozen entry or `undefined`. A known course with zero eligible questions returns `{ questions: [], domainTitles }`.

`listCourses` and `getCourse` stay byte-identical. The anonymous tools never call `progressScope`, so `/mcp` gains no question id. A test pins this by deep-equal against the 0.1.105 outputs.

### 2. The tool (`server/academy/progress-tool.mjs`, new)

```js
export const PROGRESS_SCOPE = "server_recorded_attempts";
export function registerProgressTool(server, { catalog, getUserAttemptLog }) { ... }
```

- **Name:** `academy_get_progress`. The title is "Your progress in a course", and the description says the counts cover only attempts recorded on the server.
- **Input:** `z.object({ courseId: z.string().min(1).max(64).regex(COURSE_ID_PATTERN) }).strict()`, the same shape as `courseInput` in `mcp.mjs`. Move `READ_ONLY`, `ok` and `typedError` into a small shared module `server/academy/mcp-result.mjs`, imported by both `mcp.mjs` and the new file, so the anonymous tools' output bytes stay unchanged.
- **Handler, `async ({ courseId }, extra)`, in this order:**
  1. `const userId = extra?.authInfo?.extra?.userId`. If it is not a non-empty string, return `typedError("unauthorized")`.
  2. `const scope = catalog.progressScope(courseId)`. If there is none, return `typedError("not_found")`. Both checks run before any database read.
  3. `let log; try { log = await getUserAttemptLog(userId) } catch { return unavailable() }`. `unavailable()` writes the one fixed line `[mcp] academy_get_progress: progress_unavailable` with `console.error` and returns `typedError("progress_unavailable")`. The caught error is neither logged nor returned, because its message could carry SQL details.
  4. Check the shape of `log`: it must be an array, and every row must have a string `questionId`, a boolean `correct` and an `attemptedAt` (Date or string) with a finite `new Date(x).getTime()`. Otherwise return `unavailable()`. A partial or corrupt read is never treated as zero progress.
  5. `const stats = calculateProgressStats(scope.questions, log, scope.domainTitles)`.
  6. `return ok({ ...stats, scope: PROGRESS_SCOPE })`.
- **Dependencies are injected.** `getUserAttemptLog` is passed in, which defaults to the `server/db.mjs` export at the mount site. Tests can then inject a throwing or malformed reader to prove step 3 and step 4.
- **Identity.** The handler never reads `extra.requestInfo`, headers or `authInfo.token`, which is a placeholder anyway. The input schema has no identity field, so the only identity path is `authInfo.extra.userId`, which `bearer.mjs` sets from the token row.
- **Output.** The output is only `OverallProgress` (counts, percentages, and `domainProgress` with `domainId`/`domainTitle`) plus `scope`. It contains no user id or question id.

### 3. Production registration (`server/academy/mcp-me.mjs`, `server/app.mjs`)

- `mountPersonalMcp(app, deps)` gains `deps.catalog` (the loaded projection) and `deps.getUserAttemptLog`. The production `registerTools` becomes `(server) => registerProgressTool(server, { catalog, getUserAttemptLog })`.
- `mountPersonalMcp` throws when the auth config is on and it has neither `deps.catalog` nor `deps.registerTools`, so a wiring mistake fails at boot and not on the first call.
- The existing `deps.registerTools` stays as a test override. When it is set, it replaces the production registration, so the `test_whoami` tests in `academy-mcp-auth-me.test.mjs` keep working.
- `createPersonalMcpRouter` is unchanged apart from its doc comment. It still registers only what it is given.
- Update the file header: "registers exactly `academy_get_progress` in production".
- `server/app.mjs` loads the catalogue once: `const academyCatalog = process.env.ACADEMY_MCP === "on" ? loadAcademyCatalog() : undefined`, inside the existing fatal-on-failure try block. It passes the catalogue to `mountPersonalMcp` and to `mountAcademyMcp`.
- `mountAcademyMcp(app, loadCatalog, env)` keeps its signature and is called as `mountAcademyMcp(app, () => academyCatalog)`. Existing callers and tests stay valid, and the projection is shared rather than loaded twice.
- With both flags off, nothing is loaded or mounted, exactly as on 0.1.105.

### 4. Types carry-forward from #645 (`shared/progress.mjs`, `shared/progress.d.mts`)

- Widen `attemptedAt` to `string | Date` in the `@template` of `latestPerQuestion` and in the `attempts` parameter of `calculateProgressStats`, in both files. Update the module header, because the server is now a real consumer.
- **Behaviour for a `Date`.** `latestPerQuestion` reads `attemptedAt` only through `new Date(x).getTime()`. That returns the same millisecond for a `Date` and for its ISO string, so the tie rule and the result are identical. `calculateProgressStats` does not read `attemptedAt` otherwise, and returns no timestamp.
- **Sub-millisecond ties.** `pg` truncates `timestamptz` microseconds to milliseconds in a `Date`. Two rows that differ only in microseconds therefore compare equal in JS. They still arrive in true `(attempted_at, id)` order from SQL, so `>=` picks the last row, which is the `DISTINCT ON` row. T12 pins this case.
- **Client consumers.** They (`progressStore.ts` `QuestionAttempt.attemptedAt: string`, `calculateStudyStreak`'s `.slice(0, 10)`) only ever hold strings from JSON, and widening a parameter type does not change them. `tsc` accepts their string arrays against the wider constraint. No consumer behaves differently. The PR states this.

### 5. Bounds

Cost of one `tools/call` on `/mcp/me`:

- **Reads.** There is one token verification read, which already exists. There is one `getUserAttemptLog` read of all of the learner's rows across all courses: N rows of about 5 columns each, roughly 150-200 bytes per row in JS. With no index on `attempts.user_id`, this is a sequential scan of `attempts`, the same plan as `GET /api/attempts` today.
- **Compute.** CPU is O(N + bundle size).
- **Response.** The size is O(domains of the course), about 250 bytes per domain plus about 200 bytes of totals. It is independent of N, so it is under 2 KiB for current courses. The PR measures it on the fixture.
- **Request.** The request is at most 8 KiB (`MAX_BODY_BYTES`), unchanged.

Are the existing limits enough?

- The per-IP and per-token limits (60/min each) bound calls, but not rows per call.
- Rows per learner are not bounded, because `POST /api/attempts` is not rate limited.
- For realistic histories (thousands of rows), one call is a few MB of transient memory at most, under the 512Mi limit. Only the learner's own token can trigger it, and only for their own rows.
- The limits are therefore enough for this flag-off synthetic slice. They are not a guarantee against a learner who inflates their own history.
- The PR includes a measured number for a synthetic learner with 10,000 rows (rows read, heap delta, latency, response bytes).
- An index on `attempts(user_id)` and either a row cap that fails closed or SQL-side aggregation are recorded as G1b-issue prerequisites. They are not built here, because this slice allows no migration.

### 6. Tests (new file `tests/academy-mcp-progress.test.mjs`, added to `test:server`)

The tests reuse `createThrowawayDb`, `makeFlow`, `pkce`, `writeGeneratedFixture` and the console and fetch capture pattern of `tests/academy-mcp-auth-me.test.mjs`. The T2 assertion in that file changes from `[]` to `["academy_get_progress"]`. See tasks.md for T-numbers and the revert matrix.

## Alternatives

- **Use `getUserAttempts` (the `DISTINCT ON` read) instead of the log.** It would make tie parity trivial. It was rejected because the accepted #637 design, item 7, names `getUserAttemptLog` plus the shared `latestPerQuestion`. That way the web and MCP run the same reduction code, and the tie rule is proved, not assumed (T12).
- **Filter in SQL** (`WHERE user_id = $1 AND question_id = ANY($2)` with the course's ids) **or aggregate in SQL.** This would read fewer rows. It was rejected for this slice for two reasons. It changes the `getUserAttemptLog` contract that #645 proved. It also moves part of the projection out of `shared/progress.mjs`, which weakens the parity claim. It is recorded under Bounds as a G1b-issue option.
- **Expose the bundle through `getCourse` or a new anonymous field.** It was rejected because it would leak question ids on the anonymous `/mcp`, whose projection is an allowlist by design. `progressScope` is internal and never serialized.
- **Read `server/questions.mjs` for the scope.** This is forbidden by the gate, because the all-status grader would put retired items into denominators.

## Platform impact

- **Migrations.** None. **GitOps/Vault/Portal/ZITADEL:** none. **Deploy:** none by the implementer. The next release-please tag ships the code with both flags off.
- **Backward compatibility.** With the flags off, nothing new is loaded or mounted, and `/mcp`, `/mcp/me`, the well-known routes and `/api/auth/oauth2/*` keep their 0.1.105 statuses (asserted by `tests/academy-flag-off.test.mjs` and the auth-boot tests). The anonymous `/mcp` outputs are byte-identical. `GET /api/attempts`, guest, offline and sync behaviour are untouched: no client file changes except the type widening in `shared/`.
- **Resources.** There is one extra frozen map per course of `{ id, domain }` pairs, only when `ACADEMY_MCP=on`. That is negligible (current bundle hundreds of items).
- **Risks and mitigations.**
  - *IDOR.* There is no identity argument (`.strict()`), identity comes from the token row only, and T10 has a revert matrix.
  - *Silent zero progress on a DB fault.* A typed `progress_unavailable` plus a shape check, and T-fault tests that inject a throwing and a malformed reader.
  - *Leak of question ids via the anonymous endpoint.* `progressScope` is not used by `mcp.mjs`, and a deep-equal test guards it.
  - *Unbounded history cost.* The cost is measured and stated, and the follow-up is recorded for G1b-issue.
  - *Logs.* The only new log line is the fixed failure line, and T11 scans all console output for tokens, hashes, user ids, e-mails and fixture question text.
