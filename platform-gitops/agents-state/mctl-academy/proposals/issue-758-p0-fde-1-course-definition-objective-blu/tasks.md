# Tasks: issue-758-p0-fde-1-course-definition-objective-blu

## Amendment: gated execution checklist

This block supersedes the old naming, tests and batching instructions
below. An owner grant on the digest that contains this block authorizes
one FDE-1 pull request with steps 1 to 5 of this block and tasks 1 to 7 and
T1 to T5 below: the course definition, the objective blueprint, the evidence
map, the legal text and their tests. Where a task and this block disagree,
this block applies. The grant on the earlier text must
not be used. Task 8 below is answered: see the owner decisions in
requirements.md. Implement and open the pull request normally. It can merge
on its own, because an independent course without published questions is in
no public artifact (step 3).

1. On pinned Academy main audit consumers; add explicit independent
   track with no prepares_for, legacy certification default and
   conditional validation. Require unchanged legacy/vendor-negative
   fixtures and a failing-before change test using the actual served
   independent title in llms.txt. The old equals-title acceptance
   test is replaced, not weakened.
2. Add public non-certification summary and test it in web and MCP
   catalog plus served llms.txt; keep raw private metadata absent and
   mock unavailable. Steps 1 and 2 test the served title and summary with a
   fixture that has one published question (step 3). Run `npm run test:content`, `npm run test:server`,
   and the pinned repository's client/e2e and content-policy gates.
3. Leave an independent course with no published questions out of every
   public artifact. Do it once, where `scripts/build-content-bundle.mjs`
   builds the catalog, so that the web and MCP catalog, sitemap, `/llms.txt`
   and course page follow from it. It depends only on `track` and the number
   of published questions; add no flag and no list of ids. A question file
   that cannot be read or validated fails the build, as today; it never
   counts as zero. The same holds for finding the files: a question directory
   that is missing or cannot be listed completely fails the build before any
   count is used, and a test proves it. An empty directory that was listed is
   a real zero. Test that (a) the empty independent fixture is in none of
   these artifacts, (b) with one published question it is in all of them, and
   (c) an empty certification course still shows "Coming soon". Show that (a)
   fails without the rule. Also build the real content once and record in the
   pull request that the course id and title are in no public artifact. That
   check is not a permanent test, because the first FDE question changes it.
   Publishing keeps its existing gate: the content lint accepts a published
   question only with an independent reviewer's receipt for its exact
   `content_sha256`.
   Also test explicit FDE scope vs unscoped weekly selection with one
   published FDE fixture. The scoped-only guard is part of FDE-1, so it is on
   main before the first FDE question. It needs no separate rollout:
   `scripts/replenish-prepare.mjs` is run by `content-replenish.yml` from the
   same checkout of main whose questions it reads.
4. Propose a linked FDE-1b research work item for D1/D5/D8 evidence
   coverage, licensing/retention and applied workflow evidence. No new
   capture, allowlist, authored question, runtime deployment or
   source admission from FDE-1 approval. Do not call FDE-2 complete
   with held domains; retain independent acceptance gates.
5. Validate FDE-2 arithmetic: 16 + 20 + 20 + 20 + 4, at most 20 per
   PR; last two are evidence-gated. Coordinate #749 without weakening
   the requirement to verify balanced stored answer positions.

All tasks land in **one** FDE-1 PR from a feature branch (for example
`feat/fde-1-course-map`; never `main`, no leading `_`). The PR has no question
files, no source captures, no `ALLOWED_SOURCES` or allowlist-table change, and
no deployment. It carries the CONTENT-POLICY attestation and needs CODEOWNERS
approval (`@mashkovd`) because it touches `/content/`, `/SOURCES.md` and
`/LEGAL.md`. Code changes go through `claude-review.yml` with no unaddressed
P1/P2.

- [ ] 1. Add `content/courses/forward-deployed-ai-engineer.yaml` per design.md
  section 1. That means id, `prepares_for` equal to `title`, a description
  and disclaimers that say "independent track, not a certification", mock
  40/80, eight domains with weights 15/20/15/15/10/10/10/5 and
  `mock_questions` 6/8/6/6/4/4/4/2, and the 39 `fde-` objectives with titles
  exactly as in the design.md section 2 table. — DoD: `npm run lint:content`
  passes. No summary, domain title or objective title contains "Forward-Deployed
  AI Engineer". Objective wording is original (no text from the #757
  screenshots or any article).
- [ ] 2. Add `content/coverage/forward-deployed-ai-engineer.yaml` (depends on 1)
  with every objective once, `reviewed_at` set to the PR date, the
  strength/status/volatile/note fields and the `existing:` sources from the
  design.md section 2 table. Held objectives get `sources: []`. Mark these
  `volatile: true`: fde-workload-sizing, fde-cost-value-estimate,
  fde-capacity-scaling, fde-rate-limit-resilience, fde-cost-governance and
  fde-multi-model-routing. — DoD: the coverage lint passes (each objective
  listed once, every URL allowlisted, every `existing` id resolves to the
  same URL). `content/capture-manifest.yaml` is unchanged.
- [ ] 3. Add `docs/content/forward-deployed-ai-engineer-coverage.md` (depends
  on 2). Include counts (13 strong / 16 partial / 10 held), the per-domain
  quota feasibility, the candidate-host table C1-C6 with the observed HTTP
  results and licence notes, the MVP (80) and full-bank (300) per-domain
  targets, the FDE-2 batch plan and the #749 dependency. — DoD: every URL in
  it was either recorded in an existing source record or probed and marked
  as a candidate. No candidate URL appears under `content/`.
- [ ] 4. Update `LEGAL.md` with an "Independent tracks" section, and
  `SOURCES.md` with a course-specific matrix row (primary
  `docs.tokenfactory.nebius.com`, secondary `docs.nebius.com`,
  `docs.tavily.com`; exclusions: pricing tables, exam guides, the #757
  screenshots). — DoD: the allowlist table and `ALLOWED_SOURCES` are
  unchanged. The diff contains only those two additions.
- [ ] 5. Add `"forward-deployed-ai-engineer": "docs.tokenfactory.nebius.com"` to
  `COURSE_PRIMARY_HOST` in `scripts/discover-docs.mjs`. — DoD: the
  `llms.txt` index list (lines 63-65) is unchanged, and
  `tests/discover-docs.test.mjs` passes.
- [ ] 6. Add tests T1-T4 (depends on 1). — DoD: `npm test` and the client
  vitest suite pass.
- [ ] 7. Regenerate and verify (depends on 1-6). Run `npm run build:preview`
  and the e2e suite. Confirm that the generated
  `client/src/course-catalog.json` and the sitemap do not contain the course.
  With one published fixture question they do, with 8 domains. Generated files
  are not hand-edited. — DoD: CI green. A reviewer checks the course page and
  the course switcher at desktop and mobile width with 8 domains, using that
  fixture.
- [ ] 8. Hold the merge until the owner has answered open questions 2
  (`prepares_for` convention) and 3 (coming-soon visibility). Record their
  answers in the PR description. — DoD: owner decision recorded.
  CODEOWNERS approved.

Follow-ups, each needing separate approval (not part of this PR):

- FDE-1b: one allowlist PR per approved host, C1 (`modelcontextprotocol.io`,
  scoped to one dated spec version) first. Each has a retention review,
  scope, an `ALLOWED_SOURCES` `pathPattern`, a capture through
  `capture-sources.yml`, then a coverage update that moves held objectives
  to open.
- FDE-2: questions in batches of at most 20, following the
  `docs/content-operations.md` manual flow, with independent reviewer
  receipts pinned to `content_sha256` and balanced answer positions (#749).
- FDE-3: verify mock availability and catalog on web and MCP. Reuse the
  #710 runtime. No new session code.
- FDE-4: lesson/case schema v2 (`course_id`, unbounded domain pattern).

## Tests

- [ ] T1. `tests/content-lint.test.mjs`: an eight-domain course with
  `prepares_for === title` and a disclaimer without "sponsored by" passes
  the vendor-neutral checks.
- [ ] T2. `tests/content-lint.test.mjs`: the same course fails when (a) its
  summary contains the title string, (b) weights sum to 95, or (c)
  `mock_questions` sum to 39 with `question_count: 40`. A coverage file that
  omits one FDE objective fails.
- [ ] T3. `tests/build-content-bundle.test.mjs`: an eight-domain independent
  course with no published question is absent from the catalog and the
  sitemap. With one published question it appears with `available: true`,
  `mock.questionCount: 40`, `timeLimitMinutes: 80`, 8 `mock.domains`, no
  `prepares_for`/`description`/`disclaimer`, and is in the sitemap. An empty
  certification course is still listed with `available: false`.
- [ ] T4. `client/src/exam/__tests__/selectMockQuestions.test.ts`: with the
  6/8/6/6/4/4/4/2 quotas and enough pools, 40 unique questions are selected
  and each domain's count matches its quota. With domain-8 holding 1
  question, the result is `{ ok: false }` with a shortfall of
  `{ domain: "domain-8", needed: 2, available: 1 }`.
- [ ] T5. Existing suites unchanged and green: `npm run lint:content`,
  `npm run test:content`, `server/academy` catalog validation, e2e
  `course-switcher.spec.ts` and `mock-exam.spec.ts`.

## Rollback

The change is additive and data-free. Revert the FDE-1 merge commit
(`git revert -m 1 <merge>`) in a new PR and cut a new release through the
normal `mctl_deploy_service` path. The regenerated catalog and sitemap drop
the course. No attempts exist for a course with no published questions, so
no learner data is affected. If only the public page is the problem, the
same revert applies. There is no runtime flag, by design (CLAUDE.md: no
runtime checks). FDE-1b host additions are rolled back separately by marking
their sources `deprecated`, as described in `SOURCES.md`.
