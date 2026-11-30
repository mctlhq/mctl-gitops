# Design: issue-1446-feat-pa-provider-model-identity-token-us

## Current state

Pinned base: `c125d7f3cc1cfbf86d03ad1be8c79cecab720c31` (merge of PR #1570, the
#1566 tracing work). #1445 was superseded by #1566, which is merged, so the
sequencing precondition in the issue is met at this SHA; implementation still waits
for independent review and fresh owner approval of this proposal.

Worker (`cmd/agent-worker`, `internal/agentworker`):
- `cmd/agent-worker/pa_mode.go` `openAIClientFromEnv` reads `AGENT_MODEL`,
  `AGENT_OPENAI_BASE_URL`, `MODEL_INPUT_USD_PER_MTOK`, `MODEL_OUTPUT_USD_PER_MTOK`;
  `paWorkerFromEnv` refuses non-positive prices and builds `PAWorker{Model, Prices,
  Stages}`.
- `internal/agentworker/prices.go`: `Prices{InputUSDPerMTok, OutputUSDPerMTok}` and
  `Cost(ChatUsage)`. No price version or source.
- `internal/agentworker/openaiclient.go`: `ChatUsage{PromptTokens,
  CompletionTokens}`; `ChatResult{Message, Usage, UsageReported, FinishReason}`.
  `UsageReported` is false when `usage` is absent or both counts are zero. The
  response's top-level `model` field is not decoded. `ProviderError` keeps only
  status and `RetryAfter`, never the body.
- `internal/agentworker/openaistream.go`: streaming path, `stream_options.
  include_usage`; same `UsageReported` rule; `model` not decoded.
- `internal/agentworker/parunner.go` `run`: per model call,
  `cost += w.Prices.Cost(res.Usage)` when reported, else `costKnown = false`; the
  final reply sends `cost_usd` only when `costKnown`. `chat` retries 429/5xx up to
  `paModelAttempts = 4`, each attempt behind its own `/turn`; a failed attempt adds
  nothing to `cost` and does not clear `costKnown`.
- `internal/agentworker/pastages.go` (#1566): `paStageRun` per job in the context
  (`withPAStageRun`), `observeStage` feeds `mctl_pa_worker_stage_seconds` and run
  totals; `attrs(traceParent)` adds `trace_id`, `model_ms`, `model_calls`,
  `tool_ms`, `tool_calls` to the `pa worker: job finished` / abandoned log lines
  (parunner.go around line 496-506). It explicitly never records zero for a stage
  that did not happen.

Server (`internal/pa`, `internal/db`, `internal/metrics`):
- `internal/pa/runloop.go` `replyRequest{Text, CostUSD *float64, FailReason}`,
  decoded with lenient `json.Unmarshal` (unknown fields ignored, unlike the
  `DisallowUnknownFields` decode at line ~1320). `cost_usd` with `fail_reason` is
  refused. It warns `pa reported cost above the reservation` and calls
  `store.FinishPAJob(... CostUSD: cost (-1 = unreported), MinTurnUSD ...)`.
- `internal/db/pa_jobs.go`: `pa_usage(job_id, attempt, principal, reserved_usd,
  cost_usd, reported_cost_usd, status, ...) UNIQUE(job_id, attempt)`.
  `FinishPAJob` settles with `jobs.Settle(reported, reserved, max(turns,
  toolCalls+1), minTurn)` in one `UPDATE ... WHERE status = reserved`; a second
  finish finds no reserved row and returns `jobs.ErrBudget`. `paWindowSums` reads
  `cost_usd`/`reserved_usd`. `migratePAJobs` ends with the #1566 `trace_context`
  column and the comment "later PA migrations are ordered after it".
- `internal/pa/jobs/jobs.go` `Settle`: reported capped at `SettleFactor x
  reserved`, unreported = reservation, floor `turns x minTurn`.
- `internal/pa/timing.go` (#1566): `pa run timing` log with `trace_id`, phase
  histograms `mctl_pa_run_phase_seconds`.
- `internal/metrics/pa.go`: closed PA label sets (`PAWorkerStages`,
  `PAWorkerResults`, ...); `internal/metrics/metrics.go`: shared agent usage
  counters `AgentUsageCostUSDTotal{runner,model}`, `AgentUsageTokensTotal{direction,
  model}` fed only by `internal/agentapi/events.go` (managed/own runtime,
  `agent_usage` via `db.RecordAgentJobUsage`, #580/#583/#1091). The model label is
  bounded by `Registry.UsageModel(model, mayClaim)` (16 slots + `other`/`unknown`).
  PA runs feed none of these.
- `internal/audit/redact.go` `sensitiveKeys` redacts `text`, `body`, `payload`,
  API keys, etc. in slog.

Gap: no model identity, no token counts, no attempt/usage coverage, no cost basis or
price provenance, and no server-side record tying the worker's figure to the
settlement except `reported_cost_usd`.

Deployed state checked:
- `/workdir/mctl-gitops/platform-gitops/services/labs/agent-worker-pa-preview/values.yaml`:
  `replicaCount: 1`, image tag `main-c125d7f` (the pinned SHA), `AGENT_WORKER_PA:
  "true"`, `AGENT_PA_STREAMING: "true"`, `AGENT_MODEL:
  "deepseek-ai/DeepSeek-V4.1-Flash-1017"` through a Cloudflare AI Gateway
  `custom-nebius` base URL, `MODEL_INPUT_USD_PER_MTOK: "0.30"`,
  `MODEL_OUTPUT_USD_PER_MTOK: "1.20"`. No `MODEL_PRICE_SOURCE` or
  `MODEL_PRICING_BASIS` (they do not exist yet).
- `.../services/labs/agent-worker-pa/values.yaml`: `replicaCount: 1`, tag
  `0.156.0`, same model, gateway and prices.
- `.../services/labs/mctl-telegram-preview` exists (server side of the preview);
  its values were not needed for this design and were not read.
- mctl MCP tools (`mctl_get_service_logs` etc.) were not called in this run, so the
  live content of the `pa worker: job finished` line was not observed; it is
  described from code. Recorded under Open questions.

## Proposed solution

Three layers, each observational and each written after the existing decision it
observes.

### 1. Provider response fields (agentworker client)

- Extend `ChatUsage` with optional detail pointers, decoded from the
  OpenAI-compatible shape:
  `PromptTokensDetails *struct{ CachedTokens *int "cached_tokens" }`,
  `CompletionTokensDetails *struct{ ReasoningTokens *int "reasoning_tokens" }`.
  `Prices.Cost` is unchanged (still prompt x input + completion x output), so the
  budget estimate does not move.
- Add `ChatResult.ReturnedModel string`, decoded from the top-level `model` field in
  `ChatPA` and from the first chunk carrying `model` in `ChatPAStream`. Sanitized by
  a new `paSafeModel` (printable ASCII, max 128 bytes, else `""`).
- Negative or absurd values (any count < 0) mark that field unknown.

### 2. Per-run usage accounting on the worker (new `internal/agentworker/pausage.go`)

- `paUsageRun` lives beside `paStageRun` in the job context (`withPAUsageRun`), one
  per job, mutex-guarded, so concurrent jobs never share it.
- `chat` calls `w.observeAttempt(ctx, res, err)` after every provider attempt
  (success or failure), right where `observeStage(PAStageModelCall, ...)` is called
  today. It records: attempt outcome (`ok`, `rate_limited` for 429, `server_error`
  for 5xx, `timeout`, `cancelled`, `error`), usage presence, the returned-model
  class (`same`, `different`, `absent`), finish reason class (closed set:
  `stop`, `tool_calls`, `length`, `content_filter`, `other`, `none`).
- Totals: `attempts`, `reported_calls`, `unreported_calls`; `input_tokens` and
  `output_tokens` summed only over reported calls; `cached_tokens` and
  `reasoning_tokens` kept as known only if every reported call supplied them;
  `est_cost_usd` summed with the same `Prices.Cost` the run loop uses.
- Coverage: `complete` (all attempts reported), `partial`, `missing`. A failed 5xx
  attempt that is retried makes coverage `partial` even when the reply carries a
  `cost_usd`; this exposes the existing under-report without changing it.
- `Prices` gains `Source string` and `Basis string`. `pa_mode.go` reads optional
  `MODEL_PRICE_SOURCE` (bounded `[A-Za-z0-9._:-]{1,64}`, default `env`) and
  `MODEL_PRICING_BASIS` (`token` default, or `subscription`; anything else is a
  startup error). Cost basis in telemetry: `estimated` for `token`,
  `subscription` for `subscription`, `unknown` when coverage is `missing`. `actual`
  is a reserved value never emitted.
- The run loop's own `cost`/`costKnown` and every stop check are left exactly as
  they are. The usage run is a second, independent accumulator; a test pins that
  `cost_usd` sent on reply is byte-identical with and without it.

Worker metrics (worker `*metrics.Registry`, closed label sets in
`internal/metrics/pa.go`, a test keeps them equal to the agentworker constants as
`PAWorkerStages` does today):
- `mctl_pa_worker_model_attempts_total{model, returned, outcome, usage}`.
- `mctl_pa_worker_tokens_total{model, kind}` with kind `input|output|cached|
  reasoning`, added only for supplied fields.
- `mctl_pa_worker_estimated_cost_usd_total{model, basis}`.
- `mctl_pa_worker_run_usage_total{coverage, outcome}` (outcome = the existing
  `PAOutcome`).
- `model` is the configured model through `UsageModel(m, true)`; `returned` is the
  class, not the string, so the returned string never becomes a label.

Worker log: `attrs` of the finished/abandoned line gains `model` (configured),
`returned_model` (sanitized string, only when present), `attempts`,
`usage_coverage`, `input_tokens`/`output_tokens` (only when coverage is complete),
`cached_tokens`/`reasoning_tokens` (only when known), `est_cost_usd` (only when
complete), `cost_basis`, `price_source`. `trace_id` stays the #1566 link. No
`job`-level text, principal or conversation field is added.

### 3. Usage report to the server and ledger reconciliation

- The worker adds an optional `usage` object to the reply body (not to the
  `fail_reason` body, which stays unchanged):
  `{"model": "...", "returned_model_class": "same|different|absent",
  "attempts": n, "reported_calls": n, "input_tokens": n|null,
  "output_tokens": n|null, "coverage": "...", "cost_basis": "...",
  "price_source": "..."}`.
  An older server ignores it (lenient `json.Unmarshal`).
- `internal/pa/runloop.go`: `replyRequest.Usage *paUsageReport`. A new
  `validUsage` checks closed vocabularies, bounded strings and non-negative ints;
  a failing report is dropped with a `slog.Warn("pa usage report dropped",
  "job_id", ...)` and the reply proceeds exactly as today. It is never part of the
  `invalid` decision.
- `jobs.FinishRequest` gains `Usage *jobs.UsageReport`. `FinishPAJob` writes the
  telemetry columns in the same `UPDATE pa_usage ... WHERE status = reserved` that
  settles, so a duplicate reply (`n != 1` -> `ErrBudget`) writes nothing.
- Migration in `migratePAJobs`, appended after `trace_context` with
  `addColumnIfMissing`: `pa_usage.model TEXT NOT NULL DEFAULT ''`,
  `pa_usage.input_tokens` and `pa_usage.output_tokens` (nullable integer),
  `pa_usage.usage_coverage TEXT NOT NULL DEFAULT ''`,
  `pa_usage.cost_basis TEXT NOT NULL DEFAULT ''`,
  `pa_usage.price_source TEXT NOT NULL DEFAULT ''`. NULL means not reported.
  `paWindowSums` and every other existing query are untouched. Rows keep the
  existing `PAUsageRetention` and account-deletion paths.
- After a successful commit, the run loop records server metrics once:
  `mctl_pa_run_settled_usd_total{basis}` and a histogram
  `mctl_pa_run_settled_usd{basis}`, where basis is derived by a pure function
  `jobs.SettleBasis(reported, reserved, turns, minTurn)` mirroring `Settle`
  (`reported`, `capped`, `floor`, `reservation`);
  `mctl_pa_run_usage_reports_total{coverage}` (`none` when no report);
  `mctl_pa_run_tokens_total{direction, model}` with model through
  `UsageModel(m, true)` on the server registry (shared 16-slot bound with agent
  usage; acceptable since the same pool credential class reports both).
  `pa run timing` (timing.go) is not changed; the settle log line
  gains `settle_basis` and `usage_coverage` only.

Reconciliation contract (documented in `docs/agent-runtime/pa-usage-telemetry.md`):
`settled cost_usd` = `Settle(reported_cost_usd)`; `reported_cost_usd` = sum of
`est_cost_usd` of reported calls when coverage is `complete`; with `partial`
coverage the ledger is a lower bound plus the per-turn floor; retries are counted as
attempts, never as extra runs; held/abandoned reservations carry no worker usage
(their worker-side figures are in the abandoned log line only).

## Alternatives

1. Worker-only telemetry (metrics and logs, no server or DB change). Smallest, but
   the ledger row could not be reconciled with what the worker saw except by
   joining Loki lines on `job_id`, and a scrape gap loses the metric. Dropped
   because the acceptance asks for reconciliation with the existing ledger.
2. Reuse `agent_usage` / `RecordAgentJobUsage` and the `AgentUsage*` counters. That
   ledger is keyed on `agent_jobs`, fences on that table's attempts, and feeds the
   managed budget; writing PA rows there would mix two budget domains and risk
   double counting in `usageSums`. Dropped; only `UsageModel` is reused.
3. Per-call rows in a new `pa_model_calls` table. Most detailed, but adds a write per
   attempt, a new retention/deletion path for principal-keyed data, and a larger
   migration overlap with #1566. Dropped in favour of per-attempt totals on the
   existing `pa_usage` row; per-call detail stays in bounded metrics.

## Platform impact

- Migration: six additive `addColumnIfMissing` columns on `pa_usage`, ordered after
  `trace_context`; SQLite and Postgres; no backfill, defaults/NULL mean "not
  reported". Old rows read as unreported.
- Compatibility: new worker -> old server: `usage` is ignored. Old worker -> new
  server: no `usage`, telemetry columns empty, coverage counted `none`. Roll out in
  either order; server first is preferred.
- Resources: a handful of bounded series (model <= 18 values; other labels closed
  sets); one extra small JSON object per reply; no extra DB round trip.
- Risks and mitigations:
  - Telemetry altering budget: the run loop's `cost` path and `jobs.Settle` are not
    touched; tests pin reply `cost_usd`, settled `cost_usd`, `paWindowSums` and stop
    outcomes unchanged across usage shapes.
  - Label explosion from a provider-returned string: returned model is a class in
    labels; the string only appears sanitized in one log field.
  - Private data leakage: no new field carries text or identifiers; a redaction test
    runs the full worker against a fake provider and greps logs/metrics for
    synthetic message text and principal ids; new keys are reviewed against
    `internal/audit/redact.go`.
  - Overlap with #1566: shares `pastages.go` context plumbing and the finished log
    line; changes are additive to `attrs` and keep its "never zero for missing"
    rule.
- No gitops change, deployment, preview enablement, pilot activation or live
  provider call is part of this proposal.
