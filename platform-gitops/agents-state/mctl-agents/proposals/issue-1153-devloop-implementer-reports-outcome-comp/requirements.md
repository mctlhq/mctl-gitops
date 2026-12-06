# Scope completion gate: the implementer's `complete` must cover the approved tasks.md

## Context

The Tier 2 implementer (`orchestrator/run_implementer.py`) seals an
`ImplementationCompletion` (`orchestrator/implementation_completion.py`, ADR
021) for every attempt. In v1alpha1, `complete` / `gates_passed` means only that
the pushed head passed four orchestrator gates. ADR 021 says so and names
"Follow-up F1 -- task-coverage verification" as the missing check.

On 2026-11-30, proposal
`mctl-telegram/issue-1572-perf-test-make-internal-pa-tests-faster` (tasks 1-6,
tests T1-T6) was recorded as `complete`, `required_passed: 4/4`, for PR #1576,
a one-file diff covering task 2 only. The PR body said `Closes`; an operator
changed it to `Refs`, GitHub kept the closing link, and the merge closed the
issue.

This proposal approves slice 1 of the F1 check, in mctl-agents only:
- the agent reports a per-item task ledger;
- the orchestrator checks it mechanically against the approved `tasks.md` and
  the diff, and fails closed;
- the completion outcome, the PR's issue keyword and a recorded continuation
  follow the checked coverage.

Later slices are listed in design.md and are not approved by this proposal.

## User stories

- AS a proposal owner I WANT `complete` to require that every approved task and
  test is covered by evidence, SO THAT partial work is not recorded as finished.
- AS a proposal owner I WANT any PR without full coverage to use `Refs`, SO THAT
  merging useful partial work does not close my issue.
- AS a reviewer I WANT the PR body to list every tasks.md item id with its status
  and reason, SO THAT I see what is not verified.
- AS an operator I WANT the unverified items recorded in `.status.yaml` and on
  the source issue, SO THAT the remaining scope is visible.

## Acceptance criteria (EARS)

The gate is on unless `IMPLEMENTER_SCOPE_GATE` is `off` (case-insensitive,
trimmed). Unset or any other value means `enforce`. All criteria below apply
while it is on.

### Item set and binding

- THE SYSTEM SHALL derive the item set from `tasks.md` only, never from the
  ledger.
- THE SYSTEM SHALL parse the `tasks.md` bytes read before the model run, and only
  if the proposal digest of the files read at that moment equals the approved
  digest. IF the proposal digest differs after the run THEN coverage SHALL be
  `unknown`.
- Every checkbox line outside a fenced code block SHALL be either a recognised
  item or make coverage `unknown`. A duplicate id, an unterminated fence, zero
  items, more than 256 items, or an absent or unreadable `tasks.md` SHALL make
  coverage `unknown`.

### Ledger and verification

- WHEN the initial implement prompt is rendered THE SYSTEM SHALL instruct the
  agent to write the uncommitted file `.implementer-task-ledger.json` with one
  entry per item id (`done`, `not_done`, `not_applicable`) and evidence
  (`files`, `tests`, `report`) or a `reason`, and never to put a closing keyword
  in a commit message.
- WHEN an attempt has commits and passed the chart guard THE SYSTEM SHALL
  evaluate coverage before pushing and before building the PR body.
- IF an item has no ledger entry, or the ledger is absent, tracked by git, in the
  diff, oversized or malformed, THEN the item or every item SHALL be `not_done`.
- IF a `done` entry names a file that the diff does not add or modify, or a test
  name that is not a whole identifier on an added line, THEN the item SHALL be
  `not_done`.
- IF a `done` entry has no files, tests or report, or a `not_applicable` entry has
  no reason, THEN the item SHALL be `not_done`.
- IF an item is claimed `done` with only a report, or `not_applicable`, or is a
  test item (`T...`) claimed `done` without a test name, AND its checkbox line in
  the approved `tasks.md` does not carry `[conditional]`, THEN the item SHALL be
  `unverified`.
- IF the orchestrator cannot observe something it needs (git, files, parser)
  THEN coverage SHALL be `unknown`. The evaluation SHALL never fail the attempt.
- Coverage SHALL be, in this order of precedence: `unknown`; `partial` (any item
  `not_done`, or the refusal marker lists remaining work); `unverified` (any item
  `unverified`); otherwise `complete`.

### Outcome, linkage and record

- WHEN coverage is not `complete` and the gates passed THE SYSTEM SHALL seal
  `incomplete` / `known_work_remains` (the contract spelling of the issue's
  `partially_completed`) with a non-empty `remaining_work`, even when no item
  could be observed. Recording the push SHALL NOT discard that list.
- THE SYSTEM SHALL add the non-required verification record `task_coverage`; the
  four required gate counts are unchanged.
- THE SYSTEM SHALL emit `Closes` only from an attempt that holds a `complete`
  coverage, and then keeps today's spike-classifier decision. Every other PR
  creation, including recovery of an already pushed branch by the implementer or
  the shepherd, SHALL use `Refs`.
- WHEN the PR body is built THE SYSTEM SHALL list each item id with status and
  reason code, or state `not evaluated`. It SHALL NOT include text written by the
  agent or copied from `tasks.md`.
- IF a commit message that this attempt is about to push carries a closing
  reference (`close/fix/resolve` forms followed by `#N`, `owner/repo#N`, `GH-N`
  or an issue URL) THEN THE SYSTEM SHALL replace those commit messages before
  pushing, or refuse the push if it cannot do so safely. This applies to the
  initial and the review-remediation path. A refused review-remediation push SHALL
  end in a bounded shepherd failure class, never a transient retry.
- IF one test name is claimed by more than one test item THEN every such item
  SHALL be `unverified`.
- WHEN an attempt marks a proposal `implemented` THE SYSTEM SHALL write a
  `scope:` block (coverage, digests, head SHA, per-item status with accepted
  evidence) and, when coverage is not `complete`, a `continuation` with `state:
  recorded` listing every item that is not verified. It is data, not an approval
  and not a pending decision. A new attempt SHALL clear any earlier `scope:`.
- WHEN an existing open PR is adopted and there is no `scope:` block THE SYSTEM
  SHALL write `coverage: unknown`, `reason: not_evaluated`.
- WHEN coverage is not `complete` and the proposal came from an issue THE SYSTEM
  SHALL list the unverified ids in the PR announcement comment.
- WHEN a fallback step is `incomplete` with a pushed head and the primary pushed
  nothing THE SYSTEM SHALL make the fallback record authoritative.
- WHILE the gate is `off` THE SYSTEM SHALL keep today's PR body, commits, status
  and verification records.

The review-remediation path does not evaluate coverage. Its `--completion-out`
record has no `task_coverage` check, it leaves `scope:` unchanged, and its
`complete` says nothing about scope.

## Acceptance matrix

| Source item | Where |
| --- | --- |
| Issue 1: per-item ledger with evidence | slice 1 (T2, T3). Per-item record is in `.status.yaml` `scope:`; v1alpha1 completion has no per-item field, so it carries remaining items and the ledger digest. Missing item counts as `not_done` |
| Issue 2: derived outcome, gates and scope separate | slice 1 (T3, T4, T5) |
| Issue 3: mechanical fail-closed verifier | slice 1 (T2, T5, T6) |
| Issue 4: `Refs` when partial; body lists remaining | slice 1 (T3, T7, T8) |
| Issue 5: continuation plan | slice 1 records it as data (T3). Fresh approval (new revision or resume intent) deferred to S4; decide page deferred to S3 |
| Replay #1572, one-file diff: partial, `Refs`, continuation lists 1, 3, 4, 5, 6, T1-T6 (the issue names 1, 3, 4, 5) | slice 1 (T3) |
| Same replay with a full diff yields `complete` | slice 1 (T4); see the honest-ledger variant there |
| Missing or malformed ledger never `complete` | slice 1 (T6) |
| Brief: bound to the approved digest | slice 1 (T6) |
| Brief: research-only / report deliverables (#1476) | slice 1: report-only is `unverified` (T5). #1476's real runs are not covered (no commits) |
| Brief: owner-accepted amendments (#1584) | not covered by this gate (design.md, incident matrix) |
| Brief: closing link surviving a body edit | slice 1: no closing keyword at creation (T3, T7). A human edit that adds one is not covered |
| Brief: release PR closing lines | slice 1 for implementer-written commit messages (T8). Human-written commits and release PR edits are not covered |
| Brief: could-not-observe distinct, tested red and green | slice 1 (T4, T6) |
| Brief: pinned SHA, ADRs, siblings, in-flight work, unverified repos | design.md, "Basis and dependencies", "Unverified" |

## Out of scope

- Semantic judgement of whether evidence really satisfies a task.
- Re-evaluating coverage after review-fix commits (S2).
- Rendering evidence or agent text in the PR body (S2).
- The decide page (S3), continuation approval and resume (S4), a new completion
  api version (S5).
- Checking against the original issue text (#156), the dependency gate (#1151),
  registry consistency (#1150), shepherd consumption of completion (#679).

## Open owner decisions

See design.md, "Open owner decisions"; each has the default this proposal takes.
