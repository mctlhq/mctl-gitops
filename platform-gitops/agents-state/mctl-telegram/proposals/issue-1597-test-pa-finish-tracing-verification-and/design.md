# Design: issue-1597-test-pa-finish-tracing-verification-and

## Current state

The clone is `main` at `1b3f359`, the commit the issue's evidence was taken on.

### Span emission (`internal/pa/spans.go`)

- Every span is retroactive and is built in `runSpans.emitWith`. `runSpans` is nil when
  `RunLoopConfig.Tracer` is nil (`newRunSpans`), and every method is a no-op on nil.
- `runSpans.finish(job, stored, attempt, created, claimedAt, end, terminal, outcome, reason)` emits
  `pa.attempt` when `attempt > 0`, and emits `pa.job` when `terminal`. The parent comes from
  `resolve(job, stored)`: the stored context if it parses, otherwise the claim state this process kept in
  `runs`. The attempt is `partial` unless this process holds the claim for that attempt or the caller
  passes `claimedAt`.
- Callers of `finish`, through `spanFinish` / `spanRelease`:
  - `serveClaim` notice loop (`runloop.go:675-683`): every `jobs.NoticeRunFailed` notice is treated as a
    lease expiry. It calls `spanFinish(n.JobID, n.TraceContext, 0, ...)` with attempt 0, so no
    `pa.attempt` is recorded (E9). The same notice kind is also produced by `backoffPAJob`
    (`pa_jobs.go:492`), so a claim-failure cancellation is labelled `lease_expired` in the span, in
    `timer.ended` and in `recordFailure` (E11).
  - `serveReply` after `FailPAJob` (`:986`) and after `FinishPAJob` (`:1072`). These are correct per the
    issue's evidence.
  - `release` (`:1153-1181`): `ReleasePAClaim` returns a nil notice both for "requeued" and for "cancelled
    quietly because a newer job is queued" (`pa_jobs.go:905-929`). The quiet cancel is therefore recorded
    as a non-terminal `released` attempt with no `pa.job` (E5).
  - `endRun` (`:1428-1436`): on `jobs.ErrGone` it calls `spanFinish(ref.JobID, "", ...)` with an empty
    stored context. On a process with no local claim state, `resolve` finds nothing and no span is
    recorded (E6).
- `RecordToolResult` (`:1230-1243`) and the draft refresh `loop.typing.check` (`:340-347`) call
  `droppedNotice`, but they never call `endRun`. A gate cancellation found there records nothing on any
  process (E7, E8).
- `toolAdmitted` / `toolDone` keep the tool start only in process memory (`spanRun.toolStart`). A result
  handled by another process records no `pa.tool.dispatch`, and `RecordMCPCall` then has no parent (E10).
- `AdmitToolCall` (`:1347-1357`) records a store refusal as `pa.tool.dispatch` with result `denied`, but
  passes `errored=false`. The span status is unset (V1(b)). `toolDone` marks every result except `ok` and
  `approval_pending` as Error.
- On the worker, `internal/agentworker/paspans.go` `spanStage` marks every result except `ok` as Error,
  including `approval_pending`. The server marks `approval_pending` as not Error. The two sides disagree
  (V2).

### Terminal writers in the store

Every statement in `internal/db` that sets `pa_jobs.status` to a terminal value:

| # | Statement | Function | Transaction owner | Span today |
|---|---|---|---|---|
| W1 | `UPDATE pa_jobs SET status=cancelled ... status IN (...)` | `cancelPAJobs` (`pa_jobs.go:237`), called from `ClosePAConversations` (`pa_convo.go:315`, `/new`), `ForgetPAConversations` (`:347`, `/forget` and, via `WithdrawPAConsent` `:235`, consent withdrawal), `EnqueuePAJob` (`pa_jobs.go:221`, replacement) | the webhook update transaction (`webhook.go` `AcceptPAUpdate`) | none (E1-E3) |
| W2 | `UPDATE ... SET status=expired ... RETURNING id, principal, trace_context` | `ExpirePAJobs` (`:267`) | own | `pa.job` only (E9) |
| W3 | `UPDATE ... SET status=cancelled WHERE id` | `backoffPAJob` (`:491`) | own | `pa.job` as `lease_expired` (E11) |
| W4 | `UPDATE ... SET status=cancelled WHERE id` | `claimPicked` (`:604`, result `ClaimCancelled`) | own | none (E4) |
| W5 | `UPDATE ... SET status=cancelled WHERE id AND principal` | `cancelOne` via `runGate` (`:836-881`), reached from `RunningPAJob`, `AdmitPATurn`, `AdmitPAToolCall`, `RecordPAToolResult`, `FinishPAJob`, `FailPAJob` | own (`runGate` commits, then returns the gate error wrapping `ErrGone`) | only on the claiming process, only from the callers that reach `endRun` (E6-E8) |
| W6 | `UPDATE ... SET status=$next` with `next=cancelled` | `ReleasePAClaim` (`:930`) | own | terminal only when a notice is returned; the quiet cancel is missed (E5) |
| W7 | `UPDATE ... SET status=done` | `FinishPAJob` (`:1126`) | own | correct |
| W8 | `UPDATE ... SET status=cancelled` | `FailPAJob` (`:1163`) | own | correct |

These are not terminal transitions: `DELETE FROM pa_jobs WHERE principal` (`pa_account.go:113`, account
deletion) and `DELETE ... WHERE status IN ('done','cancelled','expired')` (`pa_convo.go:671`, sweep of rows
that are already terminal).

The webhook's `AfterCommit` (`internal/pa/webhook.go:190-193`) runs only after `AcceptPAUpdate` committed.
In `cmd/server/pa_wiring.go:288-300` it calls `loop.TypingAfter`, which already records `pa.update` from the
post-commit slot (`postcommit.go` `postCommitSlot.runTrace`). This is the existing pattern for "decided in
the transaction, emitted after the commit".

### Tests and helpers

- Span tests in `internal/pa/spans_test.go` (`TestSpans_RunWithToolTree`, `_NoToolAndUnsampled`,
  `_FailedRun`, `_ConcurrentWorkerIsolation`, `_ToolDispatchResultIsTheCall`,
  `_WorkerJobContextCarriesNoSpan`) and `internal/pa/trace_test.go` (`TestSpans_ControlBehaviourUnchanged`,
  `_LeaseExpiryParentage`, `_RetryAndFencedParentage`, `_FencedStepParentage`, and others) run on SQLite
  only.
- Per-test PostgreSQL helpers exist: `onDialects` / `newPostgresStore` (`internal/pa/outbox_probe_test.go`),
  `forEachDialect` (`internal/pa/dispatch_acceptance_test.go`), `forEachPAStore`
  (`cmd/server/pa_writes_test.go:295`), `emptyPostgresSchema` (`internal/db/pa_outbox_conversation_test.go:315`)
  with `MigrateCached`.
- `internal/telemetry/telemetry.go` has `Setup` (degrades to `disabled()` with one fixed warning), an
  unexported `build(cfg, exp, queue, batch, interval, timeout)`, and the drop processor in `drop.go`.
  `endpointURL` admits loopback, so an `httptest` blackhole collector is reachable.
- `cmd/server/main.go:158-165` and `cmd/agent-worker/main.go:122-127` pass a tracer only when
  `prov.Enabled()`. The guard is inline, so a test cannot call it without running `main`.

### Deployed state checked

- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: image tag `0.159.0`, `PA_ENABLED: "true"`,
  `PA_WRITES_ENABLED: "true"`. There is no `PA_TRACING_ENABLED` and no `otel` key, so tracing is off in
  production. `replicaCount` is not set explicitly; a comment at line 425 says "the current replicaCount of
  1".
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram-preview/values.yaml`: image tag `main-1b3f359`, the
  commit of this clone. `PA_ENABLED: "true"`, `PA_STREAMING_ENABLED: "true"`, no tracing setting. Every
  merge to `main` redeploys this preview, which is why the slicing below limits merges.
- `mctl_get_service_config(labs, mctl-telegram)`: `imageTag 0.159.0`, host `tg.mctl.ai`, `hasDatabase true`.
  This confirms the gitops read.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-telegram/proposals/issue-1582-feat-pa-complete-1566-phase-b-default-of/`:
  status `merged`. AC26, AC19, AC20 and AC30 were read from its `requirements.md`.
- Not observed: issue #1596 and its decision. No tool in this run reads GitHub issues. This is recorded
  under Open questions; it was not assumed absent.

Split replicas and restarts do not happen in production today (one replica). They do happen on every
rollout (Recreate restart) and will happen with a second replica, which is why P1-P3 matter before any
enablement.

## Proposed solution

### Decisions (the four the issue requires)

1. **Loss between commit and emission.** This proposal adopts the reading "one owner, never a duplicate, at
   most one exported, exactly one recorded while the process lives". Spans stay in process memory after the
   commit. No durable span outbox is added: one would put a tracing write inside PA transactions, which
   AC19 and AC30 forbid in spirit. Owner acceptance is required (Open questions), and AC26 stays FAIL until
   it is given.
2. **Outcome and failure reason per path.** Each path takes values from the existing closed sets
   (`spanOutcomes`, `jobs.FailureReasons()`) and is asserted literally by V16:

   | Path | Writer | `pa.job` outcome | `failure_reason` | `pa.attempt` |
   |---|---|---|---|---|
   | `/new` | W1 | `cancelled` | none | if the row was claimed |
   | `/forget` | W1 | `cancelled` | none | if claimed |
   | consent withdrawal | W1 | `cancelled` | none | if claimed |
   | replacement by a new conversation | W1 (queued only) | `cancelled` | none | no |
   | gate cancel while claiming (expiry, allowlist, consent, disabled) | W4 | `cancelled` | none | no (queued) |
   | gate cancel in a step (turn, tool admit, still-running, tool result, draft check, reply) | W5 | `cancelled` | none | yes |
   | quiet release (newer job queued) | W6 | `cancelled` | none | yes, outcome `cancelled` |
   | `ReleaseCancel` / release at cap | W6 | `cancelled` / `failed` (unchanged) | `claim_failed` (unchanged) | yes |
   | deterministic claim failure or cap while claiming | W3 | per #1596, default `failed` | `claim_failed` | no (queued) |
   | lease expiry | W2 | `lease_expired` | `lease_expired` | yes, `partial` off the claiming process |
   | reply | W7 | `replied` | none | yes |
   | worker-reported failure | W8 | `failed` | the worker reason | yes |

3. **Metrics.** Unchanged on E1-E8: no new `ObservePARunUnanswered` and no new `CountPAJobFailure` on those
   paths. The emission code added below touches spans only and never calls `runTimer` or `recordFailure`.
   The single intended metric change is E11, owned by #1596. There the `pa_job_failures` label for a
   claim-path cancellation and the unanswered outcome move from `lease_expired` to `claim_failed` /
   (#1596 outcome). That change is listed in the PR body as an intended AC30 exception.
4. **V14** is a pinned absence (see below). **V9 wording:** P1 in #1582 is amended from "observations are
   partial" to "a restart before the claim gives a complete attempt and observation; a restart after the
   claim gives a `partial` attempt with start equal to end and observation `partial/timer_missing`". The
   amendment text is part of the S4 PR body and of this proposal. **#1596:** if #1596 has merged before
   S3, S3 depends on it. Otherwise its change (a reason on `jobs.Notice`) ships as the first commit of S3,
   referenced with `Refs #1596`.

### Fix: a commit-bound "ended" record (S3)

New file `internal/pa/jobs/ended.go`:

```go
// Ended is one row a conditional terminal update affected, as the store saw it.
type Ended struct {
    JobID, Principal int64
    Attempt          int       // the row's attempts
    WasClaimed       bool      // status before the update was claimed
    TraceContext     string    // stored traceparent
    CreatedAt        time.Time
    Cause            EndCause  // closed enum, one per row of the decision-2 table
}

type EndedSink struct { mu sync.Mutex; staged map[int64]Ended; committed []Ended }

func WithEndedSink(ctx context.Context) context.Context
func EndedSinkFrom(ctx context.Context) *EndedSink   // nil when absent
func (s *EndedSink) Stage(e ...Ended)               // in a caller-owned tx
func (s *EndedSink) Committed(e ...Ended)           // after the store's own Commit returned nil
func (s *EndedSink) PromoteStaged()                 // caller-owned tx committed
func (s *EndedSink) ResetStaged()                   // start of each tx attempt
func (s *EndedSink) Drain() []Ended
```

Rules:

- **Only with tracing on.** The sink is installed only by `RunLoop` and only when `l.spans != nil`. The
  installers are `RunLoop.withEnded(ctx)` at the top of `serveClaim`, `serveTurn`, `serveReply`,
  `AdmitToolCall`, `StillRunning`, `RecordToolResult` and `typing.check`, plus a new
  `RunLoop.PrepareUpdate(ctx)` wired as a new optional `WebhookConfig.Prepare` in
  `cmd/server/pa_wiring.go`. With no sink, every store statement is byte-identical to today's. This keeps
  V6 ("never reads the stored context for a span") and AC30 provable by a test that compares the executed
  SQL with tracing off against a recorded baseline.
- **Store side (`internal/db/pa_jobs.go`).** When `EndedSinkFrom(ctx) != nil`:
  - W1 `cancelPAJobs` runs one `UPDATE ... WHERE principal = $ AND status = $s RETURNING id, attempts,
    trace_context, created_at_ms` per status. The per-status form is what gives `WasClaimed`, because
    `RETURNING` shows only new values. It then calls `Stage`. The caller passes a cause:
    `ClosePAConversations` gives `EndClosed`, `ForgetPAConversations` gives `EndForgotten`,
    `WithdrawPAConsent` gives `EndWithdrawn` (it calls `forget` with an internal cause), and `EnqueuePAJob`
    gives `EndReplaced`. `cancelPAJobs` gains an unexported cause parameter; its exported callers'
    signatures do not change.
  - W2 `ExpirePAJobs` adds `attempts, created_at_ms` to its existing `RETURNING` and calls `Committed`
    after `tx.Commit()`.
  - W3 `backoffPAJob`, W4 `claimPicked` and W6 `ReleasePAClaim` record the row they already hold (`j`) and
    call `Committed` after their commit. W6 records only when `next == StatusCancelled`, which covers both
    the quiet cancel and the notice cancel.
  - W5 `runGate` records `j` after `cancelOne` and calls `Committed` after its own `tx.Commit()`.
  - W7 and W8 are unchanged. Their callers already emit correctly from the returned row.
  - A statement that affected no row returns no `RETURNING` rows, or, for the `WHERE id` forms, is guarded
    by checking `RowsAffected() == 1` before recording. A rolled-back transaction never reaches `Committed`
    or `PromoteStaged`.
- **Webhook side.** `AcceptPAUpdate` may run the closure more than once on a retry, so the handler calls
  `ResetStaged` at the start of `HandleUpdate`. `Stage` is also keyed by job id. `RunLoop.TypingAfter`, which
  already runs only after the commit, calls `PromoteStaged` and then `emitEnded`.
- **Run-loop side (`internal/pa/spans.go`, `runloop.go`).** New `RunLoop.emitEnded(ctx)` drains the sink and
  calls a new `runSpans.ended(e jobs.Ended, end time.Time)`. `ended` maps `Cause` to outcome and reason
  through one table (`endedLabels`), resolves the parent from `e.TraceContext` (never from a request), and:
  - emits `pa.attempt` only when `e.WasClaimed`. It is complete if this process holds the claim for
    `e.Attempt`, `partial` with start = end otherwise;
  - emits `pa.job` with start `e.CreatedAt`;
  - then calls `forget(e.JobID)`.
- **Call sites that change:**
  - `serveClaim`: replace the `spanFinish` in the notice loop with `emitEnded` after `ClaimPAJob` returns.
    The `timer.ended` / `recordFailure` calls stay notice-driven so metrics do not move. With #1596, they
    read the new `Notice.Reason` instead of assuming lease expiry. `ClaimCancelled` (E4) is covered by the
    same `emitEnded`.
  - `release`: replace both `spanRelease` calls with `emitEnded`, passing the local `unissued` claim
    boundaries so the attempt stays `complete` (AC28 unchanged). A non-terminal requeue still emits
    `pa.attempt` `released` through the existing `finish(..., terminal=false, ...)`.
  - `endRun`: on `ErrGone`, `emitEnded` replaces `spanFinish(..., "", ...)`. `timer.ended` is kept as today.
  - `RecordToolResult` and `typing.check`: call `emitEnded` after the store call (E7, E8). No `timer` or
    `recordFailure` call is added (decision 3).
- **Ownership is structural.** Only a store function that executed the terminal statement and committed
  can put an `Ended` into the sink of the request that called it. A request that got `stale` never has one,
  so it cannot emit (V11, V13).

### Static owner check (V16b)

`internal/db/pa_jobs_owner_test.go` `TestPAJobStatusWritersHaveOwners` parses `internal/db/*.go` with
`go/ast` and finds every string literal containing `UPDATE pa_jobs SET status`. It fails unless the
enclosing function is in a literal owner table:

- the terminal owners W1-W8, each naming its emitting symbol;
- the non-terminal writers, for example the claim in `claimPicked` and the hold, each stated as
  non-terminal.

The table is also printed in the PR body, which is the issue's "list of every statement that sets a
terminal status".

### Pinned absence (V14, E10)

A `pa.tool.dispatch` needs the admission time, which is held only by the admitting process. Persisting it
would add a column and a write on the tool path, which is out of scope for a tracing-only change.
`TestSpans_NonClaimingStepAbsence` pins three facts:

- tool admitted on A and finished on B gives no `pa.tool.dispatch` and no `pa.mcp.call` on either process;
- a refused turn, tool or reply on a non-claiming process gives zero spans;
- `pa.attempt` and `pa.job` are still correct.

The runbook section of #1582 gains one sentence documenting this. Owner acceptance is recorded in the PR.

### Small production changes in S1/S2

- V1(b): `AdmitToolCall` passes `errored = (res == ResultDenied)` to `spans.step`. A `fenced` result stays
  not-Error, as today.
- V2: `internal/agentworker/paspans.go` `spanStage` sets Error only when `result` is not `ok` and not
  `approval_pending`. The worker side changes because the server side already encodes "awaiting a human is
  not a failure".
- V4/V7: export `telemetry.NewTestProvider(exp sdktrace.SpanExporter, dropped DropCounter, queue, batch
  int, interval, timeout time.Duration) *Provider`, a thin wrapper over `build`. It lives in a non-test
  file because it is used across packages, and it is documented as test-only.
- V6: extract `paTracer(prov *telemetry.Provider) trace.Tracer` into `cmd/server` and an equivalent into
  `cmd/agent-worker`, both containing the `Enabled()` guard, so the guard can be tested and mutated per
  binary.
- V8: new package `internal/telemetry/telemetrytest` with `Tracer(t) (trace.Tracer, *tracetest.SpanRecorder)`.
  It returns nil unless the test-only env `MCTL_TEST_PA_TRACER=record` is set. Test harnesses in
  `internal/pa` and `internal/agentworker` that build a `RunLoop` / `PAWorker` take their tracer from it.
  `TestRecordingSwitchRecords` fails when the switch is on and the recorder saw no span.

### Slicing and merges

The slices are delivered as three merges, so three preview redeploys:

- **PR A = S1 + S2.** V1-V8 and V15. Mostly tests, plus the four small changes above. V0 (S0) is a comment
  posted before PR A.
- **PR B = S3.** The `Ended` sink, the emission changes, #1596 if it has not merged, the owner check, and
  V10, V12, V16, V17 and V14. It is reviewed separately because it changes run-loop and store code.
- **PR C = S4.** V9, V11 and V13, test only, plus the P1 wording amendment.

Every PR uses `Refs #1597`, `Refs #1582` and `Refs #1566`, never a closing keyword, and lists the boxes
still open. Merge strategy is merge commits (`gh pr merge --merge`).

## Alternatives

- **Read the job row again after the error (`PAJobTraceContext`) in `endRun` and in the webhook
  AfterCommit.** This is smaller, but the read happens after the commit and is not bound to the statement
  that ended the row. A process that got `stale` could read the same row and emit too, which breaks "only
  the process whose update affected the row". It also needs an extra store read per cancellation. Dropped.
- **Change the store signatures to return `[]jobs.Ended`** (`ClosePAConversations`, `ForgetPAConversations`,
  `WithdrawPAConsent`, `ReleasePAClaim`, the gate errors). This is explicit, but it touches the
  `convo.Store` and `jobs.Store` interfaces and every fake that implements them, and it makes
  tracing-only data part of control-path return values on every call, tracing on or off. The context sink
  is installed only with tracing on. Dropped.
- **A durable span outbox written in the same transaction.** It would give a crash-safe "exactly one
  exported", but it adds a write to every PA transaction and changes accounting-adjacent tables, against
  AC19, AC30 and the non-goals. It is recorded as the fallback if decision 1 is not accepted.
- **Fix E10 by persisting the tool admission time on `pa_jobs`.** This needs a migration and a write on the
  tool path. Pinned absence is proposed instead (V14).

## Platform impact

- **Migrations:** none. No new column. `RETURNING` is already used on both dialects (`ExpirePAJobs`), and
  SQLite has supported it since 3.35.
- **Backward compatibility:** no wire, token, HTTP or metric change, except the E11 label change owned by
  #1596. The `jobs.Notice` struct gains a field, which is internal.
- **Tracing off (deployed state):** with no sink, the store executes exactly today's statements, and
  `RunLoop` installs nothing. Behaviour, SQL and metrics are unchanged. V6 and V7 prove it.
- **Tracing on (future):** each terminal path adds at most one more `RETURNING` row read inside an existing
  statement, plus up to two spans. With cancellation per status, `cancelPAJobs` runs up to 3 `UPDATE`s
  instead of 1, only when tracing is on and only on `/new`, `/forget` or withdrawal.
- **Risk: double emission.** A path could emit both through the sink and through an old `spanFinish`.
  Mitigation: the old calls are removed in the same commit, and V13 asserts unique span ids and exactly one
  `pa.job`.
- **Risk: control change through the refactor.** Mitigation: the V7 golden table runs against literal
  values before and after PR B. The emission code returns nothing and recovers from panics
  (`emitWith` already `recover`s).
- **Risk: test flakiness (V4 250 ms bound).** Mitigation: no sleeps. The blackhole is an `httptest`
  listener that never writes, and timing is compared against an in-test tracing-off baseline. Stability
  is checked with `-race -count=20`.
- **Deploy:** each of the three merges redeploys the preview (`labs/mctl-telegram-preview`, tracing off),
  and production is unaffected until a tagged release. That release also runs with tracing off.
