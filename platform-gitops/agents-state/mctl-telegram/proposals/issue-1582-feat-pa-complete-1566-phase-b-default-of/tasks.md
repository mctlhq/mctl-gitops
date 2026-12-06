# Tasks: issue-1582-feat-pa-complete-1566-phase-b-default-of

Implementation is on HOLD. It may start only after an independent evidence-based review of this
proposal, a fresh content-bound human approval through the normal DevLoop gates, and the gates of
ADR 0011 and #1319. The #1566 grant is not reused.

The base is main `930d2036` or later. Re-pin at implementation time and re-check every cited
line. Phase A (#1566 tasks 1-6) is done and is not repeated.

No deployment, no gitops runtime or config change, no preview enablement, no pilot activation
and no live provider call. Tests use synthetic fixtures only (`Alice`, `Bob`).

Delivery and PR rules:
- One PR covers tasks 1-9.
- The PR body carries the AC -> implementing symbol -> test table for AC14-16, AC18-21, AC23, AC24 and AC26-AC32 (AC24).
- It uses `Refs mctlhq/mctl-telegram#1566` and never closes #1566 (AC32).
- It lists the remaining work: #1566 tasks 11-13 and pilot P1-P4.

## Implementation

- [ ] 1. Dependencies: add `go.opentelemetry.io/otel/sdk` and `go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp` at v1.47.0, the same version as the existing `otel`/`otel/trace`. Run `go mod tidy`. DoD:
  - every `go.opentelemetry.io/otel*` module in `go.mod` is at one version;
  - the PR body records the `go.mod` diff, the new indirect modules (`otlptrace`, `proto/otlp`, `grpc` if present) and the size delta of the `cmd/server` and `cmd/agent-worker` binaries;
  - if v1.47.0 cannot be resolved without bumping the API, stop and report; do not bump silently.
- [ ] 2. Drop counter (depends on 1): add `mctl_pa_trace_spans_dropped_total` (no labels) and `(*Registry).AddPATraceSpansDropped(n int)` to `internal/metrics/pa.go`. DoD: the counter is registered by `metrics.New()` and appears on `/metrics` at 0.
- [ ] 3. `internal/telemetry` package (depends on 1, 2). DoD: AC14, AC15, AC18, AC19, proven by T11a and T14. The package contains:
  - `Config`, `Setup` (never returns an error), `Provider.Tracer/Enabled/Shutdown`;
  - the disabled path, which uses `noop.NewTracerProvider()` and is taken when `!Enabled`, the endpoint is empty, or `OTEL_SDK_DISABLED=true`;
  - `otlptracehttp` with `WithEndpointURL(base+"/v1/traces")`, a 2 s timeout and retry disabled;
  - `dropProcessor`: a 2048-span queue, batches of 256 or every 5 s, non-blocking `OnEnd`, export failures counted as drops, and a bounded `Shutdown`;
  - `paSampler`, `paIDGenerator` and `WithIDs`;
  - a resource with `service.name` merged with `resource.WithFromEnv`;
  - no `otel.SetTracerProvider`, no `otel.SetTextMapPropagator` and no `otelhttp` anywhere in the module except the existing `cmd/glovo-mcp`.
- [ ] 4. Wiring (depends on 3). DoD: with no env set, both binaries start exactly as on `930d2036` (T14). The changes:
  - `cmd/server/main.go`: `Setup` after `metrics.New()`, using `cfg.PATracingEnabled` and `OTEL_EXPORTER_OTLP_ENDPOINT`;
  - `RunLoopConfig.Tracer` and `connector.Config.Tracer`, both optional (wired in `cmd/server/pa_wiring.go`);
  - `Shutdown` after `gracefulShutdown`;
  - `cmd/agent-worker/pa_mode.go`: parse `PA_TRACING_ENABLED` fail-open (invalid means off, with a warning) and set `PAWorker.Tracer`;
  - `cmd/agent-worker/main.go`: `Shutdown` after `healthSrv.Shutdown`.
- [ ] 5. Server spans: `internal/pa/spans.go`, with `runSpans`, `runAttrs` (typed, closed-set allowlist), `jobParent` and `attemptParent`, all retroactive with explicit timestamps (depends on 4). DoD: AC16, AC19, AC20 and AC26, proven by T11, T13 and T15. Instrument:
  - `webhook.go` (`pa.update`, using the request-scoped holder that `EnqueueRun` fills);
  - `runloop.go`: `serveClaim` (`pa.queue`, and the lease-expiry `pa.attempt`/`pa.job`), `serveTurn`, `serveReply`, `release`, `endRun`, `AdmitToolCall`/`StillRunning`;
  - `connector/execute.go` `dispatchRecorded` (`pa.mcp.call`);
  - `outbox.go` `deliverItem` (`pa.delivery`, via the new `Store.PAJobTraceContext`, read only when the provider is enabled).

  Span ownership follows the design.md table. No `RecordError`, no error text, no `setAuditSpanAttributes`, and no model, token or cost attributes.
- [ ] 6. Worker spans: `internal/agentworker/paspans.go` (depends on 4). DoD: AC20, AC21 and AC26, proven by T12 and T13.
  - Parse `trace_parent` into a remote `SpanContext` per job in `loop`, only when the flag is `01`.
  - Emit `pa.worker.model_call`, `pa.worker.tool_call` and `pa.worker.reply_post` from `observeStage` as retroactive spans.
  - The histogram and `pa worker: job finished` fields stay unchanged.
- [ ] 7. P3 1 and P3 3 tests (independent of 1-6). Both run on SQLite and on a fresh per-test Postgres schema (`emptyPostgresSchema` + `MigrateCached` + `NewStore`, never the shared-schema `newPostgresTestStore`; #1579). DoD: AC27 and AC29.
  - `TestPAJobNoticesCarryTraceContext` in `internal/db/pa_jobs_trace_test.go`.
  - `TestScanPAOutboxCreatedAt` in `internal/db/pa_outbox_test.go`.
- [ ] 8. P3 2 fix (independent of 1-6). DoD: AC28, proven by T16. The changes:
  - add `runTimer.endedUnissued` in `internal/pa/timing.go`;
  - give `RunLoop.release` an optional pre-handoff claim argument, passed only from the three pre-handoff sites in `serveClaim`;
  - leave non-terminal releases recording nothing, and leave every other caller unchanged.
- [ ] 9. Runbook (depends on 2, 5, 6, 8). DoD: AC23 and AC31; `docs/runbook_test.go` passes; no real ids. The changes to `docs/runbook.md`:
  - add "Query one PA run": Loki -> Tempo -> worker log, PromQL p50/p95/p99 by phase and stage, observations coverage, drop rate, sampling, partial and absent observations, the kill switch, and the enablement preconditions;
  - update "PA telemetry inventory": the drop counter, the #1446 series marked as untouched, and the AC28 note.

## After merge (not part of this implementation; documented, not activated)

- [ ] 10. (#1566 task 11) Enablement preconditions: record retention, RBAC, isolation and deletion/expiry for the target tenant. DoD: the owner accepts the values (AC23, pilot P4).
- [ ] 11. (#1566 task 12) Preview enablement gitops PR (`otel.enabled: true` and `PA_TRACING_ENABLED: "true"` on `labs/mctl-telegram-preview` and `labs/agent-worker-pa-preview`). It needs a separate owner approval and depends on 10.
- [ ] 12. (#1566 task 13, re-scoped) #1446 is already merged. Post the AC30 table on #1566 as the record that usage semantics were preserved. Dashboards stay with mctl-gitops#3004 (HOLD).
- [ ] 13. File a separate issue for the `serveClaim` lease-expired mislabel of claim-failure notices (requirements.md, Open questions).
- [ ] 14. A human closes #1566 after Phase B acceptance is verified against the AC table.

## Tests

### Required before merge

The test names below are proposals. The PR table maps each AC to the final name.

- [ ] T11. Propagation (AC26, AC15), in `internal/pa/spans_test.go`. The harness uses `sdktrace.NewTracerProvider(WithSyncer(tracetest.NewInMemoryExporter()), WithSampler(paSampler), WithIDGenerator(paIDGenerator))` passed as `RunLoopConfig.Tracer`, over the existing e2e harnesses (`worker_e2e_test.go`, `worker_tools_e2e_test.go`, `worker_approval_e2e_test.go`). Cases: a run with a tool; a run with no tool; a denied tool; `approval_pending`; a turn timeout; and a retry (release, then attempt 2). Each case asserts:
  - one trace per job;
  - the expected span names and parent ids;
  - `pa.job` span id = stored root span id;
  - `pa.attempt` span id = `attemptSpanID(...)`;
  - sibling attempts under `pa.job`;
  - exactly one `pa.job` per terminal job;
  - nothing recorded for a job stored with flag `00`, or for a pre-migration row with an empty context.
- [ ] T11a. Sampler and ids (AC15), unit tests in `internal/telemetry`:
  - a hinted sampled root uses the hinted ids;
  - an unhinted root is dropped;
  - a child follows its parent's flag;
  - `otel.GetTracerProvider()` and `otel.GetTextMapPropagator()` are unchanged after `Setup` (enabled and disabled);
  - a span started via `internal/mcp` `setAuditSpanAttributes` on a background context records nothing.
- [ ] T12. Isolation (AC21): `Alice` and `Bob` jobs run concurrently through `PAWorker` with `Concurrency: 2` against a fake server. No worker span of one job has the other's trace id or parent, and none has an empty parent.
- [ ] T13. Redaction and no leakage (AC16, AC20).
  - Every attribute key on every recorded span (from T11 and T12) is in the `runAttrs` key set, and every string value is in its closed set.
  - No value contains the fixture texts, principal ids, chat ids or tokens.
  - No span has an event; span status descriptions are empty.
  - `httptest` servers capture the downstream MCP requests (`connector/mcpclient_test.go`), the worker model-provider requests (`openaiclient`), the worker-to-server requests and the Bot API requests. They assert there is no `traceparent`, `tracestate` or `baggage` header, and that no body or header contains the trace id or job id.
- [ ] T14. Collector failure, setup failure and default-off (AC14, AC18, AC19).
  - **Blackhole.** A listener accepts and never answers, with queue 4 and batch 2. `serveClaim`, `serveReply` and `deliverItem` each finish within 250 ms of their tracing-off baseline. All run outcomes equal the tracing-off run. `mctl_pa_trace_spans_dropped_total` is greater than 0 and equals the number of spans not exported.
  - **Refusal.** A 503 collector counts the failed batch as dropped.
  - **Forced setup error.** A bad endpoint URL gives a no-op provider, one fixed-text warning and unchanged outcomes.
  - **Default off.** With `PA_TRACING_ENABLED` unset, `false`, or `true` with an empty endpoint, or with `OTEL_SDK_DISABLED=true`, a counting listener set as `OTEL_EXPORTER_OTLP_ENDPOINT` sees zero connections during a full e2e run. `Provider.Enabled()` is false, and `PAJobTraceContext` is never called (a store spy).
  - **Bounded shutdown.** `Shutdown` returns within its deadline against the blackhole.
- [ ] T15. Unchanged control behaviour (AC19, AC30). The `internal/pa`, `internal/pa/connector`, `internal/pa/jobs`, `internal/db` and `internal/agentworker` suites pass with the tracer nil and with the T11 recorder. A table-driven golden test runs the existing claim, turn, tool, reply and draft refusal cases with tracing off and on, and asserts identical HTTP status, stop label, release mode, failure reason, `pa_usage` rows, settled amount and #1446 metric deltas.
- [ ] T16. P3 dispositions (AC27, AC28, AC29).
  - `TestPAJobNoticesCarryTraceContext` and `TestScanPAOutboxCreatedAt` (task 7).
  - `TestRunLoop_UnissuedReleaseIsUnanswered`: for a claimTools failure (cancel) and a mint failure that reaches the claim-failure cap, it asserts one `mctl_pa_run_unanswered_seconds{outcome}` sample, the classification `complete/none` (or `partial/unknown_created_at` with a zero `created_at`), and no `queue` phase sample.
  - A non-terminal mint-failure retry records no observation.
  - The existing `TestRunLoop_TimerMissingObservation` still passes for genuinely unknown timers.
- [ ] T17. Runbook (AC31): `docs/runbook_test.go` passes with the new section, and a grep test asserts the "Query one PA run" section has no numeric id longer than 6 digits.
- [ ] T18. Gates. Under `go test -race -timeout 20m ./...` with Postgres, as in `build.yml`:
  - no new test calls `t.Skip` except the existing Postgres-unavailable path;
  - no new test uses the shared default schema;
  - `go vet` and `golangci-lint` are clean.

### Required before pilot GO (not merge; carried from #1566, not activated here)

- [ ] P1. Restart before and after claim: still one trace per job; the observations and the attempt span are `partial`.
- [ ] P2. Split replica (two in-process servers, one database): one `pa.job` span from the terminal winner, a `partial` attempt span, no duplicate observation.
- [ ] P3. Retry, fencing and lease-expiry matrix across processes.
- [ ] P4. Retention, RBAC and deletion recorded and accepted (task 10).

## Rollback

- **Kill switch, no code change.** Set `PA_TRACING_ENABLED=false`, or `otel.enabled: false` in gitops, and roll out. The provider becomes no-op. Correlation, Phase A metrics and logs, and #1446 usage telemetry stay on. Nothing is enabled by this proposal, so the switch is already off everywhere.
- **Code.** Revert the Phase B PR on its own. It adds no migration and no wire field, so the order is free: Phase A (#1570) and #1446 (#1574) stay in place and are unaffected.
- **Partial revert.**
  - The P3 2 change (task 8) can be reverted alone. `mctl_pa_run_unanswered_seconds` then returns to the Phase A behaviour.
  - The P3 1 and P3 3 tests have no runtime effect.
- **Dependencies.** The revert removes the SDK and exporter modules. `go.mod` returns to `otel`/`otel/trace` v1.47.0 only.
- **Metrics.** `mctl_pa_trace_spans_dropped_total` disappears with the revert. No existing family or label changes.
