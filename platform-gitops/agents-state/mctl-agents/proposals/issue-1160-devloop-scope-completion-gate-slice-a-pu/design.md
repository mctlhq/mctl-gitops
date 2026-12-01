# Design: issue-1160-devloop-scope-completion-gate-slice-a-pu

## Current state

Audited code: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49` (the
clone's HEAD). This is the same basis as the parent #1153 proposal.

- `orchestrator/proposal_tasks.py` and `orchestrator/scope_coverage.py` do not
  exist. No module in `orchestrator/` parses `tasks.md` checkbox items.
  `orchestrator/sdd/convert.py` classifies lines as `checkbox` or `bullet` for
  the OpenSpec conversion spike (`"- [" in ln[:6]`), assigns no ids, and is
  not a parser this gate could share. `run_issue_investigator.py` only emits
  the `- [ ] 1.` / `- [ ] T1.` template.
- `orchestrator/implementation_completion.py` caps every list at
  `MAX_LIST_ITEMS = 32`. Remaining-work ids must match
  `_ITEM_ID_RE = [A-Za-z0-9._-]{1,64}` and summaries are at most
  `MAX_SUMMARY_CHARS = 256`. `incomplete` requires non-empty `remaining_work`.
  It imports `context_snapshot` and `redaction` only. Its stdlib-plus-two-modules
  purity is the pattern followed here.
- `orchestrator/run_implementer.py` `_parse_marker_remaining` turns the refusal
  marker's `remaining` into `tuple[tuple[str, str], ...]` (item_id, summary),
  capped at `MAX_REMAINING_ITEMS = ic.MAX_LIST_ITEMS`. The verifier accepts
  exactly that shape as its optional marker input, so slice B can pass it
  through unchanged.
- `orchestrator/redaction.py` provides `contains_credential(text)`, the shared
  credential-shape screen, and imports only `re`.
  `orchestrator/context_snapshot.py` provides `hash_bytes(raw)` (the one
  `sha256:` rule) and `canonical_json`.
- Tests live flat in `tests/test_*.py`. Fixtures live under `tests/fixtures/<topic>/`
  (for example `tests/fixtures/sdd`, `tests/fixtures/human_input`).
  `tests/conftest.py` puts the repo root on `sys.path`. Lint and type checks are
  ruff (`[tool.ruff]`) and mypy (`[tool.mypy]`) in `pyproject.toml`.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/agents-state/mctl-agents/proposals/issue-1153-devloop-implementer-reports-outcome-comp/`
  (`.status.yaml`, `design.md`, `tasks.md`): `needs-triage`, failure
  `refused-scope`, run `mctl-agents-implement-2bfe1dcc`, with the
  recommendation to split into A (tasks 1-2, T1-T2), B and C. Design sections
  1 and 2 are the basis of this proposal.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-telegram/proposals/issue-1572-perf-test-make-internal-pa-tests-faster/tasks.md`:
  12 column-0 checkbox items, ids 1-6 and T1-T6.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-academy/proposals/issue-656-w1b-task-11-revocation-and-connected-app/tasks.md`:
  30 checkbox lines, all column-0. Their ids are 1-6 and T and R items, for
  example `T6 (#637, existing).`, `R7d.` and `R22.`.
- No mctl MCP tool was called. This slice adds two unused pure modules and
  changes no deployed service, tenant, env var or workflow template, so there
  is no deployed configuration to check.

## Proposed solution

Two new pure modules, two test files and two fixture files. Nothing else
changes.

### 1. `orchestrator/proposal_tasks.py` (stdlib only)

```python
@dataclass(frozen=True)
class TaskItem:
    id: str; summary: str; line: int; conditional: bool; is_test: bool

@dataclass(frozen=True)
class TaskDefect:
    code: str            # one of DEFECT_CODES
    lines: tuple[int, ...] = ()

@dataclass(frozen=True)
class TaskList:
    items: tuple[TaskItem, ...]
    defect: TaskDefect | None   # None iff the file is fully parsed
    @property
    def ok(self) -> bool: ...

DEFECT_CODES = frozenset({"unterminated_fence", "unparsed_task_line",
                          "duplicate_task_id", "no_items", "too_many_items"})
MAX_TASK_ITEMS = 256
def parse_task_items(text: str) -> TaskList: ...
```

Rules (parent design section 1):
- Fences: a line matching `^\s{0,3}(`{3,}|~{3,})` opens a fence. Only a line
  of the same character with at least the same length closes it. Lines inside
  are skipped. EOF inside a fence gives `unterminated_fence`.
- Checkbox line: `^\s*(?:[-*+]|\d+[.)])\s+\[[ xX~/-]?\](?!\()`. The negative
  lookahead keeps markdown links such as `- [x](url)` out.
- Item: `^[-*+] \[[ xX]\] ` at column 0, then an id
  `[A-Za-z]{0,3}-?\d+(?:\.\d+)*[a-z]?`, optionally wrapped in `**`, then `.`,
  `:` or ` (`. The punctuation may sit inside or outside the bold wrapper. This
  accepts `1.`, `T1.`, `R7d.`, `T-1.`, `**T1.**`, `**T1**.` and
  `T6 (existing).`.
- Any other checkbox line gives `unparsed_task_line` with all such line numbers.
- Defect priority, so that exactly one is reported: `unterminated_fence` >
  `unparsed_task_line` > `duplicate_task_id` > `too_many_items` > `no_items`.
  Items found before the defect are still returned, so later slices can list
  them, but `ok` is False.
- `conditional` is set only when the checkbox line itself contains
  `[conditional]`. `is_test` is set when the id starts with `T`. `summary` is
  the rest of the checkbox line, stripped. It is kept for callers and is never
  rendered by this slice.

### 2. `orchestrator/scope_coverage.py` (stdlib + `proposal_tasks`, `redaction`, `context_snapshot`)

Inputs are plain values. All git and file I/O stays with slice B.

```python
@dataclass(frozen=True)
class LedgerEntry: id: str; status: str; files: tuple[str, ...]; tests: tuple[str, ...]
                   has_reason: bool; has_report: bool
@dataclass(frozen=True)
class Ledger: entries: Mapping[str, LedgerEntry] | None; defect: str | None; digest: str | None
def parse_ledger(raw: bytes | None) -> Ledger
    # None -> defect "ledger_missing"; anything invalid -> "ledger_malformed"

@dataclass(frozen=True)
class DiffObservation:
    changed_files: frozenset[str]   # added or modified only
    added_lines: tuple[str, ...]
    truncated: bool
def parse_name_status_z(raw: bytes) -> frozenset[str]   # drops D entries
def parse_added_lines(diff_text: str, *, max_bytes: int = 2 * 1024 * 1024) -> tuple[tuple[str, ...], bool]
    # hunk bodies only; '+++ ' headers excluded; returns (lines, truncated)

@dataclass(frozen=True)
class ItemCoverage: id: str; status: str; reason: str; files: tuple[str, ...]; tests: tuple[str, ...]
@dataclass(frozen=True)
class Coverage:
    state: str            # complete | partial | unverified | unknown
    reason: str | None    # coverage-level code when unknown
    items: tuple[ItemCoverage, ...]
    remaining: tuple[tuple[str, str], ...]   # capped, (item_id, summary)
    remaining_ids: tuple[str, ...]           # uncapped, for the continuation
    ledger_digest: str | None
    # __post_init__ raises ValueError if state != complete and remaining is empty,
    # or state == complete and remaining is non-empty

def evaluate(tasks: TaskList | None, ledger: Ledger, diff: DiffObservation | None, *,
             ledger_tracked: bool = False,
             unknown_reason: str | None = None,
             marker_remaining: Sequence[tuple[str, str]] = ()) -> Coverage

def closing_references(text: str) -> tuple[str, ...]
```

Ledger parsing: the input is at most 256 KiB of UTF-8 JSON with top-level keys
`ledger_version` (must be `1`) and `items`. There are at most 256 entries. Entry
keys are limited to `id`, `status`, `files`, `tests`, `reason` and `report`, with
at most 32 files and 32 tests. Duplicate ids are rejected. Any violation makes
the whole ledger malformed. `reason` and `report` are checked only for being
non-empty strings and are kept only as booleans, never as text. The ledger
digest is `hash_bytes(raw)`.

Rule table, applied per item; the first match wins:

| # | Condition | Status / reason code |
| --- | --- | --- |
| 1 | ledger absent / malformed / tracked | `not_done` / `ledger_missing`, `ledger_malformed`, `ledger_tracked` |
| 2 | no ledger entry for the item | `not_done` / `absent_from_ledger` |
| 3 | entry `not_done` | `not_done` / `declared` |
| 4 | `not_applicable` without a reason | `not_done` / `unjustified` |
| 5 | `not_applicable`, item not `[conditional]` | `unverified` / `not_applicable_unconfirmed` |
| 6 | `done` with no files, tests or report | `not_done` / `no_evidence` |
| 7 | evidence of invalid shape: path absolute, containing `..` or a backslash; test name not `[A-Za-z_][A-Za-z0-9_./:-]{3,199}`; `contains_credential` true | `not_done` / `evidence_rejected` |
| 8 | a file not in `changed_files`, or a test name not found as a whole identifier on an added line | `not_done` / `evidence_not_in_diff` |
| 9 | report only, item not `[conditional]` | `unverified` / `report_only` |
| 10 | test item, no test name, not `[conditional]` | `unverified` / `test_not_named` |
| 11 | test item whose test name is also claimed by another test item | `unverified` / `test_name_reused` (every item using it) |
| 12 | otherwise | `done` / `verified` or `not_applicable` / `conditional_confirmed` |

Coverage-level `unknown`, where every item is `not_done` with that reason, comes
from these cases:
- `tasks` is None (`tasks_unreadable`);
- the task list has a defect (the defect code);
- `diff` is None (`diff_unobserved`);
- `diff.truncated` is set and a claimed test name was not found
  (`diff_truncated`);
- the caller passes `unknown_reason`, for example
  `proposal_changed_during_run` or `scope_unobserved` in slice B.

A ledger defect is not coverage-level unknown. It is rule 1, so coverage is
`partial`. Coverage state is `unknown` if any of the above apply. Otherwise it
is `partial` if any item is `not_done` or marker entries exist. Otherwise it is
`unverified` if any item is `unverified`. Otherwise it is `complete`.

Remaining:
- Items not `done` or `not_applicable` are listed in task order, with the
  summary `"<status>: <reason>"`. Agent text and `tasks.md` text are never
  copied in.
- Marker entries follow, deduplicated by id.
- More than 32 entries become 31 plus `("more", "<n> more items")`.
- With no observable items, the list holds one `("scope-unobserved", reason)`
  entry.

Ledger ids that are not items are ignored, so the ledger cannot add scope.
Whole-identifier match means the name occurs on an added line delimited by
non-`[A-Za-z0-9_]` characters.

`closing_references`: the regex is
`(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s+` followed by
`(?:[\w.-]+/[\w.-]+)?#\d+`, `GH-\d+` or
`https?://github\.com/[\w.-]+/[\w.-]+/issues/\d+`. It returns the matched spans.

Known limits, pinned by tests so they are not mistaken for guarantees:
- One changed file can be evidence for several implementation items.
- A test name only has to appear on an added line; it does not have to be a
  test.
- Only `T` ids are test items, so `R` items pass on a changed file alone.

### Why these files only

The issue limits the slice to parent tasks 1 and 2, and the parent refusal was
about size. Keeping I/O out (diff text in, verdict out) makes both modules
testable without git and keeps the later slices' integration points explicit.

## Alternatives

1. Add the parser inside `run_implementer.py`. This was rejected: the
   parent design wants one shared parser for #997, #1032 and #1151, the issue
   forbids edits to that file, and the file is already 6700 lines.
2. Let `scope_coverage.evaluate` run `git diff` itself. This was rejected: it
   is no longer pure, it needs real repositories in T2, and it duplicates the
   step-6c work that slice B owns.
3. Have the parser accept lenient shapes (indented or numbered checkboxes)
   instead of reporting a defect. This was rejected by parent decision D5: an
   unrecognised line must yield `unknown`, never silently dropped scope.

## Platform impact

- Migrations: none. Backward compatibility: no existing module imports the new
  ones, so runtime behaviour is unchanged after merge.
- Resource impact: none at runtime. The test suite grows by two files.
- Risk: the API shape chosen here constrains slice B. Mitigation: the API
  mirrors the parent design, and slice B may extend it in its own reviewed
  proposal.
- Risk: the fixture copies drift from gitops. This is intended; they are frozen
  regression inputs.
- Release: no consumer exists, so the release hold on 1.118.0 does not matter
  for this slice.
- Security: no new authority. Ledger free text is never stored; evidence values
  are credential-screened with `redaction.contains_credential`.
