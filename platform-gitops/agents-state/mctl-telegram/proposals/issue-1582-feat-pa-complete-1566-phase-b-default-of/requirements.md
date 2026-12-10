# PA tracing Phase B: default-off OTel spans, drop accounting and the "Query one PA run" runbook (completes #1566)

## Context

Issue #1582 continues #1566 (same P0 scope, not a new P0). Phase A of the #1566 proposal
(`platform-gitops/agents-state/mctl-telegram/proposals/issue-1566-feat-pa-end-to-end-tracing-and-stage-lat/`,
status `merged`) landed in mctlhq/mctl-telegram#1570 at `c125d7f3`. It added:
- the server-generated correlation context `pa_jobs.trace_context` (`internal/pa/trace.go`);
- the attempt-scoped `trace_parent` claim field;
- stage metrics (`delivery` phase, `mctl_pa_run_unanswered_seconds`,
  `mctl_pa_run_observations_total`, `mctl_pa_worker_stage_seconds`);
- `trace_id` on the run logs;
- the "PA telemetry inventory" runbook section.

That historical proposal, its PR and its grant are kept as they are and are not reused. This
proposal covers only what Phase A left open:
- Phase B tasks 7-10;
- ACs 14-16, 18-21, 23 and 24;
- tests T11-T15;
- the three P3s that #1570 deferred.

Its effect is to make the stored context visible in Tempo, while keeping it inert by default and
unable to change any PA decision.

The proposal is re-pinned to mctl-telegram main `930d2036` (release 0.157.0, 2026-11-30). That
commit contains:
- #1570 (Phase A);
- #1574 (#1446 usage telemetry, merge `28b3e48c`);
- #1576 (#1572, `db.MigrateCached` test speed-up);
- #1578 (scoped `pg_indexes` reads);
- #1569, #1571 and #1575 (docs).

#1446 is merged, so the order "#1566 before #1446" from the Phase A design no longer applies.
Phase B must now preserve #1446's usage, settlement and accounting semantics, not the other way
round.

Implementation stays on HOLD until three things happen:
- an independent evidence-based review of this proposal;
- a fresh content-bound human approval through the normal DevLoop gates;
- the gates of ADR 0011 (`docs/adr/0011-personal-assistant.md`) and #1319.

## User stories

- AS a platform operator I WANT to open one sampled PA run in Tempo by the `trace_id` already in its logs SO THAT I can see the queue, attempt, turn, tool, reply and delivery spans of that run without reading message content.
- AS the PA owner I WANT tracing to be off by default, isolated from every non-PA code path and unable to change a PA decision SO THAT ADR 0011 and the #1319 gates stay intact even if the Collector is down or misconfigured.
- AS an on-call engineer I WANT a runbook that goes from Loki `job_id` to `trace_id` to Tempo to PromQL, and that explains sampling, absent and partial observations and the kill switch SO THAT I can investigate a slow or failed run quickly.
- AS a reviewer I WANT every AC of this phase mapped to an implementing symbol and a named test, with the deferred #1570 P3s explicitly resolved SO THAT the work cannot be reported complete while it is partial (the #1524 failure).
- AS the #1446 owner I WANT Phase B to leave usage, cost, settlement and their metric families and log fields unchanged SO THAT accounting stays correct.

## Acceptance criteria (EARS)

The AC ids continue the #1566 numbering so that the coverage table maps one to one. AC1-AC13,
AC17, AC22 and AC25 were delivered by #1570 and are not repeated. AC26-AC32 are new in this
proposal.

Provider, exporter and default-off
- AC14. WHILE tracing is disabled THE SYSTEM SHALL construct no SDK `TracerProvider`, span processor or OTLP exporter, start no telemetry goroutine and open no network connection. Tracing is disabled in any of these cases: `PA_TRACING_ENABLED` unset or `false`; `OTEL_EXPORTER_OTLP_ENDPOINT` empty; `OTEL_SDK_DISABLED=true`. PA behaviour SHALL be byte for byte what it is on `930d2036`.
- AC15. WHILE tracing is enabled THE SYSTEM SHALL record only spans whose trace is rooted in a stored PA context with the sampled flag `01`. It SHALL NOT call `otel.SetTracerProvider` or `otel.SetTextMapPropagator`, and SHALL NOT use `otelhttp`. Every non-PA span site (for example `internal/mcp/audit_span.go`) SHALL therefore keep seeing the global no-op provider.
- AC18. IF the Collector is unreachable, slow, blackholed or refusing data THEN THE SYSTEM SHALL drop spans from a bounded in-memory queue and count every dropped span in `mctl_pa_trace_spans_dropped_total`. That covers spans dropped on queue overflow and spans in a batch whose export failed or timed out. Export SHALL use a fixed short timeout and no retry. No webhook, claim, turn, tool, reply, draft or outbox path SHALL block on it.
- AC19. IF any tracing operation fails (setup, exporter construction, span creation, context parse, export or shutdown) THEN THE SYSTEM SHALL leave unchanged: authorization, consent, catalog pin, egress, budget, lease and fencing decisions; HTTP status codes and stop labels; job results; usage settlement; Telegram delivery. A `Setup` failure SHALL be logged once with a fixed message and SHALL degrade to the no-op provider. It SHALL never fail start-up.

Spans and parentage
- AC26. WHILE tracing is enabled THE SYSTEM SHALL build each PA span's parent only from trusted state. On the server, that is the job row named by the verified pa-job token (`jobs.Ref`) or by a conditional terminal update. On the worker, that is the claim response's `trace_parent`. The span tree SHALL be the one in design.md (`pa.job`, `pa.update`, `pa.queue`, `pa.attempt`, `pa.turn`, `pa.tool.dispatch`, `pa.mcp.call`, `pa.reply`, `pa.delivery`, and on the worker `pa.worker.model_call`, `pa.worker.tool_call`, `pa.worker.reply_post`). `pa.job` SHALL carry the stored root span id. `pa.attempt` SHALL carry `attemptSpanID(trace, root, attempt)`. `pa.job` SHALL be ended exactly once, by the process whose conditional terminal update affected the row.
- AC16. WHILE any PA span is produced THE SYSTEM SHALL set only attribute keys from the `runAttrs` allowlist (design.md), with typed values. It SHALL exclude:
  - message text, prompts, tool arguments, tool results and model output;
  - principal, chat, conversation and update ids, and handles;
  - OAuth and pa-job tokens, and API keys;
  - model name, token counts and cost (those remain #1446 telemetry);
  - error strings: errors are recorded only as span status `Error` with a closed reason label, and `span.RecordError` is never called.
- AC20. THE SYSTEM SHALL NOT send `traceparent`, `tracestate`, `baggage`, trace ids, span ids or job ids to downstream MCP servers (`internal/pa/connector/mcpclient.go`), the model provider or AI gateway (`internal/agentworker/openaiclient.go`), the Telegram Bot API, or the PA server routes the worker calls.
- AC21. WHILE two or more jobs run at once (production `AGENT_WORKER_CONCURRENCY` is 5) THE SYSTEM SHALL keep each job's worker spans under that job's own claim context, with no shared or leaked parent.

Deferred #1570 P3 dispositions
- AC27. WHEN a claim-failure cap, a deterministic claim failure or a `ReleaseCancel` cancels a job that has a stored context THE SYSTEM SHALL return a `jobs.Notice` whose `TraceContext` equals the stored value. A store test on SQLite and on a per-test Postgres schema SHALL assert this (P3 1: cancellation-notice trace context).
- AC28. WHEN `serveClaim` releases a claim before the token is handed out (load, `claimTools` or mint failure) and the release is terminal THE SYSTEM SHALL record one unanswered observation. Its outcome SHALL be `cancelled` or `failed`, and its duration SHALL run from this request's claim commit to the release. The terminal observation SHALL be classified from the locally held boundaries: `complete/none` or `partial/unknown_created_at`, never `partial/timer_missing`. A non-terminal release SHALL record nothing. The queue phase SHALL NOT be observed for a claim that was never handed out (P3 2).
- AC29. WHEN `scanPAOutbox` reads a row THE SYSTEM SHALL set `OutboxItem.CreatedAt` from `created_at_ms`, or leave it zero when `created_at_ms <= 0`. A store test on SQLite and on a per-test Postgres schema SHALL assert both cases (P3 3).

Preserving #1446 and Phase A
- AC30. WHILE Phase B code is present THE SYSTEM SHALL leave unchanged, with tracing on or off:
  - the `pa_usage` schema and the migration order in `migratePAJobs`;
  - the reply `usage` field and `parseUsage`;
  - `observeSettled` and its ordering before `timer.replied`;
  - the #1446 metric families (`mctl_pa_worker_model_attempts_total`, `mctl_pa_worker_tokens_total`, `mctl_pa_worker_estimated_cost_usd_total`, `mctl_pa_worker_run_usage_total`, `mctl_pa_run_settled_usd*`, `mctl_pa_run_usage_reports_total`, `mctl_pa_run_tokens_total`);
  - the usage fields of `pa worker: job finished`;
  - every Phase A metric family, label set and log field.

  Phase B SHALL add no database migration and no claim, turn, tool, reply or draft wire field.

Runbook, enablement and process
- AC31. WHEN Phase B merges THE SYSTEM's `docs/runbook.md` SHALL contain a "Query one PA run" section with:
  - Loki (`job_id` -> `trace_id`), Tempo (trace by id) and PromQL p50/p95/p99 per phase and worker stage;
  - sampling (`PA_TRACE_SAMPLE_RATIO` and the stored flag);
  - the meaning of absent and `partial` observations;
  - the drop counter;
  - the kill switch;
  - the enablement preconditions.

  The "PA telemetry inventory" SHALL list `mctl_pa_trace_spans_dropped_total` and the #1446 series. Examples SHALL use synthetic ids only. `docs/runbook_test.go` SHALL pass.
- AC23. IF retention, RBAC, access isolation and deletion/expiry for the `job_id` -> `trace_id` -> Loki/Tempo path have not been confirmed and recorded in `docs/runbook.md` THEN tracing SHALL NOT be enabled in any environment. This is an enablement precondition (task 11 / pilot P4), not a merge precondition, and this proposal does not activate it.
- AC24. WHEN an implementation PR for this proposal is opened THE delivery process SHALL list in the PR body every AC id of this proposal with its implementing symbol and test name. A PR SHALL claim completion only if every AC listed here has a passing test.
- AC32. WHEN a Phase B PR is opened THE delivery process SHALL reference mctlhq/mctl-telegram#1566 with `Refs` only, never a closing keyword, and SHALL list the remaining work: tasks 11-13 and pilot P1-P4. A partial PR SHALL also reference #1582 with `Refs`. #1566 is closed by a human after full acceptance is verified.

## Out of scope

- Any deployment, gitops runtime or config change (`otel.enabled`, `PA_TRACING_ENABLED`), preview enablement, pilot activation or live provider call. #1566 tasks 11 (enablement preconditions) and 12 (preview enablement PR) and pilot preconditions P1-P4 are documented and remain separate, separately approved steps.
- Anything Phase A delivered (AC1-AC13, AC17, AC22, AC25), apart from the AC28/AC29 P3 dispositions.
- #1577 follow-ups (shared `UsageModel` label slots; duplicated `priceSourcePattern` / `usagePriceSource`). These are #1446 review items, not tracing items.
- The pre-existing classification of claim-failure cancellation notices as `lease_expired` in `serveClaim` (see Open questions). Phase B mirrors the existing outcome and does not change failure reasons, alert templates or `mctl_pa_job_failures_total`.
- A platform-wide tracer, propagator or sampling policy, and spans for non-PA code (`mctlhq/.github#55`).
- Dashboards and alerts (mctlhq/mctl-gitops#3004 stays on HOLD), SLOs, Collector tail sampling.
- Queue depth and polling (#1430). Any change to ADR 0011 / #1319 semantics.
- Reusing the #1566 grant, the #1445 proposal or the #1524 branch.

## Open questions

- Pre-existing mislabel (found during this investigation, not fixed here). `ClaimPAJob` appends `backoffPAJob` notices (claim-failure cap or deterministic failure) to `res.Notices` (`internal/db/pa_jobs.go:430-455`). `serveClaim` (`internal/pa/runloop.go:664-670`) then records every `NoticeRunFailed` as `UnansweredLeaseExpired` and `jobs.FailureLeaseExpired`. A job cancelled on claim failure is therefore counted as a lease expiry. Changing this alters a failure reason and an admin alert, so it is a control-adjacent change. Recommendation: file a separate issue. Phase B spans use the same outcome the code records, so traces and metrics agree.
- AC28 disposition. The alternative is to keep the current `partial/timer_missing` with no duration and document it as intended, because a claim that was never handed out is arguably not a run. This proposal chooses to record it, because the boundaries are known locally. The reviewer should confirm.
- Dependency footprint. `otlptracehttp` pulls in `go.opentelemetry.io/otel/exporters/otlp/otlptrace`, `go.opentelemetry.io/proto/otlp` and, indirectly, `google.golang.org/grpc`, none of which are in `go.mod` today. The module cache in this run was empty, so the exact v1.47.0 graph and binary-size delta could not be observed. Task 1 records them.
- Tracer ownership. The PA-scoped, non-global provider in `internal/telemetry` assumes `mctlhq/.github#55` can replace it later. This is unchanged from #1566 and not yet confirmed by #55.
- Not observed in this run: Tempo/Loki retention, RBAC and deletion for the `labs` tenant (AC23), and whether the worker's `/metrics` is scraped. Both are enablement-time facts.
