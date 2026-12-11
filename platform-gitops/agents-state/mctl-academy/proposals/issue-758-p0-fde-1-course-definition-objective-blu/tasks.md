# Tasks: issue-758-p0-fde-1-course-definition-objective-blu

## Amendment: gated execution checklist

This block supersedes the old naming, tests and batching instructions
below. An owner grant on the digest that contains this block authorizes
steps 1 to 5 in one FDE-1 pull request. The grant on the earlier text must
not be used. Task 8 below is answered: see the owner decisions in
requirements.md. Implement and open the pull request normally, as a draft.
It stays a draft and is never merged on its own. The first FDE-2 batch
branches from it, and the batch pull request brings both into main in one
merge commit. Two separate merges are not allowed, because a build between
them would publish an empty course.

1. On pinned Academy main audit consumers; add explicit independent
   track with no prepares_for, legacy certification default and
   conditional validation. Require unchanged legacy/vendor-negative
   fixtures and a failing-before change test using the actual served
   independent title in llms.txt. The old equals-title acceptance
   test is replaced, not weakened.
2. Add public non-certification summary and test it in web and MCP
   catalog plus served llms.txt; keep raw private metadata absent and
   mock unavailable. Run `npm run test:content`, `npm run test:server`,
   and the pinned repository's client/e2e and content-policy gates.
3. Test explicit FDE scope vs unscoped weekly selection with one
   published FDE fixture; no first publication until the scoped-only
   guard is live. The single merge satisfies that order without a separate
   rollout: the selector is not a deployed service. It is
   `scripts/replenish-prepare.mjs`, run by `content-replenish.yml` from the
   same checkout of main whose questions it reads. A run before the merge
   sees neither the course nor its questions, and a run after it has both
   the guard and the questions. Do not add a switch to hide the course: the
   single merge is also what keeps an empty course out of the catalog.
   A publication check must prove that the batch is really public. FDE-1
   adds it to the checks of every pull request that contains this course,
   not only the combined one. It builds the content bundle from the merge
   result and fails unless this course is available and the set of its
   published question IDs is not empty and equals the set of approved IDs.
   The approved IDs come from the independent reviewer's receipts in
   `docs/content/*-review.json`, never from a list written for this check:
   each published question needs a receipt by another reviewer with
   `approved: true` and a `content_sha256` equal to the fingerprint computed
   from the question itself. This reuses the rule the content lint already
   applies, so a replaced question needs a new independent review. An
   unreadable or partial bundle or receipt is a failure, not an empty set.
   On the standalone FDE-1 draft this one check is red by design, so marking
   the draft ready does not make it green. Do not weaken, skip or
   special-case it to get a green draft. It runs as its own job on every
   pull request and passes when the course is absent, so it can be made a
   required check. On 2026-12-11 only `codex-review / review` is required in
   mctl-academy, so a red job alone does not block a merge. The owner makes
   this job required before FDE-1 leaves draft; the pull request says so and
   stays a draft until then. Show that it fails on the draft,
   when the batch is left unpublished, and when an approved question is
   replaced without a new receipt. The owner reviews and merges the combined
   pull request as CODEOWNER.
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
  and the e2e suite. Confirm the generated `client/src/course-catalog.json`
  has the course with `available: false` and 8 domains, and the sitemap has
  `/courses/forward-deployed-ai-engineer`. Generated files are not
  hand-edited. — DoD: CI green, except the publication check, which stays red
  until the first batch is in the combined pull request. A reviewer checks the
  Coming-soon page and the course switcher at desktop and mobile width with
  8 domains.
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
- [ ] T3. `tests/build-content-bundle.test.mjs`: an eight-domain,
  zero-published course appears in the catalog with `available: false`,
  `mock.questionCount: 40`, `timeLimitMinutes: 80`, 8 `mock.domains`, no
  `prepares_for`/`description`/`disclaimer`, and appears in the sitemap.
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
