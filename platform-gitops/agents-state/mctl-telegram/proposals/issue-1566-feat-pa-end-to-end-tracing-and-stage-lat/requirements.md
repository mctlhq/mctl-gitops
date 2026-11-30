# PA end-to-end correlation and stage latency across webhook, queue, model, MCP dispatch and reply (supersedes #1445)

## Context

Issue #1566 replaces #1445 as the entry point for this work. The #1445 proposal
(`platform-gitops/agents-state/mctl-telegram/proposals/issue-1445-feat-pa-end-to-end-tracing-and-stage-lat/`
in mctl-gitops) was moved to `rejected` on 2026-11-29. The cause was that its first implementation,
mctlhq/mctl-telegram#1524, was closed without merge because implementation was on HOLD. The
owner's GO of 2026-11-29 permits investigation and a fresh proposal only. Implementation stays on
HOLD until an independent review of this proposal, a fresh content-bound approval through ZITADEL
and the normal gates. Nothing here reuses the historical #1445 grant.

The scope is unchanged from #1445 (part of #1312, supports Phase 3 telemetry #1324). The goal is
one trusted, server-generated correlation context that follows a Personal Assistant (PA) run
through every stage: webhook acceptance and dedup, enqueue, claim and attempt, model calls, MCP
tool dispatch, reply delivery and the terminal outcome. Each stage gets its own queryable
duration and bounded labels. The MCTL OpenTelemetry/Tempo/Loki conventions are reused. Today
`internal/pa/timing.go` covers part of this only: replied runs seen by one replica, no delivery
stage, no worker-side model timing, and no id shared with the worker log. mctl-telegram installs
no tracer.

This proposal re-pins the #1445 design to current main (`8074a2b`). It keeps every amendment the
#1445 review register required. It also corrects the defects visible in #1524:
- the claim returned the stored root traceparent instead of an attempt-scoped parent;
- the sampled flag was hard-coded to `01` whatever the sampling decision;
- no test asserted the `trace_id` log field (agy review P3 on `timing.go:178`);
- the PR was reported complete with about three of twelve tasks done.

The work must merge before mctlhq/mctl-telegram#1446 (PA cost accounting), which touches the same
files, and it fixes the shared contracts that #1446 must re-pin to.

## User stories

- AS a platform operator I WANT to open one PA run by its job id or trace id and see each stage's duration SO THAT I can tell where a slow reply spent its time without reading message content.
- AS an on-call engineer I WANT p50/p95/p99 per stage plus failure, cancellation and lease-expiry outcomes SO THAT I can tell queue starvation from model, tool or Telegram delivery latency.
- AS the PA owner I WANT telemetry to carry no message text, prompts, tool arguments or results, Telegram principal/chat/user ids, handles or credentials SO THAT ADR 0011 (`docs/adr/0011-personal-assistant.md`) and the threat model stay intact.
- AS a reviewer I WANT each implementation PR to name the acceptance criteria it covers and prove each with a test SO THAT an incomplete implementation cannot be reported as complete, as happened with #1524.
- AS the #1446 implementer I WANT a fixed migration order, correlation key set, claim wire fields and metric family ownership SO THAT cost accounting can re-pin onto this change without conflicts.

## Acceptance criteria (EARS)

Correlation context
- AC1. WHEN the PA webhook accepts a new update and `RunLoop.EnqueueRun` inserts a job THE SYSTEM SHALL store, in the same transaction, a server-generated W3C traceparent in `pa_jobs.trace_context`. Its trace id (16 bytes) and root span id (8 bytes) SHALL come from `crypto/rand`, and neither SHALL be all-zero.
- AC2. WHEN the trace context is generated THE SYSTEM SHALL set the sampled flag (`01`) only if tracing is enabled and the per-job draw against `PA_TRACE_SAMPLE_RATIO` selects the job. Otherwise it SHALL set `00`. The flag SHALL never be a constant.
- AC3. WHEN any PA HTTP request arrives (webhook or `/api/pa/v1/jobs/claim|turn|tool|reply|draft`) THE SYSTEM SHALL ignore its `traceparent`, `tracestate` and `baggage` headers and any trace field in its body. It SHALL take run-loop trace context only from the job row named by the verified pa-job token (`jobs.Ref`: principal, job, attempt, digest).
- AC4. WHEN a job is claimed THE SYSTEM SHALL return `trace_parent` in the claim response. Its value SHALL be the attempt-scoped context: same trace id and flags, with the span id derived deterministically from (trace id, root span id, attempt). It SHALL never be the stored root context.
- AC5. WHEN a job is released, backed off or reclaimed THE SYSTEM SHALL keep the same trace id for every attempt. Every process SHALL derive the same attempt span id for the same attempt, so retries are siblings under `pa.job`.
- AC6. IF a job row has an empty or unparsable `trace_context` (rows from before the migration) THEN THE SYSTEM SHALL run the job unchanged, omit `trace_parent`, emit no PA span for it and classify its terminal observation as `missing`/`no_trace_context`.

Stage durations
- AC7. WHILE metrics are produced THE SYSTEM SHALL keep `mctl_pa_run_phase_seconds` and its existing phase semantics. It SHALL add the phase `delivery`, measured from the reply outbox row's `created_at_ms` to its terminal send outcome.
- AC8. WHEN a run ends without a reply (failed, cancelled, lease expired) THE SYSTEM SHALL observe its claim-to-end time in `mctl_pa_run_unanswered_seconds{outcome}` with `outcome` in {`failed`, `cancelled`, `lease_expired`}. This replaces the silent `runTimer.drop`.
- AC9. WHEN a request is refused as fenced or stale (`StillRunning`, digest/attempt mismatch) THE SYSTEM SHALL end only that request's own span with result `fenced`. It SHALL record no terminal or unanswered observation.
- AC10. WHEN the worker makes a model call, a tool call or a reply post THE SYSTEM SHALL observe the duration in `mctl_pa_worker_stage_seconds{stage,result}` on the worker's existing `/metrics` registry. It SHALL also log per-stage millisecond totals in `pa worker: job finished`.
- AC11. IF a stage did not happen or one of its boundaries is unknown (no tool call, no delivery yet, unknown creation time, boundary held by another replica or lost on restart) THEN THE SYSTEM SHALL record no observation, span duration or log field for it. It SHALL never record zero.
- AC12. WHEN a run reaches a terminal state THE SYSTEM SHALL count it once in `mctl_pa_run_observations_total{completeness,reason}`. `completeness` is one of {`complete`, `partial`, `missing`} and `reason` one of {`none`, `timer_missing`, `unknown_created_at`, `no_trace_context`}. The in-memory `runTimer` SHALL NOT be described or used as cross-replica coverage.
- AC13. WHEN several replicas, attempts or requests could observe the same terminal transition THE SYSTEM SHALL record the terminal observation and end `pa.job` exactly once, from the process whose conditional terminal update (`FinishPAJob`, `FailPAJob`, cancel release, `ExpirePAJobs`) affected the row.

Spans
- AC14. WHILE tracing is disabled (the default: `PA_TRACING_ENABLED` unset or `false`, or no `OTEL_EXPORTER_OTLP_ENDPOINT`) THE SYSTEM SHALL install no SDK tracer provider, start no exporter and open no connection. It SHALL behave as today apart from the additive column, the claim field, log fields and metrics.
- AC15. WHILE tracing is enabled THE SYSTEM SHALL record only spans rooted in a stored, sampled PA context. No other span in mctl-telegram SHALL start being sampled.
- AC16. WHILE any PA span, metric or log line is produced THE SYSTEM SHALL use only allowlisted attribute keys with typed values. It SHALL exclude message text, prompts, tool arguments and results, model output, principal, chat, conversation and update ids, handles, OAuth and pa-job tokens, and API credentials.
- AC17. WHILE metrics are produced THE SYSTEM SHALL use only closed label sets. Job ids, trace ids, attempts and tool names SHALL appear only in spans and logs, never as metric labels.
- AC18. IF the exporter or Collector is unreachable, slow or blackholed THEN THE SYSTEM SHALL drop spans from a bounded queue and count them in `mctl_pa_trace_spans_dropped_total`. It SHALL not block or fail the webhook, claim, turn, tool, reply, draft or outbox path.
- AC19. IF any tracing operation fails (setup, span creation, context parse, export) THEN THE SYSTEM SHALL leave authorization, consent, catalog pin, budget, lease and fencing decisions, job results and Telegram delivery unchanged.
- AC20. THE SYSTEM SHALL NOT send trace context, trace ids, span ids or job ids to downstream MCP servers, the model provider or the Telegram Bot API.
- AC21. WHILE two or more jobs run at once (worker `WithConcurrency` > 1) THE SYSTEM SHALL keep each job's spans under its own trace context.

Logs
- AC22. WHEN `pa run timing`, `pa worker: job finished` or a run-loop failure log is written for a job with a parsable context THE SYSTEM SHALL include `trace_id`. A test SHALL assert the field (the #1524 agy P3 finding).

Enablement and process
- AC23. IF retention, RBAC, access isolation and deletion/expiry for the `job_id` -> `trace_id` -> Loki/Tempo path have not been confirmed and recorded in `docs/runbook.md` THEN tracing SHALL NOT be enabled in any environment. This is an enablement precondition, not a merge precondition.
- AC24. WHEN an implementation PR for this proposal is opened THE SYSTEM's delivery process SHALL list in the PR body the acceptance criteria (AC ids) that the PR covers, with the test that proves each one. A PR SHALL claim completion only if it covers every AC of its phase (tasks.md).
- AC25. WHILE #1446 is unmerged THE SYSTEM SHALL own only the contracts listed in design.md "Coordination with #1446". It SHALL not add `pa_usage` columns, `usage_telemetry` or usage metric families.

## Out of scope

- Any deployment, preview enablement, gitops `otel.enabled` / `PA_TRACING_ENABLED` change, pilot activation or live provider call (owner GO 2026-11-29). The preview enablement PR is a later, separately approved step.
- Model accounting: tokens, cost, pricing, model identity (#1446). `pa_usage` and the `mctl_agent_*` series stay unchanged.
- Queue depth, oldest-job age and the polling design (#1430).
- A platform-wide tracer policy for non-PA parts of mctl-telegram, such as MCP tool calls in `internal/mcp` (`mctlhq/.github#55`).
- Any change to authorization, consent, catalog pin, egress, lease, fencing, budget or rate semantics (ADR 0011 and #1319 gates).
- A new table for per-stage timestamps.
- SLOs, alert thresholds and dashboards. Dashboards are coordinated with #1446 and mctlhq/mctl-gitops#3004, which stays on HOLD.
- Reopening #1524 or reusing its branch, its grant or its approval.

## Open questions

- Tracer provider ownership: `docs/runbook.md` assigns provider, exporter, propagator and sampling policy to `mctlhq/.github#55`. This proposal assumes a PA-scoped, default-off provider isolated in `internal/telemetry`, which #55 can replace later. The reviewer should confirm that #55 accepts this.
- Production sampling ratio. The default `PA_TRACE_SAMPLE_RATIO` is 1.0 while tracing is enabled. Whether production needs a lower ratio, or tail sampling of failures in the Collector, is decided at enablement.
- Tempo and Loki retention, RBAC and deletion for the `labs` tenant were not observable in this run (AC23).
- Whether the PA worker's `/metrics` is scraped. Gitops shows `agent-worker-pa` and `agent-worker-pa-preview` as long-running deployments with `replicaCount: 1`, but no scrape configuration was observed. #1446 argues that worker-side metrics lose runs to scrape gaps. Under this proposal the worker histogram is a lower bound, and the worker log fields (AC10) are the durable per-run record.
- Whether `pa run timing` is emitted on preview today. A 72h read of `labs/mctl-telegram-preview` logs (30 most recent lines) showed startup and sweep lines only, so this was not observed either way.
- Whether `job_id` in restricted traces and logs is acceptable. The issue allows ids in restricted traces and logs. This proposal keeps them out of metrics only.
