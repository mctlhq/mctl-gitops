# Tasks: issue-1163-test-b4-late-update-outage-e2e-is-flaky

## Implementer tasks
One shell command is limited to 300 s: run only this module (or single tests), not repeated-run loops or
the full suite. A run in which a test is skipped has not observed that test.

- [ ] 1. Add `_wait_until_parked(client, wid)` to `tests/test_b4_update_outage_e2e.py` as in design.md step 1. DoD: completed `request_devloop_approval` and `notify_devloop_decision`, every scheduled activity finished, last event `TimerStarted`, no pending activity or workflow task; `TimeoutError` converted to an `AssertionError` that names the observed state; no history-only fallback; no sleep used as a sync point.
- [ ] 2. Call it from `_park_loop` after the `len(seen) == 1` wait, fix the docstring, and add the `outage did not start from an idle park` assertion to the late-update test (depends on 1). DoD: all three tests that use `_park_loop` wait for the real park; no timeout constant, fixture or existing assertion changes.
- [ ] 3. Add `test_worker_stopped_mid_task_converges_on_one_update_after_redispatch`, parametrized over `scheduled` and `started`, exactly as in design.md step 3 (only the first notify call is completed asynchronously). DoD: precondition assertions on the in-flight workflow task, deferred dispatch, convergence assertions and `abandon` teardown are all present; each case finishes in well under a minute.
- [ ] 4. Run the mutation check of design.md step 4 locally, then revert the mutation (depends on 2). DoD: red on the idle-park assertion without the wait, red in the helper with it; nothing of the mutation committed.

## Tests (implementer)
- [ ] T1. `uv run --locked pytest -q -rs tests/test_b4_update_outage_e2e.py` reports 5 passed, 0 skipped, with no change to `SHORT_WAIT`, `LONG_WAIT`, the existing limits or assertions. If it reports skips, say so; do not count them as passes and do not change the skip.
- [ ] T2. Both cases of the new test pass and their precondition assertions run.

## Reviewer or operator tasks (not for the implementer, before merge)
The implementer must not attempt these; they do not block its run. Results go into a PR comment, with the
head SHA and passed, failed and skipped counts. A run counts only with every test passed and 0 skipped.
Convert the PR to draft as soon as it opens, so that it is not merged before this evidence is posted.

- O1. Check the diff: only `tests/test_b4_update_outage_e2e.py` changed; no timeout, retry, rerun, skip, xfail, removed or loosened assertion or removed coverage.
- O2. Re-run the mutation check of design.md step 4 on the PR head and record both outputs.
- O3. At least 70 runs of the module idle and at least 70 under CPU load: 0 failed, 0 skipped, passed == N x 5 for each series.
- O4. Headroom of the `tests` job: median, p90 and maximum of recent successful `tests` jobs and the duration on the PR head against `timeout-minutes: 10`, plus the wall time of the new test cases (`--durations`). No change to `.github/workflows/pr-validation.yml`.
- O5. Full suite: the `tests` job on the PR head is green within its limit, and its log or a local `-rs` run shows this module not skipped.

## Rollback
Revert the PR. It touches only `tests/test_b4_update_outage_e2e.py`, so a revert restores the previous flaky
but functional state with no runtime or data effect.
