# Tasks: issue-1566-feat-pa-end-to-end-tracing-and-stage-lat

Implementation is on HOLD. It needs an independent review of this proposal, a fresh
content-bound approval through ZITADEL and the normal gates (owner GO 2026-11-29). Gates: ADR 0011
and mctlhq/mctl-telegram#1319. Base: current main (re-pinned from `8074a2b` at implementation
time). Do not reopen #1524, reuse its branch, or reuse the #1445 grant. No deployment, no gitops
change, no preview enablement and no live provider call.

Delivery is in two phases. Each phase is one PR, and it may be the same PR only if it covers both
phases in full. Every PR body carries a table of AC id, implementing symbol and test name (AC24).
A PR is complete only when every AC of its phase has a passing test.

- Phase A (ACs 1-13, 17, 22, 25): tasks 1-6.
- Phase B (ACs 14-16, 18-21, 23): tasks 7-10.

## Phase A: correlation, metrics, logs (no new dependencies)

- [ ] 1. Inventory: add "PA telemetry inventory" to `docs/runbook.md`. It lists every existing PA series and log line (`mctl_pa_run_phase_seconds`, `mctl_pa_job_failures_total`, `mctl_pa_updates_total`, `mctl_pa_outbox_total`, `mctl_pa_callback_answers_total`, `mctl_pa_webhook_*`, `pa run timing`, `pa worker: job finished`) and the shared `mctl_agent_*` series, and marks which stay untouched. DoD: every name matches `internal/metrics`; `docs/runbook_test.go` passes.
- [ ] 2. Correlation context (depends on 1): `internal/pa/trace.go` with `newRunContext(sampled)`, `parseRunContext` and `attemptSpanID`. Add the `pa_jobs.trace_context` column via `addColumnIfMissing`, appended last in `migratePAJobs`. Add `jobs.Job.TraceContext` and `jobs.EnqueueRequest.TraceContext`, read in `scanPAJob` and every job select (including `ExpirePAJobs`). `RunLoop.EnqueueRun` fills it, with the sampled flag from the tracing config (`PA_TRACING_ENABLED` and a draw against the ratio; `00` whenever tracing is disabled, which is the default). Add config parsing for `PA_TRACING_ENABLED` (default false) and `PA_TRACE_SAMPLE_RATIO` (default 1.0, range [0,1], invalid values refused) in `internal/config`. DoD: AC1, AC2, AC3, AC5 and AC6 have tests; no inbound header is read.
- [ ] 3. Claim wire field (depends on 2): add `TraceParent string json:"trace_parent,omitempty"` to `claimResponse` (`internal/pa/runloop.go`) and to the worker's claim type (`internal/agentworker/parunner.go`). The value is the attempt-scoped context, never `j.TraceContext` (the #1524 defect). DoD: AC4; old-worker/new-server and new-worker/old-server wire tests both pass.
- [ ] 4. Server metrics (depends on 2): add the `delivery` phase to `metrics.PARunPhases` and `pa.RunPhases()`. Add `OutboxItem.CreatedAt`, read from `pa_outbox.created_at_ms`, and observe delivery in `deliverItem`. Replace `runTimer.drop` with `ended(job, outcome)` and `fenced(job)`. Add `mctl_pa_run_unanswered_seconds{outcome}` and `mctl_pa_run_observations_total{completeness,reason}`, recorded only after a conditional terminal update that affected the row. DoD: AC7, AC8, AC9, AC11, AC12, AC13 and AC17; label-set equality tests in the style of `TestPARunPhaseLabels`.
- [ ] 5. Worker metrics and log (depends on 3): add `mctl_pa_worker_stage_seconds{stage,result}` in `internal/metrics`, observed in `PAWorker.chat`, `callTool` and `reply`. Add `trace_id`, `model_ms`, `tool_ms`, `model_calls` and `tool_calls` to `pa worker: job finished`. DoD: AC10; absent stages leave no sample and no field.
- [ ] 6. Server log correlation (depends on 2): add `trace_id` to `pa run timing` and to the `recordFailure`, `stopRun` and `droppedNotice` logs. Review `internal/audit/redact.go`. DoD: AC22 with a test that captures slog output for claimed -> replied with a valid context (the #1524 agy P3 finding); the #1446 contract table in design.md is checked against the code (AC25).

## Phase B: spans (default off)

- [ ] 7. `internal/telemetry` (depends on 2): `Setup` with `otlptracehttp` (v1.47.0), a bounded `BatchSpanProcessor` that drops on overflow, a short export timeout, `paSampler`, `paIDGenerator` and `mctl_pa_trace_spans_dropped_total`. No global provider and no propagator. Wire it in `cmd/server/main.go` and `cmd/agent-worker/main.go` with shutdown on exit. The sampler honours the sampled flag stored in Phase A. DoD: AC14, AC15 and AC18; a `Setup` error degrades to no-op (AC19).
- [ ] 8. Server spans (depends on 4, 7): `pa.job`, `pa.update`, `pa.queue`, `pa.attempt`, `pa.turn`, `pa.tool.dispatch`, `pa.mcp.call`, `pa.reply` and `pa.delivery`, built only through `runAttrs`. Instrument `webhook.go`, `runloop.go` (`serveClaim`, `serveTurn`, `serveReply`, `serveDraft`, `release`, `stopRun`, `recordFailure`), `connector/execute.go` (`Execute`, `dispatchRecorded`, `refuse`), `outbox.go` and the `ExpirePAJobs` caller. DoD: AC16, AC19 and AC20; the span tree and owners match design.md; no error strings are recorded.
- [ ] 9. Worker spans (depends on 3, 7): `pa.worker.model_call` and `pa.worker.tool_call`, parented only on the claim's `trace_parent`, with one context per job. DoD: AC21; a worker with no field, or with the flag off, emits nothing.
- [ ] 10. Runbook (depends on 6, 8): add "Query one PA run" with Loki, Tempo and PromQL p50/p95/p99 examples, sampling, the kill switch, the meaning of absent and partial observations, and the enablement preconditions. DoD: AC23 is documented; `docs/runbook_test.go` passes; examples use no real ids.

## After merge (not part of this implementation)

- [ ] 11. Enablement preconditions: confirm and record retention, RBAC, isolation and deletion/expiry for the target tenant. DoD: the owner accepts the values.
- [ ] 12. Preview enablement gitops PR (`otel.enabled: true`, `PA_TRACING_ENABLED: "true"` on `labs/mctl-telegram-preview` and `labs/agent-worker-pa-preview`). It needs a separate owner approval. Depends on 11.
- [ ] 13. Unblock #1446: comment on #1446 with the merged contract table so its proposal can be re-pinned. Dashboards are coordinated with #1446 and mctlhq/mctl-gitops#3004 (on HOLD).

## Tests

### Required before merge (per phase)

Phase A
- [ ] T1. `trace.go`: fresh contexts differ and parse. The parser rejects empty input, wrong length, version not `00`, upper-case hex, all-zero ids and flags other than `00`/`01`. `attemptSpanID` is deterministic, differs per attempt and is never zero.
- [ ] T2. Sampled flag: with tracing disabled every new job stores flags `00`. With tracing enabled and ratio 0 it stores `00`, and with ratio 1 it stores `01` (AC2).
- [ ] T3. Migration: `pa_jobs` migrates on SQLite and Postgres via the existing `internal/db` migration tests. Old rows read `''`. Enqueue and claim round-trip the stored value.
- [ ] T4. Claim: `trace_parent` has the job's trace id and the derived attempt span id, not the stored root span id. Attempt 2 of the same job has the same trace id and a different span id. A pre-migration row gets no field (AC4-AC6).
- [ ] T5. Untrusted metadata: webhook and run-loop requests carrying forged `traceparent`, `tracestate` and `baggage` headers never change the stored or returned context.
- [ ] T6. Absent and partial: a no-tool run has no `tool` phase or `tool_call` stage. An undelivered reply has no `delivery` sample. Unknown `created_at` gives `partial/unknown_created_at`. A terminal transition with no timer entry gives `partial/timer_missing`. A pre-migration row gives `missing/no_trace_context`. Nothing is observed as 0.
- [ ] T7. Dedup and fencing: reply racing cancel records one terminal observation. A fenced `StillRunning` or a stale reply records no unanswered or terminal observation. Release modes, HTTP statuses and failure reasons are unchanged against a golden table.
- [ ] T8. Cardinality: after the existing e2e harnesses (`worker_e2e_test.go`, `worker_tools_e2e_test.go`, `worker_approval_e2e_test.go`), gather the registry and assert that every new or extended family's label values are subsets of the closed sets.
- [ ] T9. Logs: slog capture asserts `trace_id` on `pa run timing`, `pa worker: job finished` and the failure logs, and that no new key carries a fixture principal id (`Alice`/`Bob`) or message text.
- [ ] T10. Wire compatibility: an old worker against a new server, and a new worker against an old server, both complete runs.

Phase B
- [ ] T11. Propagation with `tracetest.SpanRecorder`: success with a tool, no tool, denied tool, approval_pending, turn timeout, and retry (release, then attempt 2). Each case gives one trace per job with the expected names, parentage, sibling attempts and outcomes. `pa.job` carries the stored root span id.
- [ ] T12. Isolation: concurrent `Alice` and `Bob` jobs (`WithConcurrency(2)`) never share a trace id or a parent.
- [ ] T13. Redaction and no leakage: every recorded attribute key is in the `runAttrs` allowlist. Downstream MCP requests (`connector/mcpclient_test.go`), worker provider requests and Bot API requests carry no `traceparent`, `tracestate`, `baggage`, trace id or job id.
- [ ] T14. Collector failure and kill switch: with a blackholed endpoint, `serveClaim`, `serveReply` and `deliverItem` stay within a small latency bound and still succeed, and drops are counted. A forced `Setup` error or an unparsable stored context leaves outcomes unchanged. With `PA_TRACING_ENABLED=false` no exporter starts and no connection is opened.
- [ ] T15. Unchanged semantics: the `internal/pa`, `internal/pa/connector`, `internal/pa/jobs`, `internal/db` and `internal/agentworker` suites pass with tracing on and off.

### Required before pilot GO (not merge)

- [ ] P1. Restart before and after claim: still one trace per job, and the observations are `partial`.
- [ ] P2. Split replica (two in-process servers, one database): one `pa.job` span from the winner, a `partial` attempt span, no duplicate observation.
- [ ] P3. Retry, fencing and lease-expiry matrix across processes.
- [ ] P4. Retention, RBAC and deletion recorded and accepted (task 11).

## Rollback

- Tracing: `PA_TRACING_ENABLED=false`, or `otel.enabled: false` in gitops, then a rollout. No code change is needed.
- Code: revert the Phase B PR, then the Phase A PR if needed. They are independent in that order. The `trace_context` column is additive and older binaries ignore it, so leave it in place. If #1446 has merged on top, revert it first or keep the column, because #1446 depends on the migration order.
- Metrics: the new families disappear with the revert. `mctl_pa_run_phase_seconds` keeps its original phases, so existing queries keep working.
