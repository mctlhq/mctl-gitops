# PA provider model identity, token usage and cost accounting telemetry

## Context

Issue mctlhq/mctl-telegram#1446 (part of #1312, supports Phase 3 telemetry #1324)
asks for a PA-specific telemetry contract for model calls. For each Personal
Assistant run, operators need to know which model was configured and which one the
provider says answered, how many input/output/cached/reasoning tokens were reported
(only when the provider supplied them), how many provider attempts were made, how
each call and the run ended, and what the run cost. Cost must state its basis
(estimated from a versioned list price, actual billed, unknown, or
subscription-backed) and missing usage must never be shown as zero.

Today the worker (`internal/agentworker/parunner.go`) sums a list-price estimate
from `prompt_tokens`/`completion_tokens`, reports it as `cost_usd` on
`/api/pa/v1/jobs/reply`, and the server settles `pa_usage` through `jobs.Settle`.
No model identity, token count, attempt count or cost basis is recorded anywhere.
This proposal adds observational telemetry on top of that path. It must not change
any budget, settlement, fencing, authorization or read-only guard (ADR 0011, #1092
ledger, #1319 gate). It is not a billing system and not a new provider
integration. The tracing successor #1566 is already merged (merge commit
`c125d7f3cc1cfbf86d03ad1be8c79cecab720c31`, the HEAD this proposal is pinned to);
implementation still needs an independent review and a fresh content-bound owner
approval of this proposal.

## User stories

- AS a platform operator I WANT per-run cost, token totals and model identity in
  bounded metrics and in the run's structured log line SO THAT I can see what PA
  runs cost by provider/model/outcome and follow one run through its trace id.
- AS a platform operator I WANT every cost figure labelled with its basis and price
  source SO THAT an estimate is never mistaken for a billed amount and missing usage
  is never mistaken for a free run.
- AS a reviewer of the budget ledger I WANT the worker's usage report stored next to
  the settled `pa_usage` row SO THAT run totals can be reconciled with the ledger
  without double counting retries or duplicate replies.
- AS the PA principal I WANT telemetry to carry no prompt, answer, credential or
  Telegram identifier SO THAT my private data stays out of metrics and logs.

## Acceptance criteria (EARS)

Model identity
- WHEN the provider response (non-streamed or streamed) carries a top-level `model`
  field THE SYSTEM SHALL record it as the returned model of that call and classify
  it against the configured `AGENT_MODEL` as `same`, `different` or `absent`.
- IF the provider response carries no `model` field THEN THE SYSTEM SHALL record the
  returned model as `absent` and SHALL NOT substitute the configured model for it.
- THE SYSTEM SHALL sanitize a returned model string (printable ASCII, at most 128
  bytes) before it reaches a log, and SHALL bound it as a metric label through
  `metrics.Registry.UsageModel` so that a provider cannot grow series without limit.

Token usage
- WHEN the provider reports `usage` THE SYSTEM SHALL record `prompt_tokens` and
  `completion_tokens`, and SHALL record
  `prompt_tokens_details.cached_tokens` and
  `completion_tokens_details.reasoning_tokens` only when those fields are present.
- IF a token field is absent THEN THE SYSTEM SHALL treat it as unknown (no sample,
  no log field, NULL in storage) and SHALL NOT record zero for it.
- WHILE a run has any model call whose usage was not reported (including a failed
  or retried provider attempt) THE SYSTEM SHALL mark the run's usage coverage as
  `partial` (some calls reported) or `missing` (none reported), never `complete`.

Attempts, outcomes and cost
- WHEN a provider attempt ends THE SYSTEM SHALL count it once by configured model,
  returned-model class, outcome (`ok`, `error`, `timeout`, `cancelled`,
  `rate_limited`, `server_error`) and usage presence (`reported`, `unreported`).
- WHEN a model call's usage is reported THE SYSTEM SHALL compute its estimated cost
  with the existing `Prices.Cost` and label it with cost basis `estimated` and the
  configured price source.
- WHEN a run finishes or is abandoned THE SYSTEM SHALL log one line
  (`pa worker: job finished`) carrying the trace id, attempt totals, token totals
  that are fully known, estimated cost, cost basis, price source, coverage and
  model identity, and SHALL omit any total that is not fully known.
- IF `MODEL_PRICING_BASIS=subscription` is set THEN THE SYSTEM SHALL label cost
  telemetry `subscription` while still reporting the same list-price estimate as
  `cost_usd`, so that the budget figure is unchanged.
- THE SYSTEM SHALL never emit the cost basis `actual` unless a measured billed amount
  is available; no such source exists in this proposal, so `actual` is reserved.

Server ledger and reconciliation
- WHEN `/api/pa/v1/jobs/reply` carries the optional `usage` object and the job
  settles THE SYSTEM SHALL store it in the same `pa_usage` row update that settles
  the reservation, in new nullable telemetry columns.
- IF the `usage` object is absent or malformed THEN THE SYSTEM SHALL settle the job
  exactly as today and SHALL leave the telemetry columns NULL/empty; a malformed
  usage object SHALL NOT turn a valid reply into a refusal.
- WHEN a job settles THE SYSTEM SHALL count the settled amount once by settle basis
  (`reported`, `capped`, `floor`, `reservation`) and by usage coverage, and SHALL
  count reported tokens by direction and bounded model.
- WHEN a duplicate or stale reply arrives for an already settled attempt THE SYSTEM
  SHALL neither change the stored telemetry nor increment any counter again.

Invariants
- WHILE telemetry is recorded THE SYSTEM SHALL compute `cost_usd` on the worker,
  `jobs.Settle`, `paWindowSums`, reservation holds, the worker's cost-limit and
  tool-cap checks, `/turn` admission and attempt fencing exactly as before.
- THE SYSTEM SHALL never put prompts, response text, tool arguments or results,
  credentials, principal ids, conversation ids, or Telegram identifiers in a
  telemetry metric label, log field or telemetry column.

## Out of scope

- Any change to budget limits, `jobs.Settle`, `SettleFactor`, `MinTurnUSD`,
  reservation or hold semantics, `MaxJobCostUSD`, or the worker's stop conditions.
- Pricing cached or reasoning tokens differently (the budget estimate stays the
  current two-price formula).
- Fetching billed amounts from the Cloudflare AI Gateway or the provider.
- Changes to the managed/own agent runtime ledger (`agent_usage`,
  `RecordAgentJobUsage`) or its metrics, other than reusing `UsageModel`.
- Gitops value changes, deployment, preview enablement, pilot activation, live
  provider calls, or dashboards/alerts in mctl-gitops.
- A new billing system or provider integration.

## Open questions

- The issue lists "actual billed amount" as a basis. Neither the OpenAI-compatible
  response nor the Cloudflare gateway path in use is read for a billed figure today.
  This proposal reserves `actual` and never emits it; a later issue can add a source.
- Cached input tokens are billed by most providers at a discount. The budget estimate
  keeps charging them at the full input price (conservative, budget unchanged). Is a
  separate cached price wanted for telemetry only? Assumed no for this proposal.
- Price provenance: the proposal adds optional `MODEL_PRICE_SOURCE` (free-form,
  bounded, e.g. `nebius-list-2026-11`); unset it defaults to `env`. The deployed
  values (`labs/agent-worker-pa-preview`, `labs/agent-worker-pa`) do not set it, and
  setting it is a separate gitops change not authorized here.
- Whether the returned `model` from the Nebius gateway differs from the configured
  id in practice was not observed (no live call is allowed); the classifier handles
  both.
- Deployed service logs were not queried in this run (see design.md); the
  description of the current log line is from code.
