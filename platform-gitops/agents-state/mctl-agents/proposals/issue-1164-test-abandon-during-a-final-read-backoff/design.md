# Design: issue-1164-test-abandon-during-a-final-read-backoff

## Current state

### Workflow side (`orchestrator/temporal/workflows/dev_loop.py`, `main` at `cbecc06`)

- `FINAL_READ_ATTEMPTS = 3` and `FINAL_READ_BACKOFF = timedelta(minutes=2)` (around line 642).
- `_final_pr_read` (around line 6654) runs `for attempt in range(FINAL_READ_ATTEMPTS)`. Before every attempt except the first, it calls `await self._wait_unless_abandoned(FINAL_READ_BACKOFF)` and returns `_FinalRead(None, True)` when that is True. It runs `get_pr_state` with `PR_STATE_RETRY_POLICY`. An `ActivityError` becomes `state = None`. After an unreadable attempt, `if self._abandoned: return _FinalRead(None, True)`.
- `_wait_unless_abandoned` (around line 6623) returns True at once if `_abandoned`. Otherwise it calls `workflow.wait_condition(lambda: self._abandoned, timeout=duration)`, returns True on wake and False on `TimeoutError`.
- The `abandon` signal handler (around line 3731) sets `_abandon_reason` and `_abandoned = True`.
- `_decide_watch_end` (around line 6680) maps `read.abandoned` to `_WatchDecision("abandoned", ...)`. That surfaces as `watch_end == "abandoned-unverified"` and a `release`.

In production, an abandon signal recorded before the backoff `TimerFired` is delivered in an earlier or the same activation. In the installed SDK (`temporalio==1.34.0`, `temporalio/worker/_workflow_instance.py`, `activate`, around lines 484-534), signal jobs are in job set 1, applied before resolution jobs in set 2. In single-batch mode every job is applied before one `_run_once(check_conditions=True)`. A signal in an earlier activation wakes `wait_condition` and the timer is cancelled. The only residual case is signal and `TimerFired` in the same activation, where condition and `wait_for` timeout race in one loop turn. That is a signal that arrived exactly as the backoff ended, which is "after the backoff" for all practical purposes. Review of this proposal ran one case on a real (not time-skipping) dev server with the real 2-minute backoff and a patched poll cadence: the signal was recorded before `TimerFired`, both were handled by one workflow task, no second read followed, and the run ended `abandoned-unverified` with a release. No workflow defect was found.

### Test side (`tests/test_merge_watch_final_read.py`)

- The `env` fixture is `WorkflowEnvironment.start_time_skipping()`.
- `_resume_run` starts a resumed watch whose deadline is `offset` (20 min) away. Its fake `get_pr_state` appends server time to `post` for every read at or after the deadline, calls `on_read(handle, n)` *inside the activity*, then raises or returns the scripted answer. The main coroutine awaits `handle.result()` under `anyio.fail_after(60)`. Auto time skipping is on unless `skip_off=True`, so that call unlocks time skipping on the test server for its whole duration (`temporalio/testing/_workflow.py`, `time_skipping_unlocked`).
- `test_abandon_during_a_final_read_backoff_wakes_at_once` (around line 359) uses `on_read=abandon_in_the_backoff`. That callback creates a detached task `later()` that nothing awaits. `later()` does `await env.sleep(timedelta(seconds=30))` (`unlock_time_skipping_with_sleep`), then `await handle.signal(DevLoopWorkflow.abandon, ...)`.

### Hypothesis (core confirmed by review of this proposal)

1. Read 1 (activity id 6) raises the scripted `ProposalListingError` at server time T. `on_read` has already spawned `later()`.
2. `later()` unlocks time with a 30 s sleep while read 1 or the following workflow task is still in flight. The 30 s may pass before `ActivityTaskFailed`, before the workflow task that starts the backoff timer (with or without `WorkflowTaskTimedOut`), or both in part. In each case the timer fires about 150 s after read 1 started.
3. After `env.sleep` returns, `handle.result()` still holds time skipping unlocked. The server can fire the backoff timer and the workflow can schedule read 2 before the abandon RPC is recorded.
4. Read 2 calls `on_read` again and raises. Now `_abandoned` is True, so `_final_pr_read` returns abandoned. The run ends `abandoned-unverified` with a release, and `len(post) == 2`. This matches every observed failure: only the `post` assertion fails.

The race window is real wall-clock time between two RPCs on a busy event loop. That fits a low, load-dependent rate.

A second failure mode was seen locally on the old shape: `TimeoutError` at `anyio.fail_after(60)` with the server error `invalid history builder state for action`. Its cause was not analysed, it was not seen with the time-locked driver, and it is not shown to occur in CI.

### Audit of the same pattern (task 5 checks it)

- `tests/test_merge_watch_final_read.py:368`: the failing test. Detached task plus `env.sleep` plus auto-skipping `result()`. Affected.
- `test_workflow_cancel_while_the_settle_waits_on_a_gate_that_ignores_cancel` (`tests/test_merge_watch_final_read.py`, detached `canceller` defined at line 485, task created at line 504): but `_resume_run(..., skip_off=True)`, so time advances only through the task's own `env.sleep`. Likely not affected.
- `test_abandon_during_a_read_that_returns_open` / `..._merged_still_lands_terminal`: `on_read` awaits the signal inside the still-running activity, so the signal is recorded before the activity completes. Not affected.
- `test_operator_abandon_before_the_deadline_skips_the_decision`: `on_poll` signals inside the activity. Not affected.
- `tests/test_merge_watch_worker_gap.py:251`, `tests/test_execution_request_resume.py:245/426/806/964`, `tests/test_action_approval_wait.py:874`: `env.sleep` on the main coroutine, sequential with signals, with no concurrent `result()` wait. Not the same pattern.
- The `create_task` / `ensure_future` uses in `tests/test_dev_loop_workflow.py`, `tests/test_merge_watch_decision.py` and `tests/test_commerce_gateway.py` do not drive a time-skipping server with a concurrent signal. Not affected.
- The `create_task` uses in `tests/test_execution_request_dispatch.py` and `tests/test_worker_roles.py` do not signal a workflow on a time-skipping server. Not affected.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/` listing: the worker is deployed as `mctl-agents-worker`, `-worker-exec` and `-worker-implement` (tenant directory not inspected further). This proposal changes tests only, so no deployed configuration is relevant. No mctl MCP calls were needed.
- The test suite could not be run in the investigation sandbox (`No module named pytest`). The installed `temporalio` is 1.34.0, matching CI.

## Proposed solution

### Step 1: mechanism

Mechanism: established in review, see requirements. No investigation run is required.

### Step 2: correct the test synchronization

Add `_abandon_inside_backoff(env, holder, gate=None)` in `tests/test_merge_watch_final_read.py`, run through `_resume_run(..., skip_off=True, holder_out=holder)`. The driver:

1. waits (bounded) for `holder["handle"]`;
2. while `not holder["post"]`, at most 40 times: `await env.sleep(timedelta(minutes=1))`; raise `AssertionError` if no read happened;
3. polls `fetch_history()` (400 x 0.05 s, `AssertionError` naming event types) until a `TIMER_STARTED` of `FINAL_READ_BACKOFF` exists;
4. `await env.sleep(timedelta(seconds=30))`;
5. if a gate is given, `await gate.before_signal()`;
6. `await handle.signal(DevLoopWorkflow.abandon, {"reason": "operator"})`, then `gate.sent.set()` if a gate is given;
7. returns. It never advances time after the signal.

The caller starts the driver as a task before `_resume_run`, and in a `finally` cancels it if not done and awaits it, so its exception surfaces. It suppresses `CancelledError` only for a task it cancelled itself, so that the cancellation does not replace an exception from `_resume_run`. `_resume_run` itself needs no new parameter (`holder_out` and `skip_off` exist).

The gate forces the interleaving without guessing a delay: `before_signal()` waits up to 2 s real time for `second` (a `TimeoutError` is suppressed: no second read happened); `on_read(n)` for `n == 2` sets `second` and awaits `sent`. With the old detached-task shape plus the same gate, read 2 starts, the signal follows, and the test fails with `len(run.post) == 2`. With the locked helper no read 2 can happen. The 2 s bounds a wait for an event that must not happen; it is not a test time limit. A wall-clock delay alone does not reproduce the CI failure: with a 2 s sleep before the signal the old shape ran all three reads and the run failed instead.

Reviewer revert shape (replaces the helper): an `on_read` that for `n == 1` creates a task doing `env.sleep(30 s)`, `gate.before_signal()`, `handle.signal(abandon)`, `gate.sent.set()`, and for any other `n` calls `gate.on_read(n)`, with `_resume_run` auto-skipping.

History assertions (shared helper, used by both tests): take the timer id of the `TIMER_STARTED` with `FINAL_READ_BACKOFF`; assert a `TIMER_CANCELED` and no `TIMER_FIRED` for that id; assert no `ACTIVITY_TASK_SCHEDULED` of `get_pr_state` after that `TIMER_STARTED`.

### Step 3: evidence

The revert run, the mutation run and the repeated-run record are produced by the PR reviewer or operator on the PR head (tasks.md O1 to O4), not by the implementer.

## Alternatives

- **Add a real-time `asyncio.sleep` before or after the signal, or a larger server sleep.** This narrows the race but does not close it, because time skipping stays unlocked by `handle.result()`. It is still load-dependent, so rejected.
- **Signal synchronously inside `on_read` (inside the activity).** That tests "abandon during the read", which D9's other two tests already cover. It no longer exercises the backoff wake, so rejected because it loses coverage.
- **Make `_wait_unless_abandoned` re-check after the timer unconditionally (workflow change without evidence).** This changes command order in production for a defect not shown to exist. It needs a patch gate and replay work for no demonstrated gain. Rejected.
- **Retry, rerun, xfail or a wider `len(run.post)` bound.** Explicitly not accepted by the issue.

## Platform impact

- Migrations: none. Backward compatibility: test-only change. No workflow command order changes, so no replay risk.
- Resource impact: the driver steps server time by 1 minute until the 20-minute deadline (about 20 steps plus history polls). That costs a few seconds of wall time per run, the same order as D13.
- Risk: `fetch_history` polling could spin if the timer never starts (for example a future workflow change). Mitigation: bounded loop (400 iterations of 0.05 s) that raises an `AssertionError` naming the event types seen, as `tests/test_merge_watch_worker_gap.py` does. No timeout is raised; `anyio.fail_after(60)` stays.
- A broken wake (the signal no longer ends the backoff wait) leaves the run waiting for the rest of the backoff, because the driver no longer advances server time. In the review's mutation runs (three of three) the signal was recorded about 90 s of server time into the 120 s backoff, the timer fired about 30 s later, inside the unchanged `fail_after(60)`, and the `TimerFired` history check turned red. That margin depends on how much of the last 1-minute step elapses after the timer starts and is not guaranteed. With more of the backoff left, the test is red with `TimeoutError` at `fail_after(60)` instead.
