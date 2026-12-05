# Spike 3144: HNN probe-path degradation and multi-vantage monitoring

STATUS: RESEARCH ONLY / ROOT CAUSE UNKNOWN / NOTHING IMPLEMENTED

mctlhq/mctl-gitops#3144. Written from the repository alone on 2026-12-06. No
cluster, VictoriaMetrics, Loki, Cloudflare, platform API or public URL was read.
Nothing was probed, injected, changed or deployed, and no manifest or rule is
added by this document.

"Missing" means this pass could not read it. It never means "nothing was wrong".

## 0. Act first: the evidence expires

| Evidence | Configured retention | Estimated loss for the incident window |
|---|---|---|
| Loki logs (exporter, mctl-rules, Traefik, descheduler, Promtail) | 336h (`loki.yaml` at the incident commit) | **from about 2026-12-15 14:00Z** |
| VictoriaMetrics samples (probe phases, node, cAdvisor, kube-state) | 28d | from about 2026-12-29 |
| Kubernetes events | about 1 h, per the proposal | already gone |
| vmbackup copy in R2 | writes to one fixed destination daily | do not count on it as history |

Dates are derived from configuration; real deletion was not observed. A
read-only export of section 5 needs someone with VictoriaMetrics and Loki
access and is the one item here that cannot wait. Redact before committing: no
client IP, full `Cf-Ray`, user agent or user identifier.

## 1. Sources and pins

- Incident-time manifests: `abfa049ac9e627f0e3593a3bc7814d336bd2df51`, the last
  first-parent commit on `main` before 2026-12-01T18:02Z.
- Current manifests: `92f44ca42aa4bfb78f57e65fc29a81142030a7e6`.
- **Operator report**: the issue text. **Proposal run**: tool results quoted in
  `proposals/issue-3144-spike-observability-investigate-hnn-prob/design.md`.
  Neither was re-checked.

| File | Blob at incident | Blob now |
|---|---|---|
| `blackbox/blackbox-exporter.yaml` | `0abf5986` | `3f188974` |
| `blackbox/vmprobes.yaml` | `87f3850e` | `2f09113c` |
| `bootstrap/.../monitoring.yaml` | `aef3464c` | `4f158add` |
| `bootstrap/.../loki.yaml` | `0ab64687` | `ef1ddcf6` |
| `services/labs/mctl-rules/values.yaml` | `d940d533` | `d940d533` |
| `vm-rules/blackbox-alerts.yaml` | `e8d520b0` | `e8d520b0` |

What changed since the incident: on 2026-12-03 (`0d3bdee84`) the module
ConfigMap became `blackbox-exporter-modules-2`, which rolls the exporter pod,
and three `academy-mcp*` probes were added. **Where the exporter runs today says
nothing about where it ran on 12-01.**

At the incident commit the exporter probed 15 public URLs plus one in-cluster
URL (RedLoop). The report says 12 targets degraded. Which 12 is missing.

## 2. UTC timeline, 2026-12-01

| Time | Event | Source |
|---|---|---|
| 14:22 | `MctlPAWebhookInfoUnreadable` (preview), connection reset towards Telegram | proposal run |
| 14:54:46 | first mctl-rules readiness failure | proposal run |
| 17:31:21 / 17:32:34-17:32:55 | academy proposal approved; implementer attempt ran 21 s and refused | `459a74341`, `abfa049ac` status file |
| 17:33:38 | last commit on `main` before the window | git |
| ~17:58 | three OAuth/JWKS 503 | operator report |
| 17:59 | `MctlTelegramOAuthAvailabilitySlowBurn` fired | proposal run |
| 18:00 | scheduled to start: descheduler, token rotation, Forgejo reconcile (`*/30`), two blackbox CronJobs (`*/15`), Telegram canary (`*/10`), Vault unseal (`*/5`), mutex watchdog (`*/2`) | configuration only; **runs not observed** |
| 18:02-18:08 | 12 targets degraded; TLS and server-response phases 7-9 s; DNS and connect reported normal | operator report |
| 18:02-18:09 | 54 Telegram MCP log entries on worker-xgf | operator report |
| 18:07 / 18:12 | `ServiceUnavailable` (`mctl-telegram-healthz`) fired / resolved | proposal run, incident `d479d8ee` |
| 18:20:27 | issue-investigator for mctl-telegram#1609 finished; start time and node unknown | `792b928fc` status file |
| 18:21:07, 18:21:59 | next commits on `main` | git |
| 18:47 | `KubeJobFailed`, forgejo-reconcile | proposal run, `22c2e475` |
| 21:02:31 | last mctl-rules readiness failure in the event (count 42) | proposal run |
| time not reported | R2 IPv6 upload failure | operator report |

No commit reached `main` between 17:33:38Z and 18:21:07Z. A GitOps change
starting the window is therefore unlikely. This does not cover syncs retried
from earlier commits, image pulls or anything changed outside git.

## 3. Evidence matrix

Classes: `confirmed` (read from the repository), `reported` (operator or
proposal run, not re-checked), `hypothesis`, `missing`. Confidence is in the
attribution to the probe degradation.

| id | Statement | Class | Source | Confidence |
|---|---|---|---|---|
| E1 | One exporter, 1 replica, no node placement, limits 100m / 128Mi, module timeout 10 s, IPv4 only | confirmed | incident blob | - |
| E2 | `*.mctl.ai`, the `mctl.ai` apex and the zone-baseline apexes and wildcards are Cloudflare-proxied, so a probe's TLS session ends at the edge | confirmed | `zones/mctl-ai/dns.tf`, `modules/zone-baseline/main.tf` | - |
| E3 | The exporter ran on worker-hnn | reported | operator report | - |
| E4 | TLS and server-response phases 7-9 s | reported | operator report | - |
| E5 | Some Telegram MCP requests succeeded on xgf during the window | reported | operator report | - |
| E6 | At least one `tg.mctl.ai` probe sample failed, most likely two or more (alert with `for: 1m` on a 60 s probe) | reported + confirmed rule | incident, `mctl-telegram-alerts.yaml` | - |
| E7 | Three workers are `cx43` in fsn1 behind one `lb11`; one `cx33` control plane; both node pools set `taints = []` | confirmed | `kube.tf` | - |
| E8 | No CNI override found in `kube.tf` | confirmed absence in that file | `kube.tf` | - |
| E9 | mctl-rules readiness: `/readyz`, period 10 s, timeout 1 s, threshold 3; the values comment says it also checks R2 | confirmed | values + chart | - |
| E10 | Exporter, vmagent, vmsingle, Traefik and CoreDNS placement on 12-01 | missing | - | - |
| E11 | Probe phase series, node counters, throttling, Traefik metrics | missing | - | - |

What E2 allows, and what it does not. For a proxied host, slow **TLS** cannot be
caused by the origin, Traefik or the pod: it lies between the exporter and the
edge, including the exporter's own CPU. Slow **server response** can include the
origin. Normal DNS and TCP connect do not separate the candidates: small
handshake packets can pass while larger ones are lost or delayed, and a throttled
or starved client or a slow edge also fits.

E5 shows that one path worked at times. It does not show that customers were
unaffected.

## 4. Hypotheses and what would falsify each

None is a cause. All are `none` or `low` confidence.

| id | Hypothesis | Confidence | Supported if | Weakened if | Query |
|---|---|---|---|---|---|
| H1 | HNN network fault (loss, MTU, NIC, conntrack, route) | low: one observer on one node saw many targets | HNN retransmits, drops or conntrack rise in window; xgf and ftx flat | HNN counters flat | Q6 |
| H2 | HNN CPU or memory pressure, kubelet or CRI stalls | low | PSI, load or kubelet latency rise on HNN only | flat | Q7, Q9 |
| H3 | Exporter throttled at 100m | low | throttled-period ratio jumps in window | ratio flat | Q5 |
| H4 | Edge or origin problem common to all paths | low; TLS slowness cannot be origin | Traefik latency or 5xx rise; non-HNN pods see the same slowness | Traefik latency normal while probe processing is 7-9 s (delay is before Traefik) | Q10, Q11 |
| H5 | mctl-rules failures share a cause with H1/H2 | none: they start 3 h earlier and continue after | failure rate rises in window; same node | rate unchanged in window | Q12 |
| H6 | OAuth/JWKS 503 and the R2 failure are independent | none either way | different components and error classes | shared node and timestamps | Q13 |
| H7 | **CPU steal** on HNN (new). Hetzner CX types are shared vCPU (general knowledge, not from this repository). The CPU panels in the k8s global dashboard exclude `steal` | none | steal rises on HNN in window | flat | Q8 |
| H8 | **A half-hourly job** (new), such as a descheduler eviction or a batch landing on HNN at 18:00 | none: time proximity only | pods created or moved at 18:00, and the same signature at other `:00`/`:30` | no change; other half hours clean | Q14 |
| H9 | **HNN's own egress to the edge** (new): its uplink, route or edge colo, distinct from a node fault | none | other targets outside the edge are normal while all proxied ones are slow | in-cluster probe also slow | Q2, Q3 |

Two natural controls already exist in the data and should be read first:

1. **RedLoop probe** (Q2): same exporter, plain HTTP to an in-cluster Service, no
   edge, no TLS, every 30 s. Slow too: the exporter or its node. Normal: points
   towards egress or the edge. The target pod's node must be checked.
2. **Redirect zones** (Q3): `mctl.me` and `mctl.ru` should be answered at the
   edge. If their response phase was slow, the origin is not needed to explain
   it. They are sampled every 120 s, so only about three samples fall in the
   window.

## 5. Source-pinned queries (not run)

Datasources: VictoriaMetrics (PromQL) and Loki (LogQL) behind Grafana.
Core range 2026-12-01 17:30-18:45Z; context 14:00-21:30Z; baseline the same
clock window on 11-29, 11-30 and 12-02. Manifests: `abfa049a`. Metric
availability against the running exporters was not verified; record an empty
result as `missing`.

For node metrics, join `node_uname_info` on `instance` to get `nodename`, and
show hnn, xgf and ftx side by side.

| Q | Query |
|---|---|
| 1 | `probe_http_duration_seconds{phase=~"resolve\|connect\|tls\|processing\|transfer"}`; `probe_success`; `probe_duration_seconds`; `probe_http_status_code` |
| 2 | `probe_duration_seconds{job="redloop-staging-healthz"}` |
| 3 | `probe_http_duration_seconds{job="redirect-zones"}` |
| 4 | `kube_pod_info{namespace=~"monitoring\|labs\|traefik\|kube-system\|redloop"}` |
| 5 | `rate(container_cpu_cfs_throttled_periods_total{namespace="monitoring",container="blackbox-exporter"}[5m]) / rate(container_cpu_cfs_periods_total{namespace="monitoring",container="blackbox-exporter"}[5m])`; `rate(container_cpu_usage_seconds_total{namespace="monitoring",container="blackbox-exporter"}[5m])` |
| 6 | `rate(node_netstat_Tcp_RetransSegs[5m]) / rate(node_netstat_Tcp_OutSegs[5m])`; `rate(node_network_receive_errs_total[5m])`; `rate(node_network_receive_drop_total[5m])`; `rate(node_network_transmit_drop_total[5m])`; `node_nf_conntrack_entries / node_nf_conntrack_entries_limit` |
| 7 | `rate(node_pressure_cpu_waiting_seconds_total[5m])`; `rate(node_pressure_memory_waiting_seconds_total[5m])`; `rate(node_pressure_io_waiting_seconds_total[5m])`; `node_load1`; `node_memory_MemAvailable_bytes` |
| 8 | `sum by (instance) (rate(node_cpu_seconds_total{mode="steal"}[5m])) / sum by (instance) (rate(node_cpu_seconds_total[5m]))` |
| 9 | `histogram_quantile(0.99, sum by (instance, le) (rate(kubelet_pleg_relist_duration_seconds_bucket[5m])))`; same for `kubelet_runtime_operations_duration_seconds_bucket` |
| 10 | `histogram_quantile(0.95, sum by (le) (rate(traefik_entrypoint_request_duration_seconds_bucket[5m])))`; `sum by (code) (rate(traefik_service_requests_total[5m]))` |
| 11 | LogQL `sum by (DownstreamStatus, RequestHost) (count_over_time({namespace="traefik"} \| json [1m]))`: counts only; the log holds 400-599 only |
| 12 | `kube_pod_status_ready{namespace="labs",pod=~"labs-mctl-rules.*",condition="true"}`; `{namespace="labs", pod=~"labs-mctl-rules.*"}` |
| 13 | LogQL `{namespace=~"labs\|admins"} \|~ "(?i)jwks\|ENETUNREACH\|ETIMEDOUT\|AggregateError"`, 17:30-18:30Z, redacted |
| 14 | LogQL `{namespace="kube-system", pod=~".*descheduler.*"}`; `kube_pod_created > 1796147700 and kube_pod_created < 1796148600` (17:55-18:10Z) |
| 15 | LogQL `{namespace="monitoring", pod=~".*blackbox-exporter.*\|.*promtail.*"}` |

## 6. Review of the proposed vantage design

The shape (two in-cluster vantages on distinct workers, one per-vantage
Service, a separate job, an external vantage, shadow first) is sound. As written
in the proposal, these points would fail. None was tested on a running system.

| # | Problem | Consequence | Change |
|---|---|---|---|
| 1 | Tasks 3-5 add files under `blackbox/` and `vm-rules/`, which the `monitoring` Application syncs with automated prune and self-heal | merging **is** deploying; "inert until approved" does not hold | keep them in a draft PR, or in a path no Application reads |
| 2 | Reuses ConfigMap `blackbox-exporter-modules-1` | it is now `-2`; a new pod would not start | reference `-2` |
| 3 | `PublicEndpointCertificateExpiringSoon` has no `job` matcher | vantage series duplicate that alert, contrary to the "existing selectors never match" requirement | accept and state it, or change that rule in a reviewed step; add it to the regression fixtures |
| 4 | External results go through Pushgateway, expected to go stale | Pushgateway keeps the last value until deleted. A stale external success makes `max(probe_success) == 1` and **suppresses `ProbeMultiVantageFailure`** | keep external out of the failure expression, or require a fresh `push_time_seconds` |
| 5 | Same section assumes an authenticated Pushgateway ingress | none is in `pushgateway/`; the server runs with `--web.enable-admin-api` | do not expose it; if external push is needed, design a write-only authenticated path separately |
| 6 | One pair of VMProbes for all targets | a VMProbe has one module. Under `http_2xx` the redirect zones follow the 301 and silently measure `mctl.ai`; the academy POST probes need their modules, and `/mcp/me` records 0 while its flag is off | one VMProbe per module per vantage; exclude flag-gated targets or gate the alerts |
| 7 | `ProbeSingleVantageDegraded` only requires some success | two slow-but-successful vantages each fire as "single"; a lone slow vantage fires with nothing to compare against | require another vantage that is successful **and** fast |
| 8 | `for: 5m` single; `absent_over_time(...[5m])` plus `for: 10m` loss | a six-minute event barely reaches the first and never reaches the second (about 15 min) | shorten for shadow data and decide windows from it |
| 9 | Anti-affinity on hostname only | a vantage may land on the control plane: pools set `taints = []` and the failure-path inventory calls that node untainted (live taints not read) | add required node affinity to the worker pool |
| 10 | External interim every 5 minutes or more | about one sample in a six-minute event, possibly none | record it as coarse corroboration, never as clearance |

### 6.1 Recommended design (not implemented)

- Keep the legacy exporter and every existing rule unchanged.
- Vantages `a` and `b`: one replica and one Service each, required anti-affinity
  between them, required affinity to workers, preferred anti-affinity to the
  legacy exporter. Node resolved at query time from `kube_pod_info`.
- Job `blackbox-vantage`, labels `vantage`, `probe_group`; one VMProbe per
  module per vantage.
- External vantage: undecided. It should reuse the failure domain #2220 picks.

| External option | Interval | Shares with the system under test | Cost | Note |
|---|---|---|---|---|
| Whatever #2220/#1638 adopts | their choice | their choice | their decision | preferred; not chosen yet |
| GitHub Actions schedule | 5 min or more, best effort (general knowledge) | little of the origin path | runner minutes; budget not checked | too coarse for this event; needs a safe way to deliver results |
| Cloudflare Worker cron | 1 min possible (general knowledge) | **the edge under test** | not checked | cannot exonerate the edge |
| Small VM outside fsn1, or SaaS | 1 min or finer | little | paid, not authorized | strongest independence |

An ordinary external vantage is not covered by the ASN24940 skip rule in
`firewall.tf`, so a 403, 429 or challenge must read as `unknown`. That rule
covers some of these hosts only, which is itself a difference between in-cluster
probe results. Time and identity fields should follow the contract drafted for
#2977 (UTC, vantage kind and ASN, fail closed to `unknown`); that draft is not
merged yet.

**Traffic**, from the current target list: 18 public URLs, two of them at 120 s,
so about 17 requests a minute per vantage and about 49 000 a day for two, on top
of about 24 500 from the legacy exporter. The in-cluster RedLoop probe (every
30 s) is not in these figures; it adds 2 880 a day per exporter that carries it.
Redirect following adds some. New series count and VictoriaMetrics cost were not
measured.

### 6.2 Candidate alert semantics

Not validated: `promtool` is not installed here, and no rule file is created.
Let `V` be `{job="blackbox-vantage",vantage=~"in-cluster-.*"}`, `healthy` be
`probe_success{V} == 1 and probe_duration_seconds{V} <= 3`, `bad` be
`probe_success{V} == 0 or probe_duration_seconds{V} > 3`, and `K` be
`(instance, probe_group)`. Parenthesise `healthy` and `bad` when substituting
them: `and` binds tighter than `or`.

| Class | Expression | Meaning |
|---|---|---|
| one vantage degraded | `bad and on K (count by K (healthy) >= 1)` | an observer or its path |
| all vantages failing | `(count by K (probe_success{V}) >= 2) and on K (max by K (probe_success{V}) == 0)` | service or shared path; severity at least that of the per-service alert |
| all vantages slow | `(count by K (bad) >= 2) unless on K (healthy)`, excluding the class above | shared degradation, warning |
| comparison impossible | `count by K (probe_success{V}) < 2`, plus one `absent_over_time` per vantage | availability **unknown**, never healthy |

Both in-cluster vantages failing may be the cluster's own egress. A fresh
external success downgrades nothing; it is shown beside the alert. Existing
per-service alerts stay the paging path and nothing inhibits them.

### 6.3 Offline test plan

One sample per minute, vantages `a`, `b`, external `x`. `ok` = success under
3 s, `slow` = success at 8 s, `fail`, `-` = no sample. To become
`vm-rules/tests/` fixtures in the implementation PR.

| id | a | b | x | Expect |
|---|---|---|---|---|
| F1 single observer failure | fail | ok | ok | one-vantage for `a` only |
| F2 incident shape | slow | ok | ok | one-vantage for `a` only |
| F3 shared edge failure, every target | fail | fail | fail | all-failing for every instance |
| F4 true application failure, one target | fail | fail | fail | all-failing for that instance only |
| F5 one vantage missing | ok | - | ok | unknown; no failure alert |
| F6 one missing, one failing | fail | - | - | unknown; no all-failing; legacy alert unaffected |
| F7 both missing | - | - | ok | both absence alerts; never healthy |
| F8 both slow | slow | slow | ok | all-slow; no one-vantage |
| F9 stale external success | fail | fail | last value ok | all-failing still fires |
| F10 recovery | fail then ok | fail then ok | ok | all clear within one evaluation |
| F11 single bad sample | one fail | ok | ok | nothing fires after `for` |
| F12 regression | existing rule tests with vantage series added | | | unchanged results, certificate rule included |

F3 and F4 differ only in how many instances fail; the alert class is the same,
and an operator separates them by that spread.

### 6.4 Staged rollout and rollback

- S0: this document, and the evidence export. No deployment.
- S1 (separate approval): vantages and rules, with a `null` route placed ahead
  of the severity routes so nothing pages or reaches an agent; dashboard from
  existing Grafana. Rollback: revert that PR; prune removes the objects.
- S2 (separate approval, after 14 days or more of shadow data): route the
  classes. Rollback: revert the routing PR.
- External vantage: its own approval; disable it to roll back, and delete any
  pushed group so no stale value remains.
- Live checks only after approval, and never by injecting a fault in production.

## 7. Recommendations and ownership

### mctl-rules (owner: mctlhq/mctl-rules; separate implementation approval)

Not filed; draft text. The handler's code is not in this repository.

> Measure `/readyz` per dependency (R2 check, database, any OIDC fetch), log
> each failure with its class, and answer readiness from a bounded background
> check while liveness stays local. Do not raise the probe timeout.

A lead worth testing. `797f4fcf8` records that cluster pods have no IPv6 route
and raised Node's per-address attempt timeout to 5 s so that a lost IPv4 SYN can
be retransmitted. That budget is longer than the 1 s probe, so **if `/readyz`
opens a new R2 connection and loses one SYN, readiness would fail** (first
retransmit at about 1 s). Connection reuse in the handler is not known. The
same commit shows that a failed IPv4 attempt surfaces beside an immediate IPv6
failure, so an "R2 IPv6 failure" may really be an IPv4 connect failure. Neither
point is observed for mctl-rules. For scale, 42 events between 14:54:46 and
21:02:31 against a 10 s period is about 2% of probes, if every failure was
counted.

### Node defect (owner: platform operator)

The `medium` threshold for filing a worker-hnn issue is **not met**. Revisit
after Q2, Q6, Q7 and Q8. No drain, cordon or tuning is proposed.

### Open decisions for the owner

| Question | Recommendation |
|---|---|
| Who exports section 5, and by when? | the platform operator, before 2026-12-14 |
| Approve the design with the changes in section 6? | amend the proposal first; do not run its implementer as written |
| External vantage now or wait for #2220? | wait; do not use Pushgateway as a shortcut |
| Who owns the incident record and the node follow-up? | the platform operator |

## 8. Topology inventory (configured, current commit)

| Component | Replicas / shape |
|---|---|
| Control plane / workers | 1 x cx33 / 3 x cx43, all fsn1; one lb11 |
| Traefik | 3, HPA to 10 (comment in its chart config) |
| blackbox exporter, Pushgateway | 1 each |
| shared-pg | 2 instances |
| Vault | 3 |
| mctl-api | 2 |
| ZITADEL, Forgejo | 1 |
| mctl-alice, mctl-rules, mctl-docs, mctl-agent | 1 (explicit or chart default) |
| mctl-telegram | 1, `Recreate` by design; not to be scaled |

Live replica counts and placement: missing.

## 9. Acceptance criteria of the issue

| Criterion | State |
|---|---|
| Evidence matrix, UTC timeline, source-pinned queries | sections 2-5; queries not run, no live evidence added |
| Two in-cluster vantages plus external, placement, cost, alert semantics, rollback | section 6; external vantage undecided |
| Offline test plan or fixtures | plan in 6.3; **not executable yet** |
| Next steps for mctl-rules and any node defect, with owners | section 7 |

Unavailable from here: all metrics, logs and events; live placement and
configuration; Cloudflare data; the mctl-rules source; which targets degraded;
any independent review of this document.
