# Tasks: issue-3280-feat-observability-tell-cloudflare-edge

- [ ] 1. Pre-flight checks, read-only.
  - From a pod in `monitoring`, `curl -s https://mctl.ai/cdn-cgi/trace` and confirm a 200 with a `colo=` line, not blocked by WAF or Access.
  - `kubectl get svc -n admins,labs,mctl-api` to confirm the Service names and ports for mctl-web, mctl-docs, mctl-telegram, mctl-alice and mctl-api.
  - `kubectl get networkpolicy -n admins` to confirm whether `monitoring` may reach mctl-web and mctl-docs.

  DoD: the results are recorded in the PR description. Any blocker stops the PR.
- [ ] 2. (depends on 1) In `infra-components/observability/blackbox/blackbox-exporter.yaml`:
  - add module `http_cf_trace_near` with the near-colo `fail_if_body_not_matches_regexp`;
  - rename the ConfigMap from `blackbox-exporter-modules-2` to `-3`, and the Deployment volume reference with it;
  - add a comment on the colo list and on how `probe_failed_due_to_regex` is used.

  DoD: `kubectl apply --dry-run=client` passes and both names match.
- [ ] 3. (depends on 2) In `infra-components/observability/blackbox/vmprobes.yaml`, add VMProbe `cf-edge-colo` (job `cf-edge-colo`, 60s, target `https://mctl.ai/cdn-cgi/trace`). DoD: the manifest validates in `validate-manifests.yml`.
- [ ] 4. (depends on 1) In `vmprobes.yaml`, add five `origin-direct` VMProbes:
  - mctl-web, mctl-docs, mctl-telegram, mctl-alice, mctl-api;
  - each with a `staticConfig.labels.public_instance` equal to the public probe's exact `instance`;
  - Service DNS names as verified in task 1.

  DoD: each target resolves to a verified Service and port.
- [ ] 5. (depends on 1, only if needed) In `bootstrap/templates/mctl-platform/`, add a NetworkPolicy that admits namespace `monitoring` to the mctl-web and mctl-docs pods in `admins`. DoD: it is scoped by podSelector, and no other namespace or port is opened.
- [ ] 6. (depends on 3, 4) Create `infra-components/observability/vm-rules/edge-classification-alerts.yaml` with VMRule `mctl-edge-classification`, group `mctl.edge.classify`. It contains:
  - recording rules `mctl:cf_edge_off_region` and `mctl:origin_direct_success`;
  - alerts `EdgeDegradation` (warning), `PublicAccessOutage` (critical) and `ServiceOutage` (critical), each with a `class` label;
  - a header comment that states the hard rule and reserves `class: external-dependency-outage` for the mctl-rules#7 signal.

  DoD: `scripts/check-vm-rules.sh` passes.
- [ ] 7. (depends on 3, 4) In `vm-rules/blackbox-alerts.yaml`, extend `BlackboxProbeMetricAbsent` with `absent()` for `cf-edge-colo`, `origin-direct` and `mctl-api-healthz`. Nothing else in that file changes. DoD: the existing `blackbox-alerts_test.yaml` cases pass unmodified, and the new absent cases are added.
- [ ] 8. (depends on 6) In `bootstrap/templates/observability/monitoring.yaml`, add two routes:
  - `EdgeDegradation` to `"null"`;
  - `PublicAccessOutage|ServiceOutage` to `"null"` initially (24h shadow).

  Add no `inhibit_rules`. DoD: the rendered Alertmanager config passes `amtool check-config` in CI, if available, or the existing manifest validation.
- [ ] 9. (depends on 8) Add `scripts/check-no-steering-inhibition.sh` with `--selftest` and wire it into `.github/workflows/validate-manifests.yml`. It fails when:
  - any `inhibit_rules` references the steering signal or the class names, or
  - any public-failure alert, or `PublicAccessOutage`/`ServiceOutage`, is routed to `"null"`.

  The 24h shadow route of task 8 is allowed only through an explicit, dated allow-list entry that task 11 removes. DoD: the selftest proves both the reject and the accept paths.
- [ ] 10. (optional, depends on 6) Add a Grafana dashboard ConfigMap under `infra-components/observability/grafana-dashboards/` showing edge off-region, public versus origin-direct success and duration per instance. DoD: the dashboard renders in Grafana.
- [ ] 11. (depends on 8, after 24h with no false `ServiceOutage`) Open a follow-up PR that routes `PublicAccessOutage|ServiceOutage` to `telegram` and removes the shadow allow-list entry. DoD: merged, and the guard runs with no allow-list.
- [ ] 12. (follow-up, separate issue) Once mctl-rules#7 publishes its storage metric, add an `ExternalDependencyOutage` rule with `class: external-dependency-outage`. Also extend origin-direct to secrets, app, ops, grafana, agent, auth and git. DoD: an issue is filed and linked to epic mctlhq/.github#462 and #3144.
- [ ] 13. Comment on #3144's pending proposal that its item 3 is replaced by #3280's classes, and link this proposal. DoD: the comment is posted.

## Tests

All fixtures are in `vm-rules/tests/edge-classification-alerts_test.yaml`. The `rule_files` list loads both `generated/edge-classification-alerts.yaml` and `generated/blackbox-alerts.yaml`.

- [ ] T1. Steering episode: off-region 1 (`probe_failed_due_to_regex=1`, status 200), public `probe_success=1` with `probe_duration_seconds=4`, origin-direct 1, for 10m. Expect `EdgeDegradation` only. `PublicEndpointDown`, `PublicAccessOutage` and `ServiceOutage` do not fire.
- [ ] T2. Steering with a real public failure: off-region 1, `platform-public` `probe_success=0`, origin-direct 1. Expect `PublicEndpointDown` (critical, labels identical to `blackbox-alerts_test.yaml`) and `PublicAccessOutage`. Steering suppresses nothing.
- [ ] T3. Public failure near-region: off-region 0, public 0, origin 1. Expect `PublicAccessOutage` and `PublicEndpointDown`, and no `EdgeDegradation`.
- [ ] T4. Service outage: origin-direct for `https://tg.mctl.ai/healthz` 0, public 0. Expect `ServiceOutage` for that instance. `PublicAccessOutage` does not fire, because origin is not healthy, and the other services stay quiet.
- [ ] T5. Missing off-region sample: no `cf-edge-colo` series, public slow. Expect no `EdgeDegradation`, and `BlackboxProbeMetricAbsent{job="cf-edge-colo"}` after 15m.
- [ ] T6. Missing origin-direct sample: expect no `PublicAccessOutage` or `EdgeDegradation`, and `BlackboxProbeMetricAbsent{job="origin-direct"}` after 15m.
- [ ] T7. Recovery: the T1 then T4 series return to healthy near-region. All class alerts resolve at the next evaluation after the `for:` window.
- [ ] T8. Off-region with a slow public probe and failing origin: expect `ServiceOutage` and no `EdgeDegradation`.
- [ ] T9. `scripts/check-no-steering-inhibition.sh --selftest` rejects a fixture with an `inhibit_rules` entry on `EdgeDegradation`, and one with `PublicEndpointDown` routed to `"null"`.
- [ ] T10. The existing `blackbox-alerts_test.yaml` passes unchanged, apart from the added absent cases.
- [ ] T11. After deploy, live checks:
  - `mctl:cf_edge_off_region` reports 0 or 1 every minute;
  - during the next HH:01-HH:08 steering window (14-20 UTC) it shows 1 while `mctl:origin_direct_success` stays 1;
  - only `EdgeDegradation` appears.

## Rollback

Revert the PR. ArgoCD then:
- restores `blackbox-exporter-modules-2` and rolls the pod;
- prunes the `cf-edge-colo` and `origin-direct` VMProbes and the `mctl-edge-classification` VMRule;
- removes the two Alertmanager routes and any added NetworkPolicy.

`BlackboxProbeMetricAbsent` returns to its three original terms in the same revert, so no absent alert is left firing for a removed job. Existing paging alerts are never modified by this change, so a rollback cannot reduce outage coverage. If only the new critical classes misbehave, a one-line follow-up can move `PublicAccessOutage|ServiceOutage` back to `"null"` without reverting the probes.
