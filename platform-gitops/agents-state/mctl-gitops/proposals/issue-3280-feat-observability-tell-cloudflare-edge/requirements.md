# Tell Cloudflare edge steering apart from service outages

## Context

Issue #3280 (epic mctlhq/.github#462, P0, owner-amended 2026-12-06) follows the root cause found in #3144. The recurring probe degradation episodes (HH:01-HH:08, mostly 14-20 UTC) line up with Cloudflare moving our Free-plan traffic from FRA to distant data centers (GRU, SIN, HKG, MIA, DFW, GIG). Today every blackbox probe in `platform-gitops/infra-components/observability/blackbox/vmprobes.yaml` goes through the public hostname and the Cloudflare edge, and no metric records which data center served it. So Cloudflare steering, an edge failure, an origin failure and a probe-side failure all look the same: "up to 12 services degraded at once".

This proposal adds two signals and a set of alert classes. The first signal is an edge-location probe against `https://mctl.ai/cdn-cgi/trace`, which yields a boolean "served off-region" series. The second is a set of origin-direct probes against the Kubernetes Services, which bypass the edge. On top of these sit the alert classes from the owner's amendment: Edge degradation, Public access outage, Service outage, External dependency outage and Unknown. The amendment also sets a hard rule: the steering signal only classifies slowness. It never suppresses, inhibits or downgrades `PublicEndpointDown` or any other alert on failing public requests.

## User stories

- AS an on-call operator I WANT a slow-but-succeeding public probe during Cloudflare steering to be labelled "edge degradation" at warning, without a page, SO THAT I stop investigating our own services for a Cloudflare routing decision.
- AS an on-call operator I WANT an origin-direct probe failure to page as a service outage SO THAT a broken pod or Service is reported as such, whatever the edge is doing.
- AS an external user I WANT a public outage to keep paging even while Cloudflare is steering SO THAT a real outage is never hidden by the classification.
- AS a platform engineer I WANT missing probe or scrape data reported as "unknown" SO THAT missing data never counts as healthy.

## Acceptance criteria (EARS)

- WHEN blackbox-exporter probes `https://mctl.ai/cdn-cgi/trace`, gets HTTP 200 and the body's `colo=` value is not in the near-region allow list THE SYSTEM SHALL record `mctl:cf_edge_off_region == 1`.
- WHEN that probe gets HTTP 200 and `colo=` is in the near-region allow list THE SYSTEM SHALL record `mctl:cf_edge_off_region == 0`.
- IF the edge-location probe series is missing THEN THE SYSTEM SHALL NOT record `mctl:cf_edge_off_region` at all, never 0, AND `BlackboxProbeMetricAbsent` SHALL fire for job `cf-edge-colo` after its existing 15m window.
- THE SYSTEM SHALL probe the same health paths for the first-wave services (mctl.ai, tg.mctl.ai, api.mctl.ai, alice.mctl.ai, docs.mctl.ai) through their in-cluster Services under job `origin-direct`. Each sample SHALL carry a `public_instance` label equal to the matching public probe's `instance`.
- WHILE `mctl:cf_edge_off_region == 1` AND a public probe of a first-wave service succeeds but `probe_duration_seconds` exceeds the slowness threshold AND its origin-direct probe succeeds, for 3m, THE SYSTEM SHALL fire `EdgeDegradation` with `severity: warning` and `class: edge-degradation`, routed so that it does not page.
- WHEN a public probe of a first-wave service fails AND its origin-direct probe succeeds, for 3m, whatever the colo, THE SYSTEM SHALL fire `PublicAccessOutage` with `severity: critical` and `class: public-access-outage`.
- WHEN an origin-direct probe fails for 3m THE SYSTEM SHALL fire `ServiceOutage` with `severity: critical` and `class: service-outage`, naming the service.
- IF an origin-direct probe series is missing THEN THE SYSTEM SHALL fire `BlackboxProbeMetricAbsent` for job `origin-direct`, AND neither `EdgeDegradation` nor `PublicAccessOutage` SHALL fire for that instance.
- WHILE `mctl:cf_edge_off_region == 1` THE SYSTEM SHALL keep evaluating and routing `PublicEndpointDown`, `MctlApiDown`, `ServiceUnavailable`, `PlatformWebEndpointDown`, `MctlAliceDown` and every other existing public-probe alert unchanged. No Alertmanager `inhibit_rules`, silence, route-to-null or severity rewrite SHALL reference the steering signal or the new classes.
- WHEN an offline promtool fixture simulates a steering episode (off-region 1, public slow but succeeding, origin-direct green) THE SYSTEM SHALL fire only `EdgeDegradation` and no critical alert.
- WHEN an offline promtool fixture simulates an outage of one Service (origin-direct 0) THE SYSTEM SHALL fire `ServiceOutage` for that service. If the public probe is also failing, it SHALL also fire the existing public alert.
- WHEN an offline fixture simulates a public failure during steering (off-region 1, public probe_success 0) THE SYSTEM SHALL fire `PublicEndpointDown` exactly as it does without steering.
- WHEN an offline fixture shows recovery (all probes back to 1, near colo) THE SYSTEM SHALL resolve every class alert.
- WHERE an external dependency publishes a health signal (for example the mctl-rules R2 storage signal from mctl-rules#7) THE SYSTEM SHALL classify its failure as `class: external-dependency-outage` with per-dependency severity. That rule is added only once the signal exists in VictoriaMetrics.

## Out of scope

- Any change to the expression, `for:` window, severity or routing of `PublicEndpointDown` or of any other existing alert. The only change to existing rules is adding `absent()` terms to `BlackboxProbeMetricAbsent` for `cf-edge-colo`, `origin-direct` and `mctl-api-healthz`, which makes it stricter.
- Alertmanager `inhibit_rules` of any kind.
- An off-cluster or external vantage. This reuses #2220 / #1638 as the issue asks, and the multi-vantage exporters are in the #3144 proposal.
- Origin-direct coverage for secrets.mctl.ai (Vault over TLS on 8200), app/ops/grafana/agent, auth.mctl.ai and git.mctl.ai. These are a follow-up wave, and their public alerts keep working unclassified.
- Upgrading the Cloudflare plan or changing Cloudflare routing (Argo Smart Routing, regional services).
- A custom exporter. The design uses stock blackbox-exporter metrics only.
- Inventing the mctl-rules#7 storage metric name. The External dependency rule waits for it.

## Open questions

- Near-region colo allow list: the proposal starts with central and western European IATA codes (FRA, MUC, DUS, HAM, TXL/BER, STR, AMS, BRU, CDG, MRS, ZRH, GVA, VIE, PRG, WAW, CPH, ARN, OSL, HEL, LHR, MAN, DUB, MAD, BCN, MXP, LUX). The owner should confirm whether, for example, LHR, MAD or HEL count as "near".
- Slowness threshold for `EdgeDegradation`: proposed `probe_duration_seconds > 2`. The incident showed TLS at 3-7 s against a normal of well under 1 s. The value should be tuned on 14 days of data.
- "No page" routing: the proposal routes `EdgeDegradation` to the `null` receiver, so it is visible only in vmalert and Grafana. Should it instead be a quiet Telegram message? The default receiver `mctl-agent` would try to remediate something it cannot change, so it is avoided either way.
- Double notification: `PublicAccessOutage` and `ServiceOutage` fire alongside the per-service alerts (`PublicEndpointDown`, `MctlApiDown`, ...) for the same failure. The hard rule forbids inhibiting the existing alerts. Whether the new critical classes should go to Telegram or only to the agent is the owner's choice. The proposal sends them to Telegram, grouped by `alertname`, after a 24h shadow period on the `null` receiver used to verify Service names. The existing alerts page throughout that period.
- WAF and Access on `mctl.ai/cdn-cgi/trace`: not verifiable from this read-only run. Task 1 checks it before anything is merged.
- The Service name of mctl-api in namespace `mctl-api` comes from the external chart in the mctl-api repo and could not be read from this clone. Whether the `admins` namespace admits `monitoring` ingress to mctl-web and mctl-docs (mctl-agent needed its own `allow-monitoring-to-mctl-agent` policy) is also unverified.
- The mctl-rules#7 storage signal's metric name and labels are not yet in this repo.
