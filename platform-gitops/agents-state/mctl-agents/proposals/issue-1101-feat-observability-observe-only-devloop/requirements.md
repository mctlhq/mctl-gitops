# Observe-only DevLoop token-efficiency, repeat-work and subscription-quota report (R0 research + offline report)

## Context

Issue mctlhq/mctl-agents#1101 asks for an observe-only, outcome-normalized view of DevLoop model usage. The view should find anomalous *work*, such as repeated reviews, retry or restart churn and expensive unproductive attempts. It must not flag high cache-read volume. The 2026-12-09 owner amendment approved research only (GO_RESEARCH): a "DevLoop Usage & Subscription Quota Dashboard" built on this issue, with no implementation approval, rollout, plugin install, live inference, credential change, alert activation or review-gate change. The R0 deliverables are:
- a coverage baseline that is shared with #1100;
- a comparison of the Grafana "Claude Code Stats" plugin with native Grafana;
- an observe-only quota-snapshot projection;
- a native dashboard-as-code draft;
- offline fixture-based acceptance;
- one decision among REUSE_NATIVE_GRAFANA, REUSE_PLUGIN_WITH_THIN_MCTL_PANELS and DEFER_PLUGIN_USE_NATIVE.

Most raw dimensions already exist:
- `orchestrator/usage_ledger.py` (ADR-012) records per-(session, model) token deltas, with correlation (temporal_workflow_id, temporal_run_id, argo_workflow_name, work_item_id, execution_id, target_repo, issue/pr), outcome, num_turns and duration_api_ms.
- `orchestrator/run_usage_collector.py` imports reviewer rows.
- `orchestrator/rate_limit.py` classifies 429s.
- mctl-api prices the token counts at ingest.

What is missing is a consumer. Nothing today joins these into a per-execution efficiency and repeat-work report that has explicit coverage and UNKNOWN semantics. Nothing persists non-terminal quota observations. No dashboard reads the ledger. This proposal delivers the R0 research artefact and a deterministic offline report tool that is exercised only on sanitized fixtures. It also delivers a native-Grafana dashboard draft that is *not* applied to mctl-gitops. Any producer, datasource, alert or rollout change is deferred to separately approved follow-ups.

## Measured baseline (2026-12-19 amendment)

`historical-baseline-2026-12-19.md` in this directory records the 30/60/90-day measurement that
the investigate run could not make. Its findings bind the scope below:

- Approval wait and idle time on open PRs dominate DevLoop latency; agent execution, queueing,
  pod startup and CI run time are small. Approval wait is waiting for a human. The cause of the
  PR idle time (a human, or unfixed review findings) is UNKNOWN.
- Same-head re-review is about 1% in the fetched runs (full rate unknown), so it is not a target. Review rounds on new heads are.
- The worker's subscription quota was rejected over a 16h span at least once, seen only in logs.

## User stories

- AS the platform operator I WANT a per-DevLoop-execution report of token dimensions, attempts, review cycles and outcome SO THAT I can see which executions spent tokens on repeated or unproductive work.
- AS the platform operator I WANT cohort comparisons, for example tokens per successful work item for each stage, model and outcome class, SO THAT anomalies are judged against comparable successful runs and not against arbitrary global thresholds.
- AS the platform operator I WANT subscription quota windows (kind, utilization, reset, status, freshness) shown separately from list-price estimates SO THAT capacity is never mistaken for spend.
- AS the FinOps / #917 owner I WANT observed usage, list-price estimate, actual billed cost and subscription quota kept as four distinct categories SO THAT no estimate is ever presented as an invoice.
- AS a security reviewer I WANT the report and dashboard to carry no prompts, completions, raw tool output, credentials, account identifiers or high-cardinality metric labels SO THAT observability cannot leak data across tenants or identities.
- AS the decision owner I WANT one evidence-backed decision (REUSE_NATIVE_GRAFANA | REUSE_PLUGIN_WITH_THIN_MCTL_PANELS | DEFER_PLUGIN_USE_NATIVE), with owners, delta and coverage limits, SO THAT I can approve or reject a narrow implementation follow-up.

## Acceptance criteria (EARS)

### Research artefact and decision
- WHEN the R0 research artefact is delivered THE SYSTEM SHALL contain a field/query inventory of ADR-012 ledger fields, `tracing.py` GenAI span attributes, `rate_limit.RateLimitObservation` and the existing Grafana dashboards, with each entry pinned to a repository revision and marked emitted, consumed, proposed or not-observed.
- WHEN the research artefact states a gap THE SYSTEM SHALL name the existing owner issue (#507, #493, mctl-api#749, #917, #1110, #1100, mctl-claude-remote#195) or state that no owner exists.
- WHEN the research artefact concludes THE SYSTEM SHALL record exactly one of REUSE_NATIVE_GRAFANA, REUSE_PLUGIN_WITH_THIN_MCTL_PANELS or DEFER_PLUGIN_USE_NATIVE, with the evidence for it, a minimal follow-up plan with owners, the estimated infrastructure and maintenance burden, and explicit coverage limits.
- IF #1100 findings show that every required view already exists THEN THE SYSTEM SHALL recommend reuse and closing #1101 as NOT_PLANNED instead of new code.

### Offline report semantics
- WHEN the report tool is given a JSONL file of ADR-012 usage records THE SYSTEM SHALL reproduce the mctl-api usage-summary token totals for each agent, stage and temporal_workflow_id over the same records, without double counting.
- WHEN two records share the derived identity (session_id, result_uuid or `turns:<num_turns>`, model_key) THE SYSTEM SHALL count that identity once and report the number of duplicates dropped.
- THE SYSTEM SHALL report input, cache-write, cache-read and output tokens as separate columns. It SHALL compute total input as `input_tokens + cache_read_tokens + cache_write_tokens`, as `usage_ledger.py` documents, and label that field semantic in the output.
- IF a token counter is absent on a record THEN THE SYSTEM SHALL treat it as UNKNOWN for that record. It SHALL exclude the record from that column's sum and report the coverage of that column (records reporting / records total). It SHALL never treat the counter as 0.
- WHILE a cohort has fewer members than the configured minimum THE SYSTEM SHALL report the comparison for that cohort as UNKNOWN (insufficient cohort) and not as anomalous.
- THE SYSTEM SHALL never classify an execution as anomalous on cache-read volume or cache-read share alone.
- WHEN an execution has an attributable repeat-work indicator THE SYSTEM SHALL report the indicator, the candidate cause, the evidence fields it was derived from and a confidence level. Attributable indicators are:
  - more than one implementer session under the same execution or work item;
  - more than one reviewer record for the same pr_number with the same head revision, when a head revision is present;
  - a `retry_attempt` above 0;
  - more than one `temporal_run_id` under one `temporal_workflow_id`.
- IF a repeat-work indicator could only be inferred from timestamps or temporal proximity THEN THE SYSTEM SHALL NOT report it.
- WHEN a record lacks `temporal_workflow_id`, `work_item_id` and `execution_id` THE SYSTEM SHALL count it in an explicit "unattributed" bucket. The report denominator SHALL show the attributable, intentionally non-DevLoop, unattributed and unknown buckets.
- WHEN an execution has no PR yet, or no terminal outcome, THE SYSTEM SHALL report its outcome as in-progress or UNKNOWN. It SHALL exclude that execution from "per successful work item" denominators.

### Cost and quota categories
- THE SYSTEM SHALL keep observed tokens, list-price estimate (`calculated_cost` with `pricing_version` / `price_source`), provider-reported or invoice-reconciled cost, and subscription quota as separate, labelled categories. When the provider-reported or invoice-reconciled cost is null it SHALL show UNKNOWN.
- THE SYSTEM SHALL NOT render a subscription-backed run's cost as 0, and SHALL NOT render a list-price estimate as an invoice or billed amount.
- WHEN a quota snapshot is projected from an SDK `RateLimitEvent.rate_limit_info` or a `RateLimitObservation` THE SYSTEM SHALL carry quota_domain, provider, auth_mode, window_kind, utilization, resets_at (UTC), status (allowed | allowed_warning | rejected | unknown), observed_at, source, freshness and overage status. Any field the source did not supply SHALL be UNKNOWN. quota_domain is a pseudonymous label such as the `account_label()` ordinal.
- IF a quota snapshot is older than the configured freshness bound THEN THE SYSTEM SHALL mark it stale and SHALL NOT present it as current capacity.
- THE SYSTEM SHALL NOT sum utilization across quota domains, assume a universal five-hour window, or derive quota contribution from token counts or prices.

### Privacy and cardinality
- THE SYSTEM SHALL NOT read, store or emit prompts, completions, raw tool output, credentials, token prefixes, e-mail addresses or account identifiers. Fixture and output scans SHALL verify this.
- WHERE the draft dashboard uses metric labels THE SYSTEM SHALL restrict them to closed vocabularies (agent, devloop_stage, provider, price_source, outcome, window_kind, quota status). Execution, work-item, PR and session ids SHALL appear only in ledger or trace drill-down links, never as Prometheus/VictoriaMetrics labels.
- WHILE this proposal is in effect THE SYSTEM SHALL make no change to mctl-gitops, Grafana plugins, datasources, alert rules, `rate_limit.py` behaviour, review gates, #906 ceilings or any runtime path. It SHALL also make no model invocation.

### Waiting time and critical path (2026-12-19 amendment)
- THE SYSTEM SHALL report, per DevLoop execution where observable, approval wait, implement
  queue, agent execution, PR checks running and PR idle time, without adding parallel stages
  together.
- WHEN an execution is not approved or its PR is not merged THE SYSTEM SHALL report it as
  censored and SHALL state the censored count next to every percentile.
- IF the cause of an idle PR cannot be told from recorded events THEN THE SYSTEM SHALL report it
  as UNKNOWN.
- THE SYSTEM SHALL NOT treat an unapproved proposal as waste or as a reason to relax approval.

## Out of scope

- Installing the Claude Code Stats plugin, upgrading Grafana, or applying any dashboard, datasource or alert to mctl-gitops.
- New producer fields, ledger schema changes, mctl-api endpoints or new stores. These are follow-ups gated on owner GO and owned by #507, #493, mctl-api#749 and #917/#1110.
- Persisting non-terminal `RateLimitEvent` snapshots at runtime. A projection is defined here; the producer is a follow-up.
- Throttling, WAITING_FOR_QUOTA, Codex/paid fallback, session restarts, review suppression, budget enforcement, routing (mctlhq/.github#414) and changes to #906 ceilings.
- Local Claude/Codex sensors, owned by mctlhq/mctl-claude-remote#195.
- An MCP App view. It is a later optional consumer of the same read API.

## Open questions

- Which ledger read path may a native dashboard use? Two candidates exist:
  - (a) a column-scoped read-only Postgres role on aggregated ledger views, following the academy datasource precedent in `bootstrap/templates/observability/academy-postgres-datasource.yaml`;
  - (b) bounded OTLP metrics emitted alongside ledger records into VictoriaMetrics.
  This needs a decision from the mctl-api owner. The draft targets (a) for drill-down tables and (b) for trends, and marks both as unapplied.
- Reviewer ledger rows come from `run_usage_collector._ALLOWED_FIELDS` and carry no head SHA or temporal_workflow_id. "Same revision reviewed again" is therefore only attributable via an external reviewer artefact or receipt join. Is ADR-025 review-receipt data an acceptable join source, or must the collector gain a head-SHA field (#507 owner)?
- Does the pinned `claude-agent-sdk==0.2.136` `RateLimitInfo` expose a `utilization` field and an `allowed_warning` status? The issue cites observed utilization 1.00/1.02, but this run did not verify it from the wheel. Task 2 verifies it; until then utilization is UNKNOWN.
- The issue says the plugin requires Grafana >=13.2. The deployed Grafana pin is 12.4.2 (`bootstrap/templates/observability/monitoring.yaml`). The plugin's licence, signature and OTLP-only data model were not fetched in this run and stay to be verified in task 3.
- The investigate run got 403 `agent_scope_denied` from `mctl_get_usage_summary`. The ledger was read on 2026-12-19 with existing operator access (see the baseline); the Investigator scope is unchanged.
- The #1100 baseline is not present in this repository (no `docs/spikes/1100*`). R0 assumes #1100 lands its own diagnostic, and this artefact cross-references it rather than duplicating it.
