# Tasks: issue-1446-feat-pa-provider-model-identity-token-us

Precondition: start from `c125d7f3cc1cfbf86d03ad1be8c79cecab720c31` (#1566 merged)
or a later main it rebases onto cleanly, and only after this proposal has been
independently reviewed and freshly approved by the owner. No deployment, gitops
change or live provider call.

- [ ] 1. Decode provider identity and usage details in `internal/agentworker/openaiclient.go`
  and `openaistream.go`: optional `cached_tokens` / `reasoning_tokens` pointers on
  `ChatUsage`, `ChatResult.ReturnedModel` with `paSafeModel` sanitizing. `Prices.Cost`
  and `UsageReported` unchanged. — DoD: unit tests decode present/absent/negative
  fields for both paths; existing client tests pass untouched.
- [ ] 2. Add `Prices.Source` / `Prices.Basis` and read optional `MODEL_PRICE_SOURCE`
  and `MODEL_PRICING_BASIS` in `cmd/agent-worker/pa_mode.go` (bounded charset,
  closed basis set, startup error on invalid). Document both in `.env.example` and
  `docs/agent-worker.md`. — DoD: env parsing tests; unset vars keep current startup
  behaviour and the positive-price requirement.
- [ ] 3. New `internal/agentworker/pausage.go`: `paUsageRun`, `withPAUsageRun`,
  `observeAttempt`, closed outcome/finish/returned-class/coverage/basis constants,
  `attrs()` that omits unknown totals (depends on 1, 2). — DoD: unit tests for
  totals, coverage and omission rules; race test with concurrent jobs.
- [ ] 4. Wire `observeAttempt` into `PAWorker.chat` next to the model-call
  `observeStage`, attach the usage run in the job context next to `withPAStageRun`,
  and append its attrs to the finished/abandoned log lines in `parunner.go`
  (depends on 3). The run loop's `cost`/`costKnown` logic is not edited. — DoD:
  reply `cost_usd` identical to pre-change for every fake scenario.
- [ ] 5. Worker metrics in `internal/metrics/pa.go`: closed label sets and
  `ObservePAWorkerAttempt`, `AddPAWorkerTokens`, `AddPAWorkerEstimatedCost`,
  `CountPAWorkerRunUsage`; configured model through `UsageModel(m, true)`; an
  agentworker-side observer interface like `PAStageObserver` (depends on 3). —
  DoD: label-set equality test as for `PAWorkerStages`; unknown labels dropped.
- [ ] 6. Send the optional `usage` object on the success reply only (depends on 3,
  4). — DoD: fail_reason body unchanged; test that an old-style server handler
  (lenient decode) accepts the new body.
- [ ] 7. Server: `replyRequest.Usage`, `validUsage`, `jobs.UsageReport`,
  `jobs.FinishRequest.Usage`, `jobs.SettleBasis` (pure, mirrors `Settle`) in
  `internal/pa/runloop.go` and `internal/pa/jobs/jobs.go`; a bad report is dropped
  with a warning and never refuses the reply (depends on 6). — DoD: table tests for
  `SettleBasis` agreeing with `Settle` on every branch.
- [ ] 8. Migration in `internal/db/pa_jobs.go` `migratePAJobs` after
  `trace_context`: `model`, `input_tokens`, `output_tokens`, `usage_coverage`,
  `cost_basis`, `price_source` on `pa_usage`; write them in the existing settle
  `UPDATE` in `FinishPAJob` (depends on 7). — DoD: SQLite and Postgres migration
  tests, idempotent re-run, `paWindowSums` results unchanged.
- [ ] 9. Server metrics after commit: `mctl_pa_run_settled_usd_total{basis}`,
  `mctl_pa_run_settled_usd{basis}`, `mctl_pa_run_usage_reports_total{coverage}`,
  `mctl_pa_run_tokens_total{direction,model}`; settle log gains `settle_basis`,
  `usage_coverage` (depends on 7, 8). — DoD: counters move exactly once per settled
  attempt.
- [ ] 10. Document the contract in `docs/agent-runtime/pa-usage-telemetry.md`: field
  meanings, cost bases (`estimated`, `subscription`, `unknown`, reserved `actual`),
  price provenance, missing-data behaviour, reconciliation formula, PromQL/SQL
  examples for cost per run and token aggregates (depends on 9). — DoD: linked from
  `docs/agent-worker.md`; docs tests in `docs/` pass.

## Tests

All with fake providers (`httptest` servers / fake `PAModel`), synthetic personas
(`Alice`, `Bob`) and existing synthetic ids; no network.
- [ ] T1. Normal usage: one call with usage and `model` equal to configured ->
  coverage `complete`, tokens and `est_cost_usd` match `Prices.Cost`, returned `same`.
- [ ] T2. Missing usage: no `usage` / zero usage -> coverage `missing`, no token
  sample, no `est_cost_usd` field, basis `unknown`, reply without `cost_usd` (as
  today), ledger settles at the reservation, settle basis `reservation`.
- [ ] T3. Alias: provider returns a different `model` -> class `different`,
  sanitized string in log only, label set unchanged; absent `model` -> `absent`.
- [ ] T4. Retry/timeout: 503 then success -> attempts 2, coverage `partial`, reply
  `cost_usd` identical to today; deadline exceeded -> outcome `timeout`, abandoned
  log carries partial totals, reservation held as today.
- [ ] T5. Partial usage details: `cached_tokens` on one call but not the next ->
  cached total omitted; reasoning present on all -> reported.
- [ ] T6. Multiple tool rounds: three model calls with tool calls between -> totals
  sum across rounds, `model_calls` (#1566) and `attempts` agree.
- [ ] T7. Subscription pricing: `MODEL_PRICING_BASIS=subscription` -> telemetry basis
  `subscription`, reply `cost_usd` unchanged vs `token` basis.
- [ ] T8. Ledger reconciliation: for complete coverage, stored `reported_cost_usd`
  equals worker `est_cost_usd` and settled `cost_usd` equals `Settle(...)`; capped
  and floor cases yield bases `capped` and `floor`.
- [ ] T9. Idempotency: duplicate reply after settle -> `ErrBudget` path unchanged,
  telemetry columns unchanged, counters not incremented twice.
- [ ] T10. Malformed usage object (bad vocab, negative, oversized string) -> reply
  accepted and settled exactly as without it; columns empty.
- [ ] T11. Redaction: end-to-end fake run with synthetic message text and principal
  id; assert neither appears in captured slog output, Prometheus exposition, or
  `pa_usage` telemetry columns.
- [ ] T12. Guards unchanged: existing budget, fencing (stale attempt), read-only and
  tool-cap tests pass unmodified; a test asserts `paWindowSums` and worker stop
  outcomes are identical with telemetry on.
- [ ] T13. Metric bounds: flood of distinct configured/returned model strings keeps
  series within `MaxUsageModelLabels + 2` and closed label sets.

## Rollback

All changes are additive and observational. Roll back by reverting the PR (or
redeploying the previous image tag through the normal release path): an older
worker stops sending `usage`, an older server ignores it. The added `pa_usage`
columns are nullable/defaulted and unread by budget queries, so they can stay in
place after a code rollback; dropping them is optional and needs no data migration.
Budget and settlement behaviour is identical before and after, so no ledger repair is
needed.
