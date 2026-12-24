# DevLoop historical performance baseline (2026-12-19)

Evidence artifact for mctlhq/mctl-agents#1101. Read-only research; no production mutation, no
new credential, no model benchmark. All figures are aggregates.

**Verdict: AMEND.** The dominant DevLoop latency is waiting for a human decision, not agent
execution, queueing or CI. A token/cost dashboard does not address it.

**Independent review: REVIEW_BLOCKED.** A clean Codex CLI session was started on 2026-12-19 and
failed with `Your workspace is out of credits`. No independent reviewer has checked these numbers;
the author's own re-check is not a substitute.

## Sources, windows and coverage

| Source | Window actually available | Used for | Limits |
|---|---|---|---|
| mctl-api usage ledger (`mctl_get_usage_summary`) | from 2026-09-20 (nothing earlier) | tokens, list-price estimate | summaries only; reviewer rows carry no workflow id or head SHA |
| Temporal namespace `mctl-agents` (retention 720h) | 162 DevLoop workflows / 203 runs, starts 2026-11-14 to 12-19 | stage latency | about 35 days; no 60/90d latency |
| mctl-gitops history of `agents-state/**/.status.yaml` | 90 days | proposal state waits (30/60/90d) | commit time, not decision time |
| GitHub GraphQL, the 81 PRs seen by those loops | same as Temporal | PR phase | commit list capped at 60, checks at 60 per commit |
| GitHub Actions runs of `claude-review.yml` and `codex-review.yml`, 19 repos | 90 days (Codex: since its rollout) | repeat reviews | one query window (mctl-academy, 11-04..12-19) exceeded the 1000-result cap |
| VictoriaMetrics kube-state-metrics (retention 28d) | 28 days | pod scheduling and start | |
| Loki, `RateLimitEvent` log lines | 2026-12-09 16:11 to 12-19 | subscription quota | 10 days; one 6h chunk failed to load |

Not used: Tempo spans, Argo archive (7d TTL), Kubernetes events.

Revisions: mctl-agents `8fbdb5c3dfb343da731fcb1c4174dc26bd0f097e`; mctl-gitops
`12dcd04885bf70a98489e0047de80f068d06681c`; agent images in the histories 1.117.x.

## Usage ledger, 30 / 60 / 90 days

List-price **estimate** (USD), not an invoice and not subscription quota. The 90d column is the
whole life of the ledger.

| Stage | 30d rows | 30d est. | 60d rows | 60d est. | 90d rows | 90d est. |
|---|---:|---:|---:|---:|---:|---:|
| reviewer | 6222 | 644.14 | 13358 | 1547.60 | 14831 | 2484.23 |
| investigator | 203 | 252.79 | 531 | 539.68 | 795 | 660.09 |
| implementer | 129 | 99.88 | 437 | 289.78 | 701 | 414.42 |
| shepherd | 23 | 2.06 | 403 | 35.69 | 1190 | 93.56 |
| no stage | - | - | 128 | 1.03 | 346 | 1.03 |
| **total** | **6577** | **998.88** | **14857** | **2413.77** | **17863** | **3653.32** |

| Tokens (all stages) | 30d | 90d |
|---|---:|---:|
| direct input | 50.3M | 102.8M |
| cache write | 124.9M | 377.4M |
| cache read | 1343.6M | 6265.6M |
| output | 14.0M | 57.4M |

- Rows are (session, model) deltas, not runs.
- 15,951 of 17,863 rows (est. 2636) have no `temporal_workflow_id`. Reviewer rows lack it by
  design, so this is not by itself lost attribution.
- Reviewer, 30d by model: Opus 1084 rows, est. 467 (73% of reviewer); Sonnet 2027 rows, 172;
  Haiku 3111 rows, 5.
- 42 of 17,863 rows have outcome `error` (est. 17).

## Proposal waits (git history)

Cohort = proposals first seen as `proposed` inside the window. Percentiles cover only those that
reached the next state, so they understate the wait (censoring).

| Window | proposals | still `proposed` | proposed→accepted p50 / p90 / p95 (n) | accepted→implemented p50 / p90 (n) | implemented→merged p50 / p90 (n) |
|---|---:|---:|---|---|---|
| 30d | 159 | 64 (40%) | 4.0h / 33.7h / 96.9h (92) | 10.7m / 31.9m (80) | 2.1h / 34.7h (75) |
| 60d | 406 | 127 (31%) | 89m / 20.1h / 33.7h (275) | 11.9m / 34.5m (245) | 69m / 13.8h (233) |
| 90d | 560 | 137 (24%) | 66m / 19.3h / 33.8h (416) | 13.8m / 56.7m (381) | 69m / 14.1h (359) |

Summed over the 90d cohort: 4481h awaiting acceptance, 191h implementing, 3553h awaiting merge.
These are sums of parallel waits, not elapsed time.

The higher 30d "still proposed" share is partly age: recent proposals have had less time.

## Stage latency (Temporal, about 35 days)

| Stage | n | p50 | p90 | p95 |
|---|---:|---|---|---|
| intake → investigator start | 158 | 2s | 3s | 4s |
| investigator execution (Argo) | 158 | 5.5m | 8.0m | 9.0m |
| approval wait (approved loops) | 93 | 94m | 31.8h | 55.4h |
| approve → implement scheduled | 93 | 96s | 2.8m | 3.5m |
| implement queue (Temporal) | 93 | 0s | 12.3m | 19.4m |
| implementer execution | 93 | 7.8m | 22.7m | 29.4m |
| implementer done → PR merged | 75 | 50m | 31.5h | 88.5h |
| merge → loop close (release/deploy watch) | 75 | 31m | 46m | 51m |
| loop start → merged | 75 | 6.3h | 90h | 135h |
| pod created → container started (28d) | 21653 pods | 20s | 24s | 25s |

Censored or unsuccessful loops: of 162, 69 have no approve signal (48 expired after 7 days, 6
still running, the rest failed, abandoned or source-closed); 18 implemented PRs are not merged.

### Critical path of the 75 merged loops (2265h)

Sequential stages of one loop only; parallel loops are summed, so this is waiting time, not
wall clock.

| Segment | hours | share | share without one 433h outlier |
|---|---:|---:|---:|
| approval wait | 864 | 38% | 46% |
| PR open → merge | 926 | 41% | 50% |
| re-investigate / re-implement (2 loops) | 448 | 20% | about 2% |
| investigator + implement queue + implementer | 27 | 1.2% | 1.5% |

### Inside PR open → merge (76 merged PRs, 1318h, GitHub)

| Segment | hours | share |
|---|---:|---:|
| checks running (union of check runs, includes model review) | 32 | 2.4% |
| idle after an all-green round, until the next check round | 1175 | 89% |
| idle after an all-green round, until merge | 54 | 4% |
| idle after a round with a failed check | 28 | 2% |
| idle before any check | 29 | 2% |

- p50 open→merge is 60m; the total is a heavy tail. Eight PRs hold 86% of the idle time.
- One PR (mctl-agents#1097, 417h, outside the 75-loop cohort) is 32% of the 1318h. Without it:
  901h over 75 PRs, p50 52m, p90 29.5h, checks running 3.5%, idle after green rounds 90%.
  This is also why 1318h here and 926h in the loop cohort differ.
- In the eight, work resumed when the owner returned (approval, merge-of-main or fix commits, a
  check re-run). "All green" does not mean approved: some had open review findings, so the split
  between "waiting for the owner" and "waiting for someone to fix findings" is **UNKNOWN**.
- The owner merged 60 of the 76; automation merged 16.
- `merge_pull_request_gated` returned `merge_gate_disabled` on all 966 calls in the histories.

## Repeat work

| `claude-review.yml` | 30d | 60d | 90d |
|---|---:|---:|---:|
| runs (including skipped) | 9089 | 20313 | 29565 |
| substantive runs (>=60s, success/failure/cancelled) | 3031 | 6151 | 9178 |
| distinct (repo, sha, branch) | 3005 | 6050 | 9065 |
| extra runs on the same key | 26 (0.9%) | 101 (1.6%) | 113 (1.2%) |

`issue_comment` runs report the default-branch SHA, so some "extra" runs belong to different PRs
and among the fetched runs the figures above overstate repeats. They are not an upper bound for the
whole period: the capped mctl-academy window is missing runs, so the full repeat rate is
**UNKNOWN**. Codex: 236 substantive runs on 236 heads, no same-head
repeat; 446 of 929 runs concluded `failure` (findings and errors are not separated here).

What does repeat is review of **new** heads: in 30d, 1379 branches had 2974 reviewed heads
(p50 1, p90 3 per branch); 54% of reviewed heads are not the branch's first. The 76 DevLoop PRs
had p50 3 and p90 6 commits.

Implementer: at most 1 concurrent execution observed, busy 17.7h of about 35 days.

## Subscription capacity

From `RateLimitEvent` lines, 2026-12-09 to 12-19 (651 events, 500 pods).

Loki coverage is incomplete (one 6h chunk failed to load), so every count and interval here is an
observed minimum.

- `seven_day` **rejected** from at least 2026-12-17 10:11 to 12-18 02:15 UTC (reset 12-18 03:00):
  at least 34 rejected events. No DevLoop investigate or implement was submitted in that window, and the
  ledger has **no rows at all** for 12-17 10:11 to 12-18 03:00.
- `claude-review.yml` still had successful runs of 60s or more in the window (17 around 12-17
  19:00). So either CI review uses a credential that was not exhausted, or those runs did not do
  model work, and in any case the ledger did not record them. Which one is **UNKNOWN**; the
  rejection is established for the worker's credential only.
- `five_hour` rejected in at least 3 further episodes (at least 7 events) on 12-09, 12-10 and 12-11.
- Most rejected runs seen are incident-responder runs.
- Peak reported utilization 0.99 in both window kinds. Utilization is only reported on warnings.

How much critical-path time quota costs is **UNKNOWN**: there was also no DevLoop submit on 12-15
and 12-16, so low demand and exhaustion cannot be separated. Interactive use of the same
subscription is not visible in any source here.

## Hypotheses

| # | Hypothesis | Verdict | Basis |
|---|---|---|---|
| H1 | Reviewer is the main resource consumer | CONFIRMED for the list-price estimate (64-68%); quota share UNKNOWN | ledger |
| H2 | Re-review of one head SHA is a material share | INSUFFICIENT_EVIDENCE (0.9-1.6% in fetched runs; one window capped) | Actions runs |
| H3 | Queue or worker startup limits throughput | REJECTED | pod start p95 25s; queue 0.2% of path |
| H4 | Context and tool-schema overhead materially raise consumption | INSUFFICIENT_EVIDENCE | no per-component token data |
| H5 | Subscription rate limits are the main limiter | INSUFFICIENT_EVIDENCE (exhaustion confirmed, share not measurable) | Loki |
| H6 | Human approval and CI delay more than inference | CONFIRMED for human waiting; CI itself is small (2.4% of the PR phase) | Temporal, GitHub |
| H7 | A simpler harness would help but is not first | INSUFFICIENT_EVIDENCE on its benefit; agent execution is about 1.5% of the path, so not first for latency | Temporal |

## Ranked bottlenecks

1. **Approval wait** (864h of merged-loop path; 30d p90 34h; 30% of loops expired unapproved).
2. **Green PRs sitting idle** (PR phase 926h in the loop cohort; in the separate 1318h GitHub cohort, 93% of
   the time was idle after green rounds). How much of
   this is waiting for a person and how much is unfixed review findings is **UNKNOWN**.
3. **Subscription quota exhaustion** of the worker credential: rejections spanning at least
   16h once in 10 days, plus at least three short five-hour episodes. Throughput effect not measured.
4. **Reviewer consumption**: a cost and quota lever, not a latency one.

Not bottlenecks in this data: queue, pod startup, model execution time, CI run time.
Same-head re-review is not ranked: it is small in the fetched runs, but the full rate is unknown.

Unapproved proposals may be deliberate (deprioritised spikes). This data cannot tell a chosen
"no" from an unseen card, and the recommendation below should not be read as "approve more".

## Recommended minimal optimizations

Each needs a separate owner GO. None relaxes a gate.

1. **One owner action queue** as the notification-only first slice of mctl-agents#907: a daily
   digest of parked approvals (age, expiry date) and green PRs awaiting merge, with links.
   Acceptance, 30 days after enabling against this baseline: proposed→accepted p90 from 34h to
   16h or less; loops ending `approval wait expired` from 30% to 10% or less; PR open→merge p90
   from 34h to 17h or less; rejected and needs-triage decisions remain explicit; no rise in
   reverts.
2. **Quota visibility** from the events already logged (#917, this issue): warn on `seven_day`
   `allowed_warning`, and record exhaustion intervals. Acceptance: every `rejected` interval in
   30 days was preceded by a warning at least 2h earlier, and its duration and blocked runs are
   reported.
3. **Reviewer cost per head** (mctl-agents#1139): offline comparison of model routing on a frozen
   PR holdout. Acceptance: estimate per reviewed head down 30% or more with no lost P1/P2
   finding on the holdout.

## Data gaps

| Unknown | Missing source | Smallest way to close |
|---|---|---|
| why a green PR waited | review-thread state over time | join review and thread events per head |
| inference vs tool time | ledger `duration_api_ms` is not in the summary API | add it to the summary (mctl-api#749) |
| quota share of the path | quota snapshots older than about 10 days | persist `RateLimitEvent` |
| latency beyond about 35 days | Temporal retention 30d | export closed-loop timings weekly |
| reviewer cost per DevLoop | reviewer rows lack workflow id and head SHA | collector fields (#507) |
| actual charge | invoice reconciliation is null | unchanged, stays UNKNOWN |

## Reproducing (read-only)

```text
mctl_get_usage_summary(since=2026-11-19|10-20|09-20, group_by=devloop_stage|canonical_model|outcome|temporal_workflow_id|price_source)
temporal -n mctl-agents workflow list --query 'WorkflowType="DevLoopWorkflow"' -o json
temporal -n mctl-agents workflow show -w <id> -r <run> -o json
git log --since=2026-09-19 --reverse -p -U20 -- 'platform-gitops/agents-state/*/proposals/*/.status.yaml'
GET repos/mctlhq/{repo}/actions/workflows/{id}/runs?created=<window>
PromQL: max_over_time(kube_pod_created{namespace="argo-workflows",pod=~"mctl-agents.*"}[28d])  (and _status_scheduled_time, _container_state_started)
LogQL:  {namespace="argo-workflows",pod=~"mctl-agents.*"} |= "RateLimitInfo(status="
```

Definitions: stage times come from Temporal activity events and the activity result's Argo
`started_at`/`finished_at`; approval wait is the last investigator completion to the first
`approve` signal; PR idle is the gap in the union of non-skipped check runs between PR creation
and merge. Records are joined by workflow id, PR number and head SHA, never by timestamp
proximity.
