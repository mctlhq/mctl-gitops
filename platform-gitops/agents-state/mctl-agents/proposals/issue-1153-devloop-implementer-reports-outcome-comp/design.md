# Design: issue-1153-devloop-implementer-reports-outcome-comp

## Current state

- `orchestrator/implementation_completion.py` holds the v1alpha1 contract.
  - `OUTCOMES` and `STOP_REASON_OUTCOMES` are closed sets. `complete` maps
    only to `gates_passed`, and `incomplete` only to `known_work_remains`.
  - `REQUIRED_CHECKS_V1ALPHA1` is exactly the four orchestrator gates.
    `VerificationRecord.__post_init__` requires `required == (check_id in
    REQUIRED_CHECKS_V1ALPHA1)`, so any other check, such as a new
    `task_coverage`, must be `required=False`.
  - `_check_invariants`: `complete` requires empty `remaining_work`, and
    `incomplete` requires non-empty `remaining_work`.
  - `CompletionSummary.from_dict` rejects unknown keys and unknown
    outcome/stop-reason codes. That is why new vocabulary or summary fields
    would break every existing reader of the `.status.yaml` `completion:`
    projection.
  - The module docstring and ADR 021
    (`docs/adr/021-implementation-completion-contract.md`) state that
    `complete` does not mean "scope done". They name "Follow-up F1 -- a future
    `task_coverage` check".
- `orchestrator/run_implementer.py`:
  - `_build_prompt` (initial path, around line 2228) tells the agent to read
    requirements/design/tasks.md and commit. It writes the refusal marker
    `.implementer-refusal.json` (`REFUSAL_MARKER_FILENAME`) only when the
    agent commits nothing. There is no channel for per-task status.
  - `_parse_marker_remaining` documents that `incomplete` /
    `known_work_remains` is "reserved and intentionally unreachable in
    v1alpha1". `_note_pushed` -> `_read_remaining_work` reads the marker's
    `remaining` after the push. Because no marker is written next to a commit,
    the list is always empty.
  - The `_implement_attempt` order after the agent runs is:
    1. no-commit and refusal handling;
    2. 6b `_detect_chart_major_bumps` and `obs.chart_guard_passed`;
    3. 6b `_run_pre_push_typecheck`;
    4. 7 `_push_and_open_pr(...)`, which calls `_pr_title_and_body`, then
       `_issue_reference_line`;
    5. `_note_pushed`;
    6. 8 `update_status_yaml(ref, "implemented", pr=...)`;
    7. 9 `_announce_pr_on_source_issue`.

    The PR body and its closing keyword are therefore fixed before anything
    about remaining work is known.
  - `_issue_reference_line` picks `Refs` vs `Closes` only from
    `spike_issue.classify_issue`: `Closes` when the issue is positively not a
    spike.
  - `_classify_result(result, remaining=...)` already turns a gates-passed
    result into `incomplete` / `known_work_remains` when `remaining` is
    non-empty. `completion_from_result` puts `obs.remaining` into
    `remaining_work` for that outcome. `_verification_records` builds the four
    required records plus non-required `command_budget` and `typecheck`.
  - `_finish_attempt` and `_project_completion` write the bounded `completion:`
    projection into `.status.yaml`.
- `orchestrator/proposal_state.py`: `PROPOSAL_DIGEST_FILES` includes
  `tasks.md`. The approved tasks.md is the content the owner signed off
  (`approval.content_digest`), and `obs.proposal_digest` binds the completion
  to it.
- `orchestrator/exec_budget.py` `CommandBudgetLedger` keeps only the last
  command label. Commands the agent ran therefore cannot be verified
  mechanically. This is why "ran an existing test" evidence is `report`
  (unverified) in this design.
- The shepherd's consumption of the completion (#679) is not present in this
  clone: `run_shepherd.py` has no reference to `implementation_completion`.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/agents-state/mctl-telegram/proposals/issue-1572-perf-test-make-internal-pa-tests-faster/.status.yaml`:
  - `status: merged`, `pr: .../mctl-telegram/pull/1576`;
  - `completion.authoritative.outcome: complete`, `stop_reason: gates_passed`;
  - `verification.required_passed: 4, required_total: 4, optional_total: 2`;
  - `run_id: mctl-agents-implement-fc8ada0c`.

  This confirms the issue's report. The same directory's `tasks.md` has tasks
  1-6 and tests T1-T6 in the `- [ ] N.` / `- [ ] TN.` shape. Task 6 is
  "Write the PR body", which the agent cannot do today because the
  orchestrator writes the body. It serves as the replay fixture.
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cwft-mctl-agents-implement.yaml`:
  the implementer container env has no scope-gate variable today. The
  existing switches (e.g. `LIFECYCLE_ROLLOUT_MODE`, `MCTL_POLICY_APPROVALS`)
  are set there, so `IMPLEMENTER_SCOPE_GATE` defaults in code and needs no
  gitops change unless an operator wants `off`.
- I did not call the mctl MCP tools. No deployed-service configuration is
  asserted beyond the gitops files above.

## Proposed solution

### 1. New pure module `orchestrator/task_ledger.py`

The module is stdlib only, with no I/O, in the same style as
`implementation_completion.py`. It reuses `orchestrator.redaction` and
`context_snapshot.canonical_json` / `hash_bytes`.

- `parse_task_items(tasks_md: str) -> tuple[TaskItem, ...]`:
  - Matches `^\s*- \[[ xX]\] (T?\d+)\.\s+(.*)` lines.
  - A task item has `id="3"`, and a test item has `id="T3"`. The summary is
    the first line, redacted and bounded to `MAX_SUMMARY_CHARS`.
  - Duplicates are kept once.
  - Zero items returns an empty tuple, which the caller treats as coverage
    `unknown`.
- `parse_ledger(raw: bytes) -> Ledger` raises `TaskLedgerError` on any
  violation. The shape is:

  ```json
  {"ledger_version": 1,
   "items": [{"id": "2", "status": "done",
              "files": ["internal/pa/webhook_test.go"],
              "tests": [], "report": "MigrateCached in newStore; -race pass"},
             {"id": "1", "status": "not_done", "reason": "profiling not run"},
             {"id": "T4", "status": "not_applicable", "reason": "..."}]}
  ```

  Validation:
  - unknown keys are rejected;
  - `status` is one of `done | not_done | not_applicable`;
  - at most 64 items, and at most 32 files or tests per item;
  - paths are repo-relative with no `..`;
  - `report` and `reason` are capped at 600 characters and screened through
    `contains_credential`.
- `verify(items, ledger | None, ledger_error | None, changed_files: frozenset[str], added_text: str) -> Coverage`
  computes a final status and reason for every tasks.md item:
  - item absent from the ledger -> `not_done` / `absent_from_ledger`;
  - ledger missing or malformed -> every item `not_done` /
    `ledger_missing` or `ledger_malformed`;
  - `done` with no `files`, `tests` or `report` -> `not_done` /
    `no_evidence`;
  - `done` naming a file not in `changed_files`, or a test name not found in
    `added_text` -> `not_done` / `evidence_not_in_diff`;
  - `done` with only `report` -> `done`, flagged `evidence: report_only`;
  - `not_applicable` without a reason -> `not_done` / `unjustified`;
  - ledger ids that are not tasks.md items are ignored and counted in
    `unknown_ids`, so the ledger cannot add scope.

  `Coverage.state` is `complete` iff every item ends `done` or
  `not_applicable`. Otherwise it is `partial`, or `unknown` when tasks.md
  yielded no items. `Coverage.remaining` holds `(item_id, summary)` for the
  not-done items. When more than 32 remain, it keeps 31 plus a
  `more` entry, matching `ic.MAX_LIST_ITEMS`. `Coverage.digest` is the
  `sha256:` of the canonical ledger, or of the literal "absent" marker.

### 2. Ledger channel in the prompt (`run_implementer._build_prompt`, initial path)

Add a step between "commit" and "refusal":

- always write `.implementer-task-ledger.json` in the repo root, never
  committed;
- one entry per tasks.md task and test id;
- `files` and `tests` are only things the diff adds or changes;
- running an existing test or recording measurements goes into `report`;
- be honest: anything not finished is `not_done` with a reason.

Also state that a not-done item is expected and fine: it produces a `Refs` PR
and a continuation, not a failure. This removes the incentive to over-claim.
Add the ledger filename next to `REFUSAL_MARKER_FILENAME` as
`TASK_LEDGER_FILENAME`. The review-feedback prompt is unchanged.

### 3. Evaluation step 6c in `_implement_attempt`

This step runs after the typecheck and before `_push_and_open_pr`. A new
function `_evaluate_scope(target, ref) -> task_ledger.Coverage | None`:

- Returns None when `IMPLEMENTER_SCOPE_GATE=off`.
- Reads `ref.proposal_dir / "tasks.md"`, the same approved content whose
  digest is in `obs.proposal_digest`.
- Reads the ledger with a bounded read: 64 KiB cap plus one byte, the
  pattern `_read_refusal_marker` uses.
- Gets `changed_files` from `git diff --name-only origin/HEAD...HEAD`, the
  same base `_has_new_commits` uses, and `added_text` from the `+` lines of
  `git diff -U0 origin/HEAD...HEAD`, capped at 2 MiB.
- If the ledger path itself is in `changed_files`, treats the ledger as
  malformed (`ledger_committed`).
- Wraps everything in try/except. Any exception gives
  `Coverage(state="unknown", ...)` with every item not done, so it is never
  `complete` and never fails the attempt.

The result is stored on `obs.scope`, a new `_AttemptObservations` field.
`obs.remaining` becomes the union of the coverage remaining list and the
refusal marker's `remaining` list, coverage first.

### 4. Outcome, verification and evidence (`completion_from_result`, `_verification_records`)

- `_classify_result` is unchanged. The existing `remaining=` argument now
  receives `bool(obs.remaining)`, which is non-empty whenever coverage is not
  `complete`. Gates-passed then yields `incomplete` / `known_work_remains`
  with `remaining_work` = not-done items. No vocabulary change, no
  `api_version` change.
- `_verification_records` appends `VerificationRecord("task_coverage", result,
  classification, required=False)`. The mapping is:
  - `complete` -> `pass` / `exit_zero`;
  - `partial` -> `fail` / `exit_nonzero`;
  - `unknown` -> `unknown` / `observation_failed`.

  It also adds `EvidenceRef(evidence_id=coverage.digest, kind="task_ledger")`
  to `evidence_refs`. `required_passed` / `required_total` keep meaning "gates
  passed", which matches the issue's point 2 that gates and scope are two
  separate facts.
- Update the docstring of `_parse_marker_remaining`, the module docstring of
  `implementation_completion.py`, and ADR 021: F1 is implemented as a
  non-required check that the orchestrator's outcome derivation enforces. The
  check becomes `required` in a future api version.

### 5. Issue linkage and PR body

- `_issue_reference_line(ref, *, force_refs: bool = False)`: when
  `force_refs`, return `Refs` without calling the spike classifier, and log
  `scope-gate: keyword=Refs reason=coverage-<state>`.
- `_push_and_open_pr(..., scope=obs.scope)` passes the coverage into
  `_pr_title_and_body(ref, typecheck, scope)`, which renders:
  - a "Scope coverage (tasks.md)" table: id, status, evidence or reason, with
    report-only items marked "unverified";
  - when not complete, a "Remaining work (continuation)" list and the
    sentence "This PR implements part of the approved scope; the issue stays
    open.";
  - the agent's `report` texts under "Implementation report", passed through
    `_neutralize_mentions` and bounded.

  `force_refs = scope is not None and scope.state != "complete"`.
- The decision is made before the PR is created, so GitHub never records a
  closing link for partial work. That is exactly the failure in #1572.
- The `existing PR` / adoption arms of `_push_and_open_pr` do not rewrite an
  existing body. A retried pod that finds its own PR keeps the body the first
  attempt wrote. That first attempt ran the same evaluation.

### 6. Status projection and continuation

The step 8 `update_status_yaml(ref, "implemented", ...)` call gains
`scope=_scope_block(obs.scope)`:

```yaml
scope:
  coverage: partial            # complete | partial | unknown
  ledger_digest: sha256:...
  items: {total: 12, done: 1, not_applicable: 0, not_done: 11}
  remaining: [{item_id: "1", summary: "..."}, ...]   # <= 32
  continuation:                # only when coverage != complete
    state: awaiting-approval
    items: ["1", "3", "4", "5", ...]
    from_pr: https://github.com/...
```

The status stays `implemented`, so the DevLoop watch
(`LOOP_TERMINAL_PROPOSAL_STATUSES`) and the shepherd flow are unchanged. When
`IMPLEMENTER_SCOPE_GATE=off`, `scope=None` removes the key. The continuation is
data only: turning it into an approved revision is the decide-page follow-up
(see Open questions in requirements.md).

`_announce_pr_on_source_issue` gains an optional `scope` argument. When
coverage is not complete, the comment lists the remaining item ids and
summaries and says the PR uses `Refs`, so the issue stays open.

## Alternatives

1. **Bump to `completion.mctl.ai/v1alpha2` with a new
   `partially_completed` outcome and a required `task_coverage`.** This
   matches the issue's wording and ADR 021's long-term plan. However,
   `CompletionSummary.from_dict` and `_completion_write_allowed` reject
   unknown outcomes and codes. Every reader of `.status.yaml` (older images
   still running, a fallback step reading the primary's handoff, any external
   parser) would fail on the first new record. Reusing `incomplete` /
   `known_work_remains`, which already means exactly "stopped with known work
   remaining", delivers the behaviour now. The version bump stays a separate,
   coordinated change.
2. **A model-based verifier (a second LLM pass comparing the diff with
   tasks.md).** It catches semantic gaps that a mechanical check misses, but
   it costs model budget per attempt and is itself self-declared judgement.
   The issue asks for a cheap, fail-closed check. A mechanical evidence check
   plus fail-closed defaults is deterministic, free and testable. A semantic
   check fits better in the independent review receipts (ADR 025).
3. **Derive coverage only from the diff (no agent ledger), e.g. by mapping
   file paths in tasks.md to changed files.** Many items name no file (task 1
   "profile", task 6 "PR body", T2 "-count=5"), so coverage would be mostly
   `unknown`, with no reason or report for the reviewer. Not chosen.
4. **Make partial coverage a `needs-triage` failure that blocks the push.**
   That discards useful work: #1572's change cut CI time from 900 s to 429 s.
   The issue explicitly wants the partial PR with `Refs` and a continuation.

## Platform impact

- **Migrations:** none. The `.status.yaml` gains an additive `scope:` key. The
  completion record keeps `api_version: v1alpha1`, and only adds one
  non-required verification record and one evidence ref, both already
  allowed by the schema.
- **Backward compatibility:** existing projections keep parsing. Proposals
  implemented before this change have no `scope:` block, and readers must
  treat absence as "not evaluated", never as complete. The review-remediation
  path is untouched.
- **Behaviour change:** every initial implement attempt whose agent does not
  write a valid ledger now ends `incomplete` and opens a `Refs` PR. This is
  intended: fail-closed. The risk is a burst of `Refs` PRs right after rollout
  if the prompt change is not followed. The mitigations are:
  - the prompt explicitly requires the ledger;
  - the PR body shows `ledger_missing` clearly;
  - `IMPLEMENTER_SCOPE_GATE=off` in the implement CWFT env restores today's
    behaviour without a release.
- **Downstream:** `incomplete` reaches no automated consumer in this repo
  today (the shepherd's #679 consumption is not present). DevLoop keys off the
  status string `implemented`, which is unchanged. The issue staying open
  after merge is the desired effect. It may leave a DevLoop-closed issue that
  needs the continuation follow-up to progress.
- **Resource impact:** two `git diff` calls per attempt, with capped output,
  and a ledger read capped at 64 KiB. Negligible next to the agent run.
- **Security:**
  - Ledger text is agent-controlled. It is bounded, screened with
    `contains_credential` (dropped, never masked), and mention-neutralised
    before reaching the PR body or the issue comment.
  - Paths are validated as repo-relative.
  - The ledger can only claim items that tasks.md defines. It cannot add
    scope or turn a gate failure into success, because coverage only ever
    downgrades the outcome.
