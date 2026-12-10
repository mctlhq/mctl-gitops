# Deliver DevLoop approve and abandon signals reliably after the decision is recorded

## Context

The DevLoop decide page records a human approval (`decideDevLoopApproval` in
`internal/api/handlers_dev_loop.go` moves the `mctl-agents-approve` grant from
`pending` to `approved`) and then sends the Temporal `approve` signal with
`h.opts.TemporalClient.SignalApprove(r.Context(), ...)`. When the request
context is cancelled between the two steps (client disconnect, aborted
redirect, pod shutdown), the grant stays `approved`, the signal never arrives,
the workflow stays parked on the approval, and nothing retries. Reopening the
decide link answers "This approval is already approved; there is nothing left
to decide." (`handleDevLoopDecideCallback`, `internal/api/handlers_devloop_decide.go`),
a dead end. This happened on 2026-11-22 for `dev-loop-mctlhq-.github-41` and
was recovered by hand with `mctl_approve_dev_loop`. The abandon handler
(`AbandonDevLoopWorkflow`) sends its signal on the request context too.

An approved grant that has not been consumed is an unfinished delivery. This
proposal detaches both signals from the request, adds a cross-replica,
idempotent redelivery sweeper for approved-but-unconsumed DevLoop grants,
replaces the dead end on the decide page with a delivery-only retry, and makes
the partial state visible as a metric and alert. It is the same class of fix
as #1156 (release window settle context, `settleContext` in
`internal/api/handlers_release_window_execute.go`).

## User stories

- AS a platform owner approving a DevLoop on the decide page I WANT my recorded approval to reach the workflow even if my browser drops the request SO THAT the loop proceeds without manual Temporal surgery.
- AS a platform owner reopening a decide link for an approval that was recorded but not delivered I WANT to see that state and retry the delivery SO THAT I am not stuck at "Could not decide".
- AS an operator I WANT a metric and alert for approved DevLoop grants that stay unconsumed SO THAT a stalled loop is noticed within minutes, with its workflow id in the logs.
- AS an operator abandoning a DevLoop I WANT the abandon signal to complete even if my client disconnects SO THAT an abandon I issued is not silently dropped.

## Acceptance criteria (EARS)

Detach

- WHEN `ApproveDevLoopWorkflow` has obtained a grant reference or legacy payload to signal THE SYSTEM SHALL send the approve signal on a context derived with `context.WithoutCancel` from the request context and bounded by its own deadline (`devLoopSignalTimeout`, default 15s).
- WHEN `AbandonDevLoopWorkflow` sends the abandon signal THE SYSTEM SHALL use the same detached, bounded signal context, keeping its run-pinned semantics and its existing NotFound and 409 handling.
- IF the request context is cancelled after the decision is recorded and before or during the signal THEN THE SYSTEM SHALL still complete the signal and record the `dev-loop-approve` audit entry with its true outcome.
- IF the detached signal fails or times out THEN THE SYSTEM SHALL keep today's error mapping (404 for NotFound, 503 for Temporal unavailable, 502 otherwise) and SHALL state in the response that the decision is recorded and delivery will be retried.

Redelivery sweeper

- WHILE redelivery is enabled THE SYSTEM SHALL periodically select `mctl-agents-approve` grants in effective state `approved` (not expired, not past `fresh_until`) whose `decided_at` is older than a minimum age (default 2 minutes) and whose execution is open with engine `temporal`.
- WHEN a candidate's execution engine ref pins a run (`<workflow_id>#run_<run_id>`) and that run is `Running` THE SYSTEM SHALL send the approve signal with payload `{"approval_ref": <grant id>, "reason": <stored reason>}` to exactly that run.
- IF a candidate's engine ref does not pin a run THEN THE SYSTEM SHALL NOT signal it, SHALL log it with `workflow_id`, `execution_id` and `approval_ref`, and SHALL count it under outcome `unpinned`.
- IF the pinned run is closed or not found THEN THE SYSTEM SHALL NOT signal any other run of the workflow id and SHALL count the candidate under outcome `run_closed`.
- WHILE several replicas run the sweeper THE SYSTEM SHALL let at most one of them attempt delivery of a given grant per backoff window, enforced by a compare-and-set on the grant row using database time.
- WHEN a grant has been delivered and the worker has consumed it THE SYSTEM SHALL no longer select it, so a second pass performs no signal.
- IF a grant has reached the maximum number of automatic delivery attempts (default 10) THEN THE SYSTEM SHALL stop retrying it automatically and SHALL keep reporting it in the undelivered metric.
- IF the grant store or Temporal cannot be read THEN THE SYSTEM SHALL skip the affected candidates for this pass and SHALL NOT treat the failure as delivered or closed.
- WHEN the pod that recorded the decision is gone THE SYSTEM SHALL still redeliver from any other replica, because candidates come only from the database.

Decide page

- WHEN the decide page callback reads a newest grant in state `approved` with a matching approval reference and content digest THE SYSTEM SHALL render "Approved, delivery not confirmed" with a "Retry delivery" action instead of "Could not decide".
- WHEN the signed-in admin confirms "Retry delivery" THE SYSTEM SHALL re-read the grant, and only if it is still the newest grant and still `approved` SHALL re-send the signal through the same delivery path as the sweeper; it SHALL NOT decide any grant.
- IF the grant became `consumed`, `in_flight` or `executed` THEN THE SYSTEM SHALL render that the approval was already delivered; IF it is `denied` or `expired` THEN THE SYSTEM SHALL render that nothing can be delivered.

Visibility

- THE SYSTEM SHALL export a gauge `mctl_devloop_approval_undelivered` equal to the count of approved, unexpired, unconsumed DevLoop grants decided more than 5 minutes ago, computed by a dedicated count query.
- IF that count query fails THEN THE SYSTEM SHALL leave the previous gauge value and increment `mctl_devloop_approval_undelivered_scan_errors_total`.
- THE SYSTEM SHALL export `mctl_devloop_approval_redeliveries_total{outcome}` with a fixed outcome set (`signalled`, `run_closed`, `unpinned`, `signal_failed`, `claim_lost`, `exhausted`) and no workflow or grant id labels.
- WHEN the sweeper sees an undelivered grant THE SYSTEM SHALL log `workflow_id`, `run_id`, `execution_id`, `approval_ref`, decision age and attempt number.

## Out of scope

- Durable redelivery of the abandon signal: an abandon has no stored intent (no grant row) and the caller already receives a 502 it can repeat; only the detach applies to abandon.
- Changes in mctl-agents (worker-side polling or grant consumption logic).
- Redelivery for executions whose engine ref does not pin a run; they are surfaced, not guessed.
- Changing who may decide a DevLoop approval (decide page only, mctl-api#571 rules unchanged).
- Rolling back a recorded decision on signal failure.

## Open questions

- Do all live DevLoop executions on the current mctl-agents release persist a run-pinned engine ref (`#run_`)? `handlers_dev_loop.go` documents this as the mctl-agents behaviour, but executions dispatched from an execution request (`<workflow_id>#<request_id>`) may not be pinned; those stay manual (counted as `unpinned`). The observe mode in task 7 answers this before sending is enabled.
- Who may use "Retry delivery" on the page: any freshly signed-in human admin (as `mctl_approve_dev_loop` allows today for an approved grant) or only the original decider? This proposal allows any admin who passes the page's sign-in, since the retry decides nothing; tighten if the reviewer prefers.
- Alert threshold: proposed `> 0 for 10m`. Confirm the routing in mctl-gitops.
- Deployed replica count of mctl-api could not be observed (see design.md); the design does not depend on it.
