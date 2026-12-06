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
- AS a reviewer I WANT a repeated-run record, a mutation record and a headroom measurement on the PR SO THAT I can see the flake is gone and how close the `tests` job is to its limit.

## Acceptance criteria (EARS)

### Code (implementer)
- WHEN `_park_loop` returns THE SYSTEM SHALL have observed all of these in one poll iteration (history and `describe()` are two reads, not one atomic read): the investigate submit was seen once; the history holds a completed `request_devloop_approval` and a completed `notify_devloop_decision`; every scheduled activity has completed or failed; the last history event is `TimerStarted`; and `describe()` shows no pending activity and no pending workflow task.
- WHILE the idle-park wait polls THE SYSTEM SHALL read state only from the workflow (history and describe), never infer it from a sleep, and on reaching its 30 s bound raise an `AssertionError` (not a bare `TimeoutError`) that names the last event type, the pending activities and whether a workflow task is pending.
- IF a `describe()` field the wait relies on does not exist THEN THE SYSTEM SHALL fail loudly; there is no fallback to history-only criteria.
- WHEN `test_late_update_after_outage_is_deferred_then_executes_exactly_once` has left its first worker block, and before it creates the request, THE SYSTEM SHALL assert that the outage starts from an idle park (last event `TimerStarted`, no pending activity, no pending workflow task) with the message `outage did not start from an idle park`. This is an added assertion.
- WHEN the first worker is stopped and a workflow task is left in flight (forced deterministically, once as `WorkflowTaskScheduled` and once as `WorkflowTaskStarted` that nobody completes) and a resume is dispatched during the outage THE SYSTEM SHALL defer that dispatch and, after the worker is restored and the request is re-dispatched, end with exactly one `WorkflowExecutionUpdateAccepted` event on the same run, exactly one execution in the fake store, one investigation, and a further dispatch returning `NOTHING`.
- WHILE this change is applied THE SYSTEM SHALL keep `SHORT_WAIT`, `LONG_WAIT`, every existing `_wait_for`/`_wait_for_async` limit, every existing assertion and the existing `live` fixture in `tests/test_b4_update_outage_e2e.py` unchanged, change no job `timeout-minutes`, and add no retry, rerun, skip or xfail.
- WHEN `test_positive_control_delivery_is_accepted_with_a_live_worker` and `test_repeated_delivery_of_one_request_is_absorbed` call `_park_loop` THE SYSTEM SHALL use the same idle-park wait, because both depend on the loop being at its park.

### Mutation check
- IF the `_wait_until_parked` call is removed from `_park_loop` and the late-update test's `notify_devloop_decision` fake never returns (the loop cannot reach its park before the worker stops) THEN THE SYSTEM SHALL fail that test on `outage did not start from an idle park`.
- IF the call is restored and the same never-returning fake is used THEN THE SYSTEM SHALL fail after 30 s in `_wait_until_parked`, naming `notify_devloop_decision` as pending.

### Evidence (PR reviewer or operator, not the implementer)
- WHEN a test run is counted THE SYSTEM SHALL require that pytest reports every test of the module passed and 0 skipped (for N repeats, passed == N x 5). A skip is "not observed", never a pass, and every record states passed, failed and skipped counts. This applies to the repeated runs, the new tests and the mutation check.
- WHEN the PR is ready to merge THE SYSTEM SHALL carry a PR comment with: at least 70 repeated runs of the module on an idle host and at least 70 under CPU load with no failure and 0 skipped; the mutation record; and a headroom measurement of the `tests` job (median, p90 and maximum duration against the 10-minute limit, plus the wall time the new tests add).

## Acceptance matrix
| Issue item | Criterion | Task | Who |
|---|---|---|---|
| Wait until the loop is idle at its park (approval request and notification completed, no pending workflow task or activity, last event `TimerStarted`) | Code 1-3 | 1, 2 | implementer |
| Do not raise the 30 s limit, add retries or reruns, skip or xfail, or remove or loosen any assertion | Code 6 | all, T1 | implementer, reviewer checks the diff |
| Cover "worker stops mid-task" separately; re-dispatch converges on exactly one accepted Update and one execution | Code 5 | 3, T2 | implementer |
| Check the other tests that use `_park_loop` | Code 7 | 2, T1 | implementer |
| The test fails when the new wait is removed and the interleaving is forced | Code 4, Mutation check | 4 (local), O2 (record) | implementer, then reviewer/operator |
| Repeated-run record (at least 70 runs) attached to the PR, no failure | Evidence 1, 2 | O3 | reviewer/operator |
| No timeout, assertion or coverage weakened | Code 6 | O1 | reviewer |
| Measure and report the `tests` job headroom; changing the limit is separate | Evidence 2 | O4 | reviewer/operator |

The issue says the record is "attached to the PR". It is attached as a PR comment, because the implementer
cannot write the PR body (see design.md).

## Out of scope
- Changing the `tests` job `timeout-minutes` in `.github/workflows/pr-validation.yml` (the issue makes this a separate decision).
- Changing `DevLoopWorkflow`, `orchestrator/temporal/dispatcher.py` or the server-side Update semantics. Whether Temporal drops an admitted, not yet accepted Update is not fixed here; it is worth a follow-up issue.
- Other e2e modules that use their own park helpers (for example `tests/test_human_input_e2e.py`).

## Open questions
- The mutation check turns red through the added idle-park assertion. No deterministic way is known to turn the pre-existing assertions of the late-update test red: losing the admitted Update also needs a server-side task delivery failure, which is a race (a review probe saw it in 2 of 40 random-timing runs, both with a `Fail to process task ... context canceled` server line).
- The mid-task test forces a workflow task that is `Scheduled`, or `Started` and abandoned, at the start of the outage. The abandoned task is taken from the normal task queue, while the captured failure had it on the stopped worker's sticky queue. The test also does not force the server-side delivery failure above. That the server drops the admitted Update remains an inference, so the test asserts convergence after re-dispatch, not that the admitted Update is accepted on its own.
