# Design: issue-1163-test-b4-late-update-outage-e2e-is-flaky

## Current state
- `tests/test_b4_update_outage_e2e.py` (219 lines) runs the real `DevLoopWorkflow` with real
  `dx.Dispatcher` and `dx.TemporalClientPort` against `WorkflowEnvironment.start_local` (fixture `live`).
  Only the Argo submit and the mctl-api store are fakes.
- `_park_loop(client, acts, seen)` (line 106) starts the loop with `start_dev_loop_workflow(URL, ...)` and
  waits only for `len(seen) == 1` (`_wait_for` from `tests/test_execution_request_dispatch.py:392`). `seen`
  is filled by the fake `submit_and_wait` when `operation == "mctl-agents-investigate"`
  (`_investigate_log`, `tests/test_execution_request_dispatch.py:339`). Its docstring says "wait until it
  parks at its approval gate", but the code does not check that.
- After the investigate submit returns, `DevLoopWorkflow` (`orchestrator/temporal/workflows/dev_loop.py`
  around lines 2353-2464) still runs `find_proposal_slug`, `request_devloop_approval` and (under
  `DECIDE_NOTIFY_PATCH`, for a pending grant) `notify_devloop_decision`. Only then does it reach the park
  `workflow.wait_condition(..., timeout=...)` (around lines 2586 and 2688), which commits a `TimerStarted`
  (`GRANT_FRESHNESS_INTERVAL` = 1 h, `APPROVAL_POLL_INTERVAL` = 6 h, or the canonical wait). The fakes come
  from `tests/test_dev_loop_workflow.py::_fake_activities`: `fake_request_devloop_approval` (line 270)
  returns `state="pending"` and `fake_notify_devloop_decision` (line 325).
- `test_late_update_after_outage_is_deferred_then_executes_exactly_once` (line 134) leaves the first
  `async with _worker(...)` right after `_park_loop`. The workflow task that handles the activity
  completions can therefore still be in flight on the stopped worker's sticky queue. The issue's captured
  failure had a history ending in `WorkflowTaskStarted`. That task timed out after 10 s, and the Update
  admitted during the outage was never accepted, so `_wait_for_async(... _accepted_updates ..., 1, 30)`
  (line 157) fails.
- `test_positive_control_...` (line 113) and `test_repeated_delivery_...` (line 186) also call
  `_park_loop`. They keep a worker running, so the race only makes their first dispatch land before the
  park. That is less dangerous, but those tests mean "at the park" too.
- Precedent: `tests/test_human_input_e2e.py::_wait_for_approval_park` (line 109) already waits for the park
  from workflow facts. It checks that scheduled activities equal completed plus failed, and that an
  approval timer (`APPROVAL_POLL_INTERVAL` or `GRANT_FRESHNESS_INTERVAL`) started after the last scheduled
  activity, all under `anyio.fail_after(30)`. `tests/test_merge_watch_worker_gap.py::_first_pass_recorded`
  (line 195) uses `TimerStarted` as proof that a workflow task was recorded.
- `tests/temporal_harness.py::Worker` wraps the control, execution and implementation SDK workers.
  `__aexit__` stops them in reverse order, and `evict_left_over_runs` evicts cached runs.
- CI: `.github/workflows/pr-validation.yml` job `tests`, `timeout-minutes: 10`, runs `uv run --locked pytest -q`.
- SDK: `temporalio==1.34.0` (`pyproject.toml`).

Deployed state checked:
- None needed and none called. This change touches only test code and a CI measurement. No deployed
  service config, tenant or runtime behaviour is involved, so no mctl MCP tool and no `$MCTL_GITOPS_ROOT`
  path was read.

## Proposed solution
1. **Idle-park wait in `tests/test_b4_update_outage_e2e.py`.** Add `async def _wait_until_parked(client, wid)`.
   It polls under `anyio.fail_after(30)` (the same bound as the human-input precedent, kept within the
   existing limits) and returns only when one poll observes all of these together:
   - the history has at least one `ActivityTaskCompleted` for `request_devloop_approval` and one for
     `notify_devloop_decision`, matched by `scheduled_event_id` the same way `_first_pass_recorded` does;
   - every `ActivityTaskScheduled` has a matching completed or failed event (as in `_wait_for_approval_park`);
   - the last history event's `event_type` is `EVENT_TYPE_TIMER_STARTED`;
   - `(await handle.describe()).raw_description` has no `pending_activities` and no `pending_workflow_task`
     (`HasField("pending_workflow_task")` is false).

   On timeout it raises an `AssertionError` that names the last event type and the pending counts, so a
   real failure can be diagnosed. `_park_loop` keeps its current `len(seen) == 1` wait and then calls
   `_wait_until_parked`, so all three tests that use it get the real park. Its docstring now matches the
   code.
2. **Separate mid-task test** `test_worker_stopped_mid_task_converges_on_one_update_after_redispatch`.
   It forces the interleaving the main test no longer allows:
   - It uses `_loop_activities(submit, ...)` with the `notify_devloop_decision` fake replaced by a gated
     one. The gated fake signals that it has started and returns only after the test has begun leaving the
     first worker block. Its completion then produces a workflow task for a worker that is stopping.
   - Before the outage it asserts the precondition: the history does not end in `TimerStarted` and a
     workflow task is pending or scheduled. Without this, the test would be vacuous.
   - It then follows the main test's outage and restore steps: dispatch under `SHORT_WAIT` returns
     `DEFERRED`, nothing is minted, and the lease lapses (`api.now += 500`). After the restore, it
     re-dispatches up to the same bounded loop until `FULFILLED`.
   - It asserts exactly one accepted Update on the same `run_id`, `len(api.executions) == 1`,
     `len(seen) == 1`, `engine_ref == request_engine_ref(wid, rid)`, and a final `dispatch_once()` returning
     `NOTHING`.
   - It deliberately does not assert that the outage-admitted Update is accepted on its own (that is the
     unproven server behaviour). It asserts only convergence after re-dispatch.
3. **Mutation evidence.** The same gate lets the implementer show that the main test, with
   `_wait_until_parked` removed, fails under the forced interleaving. The shape of that check is: a local
   variant run, recorded in the PR body, not committed as a permanently failing test.
4. **Evidence in the PR.** At least 70 repeated runs of the module, for example
   `for i in $(seq 70); do uv run --locked pytest -q tests/test_b4_update_outage_e2e.py || echo FAIL $i; done`,
   both idle and under load. Also a `tests` job headroom table (median, p90, max from `gh run list` /
   `gh api .../jobs` against `timeout-minutes: 10`), including the added wall time of the new test
   (expected a few seconds: the main test already spends about 3 s in `SHORT_WAIT`, and the new one adds a
   similar outage).

## Alternatives
- **Raise the 30 s limit or add retries/reruns/xfail.** Rejected. The issue forbids it, and a 45 s wait
  already failed: the Update is lost, not late.
- **Wait only for `TimerStarted` in history**, like `_first_pass_recorded`. This was close, but the issue
  requires no pending workflow task or activity as well. A later workflow task (for example one triggered by
  the timer or a signal) could be scheduled after the timer, so `describe()` is checked too.
- **Reuse `tests/test_human_input_e2e.py::_wait_for_approval_park` directly.** It needs the
  `human_input_state` query and a `resume_count`, and it is not shared. Moving it to a shared helper module
  would widen the change into another e2e file. The new helper follows the same pattern locally. A later
  refactor can merge the two.
- **Fix it in the workflow or dispatcher** (for example, make an admitted Update survive a workflow-task
  timeout). This is out of scope. It is a test synchronization defect, and the server behaviour is not
  proven.

## Platform impact
- Test-only change. No migration, no runtime or deployed impact, and no backward-compatibility concern.
- CI time: the new test adds about 5-15 s to a `tests` job whose observed maximum is 9:22 against a 10-minute
  limit (38 s headroom). This is a real risk. Mitigation: measure it and report it in the PR. Changing the
  limit stays a separate decision, as the issue requires.
- Risk: the forcing gate may not reliably produce an in-flight workflow task. Mitigation: the precondition
  assertion makes the test fail loudly rather than pass vacuously. Fallbacks are listed in requirements.md
  Open questions, for example stopping the worker with `graceful_shutdown_timeout=timedelta(0)` while the
  gated activity is running.
- Risk: the `describe()` raw proto fields differ in temporalio 1.34.0. Mitigation: the implementer verifies
  `raw_description.pending_workflow_task` and `pending_activities` exist, and otherwise falls back to the
  history-only criteria, which already cover the issue's conditions.

## Open questions
- How exactly to force the mid-task interleaving (see requirements.md). The design commits to a gated
  activity fake with a loud precondition check, and the exact mechanism is validated during implementation.
- Whether Temporal drops an admitted, not yet accepted Update on a workflow-task timeout is still an
  inference. The new test is written to hold either way.
