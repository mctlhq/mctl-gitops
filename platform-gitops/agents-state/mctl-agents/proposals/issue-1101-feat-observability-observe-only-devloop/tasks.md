# Tasks: issue-1101-feat-observability-observe-only-devloop

- [ ] 1. Write the research artefact skeleton `docs/spikes/1101-devloop-usage-efficiency.md`. Required content:
  - STATUS DRAFT, base SHA, and a sources-and-limits table in the style of `docs/spikes/devloop-regression-metrics.md`;
  - the field/query inventory over `orchestrator/usage_ledger.py` (`_COUNTERS`, `_CORRELATION_ENV`, `DEVLOOP_STAGES`, `PRICE_SOURCES`, `_FORBIDDEN_COST_FIELDS`), `orchestrator/run_usage_collector.py` (`_ALLOWED_FIELDS`), `orchestrator/tracing.py` (`_usage_counts`), `orchestrator/rate_limit.py` (`RateLimitObservation`, `observe_rate_limit_event`) and the gitops dashboards and Grafana pin;
  - the four-bucket coverage model;
  - the gap list with owners: #507, #493, mctl-api#749, #917/#1110, #1100, mctl-claude-remote#195.
  DoD: every inventory row has a revision, a state (emitted, consumed, proposed or not-observed) and an owner. Nothing unobserved is stated as absent.
- [ ] 2. Verify from the pinned `claude-agent-sdk==0.2.136` wheel which attributes `RateLimitInfo` has (status values, utilization, resets_at, rate_limit_type, overage fields). Use the hash-checked sdist from `uv.lock`, the same method as ADR-012. Record the mctl-api usage-summary semantics as UNVERIFIED unless the mctl-api owner confirms them. (depends on 1) DoD: the artefact lists the exact fields, and the quota projection maps only verified fields. Anything else is UNKNOWN.
- [ ] 3. Write the plugin vs native comparison section. It covers the version gate (Grafana 12.4.2 pinned in `bootstrap/templates/observability/monitoring.yaml` vs the stated >=13.2), licence and signature, supply chain, data model (CLI OTLP vs SDK ledger), quota support, resource cost, content capture and provisioning. Do not install anything. (depends on 1) DoD: each criterion is marked verified (with its source) or UNVERIFIED.
- [ ] 4. Add sanitized fixtures and `docs/spikes/1101/fixtures/records-schema.md`. Files: `records.jsonl`, `outcomes.json`, `quota.jsonl`, `expected-summary.json`. They cover every case in design.md "Fixtures". (depends on 2) DoD: the fixtures contain only allowlisted keys and synthetic ids, and the privacy scan in T8 passes.
- [ ] 5. Implement `tools/devloop_efficiency_report.py`. It is stdlib-only and has the following functions:
  - `load_records`, which reads allowlisted keys only;
  - `dedupe`;
  - `attribute`, which produces the four buckets;
  - `per_execution`;
  - `repeat_work_indicators`, field-based only;
  - `cohorts`, with min-cohort and Q3 + 1.5·IQR combined with an indicator;
  - `project_quota_snapshot` and `latest_quota`, with freshness and stale marking;
  - `render_md` and `render_json`, with category labels and UNKNOWN rendering.
  (depends on 4) DoD: `python -I tools/devloop_efficiency_report.py docs/spikes/1101/fixtures/records.jsonl --outcomes ... --quota ...` reproduces `expected-summary.json`. No network or model call happens. Nothing in `orchestrator/` imports it.
- [ ] 6. Draft `docs/spikes/1101/devloop-usage-dashboard.draft.json`. It is a native Grafana dashboard with schemaVersion 39, rows (a) to (d) from design.md, `noValue: "UNKNOWN"` on every panel, closed-label queries, id-based data links and placeholder datasource UIDs. (depends on 3) DoD: T9 passes. The file states that it is not applied to mctl-gitops.
- [ ] 7. Finish the artefact. Add a sanitized sample report generated from the fixtures, a before/after comparison template (success rate, latency, robustness, token dimensions for matched workloads), the decision **DEFER_PLUGIN_USE_NATIVE** (or whatever tasks 2 and 3 evidence supports), a minimal follow-up plan with owners, the infrastructure and maintenance burden, and the coverage limits. (depends on 5, 6, 8) DoD: there is exactly one decision token, every follow-up names an owner and says "requires separate owner GO", and no estimate is presented as an invoice.

- [ ] 8. (2026-12-19 amendment) Add the `--timings` input and the waiting-time section to the report
  tool, with sanitized fixtures covering an unapproved loop, an unmerged PR, parallel check
  runs and an idle gap of unknown cause. Link `historical-baseline-2026-12-19.md` from the
  research artefact. (depends on 5) DoD: T12 passes; every percentile prints its censored count.

## Tests

- [ ] T1. `tests/test_devloop_efficiency_report.py::test_totals_match_ledger_semantics`: per-agent, per-stage and per-temporal_workflow_id totals equal `expected-summary.json`. Total input equals input + cache_read + cache_write.
- [ ] T2. `test_duplicate_and_replay_counted_once`: the same (session_id, result_uuid, model_key) record twice, and a missing uuid keyed on `turns:<n>`. Each is counted once, and the dropped count is reported.
- [ ] T3. `test_missing_counter_is_unknown_not_zero`: a record without cache fields is excluded from that column's sum, its coverage is below 1, and the output shows UNKNOWN.
- [ ] T4. `test_multiple_models_kept_separate`: one session with two models gives two model rows and no merging.
- [ ] T5. `test_cache_read_alone_never_flags`: an execution with a 99% cache-read share and an outlier total but no repeat indicator is not flagged.
- [ ] T6. `test_repeat_work_attributable_only`: these are flagged with evidence fields:
  - retry_attempt > 0;
  - two temporal_run_ids;
  - two implementer sessions;
  - a reviewer record repeated with the same head_sha.
  A reviewer record without head_sha gives "UNKNOWN (no revision field)". Timestamp-adjacent records with no shared key are not linked.
- [ ] T7. `test_outcomes_and_denominators`: an execution with no PR and an uncompleted run are excluded from per-success denominators. A cohort below min-cohort gives UNKNOWN.
- [ ] T8. `test_cost_categories_and_privacy`: these hold:
  - a subscription row's cost is never rendered as 0;
  - a null provider_reported_cost or invoice_reconciled_cost renders UNKNOWN;
  - "invoice" or "billed" never labels calculated_cost;
  - the fixtures and output contain no `sk-ant`, `oauth`, e-mail, `prompt` or `completion` keys, and no account id beyond the ordinal labels;
  - non-allowlisted input keys are dropped.
- [ ] T9. `test_dashboard_draft_bounded_labels`: every label in the draft's queries is in the closed allowlist, no label matches execution, work_item, session, pr or issue, and every panel sets `noValue`.
- [ ] T10. `test_quota_projection`:
  - allowed, allowed_warning, rejected and missing status values project correctly;
  - a missing utilization is UNKNOWN;
  - a stale snapshot is marked stale;
  - two domains with coincident resets are shown separately and never summed;
  - several window kinds are kept apart;
  - an out-of-range epoch degrades to UNKNOWN, the same rule as `rate_limit._epoch_to_iso`.
- [ ] T11. `test_tool_not_imported_by_runtime`: no module under `orchestrator/` imports `tools.devloop_efficiency_report`. Existing `tests/test_worker_isolation.py` stays green.

- [ ] T12. `test_waiting_time`: parallel check runs are unioned and not summed; censored loops are
  counted and excluded from percentiles; an idle gap without a recorded cause is UNKNOWN.

## Rollback

The change is additive and confined to `docs/spikes/1101*`, `tools/devloop_efficiency_report.py` and `tests/test_devloop_efficiency_report.py`. Nothing in the runtime, gitops or mctl-api references them. To roll back, revert the PR. No data, schema, dashboard or deployment state needs undoing.
