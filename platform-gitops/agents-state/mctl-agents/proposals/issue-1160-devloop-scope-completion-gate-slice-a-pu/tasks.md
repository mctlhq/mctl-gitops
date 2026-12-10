# Tasks: issue-1160-devloop-scope-completion-gate-slice-a-pu

Basis: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`. This is slice A
of #1153 (parent tasks 1-2, tests T1-T2). No existing file is edited. The PR
may use `Closes #1160` and must never close #1153. The orchestrator writes the
PR body and names only #1160, so the commit message body carries
`Refs mctlhq/mctl-agents#1153` with no closing keyword; the operator adds that
line to the PR body and checks `closingIssuesReferences` before merge. This is
not a reason to refuse the task.

- [ ] 1. Add `orchestrator/proposal_tasks.py` (design section 1:
  `TaskItem`, `TaskDefect`, `TaskList`, `DEFECT_CODES`, `MAX_TASK_ITEMS`,
  `parse_task_items`). Copy the two fixtures byte for byte from mctl-gitops into
  `tests/fixtures/proposal_tasks/telegram-1572-tasks.md` and
  `tests/fixtures/proposal_tasks/academy-656-tasks.md`. Sources, under
  `agents-state/` in mctl-gitops (reachable through `$MCTL_GITOPS_ROOT`,
  `$STATE_DIR` or relative to `$PROPOSAL_DIR`):
  `mctl-telegram/proposals/issue-1572-perf-test-make-internal-pa-tests-faster/tasks.md`
  (sha256 `8411354f7dd501e415b09d3cbcd1dc168d7171bb5366682d1d16377f98fa7d95`) and
  `mctl-academy/proposals/issue-656-w1b-task-11-revocation-and-connected-app/tasks.md`
  (sha256 `6885213a6e5d6efdaf68d1ad13a80a515c4a6840a9ada48e687e02c17cdfe72c`). Add
  `tests/test_proposal_tasks.py` (T1). — DoD: the module imports only the
  standard library; every defect has a code in `DEFECT_CODES`; T1 passes.
- [ ] 2. (depends on 1) Add `orchestrator/scope_coverage.py` (design section 2:
  `parse_ledger`, `parse_name_status_z`, `parse_added_lines`,
  `DiffObservation`, the rule table, `ItemCoverage`, `Coverage` with its
  non-empty-remaining invariant, `evaluate`, `closing_references`). Add
  `tests/test_scope_coverage.py` (T2). — DoD: the module imports only the
  standard library, `proposal_tasks`, `redaction` and `context_snapshot`; every
  reason code has a test; T2 passes; `ruff check`, `mypy` and the full
  `pytest` suite pass; `git grep -n "proposal_tasks\|scope_coverage" orchestrator`
  shows no importer except `scope_coverage.py`.

## Tests

- [ ] T1. `tests/test_proposal_tasks.py`:
  - The #1572 fixture gives ids 1-6 and T1-T6 in order, with no defect.
  - The academy #656 fixture gives all 30 ids, including `T6` from
    `T6 (#637, existing).` and the `R` items, with no defect.
  - Checkbox lines inside backtick and tilde fences are ignored. A shorter
    closing fence does not close.
  - Each of these gives its defect code: an unrecognised checkbox line, an
    indented checkbox, a numbered checkbox (`1. [ ]`), `[~]`, a duplicate id,
    an unterminated fence, zero items and 257 items. `unparsed_task_line`
    carries its line numbers.
  - `[conditional]` counts only on the checkbox line.
  - `is_test` is set for `T` ids only.
  - Accepted forms: `**T1.**`, `**T1**.`, `T-1.` and `1.2a:`.
  - Two indented continuation lines that start with inline triple backticks
    give every id and no defect.
  - No silent loss, each case giving a defect: an unclosed indented fence closed
    by a later one; a closer indented four or more spaces or less than its
    opener; `- - [ ] 2.`, `1. - [ ] 2.`, `- [    ] 2.`, `- [ ][conditional] 2.`,
    `- [x][T2] 2.`, `- [ ]: 2.`, `- [  ] 2.`,
    `- [>] 2.`, `- [!] 2.`, `- [x ] 2.`, `-[ ] 2.`, `> - [ ] 2.`; `2.1 text`
    and `1.5x`; an id over 64 characters. A BOM-prefixed first item parses, and
    `- [x](url)` and `- [1]: url` are ignored.
  - Defect priority with two defects in one file. `[conditional]` inside a
    backtick span does not count.
  - An AST import check shows the module imports nothing outside the standard
    library.
- [ ] T2. `tests/test_scope_coverage.py`:
  - One case per rule-table row (rows 1-12, with each row-1 reason separately).
  - Precedence between rows, for example a `done` item with a credential-shaped
    path is `evidence_rejected`, not `evidence_not_in_diff`.
  - Coverage precedence `unknown` > `partial` > `unverified` > `complete`.
  - `Coverage` raises when it is not complete and `remaining` is empty.
  - 33 or more remaining give 31 plus `more`, while `remaining_ids` is uncapped.
  - Unknown ledger ids are ignored, also for `diff_truncated`. A repeated marker
    id appears once, and a marker naming a `done` item is listed.
  - Whole-identifier matching: `test_a` does not match `test_ab`.
  - A `+++ b/x` header is not an added line, and a `D` entry from the
    name-status output is not evidence.
  - `parse_added_lines` sets `truncated` above the cap and not at it, and a claimed test that is
    missing under truncation gives `unknown` / `diff_truncated`.
  - Each of these is never `complete` and has non-empty `remaining`:
    `tasks=None`, every `TaskList` defect, an empty defect-free `TaskList`,
    `diff=None`, `unknown_reason`, a malformed ledger (oversized, over 256
    entries, over 32 files or tests, unknown key, duplicate id, duplicate JSON
    key, missing `id` or `status`, wrong type, bad status, `ledger_version` `true` or `1.0`, deeply
    nested, not JSON) and a tracked ledger.
  - Priority among coverage-level reasons. Empty `reason` and `report` give
    rules 4 and 6, not a malformed ledger.
  - `parse_name_status_z` raises on an unknown status, an empty path and truncated
    input.
  - Credential-shaped paths, test names, marker ids and marker summaries appear
    nowhere in `repr(coverage)`. Build such literals by concatenation.
  - `Coverage` also raises when it is complete and `remaining` is non-empty.
  - Marker `remaining` entries are merged and cap the result at `partial`, also
    when every marker id is rejected.
  - The known-limit cases: one file for several items, and `R` items passing
    on a file alone.
  - `closing_references` positives cover all four target forms, a colon and
    mixed case, `Fixes:#5`, `closed`, `fixes` and `resolves`. Negatives: `Refs #1`, `prefix#1`, `fixture #1` and no number.
  - An AST import check covers the allowed imports.

## Rollback

Revert the merge commit. Nothing imports either module, so the revert has no
runtime effect and needs no redeploy.
