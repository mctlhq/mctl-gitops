# Design: issue-1566-feat-pa-end-to-end-tracing-and-stage-lat

This design supersedes `issue-1445-feat-pa-end-to-end-tracing-and-stage-lat` (status `rejected`)
and is re-pinned to mctl-telegram main `8074a2b`. It carries the #1445 design, including the
2026-11-27 review amendments, and changes it where #1524 or current code showed a defect. Each
change is marked "(new vs #1445)".

## Current state

### PA request path (server, `cmd/server` with `PA_ENABLED`)

1. **Webhook.** `internal/pa/webhook.go` checks the secret, method and size, runs the `ingress.go`
   filter and calls `AcceptPAUpdate` to dedup and apply the update in one transaction. Outcomes
   are counted in `mctl_pa_updates_total{outcome}`.
2. **Enqueue.** `RunLoop.EnqueueRun` (`internal/pa/runloop.go:378`) builds a
   `jobs.EnqueueRequest` and calls `Store.EnqueuePAJob` (`internal/db/pa_jobs.go`), which inserts
   `pa_jobs(principal, conversation_id, update_id, consent_version, status, created_at_ms,
   updated_at_ms)` inside the update's transaction. There is no correlation column.
   `migratePAJobs` (`pa_jobs.go:106`) applies `paJobsSchema` and then one
   `addColumnIfMissing(... "pa_updates", "handler_error" ...)`.
3. **Claim.** `RunLoop.serveClaim` (`runloop.go:602`) claims, gates, builds the context and mints
   the pa-job token (`localjwt.PAJob`). It calls `l.timer.claimed(j.ID, j.CreatedAt)` (`:696`) and
   writes `claimResponse` (`runloop.go:536`: job id, attempt, token, lease, tools, limits,
   fragments, `actions_hint`, `streaming`). Lease failure calls `recordFailure(...LeaseExpired)`.
   Backoff and cancel go through `release` (`:1067`, which calls `timer.drop`).
4. **Turn / tool / reply / draft.** `serveTurn` (`:847`, `timer.turn`), `serveReply` (`:870`,
   `timer.replied` at `:992`, `timer.drop` at `:915`), `serveDraft` (`:1022`), and the connector
   route `/api/pa/v1/jobs/tool` through `internal/pa/connector/execute.go` (`Executor.Execute`
   `:207`, `dispatchRecorded` `:271`, `refuse` `:311`) with the run-loop hooks `AdmitToolCall`
   (`:1234`, `timer.toolStart`/`drop`) and `StillRunning` (`:1265`, `timer.toolEnd`/`drop`).
   `stopRun` (`:1313`) also drops. Every route verifies the token with `RunLoop.verify` or
   `Authenticate`.
5. **Terminal transitions.** `FinishPAJob` (`pa_jobs.go:1028`), `FailPAJob` (`:1100`), cancel
   release, and `ExpirePAJobs` (`:243`, lease-expired jobs, returns `[]jobs.Notice`). All are
   conditional updates on the row.
6. **Outbox.** `internal/pa/outbox.go` `deliverItem` (`:201`) and `sendItem` (`:233`) send job
   rows and count `mctl_pa_outbox_total{outcome}`. `jobs.OutboxItem`
   (`internal/pa/jobs/outbox.go:329`) carries `JobID` but no creation time, although
   `pa_outbox.created_at_ms` exists in `internal/db/pa_outbox.go:49`. Delivery time is not
   measured.

### Worker (`internal/agentworker/parunner.go`)

`PAWorker.Run` (`:508`) loops `chat` (`:759`, turn POST, then `ChatPA`/`ChatPAStream`),
`callTool` (`:833`), and then `reply` (`:656`) or `reportAbandoned` (`:737`). The poll loop logs
`pa worker: job finished` with `job_id`, `attempt`, `outcome` and `reason` (`:491`/`:496`). There
are no durations and no trace id. `/metrics` comes from `cmd/agent-worker/health_server.go`,
which reuses `metrics.Registry`.

### Existing instrumentation

| Signal | Where | Gap |
|---|---|---|
| `mctl_pa_run_phase_seconds{phase=queue,model,tool,run,total}` | `internal/metrics/pa.go:38` (`PARunPhases`), buckets `0.25..300` (`:92`), fed by `internal/pa/timing.go` `runTimer` | In memory, one replica, replied runs only; `drop` discards failed, cancelled and fenced runs; no delivery phase; server-side "model" includes worker and network overhead |
| `pa run timing` log | `timing.go:181` | No `trace_id`; replied runs only |
| `mctl_pa_job_failures_total{reason}` | `RunLoop.recordFailure` (`runloop.go:1343`) | No duration |
| `pa worker: job finished` | `parunner.go:491/496` | No durations, no `trace_id` |
| OTel | `go.mod`: `go.opentelemetry.io/otel` and `otel/trace` v1.47.0 (API only); `internal/mcp/audit_span.go` writes attributes to an existing span | No SDK, no exporter, no provider |
| Log redaction | `internal/audit/redact.go` `sensitiveKeys` | Must be reviewed for every new key |

### What #1524 did and why it is not reused

#1524 (closed unmerged 2026-11-28, head `be22990`, +199/-12, 9 files) added the
`pa_jobs.trace_context` column, `jobs.Job.TraceContext`, `EnqueueRequest.TraceContext`,
`internal/pa/trace.go` (`newTraceParent`, `parseTraceParent`, `traceIDOf`), the claim
`trace_parent` field and `trace_id` on `pa run timing`. Its defects, which this design corrects:

- `serveClaim` returned `TraceParent: j.TraceContext`, the root context. The spec required an
  attempt-scoped parent (AC4).
- `newTraceParent` hard-coded flags `01`. Every job was marked sampled whatever the configuration
  (AC2).
- agy review P3: no test captured the `trace_id` attribute of `pa run timing` (AC22).
- Tasks 1 and 4-9 of #1445 (metrics, telemetry package, spans, worker, runbook) were not done,
  yet the run reported `outcome: complete`, `stop_reason: gates_passed`. Hence AC24 and the
  phase split in tasks.md.

The parsing and validation rules of `parseTraceParent` (55 characters, version `00`, lower-case
hex, non-zero ids) were sound and are restated here as requirements. The code is written fresh on
current main.

### Deployed state checked

- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram-preview/values.yaml`: image `main-8074a2b`
  (current main), `PA_ENABLED: "true"`, `PA_STREAMING_ENABLED: "true"`,
  `PA_EXTERNAL_TOOLS_ENABLED: "true"`, `PA_WRITES_ENABLED: "true"` (changed since #1445, which
  saw `"false"`), servers `alice,tg`. No `otel:` block and no `OTEL_*`/`PA_TRACING_*` env.
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa-preview/values.yaml`: `replicaCount: 1`, image
  `main-8074a2b`, `AGENT_PA_STREAMING: "true"`, `AGENT_PA_BASE_URL` pointing at the preview
  server service. No `otel:` block.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: production image `0.156.0`,
  `PA_ENABLED: "true"`, `PA_EXTERNAL_TOOLS_ENABLED: "false"`. A comment states the server runs at
  `replicaCount` 1. No `otel:` block.
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa/values.yaml`: `replicaCount: 1`, image
  `0.156.0`, `AGENT_PA_STREAMING: "true"`. No `otel:` block.
- Convention reference: `services/admins/mctl-support/values.yaml` (and the
  `mctl-agents-worker*` services) set the chart flag `otel.enabled: true`, which renders the OTLP
  endpoint to the in-cluster Collector and then to Tempo.
- `mctl_get_service_logs(labs, mctl-telegram-preview, since=72h, lines=30)`: startup lines
  (`pa bot enabled ... writes:true`, `replica identity replica_id=unknown`) and `pa state sweep`.
  No `pa run timing` line was among those 30 lines, which is not evidence either way.
- Not observable in this run: Tempo/Loki retention and RBAC for `labs`, and whether the worker's
  `/metrics` is scraped (see Open questions in requirements.md).
- mctl-gitops `.../proposals/issue-1445-.../.status.yaml`: `status: rejected`, `pr: #1524`,
  `notes: PR was closed without merging`. `.../issue-1446-.../.status.yaml`: `status: needs-triage`.

## Proposed solution

The design has four layers, delivered in two phases (tasks.md):
- Phase A (no new dependencies): correlation, metrics and logs.
- Phase B: the OTel SDK, spans and the runbook.

Phase A is useful alone. Phase B is inert until enabled.

### 1. Durable, server-generated correlation context (Phase A)

- **Column.** `pa_jobs.trace_context TEXT NOT NULL DEFAULT ''`, added in `migratePAJobs` with
  `addColumnIfMissing` after the `handler_error` step. It holds a W3C traceparent
  `00-<trace id>-<root span id>-<flags>`. `jobs.Job.TraceContext` and
  `jobs.EnqueueRequest.TraceContext` carry it. `scanPAJob` and the job select lists, including
  `ExpirePAJobs`, read it.
- **Generation.** `internal/pa/trace.go` `newRunContext(sampled bool) string` reads 24 bytes from
  `crypto/rand` (Go 1.26 `rand.Read` does not return an error). An all-zero id is regenerated.
  `RunLoop.EnqueueRun` calls it with `sampled = l.tracing.Enabled && l.tracing.Draw()`, where
  `Draw` is a ratio draw against `PA_TRACE_SAMPLE_RATIO` (default 1.0, range [0,1]). With
  tracing disabled the flag is always `00` (new vs #1445: #1524 hard-coded `01`). The context is
  generated even with tracing off, so logs always get a stable `trace_id`.
- **Parsing.** `parseRunContext(s) (runContext, bool)` accepts exactly 55 characters, version
  `00`, lower-case hex, non-zero trace and span ids, and flags `00` or `01`. It never panics.
- **Attempt span id (new vs #1524).** `attemptSpanID(traceID, rootSpanID, attempt)` returns the
  first 8 bytes of `SHA-256(traceID || rootSpanID || uint32be(attempt))`. If that is all-zero,
  the last byte is set to `01`. `serveClaim` returns `trace_parent = 00-<trace id>-<attempt span
  id>-<flags>`. The root context never leaves the server. A worker that ignores the field
  behaves as today.
- **Trust boundary.** No OTel propagator is installed: `otel.SetTextMapPropagator` is never
  called, and no `otelhttp` handler or transport is used. Run-loop handlers load the context only
  from the job row found by the verified `jobs.Ref`. The worker uses `trace_parent` only as the
  parent of its own spans. Its HTTP clients for the server, the AI gateway and (server-side) the
  MCP connector clients (`internal/pa/connector/mcpclient.go`) inject nothing.

### 2. Stage durations: extend, do not duplicate (Phase A)

- `mctl_pa_run_phase_seconds` keeps its semantics. It gains the phase `delivery`, added to
  `PARunPhases` and `pa.RunPhases()` (and to `TestPARunPhaseLabels`). It is observed in
  `deliverItem` for job-level `OutboxReply` rows that reach a terminal send outcome, measured from
  `created_at_ms`. `jobs.OutboxItem` gains `CreatedAt time.Time`, read by the existing outbox
  claim query. A zero `CreatedAt` means no observation.
- `runTimer.drop(job)` becomes `runTimer.ended(job, outcome)`. Unanswered outcomes feed
  `mctl_pa_run_unanswered_seconds{outcome}` with `outcome` in {`failed`, `cancelled`,
  `lease_expired`}. A fenced refusal (`AdmitToolCall`/`StillRunning`/`stopRun` on a superseded
  attempt) calls `timer.fenced(job)`, which only forgets local state and records no observation.
  The failure reason stays in `mctl_pa_job_failures_total{reason}`.
- `mctl_pa_run_observations_total{completeness,reason}`: the four valid label pairs below are
  pre-registered with `Add(0)`. Classification:
  - `complete/none`: every boundary was held locally or durably.
  - `partial/timer_missing`: no local `runTimer` entry. This covers both a restart and a claim by
    another replica.
  - `partial/unknown_created_at`: `created_at` is zero or later than the claim.
  - `missing/no_trace_context`: no parsable context.
- Dedup: the terminal observation is recorded only after a conditional terminal update that
  affected the row (`FinishPAJob`, `FailPAJob`, cancel release, and each job returned by
  `ExpirePAJobs`). A backoff release back to `queued` is not terminal. Duplicate webhook
  deliveries never reach enqueue (`AcceptPAUpdate`).
- Worker: `mctl_pa_worker_stage_seconds{stage,result}` with `stage` in {`model_call`,
  `tool_call`, `reply_post`} and `result` in {`ok`, `error`, `timeout`, `cancelled`, `denied`,
  `approval_pending`}. It is observed in `PAWorker.chat`, `callTool` and `reply`. Its help text
  says that it is the model call alone and differs from the server's `model` phase. The same run
  totals (`model_ms`, `tool_ms`, `model_calls`, `tool_calls`) go on `pa worker: job finished`,
  because a scrape gap can lose histogram samples (the #1446 concern). The log is the durable
  per-run record, and the histogram is a lower bound.
- All new histograms reuse the PA bucket set `0.25 .. 300` s. None has an id label.

### 3. Spans, default off (Phase B)

- **Package `internal/telemetry`.** `Setup(ctx, Config) (shutdown func(context.Context) error,
  err error)`. It installs an SDK `TracerProvider` only when `PA_TRACING_ENABLED=true` and
  `OTEL_EXPORTER_OTLP_ENDPOINT` is set, the variable the chart's `otel.enabled` renders. Otherwise
  it returns a no-op provider: no goroutine, no connection. Exporter: `otlptracehttp` with a short
  export timeout and no retry beyond it. Processor: `BatchSpanProcessor` with a bounded queue
  that drops on overflow, counted in `mctl_pa_trace_spans_dropped_total` (no labels). New module
  dependencies: `go.opentelemetry.io/otel/sdk` and
  `go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp`, at v1.47.0 to match the
  existing API. `Setup` errors are logged and degrade to no-op. They never fail start-up and
  never reach a handler. It is wired in `cmd/server/main.go` and `cmd/agent-worker/main.go`, with
  shutdown on exit. The provider is passed explicitly to PA code and is not set globally, so
  nothing outside PA starts recording and `mctlhq/.github#55` keeps the global policy.
- **Sampler and ids.** The provider uses `paSampler`, which wraps `ParentBased(NeverSample)`, and
  `paIDGenerator`. The PA code puts an unexported `idHint{traceID, spanID, sampled}` in the
  context before starting `pa.job` (root span id from the column) or `pa.attempt` (derived span
  id). `paIDGenerator` returns the hinted ids and falls back to random. `paSampler` returns the
  hinted sampled flag for a hinted parentless span, and defers to the parent for every child. So
  `pa.job` is a real root with the stored id. Any replica emits `pa.attempt` with the same id.
  Children are recorded only if their job was sampled.
- **Span tree, one trace per job.** Spans across the queue boundary use explicit timestamps
  (`trace.WithTimestamp`) taken from durable fields:

  ```
  pa.job               created_at_ms -> terminal; outcome          owner: terminal winner
    pa.queue           created_at_ms (retry_at_ms for attempt>1) -> claim commit
    pa.attempt         attempt=N; claim -> reply/release/failure/expiry
      pa.turn          admission result
      pa.tool.dispatch result ok|denied|error|approval_pending|fenced
        pa.mcp.call    downstream duration; result (no propagation downstream)
      pa.worker.model_call   worker; result, streaming
      pa.worker.tool_call    worker; result
      pa.reply         accepted|refused|fenced
    pa.delivery        outbox created_at_ms -> terminal send outcome
  ```

  The webhook's `pa.update` span is a child of `pa.job`. It is ended at commit with the receipt
  time as its start, and it is emitted only for an accepted update that enqueued a job, because
  only then does a context exist. Each span has one owner, which alone ends it. A process that
  ends `pa.attempt` without having seen the claim starts the span at the end time and marks it
  `mctl.pa.observation=partial`. A crash between a terminal commit and the export loses that
  span but never duplicates it. Errors are recorded as span status and a closed reason only,
  never as an error message.
- **Attribute allowlist.** `internal/pa/trace.go` `runAttrs` is the only builder, with typed
  setters for `mctl.pa.job_id`, `mctl.pa.attempt`, `mctl.pa.outcome`,
  `mctl.pa.failure_reason`, `mctl.pa.phase`, `mctl.pa.result`, `mctl.pa.tool.server`,
  `mctl.pa.tool.name` (pinned catalog names only), `mctl.pa.streaming` and
  `mctl.pa.observation`. There is no free-form string setter. PA spans never call
  `internal/mcp` `setAuditSpanAttributes`, which carries `mctl.user.id`.
- **Kill switch.** `PA_TRACING_ENABLED=false`, or chart `otel.enabled: false`, takes effect at the
  next rollout. Correlation, metrics and logs stay on because they do not depend on the SDK.

### 4. Logs (Phase A) and runbook (Phase B)

- `trace_id` is added to `pa run timing`, `pa worker: job finished` (from the claim's
  `trace_parent`) and the run-loop failure logs (`recordFailure`, `stopRun`, `droppedNotice`).
  `span_id` is added where a recording span exists. `internal/audit/redact.go` is reviewed: no
  new key is sensitive, and none is added unless review finds one.
- `docs/runbook.md` gains "PA telemetry inventory" (Phase A) and "Query one PA run" (Phase B). The
  latter shows Loki `job_id` -> `trace_id`, then Tempo, then the worker log, plus PromQL for
  p50/p95/p99 per phase and stage. It explains absent and partial observations and lists the
  enablement preconditions.

### Enablement preconditions (not merge preconditions)

Before any environment sets `PA_TRACING_ENABLED=true`, record in the runbook and cite in the
enablement PR:
- Tempo and Loki retention for the tenant;
- RBAC and access isolation;
- deletion and expiry. `pa_jobs.trace_context` goes with the existing account delete and retention
  sweep, but exported spans and log lines keep `job_id`/`trace_id` until backend expiry.

That enablement PR is out of scope and needs a separate owner approval.

### Coordination with #1446 (new vs #1445)

This change merges first. #1446 stays blocked until it merges and the #1446 proposal is
re-pinned. The contracts fixed here:

| Contract | Owned by this change | Left to #1446 |
|---|---|---|
| Migration | `migratePAJobs` ends with the `pa_jobs.trace_context` step | Its `pa_usage` columns and `pa_usage_calls` table are appended after it |
| Correlation keys | `job_id` + `attempt` stay the join key; `trace_id` is additive in logs and spans only | Uses the same `job_id` + `attempt`; may add `trace_id` to its own log lines |
| Claim wire | `trace_parent` (omitempty) | `usage_telemetry` (omitempty); the two are independent |
| Reply/abandon body | Unchanged | `usage` field and size headroom |
| `pa worker: job finished` | Adds `trace_id`, `model_ms`, `tool_ms`, `model_calls`, `tool_calls` | Adds model and usage fields; must not rename these |
| Metric families | `mctl_pa_run_phase_seconds` (+`delivery`), `mctl_pa_run_unanswered_seconds`, `mctl_pa_run_observations_total`, `mctl_pa_worker_stage_seconds`, `mctl_pa_trace_spans_dropped_total` | Usage and cost families; no shared family, no shared label |

## Alternatives

- **Standard HTTP trace propagation (`otelhttp` with a W3C propagator).** It is idiomatic, but
  it trusts caller-supplied metadata. A compromised worker could then attach spans to another
  principal's trace, and the issue forbids this. Dropped.
- **Resume through #1445 or reopen #1524.** Not possible: the proposal is `rejected` and terminal
  (`proposal-terminal`), and the owner chose a new proposal. #1524 also had the defects listed
  above.
- **A `pa_job_stages` table with exact cross-replica durations.** It adds hot-path writes and new
  deletion obligations, and the server runs one replica today. Dropped. The completeness counter
  makes the coverage gap visible instead.
- **One new `mctl_pa_stage_seconds` replacing `mctl_pa_run_phase_seconds`.** It would break
  existing queries. Dropped in favour of extending the closed set.
- **Wait for `mctlhq/.github#55`.** That would block the Phase A work, which needs no tracer.
  Dropped. The provider is isolated so that #55 can replace it.

## Platform impact

- **Migration.** One additive column with a default, safe on SQLite and Postgres. Old rows read
  `''`. Older binaries ignore the column. Additive JSON in the claim response: an old worker
  ignores it, and a new worker against an old server starts no spans.
- **Compatibility.** One new label value on an existing histogram. New families: server
  3x11 unanswered buckets plus a counter with the 4 valid (completeness, reason) pairs; worker 3x6x11 buckets; one drop counter.
- **Resources.** With tracing off: one `crypto/rand` read and about 55 bytes per job. With tracing
  on: about 10 spans per run, a bounded batch queue, and larger binaries from the SDK and the
  exporter.
- **Risks and mitigations.**
  - Sensitive data in telemetry: allowlist builder, recorder tests with synthetic `Alice`/`Bob`
    fixtures, no downstream propagation.
  - Hot-path stall: async batching, drop on overflow, export timeout, drop counter, a
    blackhole-endpoint test.
  - Coverage overstated: completeness counter, `partial` attribute, no observation without both
    boundaries.
  - Semantic drift in auth, lease or fencing: hooks only observe, and the existing suites run
    with tracing on and off.
  - Incomplete delivery reported as complete (the #1524 failure): AC24, phase-scoped DoD, and an
    AC-to-test table in each PR body.
  - Merge conflicts with #1446: strict ordering and the contract table above.
  - Fencing: no change to `jobs.Ref`, `AdmitToolCall`, `StillRunning` or the release modes.
    Tracing reads state only after those decisions.
