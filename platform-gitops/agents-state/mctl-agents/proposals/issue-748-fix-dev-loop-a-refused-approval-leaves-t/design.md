# Design: issue-748-fix-dev-loop-a-refused-approval-leaves-t

## Current state

Terminal approval outcomes (#702), `orchestrator/temporal/workflows/dev_loop.py`:

- `DevLoopResult` has `ended: str` and `outcome: str`. `outcome` is `"approval_refused"`,
  `"approval_failed"` or `""`.
- `_approval_ended(kind, detail, ...)` logs `APPROVAL_OUTCOME outcome=... we=... detail=...`,
  sets `_canonical_end_phase = "Failed"`, and returns `DevLoopResult(implement=None,
  ended=prefix + detail, outcome=kind)`. The prefix is `APPROVAL_REFUSED_ENDED_PREFIX =
  "approval refused: "` or `APPROVAL_FAILED_ENDED_PREFIX = "approval failed: "`. In the
  delegated-flip loop of `_run_loop` (the `if self._canonical:` branch after the approval
  park), a `_delegated_approve` refusal that is not "approve flip unavailable" maps to
  `approval_refused`. The alice-69 case (`approve flip refused: mctl-agents-approve: HTTP
  400`) took that path.
- `RESTARTABLE_ENDED_PREFIXES = (ABANDONED_ENDED_PREFIX, APPROVAL_REFUSED_ENDED_PREFIX,
  APPROVAL_FAILED_ENDED_PREFIX)`. The comment says mctl-api must mirror these byte for byte.

Restart, `orchestrator/temporal/start.py`:

- `start_dev_loop_workflow` uses `ALLOW_DUPLICATE_FAILED_ONLY` + `USE_EXISTING`. A COMPLETED
  run raises `WorkflowAlreadyStartedError`.
- `restart_if_restartable(issue_url, client)` describes the run, requires COMPLETED, reads
  the result pinned to `desc.run_id`, requires `implement is None` and `ended` starting with
  one of `RESTARTABLE_ENDED_PREFIXES`, then starts `IssueRef(issue_url=issue_url)` under
  `RESTART_ID_REUSE_POLICY = ALLOW_DUPLICATE`. The new run always re-investigates.
- Its only caller is `orchestrator/temporal/cli.py` `start()`, which prints `restarted ...
  after an abandoned run`. Tests: `tests/test_temporal_cli.py`
  (`test_restart_if_restartable_restarts_a_terminal_approval_outcome` etc.).
- `docs/runbooks/dev-loop-restart-after-abandon.md` describes the abandon case only.
  mctl-api's `restartIfAbandoned` (`temporalclient.AbandonedEndedPrefix`) matches
  `abandoned: ` only. `docs/spikes/670/runs/702-decision-context.md` records that "until
  it ships, mctl-api still answers already_exists for these runs, and only cli.py can restart
  them". That matches what the issue saw through `mctl_trigger_issue`.

Visibility:

- `cli.py status` prints `ended:` for a COMPLETED run, but not `outcome`.
- mctl-api's GET (`mctl_get_dev_loop`) returns `status` and `shepherd_in_loop` only. It reads
  no result fields, so `approval_refused` is invisible there.

Pipeline entry, `DevLoopWorkflow._run_loop`:

- `issue.resume` sends a run to `_resume_merge_watch`. Otherwise the run opens or binds the
  canonical `we_` (`CANONICAL_APPROVAL_PATCH`, `_ensure_canonical_execution`), pins the
  investigator release, runs `_run_cwft("mctl-agents-investigate", ...)`, and sets
  `_canonical_end_phase` from its phase. A failure returns `ended="investigate ended
  <phase>"`.
- After a successful investigate, the run resolves the slug with the `find_proposal_slug`
  activity (`orchestrator/temporal/activities/proposals.py`). The proposal status comes from
  `read_proposal_status`. Then `_request_canonical_approval` requests the grant (`aar_`
  bound to slug and content digest, `_approval_slug = slug`), and the run parks and later
  calls `_delegated_approve`.
- `IssueRef` (frozen dataclass) has defaulted optional fields: `work_item_id`, `resume`,
  `execution_request_id`, `requested_by`. Defaulted fields keep old histories decodable.
- The investigator only rewrites a proposal whose status is in `_OVERWRITABLE_STATUSES`
  (`{"proposed"}`), and keys the directory on the issue number (`resolve_slug`).

Deployed state checked:

- `mctl_get_dev_loop(workflow_id=dev-loop-mctlhq-mctl-alice-69)`: refused with "outside the
  investigate scope of this agent run". Could not observe the live GET response shape.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-alice/proposals/issue-69-bound-request-sizes-rate-limits-and-upst/.status.yaml`:
  `status: rejected`, updated 2026-10-22 by mashkovd. The reporting instance was resolved out
  of band and will not be recovered by this change.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker/values.yaml`: `image.tag:
  "1.117.5"`. The clone's CHANGELOG head is 1.118.0, so the worker runs a release that
  includes #702's typed outcomes.
- mctl-api's source and deployed version were not read: it is not in this clone, and
  `services/admins/mctl-api/values.yaml` produced no `tag:` match. Whether mctl-api's
  restart already mirrors the approval prefixes is unknown (see Open questions).

## Proposed solution

### 1. Visibility: make the outcome a documented, readable contract

- `cli.py status`: when `result.outcome` is non-empty, print `  outcome:     <outcome>` before
  `ended:`. Also stop printing the misleading "never approved" fallback for an approval
  outcome: print `  implement:   not reached (approval <refused|failed>)` instead.
- Add a module docstring block on `DevLoopResult.outcome` / `ended` stating the contract
  consumed by mctl-api's `GET /api/v1/agents/dev-loop/{id}`. For a COMPLETED run, read the
  result pinned to the described run id, as `restart_if_restartable` does, and return
  `outcome` and `ended` strings. A run that is not COMPLETED, or a result that cannot be read,
  returns them empty with `result_known=false`. It never returns them as "no outcome".
- Add a new constants test that pins the literal values of `APPROVAL_REFUSED_ENDED_PREFIX`,
  `APPROVAL_FAILED_ENDED_PREFIX`, `ABANDONED_ENDED_PREFIX` and the two outcome strings. A
  rename then fails CI here before it can drift from mctl-api.

No Temporal memo or search attribute is added (see Alternatives). mctl-api already reads the
result for restart, so the GET reuses the same read.

### 2. Recovery: resume at the approval park

- `IssueRef` gains `reapprove_after_run_id: str | None = None`. It is defaulted, so every old
  history and every existing starter is unchanged.
- `restart_if_restartable` keeps its eligibility check. When `result.outcome in
  {"approval_refused", "approval_failed"}` and `result.investigate.succeeded`, it starts
  `IssueRef(issue_url=..., reapprove_after_run_id=desc.run_id)`. Otherwise it starts as
  today. It returns the handle plus a mode (`"reinvestigate"` | `"reapprove"`). Keep the old
  function's return type by adding `restart_if_restartable_with_mode` and keeping the alias.
  The CLI prints `restarted <id> (<mode>) after run <previous_run_id>`.
- `_run_loop`: after the canonical `we_` is opened or bound (unchanged), and before the
  investigator release is pinned, the reapproval branch runs only when
  `issue.reapprove_after_run_id` is set and `workflow.patched(REAPPROVE_RESUME_PATCH)` is true:
  1. Call `find_proposal_slug(target_repo, issue_number)`, then
     `read_proposal_status(target_repo, slug)`, with their existing timeouts and retry
     policies. Exhausted retries fail the run (normal exception path: `run` ends the `we_`
     Failed).
  2. If `slug` is not None and the status is `"proposed"`, synthesize
     `investigate_result = WorkflowResult(workflow_name="", phase="Succeeded")`. The empty
     `workflow_name`, together with `IssueRef.reapprove_after_run_id` in the run input, marks
     the reuse in history; no `_record("issue-investigator", ...)` is written for it. Set
     `_canonical_end_phase = "Succeeded"`, as the investigate branch does. Log `REAPPROVE
     reused proposal <slug> after run <id>`. Then fall through to the existing
     post-investigate path, which resolves the slug again and calls
     `_request_canonical_approval`. That path issues a fresh `aar_` against the current
     proposal digest on this run's own new `we_`.
  3. Otherwise, fall through to the unchanged investigate path.
- Leave the context-only check (`CONTEXT_ONLY_RESUME_PATCH`) as is: it applies only to
  `dispatched` loops, and a restart is never dispatched.
- Grant safety needs no new code. The previous run's `aar_` lives in that run's state
  (`_approval_ref`), which a new run never sees. The new run's grant is bound to its own `we_`
  and the proposal digest read at request time (`_request_canonical_approval`,
  `_grant_freshness`).

### 3. Docs

- Rename and extend `docs/runbooks/dev-loop-restart-after-abandon.md`, or add a section
  "Restarting after an approval ending". Cover the eligibility, the reapprove mode, the
  dependency on mctl-api, and the CLI as the working path until mctl-api ships.

### 4. Cross-repo follow-up (not implemented here)

File a mctlhq/mctl-api issue with these changes:
- Add `outcome`, `ended` and `result_known` to the dev-loop GET and MCP tool.
- Add the approval prefixes to `restartIfAbandoned`.
- On an approval-outcome restart, start with `reapprove_after_run_id`. Answer
  `outcome: restarted_after_approval_ending`, or reuse `restarted_after_abandon` with a
  `mode` field.

The workflow input field name is the contract.

## Alternatives

- **Upsert a memo or search attribute with the outcome at workflow end.** mctl-api's describe
  could then show it without a result read. Dropped: it adds a new command at every terminal
  path, which means a patch across the many return points of `_run_loop`. Histories before
  that patch would still need the result read, and mctl-api already performs the result read
  for restart.
- **Always re-investigate on restart (status quo of `restart_if_restartable`).** This needs no
  workflow change, but it spends a full investigator run to rewrite an unchanged proposal. It
  can also change the proposal text the owner had already approved. Kept only as the fallback
  when the proposal is not `proposed`.
- **Let the loop itself wait for a retry instead of ending** (for example, park on
  `approval_refused` until a `retry` signal). Dropped: #702 deliberately ends the `we_` Failed
  so it does not block the work item. A long park would bring back the stranded, non-terminal
  state that #702 removed, and it does not help runs that have already ended.
- **Allow the execution-request dispatcher (`resume` request) to cover this.** It already uses
  `ALLOW_DUPLICATE`, but a dispatched resume runs investigate (context-only on a non-`proposed`
  proposal). It needs a WorkItem request flow the operator does not have in hand here.
  Possible later, out of scope.

## Platform impact

- **Replay/compatibility:** the new `IssueRef` field is defaulted, and the branch is guarded
  by both the field and `workflow.patched(REAPPROVE_RESUME_PATCH)`, so no recorded history
  changes shape. `DevLoopResult` is unchanged.
- **Cost:** a reapproval restart saves one investigator run (~$3) and adds two lightweight
  GitHub read activities.
- **Security/governance:** no grant is reused. Approval still happens only on the decide page.
  The intake poller and wave routes still never restart (unchanged callers).
- **Risk:** the proposal was edited on `main` between the endings, but is still `proposed`.
  The new grant binds the current digest, so the owner approves what is actually there.
  Mitigation: the runbook tells the operator to re-read the proposal before approving.
- **Risk:** until mctl-api ships its half, MCP users still see `already_exists`. The runbook
  names the CLI as the path in the meantime.
- **Deploy order:** ship the mctl-agents worker first, because the field and patch must exist
  before mctl-api sends the field. This proposal did not verify how an older worker decodes
  an `IssueRef` with an unknown key: it might ignore the key and re-investigate (safe), or it
  might fail the workflow task. Task 6 checks this, and mctl-api must not send the field until
  the worker release is deployed.

## Open questions

- Is mctl-api's `restartIfAbandoned` already mirroring the approval prefixes? Neither its
  source nor its deployed version could be read from this run. The issue's observation
  (`already_exists`) and the #702 spike record say no.
- How does an older worker decode an `IssueRef` payload with an unknown key? Not verified.
  Task 6 settles it before mctl-api sends the field.
- Should a reapproval run seal a new ContextSnapshot for the reused proposal? This design
  seals none.
