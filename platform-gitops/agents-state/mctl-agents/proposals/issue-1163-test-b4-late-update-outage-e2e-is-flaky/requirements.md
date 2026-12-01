# Make the B4 late-update outage e2e test wait for a real park before stopping the worker

## Context
`tests/test_b4_update_outage_e2e.py::test_late_update_after_outage_is_deferred_then_executes_exactly_once`
fails now and then with `AssertionError: 1 not reached within 30s`. According to the issue, it caused 18 of
47 failed `tests` jobs between 2026-10-29 and 2026-12-01, 7 of them on `main`. The cause is in the test's
synchronization. `_park_loop` returns as soon as the fake investigate submit has been called
(`len(seen) == 1`), not when the DevLoopWorkflow is idle at its approval park. After that, the loop still
runs `find_proposal_slug`, `request_devloop_approval` and `notify_devloop_decision`. It then commits the
park timer (`TimerStarted`). If the first `async with _worker(...)` exits during that window, a workflow
task can be in flight on the stopped worker's sticky queue. The Update admitted during the outage is then
never accepted.

The fix makes the test wait until the loop is idle at its park before it stops the first worker. It
weakens nothing: no timeout, assertion, skip or retry changes. The "worker stops mid-task" case that this
removes from the test gets its own test, which asserts that a re-dispatch converges on exactly one accepted
Update and one execution. The issue also asks for a measurement of the `tests` job's headroom against its
10-minute limit (`.github/workflows/pr-validation.yml`, job `tests`, `timeout-minutes: 10`). Only a report
is wanted, not a change.

## User stories
- AS a maintainer I WANT the B4 outage test to stop the worker only when the loop is idle at its approval park SO THAT the test checks the deferral and late execution, not a race in its own setup.
- AS a maintainer I WANT a separate test for a worker that stops while a workflow task is in flight SO THAT exactly-once delivery stays covered for that interleaving too.
- AS a reviewer I WANT a repeated-run record and a headroom measurement on the PR SO THAT I can see the flake is gone and how close the `tests` job is to its limit.

## Acceptance criteria (EARS)
- WHEN `_park_loop` returns THE SYSTEM SHALL have observed all of these at once: the investigate submit was seen once; the history holds a completed `request_devloop_approval` and a completed `notify_devloop_decision`; every scheduled activity has completed or failed; `describe()` shows no pending activity and no pending workflow task; and the last history event is `TimerStarted`.
- WHEN `test_late_update_after_outage_is_deferred_then_executes_exactly_once` leaves its first worker block THE SYSTEM SHALL already have passed the idle-park wait above.
- WHILE the idle-park wait polls THE SYSTEM SHALL read state only from the workflow (history and describe), never infer it from a sleep, and fail with an explicit AssertionError naming the last observed state if the park is not reached within its bound.
- IF the idle-park wait is removed from that test and the mid-task interleaving is forced THEN THE SYSTEM SHALL make the test fail.
- WHEN the first worker is stopped while a workflow task is in flight (forced deterministically) and a resume is dispatched during the outage THE SYSTEM SHALL, after the worker is restored and the request is re-dispatched, end with exactly one `WorkflowExecutionUpdateAccepted` event on the same run, exactly one execution in the fake store, one investigation, and a further dispatch returning `NOTHING`.
- WHILE this change is applied THE SYSTEM SHALL keep `SHORT_WAIT`, `LONG_WAIT`, every 30 s `_wait_for`/`_wait_for_async` limit and every existing assertion in `tests/test_b4_update_outage_e2e.py` unchanged, and add no retry, rerun, skip or xfail.
- WHEN `test_positive_control_delivery_is_accepted_with_a_live_worker` and `test_repeated_delivery_of_one_request_is_absorbed` call `_park_loop` THE SYSTEM SHALL use the same idle-park wait, because both depend on the loop being at its park.
- WHEN the PR is opened THE SYSTEM SHALL attach a record of at least 70 repeated runs of the module with no failure, plus a headroom measurement of the `tests` job (median, p90 and maximum duration against the 10-minute limit).

## Out of scope
- Changing the `tests` job `timeout-minutes` in `.github/workflows/pr-validation.yml` (the issue makes this a separate decision).
- Changing `DevLoopWorkflow`, `orchestrator/temporal/dispatcher.py` or the server-side Update semantics. Whether Temporal drops an admitted, not yet accepted Update when its workflow task times out is recorded as an inference and is not fixed here.
- Other e2e modules that use their own park helpers (for example `tests/test_human_input_e2e.py`).

## Open questions
- What is the most reliable way to force "worker stops while a workflow task is in flight" deterministically with temporalio 1.34.0? The design proposes gating a fake activity so that its completion (and so the next workflow task) lands while the worker is shutting down. The implementer has to verify that this really leaves the history ending in `WorkflowTaskScheduled`/`WorkflowTaskStarted` at the start of the outage. If it does not, an alternative from design.md is used.
- The issue's statement that the admitted Update is lost during the forced interleaving is not proven. For that reason the new test asserts convergence after re-dispatch, not that the admitted Update is accepted on its own.
