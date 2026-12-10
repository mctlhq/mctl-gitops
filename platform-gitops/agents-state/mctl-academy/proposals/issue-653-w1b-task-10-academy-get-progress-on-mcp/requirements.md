# W1b task 10: academy_get_progress on /mcp/me (flag off, synthetic proof only)

## Context

Issue #653 (child of #637, epic #634) authorizes a proposal for W1b task 10. 0.1.105 is live with `ACADEMY_MCP_AUTH` off. `/mcp/me` exists behind that flag (#650), but production code registers no tool on it: `createPersonalMcpRouter` in `server/academy/mcp-me.mjs` calls only the `registerTools` test seam, so `tools/list` answers `[]`. This slice adds the first and only personal tool, `academy_get_progress({ courseId })`. It returns the authenticated learner's per-course progress, computed by the shared `calculateProgressStats` in `shared/progress.mjs` over the learner's server-recorded attempt log (`getUserAttemptLog` in `server/db.mjs`) and the validated eligible bundle that `server/academy/catalog.mjs` already loads.

The binding gates are the accepted #637 proposal (design.md "W1b-impl" item 7 and "Parity definition") and the amended #650 proposal. The slice is proved with synthetic users, clients and tokens on a throwaway database only. Nothing changes in any deployed environment: `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay off, and with the flags off every route behaves as on 0.1.105.

## User stories

- AS a signed-in learner using a pre-registered MCP host I WANT to ask for my progress in one course SO THAT the host can discuss my weak domains without my e-mail, name or answers leaving Academy.
- AS the platform owner I WANT the tool to read identity only from the verified token row SO THAT no argument can select another learner (no IDOR).
- AS a reviewer I WANT MCP progress to deep-equal the web dashboard for server-recorded attempts, with a revert matrix for every negative test, SO THAT parity and the guards are proved on evidence.
- AS an operator I WANT the cost of one call stated and bounded SO THAT a learner with a large history cannot make the endpoint expensive.

## Acceptance criteria (EARS)

Registration and surface

- WHILE `ACADEMY_MCP_AUTH` is on and its config is valid, THE SYSTEM SHALL list exactly one tool on `/mcp/me`, `academy_get_progress`, with the annotations `readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false`.
- WHILE `ACADEMY_MCP=on`, THE SYSTEM SHALL list exactly `academy_catalog` and `academy_course` on the anonymous `/mcp`, and their outputs SHALL be byte-identical to 0.1.105 for the same generated artefacts.
- WHILE `ACADEMY_MCP_AUTH` is not exactly `on`, THE SYSTEM SHALL mount nothing new and answer `/mcp/me`, the well-known routes and `/api/auth/oauth2/*` with the same statuses as 0.1.105.
- THE SYSTEM SHALL declare the input as a strict object with one required property `courseId` (string, length 1-64, matching `COURSE_ID_PATTERN`) and no additional properties. No user id, e-mail or account argument SHALL exist.

Identity

- WHEN `academy_get_progress` is called, THE SYSTEM SHALL take the learner identity only from `extra.authInfo.extra.userId`.
- IF `extra.authInfo.extra.userId` is missing or not a non-empty string, THEN THE SYSTEM SHALL return the typed error `{ error: { code: "unauthorized" } }` with `isError: true`, and SHALL not read the attempt store.
- IF the call carries any argument other than `courseId` (for example `userId`, `email`, `accountId`), THEN THE SYSTEM SHALL refuse it with an input validation error and SHALL not read the attempt store.

Data and output

- WHEN called with a known `courseId`, THE SYSTEM SHALL return `calculateProgressStats(eligibleQuestionsOf(courseId), getUserAttemptLog(userId), domainTitlesOf(courseId))` plus `scope: "server_recorded_attempts"`, as both `structuredContent` and a JSON text block.
- THE SYSTEM SHALL take the question scope and domain titles only from the in-memory projection built by `loadAcademyCatalog` (`server/generated/eligible-bundle.json` and `course-catalog.json`, hash-checked), and never from `server/questions.mjs`.
- THE SYSTEM SHALL return no e-mail, name, user id (own or foreign), question id, question text, option, explanation or source in the output. The top-level keys SHALL be exactly the `OverallProgress` keys plus `scope`.
- IF `courseId` matches the pattern but names no course in the catalogue, THEN THE SYSTEM SHALL return the typed error `not_found` and SHALL not read the attempt store.
- WHEN the learner has no attempt rows, THE SYSTEM SHALL return zero counts (`totalAttempted: 0`, every domain with `attemptedQuestions: 0`), not an error.
- IF the attempt read throws, or returns a value that is not an array of rows each with a string `questionId`, a boolean `correct` and a parseable `attemptedAt`, THEN THE SYSTEM SHALL return the typed error `progress_unavailable` and SHALL never return zero progress for that call.
- IF the catalogue projection fails to load at boot while either flag is on, THEN THE SYSTEM SHALL refuse to start, as `loadAcademyCatalog` already does.
- WHEN a call ends in `progress_unavailable`, THE SYSTEM SHALL write exactly one fixed `console.error` line, `[mcp] academy_get_progress: progress_unavailable`, with no interpolated value and no error message. `apiErrorLog` covers only `/api/*` responses with status 400 or higher, so without this line a failing attempt read is invisible to an operator.
- THE SYSTEM SHALL log nothing else for a tool call: no tool argument, user id, e-mail, token or stats.
- IF `ACADEMY_MCP_AUTH` is on and `mountPersonalMcp` has neither a catalogue projection nor the test-only `registerTools` override, THEN THE SYSTEM SHALL refuse to start.
- THE SYSTEM SHALL count only the questions of the requested course: attempts on another course's questions change no number.
- THE SYSTEM SHALL make no outbound network request while serving the tool.

Parity (server-recorded attempts only)

- WHEN two attempt rows of one question share an `attempted_at`, THE SYSTEM SHALL count the row with the larger `id`, which is the row `GET /api/attempts` (`getUserAttempts`) returns, and SHALL return the same result on every repetition.
- WHEN attempt rows reference a retired question or a question id unknown to the eligible bundle, THE SYSTEM SHALL exclude them from every count, as the web dashboard does, and SHALL leave the rows themselves unchanged.
- WHILE a device holds guest rows, pre-#208 rows (no `optionId`), `serverRejected` rows or unsynced offline rows, THE SYSTEM SHALL return the same MCP output as without them. After `syncFromServer` on a device whose log holds only server rows, the web `calculateProgressStats(courseBundle, undefined, domainTitles)` SHALL deep-equal the MCP output without `scope`.

Types

- THE SYSTEM SHALL widen `attemptedAt` to `string | Date` in the JSDoc of `shared/progress.mjs` (`latestPerQuestion`, `calculateProgressStats`) and in `shared/progress.d.mts`. `bun run typecheck`, including `scripts/check-shared-types.mjs`, SHALL pass.

Bounds

- WHEN one call is served, THE SYSTEM SHALL perform one token verification read (existing) and one attempt-log read of the learner's rows, and SHALL return a response whose size depends on the course's domain count only, not on the history size.
- THE SYSTEM SHALL keep the existing per-IP (`meRateMax` 60/min), per-token (`meTokenRateMax` 60/min) and 8 KiB request-body limits unchanged.

## Out of scope

- Any GitOps, Vault, Portal or ZITADEL change, any migration (including an index on `attempts.user_id`), and any deploy by the implementer. `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay off everywhere.
- Registering a real client or issuing a real token.
- Any change to guest, offline or sync behaviour of the web client, or to `GET /api/attempts`.
- W1b tasks 5 (operator client script), 6 (consent page), 11 (connected apps), 12 (docs and PRIVACY.md) and 13 (test list wiring beyond what this slice needs to run its own tests).
- `academy_dashboard`, review or recommendation tools, and any write over MCP.
- An `outputSchema` on the tool (left for a later slice; the key set is enforced by tests).

## Open questions

- The original T10-T14 wording (`tasks.md` of the #637 directory at mctl-gitops `fb7ca4e`) was checked in review. The clauses the first draft did not carry (T10 deleted user and ZITADEL account, T11 code and verifier, T12 100 repetitions) are now in tasks.md. Resolved.
- The issue's consent-flow e2e test needs a consent step. Task 6 (consent page) is deferred, so the test drives the provider's consent endpoint directly through the existing `tests/helpers/mcp-oauth-flow.mjs` (`makeFlow`), as #650 does. It does not use a UI.
- `attempts` has no index on `user_id` today: the composite index was dropped in `migrations/1754800000000_drop_attempt_course_id.mjs`. So one call costs a scan of `attempts`, the same as `GET /api/attempts` today. No migration is allowed here, and adding an index is recorded as a prerequisite for G1b-issue. This proposal does not decide it.
- The typed error code for a missing identity is not named by the issue. This proposal uses `unauthorized`, matching the router's existing 401 code.
