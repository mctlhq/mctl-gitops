# Scope completion gate: the implementer's `complete` must cover the approved tasks.md

## Context

The Tier 2 implementer (`orchestrator/run_implementer.py`) seals an
`ImplementationCompletion` (`orchestrator/implementation_completion.py`, ADR 021)
for every attempt. In v1alpha1, `complete` / `gates_passed` means only that the
pushed head passed four orchestrator gates (`commits_present`,
`chart_major_guard`, `push_succeeded`, `claim_valid_at_push`). ADR 021 says so
directly and names "Follow-up F1 -- task-coverage verification" as the missing
check. The `incomplete` / `known_work_remains` arm exists in the contract, but
the docstring of `_parse_marker_remaining` documents it as unreachable: the
agent has no channel for reporting remaining work next to a commit.

On 2026-11-30, proposal `mctl-telegram/issue-1572-perf-test-make-internal-pa-tests-faster`
(six tasks, tests T1-T6) was recorded as `outcome: complete`,
`stop_reason: gates_passed`, `required_passed: 4/4` for a one-line diff that
covered task 2 only. Because the PR body is built before any scope information
exists (`_pr_title_and_body` -> `_issue_reference_line`), it said
`Closes mctlhq/mctl-telegram#1572`. GitHub kept that closing link after a human
edited the body, and the merge closed the issue. This proposal adds the F1
check:
- the agent reports a per-item task ledger;
- the orchestrator verifies it mechanically against the diff and fails closed;
- the completion outcome, the PR's issue keyword, and a recorded continuation
  plan all follow the verified coverage.

## User stories

- AS a proposal owner I WANT `complete` to mean that every task and test I
  approved in tasks.md is done or justifiably not applicable, SO THAT a merged
  PR is never mistaken for a finished proposal.
- AS a proposal owner I WANT a partially implemented PR to use `Refs`, never
  `Closes`, SO THAT merging useful partial work cannot close my issue.
- AS a reviewer I WANT the PR body to list every tasks.md item with its status
  and evidence, SO THAT I can see what was and was not done without
  reconstructing it from the diff.
- AS an operator I WANT the not-done items recorded as a continuation plan in
  `.status.yaml` and on the source issue, SO THAT the remaining scope is
  visible and can be re-approved instead of silently lost.

## Acceptance criteria (EARS)

- WHEN the implementer prompt is rendered for the initial implement path THE
  SYSTEM SHALL instruct the agent to write an uncommitted task ledger file
  `.implementer-task-ledger.json` in the repository root. The ledger has one
  entry per tasks.md item and test id, with status `done`, `not_done` or
  `not_applicable` and evidence (`files`, `tests`, `report`) or a `reason`.
- WHEN an implement attempt has commits and passed the chart guard THE SYSTEM
  SHALL evaluate scope coverage before pushing and before building the PR
  body.
- THE SYSTEM SHALL derive the tasks.md item set (task ids `1..N` and test ids
  `T1..TN`) from the approved proposal's `tasks.md` itself, never from the
  ledger.
- IF a tasks.md item has no ledger entry THEN THE SYSTEM SHALL treat it as
  `not_done`.
- IF the ledger file is absent, over its size cap, not valid JSON, has an
  unsupported `ledger_version` or unknown keys, or was committed in the diff
  THEN THE SYSTEM SHALL treat every item as `not_done`, and coverage SHALL NOT
  be `complete`.
- IF tasks.md cannot be read or yields zero parseable items THEN THE SYSTEM
  SHALL record coverage `unknown`, and the outcome SHALL NOT be `complete`.
- IF a `done` entry names a file that is not in
  `git diff --name-only <base>...HEAD`, or a test name that does not appear in
  an added line of that diff, THEN THE SYSTEM SHALL demote the item to
  `not_done` with reason `evidence_not_in_diff`.
- IF a `done` entry has no evidence at all, or a `not_applicable` entry has no
  non-empty reason, THEN THE SYSTEM SHALL demote it to `not_done`.
- WHEN every tasks.md item is verified `done` or justified `not_applicable`
  THE SYSTEM SHALL record coverage `complete`. Only then may the sealed
  completion's outcome be `complete`.
- WHEN coverage is not `complete` and the gates passed THE SYSTEM SHALL seal
  the completion with outcome `incomplete` and stop reason
  `known_work_remains`, whatever `required_passed` says. `remaining_work`
  SHALL list the not-done items (bounded to 32 entries). This is the contract
  spelling of the issue's `partially_completed`.
- THE SYSTEM SHALL record scope coverage in the completion as a separate
  non-required verification record `task_coverage` (`pass` / `fail` /
  `unknown`), plus an `evidence_refs` entry `{evidence_id: <ledger digest>,
  kind: task_ledger}`. The gate counts (`required_passed` / `required_total`)
  stay unchanged.
- WHEN coverage is not `complete` THE SYSTEM SHALL open the PR with
  `Refs <repo>#<N>` and never `Closes`, regardless of the spike
  classification.
- WHEN coverage is `complete` THE SYSTEM SHALL keep today's keyword decision
  (`spike_issue.classify_issue`: `Closes` only for a positively non-spike
  issue).
- WHEN the PR is opened THE SYSTEM SHALL include a "Scope coverage" section:
  each item's id, its final status, and either its evidence or its reason.
  When coverage is not complete, a "Remaining work" list follows, and the
  agent's `report` texts appear bounded, redacted and with mentions
  neutralised.
- WHEN the proposal is marked `implemented` THE SYSTEM SHALL write a `scope:`
  block into `.status.yaml`: coverage, ledger digest, counts, the bounded
  remaining list, and, when coverage is not complete, a `continuation` plan
  with `state: awaiting-approval` that lists the not-done item ids.
- WHEN coverage is not `complete` and the proposal came from a GitHub issue
  THE SYSTEM SHALL list the remaining items in the source-issue PR
  announcement, and SHALL state there that the issue stays open.
- WHILE the scope gate switch `IMPLEMENTER_SCOPE_GATE` is `off` THE SYSTEM
  SHALL behave exactly as today (no ledger evaluation, no keyword override).
  The default SHALL be `enforce`.
- IF anything in the coverage evaluation raises THEN THE SYSTEM SHALL record
  coverage `unknown` and continue the push with `Refs`. The evaluation SHALL
  never fail the attempt and never yield `complete`.
- WHEN the #1572 proposal is replayed with a diff that touches only task 2 and
  a ledger marking only task 2 done THE SYSTEM SHALL produce outcome
  `incomplete`, a `Refs` link, and a continuation that includes tasks 1, 3, 4
  and 5. WHEN the same replay has a ledger and diff that cover every item THE
  SYSTEM SHALL produce `complete` and the spike-classifier keyword.

## Out of scope

- Semantic or model-based judgement of whether a `done` item really meets its
  DoD. The verifier is mechanical: evidence must exist in the diff. Report-only
  evidence is accepted, but it is shown as unverified in the PR body.
- Showing the continuation on the DevLoop decide page, and minting an approval
  grant for it. The decide page lives in mctl-api/mctl-portal. This proposal
  records the continuation as data in `.status.yaml` and on the issue, which a
  follow-up there can read.
- Generating a new proposal revision directory (`<slug>-r2`) automatically.
- Changing the review-remediation path: review-fix attempts keep the
  implement-phase coverage verdict and do not re-evaluate the ledger.
- Checking the result against the original issue text (#156), the dependency
  gate (#1151), and registry consistency (#1150).
- Bumping the completion `api_version`. This proposal uses only v1alpha1
  vocabulary that already exists, so existing readers keep working.
- The shepherd's consumption of completion (#679).

## Open questions

- The issue calls the derived outcome `partially_completed`. ADR 021 already
  defines `incomplete` / `known_work_remains` with the same meaning. This
  proposal reuses that spelling, so `CompletionSummary` readers (which reject
  unknown outcomes) do not break. Should a later api version (v1alpha2) rename
  it and make `task_coverage` a required check?
- How should the continuation become a "new proposal revision or resume
  intent" with a fresh owner approval on the decide page? DevLoop resume
  refuses with `work_merged` after merge (`orchestrator/temporal/workflows/dev_loop.py`),
  and a closed DevLoop for the same issue is not restarted. The mechanism is
  left to a follow-up in mctl-api and DevLoop.
- Does anything outside this repo (mctl-api, mctl-portal) parse
  `.status.yaml` with a closed key set? The new `scope:` key assumes additive
  keys are tolerated, as they were when `completion:` was added.
- Proposals from older templates, or from the incident responder, whose
  tasks.md does not use the `- [ ] N.` / `- [ ] TN.` shape will record
  coverage `unknown` and get `Refs`. This fails closed on purpose. Is that
  acceptable for incident-responder proposals, or do they need a parser
  exception?
