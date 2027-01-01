# Design: issue-1101-feat-observability-observe-only-devloop

## Current state

Repository revision read: `mctlhq/mctl-agents` main at `8fbdb5c3dfb343da731fcb1c4174dc26bd0f097e` (2026-12-15). The issue's anchor snapshot was `d8ad65b5`. Line references below are at 8fbdb5c3.

### Producers that already exist
- `orchestrator/usage_ledger.py` (ADR-012, mctlhq/.github#50)
  - `UsageRecorder` emits one record per (session, model) per turn, as deltas of the SDK's cumulative `model_usage`.
  - `_COUNTERS` (L169) maps inputTokens, outputTokens, cacheReadInputTokens, cacheCreationInputTokens and webSearchRequests to `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` and `web_search_requests`. An absent counter stays absent and is never 0 (`_int`, `_carries_usage`).
  - Correlation comes from two places. The environment supplies `_CORRELATION_ENV` (L178): temporal_workflow_id, temporal_run_id, argo_workflow_name and work_item_id. The runner supplies `correlate()` (L345): target_repo, issue_number, pr_number and execution_id.
  - `_plan` (L617-) adds outcome (success | error), num_turns, duration_api_ms, api_error_status, stop_reason and terminal_reason.
  - `DEVLOOP_STAGES` (L157) is the closed set investigator, implementer, reviewer and shepherd.
  - `PRICE_SOURCES` (L192) is mctl_catalog, provider_free and unknown. `_FORBIDDEN_COST_FIELDS` (L200) guarantees that no cost leaves the producer, because mctl-api prices records at ingest.
  - Idempotency comes from the server-derived id (session_id, result_uuid, model_key).
- `orchestrator/run_usage_collector.py` (#506) imports reviewer `model-usage-records` artefacts from `claude-review.yml`.
  - Its `_ALLOWED_FIELDS` (L106) has `retry_attempt`, pr_number and trace ids, but **no head SHA and no temporal_workflow_id**.
  - It deliberately adds no correlation from its own pod. This is consistent with the issue's observation that 207 of 218 records had an empty workflow key.
- `orchestrator/rate_limit.py`
  - `observe_rate_limit_event` (L99) extracts `RateLimitEvent.rate_limit_info`, including the healthy `allowed` / `allowed_warning` events.
  - `build_observation` (L142) produces `RateLimitObservation` (account ordinal, rate_limit_type, resets_at, overage_disabled_reason, detail).
  - The observation is persisted **only on a terminal 429**, into `.status.yaml` `rate_limited` (`run_implementer.py` L920-924, L3444-3451).
  - Non-terminal snapshots are discarded. Utilization is not captured.
  - `account_label()` (L112) is already a pseudonymous ordinal (primary | secondary | explicit label | unknown).
- `orchestrator/tracing.py` puts `gen_ai.usage.*` token attributes on spans (`_usage_counts`, L944). It records nothing about rate limits. `orchestrator/commerce_metrics.py` is the in-repo precedent for bounded-label OTel metrics with a closed attribute set.
- `docs/adr/012-model-usage-cost-attribution-contract.md` defines the four cost concepts. It also states that the billable dimension under the subscription is quota-window consumption, and it explicitly "decides nothing about dashboards".
- Related evidence:
  - `docs/spikes/devloop-regression-metrics.md` (#1014) inventories outcome and cost fields and notes that `context_eval` ratios cannot tell 0 from unmeasured.
  - `docs/spikes/854-agent-observability-gaps.md` lists the RED-metric and budget-signal gaps.
  - `docs/spikes/917-claude-ultra-capacity.md`, with `tools/spike_917_capacity.py` and `tests/test_spike_917_capacity.py`, is the exact precedent this proposal follows: an offline, stdlib-only tool over a JSONL of records, fixtures under `docs/spikes/917/`, `NOT_OBSERVED` instead of 0, and no provider-billed figure printed.
  - `docs/spikes/1110-subscription-backed-inference-research.md` covers subscription semantics.
- Repeat-work signals in code:
  - `run_shepherd.py` `MAX_REVIEW_ATTEMPTS = 5`;
  - `temporal/workflows/dev_loop.py` `DevLoopResult` (outcome, ended, pr) and `RESTARTABLE_ENDED_PREFIXES`;
  - `retry_attempt` on ledger rows;
  - several `temporal_run_id` values per workflow id after a restart following abandon.
- There is no `docs/spikes/1100*` in this checkout.

### What is missing (the actual delta)
1. No consumer joins ledger rows into a per-execution report with outcome, attempt and review cycles, cohort normalization, coverage denominators and UNKNOWN semantics.
2. No quota-snapshot record exists for allowed or warning observations, and utilization is not captured.
3. Reviewer rows cannot be tied to a head revision or a DevLoop workflow from the ledger alone.
4. No Grafana dashboard reads ledger data, and Grafana has no ledger datasource.

### Deployed state checked
- `$MCTL_GITOPS_ROOT/bootstrap/templates/observability/monitoring.yaml`:
  - chart `victoria-metrics-k8s-stack` 0.72.5;
  - Grafana image tag **12.4.2** (L391);
  - `plugins: [victoriametrics-metrics-datasource]` (L573-574) and no Claude Code Stats plugin;
  - dashboards are discovered by the sidecar from ConfigMaps labelled `grafana_dashboard: "1"`.
- `$MCTL_GITOPS_ROOT/bootstrap/templates/observability/`: Loki, Tempo and otel-collector datasources/apps exist (`loki-datasource.yaml`, `tempo-datasource.yaml`, `otel-collector.yaml`, `tracing.yaml`).
- `$MCTL_GITOPS_ROOT/bootstrap/templates/observability/academy-postgres-datasource.yaml`: a precedent for a read-only Postgres datasource that uses a column-level-granted role, with its password injected through an ExternalSecret and `$__env{}`. Its header notes that folder-level access restriction is an open follow-up.
- `$MCTL_GITOPS_ROOT/infra-components/observability/grafana-dashboards/`: existing dashboards include `mctl-agents-worker-dashboard-configmap.yaml` (Temporal task-queue metrics only) and `mctl-finops-storage-dashboard-configmap.yaml` (storage FinOps). **None of them reads usage-ledger data.**
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cronworkflow-mctl-agents-usage-collector.yaml`: schedule `21 * * * *`, `suspend: false`. The reviewer collector is deployed and active per gitops.
- `mctl_get_usage_summary` returned 403 `agent_scope_denied` in the investigate run. The 2026-12-19 amendment read it with operator access; results are in `historical-baseline-2026-12-19.md`.
- Not observed: the live Grafana version at runtime (only the gitops pin was read), the mctl-api ledger schema and summary SQL (another repository), Tempo span coverage, the plugin's licence and signature.

## Proposed solution

This proposal delivers only the R0 research outcome and an offline proof. It has three parts, all inside `mctl-agents`, none of them on a runtime path.

### 1. Research artefact `docs/spikes/1101-devloop-usage-efficiency.md`
The artefact follows the structure of the #1014 and #917 spikes (STATUS, base SHA, sources-and-limits table). Its sections:
- **Inventory**: field to state (emitted, consumed, proposed or not-observed), revision, owner. It covers the ledger, the collector, traces, rate limits, the gitops dashboards and the Grafana pin.
- **Coverage model**: the four attribution buckets.
  - Attributable: temporal_workflow_id, work_item_id or execution_id present.
  - Intentionally non-DevLoop: an agent outside `_AGENT_STAGES`, for example service-agent or mentor.
  - Unattributed: reviewer or DevLoop-stage rows with no join key.
  - Unknown.
  It also lists the producer gaps and their owners: #507 (missing producers, reviewer head SHA), #493 (SIGTERM loss of the exit flush), mctl-api#749 (outcome and latency).
- **Plugin vs native comparison** (task 3): version gate (deployed 12.4.2 vs the >=13.2 stated in the issue), licence and signature, supply chain, data model (CLI OTLP telemetry vs SDK ledger), quota support, resource cost and content-capture setting. Items not verified are marked UNVERIFIED and never assumed.
- **Quota snapshot projection** (schema below).
- **Decision.** The recommended decision is **DEFER_PLUGIN_USE_NATIVE**. Reasons:
  - the plugin would need a Grafana major upgrade, which the owner excluded;
  - its data source is local Claude Code CLI telemetry and not the SDK-driven ledger, which is mctl-claude-remote#195's territory;
  - every required DevLoop view needs ledger joins that the plugin cannot express.
  The artefact lists the minimal follow-ups with owners. Each needs a separate GO.

### 2. Offline report tool `tools/devloop_efficiency_report.py`
The tool is stdlib-only and imported by nothing, mirroring `tools/spike_917_capacity.py`. Run it with `python -I tools/devloop_efficiency_report.py RECORDS.jsonl [--outcomes OUTCOMES.json] [--quota QUOTA.jsonl] [--format md|json] [--min-cohort N] [--stale-after SECONDS]`.

- **Input records** are ADR-012-shaped usage rows, for example a sanitized export of mctl-api rows or the fixtures. The optional outcomes manifest maps execution or work item to a terminal outcome: completed, accepted_review, merged_pr, failed, in_progress or unknown. That manifest comes from `DevLoopResult`, `.status.yaml` or a GitHub state read by the operator; the tool never calls the network.
- **Dedupe** uses (session_id, result_uuid or `turns:<num_turns>`, model_key). This matches the server-derived id and the producer's `turn_key` (`usage_ledger.py` L631). Dropped duplicates are counted.
- **Per-execution rows** are keyed by execution_id, else work_item_id, else (temporal_workflow_id, temporal_run_id). Columns:
  - stage, model or canonical_model, provider and price_source;
  - session count, temporal_run count, max retry_attempt, reviewer record count for each pr_number;
  - summed duration_api_ms;
  - each token column with its coverage fraction;
  - total input, defined as input + cache_read + cache_write;
  - cache-read share as a descriptive column;
  - outcome.
- **Cost columns** are passed through only when present on the input rows: calculated_cost with pricing_version, provider_reported_cost and invoice_reconciled_cost. Each null value renders as `UNKNOWN`. A header states that subscription-backed usage is capacity, not $0, and that the list-price estimate is not an invoice.
- **Cohorts** group by (devloop_stage, canonical_model, outcome class). Metrics are tokens per successful work item and the median with the interquartile range. A cohort smaller than `--min-cohort` (default 5) yields `UNKNOWN (insufficient cohort, n=k)`. An execution is flagged as a *regression candidate* only if its total tokens exceed the cohort's Q3 + 1.5·IQR **and** it also carries at least one attributable repeat-work indicator. Cache-read share is never an input to the flag.
- **Repeat-work indicators** are emitted only from fields: sessions > 1 per execution, temporal_run count > 1, retry_attempt > 0, and reviewer records > 1 for the same (pr_number, head_sha) when head_sha is present. When head_sha is absent the output says "review repeat: UNKNOWN (no revision field)". Each indicator carries its evidence field names and a confidence of high (direct field) or medium (count-based). Timestamps are never used.
- **Quota section**: pure projection `project_quota_snapshot(info, *, observed_at, source)`. Field mapping from `RateLimitInfo` and `RateLimitObservation`:
  - `status`: allowed | allowed_warning | rejected | unknown;
  - `rate_limit_type` becomes window_kind;
  - `utilization`: only if the attribute exists, otherwise UNKNOWN;
  - `resets_at` becomes an RFC 3339 UTC value through the same `_epoch_to_iso` rule;
  - `overage_disabled_reason`;
  - quota_domain, taken from the observation's ordinal account label.
  The tool groups snapshots per (quota_domain, window_kind) and shows the latest snapshot with its freshness, marked stale after `--stale-after`. It never sums across domains.
- **Coverage header**: the attribution buckets with counts and the per-column coverage, so that "no data" never reads as zero.
- The tool reads only allowlisted keys, the same set as `run_usage_collector._ALLOWED_FIELDS` plus cost and temporal ids, and ignores everything else. It therefore cannot echo free text.

### 3. Native dashboard draft `docs/spikes/1101/devloop-usage-dashboard.draft.json`
This is a Grafana dashboard JSON with `schemaVersion` 39, matching the existing gitops ConfigMaps. It is stored in this repository as a draft only and is **not** applied to mctl-gitops. Rows:
- (a) subscription windows: status, utilization, reset and freshness for each quota domain and window kind;
- (b) usage by agent, model, provider and price_source, with tokens and the list-price estimate as separate panels;
- (c) DevLoop and PR outcomes and repeat-work efficiency;
- (d) quota interruptions, shown only if enough observations exist and otherwise as a text panel saying UNKNOWN.

Panels use `noValue: "UNKNOWN"`, never 0. Metric queries assume the closed-label metric set named in the artefact (agent, devloop_stage, provider, price_source, outcome, window_kind, quota_status). Drill-down to an execution is a data link to the ledger or Tempo by id, never a label. Datasource UIDs are placeholders, pending the open question on the read path. A schema test keeps the draft honest: it checks the label allowlist, that every panel has `noValue`, and that no id-shaped label appears.

### Fixtures
The fixtures in `docs/spikes/1101/fixtures/` are synthetic and sanitized. They cover:
- mixed cache read and write;
- missing cache fields;
- several models in one session;
- duplicate and replayed records;
- reviewer amendments, both with and without head_sha;
- no PR yet, and an uncompleted run;
- subscription vs API price_source;
- two quota domains with coincident resets;
- a 429-rejected snapshot, a stale snapshot and an unknown snapshot;
- several window kinds;
- an unattributed reviewer bucket.

A `records-schema.md` documents every field and its semantics.

### 4. Amendment from the 2026-12-19 baseline
- The offline report takes stage timings (Temporal activity times, proposal state history, PR
  check runs) as a second optional input, `--timings`, sanitized to ids and timestamps, and
  prints the waiting-time section defined in requirements.md. It still makes no network call.
- The dashboard draft (section 3) stays in scope because the 2026-12-09 owner amendment asked
  for it, but the baseline shows it does not address the main bottleneck. Recommendation to the
  owner: defer it; drop task 6 and T9 if agreed.
- The smallest change that acts on the bottleneck is a notification-only owner action queue,
  owned by mctl-agents#907. It is not implemented by this proposal.

## Alternatives

1. **Install the Claude Code Stats plugin (REUSE_PLUGIN_WITH_THIN_MCTL_PANELS).** Dropped for now. Per the issue it needs Grafana >=13.2, while 12.4.2 is pinned and the owner excluded upgrading for parity. It consumes Claude Code CLI OTLP telemetry, not the SDK ledger that DevLoop writes. It adds a third-party supply-chain item. It cannot join outcome, PR or attempt data. It can be revisited when Grafana is upgraded for unrelated reasons, scoped to the local sensors in mctl-claude-remote#195.
2. **Add producer fields and an mctl-api report endpoint now.** Dropped. The amendment forbids implementation before the #1100 baseline and owner GO. Producer gaps already have owners (#507, #493, mctl-api#749). This proposal names the delta and hands it to them.
3. **Emit per-execution Prometheus metrics with execution_id or pr labels.** Dropped. The cardinality is unbounded, which violates the issue's constraint and the closed-attribute precedent of `commerce_metrics.py`. High-cardinality drill-down belongs in ledger and trace links.
4. **Alert on token or cache thresholds.** Dropped. Alerts are explicitly out of scope, and cache-read volume is descriptive by requirement.

## Platform impact

- **Migrations:** none. There is no schema, producer, endpoint, gitops or runtime change.
- **Backward compatibility:** the new tool, docs and fixtures are not imported by any runtime module. `tests/test_worker_isolation.py` remains unaffected because the tool lives under `tools/` and is stdlib-only.
- **Resources:** zero runtime cost and no model invocation. The tests run in CI in under a second.
- **Risks and mitigations:**
  - *The report is misread as billing.* Mitigation: mandatory category labels, UNKNOWN for null costs, and a test that "invoice" or "billed" never sits next to a calculated figure.
  - *Fixtures drift from mctl-api semantics.* Mitigation: the fixtures mirror `usage_ledger._plan` output and the collector allowlist. Task 2 also pins the mctl-api summary semantics in the artefact and marks them UNVERIFIED until the mctl-api owner confirms.
  - *False anomaly flags.* Mitigation: the flag needs both a cohort outlier and an attributable indicator, small cohorts are UNKNOWN, and timestamps are never used.
  - *Privacy.* Mitigation: allowlisted input keys, a fixture and output scan for token prefixes, e-mail addresses and prompt-like keys, and no account identifiers beyond the existing ordinal label.
