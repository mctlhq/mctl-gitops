# Spike 2977: client-visible HTTP downtime during Recreate rollouts

STATUS: NO LIVE PROBE / DECISION PROVISIONAL

mctlhq/mctl-gitops#2977, written against revision 2 of
`platform-gitops/agents-state/mctl-gitops/proposals/issue-2977-spike-observability-measure-client-visib/`.
Nothing here probed, queried, deployed or changed anything. No number in this
document is a measured client outage.

"Not observed" means no read-only source was used for it. It never means
"absent".

## 1. Method and limits of this pass

- Source: the repository at `92f44ca42aa4bfb78f57e65fc29a81142030a7e6`
  (`origin/main`, fetched 2026-12-06) and its git history.
- No cluster, Loki, VictoriaMetrics, Argo CD, Cloudflare, platform API or
  public URL was read. The review threads of PR #2989 were not read either.
- Where a runtime observation appears below, it is quoted from the issue or the
  proposal, with its date, and was not re-checked.
- Three levels are kept apart: **configured** (in this repository),
  **deployed/ingested** (running and storing data) and **observed** (someone
  read the data). This pass establishes only the first.

## 2. Inventory

### 2.1 Pinned sources

| Blob | File |
|---|---|
| `9da2d787` | `platform-gitops/services/labs/mctl-telegram/values.yaml` |
| `4f4e4cb7` | `platform-gitops/services/labs/mctl-telegram-preview/values.yaml` |
| `c39a32ca` | `platform-gitops/helm-charts/base-service/values.yaml` |
| `7aedf7fd` | `platform-gitops/helm-charts/base-service/templates/deployment.yaml` |
| `2f09113c` | `platform-gitops/infra-components/observability/blackbox/vmprobes.yaml` |
| `3f188974` | `platform-gitops/infra-components/observability/blackbox/blackbox-exporter.yaml` |
| `e8d520b0` | `platform-gitops/infra-components/observability/vm-rules/blackbox-alerts.yaml` |
| `174184f1` | `platform-gitops/infra-components/observability/vm-rules/mctl-telegram-alerts.yaml` |
| `3fe80b89` | `platform-gitops/infra-components/observability/vm-rules/mctl-telegram-canary.yaml` |
| `6dac878a` | `platform-gitops/infra-components/observability/vm-rules/mctl-telegram-slo.yaml` |
| `4f158add` | `platform-gitops/bootstrap/templates/observability/monitoring.yaml` |
| `ef1ddcf6` | `platform-gitops/bootstrap/templates/observability/loki.yaml` |
| `9ef557ea` | `platform-gitops/bootstrap/templates/observability/traefik-podscrape.yaml` |
| `9501ec49` | `platform-gitops/bootstrap/templates/observability/promtail-podscrape.yaml` |
| `e0543105` | `platform-gitops/bootstrap/templates/core-infra/argo-workflows.yaml` |
| `82d4ae4b` | `platform-gitops/infra-components/observability/pushgateway/pushgateway.yaml` |
| `3d246495` | `infrastructure/k3s-preview/extra-manifests/traefik-helmchartconfig.yaml.tpl` |
| `0185307c` | `infrastructure/cloudflare/zones/mctl-ai/firewall.tf` |

### 2.2 Service under study (configured)

| | production `tg.mctl.ai` | preview `tg-preview.mctl.ai` |
|---|---|---|
| Strategy | `Recreate` | `Recreate` |
| Image | `0.162.7` (`sha256:1ea7ada3…`) | `main-829bafb` (`sha256:ab388c00…`) |
| Readiness | `/readyz`, delay 2 s, period 2 s, threshold 3 | no override, so chart default: `/readyz`, delay 5 s, period 10 s |
| preStop sleep | not rendered under `Recreate` | not rendered under `Recreate` |
| Memory limit | 2048Mi | 512Mi |
| Image bump commits | 36 from 2026-11-22T02:00Z to 2026-12-05T23:06Z; 20 in 2026-11-29..12-06 | 76 in 2026-11-29..12-06 |

**Preview is not representative of production for this question.** Its
readiness probe is the slower chart default, so a preview pod that is already
listening can stay unready, and unrouted, for several seconds longer than a
production pod would. The preview lifecycle numbers in the issue (10.83-18.81 s,
mean 16.06 s) end at `listening` and do not include that wait.

Bump commits are not a count of restarts: a values change also restarts the
pod, and no pod history was read.

### 2.3 Telemetry sources

| Source | Configured | Cadence / retention | Deployed or observed in this pass | Sensitivity |
|---|---|---|---|---|
| VMProbe `mctl-telegram-healthz` | GET `https://tg.mctl.ai/healthz`, module `http_2xx` (timeout 10 s, follows redirects, IPv4) | 60 s; VM retention 28d | not observed | none |
| VMProbe for `tg-preview` | **none found** | - | - | - |
| blackbox exporter | 1 replica, in-cluster; target goes out through Cloudflare | - | not observed | none |
| Alerts | `ServiceUnavailable` (`probe_success == 0` for 1m); `PublicEndpointDown` covers `platform-public` only, 3m; `absent()` guard on the telegram probe | rule evaluation, not duration measurement | not observed | none |
| Canary CronJob | authenticated end-to-end calls from inside the cluster | every 10 min, to Pushgateway | not observed | performs authenticated MCP reads; unsuitable as a rollout probe |
| SLO records | recorded from the app's own metrics | VM 28d | not observed | none |
| Traefik counters | VMPodScrape, per-backend duration buckets dropped | 30 s; VM 28d | not observed | none |
| Traefik access log | JSON, status 400-599 filter, retry attempts; commits `74265995` and `0679c43e` (2026-10-29) | per request; Loki 336h (14d) | **running flags and ingestion not observed** | keeps `Cf-Connecting-Ip`, `Cf-Ray`, User-Agent and request path; query, Authorization and Cookie dropped |
| Loki application logs | pod stdout through Promtail | per line; 14d | 2026-11-23 samples quoted in the issue only | may carry request identifiers |
| kube-state-metrics | enabled; default vmagent scrape interval 1m | VM 28d | `kube_pod_status_ready` history not observed | none |
| Kubernetes events, EndpointSlice history | no exporter found in the paths searched | proposal reports 1 h event retention (2026-11-23) | not observed | pod names |
| Argo workflow logs | `archiveLogs: true` to R2 `argo-workflows-logs` | comments state 7 days archived history and a 30-day bucket rule; neither checked | not observed | whatever a step prints |
| Pushgateway | present, in memory without persistence | last value only, lost on restart | not observed | none |
| Cloudflare analytics / Logpush | no Logpush resource for the zone in Terraform | unknown | **not observed**; plan entitlements and granularity unknown | client IP, ray id |
| External monitor (UptimeRobot or similar) | no reference found | unknown | not observed | - |

The comment in `traefik-podscrape.yaml` (2026-10-06) saying access logs are off
is stale: `traefik-helmchartconfig.yaml.tpl` configures them on. It is left
unedited here.

The 0.143.0 reconstruction in the issue is `query_truncated_or_unverified`: a
1000-line query returned only records from about 09:30Z on the release day. 14
days of retention cannot explain a same-day gap.

mctlhq/mctl-gitops#3144 proposes independent probe vantages. No
`vantage` manifest or workflow from it is in this tree, so this spike cannot
reuse one yet.

## 3. What each signal proves

| Observation | Proves | Does not prove | Time uncertainty |
|---|---|---|---|
| **Pod lifecycle gap** (SIGTERM log to new `listening` log) | two process transitions | any HTTP failure or its length; requests can fail before and after | log timestamp, milliseconds, node clock |
| **Kubernetes unready** (`kube_pod_status_ready`) | pod condition at a scrape | EndpointSlice membership, Traefik backend update, client result | up to one scrape interval (1m) at each edge |
| EndpointSlice / Traefik backend state | routing membership when read | edge or client result | history not observed |
| **Ingress 4xx/5xx** (access log) | that request, which reached Traefik, got that status | success of anything (2xx not logged); availability when no traffic arrived; edge-side failures | per request |
| Traefik counters | number of responses per code between scrapes | when within the 30 s | 30 s |
| Cloudflare 52x / challenge | the edge failed or challenged that request | origin state for other requests; global effect | not observed |
| **External client availability** (synthetic probe) | the outcome at one vantage at sampled instants | the state between samples, other networks and colos, MCP or OAuth paths | one interval plus response time at each edge |

Public status codes are not origin evidence. 521/522 (`edge_52x`) say the edge
could not use the origin. 502/503/504 without proof of who produced them stay
`http_5xx_unattributed`. 403, 429 and a Cloudflare challenge are denials of a
vantage, not outage.

`firewall.tf` skips Super Bot Fight Mode and Browser Integrity Check for
Hetzner ASN24940 on `tg.mctl.ai` and `tg-preview.mctl.ai`. An in-cluster probe
therefore takes a privileged path, and its success says nothing about what an
ordinary network is allowed to do.

## 4. Design comparison

| | A. Release-scoped probe | B. Access log + counters (+ CF) | C. 60 s probe + lifecycle + KSM | D. Hybrid: A + verified B + lifecycle |
|---|---|---|---|---|
| Can bound a 10-20 s gap | conditionally, see 4.1 | no: no success brackets | no | same bounds as A |
| Data available today | no, needs a new probe | configured, ingestion not observed | configured | partial |
| Added cost | one bounded job per measured rollout | none for configured logs; CF unknown | none | A, plus read access |
| Traffic added | about 2 req/s while running | none | none | as A |
| Privacy | none if bodies and identifiers are not stored | raw lines hold IP and ray; export aggregates only | low | as B |
| Failure domain | wherever the probe runs | in-cluster Traefik and Loki | in-cluster | mixed |
| Bias | one vantage, health path only | only traffic that happened and reached Traefik | usually misses the gap; lifecycle misread as downtime | as A, with attribution help |
| Operational risk | WAF challenge, false failures from a slow response | misreading silence as health | none | as A and B |

### 4.1 Synthetic comparison

`python3 scripts/rollout-outage/compare.py` simulates each sampler against one
invented outage, sweeping 200 sampling phases, and runs the real estimator on
the result. Round trip 0.2 s, clock uncertainty 0.05 s. The three durations copy
the sizes of the issue's lifecycle gaps; they are inputs, not measurements.

| Sampler, how requests fail | Phases with any failed sample | Conditional half-width | Within ±2 s |
|---|---|---|---|
| 1 Hz, fast 503 | 100% | 1.3 s | yes |
| 1 Hz, hang, 1 s timeout | 100% | 1.7 s | yes |
| 1 Hz, hang, 2 s timeout | 100% | **2.2 s** | **no** |
| 1 Hz, hang, 10 s timeout | 100% | 6.2 s | no |
| 5 s, fast 503 | 100% | 5.3 s | no |
| 60 s, fast 503 (today's cadence) | 22% / 28% / 31% for 12.85 / 16.77 / 18.74 s | 60 s (bounds 0 to 120 s) | no |

Whenever the assumption of one contiguous outage was true, the true duration lay
inside the conditional bounds in every run. That checks the arithmetic against
the same model that produced it, nothing more.

When the assumption is false the "lower bound" is wrong: with true outages of
7.2 s and 7.5 s separated by a 0.3 s recovery, a 1 Hz sampler saw one unbroken
run of failures and the conditional lower bound was **13.7 s**, longer than
either outage.

**Correction to the proposal.** It says ±1-2 s is a possible resolution for a
1 Hz, 2 s timeout model. That holds only if failing requests answer quickly. If
the first failed request (or the first success after) takes the full 2 s, the
half-width exceeds 2 s. The lower bound depends on how long the *first* failure
took and the upper bound on how long the *first new success* took. How
`tg-preview.mctl.ai` fails during a rollout (fast 503 or hang) is unknown.

Error-log only (design B), Poisson arrivals, closed form:

| Request rate reaching Traefik | P(no error line in a 16.77 s gap) | P(fewer than two) |
|---|---|---|
| 0.01 /s | 85% | 99% |
| 0.1 /s | 19% | 50% |
| 0.5 /s | under 0.1% | 0.2% |

The real request rate of either host was not observed. Even with many lines, B
has no success timestamps, so it cannot bound the gap by itself.

## 5. Time and identity contract

Per rollout, one record set:

- **Identity**: source tag and SHA, image digest, GitOps commit, Argo
  application and revision, old and new pod UID. Missing items are listed under
  `attribution.missing`; they do not invent or erase HTTP observations.
- **Window**: UTC start and end, maximum allowed gap, precision target.
- **Clock**: offset, uncertainty, tolerance and the evidence for them. Durations
  come from one probe clock, so a constant offset cancels; the offset matters
  for correlating with pod logs, which use node clocks. Without evidence the
  run is `unknown`.
- **Vantage**: kind, ASN, region, and whether it is `external` or `trusted_asn`.
- **Attempt**: role, vantage, sequence number, scheduled and sent and received
  time, timeout, status or transport error, `cf-cache-status`, mitigation
  header, redirect count, three-letter colo, derived outcome. The field list is
  an allowlist; client IP, full ray id, headers and bodies are refused.
- **Lifecycle**: separate, never an input to an HTTP duration.

### 5.1 Estimator

`scripts/rollout-outage/estimate.py ATTEMPTS.jsonl --window META.json` is
stdlib-only and offline.

- `http_observations`, per vantage: `measured`, `no_outage_observed` (no failed
  sample) or `unknown` with reasons; `old_last_success`, `first_error`,
  `last_error`, `new_first_success`; a `failure_event_envelope` marked
  `is_downtime_bound: false`.
- `continuous_blackout`: `unknown` by default. `conditional` only with an
  asserted `single_contiguous_blackout_assumption` carrying a justification and
  evidence references, which the program cannot verify:
  `lower = max(0, E.sent - F.end - 2u)`, `upper = N.end - L.sent + 2u`.
  Any success between first and last failure forces `intermittent_success`.
- Fail-closed reasons: `no_subject_attempts`, `coverage_gap`, `control_missing`,
  `control_coverage_gap`, `control_failed`, `probe_local_error`,
  `clock_untrusted`, `edge_cache_served`, `cache_status_ambiguous`,
  `redirect_followed`, `edge_denial`, `unclassified_outcome`,
  `no_success_before`, `no_success_after`.

Choices made where the proposal was silent: several subject vantages are never
merged into one blackout figure; a successful sample must show `DYNAMIC` or
`BYPASS`; edge denials are left out of the failure envelope; attempts name a
vantage described once in the metadata; every described vantage is evaluated,
so one that recorded no subject attempt reports `no_subject_attempts` instead of
dropping out; only vantages whose own status is known can contradict another
vantage's blackout.

Tests: `python3 tests/test_rollout_outage_estimator.py` (T1-T18 from
`tasks.md` plus guards), with a socket and name-resolution guard for the whole
module and an import check. They are **not wired into CI**: the proposal's task
5 (a step in `validate-manifests.yml`) is left for the owner's decision. Two
literal counterexample fixtures are in `tests/fixtures/rollout-outage/`; the
other cases are built in the test.

## 6. Safety checklist for any future probe

- GET only, `/readyz`, no query string, no Authorization or cookies, redirects
  not followed, body not stored, no Telegram or MCP operation.
- At most 1 request/s per target per vantage; hard wall-clock cap; no retries.
- Check `cf-cache-status`; anything but `DYNAMIC`/`BYPASS` voids the run.
- Stop the run on the first 403, 429 or challenge. Do not work around the WAF,
  and do not add a skip rule for the probe.
- Cloudflare rate limiting on these hosts: not observed. Confirm before a run.
- DNS, colo and geography: one vantage resolves and routes one way. Record the
  colo; do not generalise.
- The control must not share the subject's failure domain. `https://mctl.ai/`,
  named in the proposal, reaches the same Traefik (see the comment in
  `firewall.tf`), so a cluster-wide fault would void the run instead of being
  reported, and a healthy control still cannot exclude a subject-specific rule.
- A probe in the cluster dies with the cluster and uses the privileged ASN.
- Under Argo Workflows only referenced templates run
  (`templateReferencing: Strict`), so a probe would be a reviewed template in
  git, not an ad-hoc submission.
- Pushgateway is not an evidence store: one value, no persistence.

### Estimated load and data

| Case | Requests (subject + control) | Raw data, at an assumed 350 bytes a record |
|---|---|---|
| One 10-minute window | 1 200 | about 0.4 MB |
| Five preview rollouts | 6 000 | about 2 MB |
| Every production bump at the rate above (about 2.6 a day) | about 3 100 a day | about 1.1 MB a day |

The last row is for scale only. Production probing is not proposed.

## 7. Per-rollout report and SLI

One report per measured rollout: identity block, estimator JSON, the lifecycle
span beside it (labelled lifecycle), a link to the Argo or Actions run and to an
existing Grafana Explore range. No new dashboard.

- Headline: `status`, and if conditional, "between X and Y s, assuming one
  contiguous outage". Otherwise the reason it is unknown.
- Comparing preview with production, or before and after mctl-telegram#1116:
  same sampler and vantage, at least five rollouts a side, report median and
  range of both bounds **and the count of unknown and intermittent runs**. Never
  write "zero downtime"; the strongest statement is "no failed sample at this
  cadence".
- No alerting is attached to these reports.

## 8. Decision record (draft)

- **Owner:** pending. The issue names none.
- **Provisional decision:** `RELEASE_SCOPED_PROBE`, to be raised to
  `HYBRID_EDGE_AND_PROBE` after a read-only, redacted check shows the Traefik
  access log is really ingested.
- **Why:** configured telemetry cannot bound a 10-20 s gap (4, 4.1). A bounded
  1 Hz probe can, conditionally.
- **Not chosen:** `REUSE_CURRENT_TELEMETRY` misses most short gaps at 60 s;
  `EXTERNAL_MONITOR_REQUIRED` adds a vendor, and no vendor offer was evaluated;
  `DEFER` is the right outcome if the boundary questions are not answered.
- **False positives:** a slow healthy response counted as a timeout; WAF denial;
  probe network fault; a cached response hiding an outage. The estimator turns
  each into `unknown` or `intermittent`, except a slow response, which appears
  as a failed sample and must be read with its response time.
- **Cost:** engineering of one reviewed workflow; load as in section 6. No new
  service or dashboard.
- **Stages:** S0 offline (this change) → S1 owner answers section 9 → S2 one
  preview rollout → S3 five preview rollouts → S4 production only on a separate
  GO.
- **Rollback:** stop the run and delete the template that was added; nothing else
  depends on it. S0 rolls back by reverting its commits.

### Draft follow-up issue (text only, not filed)

> **Measure one `mctl-telegram-preview` rollout with a release-scoped probe.**
> Needs the owner's GO and the answers from #2977. One bounded, reviewed job
> probes `https://tg-preview.mctl.ai/readyz` and one off-platform control at
> 1 Hz, sending on schedule even while an earlier request is outstanding, from
> one ordinary external vantage, for at most 10 minutes, around a normal preview
> rollout. It stores the attempt JSONL as a run artifact and runs
> `scripts/rollout-outage/estimate.py`. No VMProbe, alert, dashboard, WAF or
> service change.
>
> **Preview acceptance:** five rollouts each end in `measured`,
> `no_outage_observed` or a named `unknown`; no gap over the allowed maximum in
> a run counted as measured; every successful sample is `DYNAMIC`/`BYPASS`; no
> 403/429/challenge, or the run is voided and reported; no client writes; each
> report states the achieved half-width. ±2 s is a goal to test, not a promise.

## 9. Boundary questions for the owner

| # | Question | Recommendation |
|---|---|---|
| 1 | **Environment?** | Preview only for the first five rollouts, as a test of the method. Do not compare its numbers with production while readiness differs (2.2). Aligning preview readiness to 2 s/2 s is a separate config change that needs its own GO. |
| 2 | **Who runs the rollout?** | Nobody forces one. The owner, or one named operator, starts the probe and then merges an ordinary mctl-telegram change, letting the existing preview auto-deploy roll it. No manual restart, no artificial release. |
| 3 | **Which URLs?** | Subject `https://tg-preview.mctl.ai/readyz`. One control off this platform, a small static public endpoint the owner approves; not `https://mctl.ai/` (section 6). No MCP or OAuth path. |
| 4 | **From where?** | One ordinary external network that is not ASN24940, such as a GitHub-hosted runner. If it is challenged, report that and stop; decide about another vantage then. Add an in-cluster vantage only as a labelled second view. |
| 5 | **Polling interval, timeout, duration?** | 1 s interval; 2 s timeout, with the achieved half-width reported (if first failures hang, use 1 s, accepting more false failures); maximum gap 2.5 s; started before the merge, hard stop at 10 minutes including at least 60 s of success on each side. No rollout inside the window means `unknown`, not an extension. |
| 6 | **Data retention?** | Raw attempt JSONL 30 days, then delete. Keep the summary report (no IP, ray id or headers) on the follow-up issue. Confirm that the chosen store really enforces 30 days. |
| 7 | **May someone read the Traefik access log?** | Yes, read-only, for the rollout window on the two hosts, exporting only counts by status and host. Never raw lines. This decides whether D is available. |
| 8 | **Who owns the decision and accepts the continuity assumption?** | Name the mctl-telegram owner. Report sampled outcomes by default and allow a conditional figure only per run, with the evidence written into the report (for example, a single pod replacement and no 2xx application log in between). Such evidence supports one contiguous gap; it does not prove it, and flapping readiness after `listening` would not show in it. |
| 9 | **Wire the offline tests into `validate`?** | Yes, as one step in a separate reviewed PR. |

## 10. Verified and unknown

**Verified here:** the configuration in section 2 at the pinned commit; the two
access-log commits and their dates; the bump commit counts; the estimator tests
and synthetic tables, run locally.

**Unknown:**

- Any real client-visible outage length, in either environment.
- How requests fail during a rollout: fast 503, hang, 52x or something else.
- Whether Traefik runs with the configured access log flags and Loki holds the
  lines; request rates on both hosts.
- `probe_success` and `kube_pod_status_ready` history for past rollouts.
- Cloudflare analytics, Logpush, rate limits; any external monitor.
- Whether `/readyz` responses are cacheable at the edge or logged by the app.
- Actual retention of Argo archives and the artifact bucket.
- Verdicts of the reviews of proposal revision 2 on PR #2989.
- Independent review of this document and harness: **not yet done**.

## 11. Acceptance criteria of the issue

| Criterion | State |
|---|---|
| Links to source files, running-config evidence, telemetry with retention; inaccessible sources listed | partial: sources and configured retention done; no running-config evidence collected in this pass |
| Table separating lifecycle, unready, ingress 5xx, external availability | section 3 |
| Offline harness with negative and edge cases | sections 4.1, 5.1 |
| Design, data contract, load estimate, failure modes, safeguards | sections 4-8 |
| Decision record with owner, follow-up issue, preview acceptance | draft; owner pending |
| Independent review before implementation; owner GO for instrumentation or live test | **open** |

Production instrumentation and any live test require the owner's explicit GO.
