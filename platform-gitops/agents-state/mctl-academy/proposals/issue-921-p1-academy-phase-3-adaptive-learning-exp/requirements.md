# Academy Phase 3, P1 first slice: domain-scoped Review Mistakes from study-plan recommendations

## Context

Issue #921 (Phase 3 of Adaptive Learning Experience, #917) asks for a bounded,
reviewable design that makes a study-plan recommendation take the learner to
the exact course + domain + mode recommended. Today the Web study plan
(`client/src/dashboard/StudyPlanSection.vue`) and the MCP study-plan views
(`server/academy/dashboard-plan-widget.html`,
`server/academy/dashboard-plan-compact-widget.html`) send a domain-specific
"Review mistakes" step to `/mistakes` or `mistakes?course=<id>` with no domain.
`client/src/views/MistakesView.vue` scopes only by course and uses the
domainless cursor key `practiceStorageKey(owner, course, "mistakes")`, so the first
exercise is drawn at random from open mistakes in all of the course's domains. Sibling
"Practise this domain" links already carry `domain`, and `PracticeView.vue`
already filters by domain and keys its cursor by domain.

The owner gave a GO for research/design only. It is not a GO for implementation,
merge, rollout or DevLoop intake. The deterministic recommendation policy stays
as it is (KEEP_BASELINE): no new inference, provider, service, dependency, DB
schema, telemetry or paid API. This proposal specifies the smallest client and
view change. It reuses the existing route, the build-time eligible bundle, the
device-local latest-attempt rule and the scoped cursor conventions. It also
records the rollout-reconciliation inventory that is a read-only parallel task
under #712. Verdict: READY_FOR_INDEPENDENT_REVIEW.

## User stories

- AS a learner following the Web study plan I WANT "Review mistakes" on a domain step to open only that domain's mistakes SO THAT the practice I do matches the recommendation.
- AS a learner using the MCP App dashboard (current linked compact view) I WANT the step's review link to open the same domain-scoped page SO THAT host and Web journeys agree.
- AS a learner using ordinary navigation I WANT `/mistakes` to keep reviewing all of the course's mistakes SO THAT nothing I rely on changes.
- AS a learner who opens a stale, malformed or wrong-course link I WANT an honest explanation and a safe next step SO THAT I am never silently shown a different set of questions.
- AS an Academy maintainer I WANT the change to stay inside existing contracts (immutable view URIs, build-time eligibility, device-local cursor keys) SO THAT the A9 approvals and content rules stay valid.

## Acceptance criteria (EARS)

Scope and fidelity

- WHEN a learner opens `/mistakes?domain=<id>`, and `<id>` is a domain of the current course (per `findCourse(course).mock.domains`), THE SYSTEM SHALL build the review queue only from that course's bundled questions with `domain === <id>` whose latest device attempt is incorrect.
- WHEN a domain-scoped review queue is shown, THE SYSTEM SHALL show the domain title in the practice context line and SHALL offer a "Clear filter" link to `/mistakes` (not `/practice`).
- WHEN a learner activates "Review mistakes" on a Web study-plan step, THE SYSTEM SHALL navigate to `/mistakes?domain=<step.domainId>`.
- WHEN a learner activates the review action on a step in the MCP study-plan view the tool links, THE SYSTEM SHALL request `ui/open-link` for `<SITE>mistakes?course=<courseId>&domain=<encoded domainId>`.
- WHEN the Academy router receives `?course=<id>` that the learner can select, THE SYSTEM SHALL select that course before the domain is validated, so a domain is always validated against the course the link named.
- WHILE no `domain` query is present, THE SYSTEM SHALL render `/mistakes` exactly as today: the course-wide queue and the same session key `[owner, course, "mistakes", ""]`.
- WHILE a course-level "Review mistakes in Academy" action is shown (not a step action), THE SYSTEM SHALL keep linking `mistakes?course=<id>` without a domain.

Validation (never silently widen)

- IF `domain` is repeated (an array in the route query), THEN THE SYSTEM SHALL show the invalid-link state and SHALL NOT start or resume a session.
- IF `domain` is present but empty or does not match `^[a-z0-9][a-z0-9-]{0,63}$`, THEN THE SYSTEM SHALL show the invalid-link state and SHALL NOT start or resume a session.
- IF `domain` is well formed but is not a domain of the current course, THEN THE SYSTEM SHALL show the invalid-link state naming the current course, with no session.
- IF a `/mistakes` link carries both `domain` and a `course` the learner cannot select, THEN THE SYSTEM SHALL show the invalid-link state ("this link is for a course that is not available here") and SHALL NOT validate the domain against the remembered course.
- WHEN the invalid-link state is shown, THE SYSTEM SHALL offer "Review all mistakes in this course" (`/mistakes`) and "Open progress" (`/dashboard`) as explicit learner choices, never as an automatic redirect.

Session, resume and empty states

- WHILE a domain scope is active, THE SYSTEM SHALL key the device cursor as `practiceStorageKey(owner, course, "mistakes", domainId)` and remount the session when owner, course or domain changes, so no cursor or revealed feedback from another domain, course or owner is reused.
- WHEN the domain scope has bundled questions and no open mistakes on this device, THE SYSTEM SHALL show the existing "No mistakes to review" state with domain-specific text and links to `/practice?domain=<id>` and the unfiltered `/mistakes`.
- WHEN a domain-scoped pass completes with no mistakes left, THE SYSTEM SHALL say "No mistakes left in this domain." and SHALL compute this from the current device progress (`getStoredAttempts`/`latestPerQuestion`), never from the recommendation's counts.
- WHEN the domain has no bundled (eligible) questions, THE SYSTEM SHALL show the existing "There are no published questions in this selection yet." state.
- WHILE showing domain-scoped review, THE SYSTEM SHALL draw questions only from `client/src/content-bundle.json` via `questionsForCourse`, so withdrawn or unauthorized content cannot appear (build-time eligibility; no runtime evidence check added).
- WHILE device progress and account-saved attempts differ, THE SYSTEM SHALL NOT overwrite or synchronize device history to make them agree. The domain empty state SHALL say that the study plan counts account-saved attempts, which can differ from this device.

Compatibility and contracts

- WHILE the MCP views `ui://academy/dashboard/1.0.0`–`1.1.1` are registered, THE SYSTEM SHALL serve them byte-identically (digests in `tests/academy-mcp-study-plan.test.mjs` unchanged). The domain-aware link SHALL ship only in a new version, `ui://academy/dashboard/1.1.2`, which `progress-tool.mjs` links when the plan is on.
- WHILE this change is deployed, THE SYSTEM SHALL NOT change the `ai.mctl.academy/plan` or `ai.mctl.academy/recommendation` `_meta` payloads, tool text, tool list, CSP allowlists, ranking (`studyPlan`, `byNeed`), scoring, attempts API, server practice/mock sessions or DB schema.
- WHILE no domain is selected, THE SYSTEM SHALL leave ordinary Practice (`/practice`) ordering (unseen first) and behavior unchanged.

## Out of scope

- Any repository code change or PR under this issue. This is the reviewable design. Implementation needs independent review and separate owner approval of the exact scope.
- P2 slices: deterministic reason text, progress-consistency hardening across sync/clear/account switch, closed-loop synthetic measurement under #714. These are noted for sequencing only.
- Changing ranking, the weighted-gap comparator (#918), A4/A6 ownership, the eligible denominator or question/source rights.
- Server-side Review Mistakes sessions. `ServerPractice`/`PagePractice` supports only `remaining|all`, and `/mistakes` stays the device-local queue.
- A new full-plan successor view (a 1.1.0 successor). See Open questions.
- Changing `PracticeView.vue` domain handling (it treats a repeated or unknown `domain` as "no filter" or "empty"). This is observed and recorded, not changed here.
- Turning flags on or off, accessing live learner accounts, host registrations, telemetry or retention measurement.
- Changes to `/mcp` (anonymous) tools, the catalog view, llms.txt or listings, apart from the doc line that lists view versions.

## Open questions

- Full-plan view: `ui://academy/dashboard/1.1.0` is registered for hosts that cached it but is no longer linked by `progress-tool.mjs` (it links 1.1.1). Under the immutable-URI rule it cannot gain the domain link. This proposal ships one new linked version (1.1.2, compact layout). Should the owner also want a non-linked full successor (1.1.3)? It would be dead weight unless a host pins the full layout. Assumed: no.
- Empty-state wording for device vs account divergence: the proposal adds one sentence pointing at the study plan's account source. Does the owner/A9 reviewer accept the wording, given A9-D6 (no new learner inputs or persistence)? It adds neither.
- Wrong-course protection depends on the router guard leaving an unselectable `course` in the query for `/mistakes?…&domain=…` only. Confirm this narrow guard change is acceptable. The alternative is a guard-set history state flag.
- The issue pins main 4ffd1f44 and release 0.1.167. This run's clone is a shallow checkout of d9521e19 (0.1.170), and 4ffd1f44 is not present in it. The cited files were re-read at d9521e19 and still show the mismatch. A reviewer should confirm that nothing between 0.1.167 and 0.1.170 touched the mistakes route.
- D01–D20 (#917) fixtures are not in this repository, and the shared progress tests (`tests/progress-shared.test.mjs`, 23 cases) were NOT RUN in this read-only run because `node_modules` is absent. The baselines are expected 20/20 and 23/23 but unrecorded here.
- Rollout reconciliation (#712): running pod image digest, smoke results, approval records and host conformance were not observed (see design.md). They stay UNKNOWN until the responsible owner/ops reconcile them.
