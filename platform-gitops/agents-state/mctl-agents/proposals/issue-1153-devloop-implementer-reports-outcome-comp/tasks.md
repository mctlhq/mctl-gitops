# Tasks: issue-1153-devloop-implementer-reports-outcome-comp

- [ ] 1. Add the pure module `orchestrator/task_ledger.py` with:
  - `TaskItem`, `parse_task_items(tasks_md)`, which matches `- [ ] N.` and
    `- [ ] TN.` lines;
  - `Ledger` and `parse_ledger(raw)`, which raises `TaskLedgerError` on any
    violation (`ledger_version` 1, closed keys, status set, bounds,
    repo-relative paths, `contains_credential` screen);
  - `verify(...) -> Coverage`, with `state` `complete|partial|unknown`,
    per-item final status and reason, `report_only` flags, `unknown_ids`,
    `remaining` capped at 32 with a `more` entry, and `digest`.

  The module is stdlib plus `orchestrator.redaction` and
  `orchestrator.context_snapshot` only. — DoD: the module imports nothing from
  `run_implementer`, does no I/O, and every demotion rule in design.md section
  1 has a named reason code.
- [ ] 2. In `orchestrator/run_implementer.py`:
  - add `TASK_LEDGER_FILENAME = ".implementer-task-ledger.json"` next to
    `REFUSAL_MARKER_FILENAME`;
  - extend the initial-path prompt in `_build_prompt` with the ledger step
    (shape, one entry per task and test id, `files`/`tests` only for what the
    diff changes, `report` for runs and measurements, never commit it, and
    "not_done is expected and produces a Refs PR").

  (depends on 1) — DoD: the review-feedback prompt is unchanged, and the
  rendered initial prompt contains the ledger filename and the three statuses.
- [ ] 3. Add `_evaluate_scope(target, ref)` and call it as step 6c in
  `_implement_attempt`, after `_run_pre_push_typecheck` and before
  `_push_and_open_pr`. It does the following:
  - honours `IMPLEMENTER_SCOPE_GATE` (`enforce` default, `off`);
  - reads the approved `tasks.md`;
  - reads the ledger with a bounded read (64 KiB + 1);
  - gets `git diff --name-only origin/HEAD...HEAD` and the added lines of
    `git diff -U0 origin/HEAD...HEAD` (capped at 2 MiB);
  - treats a committed ledger as malformed;
  - maps any exception to coverage `unknown`.

  It stores the result in a new `_AttemptObservations.scope` field and merges
  `coverage.remaining` into `obs.remaining` (coverage first, then the marker's
  `remaining`). (depends on 1) — DoD: the evaluation can never raise out of
  the attempt and can never produce `complete` on error.
- [ ] 4. Completion record:
  - in `_verification_records`, append the non-required `task_coverage`
    record (`pass/exit_zero`, `fail/exit_nonzero`,
    `unknown/observation_failed`) when `obs.scope` is set;
  - in `completion_from_result`, pass
    `evidence_refs=[EvidenceRef(coverage.digest, "task_ledger")]`.

  `_classify_result` is unchanged: a non-empty `obs.remaining` already yields
  `incomplete` / `known_work_remains`. (depends on 3) — DoD: a gates-passed
  attempt with partial or unknown coverage seals `incomplete` with the
  not-done items in `remaining_work`. `required_passed` / `required_total` are
  unchanged.
- [ ] 5. Issue linkage and PR body:
  - add `force_refs` to `_issue_reference_line`;
  - thread `scope` through `_push_and_open_pr` -> `_pr_title_and_body`;
  - render the "Scope coverage (tasks.md)" table, the "Remaining work
    (continuation)" list and the "Implementation report" section (bounded,
    redacted, `_neutralize_mentions`);
  - set `force_refs = scope is not None and scope.state != "complete"`.

  (depends on 3) — DoD: partial or unknown coverage never produces `Closes`
  and never calls the spike classifier. Complete coverage keeps the classifier
  decision.
- [ ] 6. Status and announcement:
  - pass `scope=_scope_block(obs.scope)` in the step 8
    `update_status_yaml(..., "implemented", ...)` call, with coverage, ledger
    digest, counts, remaining (at most 32), and `continuation` (`state:
    awaiting-approval`, item ids, `from_pr`) when not complete, or `None` when
    the gate is off;
  - extend `_announce_pr_on_source_issue` to list the remaining items and say
    the issue stays open.

  (depends on 3, 5) — DoD: the status string is still `implemented`, and
  `scope:` is present on every gated attempt.
- [ ] 7. Documentation:
  - update the `_parse_marker_remaining` NOTE and the module docstring of
    `implementation_completion.py`;
  - update ADR 021's "Follow-up F1" to say that F1 is implemented as a
    non-required `task_coverage` check enforced by outcome derivation, and
    that `required` waits for a future api version;
  - add a CHANGELOG entry;
  - document `IMPLEMENTER_SCOPE_GATE`.

  (depends on 4, 5, 6) — DoD: no doc still claims `known_work_remains` is
  unreachable.

## Tests

- [ ] T1. `tests/test_task_ledger.py`: `parse_task_items` on the #1572
  tasks.md fixture (copied from
  `agents-state/mctl-telegram/proposals/issue-1572-perf-test-make-internal-pa-tests-faster/tasks.md`)
  yields ids `1`-`6` and `T1`-`T6`. An empty or unstructured tasks.md yields
  zero items, which gives coverage `unknown`.
- [ ] T2. `tests/test_task_ledger.py`: every fail-closed path gives a
  non-`complete` coverage with the expected reason code:
  - missing ledger, invalid JSON, wrong `ledger_version`, unknown key,
    oversize ledger, committed ledger;
  - an item absent from the ledger;
  - `done` without evidence;
  - `done` naming a file outside the diff;
  - `done` naming a test not in the added lines;
  - `not_applicable` without a reason;
  - `..` paths.

  A ledger id unknown to tasks.md does not add scope.
- [ ] T3. Replay #1572, partial: the fixture tasks.md, a diff touching only
  `internal/pa/webhook_test.go`, and a ledger marking only task 2 done.
  `completion_from_result` seals `incomplete` / `known_work_remains`;
  `remaining_work` contains `1`, `3`, `4`, `5`; `task_coverage` is
  `fail`; the PR body contains `Refs mctlhq/mctl-telegram#1572` and no
  `Closes`; `scope.continuation.items` includes `1`, `3`, `4`, `5`. The same
  replay with a ledger that falsely claims task 4 done, naming a file not in
  the diff, also lists `4` as remaining.
- [ ] T4. Replay #1572, full: a diff and ledger covering every item (files or
  tests in the diff, `report` for measurement items, justified
  `not_applicable` where used). The result is `complete` / `gates_passed`,
  `task_coverage` is `pass`, `remaining_work` is empty, and the keyword comes
  from the (stubbed) spike classifier, `Closes` for a non-spike issue.
- [ ] T5. An exception inside `_evaluate_scope` (stub `git diff` to raise)
  gives coverage `unknown`, outcome `incomplete`, and `Refs`. The attempt
  still pushes and is marked `implemented`.
- [ ] T6. With `IMPLEMENTER_SCOPE_GATE=off`, the existing tests in
  `tests/test_run_implementer_completion.py` and the PR-body assertions pass
  unchanged, and no `scope:` key is written.
- [ ] T7. Backward compatibility: a v1alpha1 `completion:` projection written
  by the new code is accepted by `CompletionProjection.from_dict` and
  `_completion_write_allowed`. A record carrying the `task_coverage` check and
  the `task_ledger` evidence ref round-trips through
  `ImplementationCompletion.from_dict`.
- [ ] T8. Redaction: a ledger `report` containing a credential-shaped value,
  or an `@mention`, is dropped or neutralised in the PR body and in the issue
  comment.

## Rollback

- Immediate, no release: set `IMPLEMENTER_SCOPE_GATE=off` in the implementer
  container env of
  `platform-gitops/argo-workflows/cluster-templates/cwft-mctl-agents-implement.yaml`.
  The orchestrator then skips the evaluation, the keyword override and the
  `scope:` block, and behaves exactly as before.
- Full: revert the merge commit and release the previous image. Records
  written in the meantime stay valid v1alpha1. The stale `scope:` keys in
  `.status.yaml` are ignored by the old code, because `update_status_file`
  preserves unknown keys.
- PRs already opened with `Refs` need no repair. An owner who wants an issue
  closed closes it by hand.
