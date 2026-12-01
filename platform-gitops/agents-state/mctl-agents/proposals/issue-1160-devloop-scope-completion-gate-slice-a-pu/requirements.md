# Scope completion gate, slice A: pure tasks.md parser and scope-coverage verifier

## Context

Issue mctlhq/mctl-agents#1160 is slice A of #1153 ("devloop: implementer reports
outcome complete" when only part of the approved scope was done, as in
mctl-telegram#1572 / PR #1576). The approved #1153 slice 1 proposal (gitops
`platform-gitops/agents-state/mctl-agents/proposals/issue-1153-devloop-implementer-reports-outcome-comp`,
digest `sha256:bf6500125c3a2b6aeeb93890552c871d8b9ae094000d2e95dfe6a5866aab1f15`)
was refused by the implementer as too large (`refused-scope`, run
`mctl-agents-implement-2bfe1dcc`) and is now `needs-triage`. The implementer recommended
splitting it into slices A, B and C. This proposal covers slice A only: parent
tasks 1 and 2 with tests T1 and T2. That means two new pure modules,
`orchestrator/proposal_tasks.py` and `orchestrator/scope_coverage.py`, plus
their unit tests.

The modules are building blocks. Nothing calls them after this slice, so runtime
behaviour does not change. Slice B (evaluation in `run_implementer.py`, the
`task_coverage` record, default-deny `Refs`, the `.status.yaml` `scope:` block)
and slice C (closing-reference scrub of commit messages, shepherd exits 55/56)
consume them later, each with its own approval. The parent design is research
input only; its approval does not carry over.

## User stories

- AS the DevLoop implementer (a later slice) I WANT one strict, shared parser
  for a proposal's `tasks.md` SO THAT the approved scope is counted the same
  way everywhere, and every unparseable shape gets a named defect instead of
  being silently skipped.
- AS the DevLoop implementer (a later slice) I WANT a pure verifier that checks
  the agent's self-reported task ledger against the observed diff SO THAT a
  partial run can never be reported as complete coverage.
- AS a platform operator I WANT every coverage verdict to carry a reason code
  and a non-empty remaining list when it is not complete SO THAT I can see
  what is left without reading model output.
- AS a reviewer of this slice I WANT both modules to be pure and unused SO THAT
  merging them cannot change any production run.

## Acceptance criteria (EARS)

Parser (`orchestrator/proposal_tasks.py`):

- WHEN `parse_task_items(text)` is given the mctl-telegram #1572 `tasks.md`
  fixture THE SYSTEM SHALL return items with ids `1`-`6` and `T1`-`T6` in file
  order and no defect.
- WHEN `parse_task_items(text)` is given the copied mctl-academy
  `issue-656-w1b-task-11-revocation-and-connected-app/tasks.md` fixture THE
  SYSTEM SHALL return all 30 ids, including `T6 (#637, existing).` as `T6`
  and the `R` items such as `R7d`, and no defect.
- WHEN a checkbox line sits inside a fenced code block (backtick or tilde,
  opened and closed as design.md section 1 defines) THE SYSTEM SHALL ignore
  it. A line with an inline triple-backtick span SHALL NOT open a fence.
- IF a fence is never closed, or text inside an indented fence is indented less
  than its opener, THEN THE SYSTEM SHALL report defect
  `unterminated_fence`.
- IF a checkbox-like line is not a column-0 item with `[ ]`, `[x]` or `[X]` and
  a recognised id (for example it is indented, numbered, quoted, `[~]`, `[  ]`,
  `-[ ]` or has the id `2.1` followed by text without punctuation) THEN THE
  SYSTEM SHALL report defect `unparsed_task_line` with its 1-based line
  numbers. No checkbox-like line outside a fence is dropped without a defect.
- IF two items share an id THEN THE SYSTEM SHALL report defect
  `duplicate_task_id`.
- IF there are no items THEN THE SYSTEM SHALL report defect `no_items`. IF
  there are more than 256 THEN THE SYSTEM SHALL report defect
  `too_many_items`.
- WHEN an item's checkbox line contains `[conditional]` THE SYSTEM SHALL set
  `conditional=True` on that item, unless it sits inside a backtick span. Text on
  continuation lines SHALL NOT set it.
- WHEN an item id starts with `T` THE SYSTEM SHALL set `is_test=True`.
- WHILE the module is in the tree THE SYSTEM SHALL import only the standard
  library, and never `run_implementer`.

Verifier (`orchestrator/scope_coverage.py`):

- WHEN `parse_ledger(raw)` receives more than 256 KiB, more than 256 entries,
  more than 32 files or tests in an entry, an unknown key, a duplicate id, a
  status outside `done` / `not_done` / `not_applicable`, a duplicate JSON key,
  a missing `id` or `status`, a wrong type, a `ledger_version` that is not the
  integer `1`, or
  bytes that are not JSON (including deeply nested input) THE SYSTEM SHALL
  return a malformed ledger, never a partial parse and never an exception.
- WHEN items are evaluated THE SYSTEM SHALL apply the rule table of design.md
  in order, first match wins, and give every item a status and a named reason
  code.
- WHEN coverage is computed THE SYSTEM SHALL use the precedence
  `unknown` > `partial` > `unverified` > `complete`.
- WHILE coverage is not `complete` THE SYSTEM SHALL return a non-empty
  `remaining` list. That list is capped at 32 entries (31 plus `more`) and
  holds the entry `scope-unobserved` when no item could be observed. The
  uncapped id list SHALL be kept separately, without synthetic ids.
- THE SYSTEM SHALL keep file and test evidence only for items accepted as
  `done`, and SHALL NOT copy ledger text, marker summaries or credential-shaped
  strings into any field of the result.
- IF `tasks.md` is unreadable (the caller passes `tasks=None`) or has any parser
  defect, or the ledger is absent, malformed or tracked, or the caller reports that the
  diff could not be observed, THEN THE SYSTEM SHALL NOT return `complete`.
- WHEN the ledger names an id that is not a `tasks.md` item THE SYSTEM SHALL
  ignore that entry.
- WHEN a claimed test name is looked up THE SYSTEM SHALL match whole
  identifiers on added diff lines only. A `+++` header SHALL NOT count as an
  added line, and a deleted file SHALL NOT count as evidence.
- WHEN refusal-marker `remaining` entries are passed in THE SYSTEM SHALL
  include them in `remaining`, and coverage SHALL be at best `partial`.
- WHEN `closing_references(text)` is called THE SYSTEM SHALL find every
  `close[sd]?|fix(es|ed)?|resolve[sd]?` keyword (case-insensitive, optional
  colon) followed by `#N`, `owner/repo#N`, `GH-N` or a GitHub issue URL. It
  SHALL return nothing for text without such a reference.
- WHILE the module is in the tree THE SYSTEM SHALL import only the standard
  library, `orchestrator.proposal_tasks`, `orchestrator.redaction` and
  `orchestrator.context_snapshot`, and never `run_implementer`.

Integration boundary:

- WHEN the implementation is committed THE commit message SHALL reference
  `Refs mctlhq/mctl-agents#1153` and SHALL NOT carry a closing keyword for it.
- WHILE this slice is merged and later slices are not THE SYSTEM SHALL have no
  runtime caller of either module, and no file other than the two modules, their
  two test files and their fixture files SHALL change.

## Out of scope

- Any edit to `orchestrator/run_implementer.py`, `orchestrator/run_shepherd.py`,
  `orchestrator/implementation_completion.py`,
  `orchestrator/temporal/dev_loop.py`, ClusterWorkflowTemplates, ADR 021,
  `tests/conftest.py`, or `.status.yaml` handling.
- The `IMPLEMENTER_SCOPE_GATE` switch, the ledger prompt, `.git/info/exclude`,
  `_evaluate_scope`, running `git diff`, the `task_coverage` verification
  record, `select_authoritative`, `Refs`/`Closes` linkage, the PR body section,
  the `scope:` status block and the announcement. These belong to slice B
  (parent tasks 3, 4 and 6).
- `_scrub_closing_references`, exits 55 and 56, and shepherd classification.
  These belong to slice C (parent task 5).
- Parent tests T3-T11 and every T1/T2 assertion that needs a runtime caller.
- Reuse of the parser by #997, #1032 or #1151.
- A manual `CHANGELOG.md` edit (release-please owns it).

## Open questions

- The issue asks for a "copy" of the mctl-academy fixture. This proposal stores
  both fixtures as files under `tests/fixtures/proposal_tasks/`, copied byte
  for byte from mctl-gitops at the time of implementation, so the tests do not
  read gitops at run time. If the source files change later, the copies stay
  frozen, and that is intended.
- The parent design fixes the ledger filename and the diff commands only in
  section 3 (slice B). This slice exposes pure helpers that take the outputs of
  `git diff --name-status -z --no-renames` and `git diff -U0` as text. Slice B
  must call git with exactly those flags. If slice B changes them, these
  helpers change with it.
- Parent design decision D1 (report-only `done` counts only for
  `[conditional]` items) and D5 (no exceptions for rejected shapes) are taken
  as the defaults here. They are encoded in the rule table, so reversing either
  is a one-row change.
