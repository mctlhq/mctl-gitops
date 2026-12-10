# Cloudflare experimental spend guard: USD 10 per billing period, production-safe

## Context

Issue mctlhq/mctl-gitops#3337 is part of mctlhq/.github#462 (FinOps and cost
governance). It asks for research only (GO_RESEARCH): a plan, based on the code
and on the Cloudflare account, for USD 10 of *incremental experimental* spend per
Cloudflare billing period. The plan must leave production DNS, ingress, OAuth,
MCP, storage and independent monitoring as they are. The issue calls the USD 10 a
target, not a guaranteed maximum invoice. It asks for an explicit recommendation
(FREE_ONLY, ISOLATED_BOUNDED_PILOT or DEFER), a cost/control matrix, the residual
exposure, and the tests and runbook a later implementation would need. This
request authorizes no live billing change, blocking limit, purchase, credential,
deploy or fault injection.

This matters because the production Cloudflare account already carries spend that
is billed by usage and changes from period to period. The repo records an R2
Class A overage block of $4.50 in the 2026-10-22..11-21 cycle, against $0.52 the
cycle before (`scripts/r2-ops-budget.py`). The account is on Workers Paid
(`docs/spikes/2262-cloudflare-ai-gateway-mctl-support.md`) and runs production
Workers routes (`infrastructure/cloudflare/zones/mctl-ai/workers.tf`). Cloudflare's
only native control that can block spend is a Workers or Durable Objects spend
policy covering the whole account. On this account such a policy would also block
production Workers, so it cannot serve as an experiment-only cap.

**Recommendation: FREE_ONLY** on the production account. ISOLATED_BOUNDED_PILOT
stays a documented, gated option that needs a separate owner decision. DEFER
covers every paid experiment until that decision is made.

## User stories

- AS the platform owner I WANT a written, evidence-backed verdict on whether
  paid Cloudflare experiments can be bounded at USD 10 per period SO THAT I can
  approve or refuse experiments without risking production or an open-ended bill.
- AS an operator running an experiment I WANT a declared, reviewable budget
  envelope and a stop rule SO THAT an experiment cannot silently become a
  recurring charge.
- AS an on-call engineer I WANT spend signals that report UNKNOWN when the data
  is stale SO THAT "could not observe" is never read as "within budget".
- AS a reviewer I WANT CI to refuse an account-wide blocking spend policy or a
  new paid-product resource on the production account SO THAT nobody can add a
  production-wide kill switch or a paid plan by accident.

## Acceptance criteria (EARS)

- WHEN the spike report is merged THE SYSTEM SHALL contain one explicit
  recommendation from {FREE_ONLY, ISOLATED_BOUNDED_PILOT, DEFER}. That
  recommendation SHALL be FREE_ONLY for the production account, with the
  evidence and repo paths that support it.
- THE SYSTEM SHALL provide a cost/control matrix in the report. For each
  Cloudflare product in scope (Workers, Durable Objects, Workers AI, AI Gateway,
  AI Search, Workers KV, R2, Workers Observability/OTLP, Browser Rendering/crawl,
  Images/Stream) the matrix SHALL state: whether a native block exists, whether a
  native alert exists, whether production uses the product, the direct-endpoint
  bypasses, and the residual exposure.
- WHILE no token on the account carries `Account > Billing > Read` (none is
  declared in `infrastructure/cloudflare/tokens/manifest.tf`), THE SYSTEM SHALL
  report the account's current subscriptions, baseline usage-based charges and
  existing budget alerts as UNKNOWN. It SHALL NOT state them as observed.
- THE SYSTEM SHALL name the least privilege for each read: `Account > Billing >
  Read` for spend policies, budget alerts and billable usage, and the existing
  `Account Analytics > Read` for usage counts. `Billing > Edit` SHALL be
  separate, held only by the owner, and never issued to CI or the cluster.
- IF a change under `infrastructure/cloudflare/` declares a spend policy with
  action `usage_block`, or creates a resource of a paid usage-based product
  that is not listed in an approved experiment manifest, THEN CI SHALL fail with
  a message naming the file and the rule.
- WHEN an experiment is proposed THE SYSTEM SHALL require a declared envelope
  in `infrastructure/cloudflare/experiments/<id>.yaml`. The envelope SHALL
  declare the period, the products, a reserved USD amount, the hard request or
  concurrency bound, an expiry, the alerts at $5 and $8 incremental, the
  experiment-only stop at $9, and the $10 headroom. CI SHALL refuse the
  envelope if the reservations of all active experiments in the same period add
  up to more than USD 10.
- WHILE the spend telemetry is stale (no successful read within its staleness
  bound) THE SYSTEM SHALL expose the incremental-spend state as UNKNOWN, alert
  on it, and treat any optional paid experiment as stopped (fail closed).
  Production workloads SHALL NOT be affected.
- IF incremental experimental spend reaches $5 or $8 THEN THE SYSTEM SHALL send
  a Telegram alert. IF it reaches $9 THEN THE SYSTEM SHALL send the experiment's
  stop instruction: disable the experiment's own route or binding, or revoke its
  own token. Every action named SHALL be scoped to the experiment and never
  account-wide.
- THE SYSTEM SHALL document that every alert above is soft. Billing data lags,
  in-flight work keeps running, and stored data keeps costing money. The
  report SHALL NOT present these alerts as a hard cap.
- WHEN Cloudflare is unreachable THE SYSTEM SHALL keep the internal operation
  and the independent alarms (VictoriaMetrics, Alertmanager, Telegram, origin
  probes) running, as ADR 0005 requires. The spend check SHALL report UNKNOWN,
  not zero and not an outage of production.
- THE SYSTEM SHALL provide a rollback and reconciliation runbook. Rollback
  covers removing the guard, the telemetry and the experiment envelopes.
  Reconciliation covers comparing the invoice line items against recorded
  reservations at period close.

## Out of scope

- Any change to the live Cloudflare account during this research: spend
  policies, budget alerts, tokens, plans, purchases or resources.
- Any account-wide `usage_block` spend policy on the production account.
- Buying a new paid plan (Workers Paid on a second account, Pro or Business
  zone plan, Argo Smart Routing). ADR 0005 already defers these.
- Creating, requesting or moving credentials. Every token step stays an owner
  action out of band, the same as the existing token activation in
  `infrastructure/cloudflare/tokens/README.md`.
- A new cost ledger. Model spend stays in mctlhq/.github#48 /
  `mctl_get_usage_summary`. This proposal records reservations only as declared
  envelopes in Git and as metrics.
- Production fault injection. Proving Edge Independence in production needs a
  separate owner approval (ADR 0005, #3283).
- Editing other active proposals (#3280, #2262, #2669) or the order of the
  parent epic.
- Public docs search (.github#425). This proposal only coordinates with it: AI
  Search / Search for Agents is in the matrix as a product with no native block.

## Open questions

- Baseline is UNKNOWN. The account's current usage-based spend per period, its
  subscriptions and its existing budget alert(s) were not observed. No Billing
  Read credential is declared, and this run has no account access. Search
  snippets of Cloudflare's docs say a default $10 account-level budget alert is
  created when none exists. The fetched budget-alerts page does not state this,
  so it is unverified.
- The billing cycle anchor. `scripts/r2-ops-budget.py` uses the 22nd 00:00 UTC
  from invoices. Spend policies reset at the subscription billing period, which
  may differ. The report must confirm one anchor before thresholds are computed.
- REST paths for spend policies. The docs give only the `cf billing
  spend-policies` CLI and the term "spend policy", not a stable REST path. A
  read-only telemetry design that depends on them is UNKNOWN until verified.
- Whether a billable-usage read API exists with Billing Read at all. If not,
  telemetry falls back to GraphQL Analytics counts times a price table owned in
  Git, which is the same pattern as `r2-ops-budget`.
- Whether the owner wants ISOLATED_BOUNDED_PILOT later. A second account on the
  Free plan costs nothing but limits what can be tested. Workers Paid on it would
  be a new paid plan (USD 5/month), which this research may not authorize.
- #3291 is cited by the issue as existing monitoring. No reference to it was
  found in this clone, so it is treated as unobserved.
- Whether the guard should reuse mctl-api's commerce budget reservation model
  (`available/reserved/committed`, `mctl_get_commerce_budget`) for durable
  per-period reservations instead of Git envelopes. This proposal assumes Git
  envelopes, to avoid a second ledger.
