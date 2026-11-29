# PA provider model identity, token usage and cost accounting telemetry

## Context

The Personal Assistant (PA) worker (`internal/agentworker/parunner.go`) runs every
model call of a job against an OpenAI-compatible provider. Today it keeps one
float, the run's estimated cost (`Prices.Cost` over `prompt_tokens` and
`completion_tokens`). It sends that float, or nothing at all, as `cost_usd` on
`POST /api/pa/v1/jobs/reply`. The server (`internal/pa/runloop.go`,
`internal/db/pa_jobs.go` `FinishPAJob`) records it as `pa_usage.reported_cost_usd`
and settles `pa_usage.cost_usd` through `jobs.Settle`. Some things are never
recorded or exposed: the model the provider actually served, the token counts, the
cached and reasoning tokens, the number of provider attempts, per-call finish and
error status, and the price provenance. An abandoned run reports no usage at all.
Operators therefore cannot tell what a run cost, which model served it, or whether
the ledger agrees with the provider.

Issue #1446 (part of #1312, supporting the Phase 3 telemetry in #1324) asks for a
PA-specific telemetry contract. It is not a billing system or a new provider
integration. It should capture configured versus returned model identity,
per-call tokens (only when the provider supplied them), attempts, outcome and cost.
Every cost must be labelled estimated, actual, unknown or subscription, and missing
data must never be written as zero. Run totals must reconcile with the existing
`pa_usage` ledger without double counting. The telemetry is purely observational:
it must not change authorization, budget reservations, settlement, fencing or the
read-only guards (ADR 0011, #1317, #1319). Implementation is gated. It may start
only after the tracing successor #1566 has merged and this proposal has been
re-pinned to that merge SHA, independently reviewed and freshly approved.

## User stories

- AS a platform operator I WANT the cost per PA run and the token totals per model
  SO THAT I can see spend and compare it with the budget ledger.
- AS a platform operator I WANT to see when the provider served a different model
  than the configured one, or did not say which model it served, SO THAT gateway
  aliasing or a silent model swap is visible.
- AS a budget owner I WANT missing usage to show as unknown rather than zero SO
  THAT no run looks free when its spend was never reported.
- AS a security reviewer I WANT the telemetry to hold no prompt, response text,
  credential, Telegram identifier or principal identifier SO THAT ADR 0011's
  privacy guarantees hold.
- AS a maintainer I WANT the telemetry to leave the budget, settlement and fencing
  code paths unchanged SO THAT an observability change cannot weaken a control.

## Acceptance criteria (EARS)

Model identity
- WHEN the provider response (non-streaming body, or any streamed chunk) carries a
  top-level `model` string THE SYSTEM SHALL record it as the call's returned model,
  bounded to 128 bytes of printable ASCII. Any other value is recorded as unknown.
- WHEN the returned model equals the configured `AGENT_MODEL` THE SYSTEM SHALL
  classify the call's model identity as `match`. WHEN they differ it SHALL classify
  it as `alias`. WHEN no model was returned it SHALL classify it as `unknown`.
- THE SYSTEM SHALL record the provider as a fixed, configured label
  (`AGENT_PROVIDER_LABEL`, default `openai_compatible`). It SHALL NOT derive the
  provider from the base URL.

Tokens
- WHEN the provider supplies `usage.prompt_tokens` and `usage.completion_tokens`
  THE SYSTEM SHALL record them as the call's input and output tokens.
- WHEN the provider supplies `usage.prompt_tokens_details.cached_tokens` or
  `usage.completion_tokens_details.reasoning_tokens` THE SYSTEM SHALL record them.
- IF a token field is absent, negative or not an integer THEN THE SYSTEM SHALL
  record it as NULL (unknown) and SHALL NOT record 0.
- IF `usage` is absent, or reports zero tokens in both directions (the existing
  `UsageReported=false` rule) THEN THE SYSTEM SHALL mark the call's usage as
  unknown.

Calls, attempts and outcome
- WHEN the worker makes a provider attempt behind an admitted `/turn` THE SYSTEM
  SHALL produce exactly one call record. The record carries a per-attempt sequence
  number, the tool round, the provider attempt index within the model call, the
  outcome (`ok`, `provider_rate_limit`, `provider_server`, `provider_request`,
  `provider_error`, `stream_incomplete`, `deadline`) and the finish reason from a
  closed set (`stop`, `tool_calls`, `length`, `content_filter`, `other`, `none`).
- IF a provider attempt fails, times out, or a stream ends without `[DONE]` THEN THE
  SYSTEM SHALL record that call with usage unknown and cost basis `unknown`, even
  where partial usage was seen.

Cost
- WHEN a call's usage is known THE SYSTEM SHALL record its estimated cost using
  exactly the arithmetic of `Prices.Cost` today, together with the price source and
  version (`MODEL_PRICE_SOURCE`, default `env:MODEL_INPUT_USD_PER_MTOK/MODEL_OUTPUT_USD_PER_MTOK`)
  and the input and output prices applied.
- THE SYSTEM SHALL label every call cost and run cost with exactly one basis:
  `estimated` (tokens times list price), `actual` (a billed amount the provider
  returned), `unknown` (usage missing), or `subscription` (no per-token price
  applies). The PA path supports only `estimated` and `unknown` today. `actual` and
  `subscription` are reserved enum values that the server accepts and the worker
  does not emit.
- IF any call of a run has unknown usage THEN THE SYSTEM SHALL record the run's
  estimated cost as unknown (NULL, basis `unknown`). It SHALL still record the
  partial sum separately as `known_partial_cost_usd`.

Reconciliation and idempotency
- WHEN the worker sends a reply or an abandon report THE SYSTEM SHALL let it
  include the run's call records (`usage` array, at most `jobs.MaxUsageCalls`
  entries). The server SHALL store them in the same transaction that settles or
  holds the `pa_usage` row.
- WHILE storing call records THE SYSTEM SHALL key them by `(job_id, attempt, seq)`
  under a unique index. A repeated delivery of an identical record SHALL be a
  no-op. A repeated delivery with different values SHALL be dropped and counted as
  `conflict`. It SHALL NOT overwrite the stored record.
- WHEN a run's records are stored THE SYSTEM SHALL compare the sum of the known
  call costs with `pa_usage.reported_cost_usd`. It SHALL record the result
  (`match` within 1e-9 USD, `mismatch`, `unknown`) in a bounded metric and in the
  run summary log.
- IF the call records are malformed, exceed the bound, or number more than the
  turns the server admitted for the attempt (`pa_jobs.turns`) THEN THE SYSTEM SHALL
  drop all of them and count `rejected`. It SHALL accept the reply or abandon
  report exactly as it would without the field.

Invariants
- WHILE telemetry is recorded THE SYSTEM SHALL keep the following unchanged:
  `jobs.Settle`, the `pa_usage` reservation, settle, hold and release transitions,
  `paBudget` window sums, the worker's `errPACostLimit` check, `/turn` and
  `/tool-call` admission, run fencing (`runGate`, `beginRunningLocked`), consent
  checks and the read-only and approval guards.
- WHILE the worker sends no `usage` field (an older worker) THE SYSTEM SHALL behave
  exactly as it does today.
- WHILE the server does not know the `usage` field (a newer worker against an older
  server) THE SYSTEM SHALL keep replies accepted. The field is ignored as an
  unknown JSON key.
- THE SYSTEM SHALL NOT store or emit prompts, response text, tool arguments or
  outputs, credentials, tokens, Telegram identifiers or the principal in call
  records, metrics or the new log lines. `pa_usage_calls` SHALL have no principal
  column.

Metrics, logs and queries
- THE SYSTEM SHALL expose bounded Prometheus series:
  - `mctl_pa_model_calls_total{provider,model,identity,outcome}`
  - `mctl_pa_model_tokens_total{provider,model,kind}`, where kind is
    input|output|cached_input|reasoning
  - `mctl_pa_model_usage_unknown_total{provider,model}`
  - `mctl_pa_run_cost_usd{basis}` (histogram)
  - `mctl_pa_cost_usd_total{provider,model,basis}`
  - `mctl_pa_usage_reconcile_total{result}`
  - `mctl_pa_usage_records_total{result}`, where result is
    stored|duplicate|conflict|rejected
  The model label is bounded by the existing `Registry.UsageModel` mechanism, and
  every other label is a closed set.
- WHEN a run ends THE SYSTEM SHALL emit one worker log line `pa worker: model usage`
  per call and one server log line `pa run usage` per run. The lines carry job_id,
  attempt and the trace correlation that #1566 provides, and nothing else that
  identifies a person.
- THE SYSTEM SHALL let an operator query the cost per run and the token aggregates
  from `pa_usage_calls` joined to `pa_usage` on `(job_id, attempt)`. The SQL is
  documented in `docs/runbook.md`.
- WHEN the retention sweep runs THE SYSTEM SHALL delete `pa_usage_calls` rows on the
  `PAUsageRetention` schedule that applies to `pa_usage`.

## Out of scope

- Any change to budget amounts, reservation, `jobs.Settle`, `SettleFactor`, the
  per-turn floor or the decision whether a run may continue.
- Pricing cached or reasoning tokens differently. They are observed only, and
  `Prices.Cost` stays as it is.
- Ingesting provider- or gateway-billed amounts (Cloudflare AI Gateway or Nebius
  billing APIs). The `actual` basis is reserved, not implemented.
- Managed-runtime (`agent_usage`) changes, and the claude runner's subscription
  accounting.
- Tracing infrastructure. That belongs to #1566. This proposal only consumes the
  correlation that #1566 provides.
- Deployment, preview enablement, pilot activation, gitops value changes and live
  provider calls. CI uses fake providers only.
- Dashboards and alerts in mctl-gitops.

## Open questions

- The #1566 trace contract is not merged in the clone examined (`8074a2b`). This
  proposal correlates by `job_id` plus `attempt` and adds the #1566 trace id
  attribute once that contract exists. It must be re-pinned to the #1566 merge SHA
  before implementation, as the issue requires. If #1566 changes the
  runloop/agentworker request shapes or adds a DB migration, task 1 must
  reconcile against it.
- Is `alias` the correct label for any returned model string that differs from the
  configured one? Providers often return a dated or canonical form of the same
  model. This proposal records the raw returned string (bounded) and keeps the
  classification strict. It does not keep a normalisation table.
- Is a reconciliation tolerance of 1e-9 USD acceptable, given that both sides use
  the same float arithmetic? Or should the tolerance be relative?
- Loki and live provider responses were not observed for this proposal. It is
  unknown whether the Cloudflare AI Gateway `custom-nebius` route returns a
  top-level `model`, `prompt_tokens_details.cached_tokens` or
  `completion_tokens_details.reasoning_tokens`. The design treats all three as
  optional and records them as unknown when absent. Whether that is the case should
  be confirmed later, under a separate GO, and not by this change.
- Should `MODEL_PRICE_SOURCE` be required, rather than defaulted, when
  `AGENT_WORKER_PA=true`? This proposal defaults it, so that existing deployments
  keep starting.
