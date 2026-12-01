# Make the D9 "abandon during a final-read backoff" test deterministic

## Context

`tests/test_merge_watch_final_read.py::test_abandon_during_a_final_read_backoff_wakes_at_once`
fails in about 3.7% of CI `tests` job attempts (5 of 135 since PR #1058, one on
`main`) with `assert len(run.post) == 1` -> `assert 2 == 1`. In every failure,
the second `get_pr_state` read is 150 s of time-skipping server time after the
first. The captured stdout also shows `Expired workflow task` SDK warnings. The
test is meant to prove the D9 contract of `DevLoopWorkflow._final_pr_read` /
`_wait_unless_abandoned`: an abandon that arrives during the 2-minute
`FINAL_READ_BACKOFF` wakes the wait. No further read follows, the run ends
`abandoned-unverified`, and the claim is released.

The issue is an investigation brief. The mechanism was established by review
of this proposal: it is a race in the test's synchronization. The detached
`later()` task signals after `env.sleep(30 s)` returns. Meanwhile
`handle.result()` keeps time skipping unlocked, so the time-skipping server can
fire the backoff timer and the workflow can schedule the second read before the
signal is recorded. The fix is confined to the test module.

## User stories

- AS a mctl-agents maintainer I WANT the D9 backoff test to pass or fail only on the workflow's behaviour SO THAT a red `tests` job means a real regression.
- AS a reviewer of merge-watch changes I WANT a written, history-backed answer on whether a production abandon during the backoff can cause one more read SO THAT I know whether this is a test defect or a workflow defect.
- AS a contributor I WANT the other detached-task signalling tests audited for the same pattern SO THAT the same race does not reappear elsewhere.

## Acceptance criteria (EARS)

- The mechanism is established by review of this proposal: on `cbecc06` with `temporalio==1.34.0` the unmodified test failed 6 of 600 local runs with `assert 2 == 1`; instrumented runs of the same shape show the backoff `TimerFired` and the second `get_pr_state` scheduled before the abandon signal is recorded. A signal recorded before `TimerFired` and handled in the same workflow task did not cause a second read on a real dev server. No workflow change is in scope.
- WHEN `test_abandon_in_the_backoff_survives_a_slow_signal` runs with the signalling helper THE SYSTEM SHALL pass. WHEN the helper body is replaced by the old detached-task shape THE SYSTEM SHALL fail it with `len(run.post) == 2`.
- WHILE `test_abandon_during_a_final_read_backoff_wakes_at_once` runs THE SYSTEM SHALL keep the assertions `run.failure is None`, `len(run.post) == 1`, `run.result.watch_end == "abandoned-unverified"` and `"release" in ops` unchanged.
- WHILE the corrected test runs THE SYSTEM SHALL deliver the abandon signal only after the backoff `TimerStarted` event is in history and before that timer can fire. Server time SHALL NOT be able to advance between the test's 30 s advance and the signal being recorded.
- WHILE the corrected tests run THE SYSTEM SHALL assert that the backoff timer has `TimerCanceled`, has no `TimerFired`, and that no `get_pr_state` is scheduled after its `TimerStarted`. The test driver SHALL NOT advance server time after sending the signal.
- IF the implementer observes a second read although the signal was recorded before the backoff `TimerFired` THEN THE SYSTEM SHALL stop without changing workflow code and report it.
- Evidence on the PR (reviewer or operator, as a PR comment, not the implementer): at least 200 runs of the D9 test with OS, CPU count, load, Python and `temporalio` versions and commit, no failure; the revert run and the mutation run.
- WHEN the implementer changes the module THE SYSTEM SHALL check the sites listed in design.md "Audit" and fix, the same way, any test that signals or cancels from a detached task while time auto-skips. A site found to be unaffected needs no change and no PR text.
- IF any change raises a timeout, adds retries or reruns, skips, xfails, quarantines, deletes the test, or loosens an assertion THEN THE SYSTEM SHALL be considered non-compliant with this proposal.

## Out of scope

- The `tests` job time limit and any CI timeout change.
- #1163 (`test_b4_update_outage_e2e.py`) and #783 (`test_execution_request_resume.py`), tracked separately.
- Any workflow change, including `FINAL_READ_ATTEMPTS`, `FINAL_READ_BACKOFF` and merge-watch semantics.
- Upgrading `temporalio` or the time-skipping test server.

## Open questions

- Whether the failure rate depends on runner load is not established. The hypothesis predicts that it does, because the race window is the real time between `env.sleep` returning and the signal RPC reaching the server.
