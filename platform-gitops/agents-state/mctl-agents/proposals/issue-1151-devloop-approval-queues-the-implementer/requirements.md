# DevLoop dependency gate: approved does not mean ready to implement

## Context

An approved DevLoop proposal goes from the approve flip to the implementer with
nothing reading what the proposal says about start order
(`DevLoopWorkflow.run` in `orchestrator/temporal/workflows/dev_loop.py`: flip ->
`_end_canonical_execution` -> implementer resolve -> resume re-approval gate ->
`_implement`).

Record of 2026-11-29: the `tasks.md` of mctl-telegram proposal `issue-1446-...`
carried the line `Gate: do not start until #1566 has merged, ...`. It was
approved at about 22:14Z together with #1566 and an implementer run was queued
while #1566 was unmerged. The #1446 record shows the implementer then declined
with no commits (`refused-blocked`, comment of 2026-11-29T23:08Z) and the
proposal went to `needs-triage`. A model noticing the sentence was the only
automated stop; #1151 also reports a manual draft plus `steward:escalated`.

Slice 1 (this proposal, mctl-agents only) adds a deterministic gate between
grant consumption and implementer dispatch, and the same check on the paths that
reach the implementer without that gate.

## User stories

- AS a platform owner I WANT to approve a proposal now and have it run only
  after its declared prerequisite PR merges.
- AS a platform owner I WANT anything not observed as satisfied to block.
- AS a platform owner I WANT an approval never to be reused for changed content.
- AS an operator I WANT every way out of the gate to name a supported recovery.

## Acceptance criteria (EARS)

"Gate line" means a sentence or list item in `tasks.md`, outside code fences and
inline code, containing `do not start until|before`, `don't start until|before`
or `must not start until|before` (any case, emphasis markers ignored), followed
by at least one issue or PR reference other than the proposal's own issue, in the
same sentence, or, when that sentence has none, later in the same paragraph or
list item.

Declaration

- THE SYSTEM SHALL read prerequisites only from one fenced `yaml` block under a
  `## Prerequisites` heading in the proposal's `tasks.md`, holding
  `prerequisites:`, a list of 1 to 10 distinct entries, each exactly
  `pr: mctlhq/<repo>#<number>`. The only required state is "merged".
- IF any of these hold THEN THE SYSTEM SHALL report the declaration `invalid`,
  never `none`:
  - more than one `## Prerequisites` heading, or its block is missing,
    unterminated, not valid YAML, empty, or has any other key, value type or
    owner (including `kind`, `repin`, `pinned_merge_sha`, `issue`), a repeated
    entry, or a repeated mapping key at any level;
  - another heading (ATX or setext, numbering and emphasis stripped) that starts
    with "prerequisite", or that contains it and has a fenced block or a `pr:`
    line in its section;
  - outside the canonical block, fenced or not, a line starting (after an
    optional list dash) with `prerequisites:`, or a list line
    `- pr: <owner>/<repo>#<number>`.
- WHEN none of these hold, there is no canonical section and there is no gate
  line THE SYSTEM SHALL treat the proposal as declaring none.
- IF a gate line names a reference that is not a declared `pr:` entry THEN THE
  SYSTEM SHALL report the declaration `invalid` (`undeclared-gate`).
- WHEN the investigator publishes a proposal with an `invalid` declaration THE
  SYSTEM SHALL state the reason and the blocking effect in the investigate log
  and in the proposal comment on the issue, before any decision. The prompt
  SHALL give the block format.

Gate between approve and implement

- WHEN the approve flip has succeeded, and after any resume re-approval, THE
  SYSTEM SHALL evaluate the proposal before the implementer is submitted.
- THE SYSTEM SHALL submit the implementer only when, in one evaluation: the
  proposal status is `accepted`; the digest of the proposal files equals the
  recorded `approval.content_digest` and, for a canonical loop, the digest the
  consumed grant was bound to; the declaration is `none` or valid; every entry
  is `satisfied`; the source issue is observed open; and the loop's approval has
  not been cleared by a resume.
- THE SYSTEM SHALL await no activity between the last approval check and the
  implementer submit; after a wait it SHALL resolve the implementer release
  before that last evaluation, and SHALL submit and record the execution with
  that release.
- THE SYSTEM SHALL report an entry `satisfied` only when GitHub answers 200 with
  `merged: true`, a 40-hex `merge_commit_sha` and a base branch equal to the
  repository's default branch. An observed open, closed-unmerged or
  non-default-base PR is `unmet`. Every other answer (403, 404, 5xx, timeout,
  non-JSON, missing field) is `unknown`. Both block.
- IF the proposal files or status cannot be read, including a failure of the
  first evaluation, THEN THE SYSTEM SHALL block and keep waiting; it SHALL NOT
  fail the loop and SHALL NOT read the failure as "no prerequisites".
- WHILE blocked on `unmet`, `unknown`, or unreadable files, status or source
  issue THE SYSTEM SHALL stay in
  `waiting_for_dependency`, re-evaluate after 5 minutes, doubling to a 1 hour
  cap and honour `abandon`.
- THE SYSTEM SHALL expose, through a `dependency_state` query updated on every
  evaluation and before every exit, a state (`not_evaluated`,
  `waiting_for_dependency`, `ready`, `ended`), the ending outcome or reason, refs,
  statuses, since and last-checked.
- WHEN a resume clears the approval during the wait or during any gate activity
  THE SYSTEM SHALL require the existing re-approval before any submit.
- IF that re-approval ends the loop for any reason other than an operator abandon
  THEN THE SYSTEM SHALL end with outcome `dependency_reapproval_ended`, keeping
  the original reason in `ended`.
- IF the source issue is observed closed THEN THE SYSTEM SHALL end the loop with
  the existing `source issue closed (<reason>)` result and submit nothing. This
  ending is not restartable by `start`, as today.
- IF the status or digest condition fails in two consecutive evaluations THEN THE
  SYSTEM SHALL end the loop with outcome `dependency_proposal_changed`.
- IF the approved content has an `invalid` declaration THEN THE SYSTEM SHALL end
  the loop at once with outcome `dependency_declaration_invalid`, because only a
  content change can fix it.
- IF the wait reaches 14 days THEN THE SYSTEM SHALL end the loop with outcome
  `dependency_wait_expired`.
- Each of the four `dependency_*` endings SHALL be a completed run with
  `implement` null and `ended` starting `abandoned: dependency gate: `, so the
  existing CLI and mctl-api restart rules accept it.
- WHEN the loop first waits on `unmet`, `unknown` or unreadable (not on a single
  `changed` observation), and on each `dependency_*` ending, THE SYSTEM SHALL
  post a best-effort issue comment naming the refs or reason and the recovery.

Paths outside the loop gate

- WHEN `run_implementer._implement_one` is asked to implement an accepted
  proposal that is not ready THE SYSTEM SHALL refuse before any claim or model
  call, write nothing to `.status.yaml`, and, if nothing else in the batch
  succeeded, exit non-zero so no run records it as success.
- WHEN the implement sweep finds a stranded proposal whose `tasks.md` declares
  prerequisites (valid, even if satisfied), is `invalid`, or cannot be read THE
  SYSTEM SHALL NOT submit it, SHALL log the reason, and SHALL continue with the
  other candidates. The sweep result SHALL count those held.

Compatibility

- THE SYSTEM SHALL leave unchanged the command stream of any history recorded
  past the insertion point without the new patch marker.
- A proposal declaring none SHALL proceed on the first successful evaluation.

## Acceptance matrix (issue #1151)

| Item | Where |
| --- | --- |
| Expected 1, machine-readable list written by the investigator | slice 1, `pr` entries merged only (T1, T11); issue refs deferred to S3 |
| Expected 1, re-pin flag | deferred to S2; `repin` is `invalid` in slice 1 (T1) |
| Expected 1, free-text gate without counterpart is an error | slice 1 for gate lines in `tasks.md` (T2, T11); other wording not detected |
| Expected 2, a gate whose prerequisite has no PR yet | not parked: ends `dependency_declaration_invalid` unless amended before deciding (T6); S3 |
| Expected 2, gate after grant consumption, parked, not a failure | slice 1 (T4) |
| Expected 3, fail-closed read | slice 1 (T3, T5) |
| Expected 4, re-check on merge | slice 1 by polling (T4); event trigger deferred to S4 |
| Expected 4, changed content needs fresh approval | slice 1: old grant refused, operator recovery (T6, T7); automated path deferred to S2 |
| Expected 5, decide page shows state | deferred to S5; slice 1 gives query, issue comments (T4, T11) |
| Test: unmerged prerequisite, grant consumed, nothing queued | slice 1 (T4) |
| Test: read failure blocks, red without the check | slice 1 (T3, T5) |
| Test: merge, content unchanged, proceeds once | slice 1 (T4) |
| Test: re-pin changes content, fresh approval, old grant refused | refusal slice 1 (T6, T9); restart eligibility slice 1 (T6); re-pin declaration deferred to S2 |
| Test: free-text gate flagged at proposal time | slice 1 (T11) |
| Brief: bounded waiting; replay safety | slice 1 (T6, T8) |
| Brief: re-check triggers | polling slice 1; signal deferred to S4 |
| Brief: text-only HOLD gates (no reference) | not covered; open owner decision 4 |

## Out of scope

- Auto-approval, automatic re-approval or re-pin, a second DevLoop or approval
  framework, any change to grant binding, `PROPOSAL_DIGEST_FILES` or
  `.status.yaml` schema.
- Ordering inside one proposal (#997) and the cross-repo closeout chain (#994).
- Gating the review-feedback path, which works on an existing PR.
