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
- After the investigate submit returns, `DevLoopWorkflow` (`orchestrator/temporal/workflows/dev_loop.py`)
  still records the execution (around line 3946), runs `find_proposal_slug` and the human-input lookup
  (around lines 4034-4046), then `request_devloop_approval` and (under `DECIDE_NOTIFY_PATCH`, for a pending
  grant) `notify_devloop_decision` (`_notify_decision`, around line 2466). Only then does it reach the
  initial approval park (`approval-watch`, around lines 4158-4168), whose `workflow.wait_condition(...,
  timeout=park_interval)` commits a `TimerStarted` (`GRANT_FRESHNESS_INTERVAL` = 1 h or
  `APPROVAL_POLL_INTERVAL` = 6 h). The fakes come from `tests/test_dev_loop_workflow.py`:
  `_fake_activities` (line 344) includes `_canonical_activities` (line 233), which defines
  `fake_request_devloop_approval` (line 270, returns `state="pending"`) and `fake_notify_devloop_decision`
  (line 326).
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
- The `live` fixture (lines 63-74) calls `pytest.skip` when the dev server cannot start, and pytest then
  exits 0. A zero exit code alone does not show that any test ran.
- `dx.DELIVERY_TIMEOUT_SECONDS` defaults to 60 s (`orchestrator/temporal/dispatcher.py`), so a test with an
  outage must shorten it.
- The implementer cannot write the PR body: `orchestrator/run_implementer.py::_pr_title_and_body` (around
  line 3798) is a fixed template.
- Implementer limits in production
  (`mctl-gitops/platform-gitops/argo-workflows/cluster-templates/cwft-mctl-agents-implement.yaml`):
  `IMPLEMENTER_TIMEOUT_SECONDS=5400` for the implement run, under a step `activeDeadlineSeconds: 7200`.
  The code default of 900 s is overridden. A review follow-up run is additionally capped by
  `IMPLEMENTER_TIMEOUT_CEILING_SECONDS` (code default 1800 s, not set in the template). Each agent shell
  command is bounded by `IMPLEMENTER_COMMAND_TIMEOUT_SECONDS` (code default 300 s, not set in the
  template) and by what is left of the run, and detached commands are denied. The full suite takes about
  8 minutes in CI (issue figures), and 2 x 70 module runs take far longer than one command allows.

Deployed state checked:
- None needed and none called. This change touches only test code and a CI measurement. No deployed
  service config, tenant or runtime behaviour is involved, so no mctl MCP tool and no `$MCTL_GITOPS_ROOT`
  path was read.

## Proposed solution
All code changes are in `tests/test_b4_update_outage_e2e.py`.

1. **Idle-park wait.** Add `async def _wait_until_parked(client, wid)`. It polls under `anyio.fail_after(30)`
   (the same bound as the human-input precedent). In each iteration it reads the history, then
   `(await handle.describe()).raw_description`, records what it saw, and returns only when that iteration
   shows all of:
   - an `ActivityTaskCompleted` for `request_devloop_approval` and one for `notify_devloop_decision`, mapped
     to activity types through `scheduled_event_id`;
   - every `ActivityTaskScheduled` has a matching completed or failed event;
   - the last event type is `EVENT_TYPE_TIMER_STARTED`;
   - `raw_description.pending_activities` is empty and
     `raw_description.HasField("pending_workflow_task")` is false.

   Wrap the whole `with anyio.fail_after(30)` block in `try ... except TimeoutError as exc` and raise
   `AssertionError(f"workflow {wid} did not park within 30s: {last}") from exc`, where `last` holds the last
   event type, the pending activity names and the pending-workflow-task flag. Access the proto fields
   directly (they exist in temporalio 1.34.0); do not catch a missing field or fall back to history only.
   `_park_loop` keeps its `len(seen) == 1` wait and then calls `_wait_until_parked`, so all three tests that
   use it get the real park. Its docstring now matches the code.
2. **Idle-park assertion in the late-update test.** Directly after the first `async with _worker(...)` block
   and before `api.create_request("resume")`, fetch the history and the description and assert that the last
   event is `TimerStarted`, there is no pending activity and no pending workflow task, with the message
   `outage did not start from an idle park`. Nothing else in that test changes.
3. **Separate mid-task test** `test_worker_stopped_mid_task_converges_on_one_update_after_redispatch`,
   parametrized over `state` in `("scheduled", "started")`. It monkeypatches `dx.DELIVERY_TIMEOUT_SECONDS`
   to `SHORT_WAIT` and replaces the notify fake through `_replace`:

   ```python
   notify_started = anyio.Event()
   tokens: list[bytes] = []

   @activity.defn(name="notify_devloop_decision")
   async def notify(inp: DecideNotifyInput) -> DecideNotifyResult:
       if tokens:  # only the first call is held; later notifications answer at once
           return DecideNotifyResult("sent")
       tokens.append(activity.info().task_token)
       notify_started.set()
       activity.raise_complete_async()
   ```

   Holding only the first call is required: the restored loop notifies again after the resume, and holding
   that call too makes the test wait about 2 minutes for the activity's timeouts and retries.

   Steps:
   - Inside the first worker block: start the loop, wait for `notify_started` under `anyio.fail_after(30)`,
     read `run_id`. Then leave the block (the activity is already handed off, so shutdown does not wait).
   - After the worker has stopped:
     `await client.get_async_activity_handle(task_token=tokens[0]).complete(DecideNotifyResult("sent"))`.
   - Precondition, for both parameters: `describe()` shows a pending workflow task and the last event is
     `WorkflowTaskScheduled`.
   - For `started` only: take that task as a poller that never answers,
     `await client.workflow_service.poll_workflow_task_queue(PollWorkflowTaskQueueRequest(
     namespace=client.namespace, task_queue=TaskQueue(name=TASK_QUEUE), identity="abandoned"),
     timeout=timedelta(seconds=8))`, assert `task.task_token` is non-empty and the last event is
     `WorkflowTaskStarted`.
   - Outage: create the resume request; `dispatch_once()` returns `DEFERRED` with
     `out.reason == f"delivery to {wid}: {dx.DELIVERY_TIMED_OUT}"`; `api.executions == []`; the request state
     is `claimed`; then `api.now += 500`.
   - Restore: in a second worker block, re-dispatch with the same bounded 6-attempt loop as the late-update
     test until `FULFILLED` (do not wait first for the admitted Update to be accepted on its own).
   - Assert: one accepted Update, the same `run_id`, `len(api.executions) == 1`, `len(seen) == 1`,
     `engine_ref == request_engine_ref(wid, rid)`; wait (30 s bound) for phase `Running` and assert it is not
     `Succeeded`; after `api.now += 500`, `dispatch_once()` returns `NOTHING` and there is still one execution.
   - Teardown as in the other tests: signal `DevLoopWorkflow.abandon` and `await handle.result()`.

   The docstring states what is covered (a `Scheduled` task, and a `Started` task abandoned by its poller)
   and what is not (the server-side delivery failure seen in the captured CI runs).

   Do not force the state with a gate released during shutdown or with `graceful_shutdown_timeout`: review
   probes showed that these leave an idle park or a pending activity, not an in-flight workflow task.
4. **Mutation check** (local, never committed): in the late-update test, replace the notify fake with one that
   never returns (`await anyio.sleep_forever()`). With the `_wait_until_parked` call removed from
   `_park_loop`, the test must fail on `outage did not start from an idle park`. With the call restored, it
   must fail after 30 s in the helper, naming the pending activity.
5. **Evidence on the PR** (reviewer or operator, as a PR comment; see tasks.md). It is not implementer work,
   because of the PR body template and the command and run time limits listed under "Current state".

### Prototype evidence
Run on 2026-12-01 against `cbecc06` with temporalio 1.34.0 on macOS under load, as throwaway code:
- unchanged module: 1 of 3 tests failed in a single run (deferred delivery and the `context canceled`
  server line);
- with the design above: 5 passed in about 26 s; the new test took about 5 s (`scheduled`) and 12 s
  (`started`, outcomes `deferred, deferred, fulfilled`);
- 30 further runs of the module in a row: 150 tests passed, 0 failed, 0 skipped;
- mutation: red on the idle-park assertion 5 of 5 times; with the wait present, red after 31 s in the helper;
- holding every notify call instead of the first made each new test case take about 125 s.

A separate review probe of the async-completion forcing (the `scheduled` state) converged 30 of 30 times,
and its repeats of the module with the helper passed 240 of 240 tests. These runs do not replace the
evidence on the PR head.

## Alternatives
- **Raise the 30 s limit or add retries/reruns/xfail.** Rejected. The issue forbids it, and a 45 s wait
  already failed: the Update is lost, not late.
- **Wait only for `TimerStarted` in history**, like `_first_pass_recorded`. This was close, but the issue
  requires no pending workflow task or activity as well, so `describe()` is checked too.
- **Reuse `tests/test_human_input_e2e.py::_wait_for_approval_park` directly.** It needs the
  `human_input_state` query and a `resume_count`, and it is not shared. Moving it to a shared helper module
  would widen the change into another e2e file. The new helper follows the same pattern locally.
- **Force the mid-task state with a gated activity released during worker shutdown, or with
  `graceful_shutdown_timeout`.** Rejected on experiment: release at block exit left an idle park (12/12);
  a zero timeout (already the SDK default) left a pending activity (12/12); a 10 s timeout produced the
  wanted state only 2 times in 12.
- **Cover only the `scheduled` state.** Rejected: the captured failure had a history ending in
  `WorkflowTaskStarted`, and the late-update test no longer reaches that state.
- **Fix it in the workflow or dispatcher.** Out of scope. It is a test synchronization defect, and the
  server behaviour is not proven.

## Platform impact
- Test-only change. No migration, no runtime or deployed impact, and no backward-compatibility concern.
- CI time: the two new test cases add roughly 20 s (local measurement, including dev server startup) to a
  `tests` job whose observed maximum is 9:22 against a 10-minute limit (38 s headroom). This is a real risk.
  It is measured and reported on the PR. If a `tests` job is cancelled at the limit, it is reported to the
  owner: no limit change, no rerun to get green and no reduced coverage as part of this change.
- Risk: the forcing stops working with a later SDK or server. Mitigation: the precondition assertions fail
  loudly instead of letting the test pass vacuously.
- Risk: the dev server cannot start where the implementer runs, so the module is skipped. A skip is not a
  pass; the fixture stays unchanged and the evidence comes from the reviewer or operator run.

## Open questions
- Whether Temporal drops an admitted, not yet accepted Update after a workflow-task delivery failure is still
  an inference. The new test is written to hold either way.
