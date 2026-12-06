# Tasks: issue-1164-test-abandon-during-a-final-read-backoff

- [ ] 1. Add `_abandon_inside_backoff`, the gate class and the history-assertion helper as in design.md. — DoD: no unawaited detached task; `anyio.fail_after(60)` unchanged; no time advance after the signal.
- [ ] 2. (depends on 1) Rewrite `test_abandon_during_a_final_read_backoff_wakes_at_once` to use the helper without a gate. Keep the four existing assertions verbatim and add the history assertions. — DoD: passes; the diff removes or loosens no assertion.
- [ ] 3. (depends on 1) Add `test_abandon_in_the_backoff_survives_a_slow_signal` with the gate, asserting the four D9 assertions and the history assertions. — DoD: passes. Locally, with the helper temporarily replaced by the old shape, it fails with `len(run.post) == 2`; restore it.
- [ ] 4. (depends on 2, 3) Locally replace the `wait_condition` block in `_wait_unless_abandoned` by `await workflow.sleep(duration); return self._abandoned`; both tests must fail, on the history assertions or with `TimeoutError` at `fail_after(60)` (design.md "Platform impact"); restore the file. — DoD: the committed diff touches only `tests/test_merge_watch_final_read.py`.
- [ ] 5. Check the other sites listed in design.md "Audit"; fix any that signals from a detached task while time auto-skips. — DoD: no change needed unless one is found.

## Tests

- [ ] T1. `tests/test_merge_watch_final_read.py` passes.

## Evidence (PR reviewer or operator, not the implementer)

- [ ] O1. Diff check: no timeout, retry, skip, xfail or assertion weakened; no file outside the test module.
- [ ] O2. Revert run (red, `2 == 1`) and mutation run (red) recorded in a PR comment.
- [ ] O3. At least 200 runs of the D9 test, environment stated, no failure.
- [ ] O4. `PR validation` `tests` job passes; note its duration.

## Rollback

The change touches only `tests/test_merge_watch_final_read.py`; revert the PR.
