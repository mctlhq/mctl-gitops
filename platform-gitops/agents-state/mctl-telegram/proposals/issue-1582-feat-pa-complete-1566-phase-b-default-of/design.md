# Design: issue-1582-feat-pa-complete-1566-phase-b-default-of

Pinned to mctl-telegram main `930d2036c59bef01334b6e04be1a8193098cc176` (release 0.157.0). The
design continues `issue-1566-feat-pa-end-to-end-tracing-and-stage-lat` (status `merged`,
`merge_commit: c125d7f3`, PR #1570). It carries #1566's Phase B sections 3 and 4 forward, and
changes them only where current code requires it. Each change is marked "(new vs #1566)".

## Current state

### What Phase A delivered (#1570, on main; not repeated)

- `internal/pa/trace.go`:
  - `TracingConfig{Enabled, Ratio, Draw}.sampled()`;
  - `newRunContext(sampled)` (`crypto/rand`, never all-zero);
  - `parseRunContext` (55 characters, version `00`, lower-case hex, flags `00`/`01`);
  - `attemptSpanID` (first 8 bytes of SHA-256(trace, root, uint32be(attempt)));
  - `traceCtx.attemptParent` and `traceIDOf`.
- `internal/db/pa_jobs.go`:
  - `migratePAJobs` (`:106`) adds, in order, `pa_updates.handler_error` (`:114`), then `pa_jobs.trace_context` (`:119`), then #1446's `pa_usage` columns (`:134`);
  - `ExpirePAJobs` returns `trace_context` in its notices (`:275-283`);
  - the `backoffPAJob` (`:492`) and `ReleasePAClaim` (`:913`) notices carry `TraceContext`. That was the #1570 P2 fix.
- `internal/pa/runloop.go`:
  - `EnqueueRun` stores `newRunContext(l.tracing.sampled())` (`:411`);
  - `serveClaim` (`:635`) returns `TraceParent` = `tc.attemptParent(j.Attempts)` (`:731-742`);
  - `release` (`:1109`), `endRun` (`:1365`), `droppedNotice` (`:1387`) and `recordFailure` (`:1411`) carry the trace into logs and terminal observations.
- `internal/pa/timing.go`:
  - `runTimer.claimed`, `replied`, `ended`, `fenced` and `traceID`;
  - `classify` and the closed label constants (`PhaseDelivery`, `Unanswered*`, `Obs*`).
- `internal/pa/outbox.go` `deliverItem` (`:201`) observes `PhaseDelivery` from `OutboxItem.CreatedAt` (`:234-243`).
- `internal/agentworker/pastages.go`: `paStageRun` (per job, in the job context), `observeStage`, `paTraceID`, and the `PAStage*`/`PAResult*` closed sets.
- `internal/agentworker/parunner.go` `loop` (`:474`): `withPAStageRun` per job (`:502`), and `pa worker: job finished` with `stages.attrs(c.TraceParent)` and `usage.attrs(w)` (`:508`/`:514`). The worker claim type has `TraceParent` (`:302`).
- `internal/config/config.go` `loadPATracing` (`:717`): `PA_TRACING_ENABLED` (default false) and `PA_TRACE_SAMPLE_RATIO` (default 1, range [0,1]). These are wired in `cmd/server/pa_wiring.go:235`.
- `docs/runbook.md` "PA telemetry inventory" (`:4640`).

### What #1446 (#1574, merge `28b3e48c`) added in the same files

- The reply body `usage` field (`replyRequest.Usage`, `runloop.go:591-594`), decoded apart by `parseUsage`. `serveReply` settles usage and calls `l.observeSettled(...)` (`:1033`) before `l.timer.replied(...)` (`:1034`).
- The `pa_usage` columns, `PAUsageTelemetry` (`pa_jobs.go:1254`), and `ReleasePAClaim` deleting reserved `pa_usage` rows (`:903-906`).
- The worker files `internal/agentworker/pausage.go` (`paUsageRun.attrs`, `paUsageBody`) and `cmd/agent-worker/pa_mode.go` (`ModelName`, `priceSourcePattern`).
- These metric families in `internal/metrics/pa.go`:
  - `mctl_pa_worker_model_attempts_total`, `_tokens_total`, `_estimated_cost_usd_total` and `_run_usage_total`;
  - `mctl_pa_run_settled_usd_total`, `mctl_pa_run_settled_usd`, `mctl_pa_run_usage_reports_total` and `mctl_pa_run_tokens_total`.

  The runbook inventory does not list them yet.
- Two conflicts with the old #1566 contract table. First, #1446 put usage on the reply body, not a claim `usage_telemetry` field. Second, the merge order was reversed: #1566 Phase A merged first, but #1446 is now also merged. Phase B therefore re-pins onto #1446 and must not change it (AC30). No code conflict exists today. Phase B touches `runloop.go`, `parunner.go` and `metrics/pa.go`, but only to add calls next to the existing ones.

### Tracing today

- `go.mod`: `go.opentelemetry.io/otel` and `otel/trace` v1.47.0, plus indirect `otel/metric`, `otel/log` and `auto/sdk`. No SDK and no exporter. `grpc` and `go.opentelemetry.io/proto/otlp` are absent.
- `internal/mcp/audit_span.go` writes `mctl.user.id` and other attributes to `trace.SpanFromContext(ctx)` (called from `internal/mcp/tools.go:3309`). This is safe only while the global provider is no-op. Phase B must keep it no-op (AC15).
- `cmd/glovo-mcp/main.go:48` sets a global propagator, and `internal/glovo/tools/tools.go:96` uses the global tracer. That is a separate binary. Nothing in `cmd/server` or `cmd/agent-worker` sets a global provider or propagator.
- Outbound HTTP:
  - `internal/pa/connector/mcpclient.go:164-166,330-335` sets only `Authorization`, `Mcp-Session-Id`, `Mcp-Protocol-Version`, `Content-Type` and `Accept`;
  - `internal/agentworker/openaiclient.go:303-304` sets `Content-Type` and `Authorization`;
  - `PAWorker.postTimeout` (`parunner.go:386`) builds plain requests.

  None injects trace headers.
- Metrics: `internal/metrics/metrics.go:743` `New()` uses a private `prometheus.NewRegistry()`. `docs/runbook_test.go` `TestRunbookMetricNamesRegistered` requires every `mctl_*` name in the runbook to appear in `internal/metrics` sources. The drop counter must therefore be registered there, not in a new package (new vs #1566).
- Shutdown hooks: the server uses `gracefulShutdown` (`cmd/server/pa_wiring.go:479`, called at `cmd/server/main.go:998`). The worker uses `signal.NotifyContext` (`cmd/agent-worker/main.go:203`) and `healthSrv.Shutdown` (`:211`).
- Tests and CI:
  - `.github/workflows/build.yml` runs `go test -race -timeout 20m ./...` with Postgres, and guards against tests that always skip.
  - `internal/pa` tests use `newStore` -> `db.MigrateCached` on SQLite in memory (`webhook_test.go:54`), from #1576.
  - Postgres store tests use a per-test schema (`emptyPostgresSchema`, `pa_jobs_trace_test.go:31`).
  - #1579 (open) documents hangs on the shared default schema, so Phase B adds no test that migrates or reads the shared default schema.

### The three deferred #1570 P3s, re-verified on `930d2036`

1. **Cancellation-notice trace context.** The code is fixed (`pa_jobs.go:492`, `:913`), but no store test asserts the notice's `TraceContext`. `grep TraceContext internal/db/*_test.go` finds only `pa_jobs_trace_test.go` (migration). Still open.
2. **Release before handoff.** `serveClaim` calls `l.release(...)` on a `loadFragments` failure (`:704`), a `claimTools` failure (`:714`) and a mint failure (`:725`). All three come before `l.timer.claimed(...)` (`:730`). `runTimer.ended(job, outcome, &trace)` then has no entry. With a non-empty row it goes to `count(false, ...)` and gives `partial/timer_missing`, with no unanswered duration, although this request holds both the claim time (`now`) and `j.CreatedAt`. Still open.
3. **`scanPAOutbox` `CreatedAt`.** `pa_outbox.go:349-358` sets `CreatedAt` only when `created_at_ms > 0`. No test in `internal/db/pa_outbox*_test.go` covers it. Still open.

These are separate from #1577, which covers #1574's model-label slots and the duplicated price-source pattern. Phase B does not touch #1577.

A finding outside scope: `ClaimPAJob` merges `backoffPAJob` notices into `res.Notices`
(`pa_jobs.go:430-455`), and `serveClaim` labels every `NoticeRunFailed` as lease expired
(`runloop.go:664-670`). See Open questions in requirements.md.

### Deployed state checked

- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: image tag `0.157.0` (= `930d2036`), `PA_ENABLED: "true"`. No `otel:` block, no `OTEL_*` and no `PA_TRACING_*` env.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram-preview/values.yaml`: tag `main-930d203`, `PA_ENABLED: "true"`. No `otel:` block and no `PA_TRACING_*`.
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa/values.yaml`: `replicaCount: 1`, tag `0.157.0`, `AGENT_WORKER_CONCURRENCY: "5"`. That makes AC21 a production-relevant case. No `otel:` block.
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa-preview/values.yaml`: `replicaCount: 1`, tag `main-930d203`, `AGENT_WORKER_CONCURRENCY: "1"`. No `otel:` block.
- `$MCTL_GITOPS_ROOT/helm-charts/base-service/templates/_helpers.tpl:150-170` and `values.yaml:284-291`. `otel.enabled` (default `false`) renders:
  - `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector.monitoring.svc.cluster.local:4318` (base URL, no path);
  - `OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf`;
  - `OTEL_RESOURCE_ATTRIBUTES=service.namespace=<ns>`;
  - `OTEL_SERVICE_NAME` only when `otel.serviceName` is set.

  Phase B must therefore accept a base URL and append `/v1/traces`. It must also set its own `service.name`.
- Convention reference: `services/admins/mctl-support/values.yaml:114-115` (`otel: enabled: true`).
- Proposal state: `.../proposals/issue-1566-.../.status.yaml` shows `status: merged`, `pr: #1570`, `merge_commit: c125d7f3...`. Untouched.
- GitHub (read-only `gh`):
  - merged PRs #1570, #1574, #1576, #1578, #1575, #1571 and #1573 confirm the pin;
  - #1570's body and review threads list the three deferred P3s;
  - #1577 and #1579 are open, with the scope described above.
- Not used: the mctl MCP tools. The gitops files above answered every deployed-state question this design depends on.
- Not observable: Tempo/Loki retention, RBAC and deletion for `labs`; whether the worker `/metrics` is scraped; the v1.47.0 SDK and exporter module graph (the module cache was empty, with no fetch in this run). These are recorded as open questions.

## Proposed solution

Phase B adds one package, `internal/telemetry`, one server file (`internal/pa/spans.go`), and
one worker file (`internal/agentworker/paspans.go`). It also makes small call-site additions,
the three P3 fixes and tests, and one runbook section. It adds no migration, no wire field and
no change to any PA decision.

### 1. `internal/telemetry`: default-off, non-global provider (AC14, AC15, AC18, AC19)

```go
type Config struct {
    Enabled     bool   // PA_TRACING_ENABLED
    Endpoint    string // OTEL_EXPORTER_OTLP_ENDPOINT (base URL)
    ServiceName string // "mctl-telegram" or "agent-worker-pa"
    Dropped     DropCounter // *metrics.Registry
}
type DropCounter interface{ AddPATraceSpansDropped(n int) }
type Provider struct{ /* tracer trace.Tracer; shutdown func(ctx) error */ }
func Setup(ctx context.Context, cfg Config) *Provider // never returns an error to the caller
func (p *Provider) Tracer() trace.Tracer             // noop.Tracer when disabled
func (p *Provider) Enabled() bool
func (p *Provider) Shutdown(ctx context.Context) error
```

- **Disabled path.** Tracing is disabled when `!cfg.Enabled`, or `cfg.Endpoint == ""`, or `OTEL_SDK_DISABLED=true`. `Setup` then returns a `Provider` that wraps `noop.NewTracerProvider()` (from `go.opentelemetry.io/otel/trace/noop`, already a dependency). It constructs no SDK object, goroutine or exporter.
- **Failure handling.** An exporter construction error is logged once as `pa tracing disabled: setup failed` with a fixed `reason` label (never the error text) and degrades to no-op (AC19).
- **Exporter.** `otlptracehttp.New` with:
  - `WithEndpointURL(strings.TrimRight(endpoint, "/") + "/v1/traces")`;
  - `WithTimeout(2*time.Second)`;
  - `WithRetry(otlptracehttp.RetryConfig{Enabled: false})`.

  Construction does not dial. Headers are only those of the OTLP protocol. The exporter talks to the Collector only, never to a PA peer.
- **Processor `dropProcessor` (new vs #1566).** This is a small `sdktrace.SpanProcessor` written in this package. It replaces the stock `BatchSpanProcessor`, because the stock processor drops silently and exposes no stable drop count.
  - `OnEnd` does a non-blocking send into a `chan sdktrace.ReadOnlySpan` of capacity 2048. A full queue means `Dropped.AddPATraceSpansDropped(1)`.
  - One goroutine batches up to 256 spans, or whatever has arrived after 5 s, and calls `ExportSpans` under a 2 s context. A failed or timed-out export counts `len(batch)` as dropped.
  - `Shutdown` stops intake, flushes under the caller's deadline (at most 2 s), and counts whatever remains as dropped.
  - Queue size, batch size, interval and timeout are package constants, not env. That keeps the configuration surface small; tests use an unexported constructor with smaller values.
- **Provider.** `sdktrace.NewTracerProvider` with:
  - `WithSpanProcessor(dropProcessor)`;
  - `WithSampler(paSampler{})` and `WithIDGenerator(paIDGenerator{})`;
  - `WithResource(resource.NewSchemaless(semconv service.name=cfg.ServiceName))`, merged with `resource.WithFromEnv` so that the chart's `service.namespace` is kept.

  It is never passed to `otel.SetTracerProvider`. No propagator is created or installed.
- **Sampler and ids** (carried from #1566, made concrete).
  - `WithIDs(ctx, traceID [16]byte, spanID [8]byte, sampled bool) context.Context` stores an unexported `idHint`.
  - `paIDGenerator.NewIDs` returns the hinted pair, or random ids when there is no hint. `NewSpanID` returns the hinted span id when its trace id matches the parent's, or a random one.
  - `paSampler.ShouldSample`:
    - with a valid parent: `RecordAndSample` if the parent is sampled, else `Drop`;
    - without a parent: `RecordAndSample` only for a hint with `sampled=true`, else `Drop`.

  A span with no PA hint and no PA parent is therefore never sampled, even if the tracer leaked (AC15).
- **Metric.** `internal/metrics/pa.go` gains `mctl_pa_trace_spans_dropped_total` (counter, no labels) and `(*Registry).AddPATraceSpansDropped(n int)`. Both binaries register it through `metrics.New()`, so it appears on the server's and the worker's `/metrics`.

### 2. Wiring (AC14, AC19)

- `internal/config` gains no new variable for the server. `cfg.PATracingEnabled` already exists. The endpoint is read from `OTEL_EXPORTER_OTLP_ENDPOINT` in `cmd/server` (`os.Getenv`, the chart's contract).
- `cmd/server/main.go`:
  - calls `telemetry.Setup` after `metrics.New()` (`:153`) and passes `Provider.Tracer()` into `pa.RunLoopConfig.Tracer` (new optional field; `nil` means no-op);
  - `cmd/server/pa_wiring.go` passes it on to the connector `Executor` (`connector.Config.Tracer`, optional);
  - `Provider.Shutdown` runs after `gracefulShutdown` (`:998`) with its own 2 s deadline.
- The worker reads `PA_TRACING_ENABLED` with the same parser semantics as `loadPATracing`. An invalid value disables tracing and logs a warning; it does not refuse start-up, unlike the server. The asymmetry is deliberate: the worker has no other PA config in `internal/config`, and fail-open is required.
  - `cmd/agent-worker/pa_mode.go` sets `PAWorker.Tracer`;
  - `cmd/agent-worker/main.go` calls `Shutdown` after `healthSrv.Shutdown` (`:211`).

  The worker does not read `PA_TRACE_SAMPLE_RATIO`: it follows the flag in `trace_parent`.

### 3. Server spans: `internal/pa/spans.go` (AC16, AC19, AC20, AC26)

A `runSpans` value holds the tracer and builds every PA span. **Every span is retroactive** (new
vs #1566): each is started and ended in the same call with `trace.WithTimestamp(start)` and
`span.End(trace.WithTimestamp(end))`. The timestamps come from durable fields (`created_at_ms`,
`retry_at_ms`) or from times this process measured. No span object is kept across requests, so
a restart or a lost request can never leak an open span, and nothing waits on telemetry.

Parent contexts are built only from a parsed stored context:
- `jobParent(tc)` = `trace.ContextWithRemoteSpanContext(ctx, SpanContext{TraceID: tc.traceID, SpanID: tc.spanID, TraceFlags: sampled?})`;
- `attemptParent(tc, n)` = the same with `SpanID: attemptSpanID(...)`.

The `tc` comes from the job row reached through the verified `jobs.Ref` (`RunLoop.verify` /
`Authenticate`), from the conditional terminal update's returned row or notice, or from the
`runTimer` entry kept at claim, which itself came from the row. A request's own headers are
never read (Phase A AC3 test stays green). An unparsable or empty context starts no span.

```
pa.job              root, span id = stored root; created_at -> terminal   owner: terminal winner
  pa.update         webhook receipt -> commit (accepted updates that enqueued a job)
  pa.queue          created_at (or retry_at for attempt>1, when known) -> claim commit
  pa.attempt        span id = attemptSpanID; claim -> reply/release/failure/expiry
    pa.turn         per turn request; result admitted|refused|fenced
    pa.tool.dispatch per tool request; result ok|denied|error|approval_pending|fenced
      pa.mcp.call   connector downstream call; result ok|error|timeout
    pa.reply        per reply request; result accepted|refused|fenced
    pa.worker.model_call | pa.worker.tool_call | pa.worker.reply_post   (worker, section 4)
  pa.delivery       outbox row created_at -> terminal send outcome
```

Ownership and placement:

| Span | Emitted in | Owner rule |
|---|---|---|
| `pa.update` | `webhook.go` after `AcceptPAUpdate` commits with `accepted=true` | `EnqueueRun` puts the generated context into a request-scoped holder in `ctx`; the webhook reads it after commit. No holder means no span. |
| `pa.queue` | `serveClaim` after a successful claim, before `writeJSON` | The claiming request. |
| `pa.attempt` | wherever the attempt ends: `serveReply` (after `FinishPAJob`/`FailPAJob` affected the row), `release` (terminal or not), `endRun`, and lease expiry in `serveClaim`'s notice loop | The process whose conditional update affected the row. The start is the claim time from `runTimer` when held locally; otherwise start = end and `mctl.pa.observation=partial`. |
| `pa.job` | the same terminal sites, only when the update was terminal (not a backoff release to `queued`) | Exactly once: only the call that receives the terminal notice or affected-row result. Duplicate webhook deliveries never reach enqueue. |
| `pa.turn`, `pa.tool.dispatch`, `pa.reply` | `serveTurn`, `AdmitToolCall`/`StillRunning` hook pair (start time from `runTimer.toolStart`), `serveReply` | The request itself; `fenced` when the store refused it as stale. |
| `pa.mcp.call` | `connector/execute.go` `dispatchRecorded` (`:271`) around the downstream call | The dispatching request. The downstream `http.Request` is built by `mcpclient.go` with no span context in its headers. |
| `pa.delivery` | `outbox.go` `deliverItem` at the same point as the `PhaseDelivery` observation (`:234-243`) | The replica that delivered. Parent `jobParent`, with the context read alongside the outbox row (see below). |

`pa.delivery` needs the job's stored context. `deliverItem` gets it with one indexed read,
`SELECT trace_context FROM pa_jobs WHERE id = $1`, through a new
`Store.PAJobTraceContext(ctx, id) (string, error)`. The read happens only when the provider is
enabled and the item is a job-level `OutboxReply` with non-zero `CreatedAt`. A read error starts
no span and changes nothing else. With tracing disabled the read never happens (AC14).

Outcome attributes reuse the values the code already records: `Unanswered*`, the reply result
and `jobs.FailureReason`. In particular, lease-expired notices in `serveClaim` keep the existing
label (see the out-of-scope finding).

**Attribute allowlist (`runAttrs`).** This is the only builder. It has typed setters, and there
is no free-form string setter:

| Key | Type | Values |
|---|---|---|
| `mctl.pa.job_id` | int64 | the job id (restricted traces only, never metrics) |
| `mctl.pa.attempt` | int | attempt number |
| `mctl.pa.outcome` | string, closed | `replied`, `failed`, `cancelled`, `lease_expired` |
| `mctl.pa.failure_reason` | string, closed | `jobs.FailureReason` values that pass `.Valid()` |
| `mctl.pa.result` | string, closed | the per-span result sets above, plus the worker `PAResult*` |
| `mctl.pa.phase` | string, closed | `pa.RunPhases()` |
| `mctl.pa.tool.server` | string, closed | catalog-pinned server names |
| `mctl.pa.tool.name` | string, closed | catalog-pinned tool names; anything else becomes `other` |
| `mctl.pa.streaming` | bool | |
| `mctl.pa.observation` | string, closed | `complete`, `partial` |

Closed-set setters drop a value outside the set; they never write it. Errors set
`span.SetStatus(codes.Error, "")` (empty description) and a closed `mctl.pa.result`. PA code
never calls `RecordError`, never writes `err.Error()`, and never calls `internal/mcp`
`setAuditSpanAttributes`. Model name, tokens and cost are excluded (AC16), so #1446 data stays
in its own families.

### 4. Worker spans: `internal/agentworker/paspans.go` (AC20, AC21, AC26)

- `PAWorker.Tracer trace.Tracer` is optional; `nil` means no-op.
- In `loop` (`parunner.go:502`), next to `withPAStageRun`, the job context gets `trace.ContextWithRemoteSpanContext(jctx, sc)` only when `c.TraceParent` parses and its flag is `01`. It uses the same rules as `paTraceID`, extended to return the span id and flags. `sc` is created per job from that job's claim, so concurrent jobs never share one (AC21).
- `observeStage` (`pastages.go`) is the single place a stage ends. It also emits a retroactive span (`pa.worker.<stage>`, start = end - d) with `mctl.pa.result` and, for `model_call`, `mctl.pa.streaming`. The histogram and log totals are unchanged.
- The worker's outbound requests carry no trace headers: no propagator exists, and `postTimeout` and `openaiclient` are unchanged.
- A claim without `trace_parent` (pre-migration job, old server) or with flag `00` produces no worker span.

### 5. Deferred P3 dispositions (AC27, AC28, AC29)

- **P3 1 (AC27).** Test only: `internal/db/pa_jobs_trace_test.go` gains `TestPAJobNoticesCarryTraceContext`, which runs on SQLite and on `emptyPostgresSchema`. It covers three cases:
  - the claim-failure cap, driven by a `Build` that fails `MaxClaimFailures` times;
  - a deterministic claim failure;
  - `ReleasePAClaim(..., ReleaseCancel, ...)`.

  Each case asserts `Notice.TraceContext == stored`.
- **P3 2 (AC28).** New `runTimer.endedUnissued(job int64, outcome string, trace string, created, claimedAt time.Time)`. It records `count(true, trace, created, claimedAt)` and `ObservePARunUnanswered(outcome, now - claimedAt)`. `release` gains an optional `claim *unissued{created, at}` argument; the three pre-handoff call sites in `serveClaim` (`:704`, `:714`, `:725`) pass `{j.CreatedAt, now}`. All other callers pass `nil` and are unchanged.
  - A non-terminal release (`n == nil`) still calls `fenced` and records nothing.
  - No `PhaseQueue` sample is recorded, because the claim was never handed out.
  - The runbook explains that `mctl_pa_run_unanswered_seconds` now includes claims that ended before handoff.
- **P3 3 (AC29).** Test only: `internal/db/pa_outbox_test.go` gains `TestScanPAOutboxCreatedAt` on SQLite and on a per-test Postgres schema. A row with `created_at_ms > 0` yields `CreatedAt` equal to `time.UnixMilli(ms).UTC()`, and a row forced to `0` yields a zero `CreatedAt`. It runs through the public claim path (`ClaimPAOutbox`).

### 6. Runbook (AC23, AC31)

`docs/runbook.md` gains:
- **"Query one PA run"**, after the inventory. It covers:
  - Loki `{app="mctl-telegram"} | json | job_id="<synthetic>"` to read `trace_id`, and the worker line with the same `trace_id`;
  - Tempo lookup by trace id;
  - PromQL `histogram_quantile(0.5|0.95|0.99, sum by (le, phase) (rate(mctl_pa_run_phase_seconds_bucket[5m])))` and the same `by (le, stage)` for `mctl_pa_worker_stage_seconds_bucket`;
  - `mctl_pa_run_observations_total` for coverage;
  - `rate(mctl_pa_trace_spans_dropped_total[5m])` for exporter health.

  The section also explains: sampling (stored flag; the ratio applies at enqueue; flipping the flag affects only new jobs); `partial` attempt spans; absent stages; the kill switch (`PA_TRACING_ENABLED=false` or `otel.enabled: false`, next rollout); and the enablement preconditions (retention, RBAC, isolation, deletion/expiry, AC23). It states that this PR does not enable tracing.
- **Inventory updates**: `mctl_pa_trace_spans_dropped_total`; the #1446 series as "owned by #1446, untouched by tracing"; and the AC28 change to `mctl_pa_run_unanswered_seconds`.

Ids in examples are synthetic placeholders. `TestRunbookMetricNamesRegistered` keeps every
`mctl_*` name tied to `internal/metrics`.

### Delivery and process (AC24, AC32)

- One PR covers tasks 1-9. Its body has the AC -> symbol -> test table for AC14-16, AC18-21, AC23, AC24 and AC26-AC32.
- It uses `Refs mctlhq/mctl-telegram#1566`. `Closes #1582` is allowed only if every AC here is covered; a partial PR uses `Refs` for both issues.
- The body lists what remains: #1566 tasks 11-13 and pilot P1-P4.
- mctl-gitops#3004 stays on HOLD.

## Alternatives

- **Stock `BatchSpanProcessor`.** Less code, but it drops silently on overflow, and its only drop signal is an experimental, environment-gated self-observability metric in the OTel metric SDK, which this binary does not run. AC18 requires a counted drop. Dropped in favour of the small `dropProcessor`, whose behaviour is fully covered by tests.
- **Live spans held in memory across requests** (start `pa.attempt` at claim, end at reply). This is the more natural OTel use, but it keeps span objects in a map that must be bounded, swept and protected against leaks on restart and cross-replica ends. Retroactive spans with explicit timestamps give the same tree with no state beyond the existing `runTimer`. Dropped.
- **Global provider plus `otelhttp` and a W3C propagator.** This is idiomatic. It would, however, make `internal/mcp/audit_span.go` start writing `mctl.user.id` into recorded spans, sample non-PA paths, and trust inbound `traceparent`. All three contradict AC3/AC15/AC16, so this was dropped.
- **Defer the AC28 fix and document `partial/timer_missing` as intended.** This is still possible (see Open questions), but it loses a known duration for terminal claim failures. Not chosen.
- **OTLP gRPC exporter.** The chart renders `http/protobuf` on port 4318, and gRPC adds a long-lived connection. Dropped.

## Platform impact

- **Migrations.** None. Phase B adds no column, no table and no change to the `migratePAJobs` order (AC30).
- **Wire compatibility.** No new field on any PA route. An old worker against a new server is unchanged. A new worker against an old server gets no `trace_parent`, so it emits no spans.
- **Dependencies.** New direct modules: `go.opentelemetry.io/otel/sdk` and `go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp`, pinned at v1.47.0 to match the existing `otel` and `otel/trace` (the otel-go modules are released in lockstep). They bring in, indirectly, `otlptrace`, `go.opentelemetry.io/proto/otlp` and probably `google.golang.org/grpc`.
  - Task 1 records the exact `go mod graph` delta and the binary-size delta of `cmd/server` and `cmd/agent-worker`.
  - If any of these needs a higher `otel` API version, the PR stops and reports it rather than bumping the API silently.
- **Resources.** With tracing off: no change. No goroutine, no allocation beyond a nil-tracer check; the `pa.delivery` lookup read is skipped. With tracing on: about 10 to 13 spans per sampled run; one goroutine per process; a queue of at most 2048 spans (low MB); one export POST per batch or per 5 s.
- **Latency.** `OnEnd` is a non-blocking channel send, and no request path waits on export. T14 bounds it against a blackholed Collector.
- **Risks and mitigations.**
  - Data leakage: typed allowlist, closed sets, no error text, a recorder test over every span, and downstream header tests.
  - Non-PA spans becoming sampled: no global provider, plus a sampler that drops unhinted roots, plus a test that `otel.GetTracerProvider()` stays no-op after `Setup`.
  - Semantic drift: tracing calls sit after decisions and never return errors to callers, and a golden status/stop-label table runs with tracing on and off.
  - #1446 regression: the AC30 tests pin usage settlement and its families.
  - Test isolation (#1579): SQLite in memory for PA tests; per-test Postgres schemas only; no skips added; `-race` unchanged.
  - The AC28 metric change: documented in the runbook and limited to terminal pre-handoff releases.
