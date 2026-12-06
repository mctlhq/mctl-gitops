# Tasks: issue-748-fix-dev-loop-a-refused-approval-leaves-t

- [ ] 1. Pin the outcome contract: add `tests/test_dev_loop_outcome_contract.py` asserting the
  literal values of `ABANDONED_ENDED_PREFIX`, `APPROVAL_REFUSED_ENDED_PREFIX`,
  `APPROVAL_FAILED_ENDED_PREFIX`, `RESTARTABLE_ENDED_PREFIXES` and the two `outcome` strings.
  Add a comment block on `DevLoopResult.outcome`/`ended` in
  `orchestrator/temporal/workflows/dev_loop.py` naming mctl-api's GET and start as consumers.
  Expose the outcome strings as constants (`APPROVAL_REFUSED_OUTCOME`,
  `APPROVAL_FAILED_OUTCOME`) and use them in `_approval_ended` and its callers.
  — DoD: the test passes; renaming any value fails it; no behaviour change.
- [ ] 2. `cli.py status`: print `outcome:` when `result.outcome` is non-empty, and replace the
  "never approved" implement line with `not reached (approval refused|failed)` for those
  outcomes. — DoD: status output for an `approval_refused` result shows both lines; other
  outputs unchanged.
- [ ] 3. Add `reapprove_after_run_id: str | None = None` to `IssueRef` and the
  `REAPPROVE_RESUME_PATCH = "reapprove-resume"` constant. — DoD: existing replay tests in
  `tests/test_dev_loop_workflow.py` pass unchanged.
- [ ] 4. (depends on 3) Reapproval branch in `DevLoopWorkflow._run_loop`. It runs after the
  canonical `we_` is opened or bound and before the investigator release is pinned, gated
  by the field and `workflow.patched(REAPPROVE_RESUME_PATCH)`. It calls `find_proposal_slug`
  and `read_proposal_status`. When the status is `proposed`, it synthesizes a Succeeded
  `investigate_result`, sets `_canonical_end_phase = "Succeeded"`, logs `REAPPROVE`, and
  continues into the existing slug resolution, `_request_canonical_approval` and park.
  Otherwise it runs the full investigate. — DoD: no `mctl-agents-investigate` CWFT is
  submitted on the reuse path; a new `aar_` is requested on the new `we_`; a failed read
  fails the run without a grant request.
- [ ] 5. (depends on 3) `orchestrator/temporal/start.py`: add
  `restart_if_restartable_with_mode` returning `(handle, mode) | None`. It sets
  `reapprove_after_run_id=desc.run_id` when `outcome` is an approval outcome and
  `investigate.succeeded`, and keeps eligibility unchanged. `restart_if_restartable` and
  `restart_if_abandoned` stay as wrappers returning the handle. `cli.py start` prints
  `restarted <id> (<mode>) after run <previous_run_id>`. — DoD: abandoned runs restart
  exactly as before; approval-ended runs restart in reapprove mode.
- [ ] 6. (depends on 3) Verify how the deployed worker's Temporal SDK decodes an `IssueRef`
  payload carrying the unknown key `reapprove_after_run_id`, and record the result in the
  runbook's deploy-order note. — DoD: documented answer and a unit test of the converter
  behaviour for the pinned `temporalio` version.
- [ ] 7. (depends on 4, 5) Docs: extend `docs/runbooks/dev-loop-restart-after-abandon.md` with
  "Restarting after an approval ending". Cover eligibility, reapprove vs. reinvestigate,
  re-reading the proposal before approving on the decide page, and the CLI as the working
  path until mctl-api mirrors the prefixes. Add a CHANGELOG-ready `fix(dev-loop)` commit
  message. — DoD: runbook reviewed; links #748, #702, mctl-api#640.
- [ ] 8. (depends on 1, 5) File the mctl-api follow-up issue. It covers `outcome`, `ended` and
  `result_known` on `GET /api/v1/agents/dev-loop/{id}` and `mctl_get_dev_loop`; the approval
  prefixes in `restartIfAbandoned`; and `reapprove_after_run_id` on the restart start, sent
  only after the worker release from tasks 3-5 is deployed. — DoD: issue exists and is linked
  from #748.

## Tests

- [ ] T1. `tests/test_dev_loop_outcome_contract.py`: literal values of the prefixes and
  outcome strings.
- [ ] T2. `tests/test_temporal_cli.py`: an `approval_refused` result with a succeeded
  investigate restarts with `reapprove_after_run_id == previous run_id`. An `abandoned: `
  result restarts with the field None. An approval outcome with a failed investigate restarts
  without the field. The existing refusal cases (implement set, other `ended`, non-COMPLETED,
  unreadable result) still return None.
- [ ] T3. `tests/test_temporal_cli.py`: `status` prints `outcome: approval_refused` and the
  new implement line.
- [ ] T4. `tests/test_dev_loop_workflow.py`: a run with `reapprove_after_run_id` and a
  `proposed` proposal submits no investigate CWFT, requests a grant for the found slug on its
  own `we_`, and reaches the approval park. After approval, it flips and implements as usual.
- [ ] T5. `tests/test_dev_loop_workflow.py`: with `reapprove_after_run_id` and a proposal that
  is missing or `rejected`, the run submits the investigate CWFT exactly as without the field.
- [ ] T6. `tests/test_dev_loop_workflow.py`: when the proposal status read raises after
  retries, the run fails, no grant is requested, and the `we_` ends Failed.
- [ ] T7. `tests/test_dev_loop_workflow.py`: a reapproval run whose delegated flip is refused
  again returns `outcome="approval_refused"` with the `approval refused: ` prefix.
- [ ] T8. Replay: a recorded history without the patch (and without the field) replays
  unchanged.

## Rollback

Revert the mctl-agents commit and redeploy the previous worker image. Histories that
recorded `REAPPROVE_RESUME_PATCH` must still replay. If any reapproval run is in flight, keep
the patch branch and set the CLI to stop passing `reapprove_after_run_id`: `start.py` stops
setting the field, so new restarts re-investigate as before. Remove the workflow branch only
after those runs close. The cli/status, contract-test and docs changes carry no state and
revert freely. mctl-api must not send the field to a worker that lacks it (task 8 ordering).
