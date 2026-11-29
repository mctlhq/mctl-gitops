# Tasks: issue-1446-feat-pa-provider-model-identity-token-us

Gate: do not start until #1566 has merged, this proposal has been re-pinned to that
merge SHA, the proposal has been independently reviewed, and a fresh owner decision
bound to its content has been recorded. No deployment, gitops change, preview
enablement or live provider call is part of any task.

- [ ] 1. Re-pin to the #1566 merge SHA and reconcile overlaps. Diff
  `internal/pa/runloop.go`, `internal/agentworker/parunner.go`,
  `internal/db/pa_jobs.go` (`paJobsSchema`) and `internal/metrics/pa.go` against
  `8074a2b`, and record in the PR description how the call records attach to
  #1566's trace or spans. — DoD: the PR description names the trace-id field used in
  the logs and confirms there are no duplicate per-call attributes, no migration
  ordering conflict and no route-shape conflict.
- [ ] 2. Capture model identity and the optional token details (depends on 1). Add
  `ChatResult.Model`, plus `ChatUsage.PromptTokensDetails.CachedTokens` and
  `CompletionTokensDetails.ReasoningTokens` as pointers, in `openaiclient.go` and
  `openaistream.go`. Add the bounded sanitiser. — DoD: `Prices.Cost` and the
  `UsageReported` semantics are unchanged, the existing openaiclient and openaistream
  tests pass, and new decode tests cover present, absent, null and negative values.
- [ ] 3. Add price provenance and the provider label (depends on 2). Add
  `Prices.Source`, plus `MODEL_PRICE_SOURCE` and `AGENT_PROVIDER_LABEL` parsing with
  validation and defaults, in `cmd/agent-worker/pa_mode.go`. — DoD: invalid values
  fail at startup with a clear error, defaults keep the current env sets starting,
  and the docs list both variables.
- [ ] 4. Add the worker usage recorder (depends on 2, 3). Add `pausage.go`
  (`PAUsageCall`, `paUsageRecorder`, identity classification, closed outcome and
  finish sets). Record in `PAWorker.chat()` on every provider attempt. Send `usage`
  from `reply()` and `reportAbandoned`, and add the `pa worker: model usage` log line.
  — DoD: `cost`, `costKnown` and the `errPACostLimit` logic of `Run` are textually
  unchanged, and the recorder's sum equals `cost` whenever `costKnown`.
- [ ] 5. Add the shared contract in `internal/pa/jobs` (depends on 1). Add
  `UsageCall`, `MaxUsageCalls`, `ValidateUsage(calls, admittedTurns)`, the closed
  enum sets, and `Usage` fields on `FinishRequest` and `FailRequest`. — DoD: pure
  functions with table tests, and a test that ties `MaxUsageCalls` to the worker's
  `paModelAttempts` and `DefaultMaxToolCalls`.
- [ ] 6. Add the storage (depends on 5). Create `pa_usage_calls` in `paJobsSchema`
  for SQLite and Postgres. In `FinishPAJob` and `FailPAJob`, insert inside a
  savepoint after the existing settle or hold. Return the
  stored/duplicate/conflict/rejected counts. Add the sweep entry in `pa_convo.go`
  and the comment in `pa_account.go`. — DoD: the settle and hold SQL and
  `jobs.Settle` are unchanged, and the migration is idempotent on both dialects.
- [ ] 7. Wire the server (depends on 5, 6). In `runloop.go`, add
  `replyRequest.Usage`, allow `usage` on a fail report, grow `maxReplyBody`, validate
  and pass the records through. Compute the post-commit run summary, the
  reconciliation and the `pa run usage` log line, through a `UsageObserver`. — DoD:
  an absent `usage` gives byte-identical responses, and invalid `usage` never
  changes the HTTP status or the outcome of a reply or fail report.
- [ ] 8. Add the metrics (depends on 7). Add the collectors in
  `internal/metrics/pa.go` with closed label sets, the model label via
  `Registry.UsageModel`, and the provider clamp. — DoD: label-set tests, and a
  cardinality test under a flood of model strings.
- [ ] 9. Write the docs (depends on 7, 8). In `docs/runbook.md`, add the cost per run
  and token aggregate SQL, PromQL, the price provenance, the cost basis definitions
  and the missing-data behaviour. In `docs/agent-worker.md`, document the `usage`
  wire field and the env vars. — DoD: the doc tests (`docs/runbook_test.go` and any
  manifest tests) pass.

## Tests

All tests use fake providers (`httptest`) and synthetic ids only. There are no
live calls.

- [ ] T1. Normal usage: a single call with prompt and completion tokens, returned
  `model` equal to configured. The record has identity `match`, basis `estimated`
  and a cost equal to `Prices.Cost`, and the run reconciles as `match`.
- [ ] T2. Missing usage: `usage` absent, and also both counts 0. The record has
  usage NULL and basis `unknown`. The run's estimated cost is NULL, and no stored
  token column is 0. The reply carries no `cost_usd`, and settlement is still at the
  full reservation, as in `TestWorkerE2E_UnknownCostSettlesFull`.
- [ ] T3. Alias and unknown identity: a returned model that differs gives `alias`.
  Missing or oversized `model` gives `unknown` with a sanitised empty value.
- [ ] T4. Retry and timeout: 429, then 5xx, then success gives three records with
  provider_attempt 0..2. The failed records have usage unknown, and admitted turns
  equal 3. A context deadline gives outcome `deadline` and an abandon report that
  carries `usage`.
- [ ] T5. Partial usage: a stream ends without `[DONE]` after a usage chunk. The
  outcome is `stream_incomplete` and the basis `unknown`, and `known_partial_cost_usd`
  excludes that call. Cached and reasoning tokens present on one call and absent on
  another are stored as value and NULL respectively.
- [ ] T6. Multiple tool rounds and idempotency: three rounds give records with
  rounds 0..2 and a run total equal to the worker's `cost`. Replaying the same reply
  after a 503 inserts nothing twice. A direct store call repeating identical
  records counts `duplicate`, and differing records count `conflict` and leave the
  stored rows unchanged. A re-claimed job keeps attempt 1 and attempt 2 apart.
- [ ] T7. Telemetry never changes control. For malformed `usage`, oversized `usage`,
  more records than admitted turns, and a failing insert (injected): the reply
  status, outbox row, `pa_usage.cost_usd` and `reported_cost_usd` are identical to
  the same request without `usage`, and the result counts `rejected`. The existing
  budget, fencing and read-only tests pass unchanged:
  - `TestRunLoop_ReportedCostCapped`
  - `TestPAWorker_CostLimit`
  - `worker_e2e_test.go`
  - `write_scope_test.go`
  - `principal_disable_test.go`
  - `phase2_inert_test.go`
- [ ] T8. Non-token and subscription pricing: the server accepts and stores basis
  `subscription` and `actual` records with a null or present cost, and counts them
  in `mctl_pa_cost_usd_total{basis}` separately from `estimated`. The worker never
  emits them.
- [ ] T9. Metrics: closed label sets equal the constants, and 1,000 distinct
  returned model strings produce at most `MaxUsageModelLabels + 2` model labels.
  `mctl_pa_run_cost_usd` observes nothing for a run with an unknown cost under basis
  `estimated`.
- [ ] T10. Redaction: in a full worker_e2e run with synthetic message text and a
  synthetic principal (an existing persona id), the captured slog output, the
  scraped metrics and the `pa_usage_calls` rows contain neither the text nor the
  principal id. The new log keys pass through `audit.NewRedactingHandler`
  unchanged.
- [ ] T11. Compatibility: an old-shape reply (no `usage`) is handled exactly as on
  `8074a2b`. A new worker against a server stub that ignores `usage` still replies
  successfully.
- [ ] T12. Migration: `paJobsSchema` applied twice, on SQLite and on Postgres (the
  existing PG test harness), is a no-op the second time. The sweep deletes call rows
  past `PAUsageRetention` and keeps newer ones.

## Rollback

The change is additive and observational.
- Reverting the PR restores the previous behaviour. Workers stop sending `usage`,
  and an older server ignores the field anyway, so the worker and the server can be
  reverted independently and in either order.
- The `pa_usage_calls` table may stay in place after the revert. It is
  unreferenced, and it can be dropped manually, or it is emptied by a later sweep
  once code that sweeps it exists.
- The `pa_usage` ledger, settlement and budget data are never modified by this
  change, so there is nothing to repair there.
- The new metrics disappear on revert, and dashboards built on them (none are part
  of this change) would show no data.
