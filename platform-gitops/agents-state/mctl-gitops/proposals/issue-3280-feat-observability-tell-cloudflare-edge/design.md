# Design: issue-3280-feat-observability-tell-cloudflare-edge

## Current state

### Probes

- `platform-gitops/infra-components/observability/blackbox/blackbox-exporter.yaml` defines a single `Deployment/blackbox-exporter` in `monitoring` (image `prom/blackbox-exporter:v0.25.0`, `replicas: 1`). Its modules live in ConfigMap `blackbox-exporter-modules-2`. The modules are `http_2xx`, `http_redirect`, `http_mcp_tools_list` and `http_bearer_challenge`, all with `preferred_ip_protocol: ip4`. The file's header asks that any module edit bump the ConfigMap suffix in two places: the ConfigMap name and the Deployment volume. The process reads `blackbox.yml` only at startup and on SIGHUP. The header also says outright: "Treat PublicEndpointDown as 'the path is broken somewhere', not as proof of where." That gap is what this issue closes.
- `platform-gitops/infra-components/observability/blackbox/vmprobes.yaml` holds one VMProbe per job. Every job except `redloop-staging-healthz` probes a public `https://*.mctl.ai` URL through Cloudflare: `mctl-telegram-healthz`, `platform-public`, `redirect-zones`, `forgejo-healthz`, `zitadel-public`, `mctl-api-healthz`, `platform-web`, `mctl-alice-healthz` and the `academy-mcp*` jobs. `redloop-staging-healthz` is the precedent for an origin-direct probe: it targets `http://redloop-redloop-synthetic-staging-base-service.redloop.svc.cluster.local/healthz`, which follows the base-service naming `<ns>-<service>-base-service`. vmagent selects VMProbes with `selectAllByDefault: true`.
- No probe records the serving Cloudflare data center, and no `/cdn-cgi/trace` probe exists. The only `cdn-cgi` references in the repo are Access paths, in `access-login-probe-script.yaml` and the `infrastructure/cloudflare/account/*.tf` files.

### Alerts

- `platform-gitops/infra-components/observability/vm-rules/blackbox-alerts.yaml` defines VMRule `mctl-blackbox-alerts`, group `mctl.availability`:
  - `PublicEndpointDown`: `probe_success{job="platform-public"} == 0`, `for: 3m`, critical.
  - `RedirectZoneNotRedirecting`.
  - `BlackboxProbeMetricAbsent`: `absent()` for `platform-public`, `redirect-zones` and `mctl-telegram-healthz`, `for: 15m`, warning.
  - `PublicEndpointCertificateExpiringSoon`.
- Per-service public alerts live in `mctl-api-alerts.yaml`, `platform-web-alerts.yaml`, `mctl-alice-alerts.yaml`, `forgejo-alerts.yaml`, `zitadel-alerts.yaml` and `mctl-telegram-alerts.yaml` (`ServiceUnavailable`). All of them match on `job=` alone.
- Tests live in `vm-rules/tests/*_test.yaml`, for example `blackbox-alerts_test.yaml`. They run through `scripts/check-vm-rules.sh` from `.github/workflows/validate-manifests.yml`. The script extracts each VMRule's `.spec` into `tests/generated/` and runs `promtool check rules` and `promtool test rules`. A test may list several generated rule files.
- Alertmanager routing is in `platform-gitops/bootstrap/templates/observability/monitoring.yaml`, from about line 610. The default receiver is `mctl-agent`, and there are explicit routes to `telegram`, `mctl-agent-paged` and `"null"`. `grep inhibit` over that file finds no `inhibit_rules` today. That is the state the hard rule must preserve, at least for anything that touches the new signals.

### Network reachability for origin-direct probes

- The tenant chart, `platform-gitops/helm-charts/tenant/templates/networkpolicy.yaml` section 7, renders `allow-ingress-from-monitoring` (all pods, all ports, from namespace `monitoring`) in tenant namespaces. This covers `labs` (mctl-telegram, mctl-alice). The policy sits inside a templated loop, and whether the `admins` namespace receives it was not confirmed. `bootstrap/templates/mctl-platform/mctl-agent.yaml:319` adds a separate `allow-monitoring-to-mctl-agent` in `admins`, which suggests it might not.
- `bootstrap/templates/mctl-platform/mctl-api-netpol.yaml` already admits `monitoring` into namespace `mctl-api`.
- Traefik cannot be used as the origin-direct hop: per the issue, `TLSOption default` requires the Cloudflare client certificate.

### Related proposal

`platform-gitops/agents-state/mctl-gitops/proposals/issue-3144-spike-observability-investigate-hnn-prob/` has status `proposed`. Its item 3 adds `job="blackbox-vantage"` multi-vantage alerts. It was written before the root cause was known, and the owner's amendment on #3280 replaces it. This proposal touches different job names, so the two do not double-count.

### Deployed state checked:

- `mctl_get_service_config team=labs service=mctl-telegram` returned host `tg.mctl.ai`, port `8080`, `base-service`, image `0.162.8`.
- `mctl_get_service_status team=labs service=mctl-alice` returned Argo app `labs-mctl-alice`, Healthy/Synced, host `alice.mctl.ai`, port `8080`, destination namespace `labs`.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-web/values.yaml`: ingress hosts `mctl.ru`, `mctl.ai`, `service.port: 80`. mctl.ai is served by `admins/mctl-web`.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-docs/values.yaml`: `port: 80`, `containerPort: 8080`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-alice/values.yaml`: liveness `/healthz` and readiness `/readyz` on `http`, port 8080.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: `port: 8080`, readiness `/readyz`.
- Not in `$MCTL_GITOPS_ROOT/services`: `admins/mctl-api` and `admins/mctl-agent`. Both are deployed from `bootstrap/templates/mctl-platform/` (the external mctl-api chart), so the mctl-api Service name is not observable here. This is an open question.
- Not observed: live VictoriaMetrics series (no PromQL tool in this run), Cloudflare WAF/Access rules for `mctl.ai/cdn-cgi/trace`, live NetworkPolicies in `admins`. These are not assumed absent. Each becomes a verification task.

## Proposed solution

There are three additive pieces: one probe for the edge location, one probe job for origin-direct health, and one new VMRule with the classes. Nothing existing is inhibited, rerouted or rewritten.

### 1. Edge-location signal (`blackbox-exporter.yaml`, `vmprobes.yaml`)

Add a module `http_cf_trace_near` to the ConfigMap and rename it `blackbox-exporter-modules-2` to `-3`, both in the ConfigMap and in the Deployment volume:

```yaml
http_cf_trace_near:
  prober: http
  timeout: 10s
  http:
    method: GET
    valid_status_codes: [ 200 ]
    follow_redirects: false
    preferred_ip_protocol: ip4
    ip_protocol_fallback: false
    # Near data centers only. A 200 with any other colo= fails ONLY the regexp,
    # which blackbox reports as probe_failed_due_to_regex=1.
    fail_if_body_not_matches_regexp:
      - '(?m)^colo=(FRA|MUC|DUS|HAM|BER|TXL|STR|AMS|BRU|CDG|MRS|ZRH|GVA|VIE|PRG|WAW|CPH|ARN|OSL|HEL|LHR|MAN|DUB|MAD|BCN|MXP|LUX)$'
```

Add VMProbe `cf-edge-colo` with `jobName: cf-edge-colo`, interval 60s and target `https://mctl.ai/cdn-cgi/trace`. Cloudflare serves this endpoint from the edge without contacting the origin, so it reports the edge the cluster's egress lands on. That is the same path every public probe takes.

Using one probe instead of two is deliberate. blackbox-exporter v0.25.0 emits `probe_failed_due_to_regex` and `probe_http_status_code`, so one probe tells three cases apart:
- near: success.
- off-region: status 200 and regex failure.
- edge unreachable: status not 200 or 0.

Recording rule, in the new VMRule:

```
mctl:cf_edge_off_region =
  max without (instance) (
    probe_failed_due_to_regex{job="cf-edge-colo"}
    * on (job, instance) (probe_http_status_code{job="cf-edge-colo"} == bool 200)
  )
```

The result is 1 when the edge answered from off-region, 0 when it answered near or failed, and absent when the probe is missing. An absent value never turns into 0, so the Unknown class holds.

### 2. Origin-direct probes (`vmprobes.yaml`)

Add one VMProbe per first-wave service, all with `jobName: origin-direct`, module `http_2xx` and interval 60s. Each has `targets.staticConfig.labels.public_instance` set to the exact `instance` of the matching public probe:

| VMProbe | target (Service DNS) | public_instance |
|---|---|---|
| origin-direct-mctl-web | `http://admins-mctl-web-base-service.admins.svc.cluster.local/` | `https://mctl.ai/` |
| origin-direct-mctl-telegram | `http://labs-mctl-telegram-base-service.labs.svc.cluster.local:8080/healthz` | `https://tg.mctl.ai/healthz` |
| origin-direct-mctl-alice | `http://labs-mctl-alice-base-service.labs.svc.cluster.local:8080/healthz` | `https://alice.mctl.ai/healthz` |
| origin-direct-mctl-docs | `http://admins-mctl-docs-base-service.admins.svc.cluster.local/` | `https://docs.mctl.ai/` |
| origin-direct-mctl-api | `http://<mctl-api Service>.mctl-api.svc.cluster.local:<port>/healthz` | `https://api.mctl.ai/healthz` |

The Service names follow the `redloop-staging-healthz` precedent, `<ns>-<svc>-base-service`. The implementer confirms each name and port with `kubectl get svc` (read-only) before merging. The label is `public_instance` and not `service`, because the existing alerts set their own `service:` label, and a series label of the same name would be overwritten or collide in routing.

If `admins` does not already admit `monitoring`, add a narrow NetworkPolicy next to `allow-monitoring-to-mctl-agent` in `bootstrap/templates/mctl-platform/`. It admits only from `monitoring`, scoped to the mctl-web and mctl-docs pods.

Recording rule:

```
mctl:origin_direct_success =
  label_replace(probe_success{job="origin-direct"}, "instance", "$1", "public_instance", "(.+)")
```

This lets class rules join public and origin samples `on (instance)`.

### 3. Alert classes: `vm-rules/edge-classification-alerts.yaml`

Add a new VMRule, `mctl-edge-classification`. Group `mctl.edge.classify` (interval 60s) holds the two recording rules above and the alerts below. Let `PUBLIC_JOBS = "platform-public|mctl-telegram-healthz|mctl-api-healthz|platform-web|mctl-alice-healthz"`. Only instances that have an origin-direct pair can match the join.

- `EdgeDegradation` (warning, `class: edge-degradation`, `for: 3m`):
  ```
  (probe_duration_seconds{job=~PUBLIC_JOBS} > 2)
  and on (job, instance) (probe_success{job=~PUBLIC_JOBS} == 1)
  and on (instance) (mctl:origin_direct_success == 1)
  and on () (mctl:cf_edge_off_region == 1)
  ```
  The annotation quotes `colo` from the trace and points to #3144 and #3280. It only fires for succeeding requests. This is the only place the steering signal is used.
- `PublicAccessOutage` (critical, `class: public-access-outage`, `for: 3m`), regardless of colo:
  ```
  (probe_success{job=~PUBLIC_JOBS} == 0)
  and on (instance) (mctl:origin_direct_success == 1)
  ```
  The off-region value appears in the description as context only. It never appears in the expression.
- `ServiceOutage` (critical, `class: service-outage`, `for: 3m`): `probe_success{job="origin-direct"} == 0`.
- External dependency outage: this rule is not authored until mctl-rules#7 publishes its storage signal. The class label `class: external-dependency-outage` and its per-dependency severity are reserved in the file's header comment.
- Unknown: the existing `BlackboxProbeMetricAbsent` in `blackbox-alerts.yaml` gains `or absent(probe_success{job="cf-edge-colo"}) or absent(probe_success{job="origin-direct"})`. The same file gains `or absent(probe_success{job="mctl-api-healthz"})`, because its join is used here. All of these are additive and make the rule stricter. Because the class rules use `and on(...)` joins, a missing off-region or origin series leaves each class empty. So missing data yields "no classification plus an absent alert", never "healthy".

### 4. Routing (`monitoring.yaml`)

Add two routes:
- `alertname = "EdgeDegradation"` routes to `"null"`. This is the "no page" requirement; the alert stays visible in vmalert and Grafana.
- `alertname =~ "PublicAccessOutage|ServiceOutage"` routes to `telegram`.

Both are placed before the default receiver. No `inhibit_rules` are added. A comment cites the hard rule from #3280.

### 5. Guard for the hard rule

Add a small check, `scripts/check-no-steering-inhibition.sh`, to `validate-manifests.yml`. It fails if:
- the Alertmanager config in `monitoring.yaml` contains `inhibit_rules` whose matchers mention `cf_edge_off_region`, `EdgeDegradation`, `cf-edge-colo` or `class`; or
- any route sends `PublicEndpointDown`, `MctlApiDown`, `ServiceUnavailable`, `PlatformWebEndpointDown`, `MctlAliceDown`, `PublicAccessOutage` or `ServiceOutage` to `"null"`.

It has a `--selftest` mode, following the `check-vm-rules.sh` pattern. The promtool fixtures in Tests also load `blackbox-alerts.yaml` together with the new file, which proves `PublicEndpointDown` fires during steering.

### 6. Dashboard (optional, same PR)

Add one ConfigMap under `infra-components/observability/grafana-dashboards/`, following the existing pattern. It shows `mctl:cf_edge_off_region` together with per-instance public versus origin-direct `probe_success` and `probe_duration_seconds`.

## Alternatives

- **Two trace probes (reachability plus near-regex).** This gives the same information as one probe plus `probe_failed_due_to_regex`, at twice the requests and with more chance of skew between samples. Dropped.
- **A custom exporter that parses `colo=` into a label.** Richer data, since it records the colo name, but it means a new image and code to maintain. The issue explicitly asks for no custom exporter. The colo name can be added later through a Grafana panel or a log.
- **Inhibit public alerts while off-region = 1.** This is the simplest way to stop noise, and the owner's hard rule forbids it, because a real outage during steering would be muted. Dropped.
- **Origin-direct through the Traefik Service.** It fails because `TLSOption default` requires the Cloudflare client certificate (issue item 2). Dropped.
- **Reuse the #3144 multi-vantage alert design.** It separates observer-side failures but cannot tell edge steering from origin health. The owner replaced it with these classes.

## Platform impact

- **Migrations:** the ConfigMap rename `-2` to `-3` rolls the blackbox-exporter pod once, and probes are absent for under a minute. `BlackboxProbeMetricAbsent`'s 15m window absorbs that. ArgoCD prunes the old ConfigMap.
- **Backward compatibility:** no existing alert's expression, window, labels, severity or route changes. `BlackboxProbeMetricAbsent` only gains terms. Existing tests in `blackbox-alerts_test.yaml` must still pass unchanged, except for new absent cases.
- **Resources:** 6 new probes at 60s, about 8.6k requests/day. One goes to the Cloudflare edge, and none of them reach origins through the edge. There are about 100 new series. Exporter CPU and memory headroom (request 10m, limit 100m) is ample.
- **Risks and mitigations:**
  - WAF or Access blocks `/cdn-cgi/trace`: off-region would be absent and the Unknown alert would fire. Task 1 checks this before merge.
  - A wrong colo list misclassifies near colos as off-region. That only affects the warning class, and pages are unaffected.
  - A wrong Service name gives `ServiceOutage` a false positive at merge time. Names are verified with read-only kubectl, and routes stay in shadow (`null`) for the first 24h. A follow-up commit flips `PublicAccessOutage|ServiceOutage` to `telegram` after one clean day.
  - Duplicate critical notifications alongside per-service alerts are accepted under the hard rule and recorded as an open question.
  - The origin-direct probe runs in the same cluster, so a cluster-wide failure is not seen by it. The external vantage remains #2220 / #1638.
