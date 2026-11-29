# Design: issue-1446-feat-pa-provider-model-identity-token-us

## Current state

Repository examined: `mctlhq/mctl-telegram` at `8074a2b` (main). The tracing
successor #1566 is not in this tree: there is no trace id in `internal/pa` or in
`internal/agentworker`.

Worker side (`internal/agentworker`)
- `openaiclient.go`: `ChatUsage{PromptTokens, CompletionTokens}` and
  `ChatResult{Message, Usage, UsageReported, FinishReason}`. `chat()` decodes
  `choices[0].message`, `finish_reason` and `usage`. It does **not** decode the
  response's top-level `model`, `prompt_tokens_details` or
  `completion_tokens_details`. `UsageReported` is false when `usage` is absent or
  both counts are 0. `ProviderError` keeps only the status and Retry-After, never
  the body.
- `openaistream.go`: the streaming path sends `stream_options.include_usage`.
  It takes `usage` from the chunk that carries it, applies the same
  `UsageReported` rule, and returns an error when the stream ends without
  `[DONE]`.
- `prices.go`: `Prices{InputUSDPerMTok, OutputUSDPerMTok}.Cost(u)`. The price has
  no version or source.
- `cmd/agent-worker/pa_mode.go`: `openAIClientFromEnv` reads `AGENT_MODEL`,
  `AGENT_OPENAI_BASE_URL`, `MODEL_INPUT_USD_PER_MTOK` and
  `MODEL_OUTPUT_USD_PER_MTOK`. `paWorkerFromEnv` refuses non-positive prices
  ("a zero price would report every run as free").
- `parunner.go` `PAWorker.Run`:
  - Accumulates `cost += w.Prices.Cost(res.Usage)` when `res.UsageReported`, and
    otherwise sets `costKnown = false`.
  - Ends the run with `errPACostLimit` before another model call when the cost is
    unknown or at or above `Limits.MaxJobCostUSD`.
  - Replies with `cost_usd` only when the cost is known (`reply()`).
  - `chat()` runs up to `paModelAttempts = 4` provider attempts, each behind its
    own `/turn`, and retries 429 and 5xx. The usage of a failed attempt is never
    seen.
  - `reportAbandoned` sends only `fail_reason`.
  - The only per-job log is `pa worker: job finished` (job_id, attempt, outcome).
    This matches the Loki line cited in the issue.

Server side
- `internal/pa/runloop.go`: `replyRequest{Text, CostUSD *float64, FailReason}` is
  decoded with plain `json.Unmarshal`, so unknown keys are ignored. The body is
  capped at `maxReplyBody`, and an overflow is treated as a too-long answer with the
  cost unreported. A `fail_reason` report goes to `FailPAJob`. A reply goes to
  `FinishPAJob` with `CostUSD` (-1 when absent) and `MinTurnUSD`. A reported cost
  above `PerJobUSD` only produces `slog.Warn`.
- `internal/db/pa_jobs.go`:
  - The `pa_usage` table (`job_id, attempt, principal, reserved_usd, cost_usd,
    reported_cost_usd, status`, `UNIQUE(job_id, attempt)`) is the PA ledger.
  - A claim reserves `PerJobUSD`. `FinishPAJob` settles under the managed budget
    lock to `jobs.Settle(reported, reserved, max(turns, tool_calls+1), minTurn)`.
  - `FailPAJob`, `ExpirePAJobs` and cancellation hold the reservation at the full
    amount. `ReleasePAClaim` deletes the reserved row.
  - `pa_jobs.turns` counts admitted `/turn` calls.
  - `migratePAJobs` runs `CREATE ... IF NOT EXISTS` plus `addColumnIfMissing`.
- `internal/pa/jobs/jobs.go`: `Settle` (min(reported, SettleFactor x reserved),
  floored per turn). `FinishRequest.CostUSD < 0` means not reported.
- `internal/db/pa_convo.go` sweep: deletes `pa_usage` rows past `PAUsageRetention`
  (62 days). `internal/db/pa_account.go` keeps `pa_usage` on account deletion (no
  content) until the sweep removes it.
- Shared managed accounting (#580/#583, #1091): `internal/db/agent_usage.go` and
  `agent_schema.go`. `agent_usage` has `model, input_tokens, output_tokens`, and
  `internal/metrics/metrics.go` exposes `mctl_agent_usage_cost_usd_total{runner,model}`
  and `mctl_agent_usage_tokens_total{direction,model}`, with the model label bounded
  by `Registry.UsageModel` (`MaxUsageModelLabels = 16`, plus `other` and `unknown`).
  PA does not write `agent_usage` (owner decision 2026-11-18, recorded in the
  `pa_jobs.go` header), but `paWindowSums` and `usageSums` share the global day.
- `internal/metrics/pa.go`: PA collectors cover run phases
  (`mctl_pa_run_phase_seconds{phase}`), failures
  (`mctl_pa_job_failures_total{reason}`), updates, outbox and webhook. None covers
  model identity, tokens or cost.
- `internal/audit/redact.go`: `sensitiveKeys` already redacts `text` and the other
  sensitive keys. No new key added by this design carries content.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa-preview/values.yaml`:
  - replicaCount 1, image `main-8074a2b`, `AGENT_WORKER_PA: "true"`,
    `AGENT_PA_STREAMING: "true"`.
  - `AGENT_MODEL: deepseek-ai/DeepSeek-V4.1-Flash-1017`, served through a Cloudflare
    AI Gateway `custom-nebius` base URL, so the gateway can alias the model.
  - `AGENT_OPENAI_MAX_OUTPUT_TOKENS: 16384`, `MODEL_INPUT_USD_PER_MTOK: 0.30`,
    `MODEL_OUTPUT_USD_PER_MTOK: 1.20`. The prices are env-configured list prices
    with no recorded source.
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa/values.yaml`: replicaCount 0
  (inert), image `0.156.0`, with the same model and prices.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram-preview/values.yaml` and
  `mctl-telegram/values.yaml`: `PA_ENABLED: "true"`, `PA_BUDGET_USD_JOB: 0.25`,
  `_DAY: 20`, `_MONTH: 200`. `PA_MIN_TURN_COST_USD` is not set, so the code default
  `jobs.DefaultMinTurnUSD` (0.005, per `internal/config/config.go`) applies.
- `mctl_get_service_status(labs, agent-worker-pa-preview)`: Synced and Healthy,
  imageTag `main-8074a2b`.
- Not checked: Loki logs. The issue's sample (job 13, ~14s) is taken as reported.
  It does not say whether the gateway returns `model` or
  `prompt_tokens_details`. That is recorded under Open questions, and the design
  treats both as optional.

## Proposed solution

The approach is one record per provider attempt. The worker produces the records.
The server stores them in the existing finish or fail transaction and never lets
them influence a control decision.

### 1. Worker: capture (`internal/agentworker`)

- `ChatUsage` gains optional nested fields:
  `PromptTokensDetails *struct{CachedTokens *int}` (`prompt_tokens_details.cached_tokens`)
  and `CompletionTokensDetails *struct{ReasoningTokens *int}`
  (`completion_tokens_details.reasoning_tokens`). Pointers keep "absent" distinct
  from 0. `Prices.Cost` and `UsageReported` are unchanged.
- `ChatResult` gains `Model string`, decoded from the top-level `model` in
  `chat()` and from the first chunk in `openaistream.go` that carries a non-empty
  `model`. The value is sanitised to at most 128 bytes of printable ASCII and is
  otherwise empty.
- New file `internal/agentworker/pausage.go`:
  - `PAUsageCall` is the wire record. Its fields are `seq, round, provider_attempt,
    provider, configured_model, returned_model, identity, outcome, finish,
    input_tokens*, output_tokens*, cached_input_tokens*, reasoning_tokens*,
    cost_usd*, cost_basis, price_source, input_usd_per_mtok, output_usd_per_mtok`.
    `*` marks a nullable JSON field. It has no text fields.
  - `paUsageRecorder` appends one record per provider attempt.
- `PAWorker.chat()` records an attempt both on success and on each failed
  attempt. The outcome comes from the existing `ProviderError` mapping (the
  `paFailureReason` provider branches), from `stream_incomplete` when the stream
  ended without `[DONE]`, and from `deadline` on a context error. A failed
  attempt always has unknown usage. `Run` passes the recorder to `reply()`, and
  `reportAbandoned` adds `usage` to both bodies.
- The run-level `cost` and `costKnown` variables and the `errPACostLimit` check
  are **not** rewritten to use the recorder. They stay as they are, so the budget
  path is byte-identical. A unit test asserts that `sum(recorder known costs) ==
  cost` whenever `costKnown`.
- Model identity: `configured_model` is `OpenAIClient.Model`. `identity` is
  `match`, `alias` or `unknown`, as in the requirements.
- Price provenance: `Prices` gains `Source string`, read from `MODEL_PRICE_SOURCE`
  in `openAIClientFromEnv` (default `env:MODEL_INPUT_USD_PER_MTOK/MODEL_OUTPUT_USD_PER_MTOK`,
  at most 64 bytes, `[A-Za-z0-9:._/-]`). `AGENT_PROVIDER_LABEL` uses the same
  validation, with default `openai_compatible`.
- Log: one `slog.Info("pa worker: model usage", ...)` per record, at run end. It
  carries job_id, attempt, seq, round, provider_attempt, the provider and model
  labels, identity, outcome, finish, token counts, cost and basis, plus the #1566
  trace id once that exists. It carries no text and no principal.

### 2. Wire contract (`internal/pa/runloop.go`)

- `replyRequest` gains `Usage []wireUsageCall \`json:"usage,omitempty"\``. A
  `fail_reason` report may now carry `usage`. The existing rule that a fail report
  must not carry text or `cost_usd` is kept.
- `jobs.MaxUsageCalls = (DefaultMaxToolCalls + 1) * 4` bounds the array: one model
  call per tool round plus the answer, times `paModelAttempts`. The worker and the
  server share the constant, and a test keeps it equal to
  `agentworker.paModelAttempts`. `maxReplyBody` grows by
  `MaxUsageCalls * 512` bytes, so a maximum-length answer plus a full usage array
  is still not an overflow.
- Validation in a new pure function, `jobs.ValidateUsage(calls, admittedTurns)`.
  It checks enums against closed sets, requires non-negative integers or null,
  requires `cost_basis=unknown` to imply a null cost, and requires seq to be unique
  and 1..n. It refuses `len > admittedTurns` (every provider attempt is behind a
  `/turn`) and `len > MaxUsageCalls`. A failure only drops the telemetry. The reply
  or fail report proceeds unchanged and `mctl_pa_usage_records_total{result="rejected"}`
  increments.
- An older worker sends no `usage`, so nothing is stored and there is no change in
  behaviour. A newer worker against an older server has the field ignored by
  `json.Unmarshal`.

### 3. Storage (`internal/db/pa_jobs.go`)

New table, created in `paJobsSchema`:

```
pa_usage_calls(
  job_id, attempt, seq            -- PRIMARY KEY / UNIQUE (job_id, attempt, seq)
  round, provider_attempt INTEGER NOT NULL
  provider, configured_model, returned_model, identity, outcome, finish TEXT NOT NULL
  input_tokens, output_tokens, cached_input_tokens, reasoning_tokens INTEGER NULL
  cost_usd REAL NULL, cost_basis TEXT NOT NULL
  price_source TEXT NOT NULL, input_usd_per_mtok REAL NULL, output_usd_per_mtok REAL NULL
  created_at_ms INTEGER NOT NULL
)
INDEX idx_pa_usage_calls_created(created_at_ms)
```

The table has no principal column. A principal is reachable only through
`pa_jobs`, which the existing sweep deletes.

- `jobs.FinishRequest` and `jobs.FailRequest` gain `Usage []jobs.UsageCall`.
  `FinishPAJob` and `FailPAJob` insert the records **after** the existing
  settle or hold `UPDATE`, inside the same transaction. The insert uses
  `INSERT ... ON CONFLICT (job_id, attempt, seq) DO NOTHING`. When a row was not
  inserted, the stored row is compared with the new one: equal counts as
  `duplicate`, different counts as `conflict`. Neither aborts the transaction.
  An insert SQL error is the one exception. It is a store fault, and the
  transaction fails, as any other write fault there does today. To keep "telemetry
  cannot block a reply" literal, the insert runs in a SAVEPOINT on Postgres. A
  failure rolls back to the savepoint and counts `rejected`. SQLite gets the same
  effect from `SAVEPOINT`.
- The settle arithmetic, the `pa_usage` UPDATE statements and their
  `RowsAffected` checks are not touched. The record step runs only after they
  succeeded, so a run that settles today settles identically.
- Duplicate safety at every level:
  - A reply that is retried after a 503 finds the job no longer running
    (`beginRunningLocked` gives stale), so nothing is inserted twice.
  - The unique key covers any replay that does reach the insert.
  - A new attempt of the same job (re-claim) has a different `attempt`, so its
    records never mix with those of the earlier attempt.
  - Job totals sum over attempts. Ledger totals come from `pa_usage` rows, which
    are also per attempt, so the two cannot double count.
- Retention: add `DELETE FROM pa_usage_calls WHERE created_at_ms < $1`
  (`PAUsageRetention`) to the sweep list in `pa_convo.go`. Update the
  account-deletion comment in `pa_account.go`: the rows carry no principal and no
  content, so they follow `pa_usage`'s retention.

### 4. Reconciliation and run summary (`internal/pa`)

After a successful `FinishPAJob` or `FailPAJob` commit, the runloop computes a
summary from the accepted records:
- calls and attempts;
- the token sums per kind (only over non-null values, plus a count of nulls);
- `estimated_cost_usd`, which is the sum when every call is known and NULL
  otherwise;
- `known_partial_cost_usd`;
- `reconcile`: `match` when the estimated cost equals `reported_cost_usd` within
  1e-9, `mismatch` when it does not, and `unknown` when either side is NULL or the
  run was abandoned;
- `settled_cost_usd` taken from the ledger, for observation only.

It emits `slog.Info("pa run usage", job_id, attempt, ...)` and the metrics. This
runs after the commit and after the HTTP response, like `l.timer.replied`, so it
cannot slow or refuse the worker.

### 5. Metrics (`internal/metrics/pa.go`)

The new collectors are listed in requirements.md.
- `provider` is clamped to a closed set: `openai_compatible` or `other`.
- `model` goes through `Registry.UsageModel(model, true)`. The PA collectors share
  that registry's 16-slot bound with the managed counters, which is acceptable
  because the bound is global by design. The PA collectors use the returned model
  when the identity is `match` or `alias`, and the configured model when it is
  `unknown`.
- `identity`, `outcome`, `kind`, `basis` and `result` are closed constants, with
  label tests in the style of `TestPAFailureReasonLabels`.
- `mctl_pa_run_cost_usd{basis}` uses buckets
  `0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1`.

Wiring goes through a `UsageObserver` interface on `RunLoop`, mirroring
`PhaseObserver`, with a no-op default.

### 6. Queries and docs

- `docs/runbook.md` gets a "PA usage telemetry" section. It covers the cost per run
  SQL (join `pa_usage_calls` and `pa_usage` on `(job_id, attempt)`), the token
  aggregates per model and day, the PromQL for the metrics, the price-provenance
  rules (`MODEL_PRICE_SOURCE`, and that the cost is an estimate from env list
  prices), and the missing-data rules.
- `docs/agent-worker.md` documents the `usage` wire field and the new env vars.

### 7. Coordination with #1566 (tracing)

The proposal must be re-pinned to the #1566 merge SHA before implementation.
Expected overlaps, which task 1 resolves explicitly:
- `runloop.go` reply handling. Both proposals touch `handleReply`, and the summary
  log should carry #1566's trace id.
- `parunner.go` `chat()` and `Run`. #1566 likely wraps the model calls in spans. The
  call record should then attach to the span as attributes, not as a second
  timeline.
- The DB migration order in `paJobsSchema`.
- The metrics registry.

If #1566 already defines a per-call span carrying model and tokens, this design
narrows to the ledger table, reconciliation and the metrics, and does not
duplicate those attributes.

## Alternatives

1. **A separate `POST /api/pa/v1/jobs/usage` per model call.** This gives fresher
   data and survives a worker crash mid-run. It was rejected because it adds a
   route the pool token can drive, with its own fencing and gating surface. It
   also needs a second idempotency protocol, and it cannot be in the same
   transaction as the settlement, so reconciliation would be eventually consistent.
   Riding on the reply and fail report reuses the existing fencing (`runGate`,
   `beginRunningLocked`). A crash loses that run's telemetry, while the ledger still
   holds the full reservation. That trade-off is acceptable for observational data.
2. **Write PA usage into `agent_usage` (the shared managed ledger).** This was
   rejected by the owner decision of 2026-11-18 recorded in `pa_jobs.go`.
   `agent_usage.user_id` is an MCTL account, and its token columns default to 0,
   which would violate "no zero for missing usage".
3. **Logs only, with no table.** This is the cheapest option. It was rejected
   because the acceptance requires reconciliation with the ledger and run totals
   that can be queried. Loki retention and the log format are not a reconciliation
   source, and per-run cost is not queryable from metrics alone.
4. **Make the run cost the sum of the call records, replacing `cost` and
   `costKnown`.** This was rejected because it touches the budget-control path,
   which the issue forbids. Instead the equality is asserted in tests.

## Platform impact

- Migration: additive only. One `CREATE TABLE IF NOT EXISTS` and one index, for
  SQLite and Postgres. There is no backfill. Old rows have no call records and
  show as unknown.
- Backward compatibility:
  - The `usage` field is optional in both directions. Workers and servers can be
    rolled out in either order.
  - The new env vars default to safe values, and no existing env var changes
    meaning.
  - `maxReplyBody` only grows.
- Resources:
  - At most 36 small rows per attempt, usually 1-3.
  - About 7 new metric families. The model label is bounded at 18 values, provider
    at 2, and the other labels are small closed sets, so the series count stays
    under 2,000 in the worst case and is far lower in practice.
  - One extra insert inside an existing transaction, under the managed budget lock.
    That is a slightly longer lock hold, bounded by 36 rows, and the insert is
    batched in a single statement.
- Privacy: no text, principal or Telegram id is stored in the new table, metrics
  or logs. A test asserts this (T10). `returned_model` is provider-controlled, so
  it is sanitised and bounded. As a metric label it is also bounded by
  `UsageModel`.
- Risks and mitigations:
  - Telemetry blocking a reply. Mitigation: a savepoint, and a validation failure
    only drops the telemetry (T7).
  - Double counting across retries. Mitigation: the `(job_id, attempt, seq)` key,
    stale-reply fencing and per-attempt reconciliation (T6).
  - Cardinality blow-up from a hostile or misbehaving gateway model string.
    Mitigation: `UsageModel` slots and sanitisation (T9).
  - Drift from #1566. Mitigation: a mandatory re-pin and reconciliation in task 1.
  - Mistaking the estimate for billed spend. Mitigation: an explicit `basis` on
    every number, and runbook wording.
- No deployment, gitops change, preview enablement or live provider call is part of
  this change.
