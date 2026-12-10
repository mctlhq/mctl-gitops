# Design: issue-1162-fix-devloop-a-cancelled-request-after-th

## Current state

Approve path (`internal/api/handlers_dev_loop.go`):

- `ApproveDevLoopWorkflow` (POST `/api/v1/agents/dev-loop/{workflow_id}/approve`) calls
  `decideDevLoopApproval(w, r, user, workflowID, reason, auditParams, bind)`. That resolves the
  workflow to its one open `we_` execution (`WorkItems.OpenExecutionsOfEngineRun(ctx, workitems.EngineTemporal, workflowID)`),
  reads the newest `mctl-agents-approve` grant (`devLoopApprovalKind`, `handlers_action_approvals.go:92`) and:
  - `pending`: when `mayDecideDevLoop(r)` (decide page or break-glass) it runs `guardDecision` and
    `WorkItems.DecideActionApproval(...)`, i.e. the decision is committed to Postgres here;
  - `approved`: returns the grant id as is (after `bindingMatches(bind, &newest, newest.DecidedContextDigest)`),
    so an API retry re-sends the signal without deciding again; this is the path used for the 2026-11-22 manual recovery;
  - other states: typed 409 refusals (`closedApprovalCodes`).
- It then runs `h.opts.TemporalClient.SignalApprove(r.Context(), workflowID, payload)` (line ~639) with
  payload `{"approval_ref": ref, "reason": ...}`. The signal is bound only by the request context. On error it
  audits `dev-loop-approve` `failed` and answers 404/503/502; the decision is not rolled back.
- `temporalclient.(*Client).SignalApprove` (`internal/temporalclient/client.go:277`) calls
  `SignalWorkflow(ctx, workflowID, "", ApproveSignalName, arg)`: the empty run id targets the latest run.
  `SignalAbandon` (line 295) already takes a run id.

Abandon path: `AbandonDevLoopWorkflow` describes the execution with a bounded context
(`devLoopDescribeTimeout` = 10s) and then calls `SignalAbandon(r.Context(), workflowID, exec.RunID, payload)`;
the comment above it says it is intentionally bound to the request context "as SignalApprove is", to be changed together.

Decide page (`internal/api/handlers_devloop_decide.go`):

- `handleDevLoopDecideCallback` reads the grant via the in-process GET approval handler, checks the link binding
  against `got.Context.Digest` (the live decision context) and then refuses any non-pending grant:
  `d.failed(w, 409, "This approval is already "+state+"; there is nothing left to decide.")` (line ~619). `failed`
  renders the title "Could not decide".
- `handleDevLoopDecideConfirm` consumes the one-time challenge (`c.phase = decideUsed`) and for `approve` calls
  `ApproveDevLoopWorkflow` in-process via `callAs(r.WithContext(withDecidePage(r.Context())), ...)`. `callAs`
  builds the inner request from `r.Context()`, so the browser's cancellation reaches `SignalApprove`. That is the
  observed failure: decision at 22:44:26.514, signal `context canceled` 35 ms later.

Grant model (`internal/workitems/action_approvals.go`): states `pending -> approved | denied`, `approved -> consumed`
(CAS in `ConsumeActionApproval`, called by the worker through POST `/api/v1/action-approvals/{id}/consume`).
`expired` is lazy: an approved grant past `expires_at` reads as expired and cannot be consumed; `fresh_until` bounds a
decision's freshness. Schema changes are applied in code with `ALTER TABLE action_approval_requests ADD COLUMN IF NOT EXISTS ...`
(e.g. `fresh_until`, line ~190). `ActionApprovalFilter` has `State`, `ExecutionID`, `ActionKind`, `RequestedBy`, `Limit`.

Existing background patterns:

- `ReconcileOrphanedExecutions` (`internal/api/execution_orphan_reconciler.go`) is a ticker-driven sweeper wired in
  `cmd/api/main.go` (~line 1245) under `rootCtx`, with a per-pass `context.WithTimeout(rootCtx, time.Minute)`, a
  keyset-paged candidate query (`workitems.OpenExecutionsWithQueuedRequests`, `internal/workitems/orphans.go`), and
  fail-closed Temporal reads. `parseTemporalRef` splits `<wf>#run_<id>` into a pinned run; mctl-agents writes that
  per-run engine ref (comment in `handlers_dev_loop.go` near `restartIfAbandoned`).
- Detached contexts already used: `ReleaseWindowOptions.settleContext` (`handlers_release_window_execute.go`, #1156),
  `handlers_deploy_apply.go:671`, `handlers_submit_execution.go:168`, `audit/postgres.go:175`.
- Prometheus metrics are registered in package `api` (`ready.go`: `prometheus.NewGaugeVec` + `MustRegister`), with a
  cardinality test (`metrics_cardinality_test.go`).
- `DevLoopClient` interface: `internal/api/interfaces.go:130`.

Deployed state checked:

- `mctl_get_service_config(team=admins, service=mctl-api)`: error "service not found: admins/mctl-api". mctl-api is not a catalogue service under that name, so its deployed config (replicas, env) was not observed.
- `$MCTL_GITOPS_ROOT/services/*/`: no `mctl-api/values.yaml` under `admins`, `karabu`, `labs`, `namax66`, `redloop`; mctl-api's deployment values were not found there.
- `helm/values.yaml` in the clone: `replicaCount: 1`. This is a chart default, not evidence of the deployed count; the issue names one pod (`mctl-api-6c5df5d5bf-xkwnk`), which does not prove a single replica either.
- `platform-gitops/infra-components/observability/vm-rules/mctl-api-alerts.yaml` exists in the mctl-gitops checkout; the alert belongs there (separate gitops PR).
- A previous proposal for this issue exists in `agents-state/mctl-api/proposals/issue-1162-.../` (status `proposed`, 2026-11-23). This proposal is a fresh revision grounded in the current clone; it keeps that revision's run pinning and fail-closed rules but replaces its separate lease table with a CAS on the grant row.

## Proposed solution

### 1. Detach the signals (approve and abandon)

Add to `handlers_dev_loop.go`:

```go
const devLoopSignalTimeout = 15 * time.Second

// devLoopSignalContext bounds a DevLoop signal on its own deadline, detached
// from the request: once a decision is recorded, a client that goes away must
// not cancel its delivery (mctl-api#1162, same class as #1156).
func devLoopSignalContext(parent context.Context) (context.Context, context.CancelFunc) {
    return context.WithTimeout(context.WithoutCancel(parent), devLoopSignalTimeout)
}
```

Use it for `SignalApprove` in `ApproveDevLoopWorkflow` and for `SignalAbandon` in `AbandonDevLoopWorkflow` (and update
the comment that ties the two). Values (trace, user) carry over; cancellation does not. The handler stays synchronous:
no goroutine outlives the request beyond the 15s bound. The 502/503 error bodies for the grant path add
"the approval is recorded; delivery will be retried" so the page and the API do not suggest the decision failed. Since the
decide page goes through `callAs`, this one change also fixes the page.

### 2. One delivery function, run-pinned when possible

Add `SignalApproveToRun(ctx, workflowID, runID string, payload map[string]string) error` to `temporalclient.Client`
and the `DevLoopClient` interface; it rejects an empty `runID` and calls `SignalWorkflow(ctx, workflowID, runID, ApproveSignalName, payload)`.
A run-pinned signal to a closed run answers NotFound instead of reaching a successor run (same fence `SignalAbandon` relies on).

New file `internal/api/devloop_approval_delivery.go`:

```go
// deliverDevLoopApproval sends the approve signal for an approved grant of exec.
func (h *Handlers) deliverDevLoopApproval(ctx context.Context, exec workitems.Execution, grant workitems.ActionApprovalRequest) deliveryOutcome
```

- `wf, runID, pinned := parseTemporalRef(exec.EngineRef)`;
- pinned: `SignalApproveToRun(ctx, wf, runID, {"approval_ref": grant.ID, "reason": grant.Reason})`; NotFound -> `run_closed`;
- not pinned: outcome `unpinned`, no signal (the sweeper and page never guess the run).

`ApproveDevLoopWorkflow` uses the pinned call when the execution it resolved has a pinned ref (it already holds `exec`
inside `decideDevLoopApproval`; return it alongside `ref`), and keeps today's unpinned `SignalApprove` for unpinned
refs and the legacy no-grant payload, so existing API behaviour is unchanged for those.

### 3. Redelivery sweeper (cross-replica, idempotent)

Store (`internal/workitems`, new file `approval_delivery.go`):

- Schema, added to the in-code DDL beside `fresh_until`:
  `ALTER TABLE action_approval_requests ADD COLUMN IF NOT EXISTS delivery_attempted_at TIMESTAMPTZ;`
  `ALTER TABLE action_approval_requests ADD COLUMN IF NOT EXISTS delivery_attempts INT NOT NULL DEFAULT 0;`
  plus a partial index `ON action_approval_requests (decided_at, id) WHERE state = 'approved'` if the existing indexes do not cover it.
- `UndeliveredDevLoopApprovals(ctx, kind string, decidedBefore time.Time, limit int, after *Cursor) ([]UndeliveredApproval, error)`:
  joins `action_approval_requests` (stored state `approved`, `expires_at > now()`, `fresh_until IS NULL OR fresh_until > now()`,
  `decided_at <= decidedBefore`, `action_kind = kind`) with its `work_item_executions` row (engine `temporal`, open phase),
  keyset-ordered by `(decided_at, id)`. Returns the grant and the execution.
- `CountUndeliveredDevLoopApprovals(ctx, kind, decidedBefore)` with the same predicate, for the gauge.
- `ClaimApprovalDelivery(ctx, id string, backoff time.Duration, maxAttempts int) (claimed bool, attempt int, err error)`:
  one `UPDATE ... SET delivery_attempted_at = now(), delivery_attempts = delivery_attempts + 1
  WHERE id = $1 AND state = 'approved' AND delivery_attempts < $3
  AND (delivery_attempted_at IS NULL OR delivery_attempted_at < now() - $2::interval) RETURNING delivery_attempts`.
  Database time and a single CAS give one sender per grant per backoff window across replicas, with no lease table.
  `claimed=false` means another replica sent recently, the grant moved on, or attempts are exhausted.

Sweeper (`internal/api/devloop_approval_redeliver.go`), modelled on `ReconcileOrphanedExecutions`:

```go
func RedeliverDevLoopApprovals(ctx context.Context, h *Handlers, now time.Time) redeliverResult
```

Per pass: refresh the gauge from the count query; page candidates (`decidedBefore = now - 2m`, batch 20); for each,
`ClaimApprovalDelivery(backoff 5m, max 10)`; if claimed, describe the pinned run with `DescribeDevLoopRun` under a 5s
bound (fail closed: an error skips, `Running` proceeds, closed -> `run_closed`), then `deliverDevLoopApproval` under
`devLoopSignalTimeout`. Each attempt writes an audit entry `dev-loop-approve-redeliver` (service actor
`auth.NewServiceUser()`, parameters `approval_ref`, `execution_id`, `run_id`, `attempt`) and a structured log with
`workflow_id`. The claim is taken before the signal, so a crash after claim just delays the next try by one backoff.

Exactly-once semantics: the worker refuses an `approval_ref` it has already exercised and `ConsumeActionApproval` is a
CAS, so a duplicate signal (sweeper plus a manual retry, or an ambiguous timeout) is harmless; once consumed the grant
leaves the candidate set, and within the backoff window the CAS refuses a second send. That is what the acceptance test
"delivers once, second pass is a no-op" checks.

Wiring in `cmd/api/main.go`: when `workItemsStore != nil && devLoopClient != nil` and
`DEVLOOP_APPROVAL_REDELIVER` is not `off`, start a ticker (interval 1m) under `rootCtx`, each pass bounded by
`context.WithTimeout(rootCtx, time.Minute)`. Switch values: `off`, `observe` (count, log candidates, update the gauge,
claim nothing, signal nothing), `on`. Default `observe` for the first release; `on` after reviewing what observe reports
(in particular the `unpinned` count). Restart recovery follows from the design: candidates come from Postgres only.

### 4. Decide page: no dead end

`handleDevLoopDecideCallback`: when `got.Approval.State == approved`, compare the link binding with
`approval.decided_context_digest` (not the live digest) and the content digest, then render title
"Approved, delivery not confirmed" with lines naming the DevLoop and approval and a "Retry delivery" form; the challenge
stores `action = redeliver`. `consumed`, `in_flight`, `executed` render "Already delivered" (informational, no action);
`denied` / `expired` keep the refusal text.

`handleDevLoopDecideConfirm`: accept `decision=redeliver` only for a challenge whose stored action is `redeliver`.
After the existing one-time, browser and CSRF checks and `signedInAdmin`, re-read the newest grant and execution; if it is
still the bound grant in state `approved`, call `deliverDevLoopApproval` with `devLoopSignalContext` (no decision code is
reached; `DecideActionApproval` is never called). Success renders "Delivery sent. The DevLoop consumes the approval
shortly." (signal accepted, not "implemented"). An `unpinned` execution renders that the delivery must be done with
`mctl_approve_dev_loop`. Audited as `dev-loop-decide-page` with message `redeliver`.

### 5. Visibility

In package `api`, register:

- `mctl_devloop_approval_undelivered` (Gauge): from `CountUndeliveredDevLoopApprovals(decidedBefore = now - 5m)`; not
  reset on a failed count; failures increment `mctl_devloop_approval_undelivered_scan_errors_total`.
- `mctl_devloop_approval_redeliveries_total{outcome}` (CounterVec) with the fixed set
  `signalled|run_closed|unpinned|signal_failed|claim_lost|exhausted`; added to `metrics_cardinality_test.go`.

Alert (separate mctl-gitops PR): `MctlApiDevLoopApprovalUndelivered` in
`platform-gitops/infra-components/observability/vm-rules/mctl-api-alerts.yaml`,
`mctl_devloop_approval_undelivered > 0 for 10m`, with its rule test.

## Alternatives

- Detach only: fixes the observed client-cancel case, but a pod crash or Temporal outage between decision and signal
  still strands the grant with no recovery. Kept as step 1, not as the whole fix.
- Separate delivery lease table (previous revision of this proposal): gives fencing tokens and per-attempt history, but
  adds a table, settle logic and lease expiry handling for a problem the CAS on the grant row already serialises, since
  duplicates are harmless downstream. Dropped for the smaller column CAS; the audit log holds attempt history.
- Worker-side polling in mctl-agents (the worker reads its grant state while parked): equally valid and independent of
  mctl-api replicas, but needs a cross-repo release and does not fix the decide page dead end. Left as a possible follow-up.
- Signal before recording the decision, or roll back the decision on failure: the signal may have been delivered even
  when the call reports an error (ambiguous timeout), so rollback would contradict reality; signalling first would let a
  workflow act on an approval that was never recorded. Rejected.
- Signal the latest run for unpinned refs: could deliver a grant to a successor run nobody approved for. Rejected; such
  executions are counted and left to the manual path.

## Platform impact

- Migration: two nullable/defaulted columns on `action_approval_requests` (and possibly one partial index), applied by
  the existing in-code `ADD COLUMN IF NOT EXISTS` DDL; backward compatible, older binaries ignore them.
- API: no route change. Error messages of the approve route on signal failure gain a sentence; status codes unchanged.
  `DevLoopClient` gains `SignalApproveToRun`; all fakes in tests must implement it.
- Load: one count query and at most one page of 20 candidates per minute per replica; Temporal calls only for
  undelivered grants (normally zero).
- Risks and mitigations:
  - Duplicate signals across replicas or with a manual retry: harmless (worker refuses an exercised grant; consume is a
    CAS); the claim CAS bounds them to one per 5 minutes per grant.
  - Delivering to the wrong run: only run-pinned refs are signalled automatically; NotFound on a closed run is terminal.
  - Detached signal outliving the request: bounded to 15s; graceful shutdown waits for in-flight handlers.
  - Rollout surprise: sweeper starts in `observe`; `off` disables it without a redeploy of other behaviour.
- Mctl-agents: no change required; it already treats the signal as idempotent per grant.

## Open questions

- Whether every live DevLoop execution has a run-pinned engine ref; executions from execution requests
  (`<wf>#<xr_id>`) may not. Observe mode reports the `unpinned` count before `on` is enabled.
- Whether "Retry delivery" should be limited to the original decider (`DecidedByPrincipalID`) instead of any freshly
  signed-in admin. The proposal allows any admin, matching what `mctl_approve_dev_loop` allows for an approved grant.
- mctl-api's deployed replica count and env were not observable (service config lookup returned not found, no values
  file under `services/`). The design is safe for any replica count.
- Alert threshold and route (`> 0 for 10m`) to be confirmed by the observability owners.
