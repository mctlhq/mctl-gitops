# Design: issue-1153-devloop-implementer-reports-outcome-comp

## Basis and dependencies

Audited code: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`. #1154 is
accepted and its implementer was running at amendment time; the implementer of
this proposal must re-read the shared files on the then-current main.

ADRs:
- 021 (completion contract): extended here; F1 becomes a non-required check.
- 025 (independent review receipts): unchanged; semantic checking belongs there.
- 018 (evidence refs are `{evidence_id, kind}` only): followed.
- 010 (claims), 011 execution budget and execution identity: unchanged.
- 006 (merge/monitor) reads the status string, which is unchanged. 011 work-item
  resume matters only to S4. 007: not affected.
- Replay safety (#1007): no workflow code changes, so no patch marker.

Order: implementation in mctl-agents is strictly serial: #1154 -> #1153 slice 1
-> #1151 slice 1 -> #1150 slice 1.

| Item | Rule |
| --- | --- |
| #1150 | none (no shared field or code dependency) |
| #1151 | This proposal owns `orchestrator/proposal_tasks.py` and the `.status.yaml` `scope:` block; #1151 owns `proposal_dependencies.py` and any dependency block, and parses no task items. The parser ignores fenced blocks, so its `## Prerequisites` YAML is never counted. Shared file `run_implementer.py`: this slice lands first |
| #1154 | touches DevLoop approval refresh; no planned file overlap |
| #997 / #1032 (`proposed`) | their designs define their own task grammar; whichever lands after this must reuse `proposal_tasks.py` |
| #679 | at this SHA only `run_implementer.py` imports the completion module; it must not read an absent `task_coverage` as scope done |
| #1135 (merged, unreleased) | typed refusal path, unchanged and built upon |
| draft #1027 | edits `run_implementer.py`; rebase after this slice |
| draft #992, open #990 | no file overlap (`dev_loop.py`; release tooling) |
| #156 | different check (issue text); no overlap |
| #994, #905, #986, #1132, epics .github#421, #424, #437 | not read. No new epic |

Functions touched in `run_implementer.py`: `ProposalRef`,
`_AttemptObservations`, `_build_prompt`, `_stage_implementer_agent`,
`_implement_one`, `_implement_attempt`, `_review_feedback_attempt`,
`_verification_records`, `completion_from_result`, `_note_pushed`,
`_pr_title_and_body`, `_issue_reference_line`, `_announce_pr_on_source_issue`;
new `_evaluate_scope`, `_scrub_closing_references`.

## Current state

- `implementation_completion.py`: closed vocabularies; `complete` maps only to
  `gates_passed`, `incomplete` only to `known_work_remains`; `incomplete`
  requires non-empty `remaining_work`; only the four gates may be `required`;
  at most 32 list entries; `CompletionSummary.from_dict` rejects unknown keys and
  codes. `select_authoritative` prefers a fallback only when it is `complete`.
- `_note_pushed` runs after the push and **assigns** `obs.remaining` from the
  refusal marker, which is normally empty.
- `_implement_attempt`: model run, no-commit handling, chart guard, typecheck,
  `_push_and_open_pr` -> `_open_pr_for_branch` -> `_pr_title_and_body` ->
  `_issue_reference_line` (`Closes` for a positively non-spike issue), push
  bookkeeping, `implemented`, announcement.
- A second PR creation path: `_preflight_existing_result` opens a PR for a pushed
  branch that has none, called by `_implement_one` and by
  `run_shepherd.reconcile_one` (a different workflow, without the clone or the
  ledger). `_implement_one`'s `open` arm marks `implemented` and announces.
- `proposal_content_digest` is computed before the run and never rechecked. The
  agent has `Bash` and `PROPOSAL_DIR` points into the writable gitops worktree;
  only the prompt tells it not to edit it.
- The CWFT runs `implement-fallback` only when the primary step did not succeed.
- #1572 record (gitops): `complete`, `required_passed: 4/4`, `optional_total: 2`;
  its `tasks.md` has 12 items (1-6, T1-T6). Task 6 ("Write the PR body") cannot
  be done by the agent.
- Corpus (gitops `3f91d0ab`, 662 `issue-*` tasks.md): the grammar below parses
  641; 21 contain a checkbox line it does not recognise and would be `unknown`.

## Proposed solution

### 1. `orchestrator/proposal_tasks.py` (pure; shared parser)

`parse_task_items(text) -> TaskList(items, defect)`:
- Skips fenced code blocks (backtick or tilde; closed by the same character, at
  least as long). Unterminated fence: defect `unterminated_fence`.
- A checkbox line is `^\s*(?:[-*+]|\d+[.)])\s+\[[ xX~/-]?\](?!\()`.
- An item is a column-0 `-`/`*`/`+` line with `[ ]`, `[x]` or `[X]`, then an id
  `[A-Za-z]{0,3}-?\d+(?:\.\d+)*[a-z]?`, optionally bold, followed by `.`, `:` or
  ` (` (the punctuation may sit inside or outside the bold wrapper, so
  `**T1**.` also matches). So `1.`, `T1.`, `R7d.`, `T-1.`, `**T1.**`, `T6 (existing).`.
- Any other checkbox line: defect `unparsed_task_line` with line numbers.
  Duplicate id: `duplicate_task_id`. None: `no_items`. Over 256:
  `too_many_items`.
- `TaskItem(id, summary, conditional, is_test)`: `conditional` iff the checkbox
  line itself contains `[conditional]`; `is_test` iff the id starts with `T`.

Items written without checkboxes are invisible to any parser of this kind; that
is a stated limit. Sections such as Rollback are not special: a checkbox there is
an item.

### 2. `orchestrator/scope_coverage.py` (pure)

Stdlib plus `proposal_tasks`, `redaction`, `context_snapshot`.

Ledger shape:

```json
{"ledger_version": 1,
 "items": [{"id": "2", "status": "done",
            "files": ["internal/pa/webhook_test.go"], "tests": []},
           {"id": "1", "status": "not_done", "reason": "profiling not run"}]}
```

`parse_ledger(raw)`: at most 256 KiB and 256 entries, 32 files and 32 tests per
entry, no unknown keys, no duplicate ids; otherwise the ledger is malformed.
`reason` and `report` are checked only for presence. They are never persisted or
rendered.

Per item, first matching rule:

| Condition | Status / reason code |
| --- | --- |
| ledger absent / malformed / tracked or in the diff | `not_done` / `ledger_missing`, `ledger_malformed`, `ledger_tracked` |
| no entry | `not_done` / `absent_from_ledger` |
| claimed `not_done` | `not_done` / `declared` |
| `not_applicable`, empty reason | `not_done` / `unjustified` |
| `not_applicable`, item not conditional | `unverified` / `not_applicable_unconfirmed` |
| `done`, no files, tests or report | `not_done` / `no_evidence` |
| evidence value of invalid shape (path not repo-relative or containing `..`; test name not `[A-Za-z_][A-Za-z0-9_./:-]{3,199}`; credential shape) | `not_done` / `evidence_rejected` |
| a file not added or modified by the diff, or a test name not on an added line | `not_done` / `evidence_not_in_diff` |
| report only, not conditional | `unverified` / `report_only` |
| test item, no test name, not conditional | `unverified` / `test_not_named` |
| test item whose test name is claimed by more than one test item | `unverified` / `test_name_reused` (every item that used it) |
| otherwise | `done` or `not_applicable` |

Ledger ids that are not items are ignored: the ledger cannot add scope.

`Coverage(state, reason, items, remaining, ledger_digest)`; precedence `unknown`
> `partial` > `unverified` > `complete`. Invariant: a non-`complete` coverage has
non-empty `remaining` (items not `done` / `not_applicable`; more than 32 become
31 plus `more`; with no observable items one entry `scope-unobserved` carrying
the reason code). Under `unknown` every observed item is `not_done` with the
coverage reason. Refusal-marker `remaining` entries are part of `remaining`. The
uncapped id list is kept separately for the continuation.

`closing_references(text)` matches `close[sd]?|fix(es|ed)?|resolve[sd]?`,
case-insensitive, optional colon, then `#N`, `owner/repo#N`, `GH-N` or a GitHub
issue URL.

Known limits of a mechanical check, pinned by tests so they are not mistaken for
guarantees: one changed file may serve as evidence for several implementation
items; a test name only has to appear on an added line and need not be a test;
only `T` ids are treated as test items, so other required-test ids (such as `R`)
pass on a changed file alone. Consequence: an agent that names a distinct added
identifier per test item can still obtain `complete` on a one-file diff.

### 3. Evaluation in the attempt

- Initial prompt: the ledger step, "`not_done` is expected and gives a `Refs`
  PR", and no closing keywords in commit messages. The review-feedback prompt
  gains only the no-closing-keyword instruction. The ledger filename joins
  `.git/info/exclude`.
- Before the model run: read the four digest files once, require
  `content_digest_of` of those bytes to equal `obs.proposal_digest` (and
  `ref.grant_digest` when set), and keep the `tasks.md` bytes. Otherwise coverage
  will be `unknown` / `scope_unobserved`.
- Step 6c, after the typecheck: `_evaluate_scope` recomputes
  `proposal_content_digest` (mismatch: `unknown` /
  `proposal_changed_during_run`), parses the snapshot, checks with `git
  ls-files` that the ledger is untracked, reads it with a bounded read, and
  observes the diff against `origin/HEAD...HEAD`: names with `git -c
  core.quotePath=false diff --name-status -z --no-renames` (deletions do not
  count), and added lines from hunk bodies only (not `+++` headers) of `git diff
  -U0`, capped at 2 MiB. If the cap is hit and a claimed test is not found:
  `unknown` / `diff_truncated`. A non-empty refusal-marker `remaining` list is
  merged in and makes coverage at best `partial`. Any exception: `unknown` /
  `scope_unobserved`.
- The result is stored on `obs.scope` and `ref.scope` (new field, default None),
  and `obs.remaining` takes `coverage.remaining`.
- `_note_pushed` **merges** instead of assigning: existing entries first, then
  marker entries with new ids, capped at 32. Review-remediation behaviour is
  unchanged.

### 4. Completion record

`_classify_result` is unchanged: non-empty `obs.remaining` already turns a
gates-passed result into `incomplete`. `_verification_records` appends
`task_coverage` (`required=False`): `complete` `pass`/`exit_zero`, `partial`
`fail`/`exit_nonzero`, `unverified` `unknown`/`not_applicable`, `unknown`
`unknown`/`observation_failed`. `completion_from_result` adds
`EvidenceRef(ledger_digest, "task_ledger")` when ledger bytes were read.

`select_authoritative`: a fallback record also supersedes when it is `incomplete`
with a `head_sha` and the primary has none. Otherwise the table is unchanged.

### 5. Issue linkage

- Default deny in `_pr_title_and_body`: with the gate on, pass `force_refs=True`
  to `_issue_reference_line` unless `getattr(ref, "scope", None)` is `complete`.
  No signature changes above it, and the shepherd's own `ProposalRef` (no such
  field) therefore always gets `Refs`. `force_refs` skips the classifier.
- Body section "Scope coverage (tasks.md)": the state, one `id: status (reason
  code)` line per item, or `not evaluated`; when not complete, "Not verified:
  ..." and "This PR does not claim the full approved scope." Only orchestrator
  text and grammar-checked ids, so the body cannot gain a closing reference.
- `_scrub_closing_references`, before the initial push and the follow-up push:
  scan `git log --format=%B HEAD --not origin/HEAD [old_head]`. On a match, if
  that range has no merge commit, resolve the committed tree first
  (`tree=$(git rev-parse HEAD^{tree})`), create one commit with `git commit-tree
  <tree> -p <base>` (base: the merge base on the initial path, `old_head` on the
  follow-up path) and an orchestrator message, then move the branch to it with
  `git reset --soft <new commit>`. Resetting before the tree is resolved would
  push the base tree and drop the agent's changes. Staged but uncommitted changes
  are never added. Advisory refutations in the replaced follow-up commit
  bodies are lost; that is accepted. If the range has a merge commit, or git
  cannot be read, do not push. The initial path ends `needs-triage` /
  `scope-closing-reference`. The follow-up path must end in a bounded shepherd
  class, never the transient arm that reruns the paid turn every tick: new exit
  `EXIT_SCOPE_SCRUB_REFUSED = 55` (merge commit) in the shepherd's deterministic
  set, new exit `EXIT_SCOPE_SCRUB_UNREADABLE = 56` (git unreadable) in its
  harness set (bounded by `MAX_HARNESS_FAILURES`), each with an error prefix in
  `_review_feedback_exit_code` and an entry in `_EXIT_CODE_COMPLETIONS`
  (`deterministic_failure` / `policy_gate`, and `harness_failure` /
  `unexpected_error`). Applies whatever the coverage: the PR body is the only
  linkage channel.

### 6. Status and announcement

The in-progress write clears `scope`. The `implemented` write adds:

```yaml
scope:
  coverage: partial          # complete | partial | unverified | unknown
  # reason: <code>           # only when coverage is unknown
  proposal_digest: sha256:...
  ledger_digest: sha256:...  # or absent
  head_sha: "..."            # the verdict applies to this head only
  items:
    - {id: "2", status: done, files: [internal/pa/webhook_test.go]}
    - {id: "1", status: not_done, reason: declared}
  continuation:              # only when coverage != complete
    state: recorded
    items: ["1", "3", "4", "5", "6", "T1", "T2", "T3", "T4", "T5", "T6"]
    from_pr: https://github.com/...
```

Only accepted, shape-checked evidence of `done` items is stored. `head_sha` is
read from `obs.head_sha` after the push (and any scrub), never from `HEAD` at
step 6c. The `open` arm keeps an existing block only if its `head_sha` and
`proposal_digest` match the adopted PR and current content, else writes `coverage: unknown`, `reason:
not_evaluated`. The shepherd's recovery writes no block; absence means not
evaluated. The status stays `implemented`. The announcement reads `ref.scope` and
lists ids (not summaries), or says coverage was not evaluated by this run.

## Follow-up slices (not approved by this proposal)

| Slice | Owner repo | Prerequisite | Carries |
| --- | --- | --- | --- |
| S2: re-check coverage after follow-up commits against `scope.head_sha` (never upgrade); render evidence and sanitised summaries in the PR body; investigator guidance for `[conditional]` | mctl-agents | slice 1 | issue 1 and 4 hardening; #1584-style late commits |
| S3: show `scope` and continuation on the decide page | mctl-api, mctl-portal (unverified) | slice 1 | issue 5 "shown on the decide page" |
| S4: continuation as a new revision or resume intent with a fresh approval (DevLoop resume refuses `work_merged`) | mctl-agents, mctl-api | S3, ADR 011 resume | issue 5 "needs a fresh owner approval" |
| S5: v1alpha2 with required `task_coverage` and per-item records | mctl-agents | #679 readers upgraded | ADR 021 end state |

Slice 1 is safe without them: partial work uses `Refs`, the issue stays open,
and nothing starts a run from the continuation. Recovery for the remaining scope
is the existing manual route (amend or open a follow-up proposal and approve it).

## Incident matrix

| Incident | Record | Coverage |
| --- | --- | --- |
| telegram#1572 / PR #1576 | `complete` 4/4, `Closes`, one file | covered by T3, T4, T5 |
| telegram#1476 | research-only; a `no_commits` failure, later `refused-scope`; no commits | not covered by this gate (never reaches evaluation); refusal typing is #1135, pre-approval implementability #997. A report committed as a file would be `unverified` (T5) |
| telegram#1446 | `refused-blocked` on the gate line in its tasks.md, no commits | not covered by this gate; #1151 |
| telegram#1584 | design amendments accepted by owner comment, proposal digest unchanged, `Refs`, later fix-up commits | not covered by this gate: coverage is measured against the approved digest, comments are invisible, later commits are S2. No owning issue identified for amendment acceptance |

## Alternatives

1. v1alpha2 with a new outcome now: existing readers reject unknown codes. Reuse
   `incomplete` / `known_work_remains`; version later (S5).
2. A model-based verifier: costs budget per attempt and is another self-declared
   judgement; belongs with independent review (ADR 025).
3. Coverage from the diff only: many items name no file, so most would be
   `unknown`.
4. Block the push on partial coverage: discards useful work such as #1576.

## Platform impact

- Migrations: none. `scope:` is an additive key; the record stays valid
  v1alpha1. Absent `scope:` means not evaluated, never complete.
- Behaviour change: attempts without a valid ledger end `incomplete` with `Refs`.
  Report-only work (as in #1572 tasks 1, 6 and most tests) is `unverified` unless
  the approved item is marked `[conditional]`, so many PRs will use `Refs` and
  their issues must be closed by a person.
- Gate `off`: `complete` in the projection looks the same as a verified one;
  ADR 021 must say so.
- Downstream: no automated consumer of `incomplete` in this repo; DevLoop keys
  off `implemented`.
- Rollout reality: 1.118.0 is held (`.github/release/hold.json`), so merging
  ships nothing. Production needs a lifted hold or a reviewed backport to the
  1.117.x hotfix line, then image rollout and registry publication/promotion (the
  registry pin overrides CWFT defaults, #1150). None is authorized here.
- Version skew: no worker or workflow change. The implement, shepherd and
  reconcile workflows (`cwft-mctl-agents-reconcile.yaml` runs
  `run_shepherd --reconcile` with its own image pin) must all run the new agent
  image, including their registry pins: any of the last two on an old image can
  still open a recovery PR with `Closes`.
- Implementer envelope: the production implement template sets
  `IMPLEMENTER_TIMEOUT_SECONDS=5400` and `IMPLEMENTER_BUDGET_USD=20.00` (the
  900 s / 3.00 USD values are manifest and code defaults). Whether one run fits is
  not measured. A run that cannot finish must refuse or end partial; it must not
  drop tests.
- Security: no new authority or credential. No agent text reaches the PR body,
  comment or status; only grammar-checked ids, paths and test names.

## Unverified

- mctl-api (checked-out `bd3dd7e`, grep only) and mctl-portal: tolerance of the
  additive `scope:` key and any display of completion were not established.
- mctl-gitops: only the implement CWFT and proposal files were read; CI
  validators of `.status.yaml` were not.
- GitHub closing-keyword behaviour is from documentation and the #1576 record; it
  was not tested. No test of this repository was executed during amendment.

## Open owner decisions

| # | Decision | Default taken |
| --- | --- | --- |
| D1 | May report-only `done` or `not_applicable` count as covered? | No, unless the approved item is marked `[conditional]` |
| D2 | May a mechanically `complete` verdict emit `Closes`? An agent that names a distinct added identifier per test item can still get `complete`, so `Closes`, on a one-file diff like #1576 | Yes, with today's spike classifier; the alternative is `Refs` always |
| D3 | Is a verdict bound to the implementer head acceptable until S2, although review-fix commits can follow a `Closes` PR? | Yes; before this change every such PR already used `Closes` |
| D4 | Is a recorded-only continuation enough for slice 1 (issue point 5 partly delivered)? | Yes; S3 and S4 stay open on the issue |
| D5 | Exceptions for tasks.md shapes the parser rejects (incident-responder, older templates)? | None: `unknown`, `Refs` |
| D6 | Keep `incomplete` / `known_work_remains` for `partially_completed`? | Yes until S5 |
