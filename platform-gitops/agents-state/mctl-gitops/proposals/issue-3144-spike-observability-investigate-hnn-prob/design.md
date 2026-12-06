# Design: issue-3144-spike-observability-investigate-hnn-prob

## Current state

### Outside-in probing today: one observer

- `platform-gitops/infra-components/observability/blackbox/blackbox-exporter.yaml`
  - This is a single `Deployment/blackbox-exporter` in `monitoring`, with `replicas: 1`. It has no `nodeSelector`, affinity or topology spread, so the scheduler decides where it runs.
  - Image `prom/blackbox-exporter:v0.25.0`. Requests are `cpu 10m`/`memory 64Mi` and limits are `cpu 100m`/`memory 128Mi`. A CPU limit of 100m can throttle TLS handshakes under bursty load. This is a hypothesis to check (H3 below), not a finding.
  - The modules are in ConfigMap `blackbox-exporter-modules-1`. `http_2xx` and `http_redirect` both use `timeout: 10s`, `preferred_ip_protocol: ip4` and no IP fallback. The header comment already says: "it cannot tell 'the platform is unreachable' from 'this cluster lost egress'. Treat PublicEndpointDown as 'the path is broken somewhere', not as proof of where." This issue is about exactly that gap.
  - The ConfigMap name carries a version suffix, so any module edit must bump it in two places.
- `platform-gitops/infra-components/observability/blackbox/vmprobes.yaml` has one VMProbe per job, and every one uses `vmProberSpec.url: blackbox-exporter.monitoring.svc.cluster.local:9115`, which is a single ClusterIP Service. The jobs are:
  - `mctl-telegram-healthz` (tg.mctl.ai)
  - `platform-public` (mctl.ai, secrets.mctl.ai)
  - `redirect-zones` (mctl.me, mctl.ru, every 120s)
  - `forgejo-healthz` (git.mctl.ai)
  - `zitadel-public` (two auth.mctl.ai paths)
  - `mctl-api-healthz` (api.mctl.ai)
  - `platform-web` (app, docs, ops, grafana, agent)
  - `mctl-alice-healthz` (alice.mctl.ai)
  - `redloop-staging-healthz` (an in-cluster Service, every 30s)

  That is about 15 public URLs. The rest run every 60s.
- vmagent runs with `selectAllByDefault: true` and `scrapeInterval: 1m` (`platform-gitops/bootstrap/templates/observability/monitoring.yaml`, around lines 333-343). nodeExporter and kubeStateMetrics are enabled (around lines 1330-1336). kubelet/cAdvisor is scraped (around line 1318).
- Alerts that read the probe series include:
  - `vm-rules/blackbox-alerts.yaml`: `PublicEndpointDown` (critical, `for: 3m`), `RedirectZoneNotRedirecting`, `BlackboxProbeMetricAbsent` and a certificate expiry alert
  - `mctl-api-alerts.yaml` (`MctlApiDown`)
  - `platform-web-alerts.yaml`
  - `forgejo-alerts.yaml`
  - `zitadel-alerts.yaml`
  - `mctl-alice-alerts.yaml`
  - `redloop-alerts.yaml`
  - `mctl-telegram-alerts.yaml:289` (`ServiceUnavailable` on `probe_success{job="mctl-telegram-healthz"} == 0`)

  Every one matches on `job=` alone, with no vantage dimension. A second exporter that reused these job names would double the series, and each of these alerts would then fire for each vantage separately.
- Unit tests live in `vm-rules/tests/*_test.yaml`, for example `blackbox-alerts_test.yaml`. They run through `scripts/check-vm-rules.sh`, which runs `promtool check rules` and `promtool test rules` on the `.spec` extracted from each VMRule.
- Alert routing is in the Alertmanager config in `monitoring.yaml` (around line 610). `Watchdog` is routed to the `null` receiver, so no off-cluster dead-man exists today. `platform-gitops/governance/control-plane-failure-paths.yaml` and `docs/runbooks/control-plane-failure-paths.md` list `alerting-path-loss` as `unmonitored` and owned by #2220.
- Grafana dashboards are ConfigMaps under `infra-components/observability/grafana-dashboards/`. None of them is about probes or vantages.

### Cluster topology relevant to the incident

- The workers are `mctl-preprod-worker-cx43-fsn1-{ftx,hnn,xgf}` (`bootstrap/templates/core-infra/local-path-provisioner.yaml:140-155`). All three are in one Hetzner location, fsn1, so the in-cluster vantages share the provider, location and uplink failure domain.
- Earlier notes record pressure on HNN:
  - `bootstrap/templates/core-infra/descheduler.yaml:12`: memory requests were 80% on hnn and 29% on xgf.
  - `docs/runbooks/tracing-bake-off.md:85`: hnn limits were overcommitted at 112% CPU.
  - `vm-rules/mctl-alerts.yaml:72`: an hnn memory peak was measured on 2026-09-12.
  - `argo-workflows/cluster-templates/cwft-mctl-agents-implement.yaml:951`: agent runs on hnn exceeded 3Gi working set.
  - `local-path-provisioner.yaml:154`: the argo workdir path is placed on hnn.

  This is context only, not evidence about 2026-12-01.

### mctl-rules

- `platform-gitops/services/labs/mctl-rules/values.yaml`: image `0.1.4`, `replicas` defaults to 1, requests `cpu 200m`/`512Mi`, limits `cpu 1`/`1Gi`. Readiness is `/readyz`, and the comment says "/readyz also checks the R2 bucket". Its env includes `S3_ENDPOINT` (R2), `NODE_OPTIONS=--network-family-autoselection-attempt-timeout=5000`, DB credentials and OIDC against app.mctl.ai.
- `helm-charts/base-service/templates/deployment.yaml:155`: readiness `timeoutSeconds` defaults to 1 and `periodSeconds` to 10 (values.yaml:229). A readiness handler that synchronously calls R2 over the internet, and possibly the DB, therefore has 1 s per probe.

### Deployed state checked:

- `mctl_get_service_pods team=labs service=mctl-rules` showed one pod, `labs-mctl-rules-base-service-5b9fcc79b5-zq85b`. It is Running and Ready with 0 restarts, created 2026-11-07, image `0.1.4`, and its resources match the gitops values. Node placement is not returned by this tool, so HNN placement comes from the operator report and is not independently confirmed.
- `mctl_list_namespace_events team=labs service=mctl-rules type=Warning since=24h` returned one aggregated event: `Unhealthy`, `Readiness probe failed: Get "http://10.42.4.203:3000/readyz": context deadline exceeded (Client.Timeout exceeded while awaiting headers)`, count 42, first 2026-12-01T14:54:46Z, last 21:02:31Z. The failures were still happening after the probe incident. `coverage_complete: false`: the event retention is 1 h and `observed_since` was 20:38Z.
- `mctl_get_service_logs team=labs service=mctl-rules since=12h` returned 0 lines. Loki answered with nothing for the app. This is consistent with the issue's statement that there were no logs. It means the handler is not logging; it does not mean there were no requests.
- `mctl_list_incidents status=resolved` returned:
  - `d479d8ee` `ServiceUnavailable` for job `mctl-telegram-healthz`, fired 18:07Z and resolved 18:12Z
  - `9c1f6bf4` `MctlTelegramOAuthAvailabilitySlowBurn`, fired 17:59Z, 6h 5xx ratio 1.141%
  - `59b8a891` `MctlPAWebhookInfoUnreadable` (preview), 14:22Z, with log `read tcp 10.42.4.204:42826->149.154.166.110:443: read: connection reset by peer`
  - `22c2e475` KubeJobFailed for forgejo-reconcile at 18:47Z, unrelated

  The telegram-preview pod IP 10.42.4.204 and the mctl-rules pod IP 10.42.4.203 are in the same /24. Under the k3s per-node pod CIDR this suggests the same node. That is a hypothesis (H5) to confirm against `kube_pod_info`.
- `mctl_get_service_pods team=monitoring service=blackbox-exporter` failed: `tenant not found: monitoring`. The exporter's live placement, restarts and resource usage could not be read in this run. This is recorded under Open questions.
- Not observed in this run: VictoriaMetrics series (`probe_*`, cAdvisor, node-exporter), Cloudflare analytics, Traefik access logs, and the R2 IPv6 failure. The MCP surface here exposes no PromQL query tool. All of these are listed as tasks.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-rules/values.yaml` was read and is identical in content to the clone.

## Proposed solution

There are four deliverables. Only the first one and the inert manifests and tests are produced under this issue. Everything that touches the cluster needs a separate approval.

### 1. Spike record: `docs/spikes/3144-hnn-probe-degradation.md`

- Header: the gitops commit SHA it pins, the time it was captured, and the issue boundaries (#2977, #2220/#1638, mctl-telegram#1108/#1115/#1116, #3143).
- UTC timeline, 2026-12-01 14:00-21:30. It includes the events listed in requirements, each with its source.
- Evidence matrix. Columns: `id | statement | class (confirmed/hypothesis/missing) | source (tool call or query + range + commit) | attribution confidence | next evidence`. The initial rows come from "Deployed state checked" above. These hypotheses are listed explicitly and none is asserted:
  - H1: a node-level network defect on HNN (conntrack saturation or drops, NIC errors or retransmits, MTU or route).
  - H2: CPU or memory pressure on HNN, either kubelet/CRI stalls or CFS throttling of the exporter.
  - H3: the exporter's 100m CPU limit throttling concurrent TLS handshakes. Probes are staggered within 60s, so this is plausible but unproven.
  - H4: a Cloudflare edge or origin problem common to all paths. It is weakened by the fact that Telegram MCP succeeded on xgf, but not excluded, because the MCP path differs from the probe path.
  - H5: the mctl-rules readiness failures share a cause with H1/H2. It is correlation only, because they started 3 h earlier and did not stop at 18:08.
  - H6: the OAuth/JWKS 503s and the R2 IPv6 upload failure are independent events.
- Source-pinned queries, with exact text recorded. Examples:
  - `probe_http_duration_seconds{phase=~"resolve|connect|tls|processing|transfer"}` grouped by `job, instance, phase`, over 17:45-18:30Z.
  - `probe_success`.
  - `kube_pod_info{namespace=~"monitoring|labs", pod=~"blackbox-exporter.*|labs-mctl-rules.*|labs-mctl-telegram.*"}` for pod-to-node mapping.
  - `rate(container_cpu_cfs_throttled_periods_total{namespace="monitoring",container="blackbox-exporter"}[5m]) / rate(container_cpu_cfs_periods_total[...])`.
  - `node_nf_conntrack_entries / node_nf_conntrack_entries_limit` per node. Also `rate(node_netstat_Tcp_RetransSegs[5m])`, `rate(node_network_receive_errs_total[5m])`, `rate(node_network_transmit_drop_total[5m])`, `node_pressure_cpu_waiting_seconds_total` (if PSI is exported) and `node_load1`.
  - `kubelet_runtime_operations_duration_seconds` and the kubelet PLEG relist latency per node.
  - The `kube_pod_status_ready` transitions for mctl-rules.

  For each comparison, HNN sits beside xgf and ftx over the same windows. Any metric that is not scraped (for example, conntrack drop counters need node-exporter `--collector.conntrack` and the kernel's `nf_conntrack` stat) is recorded as `missing`, never `normal`.
- Edge and replica inventory: ingress (Traefik replicas and placement), Cloudflare tunnel/origin mode as configured in `infrastructure/cloudflare`, shared-pg, Vault, and each probed service's replicas and strategy. Telegram stays single-replica with Recreate by design and is excluded from any scaling recommendation.

### 2. Multi-vantage probing (manifests authored, deployed only after approval)

The new file is `platform-gitops/infra-components/observability/blackbox/vantage-exporters.yaml`.

**Exporters.**
- Two Deployments, `blackbox-vantage-a` and `blackbox-vantage-b`. Each has one replica, the same image and security context as the existing exporter, and the same versioned module ConfigMap (reused, not copied).
- Each pod has label `app.kubernetes.io/component: blackbox-vantage`. A required `podAntiAffinity` on `kubernetes.io/hostname` over that label means the two can never share a node.
- A preferred anti-affinity against `app: blackbox-exporter` spreads the vantages away from the legacy observer when possible. If no distinct node is available, a vantage stays Pending. That is visible through the observer-loss alert and is never silently co-located.
- CPU: request 10m, limit 200m. The higher limit removes H3 as a confounder for the new vantages. The legacy exporter is left unchanged so that it stays comparable.
- Each Deployment gets its own ClusterIP Service selecting exactly one pod (`blackbox-vantage-a`, `blackbox-vantage-b`). Each VMProbe points `vmProberSpec.url` at one of those Services. No Service ever load-balances across vantages, so every sample is attributable to one observer.

**Probes.**
- A pair of VMProbes, `vantage-a-public` and `vantage-b-public`, with `jobName: blackbox-vantage`.
- `targets.staticConfig.labels: {vantage: "in-cluster-a"}` or `{vantage: "in-cluster-b"}`.
- The targets are the public URLs from `vmprobes.yaml`, excluding the in-cluster redloop target.
- Each sample also carries a `probe_group` label naming the existing job (for example `platform-public`), so a single job can still be grouped per service.
- Interval 60s, matching the existing jobs and staying far from the 5m lookback trap described in `vmprobes.yaml`.
- The node is resolved at query time by joining `kube_pod_info` on the exporter pod. A node label is not baked in, so node replacement needs no manifest change.

**Off-cluster vantage.**
- It reuses the external failure domain that #2220/#1638 adopt.
- Until that exists, the documented interim is a GitHub Actions scheduled workflow, `.github/workflows/external-vantage-probe.yml`. It is authored but disabled (`workflow_dispatch` only) until approved. It curls the same targets with `--write-out` timing (`time_namelookup`, `time_connect`, `time_appconnect`, `time_starttransfer`) and pushes `probe_success` and per-phase durations with `vantage="external-gha"` to the existing pushgateway path (`infra-components/observability/pushgateway`) through an authenticated ingress. The ingress path must be confirmed during implementation.
- Its stated limits: an interval of 5 minutes or more with best-effort scheduling, GitHub runner egress (Azure, multi-region), and push depending on the cluster being up. Loss of its samples is therefore classified UNKNOWN.

**Bounded cost.**
- About 15 targets x 2 vantages x 1/min = about 30 requests per minute, or about 43k requests a day, against our own Cloudflare zones. That is well under 1 request per second per target, in line with the #2977 traffic bound.
- About 20m CPU and 128Mi memory requested in `monitoring`.
- About 15 x 2 x roughly 15 series each, so roughly 450 new series in VictoriaMetrics.
- The external interim is free within GitHub Actions minutes (about 288 runs a day at 30 s or less each). It must be checked against the org's minute budget before it is enabled.

### 3. Vantage alert classes: `vm-rules/blackbox-vantage-alerts.yaml`

There is one new VMRule group, `mctl.availability.vantage`. It matches only `job="blackbox-vantage"`, so existing alerts are untouched.

- `ProbeSingleVantageDegraded` (warning, `for: 5m`): one vantage fails, or its `probe_duration_seconds` exceeds 3 s, while another vantage succeeds for the same instance.
  `(probe_success{job="blackbox-vantage"} == 0 or probe_duration_seconds{job="blackbox-vantage"} > 3) and on(instance) (max by (instance) (probe_success{job="blackbox-vantage"}) == 1)`.
  Annotations name the vantage and point to the node join.
- `ProbeMultiVantageFailure` (critical, `for: 3m`, the same window as `PublicEndpointDown`): at least two vantages report, and none succeeds.
  `(count by (instance, probe_group) (probe_success{job="blackbox-vantage"}) >= 2) and on(instance, probe_group) (max by (instance, probe_group) (probe_success{job="blackbox-vantage"}) == 0)`.
- `ProbeVantageObserverLost` (warning, `for: 10m`, summary "availability UNKNOWN"): either `absent_over_time(probe_success{job="blackbox-vantage",vantage="in-cluster-a"}[5m])` (one alert per vantage), or `count by (instance) (probe_success{job="blackbox-vantage"}) < 2`, or the vantage pod is not Ready according to `kube_pod_status_ready`.
- `ProbeVantagesCoLocated` (warning): the two vantage pods resolve to the same node through `kube_pod_info`. This is a defence-in-depth check of the anti-affinity.

**Rollout semantics.**
- Stage S1: all four alerts go out with an Alertmanager route to `null` (shadow) plus a Grafana dashboard. The dashboard is `grafana-dashboards/probe-vantage-dashboard-configmap.yaml`, showing per-vantage success and phase timing per instance, with the node joined.
- Stage S2: after at least 14 days of shadow data, and a review showing at least one real one-vantage event classified correctly with no missed multi-vantage failure, a separate PR routes `ProbeMultiVantageFailure` to Telegram and `ProbeSingleVantageDegraded` to the mctl-agent receiver.
- Existing per-job alerts stay as the paging path throughout. Any inhibition of the legacy `PublicEndpointDown` by the vantage classes is explicitly deferred to a later, separately approved change, so no real outage can be suppressed by this work.

### 4. Recommendations, filed as issues and not implemented here

- **mctl-rules** (owner: mctlhq/mctl-rules).
  - Measure `/readyz` latency per dependency (R2 HeadBucket or ListObjects, DB ping, any OIDC discovery fetch). Add a log line or histogram per check, because there are currently no logs at all.
  - Check whether the R2 client goes to an IPv6 endpoint first (`NODE_OPTIONS` already sets the autoselection timeout to 5000 ms, and that is longer than the 1 s probe).
  - Correlate `kube_pod_status_ready` flaps with node metrics on the pod's node.
  - Expected fix direction: readiness answers from a cached result of a background dependency check, and liveness stays local. Raising `timeoutSeconds` is explicitly rejected as the fix.
- **Node defect** (owner: platform operator). Only if H1 or H2 is confirmed with `medium` or higher confidence: file a separate issue with the evidence and a proposed remediation such as conntrack limits, node replacement or workload rebalancing via the descheduler. No action is taken from this issue.

## Alternatives

1. **Scale the existing exporter to 2 replicas behind its Service.** Dropped. A VMProbe against a load-balanced Service gets an arbitrary pod per scrape, so samples cannot be attributed to an observer. That is the exact ambiguity the issue asks to remove, and the issue says so explicitly.
2. **A DaemonSet of exporters, one per worker, scraped through a VMPodScrape.** This gives full node coverage, but it costs 3 or more probers x 15 targets. Multi-target probing through VMPodScrape also needs relabelling, which the repo has no precedent for, and it ties the probe count to node count, including future agent nodes. It is kept as a fallback if two vantages turn out insufficient.
3. **External SaaS uptime monitor (or Cloudflare Health Checks).** Dropped for now. Cloudflare Health Checks need Pro and above, and every zone is on Free (see `blackbox-exporter.yaml` header). A SaaS monitor is a new paid or third-party service, which is not authorized. It is listed in the spike's cost comparison for the owner.
4. **Raise the probe timeout or the `for:` windows so that slow observers stop paging.** Dropped. It hides both observer defects and real latency outages.

## Platform impact

- **Migrations and compatibility.** None for the existing exporter, VMProbes or alerts. New objects use new names and a new job, so existing dashboards and alerts are unaffected. ArgoCD picks up the new files through the existing observability source path in `monitoring.yaml`. No ApplicationSet change is needed.
- **Resources.** About 20m CPU and 128Mi memory requested in `monitoring`. About 450 new series. About 43k extra edge requests per day. These are all negligible next to the current load.
- **Risks and mitigations.**
  - Both in-cluster vantages share fsn1, the Hetzner uplink, CoreDNS and the egress path. Mitigation: the external vantage, plus spike documentation that labels "both in-cluster vantages fail" as possibly cluster-egress and not customer-path. The alert annotations say this too.
  - Anti-affinity can leave a vantage Pending on a three-worker cluster during node maintenance. Mitigation: `ProbeVantageObserverLost` reports UNKNOWN, and the legacy exporter still pages.
  - Extra probe traffic could hit Cloudflare bot filters. Mitigation: use the same modules and targets as the legacy exporter, which already pass.
  - The external interim pushes into the cluster and is lost together with it. Mitigation: classify that as UNKNOWN and leave independent delivery to #2220.
  - Shadow alerts might never get promoted. Mitigation: the S2 review is a tracked task with a date.
- **Security.** The new pods have the same securityContext (`runAsNonRoot`, read-only root filesystem, drop ALL, no SA token) and no secrets. The external workflow needs a push credential through Vault/ESO or OIDC, never a repository secret value in YAML.
