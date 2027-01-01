# Tasks: issue-921-p1-academy-phase-3-adaptive-learning-exp

Gate: no task below starts until an independent reviewer has reviewed the frozen design and the owner has
separately approved the exact implementation scope (issue #921 governance). Task 9 is read-only and may run
in parallel under #712.

- [ ] 1. Characterization test of the current mismatch (pre-change). In `client/src/views/__tests__/mistakesDomainScope.test.ts`, use a synthetic two-domain course (mistakes `a1, a2` in domain A, `b1` in domain B) and a fixed `random` to assert that today's `/mistakes` first exercise is from A while the recommendation is B, and that the cursor key has `domain ""`. Record the command and output. — DoD: the test runs red/green as a characterization on main and its output is attached to the PR. If it cannot reproduce, STOP and report REUSE.
- [ ] 2. Add `client/src/practice/mistakesScope.ts` (`parseMistakesScope`) with the course / domain / invalid (repeated, malformed, unknown_domain, course_unavailable) rules from design.md section 1 (depends on 1). — DoD: pure unit tests cover every branch, including `domain=` empty, `domain=A&domain=A`, uppercase or URL-encoded junk, an id from another course, and the absent case.
- [ ] 3. Narrow router guard change in `client/src/router/index.ts`: leave an unselectable `course` in the query only for `/mistakes` with `domain` (depends on 2). — DoD: router tests show a selectable course is set and stripped (domain kept), an unselectable course without domain is stripped as today, an unselectable course with domain stays, and there are no redirect loops.
- [ ] 4. `MistakesView.vue`: compute the scope, the domain-filtered bundle and `practiceStorageKey(owner, course, "mistakes", domainId)`. Render the invalid-link section with no `PracticeContent`, and pass `domain-label`, `domain-id` and the domain empty message (depends on 2, 3). — DoD: the course-scope key is byte-identical to today's, the invalid state writes nothing to storage, and changing domain, course or owner remounts the session.
- [ ] 5. `PracticeContent.vue`: additive `domainId` prop. Mistakes-mode "Clear filter" goes to `/mistakes`, the domain empty state links to `/practice?domain=` and `/mistakes`, and the summary says "No mistakes left in this domain." (depends on 4). — DoD: existing PracticeView and PracticeContent snapshots are unchanged, and new snapshots cover the domain mistakes states.
- [ ] 6. `StudyPlanSection.vue`: the review link becomes `{ path: '/mistakes', query: { domain: step.domainId } }` (depends on 4). — DoD: `StudyPlanSection.test.ts` asserts the href for each review step.
- [ ] 7. MCP view `ui://academy/dashboard/1.1.2`: new `dashboard-plan-domain-widget.html` and `.mjs`, `STUDY_PLAN_DOMAIN_APP_URI` in `dashboard-widget.mjs`, registration in `mcp-me.mjs`, and `progress-tool.mjs` linking 1.1.2 when the plan is on. Add the digest line to `PUBLISHED` in `tests/academy-mcp-study-plan.test.mjs`, and update `docs/mcp-personal-dashboard.md` and `docs/mcp-apps-conformance.md` version lists (depends on 6). — DoD: digests for 1.0.0–1.1.1 are unchanged, 1.1.2 is pinned, `tests/no-model-call.test.mjs`, `academy-mcp-dashboard`, `academy-mcp-apps` and `study-plan-flag-off` pass, and with the flag off nothing new is registered.
- [ ] 8. Update `e2e/study-plan.spec.ts` and add `e2e/mistakes-domain.spec.ts` for the journey and negative cases below (depends on 4–7). — DoD: all e2e tests pass locally with the existing mocked-session fixtures, with no DB or live account.
- [ ] 9. (Parallel, read-only, #712) Finish the rollout reconciliation table in design.md. Running digest via `mctl_get_service_pods`, smoke and approval records, host conformance and reference/real-host test status, each source-pinned or UNKNOWN. Write a separately gated host test plan if real-host verification is missing. — DoD: a table handed to the responsible owner. No flag change, registration or learner-account access.
- [ ] 10. Record the baselines and the evidence pack: D01–D20 (#917 harness, expected 20/20), `tests/progress-shared.test.mjs` (expected 23/23), `npm run typecheck`, `lint`, `test:server`, client vitest and `test:e2e`, with actual commands, results, NOT TESTED items, local time and quota (depends on 1–8). — DoD: the evidence table is attached to the PR, `claude-review.yml` has no unaddressed P1/P2, and there is a CODEOWNER approval.

## Tests

Fidelity (100% required over synthetic cases)
- [ ] T1. For each domain of a synthetic 3-domain course with mistakes in at least 2 domains, and for every seed in a fixed set, the first and all queued exercises of `/mistakes?domain=X` have `domain === X` and `course_id === C`. Mode is `mistakes`.
- [ ] T2. Web journey: from the study plan, the review link for step X lands on `/mistakes?domain=X` and the first exercise is in X (e2e).
- [ ] T3. MCP 1.1.2 journey: the step review action requests `ui/open-link` `https://academy.mctl.ai/mistakes?course=C&domain=X`. Opening that URL selects C, strips `course` and shows X (widget unit test plus e2e on the URL).
- [ ] T4. URL-only fallback: when the host refuses `ui/open-link`, the button shows the full domain-scoped address (`dashboardPlanWidget.test.ts` pattern).
- [ ] T5. Unfiltered `/mistakes` (nav, course-level widget action, `?course=C` only) is unchanged: course-wide queue and session key `[owner, C, "mistakes", ""]`.

Negative and edge cases
- [ ] T6. `domain` repeated, empty, malformed, unknown, from another course, or with an unavailable `course`: the invalid state, no session, no storage write, and links to `/mistakes` and `/dashboard`.
- [ ] T7. Domain solved or stale link: domain mistakes-empty state with honest text. The recommendation counts are never displayed as the queue.
- [ ] T8. A domain with zero bundled questions shows "no published questions in this selection". Withdrawn items are absent because the bundle is build-time filtered (assert the fixture bundle excludes them).
- [ ] T9. Resume: a cursor saved under domain A is not restored under domain B, the course scope or another owner, and revealed feedback never carries over. Clearing history (epoch change) invalidates domain cursors.
- [ ] T10. Owner and course switch while on `/mistakes?domain=X` remounts the session. Guest (`owner null`) and signed-in keys are distinct.
- [ ] T11. Account vs device divergence: the plan shows mistakes in X but the device has none, so the empty state names the divergence. Device history is not modified.
- [ ] T12. Keyboard order and focus on the invalid and empty states, and the 320 px layout (extend `e2e/mobile-layout.spec.ts` pattern).
- [ ] T13. No regression: ordinary `/practice` unseen-first ordering, PracticeView snapshots, server practice and mock tests, `progress-shared` 23/23, MCP digests 1.0.0–1.1.1, CSP and `UI_META` unchanged, `no-model-call` passes.
- [ ] T14. Authorization isolation is NOT claimed from these client tests. It remains untested end to end, as the issue notes.

## Rollback

The change is client and view code only, with no data, schema or flag. Roll back by redeploying the previous
image tag (`mctl_rollback_service team=labs component=mctl-academy target_tag=<previous>`) or by reverting the
merge commit and cutting a patch release. The old MCP views 1.1.0 and 1.1.1 stay registered throughout, so
after a rollback the tool links 1.1.1 again. A host that still holds a cached 1.1.2 document can open
`/mistakes?course=C&domain=X`, and the rolled-back client ignores `domain` and shows the course-wide queue,
which is today's behavior. Device-local `localStorage` domain cursor keys are inert after
a rollback and need no cleanup.
