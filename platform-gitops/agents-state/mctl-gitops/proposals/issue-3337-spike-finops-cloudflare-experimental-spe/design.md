# Design: issue-3337-spike-finops-cloudflare-experimental-spe

## Current state

### Cloudflare control plane in Git

- `infrastructure/cloudflare/README.md` describes the setup. OpenTofu
  (`cloudflare/cloudflare ~> 5`) holds the desired state, with independent roots
  `account/`, `portal/`, `tokens/` and `zones/<zone>/`. Every write to Cloudflare
  goes through `cloudflare-apply.yml`: `workflow_dispatch` only, one root per run,
  behind the `cloudflare-apply` environment with a required reviewer
  (`docs/runbooks/cloudflare-operations.md` sections 3-4). `cloudflare-plan.yml`
  and `cloudflare-drift.yml` are read-only. Merging a PR changes nothing in
  Cloudflare.
- `infrastructure/cloudflare/tokens/manifest.tf` declares every account-owned
  API token by its permission groups, and `check.tf` fails on drift in either
  direction. The `pg` map has **no Billing permission group** (no Billing Read,
  no Billing Edit), so no token in CI or the cluster can read spend policies,
  budget alerts or billable usage. The closest one is
  `r2-ops-budget (... read-only analytics)` with `account_analytics_read` only.
- No `spend_policy`, `budget`, `notification_policy` or billing resource exists
  anywhere under `infrastructure/cloudflare/` (grep for
  `billing|budget|spend`). The only "spend" settings are on AI Gateway.

### Production use of paid and usage-billed products (the blast radius of any account-wide block)

- **Workers (account on Workers Paid).** See
  `docs/spikes/2262-cloudflare-ai-gateway-mctl-support.md` ("at zero cost on
  Workers Paid"). Production routes are in
  `infrastructure/cloudflare/zones/mctl-ai/workers.tf`: `mctl-landing-form` on
  `mctl.ai/api/*`, and `glovo-landing` on `glovo.mctl.ai/`. `manifest.tf` also
  declares deploy tokens for `mctl-glovo-landing-worker`, `portfolio-mcp-deploy`
  and `pelican-catalog-worker`. A Workers `usage_block` spend policy is
  product-wide across the account. It would stop all of these.
- **AI Gateway** (`infrastructure/cloudflare/account/ai-gateway.tf`). There are
  two gateways, `mctl-support` and `mctl-telegram`, both with
  `authentication = true` and `byok_only = true`. A missing provider key is
  therefore a 400, not a Unified Billing charge. Rate limiting is off on purpose
  (`rate_limiting_limit = 0`). Provider pin 5.28.1 because `spend_limits` is
  computed. The gateways do not bound requests sent directly to a provider: any
  caller holding a provider key can skip the gateway.
- **R2** (`infrastructure/cloudflare/account/r2.tf`). Production buckets
  include `loki`, `tempo-traces`, `argo-workflows-logs` and the OpenTofu state.
  All are `prevent_destroy`. R2 has no native block.
- **Workers KV** (`infrastructure/cloudflare/account/workers-kv.tf`) and the
  Access / Zero Trust / MCP portal objects (`account/portal-*.tf`,
  `portal/mcp-*.tf`) are production dependencies that must stay untouched.
- **Zone plan.** `mctl.ai` is on the Free plan (`docs/adr/0005-edge-independence.md`).

### Existing spend monitoring (the pattern to reuse)

- `platform-gitops/infra-components/observability/blackbox/r2-ops-budget.yaml`
  is a CronJob (`17 */3 * * *`, `concurrencyPolicy: Forbid`, non-root,
  read-only rootfs) that runs `scripts/r2-ops-budget.py`. The script reads
  GraphQL Analytics for the current cycle, which it anchors on the **22nd 00:00
  UTC** from invoice dates, and pushes to
  `prometheus-pushgateway.monitoring.svc:9091`. Its token comes from Vault
  `platform/r2-ops-budget` through
  `observability/secrets/r2-ops-budget-externalsecret.yaml`.
- `platform-gitops/infra-components/observability/vm-rules/r2-ops-budget.yaml`
  implements exactly the semantics this issue asks for:
  - a failed read pushes `read_ok=0` and never lowers the figure;
  - `R2OpsBudgetStale` covers "could not observe" with `absent_over_time`;
  - `cycle_end` stops last period's figures from alerting into the new period.
  Unit tests are in `vm-rules/tests/r2-ops-budget_test.yaml`, and
  `tests/test_r2_ops_budget_cronjob.py` keeps the ConfigMap equal to the script.
- `platform-gitops/bootstrap/templates/observability/monitoring.yaml` (~L782)
  routes `alertname =~ "R2Ops.*"` to Telegram with no ticket, because "the point
  of the alert is a human deciding before the block is billed".
- The comment in `r2-ops-budget.yaml` confirms that the dashboard's native
  budget alert is a dollar threshold on the whole account, and that it "only
  fires after the block is billed". That is lagging, and it is not specific to
  experiments.
- Edge Independence: `docs/adr/0005-edge-independence.md` decisions 5-6 say an
  external dependency is its own failure domain, and a missing signal is
  "unknown", never healthy. #3280 (proposal
  `agents-state/mctl-gitops/proposals/issue-3280-feat-observability-tell-cloudflare-edge/`)
  adds edge classification and origin-direct probes.

### Cloudflare native controls (official docs, read 2026-12-07)

- **Spend policies** (`developers.cloudflare.com/billing/manage/spend-management/`,
  changelog 2026-11-13):
  - Products: `workers` and `durable_objects` only.
  - Actions: `notification` (email at 80%/100%) or `usage_block`.
  - Scope: one product-wide limit per account. A policy cannot target one
    Worker, one DO namespace or one metric.
  - Resets at the subscription billing period.
  - Excluded: the Workers Paid fee, KV, R2 and Workers AI.
  - "A limit does not guarantee a maximum invoice". Metering lag and in-flight
    operations can overshoot. DO storage keeps accruing while blocked. A limit
    saved below the spend already accrued blocks at once.
  - Permissions: Billing Read to inspect, Billing Edit to change. Managed with
    the `cf billing spend-policies` CLI. Updates need `--if-match`.
- **Budget alerts** (`.../billing/manage/budget-alerts/`):
  - Account-wide cumulative usage-based spend for the period, email only,
    informational, resets each period, PayGo accounts only.
  - Search snippets of the docs say usage is processed daily (alerts arrive the
    day after) and a default $10 alert exists. The fetched page does not
    confirm either, so both are treated as unverified.
- **AI Gateway** has its own budgets (per user, model or provider). They apply
  only to requests routed through a gateway.

### Deployed state checked

- `mcp__mctl__mctl_whoami`: authenticated as `agent:issue-investigator`, admin
  false, no teams, no namespaces. This run therefore cannot observe the
  `monitoring` namespace, the r2-ops-budget Job outcome or Alertmanager.
- `mcp__mctl__mctl_list_incidents` (limit 30): returned `count: 0`. With no
  team scope this is **not** evidence that no R2Ops or other spend alerts are
  firing. Recorded as unobserved.
- `$MCTL_GITOPS_ROOT` / `platform-gitops/services` and `tenants` were not
  needed. No tenant service is in scope, and the observability
  infra-components were read from the clone.
- Cloudflare account (billing, subscriptions, spend policies, budget alerts,
  current-period usage): **not observed**. There is no Billing Read credential
  and no account access in this run. Every baseline figure is UNKNOWN.
- #3291, cited by the issue: no reference found in the clone. Unobserved.

## Proposed solution

### Verdict: FREE_ONLY (production account), ISOLATED_BOUNDED_PILOT gated, DEFER for paid

Three facts decide it.

1. **No native control can cap an experiment.** The only blocking control is a
   `usage_block` policy on all Workers or all DOs across the account. On this
   account that blocks the production Workers (`mctl-landing-form`,
   `glovo-landing`, portfolio, pelican), which the issue forbids. Nothing native
   blocks R2, KV, Workers AI outside a gateway, AI Search, Observability or
   Browser Rendering.
2. **A native alert cannot separate incremental spend.** Budget alerts count
   the whole account and lag by about a day. The baseline already varies by
   several dollars per period ($0.52 versus $4.50 on R2 alone). A $5 or $8
   account-wide alert would therefore fire on production noise, or would be
   offset by an UNKNOWN baseline. "Incremental $5" cannot be expressed natively.
3. **The baseline cannot be read today.** No Billing Read token exists
   (`tokens/manifest.tf`).

So on the production account, experiments run on free tiers or free allowances
only, and each one carries a hard bound in its own configuration. An isolated
account (Free plan, no payment method, or only after an owner decision) is the
only route to a hard USD cap, so it is documented as the next step but not
taken.

### Cost/control matrix (goes into the report)

| Product | Native block | Native alert | Used by prod here | Bypass / liability | FREE_ONLY rule |
|---|---|---|---|---|---|
| Workers (requests, CPU) | `usage_block`, account-wide | spend policy 80/100%, budget alert | yes (routes in `zones/mctl-ai/workers.tf`) | a block kills prod Workers; metering lag | experiment Worker only on `*.workers.dev` with its own request cap in code; no policy |
| Durable Objects | `usage_block`, account-wide; storage still billed | same | UNKNOWN | storage accrues during a block | not allowed |
| Workers AI | none (only via AI Gateway budget) | budget alert | UNKNOWN | direct binding / REST skips the gateway | free daily neurons only, via a gateway with a rate limit |
| AI Gateway | per-gateway budget/rate limit (routed only) | analytics | yes (`ai-gateway.tf`) | direct provider endpoint; Unified Billing if `byok_only` off | new gateway with `byok_only = true`, `authentication = true`, non-zero rate limit |
| AI Search / Search for Agents | none | budget alert | no (coord. .github#425) | crawl/indexing + storage accrue | not allowed until a price and bound are documented |
| Workers KV | none | budget alert | yes (`workers-kv.tf`) | writes accrue | free tier only, dedicated namespace |
| R2 | none | budget alert, `R2Ops*` | yes (`r2.tf`) | Class A blocks of $4.50; storage accrues | no new paid buckets; existing headroom is shared with prod (`r2-ops-budget`) |
| Observability / OTLP export | none | budget alert | UNKNOWN | event volume | off for experiments |
| Browser Rendering / crawl | none | budget alert | no | crawling time | not allowed |
| Images / Stream | none | budget alert | UNKNOWN | storage + delivery | not allowed |

Residual exposure under FREE_ONLY is the free-tier overage of the shared
counters (R2 Class A, KV, Workers requests). These are already watched for R2
by `R2Ops*`. For the others the exposure is UNKNOWN until Phase B telemetry
exists.

### Phase A: this spike's implementation (docs and CI only, no live change)

1. `docs/spikes/3337-cloudflare-experimental-spend-guard.md`: the report. It
   holds the verdict, the matrix above, the native-control evidence with URLs
   and dates, the UNKNOWN baseline, the least-privilege table, the residual
   exposure, and a section on enforcement gaps that says plainly which controls
   are soft.
2. `infrastructure/cloudflare/experiments/` holds the experiment envelopes, one
   `<id>.yaml` per experiment, plus a `README.md`. Schema:
   `id, owner, period (YYYY-MM-22 anchor), products[], reserved_usd,
   hard_bound {requests_per_day|max_concurrency|ttl}, expires, stop_action`,
   and the thresholds `alert_usd: [5, 8]`, `stop_usd: 9`, `ceiling_usd: 10`.
   Under FREE_ONLY, `reserved_usd` must be `0`. A non-zero value is only valid
   once the owner has changed the verdict.
3. `scripts/validate-cloudflare-spend-guard.py` runs from
   `validate-manifests.yml` and fails when:
   - (a) any `.tf` under `infrastructure/cloudflare/` contains
     `usage_block` or a spend-policy resource;
   - (b) a resource type on a paid-product denylist
     (`cloudflare_ai_search*`, `cloudflare_workers_for_platforms*`,
     `cloudflare_stream*`, `cloudflare_images*`, `cloudflare_argo*`,
     `cloudflare_durable_object*` and similar) is created without an envelope
     that names it;
   - (c) the sum of `reserved_usd` across active envelopes in a period is
     above 10;
   - (d) an envelope has expired or has no hard bound;
   - (e) a new `cloudflare_ai_gateway` has `byok_only` not set to true.
   - The script has a `--selftest` mode, as `r2-ops-budget.py` does.
4. `docs/runbooks/cloudflare-experiment-spend.md` covers the lifecycle: declare,
   review, run, stop, roll back, and reconcile at period close (invoice lines
   against envelopes and metrics). It also gives the least-privilege table:
   Billing Read for observing, held by a read-only CronJob token if Phase B is
   approved; Billing Edit owner-only in the dashboard, never in CI, Vault or
   chat. The `cf` CLI and the Cloudflare API MCP may only be used by the owner
   with their own session. The runbook links from `CLAUDE.md`.

### Phase B: gated on an owner decision and a Billing Read token created by the owner

This is designed now and not built until the gate opens.

- `scripts/cf-spend-observe.py` and a CronJob `cf-spend-observe` in
  `observability/blackbox/`, a copy of `r2-ops-budget.yaml` (same
  securityContext, `Forbid`, 180 s deadline). Each run reads:
  - the account's spend policies and the billable usage for the period, if a
    Billing Read API is confirmed;
  - otherwise, per-product GraphQL Analytics counts times a Git-owned price
    table, as in the `r2-ops-budget` precedent.
- Metrics (job `cf_spend`):
  - `cf_spend_read_ok`, `cf_spend_last_read_success_timestamp_seconds` and
    `cf_spend_period_end_timestamp_seconds`;
  - `cf_spend_account_usd` (whole account);
  - `cf_spend_baseline_usd`: the account spend recorded at period start plus
    the pace of the prior period, a declared figure in the envelope README;
  - `cf_spend_experiment_usd{experiment}` (attributable spend only: dedicated
    gateway, Worker script name or KV namespace);
  - `cf_spend_unattributed_usd`.
- Incremental spend is `cf_spend_experiment_usd` plus an upper-bound share of
  `cf_spend_unattributed_usd` above baseline. It is deliberately conservative.
- VMRule `cf-spend.yaml`:
  - `CfSpendExperimentAt5`, `CfSpendExperimentAt8` (warning);
  - `CfSpendExperimentStop` at $9 (critical, carries the envelope's
    `stop_action`);
  - `CfSpendReadFailing` and `CfSpendStale` (UNKNOWN), with the same shape as
    the `R2Ops*` rules, including the `unless cycle_end` guard.
  - Routed to Telegram by prefix `CfSpend.*`, next to `R2Ops.*` in
    `monitoring.yaml`.
- Fail closed: an experiment's own client or Worker checks a small
  `cf-spend-gate` value before each paid call (ConfigMap or a KV key written by
  the CronJob, with a staleness timestamp). A missing value, a stale value or
  `stop` all mean refuse. Production never reads the gate.
- Durable per-period reservations are the Git envelopes; Git is the ledger of
  intent. Concurrency is bounded by the envelope's `max_concurrency`, which the
  experiment enforces itself. There is no second cost ledger. Whether
  reservations should move into mctl-api's commerce budget model is an open
  question.
- Native alerts remain the owner's backstop, set by hand in the dashboard after
  the baseline is known:
  - one account-wide budget alert at `baseline + 10`;
  - Workers `notification` (never `usage_block`) at the observed baseline plus
    $5 and plus $8.
  These are reconciliation aids, not controls.

### Edge Independence

`cf-spend-observe` runs in the cluster and pushes to the in-cluster Pushgateway.
When Cloudflare is down, the read fails, `CfSpendStale` fires through
VictoriaMetrics, Alertmanager and Telegram, all of which run without the edge,
and production is unaffected because nothing in production depends on the
gate. This follows ADR 0005 decisions 5-6.

### Smallest reversible plan and cost

Phase A: three new files and one CI step. Cloudflare cost $0, cluster cost $0,
revert is one PR. Phase B adds one CronJob (10m CPU / 32Mi requests, the same as
`r2-ops-budget`) and one owner-created read-only token. Cloudflare cost $0.

## Alternatives

- **Native Workers or DO `usage_block` at $9.** Dropped. It is product-wide
  across the account, so it would stop production Workers. It still overshoots
  ("does not guarantee a maximum invoice"), and it does not cover R2, KV,
  Workers AI, AI Search or Observability.
- **Account-wide budget alerts at $5 and $8.** Dropped as the control. They
  measure total, not incremental, spend against an UNKNOWN and variable
  baseline. They are email only and about a day late. They are kept only as an
  owner-set backstop at `baseline + 10`.
- **ISOLATED_BOUNDED_PILOT now.** A separate Cloudflare account would make a
  native `usage_block` scope to experiments only, which is the only real hard
  cap. Deferred: Workers Paid on it would be a new paid plan, which this request
  forbids, and a second account means new credentials and custody. On the Free
  plan, the Free limits are already a hard $0 cap, so it is the right next step
  if FREE_ONLY proves too narrow.
- **DEFER everything.** Rejected as the overall verdict, because FREE_ONLY plus
  the CI guard costs nothing and closes the accidental-paid-resource path
  today. DEFER does apply to every paid experiment.

## Platform impact

- **Migrations and compatibility.** None for Phase A. The CI guard passes on
  current `main`, because no `usage_block` or denylisted resource exists. Task 3
  verifies this before the guard becomes required.
- **Resources.** Phase A has none. Phase B adds one CronJob every 3 h at
  10m/32Mi, plus one GraphQL or billing read per run. The GraphQL budget can
  refuse queries ("budget depleted, 5 minutes", spike #2262), and a refusal must
  read as UNKNOWN, never zero.
- **Risks and mitigations.**
  - The denylist goes stale as Cloudflare adds products. The guard fails on any
    unknown `cloudflare_*` resource type listed as paid in a reviewed table, and
    the runbook includes a quarterly review.
  - False confidence in alerts. The report and the runbook state that every
    threshold is soft.
  - Credential creep. Billing Edit is never issued to automation. Billing Read
    is declared in `tokens/manifest.tf`, so `check.tf` detects widening.
  - The baseline drifts with production growth. Baseline is re-declared per
    period, and unattributed spend counts against experiments.
  - Billing-cycle mismatch between the 22nd anchor and the subscription period.
    This is an open question to verify before Phase B thresholds.
