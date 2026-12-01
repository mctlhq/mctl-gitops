# Design: issue-1164-test-abandon-during-a-final-read-backoff

## Current state

### Workflow side (`orchestrator/temporal/workflows/dev_loop.py`, `main` at `cbecc06`)

- `FINAL_READ_ATTEMPTS = 3` and `FINAL_READ_BACKOFF = timedelta(minutes=2)` (around line 642).
- `_final_pr_read` (around line 6654) runs `for attempt in range(FINAL_READ_ATTEMPTS)`. Before every attempt except the first, it calls `await self._wait_unless_abandoned(FINAL_READ_BACKOFF)` and returns `_FinalRead(None, True)` when that is True. It runs `get_pr_state` with `PR_STATE_RETRY_POLICY`. An `ActivityError` becomes `state = None`. After an unreadable attempt, `if self._abandoned: return _FinalRead(None, True)`.
- `_wait_unless_abandoned` (around line 6623) returns True at once if `_abandoned`. Otherwise it calls `workflow.wait_condition(lambda: self._abandoned, timeout=duration)`, returns True on wake and False on `TimeoutError`.
- The `abandon` signal handler (around line 3731) sets `_abandon_reason` and `_abandoned = True`.
- `_decide_watch_end` (around line 6680) maps `read.abandoned` to `_WatchDecision("abandoned", ...)`. That surfaces as `watch_end == "abandoned-unverified"` and a `release`.

In production, an abandon signal recorded before the backoff `TimerFired` is delivered in an earlier or the same activation. In the installed SDK (`temporalio==1.34.0`, `temporalio/worker/_workflow_instance.py`, `activate`, around lines 484-534), signal jobs are in job set 1, applied before resolution jobs in set 2. In single-batch mode every job is applied before one `_run_once(check_conditions=True)`. A signal in an earlier activation wakes `wait_condition` and the timer is cancelled. The only residual case is signal and `TimerFired` in the same activation, where condition and `wait_for` timeout race in one loop turn. That is a signal that arrived exactly as the backoff ended, which is "after the backoff" for all practical purposes. It still has to be covered by the history analysis (task 1).

### Test side (`tests/test_merge_watch_final_read.py`)

- The `env` fixture is `WorkflowEnvironment.start_time_skipping()`.
- `_resume_run` starts a resumed watch whose deadline is `offset` (20 min) away. Its fake `get_pr_state` appends server time to `post` for every read at or after the deadline, calls `on_read(handle, n)` *inside the activity*, then raises or returns the scripted answer. The main coroutine awaits `handle.result()` under `anyio.fail_after(60)`. Auto time skipping is on unless `skip_off=True`, so that call unlocks time skipping on the test server for its whole duration (`temporalio/testing/_workflow.py`, `time_skipping_unlocked`).
- `test_abandon_during_a_final_read_backoff_wakes_at_once` (around line 359) uses `on_read=abandon_in_the_backoff`. That callback creates a detached task `later()` that nothing awaits. `later()` does `await env.sleep(timedelta(seconds=30))` (`unlock_time_skipping_with_sleep`), then `await handle.signal(DevLoopWorkflow.abandon, ...)`.

### Leading hypothesis (from code reading; to be confirmed in task 1)

1. Read 1 (activity id 6) raises the scripted `ProposalListingError` at server time T. `on_read` has already spawned `later()`.
2. `later()` unlocks time with a 30 s sleep while the worker holds the workflow task that will start the backoff timer. The server jumps to T+30. That workflow task's 10 s start-to-close timeout expires, and the worker's completion is rejected. This is the observed `Expired workflow task ... expectedHistorySize=N, actualHistorySize=M`. The retried workflow task starts the 120 s backoff timer at about T+30. That explains the observed 150 s spacing (30 s + 120 s) rather than 120 s.
3. `env.sleep` returns. Between that and the abandon RPC reaching the server, `handle.result()` still holds time skipping unlocked. The only pending work is the backoff timer, so the server skips straight to T+150 and fires it. The workflow schedules read 2 (activity id 7) before `WorkflowExecutionSignaled`.
4. Read 2 calls `on_read` again and raises. Now `_abandoned` is True, so `_final_pr_read` returns abandoned. The run ends `abandoned-unverified` with a release, and `len(post) == 2`. This matches every observed failure: only the `post` assertion fails.

The race window is real wall-clock time between two RPCs on a busy event loop. That fits a low, load-dependent rate on CI and 0/100 on a local machine.

### Audit of the same pattern (preliminary; task 4 finalizes)

- `tests/test_merge_watch_final_read.py:368`: the failing test. Detached task plus `env.sleep` plus auto-skipping `result()`. Affected.
- `tests/test_merge_watch_final_read.py:504` (`test_workflow_cancel_while_the_settle_waits_on_a_gate_that_ignores_cancel`): detached `canceller`, but `_resume_run(..., skip_off=True)`, so time advances only through the task's own `env.sleep`. Likely not affected.
- `test_abandon_during_a_read_that_returns_open` / `..._merged_still_lands_terminal`: `on_read` awaits the signal inside the still-running activity, so the signal is recorded before the activity completes. Not affected.
- `test_operator_abandon_before_the_deadline_skips_the_decision`: `on_poll` signals inside the activity. Not affected.
- `tests/test_merge_watch_worker_gap.py:251`, `tests/test_execution_request_resume.py:245/426/806/964`, `tests/test_action_approval_wait.py:874`: `env.sleep` on the main coroutine, sequential with signals, with no concurrent `result()` wait. Not the same pattern.
- The `create_task` / `ensure_future` uses in `tests/test_dev_loop_workflow.py`, `tests/test_merge_watch_decision.py` and `tests/test_commerce_gateway.py` do not drive a time-skipping server with a concurrent signal. Not affected.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/` listing: the worker is deployed as `mctl-agents-worker`, `-worker-exec` and `-worker-implement` (tenant directory not inspected further). This proposal changes tests only unless the workflow-defect branch applies, so no deployed configuration is relevant. No mctl MCP calls were needed.
- The test suite could not be run in the investigation sandbox (`No module named pytest`). The installed `temporalio` is 1.34.0, matching CI.

## Proposed solution

### Step 1: establish the mechanism (required before any fix)

Force the hypothesized interleaving with the test's current shape. Keep `abandon_in_the_backoff` as it is, but add a real-time `await asyncio.sleep(2)` in `later()` between `env.sleep(30 s)` and `handle.signal`. Then dump the history (event type, event time, activity id, timer `start_to_fire_timeout`) and paste it into the PR. Expected order: read-1 `ACTIVITY_TASK_FAILED`, `WORKFLOW_TASK_TIMED_OUT` (possibly), backoff `TIMER_STARTED` at about T+30, `TIMER_FIRED` at about T+150, a second `get_pr_state` `ACTIVITY_TASK_SCHEDULED`, and only then `WORKFLOW_EXECUTION_SIGNALED`. Also run the unmodified test with the same history dump in a loop on a loaded machine until it fails once, if feasible, to confirm the forced order matches a natural failure (the 150 s spacing and the expired-task warning). This reproduction targets the test's synchronization helper, not the workflow, so "fails before / passes after / fails on revert" is checked against the helper the D9 test uses (see step 2).

If the forced history instead shows `WorkflowExecutionSignaled` before the backoff `TimerFired` and still a second `ActivityTaskScheduled`, the hypothesis is refuted. In that case use the workflow-defect branch below.

### Step 2: correct the test synchronization (hypothesis confirmed)

Introduce `_abandon_inside_backoff(env, handle, post)` in `tests/test_merge_watch_final_read.py`. Use it from the D9 test and run `_resume_run(..., skip_off=True)` with a driver coroutine, the pattern D13 already uses (`canceller`, around line 486):

1. With auto skipping disabled, the driver advances server time in `env.sleep(timedelta(minutes=1))` steps until `len(post) == 1` (read 1 happened).
2. The driver polls `handle.fetch_history()` in real time until a `TIMER_STARTED` event with `start_to_fire_timeout == FINAL_READ_BACKOFF` follows the read-1 `ACTIVITY_TASK_FAILED`. Server time cannot move during this poll because time skipping is locked.
3. `await env.sleep(timedelta(seconds=30))`. Server time advances 30 s, which is strictly inside the 120 s backoff, so the timer cannot fire.
4. `await handle.signal(DevLoopWorkflow.abandon, ...)`. It is recorded while time is locked, before the timer can fire.
5. The driver keeps stepping `env.sleep` only until the run completes, as D13 does, so the release activities proceed.

`_resume_run` gains an optional `driver: Callable[[handle, post], Awaitable[None]]` parameter. The driver is started as a task once `holder["handle"]` exists and is awaited and cancelled in a `finally`, so its failure surfaces instead of being lost. This also removes the unawaited detached task. Every existing assertion of the D9 test is kept unchanged. A new assertion checks the history order (signal before `TimerFired`, no `TimerFired` for the backoff timer, exactly one `get_pr_state` scheduled at or after the deadline). That strengthens coverage and loosens nothing.

The committed deterministic reproduction is `test_abandon_in_the_backoff_survives_a_slow_signal`. It runs the D9 scenario through the signalling helper the D9 test uses, with one injected real-time delay (`await asyncio.sleep(2)`, wall clock) between the 30 s server advance and the `handle.signal` call. That simulates a loaded runner. It asserts the unchanged D9 contract (`len(post) == 1`, `abandoned-unverified`, `release`).
- With the old helper (`later()` detached and time auto-skipping), the 2 s of wall clock is always enough for the server to skip to the backoff timer. The repro fails every run with `2 == 1`.
- With `_abandon_inside_backoff` (time locked), the delay cannot advance server time, so the repro passes.
- Reverting the helper to the old shape makes it fail again.

Step 1's history-order assertions and dump are part of this same test, so the PR can show the before/after histories.

### Workflow-defect branch (only if the history refutes the hypothesis)

If an abandon recorded before `TimerFired` still yields a second read, change `_final_pr_read` to re-check `self._abandoned` immediately before `workflow.execute_activity` (after the backoff). Gate it with `workflow.patched("final-read-abandon-recheck")` so that existing histories replay with the old command order. Add a replay test over a committed history produced before the change, following the existing replay tests' conventions in `tests/`.

### Step 3: the repeated-run record

Run the corrected D9 test at least 200 times through a temporary parametrised wrapper (not committed), on a loaded machine if possible. Record OS, CPUs, load average, Python and `temporalio` versions, and the commit, then attach the result to the PR.

## Alternatives

- **Add a real-time `asyncio.sleep` before or after the signal, or a larger server sleep.** This narrows the race but does not close it, because time skipping stays unlocked by `handle.result()`. It is still load-dependent, so rejected.
- **Signal synchronously inside `on_read` (inside the activity).** That tests "abandon during the read", which D9's other two tests already cover. It no longer exercises the backoff wake, so rejected because it loses coverage.
- **Make `_wait_unless_abandoned` re-check after the timer unconditionally (workflow change without evidence).** This changes command order in production for a defect not shown to exist. It needs a patch gate and replay work for no demonstrated gain. Kept only as the conditional branch above.
- **Retry, rerun, xfail or a wider `len(run.post)` bound.** Explicitly not accepted by the issue.

## Platform impact

- Migrations: none. Backward compatibility: test-only change in the expected branch. No workflow command order changes, so no replay risk.
- Resource impact: the driver steps server time by 1 minute until the 20-minute deadline (about 20 steps plus history polls). That costs a few seconds of wall time per run, the same order as D13.
- Risk: `fetch_history` polling could spin if the timer never starts (for example a future workflow change). Mitigation: bounded loop (400 iterations of 0.05 s) that raises an `AssertionError` naming the event types seen, as `tests/test_merge_watch_worker_gap.py` does. No timeout is raised; `anyio.fail_after(60)` stays.
- Risk: stepping time by 1 minute while a workflow task is in flight can still expire a task (10 s timeout). That only retries the task and cannot reorder the signal relative to the timer, because the signal is sent only after `TIMER_STARTED` is in history and time is locked.
- Workflow-defect branch only: patch-gated change, replay test required, and deploy via the normal worker rollout.
