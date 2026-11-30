# A refused or failed DevLoop approval is visible and recoverable on the same workflow id

## Context

Issue mctlhq/mctl-agents#748 reports that `dev-loop-mctlhq-mctl-alice-69` ended with
`DevLoopResult.outcome=approval_refused` (#702) after mctl-api refused the delegated approve
flip with HTTP 400, a platform fault that mctl-api#756 has since fixed. The issue was then
stranded in two ways. First, nothing outside the worker log said why the loop ended:
`mctl_get_dev_loop` reports only `Completed`, the same as a loop that shipped. Second, there
was no DevLoop way back: `mctl_trigger_issue use_temporal=true` answered `already_exists`, and
`mctl_abandon_dev_loop` answered `already_finished`.

Part of the recovery already exists in this repo. #702 added `APPROVAL_REFUSED_ENDED_PREFIX`
and `APPROVAL_FAILED_ENDED_PREFIX` to `RESTARTABLE_ENDED_PREFIXES`
(`orchestrator/temporal/workflows/dev_loop.py`), and `start.restart_if_restartable` restarts
such a run, but only from the operator CLI. The MCP/REST path is mctl-api's
`restartIfAbandoned`, which still matches only `abandoned: `. The restart also re-runs the
investigator, a full model run (about $3), to rewrite a proposal that has not changed. This
proposal closes the gaps on the mctl-agents side. It makes the terminal outcome a documented,
readable contract, and it lets a restart after an approval ending go straight back to the
approval park against the existing proposal, with a fresh grant. The mctl-api half (GET
fields, start mirror) is a dependency tracked in mctl-api.

## User stories

- AS a platform operator I WANT a completed DevLoop's typed terminal outcome and its reason
  to be readable without pod logs SO THAT I can tell a refused approval from a shipped loop.
- AS a platform operator I WANT to restart a loop that ended `approval_refused` or
  `approval_failed` on its own workflow id SO THAT the issue is not stranded once the
  platform fault is fixed.
- AS a proposal owner I WANT that restart to ask me to approve the proposal that already
  exists, under a new grant, SO THAT nothing is re-investigated and no old grant is reused.

## Acceptance criteria (EARS)

- WHEN `python -m orchestrator.temporal.cli status <workflow_id>` reads a COMPLETED run whose
  `DevLoopResult.outcome` is non-empty THE SYSTEM SHALL print that outcome on its own line,
  in addition to the existing `ended:` line.
- THE SYSTEM SHALL keep `DevLoopResult.outcome` values (`approval_refused`,
  `approval_failed`, `""`) and the `ended` prefixes in `RESTARTABLE_ENDED_PREFIXES`
  byte-for-byte stable. They SHALL be documented as a contract with mctl-api's dev-loop GET
  and start routes.
- WHEN `restart_if_restartable` reads a COMPLETED run whose `outcome` is `approval_refused`
  or `approval_failed`, whose `implement` is None and whose `investigate` succeeded THE
  SYSTEM SHALL start a new run on the same workflow id with
  `IssueRef.reapprove_after_run_id` set to the previous run id.
- WHEN `restart_if_restartable` restarts a run that ended with `abandoned: ` THE SYSTEM SHALL
  start it exactly as today: no `reapprove_after_run_id`, and a full investigate.
- WHEN a run starts with `reapprove_after_run_id` set AND the issue's proposal exists with
  `.status.yaml` `status: proposed` THE SYSTEM SHALL skip the `mctl-agents-investigate`
  CWFT and proceed to the existing approval request and park for that proposal slug.
- WHEN a run starts with `reapprove_after_run_id` set AND the proposal is missing or its
  status is anything other than `proposed` THE SYSTEM SHALL run the full investigate path
  exactly as a run without that field would.
- IF the proposal slug or status read fails after its retry policy THEN THE SYSTEM SHALL
  fail the run without requesting a grant. An unreadable proposal is never treated as
  `proposed`.
- WHILE a reapproval run is parked THE SYSTEM SHALL request a new `aar_` bound to the run's
  own new canonical `we_` and the proposal's current content digest, and SHALL never present
  or spend an `aar_` from a previous run.
- WHEN a reapproval run ends with an approval outcome again THE SYSTEM SHALL return the same
  typed `outcome`/`ended` as any other run, so it stays restartable.
- WHILE the intake poller (`run_issue_poller.py`) or the execution-request dispatcher starts
  loops THE SYSTEM SHALL NOT restart approval-ended runs. Only `restart_if_restartable`
  (operator path) does.
- WHEN the CLI restarts a run THE SYSTEM SHALL print whether the restart re-investigates or
  resumes at approval, and the previous run id.

## Out of scope

- mctl-api changes: adding `outcome` and `ended` to `GET /api/v1/agents/dev-loop/{id}` and
  `mctl_get_dev_loop`, mirroring the approval prefixes in `restartIfAbandoned`, and passing
  `reapprove_after_run_id` on its start. These are specified here as the contract they must
  match, and filed as a follow-up in mctlhq/mctl-api.
- Pushing an event when a loop ends `approval_refused` (#712).
- Changing when the loop chooses `approval_refused` vs. re-asking a stale grant (#702 logic,
  `STALE_GRANT_REFUSAL_CODES`).
- Restarting runs that reached implement, runs ended by an expired approval wait or a closed
  issue, or Failed/Terminated runs.
- Recovering `dev-loop-mctlhq-mctl-alice-69` itself: its proposal was set to `rejected` in
  gitops on 2026-10-22.

## Open questions

- Should a reapproval run seal a new ContextSnapshot for the reused proposal, or reference the
  previous run's snapshot? This proposal records the previous run id and the proposal's
  current content digest on the grant, and seals no new snapshot.
- Should the operator be able to force a full re-investigate after an approval ending (for
  example, a `--reinvestigate` CLI flag)? Proposed default: no flag. Moving the proposal off
  `proposed` already forces the full path.
- The exact mctl-api response shape for `outcome`/`ended` (top-level fields, or nested under
  `result`) is decided in mctl-api. This proposal assumes top-level `outcome` and `ended`
  strings, empty when not applicable or not readable, plus a flag saying whether the result
  was read.
