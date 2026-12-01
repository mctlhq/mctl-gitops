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

The issue is an investigation brief. First establish and demonstrate the
mechanism with an event history. Then correct the demonstrated mechanism
without weakening any assertion, timeout or coverage. The leading hypothesis,
from reading the code, is a race in the test's synchronization and not a
workflow defect. The detached `later()` task signals after
`env.sleep(30 s)` returns. Meanwhile `handle.result()` keeps time skipping
unlocked, so the time-skipping server can fast-forward to the backoff timer and
schedule the second read before the signal RPC lands. The proposal requires
that hypothesis to be confirmed or refuted by history before any change lands.
It also defines the fix for each outcome.

## User stories

- AS a mctl-agents maintainer I WANT the D9 backoff test to pass or fail only on the workflow's behaviour SO THAT a red `tests` job means a real regression.
- AS a reviewer of merge-watch changes I WANT a written, history-backed answer on whether a production abandon during the backoff can cause one more read SO THAT I know whether this is a test defect or a workflow defect.
- AS a contributor I WANT the other detached-task signalling tests audited for the same pattern SO THAT the same race does not reappear elsewhere.

## Acceptance criteria (EARS)

- WHEN the investigation completes THE SYSTEM SHALL record, in the PR description, a failing event history (captured or deterministically forced). It SHALL show the order of: first read completion, any `WorkflowTaskTimedOut`, backoff `TimerStarted`, server-time advance by the test, `WorkflowExecutionSignaled` (abandon), `TimerFired`, and the second `ActivityTaskScheduled` for `get_pr_state`.
- WHEN the investigation completes THE SYSTEM SHALL state in the PR whether a real abandon during the backoff in production can lead to one more read, supported by that history and by the SDK's activation job ordering (`temporalio/worker/_workflow_instance.py`, signal job set applied before resolutions).
- WHEN a deterministic reproduction test that forces the failing interleaving is run against the code before the correction THE SYSTEM SHALL fail it. Run after the correction, it SHALL pass. With the correction reverted, it SHALL fail again.
- WHILE `test_abandon_during_a_final_read_backoff_wakes_at_once` runs THE SYSTEM SHALL keep the assertions `run.failure is None`, `len(run.post) == 1`, `run.result.watch_end == "abandoned-unverified"` and `"release" in ops` unchanged.
- WHILE the corrected test runs THE SYSTEM SHALL deliver the abandon signal only after the backoff `TimerStarted` event is in history and before that timer can fire. Server time SHALL NOT be able to advance between the test's 30 s advance and the signal being recorded.
- IF the history shows the abandon recorded in history before the backoff `TimerFired` while a second read is still scheduled THEN THE SYSTEM SHALL treat it as a workflow defect in `_wait_unless_abandoned` / `_final_pr_read`. The fix SHALL be made there, with replay-safety treatment (a `workflow.patched` gate or proof that command order is unchanged, plus a replay test over a committed history).
- WHEN the change is proposed THE SYSTEM SHALL attach a repeated-run record of the D9 backoff test, at least 200 runs with the environment stated (OS, CPU count, load, Python and `temporalio` versions, commit), showing no failure.
- WHEN the audit of other tests completes THE SYSTEM SHALL list every test that signals or cancels from a detached task or from an activity callback while `handle.result()` auto-skips time. For each one it SHALL give a verdict (affected or not, and why), and it SHALL fix each affected one the same way.
- IF any change raises a timeout, adds retries or reruns, skips, xfails, quarantines, deletes the test, or loosens an assertion THEN THE SYSTEM SHALL be considered non-compliant with this proposal.

## Out of scope

- The `tests` job time limit and any CI timeout change.
- #1163 (`test_b4_update_outage_e2e.py`) and #783 (`test_execution_request_resume.py`), tracked separately.
- Any change to `FINAL_READ_ATTEMPTS`, `FINAL_READ_BACKOFF` or merge-watch semantics, unless the history proves a workflow defect (see the IF criterion above).
- Upgrading `temporalio` or the time-skipping test server.

## Open questions

- The mechanism has not been observed in a history yet; the code reading points to the test. The investigator could not run the suite (no pytest in the investigation sandbox). The implementer must confirm it first (task 1). If the history contradicts the hypothesis, design.md's "workflow-defect branch" applies instead.
- Whether the `Expired workflow task` warnings also occur in passing runs is unknown. The deterministic reproduction should log them either way. They likely explain why the backoff timer starts about 30 s late (150 s spacing = 30 s + 120 s). They are a symptom of time advancing while a workflow task is in flight, not the defect itself.
- Whether the failure rate depends on runner load is not established. The hypothesis predicts that it does, because the race window is the real time between `env.sleep` returning and the signal RPC reaching the server.
