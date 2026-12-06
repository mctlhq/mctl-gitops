# Tasks: issue-1153-devloop-implementer-reports-outcome-comp

Basis: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`; re-read
`orchestrator/run_implementer.py` on current main first (#1154 was in flight,
draft #1027 edits the same file). Runs before #1151 slice 1; no dependency on
#1150. ADR 021 is extended. Details: design.md, "Basis and dependencies".

The implementation PR must use `Refs mctlhq/mctl-agents#1153`, never `Closes`:
the issue stays open for the follow-up slices. Today the implementer chooses the
keyword itself (`run_implementer.py` `_issue_reference_line`), so the operator
must verify `closingIssuesReferences` is empty before merge.

This file is slice 1 only. Each task includes its tests.

- [ ] 1. Add `orchestrator/proposal_tasks.py` (design section 1) with
  `tests/test_proposal_tasks.py` (T1). — DoD: pure; no import of
  `run_implementer`; every defect has a named code.
- [ ] 2. (depends on 1) Add `orchestrator/scope_coverage.py` (design section 2:
  ledger parser, rule table, `Coverage` with its non-empty-remaining invariant,
  `closing_references`) with `tests/test_scope_coverage.py` (T2). — DoD: pure;
  every rule has a reason code and a test.
- [ ] 3. (depends on 2) `run_implementer.py`, evaluation and record (design
  sections 3 and 4): the `IMPLEMENTER_SCOPE_GATE` switch (only `off` disables);
  ledger filename, initial prompt, the no-closing-keyword line in the
  review-feedback prompt, and the `.git/info/exclude` entry; pre-run digest
  snapshot; `_evaluate_scope` as step 6c; `obs.scope` and `ProposalRef.scope`;
  `_note_pushed` merges `obs.remaining`; `task_coverage` record and
  `task_ledger` evidence ref. Add an autouse fixture in `tests/conftest.py` that
  sets the switch to `off` for existing tests; new tests set or delete it
  explicitly. Without that fixture the implement-path cases in
  `tests/test_run_implementer_completion.py` break (no ledger gives
  `incomplete`; `optional_total: 2` becomes 3), as do other tests that stub
  `_run` once task 5 lands. — DoD: the evaluation never raises out of the attempt; T3-T6 and
  T9 pass; the review-feedback prompt changes only by that one line.
- [ ] 4. (depends on 3) `run_implementer.py`, linkage and status (design sections
  5 and 6): default-deny `force_refs` in `_pr_title_and_body`; the coverage body
  section; clear `scope` on the in-progress write; `scope:` on `implemented`;
  `not_evaluated` in the `open` arm; unverified ids in the announcement. — DoD:
  only a `complete` coverage can yield `Closes`; T7 and T11 pass.
- [ ] 5. (depends on 2) Add `_scrub_closing_references` and call it before the
  initial push and before `_push_followup`; add exits 55 and 56 with their error
  prefixes, `_EXIT_CODE_COMPLETIONS` entries and shepherd code sets (design
  section 5). — DoD: T8 passes; a refused scrub pushes nothing and never reaches
  the shepherd's transient arm.
- [ ] 6. (depends on 3-5) `select_authoritative` lets an `incomplete` fallback
  with a head supersede a primary without one (T10). Update ADR 021 (F1 delivered
  as non-required `task_coverage`; the switch, and that `complete` under `off` is
  unverified; the authority rule; `required` waits for a new api version; known
  limits), the `implementation_completion.py` docstring and the
  `_parse_marker_remaining` note. Update
  `tests/test_implementation_completion.py::test_module_states_what_complete_means`,
  which asserts the old sentence. No manual `CHANGELOG.md` edit (release-please).
  — DoD: full test suite and the repository's lint and type checks pass.

## Tests

T3-T11 live in `tests/test_run_implementer_scope.py` (T10 also in the contract
tests). They drive `_implement_one` (or `review_feedback_one`, `reconcile_one`)
against a real local git repository with a bare origin. Only the model run, `gh`,
the claim, grant, policy and clone boundaries are stubbed; the stubbed model run
writes files, commits and writes the ledger. `_note_pushed`,
`_push_and_open_pr`, `_pr_title_and_body` and `completion_from_result` are real.
Assertions read the sealed completion, `.status.yaml` and the `gh` arguments. The
PR description records, for T3, T5, T7 and T8, that reverting the guarded line
turns the test red (for T3: restoring the assignment in `_note_pushed`).

- [ ] T1. Parser: the #1572 fixture gives ids 1-6, T1-T6; a copy of
  `mctl-academy` `issue-656-w1b-task-11-revocation-and-connected-app/tasks.md`
  gives all 30 ids including the `R` items; fenced checkboxes are ignored;
  unrecognised line, indented checkbox, duplicate id, unterminated fence, zero
  and 257 items each give their defect; `[conditional]` counts only on the
  checkbox line.
- [ ] T2. Verifier: one case per rule-table row, precedence, 33+ remaining with
  an uncapped id list, unknown ledger ids ignored, whole-identifier matching,
  `+++` header not an added line, deleted file not evidence; closing-reference
  positives (all four target forms) and negatives.
- [ ] T3. #1572 partial: fixture tasks.md, a diff changing only
  `internal/pa/webhook_test.go`, an honest ledger. Sealed `incomplete` /
  `known_work_remains`; remaining is exactly 1, 3, 4, 5, 6, T1-T6; `task_coverage`
  `fail`; body has `Refs`, no closing reference, and lists the ids;
  `continuation.state` is `recorded` with those ids; the comment lists them.
- [ ] T4. #1572 full: a diff and ledger giving every item a changed file, and
  every T item an added test name: `complete`, `task_coverage` `pass`, empty
  remaining, `Closes` for a non-spike issue, no continuation. Same diff with the
  honest report-only ledger for 1, 6 and T1-T6: `unverified`, `Refs`. The same
  ledger with those approved lines marked `[conditional]`: `complete`.
- [ ] T5. Over-claims on the one-file diff, each `Refs` and not `complete`:
  report-only everywhere; `not_applicable` everywhere; every item `done` naming
  the one changed file; a claimed file not in the diff. One further case pins the
  known limit: implementation items sharing one changed file pass when every T
  item names an added identifier. Reusing one test name for several T items gives `unverified` /
  `test_name_reused`.
- [ ] T6. Never `complete`, always non-empty remaining and `Refs`, pushed and
  `implemented`: tasks.md absent, undecodable, without items; parser raising;
  `git diff` failing; truncated diff; tasks.md rewritten during the model run
  (`proposal_changed_during_run`); ledger absent, malformed, oversized, tracked.
- [ ] T7. Push succeeds and `gh pr create` fails; recovery through
  `_implement_one` and separately through `run_shepherd.reconcile_one` creates
  the PR with `Refs` and `not evaluated`, even though the ledger was complete.
  Adoption of an open PR writes `not_evaluated` and keeps an existing block. A new
  attempt clears a stale `scope`.
- [ ] T8. A commit message `Fixes mctlhq/mctl-telegram#1572` is absent from the
  pushed commits on the initial and the follow-up path, with the same tree; a
  matching range containing a merge commit is not pushed; main's own commits
  brought in by a merge are not scanned. Ledger `report` text holding a closing
  reference, an `@name` and a token shape appears nowhere in body, comment or
  status. The replacement commit's tree equals the pre-scrub `HEAD^{tree}`. A refused follow-up scrub: `_review_feedback_exit_code` gives 55 (merge
  commit) or 56 (git unreadable) and the shepherd classifies them deterministic
  and harness. Staged but uncommitted changes do not enter the replacement commit.
- [ ] T9. Complete ledger plus a refusal marker listing `remaining`:
  `incomplete`, `Refs`; review-remediation marker behaviour is unchanged.
- [ ] T10. Primary failure without a head then a partial fallback with a head:
  the fallback is authoritative; a failing fallback still never replaces the
  primary.
- [ ] T11. Gate `off`: today's body and keyword, commits untouched, no `scope`,
  `optional_total: 2`. Variable unset and an unrecognised value: enforced. The new
  `completion:` projection round-trips through `CompletionProjection.from_dict`.

## Rollback

- Without a release: set `IMPLEMENTER_SCOPE_GATE=off` in the container env of the
  implement, shepherd and reconcile ClusterWorkflowTemplates (reviewed gitops PR).
  This restores today's behaviour, including `Closes` for partial work.
- Full: revert the merge commit and redeploy the previous image. Records stay
  valid v1alpha1; old code preserves stale `scope:` keys and does not read them.
- PRs opened with `Refs` need no repair.
