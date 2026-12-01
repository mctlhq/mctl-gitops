# Tasks: issue-1163-test-b4-late-update-outage-e2e-is-flaky

- [ ] 1. Add `_wait_until_parked(client, wid)` to `tests/test_b4_update_outage_e2e.py`: completed `request_devloop_approval` and `notify_devloop_decision`, every scheduled activity finished, last event `TimerStarted`, and `describe()` showing no pending activity or workflow task. Bound with `anyio.fail_after(30)` and an AssertionError that names the observed state. — DoD: helper exists, uses only workflow state (no bare sleeps as a sync point), and is checked against temporalio 1.34.0 field names.
- [ ] 2. Call it from `_park_loop` after the `len(seen) == 1` wait, and fix the docstring (depends on 1). — DoD: all three tests that use `_park_loop` wait for the real park, and no timeout constant or assertion changes.
- [ ] 3. Add a gated `notify_devloop_decision` fake and `test_worker_stopped_mid_task_converges_on_one_update_after_redispatch` (depends on 1). — DoD: the test asserts that a workflow task is in flight at the start of the outage, a deferred dispatch, then after the restore and bounded re-dispatch: one accepted Update on the same run, one execution, one investigation, correct `engine_ref`, and a final `NOTHING`.
- [ ] 4. Mutation check: with the gate forcing the interleaving and `_wait_until_parked` removed, the late-update test fails (depends on 2, 3). — DoD: output recorded in the PR body, nothing committed as failing.
- [ ] 5. Repeated-run record: at least 70 runs of `tests/test_b4_update_outage_e2e.py`, idle and under CPU load (depends on 2, 3). — DoD: counts attached to the PR, 0 failures.
- [ ] 6. Measure the `tests` job headroom: median, p90 and max of recent successful `tests` jobs against `timeout-minutes: 10`, plus the wall time the new test adds. — DoD: table in the PR, no change to `.github/workflows/pr-validation.yml`.

## Tests
- [ ] T1. `tests/test_b4_update_outage_e2e.py` passes locally and in CI with no change to `SHORT_WAIT`, `LONG_WAIT`, the 30 s limits or any assertion.
- [ ] T2. The new mid-task test passes, and its precondition assertion fails if the gate does not produce an in-flight workflow task.
- [ ] T3. The mutation from task 4 fails (red) as expected.
- [ ] T4. The full `uv run --locked pytest -q` suite stays green within the job limit.

## Rollback
Revert the PR. It touches only `tests/test_b4_update_outage_e2e.py` (and, if the implementer chooses, a test
helper), so a revert restores the previous flaky but functional state with no runtime or data effect.
