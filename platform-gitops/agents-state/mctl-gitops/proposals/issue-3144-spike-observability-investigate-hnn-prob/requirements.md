# Spike: HNN probe-path degradation (2026-12-01) and independent multi-vantage availability monitoring

## Context

On 2026-12-01 between 18:02 and 18:08 UTC, the single in-cluster blackbox-exporter
(`platform-gitops/infra-components/observability/blackbox/blackbox-exporter.yaml`,
`replicas: 1`, no node placement) reported degraded probes for about 12 public targets
at once. The operator report says it was running on worker-hnn. TLS and server-response
phases reached 7-9 s, and DNS and TCP connect were reported normal.
`ServiceUnavailable` for `https://tg.mctl.ai/healthz` fired at 18:07Z and resolved at
18:12Z (incident `d479d8ee`). In the same window mctl-telegram, running on worker-xgf,
logged successful MCP calls every minute. Separately, the mctl-rules pod has been
failing readiness on `/readyz` with the 1 s default timeout since 14:54Z. Today's design
probes from one vantage, so it cannot tell "the observer or its node is degraded" from
"customers cannot reach the platform". Root cause is UNKNOWN.

The issue asks for research and tracking only. Production changes, agent execution,
rollout, replica changes, fault injection and new paid services are not authorized. This
proposal therefore delivers three things. First, an evidence record with confirmed facts,
hypotheses, missing evidence and attribution confidence. Second, a reviewed but inert
design for two in-cluster vantages on distinct workers plus one off-cluster vantage, with
vantage-labelled alert classes. Third, offline rule tests and fixtures, plus recommended
next steps for mctl-rules and for any confirmed node defect. Each of these needs separate
approval before it is implemented live.

## User stories

- AS the platform owner I WANT an evidence matrix and a UTC timeline for the 2026-12-01 HNN probe degradation SO THAT I can see what is confirmed, what is only correlated, and what telemetry is gone.
- AS an on-call operator I WANT probe results labelled by vantage, plus alert classes that separate one-vantage degradation, multi-vantage service failure and observer loss SO THAT a degraded observer node does not look like a customer outage, and a real outage is never suppressed.
- AS a reviewer I WANT offline promtool fixtures for single observer failure, shared edge failure, true application failure, missing samples and recovery SO THAT the alert semantics are proven before anything is deployed.
- AS the mctl-rules owner I WANT a concrete investigation plan for the `/readyz` timeouts SO THAT the fix addresses handler latency and dependency calls rather than raising the probe timeout.

## Acceptance criteria (EARS)

- WHEN the spike document is delivered THE SYSTEM SHALL contain an evidence matrix where every row is classified as `confirmed`, `hypothesis` or `missing`, with a source (tool call, query or gitops path at a pinned commit) and an attribution confidence (`none`, `low`, `medium` or `high`).
- WHEN the spike document is delivered THE SYSTEM SHALL contain a UTC timeline for 2026-12-01 14:00-21:30 covering at least these events: mctl-rules readiness failures from 14:54Z, the OAuth/JWKS 503s around 17:58Z, the probe degradation from 18:02Z to 18:08Z, ServiceUnavailable fired at 18:07Z and resolved at 18:12Z, and the R2 IPv6 upload failure.
- WHEN the spike document lists a query THE SYSTEM SHALL give the exact PromQL or LogQL text, the datasource, the time range and the gitops commit SHA that the manifests were read from.
- IF historical telemetry needed for attribution is no longer retained, for example Kubernetes events (about 1 h retention) or node-level conntrack and NIC counters that are not scraped, THEN THE SYSTEM SHALL record it as `missing` and SHALL NOT read the gap as "no problem".
- WHEN the vantage design is delivered THE SYSTEM SHALL specify two in-cluster blackbox vantages. These vantages SHALL be held on distinct worker nodes by a required pod anti-affinity rule. Each vantage SHALL be scraped through its own VMProbe and its own single-pod address, never through a load-balanced Service across vantages.
- WHEN the vantage design is delivered THE SYSTEM SHALL specify one off-cluster vantage that reuses the external failure domain chosen by #2220/#1638, or an evidence-backed alternative if that domain cannot carry probes. It SHALL state the cost, the failure domains it shares with the cluster, and its probe interval.
- WHILE the existing `blackbox-exporter` and its alerts (`PublicEndpointDown`, `MctlApiDown`, `PlatformWebEndpointDown`, `ServiceUnavailable`, `BlackboxProbeMetricAbsent` and the others) are in place THE SYSTEM SHALL keep their job names, expressions, severities and routing unchanged. New vantage probes SHALL use a separate job name so that existing `probe_success{job=...}` selectors never match the new series.
- WHEN only one vantage fails or is slow for a target while at least one other vantage succeeds THE SYSTEM SHALL classify the event as one-vantage degradation, with lower severity than a service outage.
- WHEN every reporting vantage fails for the same target and at least two vantages report THE SYSTEM SHALL classify the event as multi-vantage service failure, with at least the severity of the existing per-service alert.
- IF a vantage stops producing samples, or fewer than two vantages report for a target, THEN THE SYSTEM SHALL raise an observer or telemetry-loss alert that states the availability is UNKNOWN. It SHALL NOT report the service as healthy.
- WHEN new vantage alerts are first deployed THE SYSTEM SHALL run them in shadow mode for a bake period: routed to the `null` receiver or dashboard-only. Promotion to paging SHALL be a separate approved change.
- WHEN the test plan is delivered THE SYSTEM SHALL include promtool unit tests under `platform-gitops/infra-components/observability/vm-rules/tests/` that pass under `scripts/check-vm-rules.sh` for these cases: single observer failure, shared edge failure, true application failure, missing samples and recovery.
- WHEN the mctl-rules recommendation is delivered THE SYSTEM SHALL name the readiness handler's dependency calls to measure, the evidence to collect, the owning repository (`mctlhq/mctl-rules`), and the fact that it needs separate implementation approval. It SHALL NOT propose raising `probes.readiness.timeoutSeconds` as the fix.
- IF the investigation confirms a node-level defect on worker-hnn THEN THE SYSTEM SHALL recommend a separately approved remediation with an owner. It SHALL NOT drain, cordon or reconfigure the node as part of this proposal.
- WHILE this proposal is being implemented THE SYSTEM SHALL NOT change replica counts or rollout strategy of any service, including mctl-telegram (single replica, Recreate), and SHALL NOT inject faults in production.

## Out of scope

- Any live production change before separate approval. That includes deploying the vantage exporters, changing alert routing, and creating an external monitor.
- Fixing mctl-rules `/readyz`. Only the investigation plan and a follow-up issue are in scope here.
- Node remediation on worker-hnn (drain, kernel or sysctl changes, conntrack tuning, NIC changes).
- Rollout downtime measurement. That is owned by #2977 and is reused here, not duplicated.
- Off-cluster Watchdog and dead-man alert-delivery heartbeat. That is owned by #2220/#1638; only its failure-domain choice is reused.
- mctl-telegram availability, rollout or session fencing (mctlhq/mctl-telegram#1108, #1115, #1116). This proposal adds no Telegram replicas.
- Catalogue drift and portal permissions (#3143).
- Buying any new paid service. If the chosen external vantage has a cost, this proposal states the cost and leaves the decision to the owner.

## Open questions

- Off-cluster vantage hosting. #2220/#1638 have not yet fixed an external failure domain in this repo: `governance/control-plane-failure-paths.yaml` lists `alerting-path-loss` as `unmonitored`. The options are a GitHub Actions scheduled workflow (free, but its cron is at least 5 minutes and best-effort, which is too coarse for a 6-minute event), a Cloudflare Worker cron trigger (free, but it runs inside the same Cloudflare edge that is under test), or a small VM outside Hetzner fsn1 (a paid service, not authorized here). This proposal defaults to "reuse whatever #2220 adopts" and records the GitHub Actions option as the zero-cost interim with its limits stated.
- How external results get into the system. Should the off-cluster vantage push into VictoriaMetrics, which is in-cluster and is lost exactly when the cluster is lost, or alert independently? The default: push for correlation, and classify the loss of external samples as UNKNOWN. Independent delivery stays with #2220.
- Placement of the existing exporter on HNN at 18:02Z is taken from the operator report. Pod-to-node history (`kube_pod_info`) still needs to be confirmed from VictoriaMetrics. This run could not read the monitoring namespace (`mctl_get_service_pods team=monitoring` returned "tenant not found").
- Whether the 12 degraded targets were all the public targets probed in that window, or a subset. The exporter probes about 15 public URLs across 9 jobs.
- Whether the two in-cluster vantages should be pinned to named workers (hnn, xgf) or only kept apart by anti-affinity. The default is anti-affinity only, so the design survives node replacement. The node is recorded per sample by joining `kube_pod_info`.
- Retention of VictoriaMetrics samples for 2026-12-01 (`probe_http_duration_seconds` phases, cAdvisor throttling, node-exporter netstat). The evidence must be exported to the spike document before it ages out. The retention value was not read in this run.
