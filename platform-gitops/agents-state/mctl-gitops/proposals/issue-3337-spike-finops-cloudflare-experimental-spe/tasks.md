# Tasks: issue-3337-spike-finops-cloudflare-experimental-spe

Phase A changes only docs and CI, with no change to the live Cloudflare account.
Phase B is gated: it starts only after the owner decides on this proposal **and**
creates a Billing Read token out of band. Phase B tasks must not be started
before that decision is recorded on #3337.

## Phase A: report, envelopes, CI guard (no live change)

- [ ] 1. Write `docs/spikes/3337-cloudflare-experimental-spend-guard.md`. It
  holds: the verdict FREE_ONLY (ISOLATED_BOUNDED_PILOT gated, DEFER for paid);
  the cost/control matrix from design.md; the native-control evidence (spend
  policies, budget alerts and AI Gateway budgets, with doc URLs and the read
  date 2026-12-07); a baseline table with every figure marked UNKNOWN and the
  reason (no Billing Read token, see `infrastructure/cloudflare/tokens/manifest.tf`);
  the least-privilege table (Billing Read versus Billing Edit versus Account
  Analytics Read); the residual exposure; and an "Enforcement gaps" section.
  DoD: the report is merged, links ADR 0005, #3280, the 2262 spike, .github#48
  and .github#425, and says explicitly that no threshold is a hard cap.
- [ ] 2. Add `infrastructure/cloudflare/experiments/README.md` with the envelope
  schema (`id, owner, period, products, reserved_usd, hard_bound, expires,
  stop_action, alert_usd [5, 8], stop_usd 9, ceiling_usd 10`), plus
  `infrastructure/cloudflare/experiments/_example.yaml.disabled`. DoD: the
  README states that `reserved_usd` must be 0 under FREE_ONLY and that the
  envelope is the only reservation record (no new ledger).
- [ ] 3. (depends on 2) Add `scripts/validate-cloudflare-spend-guard.py` with
  `--selftest`. The script refuses `usage_block` or spend-policy resources in
  `infrastructure/cloudflare/**/*.tf`, refuses denylisted paid-product resource
  types that no envelope names, refuses envelopes whose `reserved_usd` sums to
  more than 10 in one period, refuses expired or unbounded envelopes, and
  refuses a `cloudflare_ai_gateway` without `byok_only = true`. DoD: the
  selftest passes, the script passes on current `main` with zero findings, and
  each rule has a failing fixture.
- [ ] 4. (depends on 3) Add the guard as a step in
  `.github/workflows/validate-manifests.yml`, with a path filter on
  `infrastructure/cloudflare/**` and `scripts/validate-cloudflare-spend-guard.py`.
  DoD: the `validate` check runs it on a PR and on `merge_group`.
- [ ] 5. Write `docs/runbooks/cloudflare-experiment-spend.md`. It covers the
  experiment lifecycle (declare, review, run, stop, expire); stop actions that
  stay inside the experiment (remove the experiment's own Worker route or
  binding, delete its own gateway through `cloudflare-apply.yml`, revoke its own
  token in the dashboard and in `tokens/manifest.tf`); the reconciliation of the
  period-close invoice against envelopes and metrics; and the custody rules
  (Billing Edit owner-only, never in CI, Vault, chat or issue). Link it from
  `CLAUDE.md` under Secrets Management, next to the other runbooks. DoD: the
  runbook is merged and the link is present.

## Phase B: telemetry and fail-closed gate (owner-gated, not authorized by this request)

- [ ] 6. (gate: owner decision on #3337) The owner creates the account-owned
  token `cf-spend-observe (read-only billing)` with `Account > Billing > Read`
  (plus `Account Analytics > Read` if the fallback is used) and stores it in
  Vault `platform/cf-spend-observe`. A PR adds the permission group ID to the
  `pg` map and the token entry to `tokens/manifest.tf`. DoD: the
  `tokens/check.tf` plan is green, and no Billing Edit group appears in the
  manifest.
- [ ] 7. (depends on 6) Verify the billing read surface: which REST paths return
  spend policies and billable usage with Billing Read, whether a default budget
  alert exists, and the subscription period anchor compared with the 22nd. The
  owner runs this with their own session. DoD: the findings are appended to the
  spike report, and the open questions on REST paths and the cycle anchor are
  closed or still marked UNKNOWN.
- [ ] 8. (depends on 7) Add `scripts/cf-spend-observe.py`, its generated
  ConfigMap, the CronJob `observability/blackbox/cf-spend-observe.yaml` (a copy
  of the `r2-ops-budget.yaml` security and scheduling settings), the
  ExternalSecret in `observability/secrets/`, and
  `tests/test_cf_spend_observe_cronjob.py`. DoD: the selftest covers a failed
  read (pushes only `read_ok=0`), a GraphQL budget refusal (UNKNOWN, not zero),
  and the period rollover.
- [ ] 9. (depends on 8) Add `observability/vm-rules/cf-spend.yaml`
  (`CfSpendExperimentAt5`, `CfSpendExperimentAt8`, `CfSpendExperimentStop`,
  `CfSpendReadFailing`, `CfSpendStale`, each with the `unless period_end`
  guard), add `vm-rules/tests/cf-spend_test.yaml`, and add a Telegram route for
  `alertname =~ "CfSpend.*"` in
  `platform-gitops/bootstrap/templates/observability/monitoring.yaml`, next to
  `R2Ops.*`. DoD: the vmalert unit tests pass, and the route has no inhibit
  rules.
- [ ] 10. (depends on 8) Have the CronJob write a `cf-spend-gate` state
  (`open|stop`, plus a timestamp) for experiments to read. Document the
  experiment-side check in the runbook: missing, stale or `stop` all mean
  refuse. DoD: no production workload references the gate. A grep check in the
  guard script enforces this.
- [ ] 11. (depends on 7, owner action) The owner sets the native backstops by
  hand: one account budget alert at `baseline + 10`, and optionally Workers
  spend policies with action `notification` only. These are recorded in the
  runbook. DoD: the runbook records the values set and the date. No
  `usage_block` exists.

## Tests

- [ ] T1. Threshold (synthetic): vmalert unit tests feed `cf_spend_*` series at
  $4.99, $5, $8, $9 and $10.01 incremental and assert exactly At5, At8 and Stop.
  No alert fires for account spend that is baseline only.
- [ ] T2. Stale metering: no success timestamp for longer than the bound
  produces `CfSpendStale`, and the gate reads `stop`. When `read_ok=0` follows a
  good read, the last figure is kept and never lowered.
- [ ] T3. Period rollover: figures from the previous period do not alert once
  `time() >= cf_spend_period_end_timestamp_seconds`, and an absent `period_end`
  still alerts (the same as the r2-ops-budget test cases).
- [ ] T4. Idempotency: running the observer twice in one period, or retrying a
  push, gives identical metrics. The guard script gives the same result on
  re-runs and does not depend on file order.
- [ ] T5. Concurrency and reservations: guard fixtures with two active envelopes
  reserving 6 and 5 in one period fail. Envelopes of 6 and 4 pass. An envelope
  without `hard_bound` fails.
- [ ] T6. Bypass: guard fixtures fail for a `usage_block` string, a denylisted
  resource type with no envelope, and an AI Gateway with `byok_only = false`.
  The report's matrix lists the direct-endpoint bypasses (direct provider calls,
  Workers AI binding, R2 S3 endpoint) as uncovered.
- [ ] T7. Production safety: run the guard on current `main` and get zero
  findings. Grep checks that no production values or Worker reference
  `cf-spend-gate`.
- [ ] T8. Edge Independence, contained and never in production: in a unit or CI
  test, make the observer's Cloudflare endpoint unreachable (DNS failure or
  timeout). Expect `read_ok=0`, then `CfSpendStale` after the bound, alerts
  routed through Alertmanager without Cloudflare, and no production effect.
  Production fault injection remains out of scope (ADR 0005, #3283).

## Rollback

- Phase A: revert the PR. This removes the report, the `experiments/` folder,
  the guard script and its `validate-manifests.yml` step. Nothing in Cloudflare
  or the cluster changes.
- Phase B: revert the PR, which removes the CronJob, ExternalSecret, VMRule,
  route and gate. The owner then revokes the `cf-spend-observe` token in the
  dashboard and removes its entry from `tokens/manifest.tf` in the same PR, so
  `check.tf` stays green, and deletes the Vault path. Native budget alerts set
  by hand are removed or kept by the owner in the dashboard.
- Experiment stop, if spend runs away: carry out the envelope's `stop_action`
  (remove the experiment-only route or binding or gateway via
  `cloudflare-apply.yml`, or revoke the experiment's token). Then, at period
  close, compare the invoice against the envelopes and record the gap in the
  runbook. Never apply an account-wide `usage_block` as an emergency stop on
  the production account. If the owner does it anyway as break-glass, follow
  `docs/runbooks/cloudflare-operations.md` section 1 and remove it within the
  same period.
