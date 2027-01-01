# Tasks: issue-967-epic-ai-native-system-design-independent

This proposal is research. Tasks 1-4 finish and gate the research package. Tasks 5-7 are listed so reviewers can
see the path forward, but each one needs its own owner authorization and is NOT authorized by approving this
proposal. Code references are pinned to mctl-academy `737d6b1de166e88459593fef28e87d7bd5862a40`.

- [ ] 1. Independent review of this pinned proposal (requirements.md, design.md, tasks.md) by a reviewer that did
  not write it.
  - Check the arithmetic: weights sum to 100, mock quotas sum to 30, bank is 90.
  - Check that every source id in the design.md evidence map exists with `status: current` under
    `content/sources/`.
  - Check that each held objective names no invented evidence.
  - DoD: a review note records the proposal's content hash and gives a verdict per section.
- [ ] 2. Excerpt check for the 9 open-candidate objectives (depends on 1). A reviewer with R2 snapshot access
  reads the captured text of each listed `src-*` record and either confirms `partial` or downgrades the objective
  to held.
  - DoD: a table in the proposal follow-up lists each objective, the source id, confirmed or downgraded, and a
    25-word excerpt pointer. No content file is changed.
- [ ] 3. Owner decision on the recommendation: AMEND, GO_PILOT or HOLD (depends on 1 and 2).
  - DoD: the owner's decision is recorded on #967. No DevLoop approval signal is sent for research.
- [ ] 4. Owner decision on the standalone-versus-FDE criteria (design.md section 5) and on the merge candidates in
  the overlap map (section 4) (depends on 3).
  - DoD: each `ands-*` objective is marked keep, merge-into-FDE or drop.
- [ ] 5. (Separately authorized) A source-onboarding item for one vendor-neutral host (depends on 3). It follows
  SOURCES.md "Adding a source": an allowlist PR, a retention-terms review, a stated scope, an `ALLOWED_SOURCES`
  entry in `scripts/lib/content-model.mjs`, then a Capture sources workflow run.
  - DoD: the host is admitted and captured, or rejected with its reason recorded. Held objectives stay held until
    then.
- [ ] 6. (Separately authorized) Off-platform pilot using design.md sections 6-9 (depends on 3).
  - Recruit 10 engineers to the screening criteria.
  - Run the interview before the exercise; run case 1, show the key, then run the parallel case 2; record the
    7-day return.
  - Score with the fixed rubric. Count dropouts in the denominator.
  - DoD: a pilot report with raw counts against the threshold (at least 7/10 finish, at least 5/10 improve by 2 or
    more points, at least 4/10 return), the disconfirming evidence, and identifiers deleted.
- [ ] 7. (Separately authorized, only if 5 admits a source and 6 meets the threshold) ANDS-1: add
  `content/courses/ai-native-system-design.yaml` (`track: independent`, the FDE disclaimer pattern, mock 30/60)
  and `content/coverage/ai-native-system-design.yaml`, with zero questions (depends on 4, 5 and 6).
  - DoD: `lint:content` passes, the generated artefacts are not hand-edited, and the course is absent from the
    catalog, sitemap and `/llms.txt`. Question authoring and first publication are later, separately reviewed
    batches of at most 20 per PR, following `docs/content-operations.md`.

## Tests

These apply to ANDS-1 (task 7). The research tasks are checked by review, not by tests.

- [ ] T1. `npm run lint:content` (`scripts/validate-content.mjs`) passes on the new course YAML:
  - the schema (2020-12 ajv) passes;
  - the weight sum is 100 and `mock_questions` sums to `question_count`;
  - the vendor-neutral checks pass for the title, summary, domain titles and objective titles;
  - the coverage plan matches the course map and every URL is allowlisted.
- [ ] T2. The existing tests "an independent course with no published question is in no public artefact" and
  "...with one published question appears" (`tests/build-content-bundle.test.mjs`) still pass. A build of the
  real `content/` shows `ai-native-system-design` absent from `client/src/course-catalog.json` and
  `client/public/sitemap.xml`.
- [ ] T3. `tests/llms-txt.test.mjs` passes: an independent track adds no certification name.
- [ ] T4. `tests/replenish-prepare.test.mjs` passes, and an unscoped `resolveScope` does not include
  `ai-native-system-design`.
- [ ] T5. The mock-availability check for the new course reports deficits, rather than a relaxed quota, for every
  domain that lacks eligible items (`client/src/exam/selectMockQuestions.ts`, `server/academy/mock-availability.mjs`
  unit tests).
- [ ] T6. The full client and server test suites are unchanged. No migration is added. Attempt rows are not
  touched.

## Rollback

- **Research tasks 1-4.** Nothing to roll back: no repository, gitops or runtime state changes. Withdraw by
  recording HOLD on #967.
- **Task 5.** Revert the allowlist PR. Any source records captured under it are marked `deprecated`, so nothing
  citing them is bundle-eligible (`UNUSABLE_SOURCE_STATUSES`).
- **Task 6.** Stop the pilot and delete the notes, as the consent terms say. No platform state is involved.
- **Task 7.** Revert the PR that adds the two YAML files, using a merge commit, not a squash. With zero questions
  the course was never public, so redeploying with `mctl_deploy_service action=deploy` and a new semver tag removes
  it with no learner impact. If questions had been published, withdraw them by marking their source in `content/`
  and redeploying (CLAUDE.md). Attempts stay as recorded.

## Review checklist addendum (research only, within tasks 1–4)

- Confirm that the Domain 6 extension in requirements/design adds no objective ID, quota, bank or pilot slot; confirm 21 baseline objectives = 9 partial candidates + 12 held and all 21 IDs retained with narrower local decisions and shared FDE background. The 30/90 quotas are unchanged. Review the proposed dispositions separately from the final owner decision.
- Record DSPy/GEPA-specific coverage as HELD pending independently reviewed scoped source retention/allowlisting and capture; no new source record or question under this proposal. Check that the original synthetic scenario uses no real internal/customer/employer data, does not call a model, and tests held-out integrity, all-in economics, safety and review-bound promotion rather than a framework-specific certification fact.
- Preserve the separate authorization boundaries for tasks 5–7, source admission, pilot, publication and implementation; no DevLoop approval signal. Record refreshed proposal hash and independently review the amended revision before any owner decision.
