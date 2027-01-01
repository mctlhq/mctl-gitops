# Design: issue-508-spike-architecture-ai-native-system-desi

## Current state

### Pinned sources (observed 2026-12-19, ~14:05 UTC)

| Repository | Default-branch SHA | Committed |
|---|---|---|
| mctl-api | `89e66214fcb3c11686079243498b6f1bf75b8596` | 2026-12-15T22:26Z |
| mctl-agents | `8fbdb5c3dfb343da731fcb1c4174dc26bd0f097e` | 2026-12-15T19:42Z |
| mctl-gitops (remote main) | `399840ba73a6ea4dea39177ef3fc62cc39f29cdd` | 2026-12-19T14:02Z |
| mctl-gitops (local checkout actually read) | `3dc44d80bfbb94fefffb9b1f6648316c143dd584` | 2026-12-19T13:04Z |
| mctl-telegram | `23f6a2d3f535aeb680c4134e8f2352855ea9a686` | 2026-12-19T12:52Z |
| mctl-academy | `59282d96b9dbb6c8db179301d8252645109b8cbf` | 2026-12-19T13:41Z |
| .github (this clone) | `afb9d4b47a914c19abf0b9c1551882c4a3cc2cc5` | 2026-12-15T22:20Z |

The gitops checkout lags remote main by one hour; gitops cells cite the
local SHA. Other repositories were read through the GitHub contents/trees API
at the pinned SHA (file trees: mctl-api 1668 files, mctl-agents 1205,
mctl-telegram 1726, mctl-academy 1364).

### How .github is relevant today

`.github` holds org governance, not services: `AGENTS.md` (commit trailer,
reviewer and spike rules), reusable review workflows
(`.github/workflows/claude-review.yml`, `codex-review.yml`,
`codex-pr-review.yml`), the Roadmap Control Plane (`roadmap/epics/*.yaml`,
`roadmap/scripts/{validate,ready,plan,publish,reconcile}.py`,
`roadmap/tests/test_*.py`, `roadmap-validate.yml`, `roadmap-publish.yml`) and
spike reports under `docs/spikes/` indexed in `AGENTS.md`. No existing
document in `docs/` or `roadmap/` contains a maturity matrix or fitness
functions (grep for "maturity" / "fitness function" found only
`docs/spikes/mctl-support-runtime*`, unrelated). A title search of
mctlhq/.github issues found no duplicate of #508.

### Deployed state checked

- `mctl_list_services(team=admins)`: argocd ok, complete=true. mctl-agents
  workers deployed as three apps (`mctl-agents-worker`, `-exec`,
  `-implement`, image 1.117.5, Synced). mctl-api is not a catalogue service
  of `admins`.
- `mctl_get_service_status(labs, mctl-telegram)`: Healthy/Synced, tag
  0.169.0, host tg.mctl.ai, hasDatabase true.
- `mctl_get_service_status(labs, mctl-academy)`: Healthy/Synced, tag 0.1.176,
  host academy.mctl.ai, hasDatabase true.
- `mctl_get_usage_summary` (30 and 90 day windows): **403
  agent_scope_denied**. Not observed; recorded as UNAVAILABLE.
- `mctl_list_agent_executions`: **denied (outside investigate scope)**. Not
  observed.
- gitops `services/labs/mctl-telegram/values.yaml`: digest-pinned image
  (l.15-16), requests/limits (l.33-59), `/readyz` probe (l.63-65),
  replica-id downward API (l.449-452).
- gitops `services/labs/mctl-academy/values.yaml`: digest-pinned image
  (l.8-9), resources (l.26-32).
- gitops `services/admins/mctl-agents-worker*/values.yaml`: `replicaCount: 1`
  each; `IMPLEMENTATION_MAX_CONCURRENT_ACTIVITIES: "3"` (implement l.120).
- gitops `infra-components/data/cnpg/shared/cluster.yaml`: `instances: 2`
  (l.22), Barman Cloud Plugin backups (l.33-44); comment l.218 says mctl-api
  runs 2 replicas since gitops#1715. `object-store.yaml`: R2, 14d retention
  (l.57).
- gitops `infra-components/observability/vm-rules/`: `mctl-telegram-slo.yaml`
  (burn-rate alerts l.370-537), `mctl-api-alerts.yaml` (l.35-175),
  `backup-alerts.yaml` (`SharedPgBackup*` l.266-298, `ForgejoRestoreDrill*`
  l.207-225), `mctl-agents-worker-alerts.yaml`, `mctl-academy-mcp-alerts.yaml`.
- gitops `docs/runbooks/restore.md` drill log: shared-pg restore OK on
  2026-08-14, 2026-10-19 and 2026-10-23 (2.5 min); etcd snapshots verified in
  S3 2026-08-16 but "full etcd restore drill still outstanding".
- gitops `platform-gitops/agents-state/*/proposals/*/.status.yaml`: static
  snapshot of 1566 proposal dirs; `status:` lines: 559 merged, 320 accepted,
  142 proposed, 60 rejected, 57 needs-triage, 1 implemented. This is a state
  count, not flow telemetry, and cannot separate queue/execution/review/rework.
- mctl-api deployment values: **not found** in the provided checkout (open
  question).

## Proposed solution

The deliverable is this research artefact; nothing is changed in any
repository. It has seven parts: concept inventory, seed evidence matrix,
DevLoop bottleneck status, prioritised gaps, issue mapping with draft
amendments, fitness functions with an independent review checklist, and an
optional Academy outline. `tasks.md` lists the remaining read-only
completion steps for a reviewed follow-up and the optional docs-only
publication slice.

### 1. Concept inventory (deduplicated, traceable)

Source tags: C = classical baseline (LinkedIn list), P = additional
production concepts, A = AI-native list.

| ID | Concept (merged) | Sources |
|---|---|---|
| K1 | Architecture style: monolith / modular monolith / microservices, layered / clean / hexagonal boundaries | C |
| K2 | Event-driven + queues + outbox | C, P |
| K3 | API gateway / MCP boundary / service discovery / load balancing | C, P, A |
| K4 | Caching | C |
| K5 | Data replication, backup, disaster recovery (sharding N/A) | C, P |
| K6 | Scaling (vertical/horizontal) + backpressure + capacity | C, P |
| K7 | Resilience: timeouts, retries, circuit breakers, rate limits | C, P |
| K8 | Observability (traces, metrics, logs, SLOs) | C |
| K9 | AuthN/AuthZ + agent identity/delegation | C, A |
| K10 | Consistency, transaction boundaries, idempotency, saga/compensation | C, P |
| K11 | ADRs and decision records | C |
| K12 | Durable execution + agent orchestration + harness lifecycle | A |
| K13 | Human approvals + deterministic execution gates | A |
| K14 | Context engineering + semantic context/ontology | A |
| K15 | Token/cost governance + provider routing | A |
| K16 | Evaluation + independent review | A |
| K17 | Service mesh | C (N/A everywhere: no mesh; NetworkPolicies are the isolation control, e.g. `infra-components/data/cnpg/shared/networkpolicy.yaml`) |

### 2. Seed evidence matrix

Scale: 0 absent but needed, 1 designed, 2 implemented, 3 verified (test),
4 operational (deployed/exercised), 5 measured (SLO/alert/drill with date).
Short SHAs refer to the pinned table above. Conf = confidence.

| Concept | Repo | Score | Evidence | Conf |
|---|---|---|---|---|
| K1 | mctl-api | 2 | Go modular monolith, `internal/*` (25+ packages); domain packages `internal/glovo*` (~209 files) live beside platform packages; contract fixtures `internal/automation/contract/testdata/` @89e662 | M |
| K1 | mctl-telegram | 2 | `internal/{pa,mcp,oauth,agent,agentworker}` + `cmd/{server,local,agent-worker}` @23f6a2 | M |
| K2 | mctl-api | 3 | `internal/events/outbox.go` (OutboxRow l.49, Outbox l.59), `internal/events/valkey.go`, `internal/bridge/outbox_pg_test.go` @89e662 | H |
| K2 | mctl-telegram | 3 | `internal/db/event_outbox.go` + `_test.go`, `internal/agent/queue/queue.go` + test @23f6a2 | H |
| K3 | mctl-api | 4 | `internal/mcp/` (102 files); policy checkpoint exercised: this run's out-of-scope calls returned 403 `agent_scope_denied` | H |
| K3 | gitops | 4 | `docs/runbooks/in-cluster-service-discovery.md`; k8s DNS/Service LB is platform-inherited, not scored per app | M |
| K4 | gitops | 4 | `bootstrap/templates/data/valkey.yaml`, `docs/runbooks/valkey-acl.md`; decision `.github docs/spikes/edge-config-kv-instant.md` (KEEP_VALKEY) | M |
| K4 | mctl-api, academy | UNKNOWN | no cache module read; not assessed | - |
| K5 | gitops | 5 | CNPG `instances: 2`, Barman R2 backups, `SharedPgBackup*` alerts, drill 2026-10-23 measured 2.5 min @3dc44d; but drill is manual, no staleness alert | H |
| K5 | gitops (etcd) | 2 | S3 snapshots verified 2026-08-16; full restore drill outstanding (`restore.md`) | H |
| K5 | gitops (Forgejo) | 5 | daily automated drill CronJob + `ForgejoRestoreDrill*` alerts | H |
| K5 | sharding | N/A | single shared CNPG cluster, 25 DBs; no data-volume driver observed | M |
| K6 | mctl-agents | 4 | ADR-008 queue split (accepted 2026-08-31) deployed as 3 worker apps; implement concurrency 3 | H |
| K6 | mctl-api | 2 | ADR 0001 queue-while-active: accepted, behind switch, off by default; `internal/workitems/queue_switch*_test.go` | H |
| K6 | mctl-telegram | 3 | `docs/hpa.md`, `docs/reports/pa-job-queue-scaling-spike.md`, replica-id gauge; HPA enablement not confirmed in values | M |
| K7 rate limit | mctl-api / telegram / agents | 3 | `internal/api/ratelimit_test.go`; `internal/audit/ratelimit.go`+test; `orchestrator/rate_limit.py`+`tests/test_rate_limit.py` (docstring: investigator still uses its own inline 429 check, mctl-agents#455) | H |
| K7 retries | mctl-academy | 3 | `server/academy/conflict-retry.mjs` (40P01/40001, bounded) + `tests/deadlock-retry*.test.mjs` | H |
| K7 circuit breaker | all 4 code repos | UNKNOWN | code search for gobreaker/circuit breaker returned 0 hits, then rate-limited; need not demonstrated | L |
| K8 | mctl-telegram | 5 | SLO burn-rate alerts `mctl-telegram-slo.yaml` l.370-537 | H |
| K8 | mctl-api | 4 | `internal/api/tracing.go`, `internal/mcp/tracing.go` + tests; `mctl-api-alerts.yaml`; gitops ADR-0001 trace backend accepted | H |
| K8 | mctl-agents | 4 | `orchestrator/tracing*.py`, `tests/test_tracing*.py`; `mctl-agents-worker-alerts.yaml` | M |
| K8 | mctl-academy | 4 | `mctl-academy-mcp-alerts.yaml` | M |
| K9 | mctl-telegram | 4 | ADR 0001 per-user session keys, 0002 send gate, 0004 own authorization server; deployed | M |
| K9 | mctl-agents | 3 | ADR-011 execution identity (accepted); deployed state of delegation not inspected | M |
| K10 | mctl-api | 3 | Idempotency-Key in 22 code-search hits; work-item `expected_state_version` optimistic concurrency (MCP tool contract) | M |
| K10 | mctl-agents | 3 | `tests/test_run_implementer_idempotency.py`, `tests/test_usage_collector_idempotency.py` | H |
| K10 saga | all | UNKNOWN | no saga/compensation module found; Temporal workflows may compensate implicitly | L |
| K11 | mctl-agents | 2 | 23 ADRs; 13 `proposed` incl. ADR-010, 012, 014, 025 whose controls are exposed/exercised; three files numbered 011 | H |
| K11 | mctl-gitops | 3 | 5 ADRs + `0001/0002/0003-rubric.yaml` | M |
| K11 | mctl-telegram | 2 | 6 ADRs, status Accepted | M |
| K11 | mctl-api | 1 | 1 ADR | H |
| K11 | mctl-academy | UNKNOWN | no `docs/adr/`; `docs/plans/` exists | M |
| K12 | mctl-agents | 4 | Temporal ADR-005/006/008 accepted; `orchestrator/temporal/` (47 files); workers Synced; ADR-007 definition/profile contract + gitops `release-bindings.yaml` | H |
| K13 | mctl-agents / mctl-api | 4 | ADR-013 human input, ADR-016 shepherd merge approval (accepted); DevLoop decide page with fresh MFA (mctl tool contracts) | M |
| K13 | .github | 4 | Roadmap Control Plane: `roadmap/scripts/*.py`, `roadmap/tests/*`, `roadmap-validate.yml`, `roadmap-publish.yml` | H |
| K14 | mctl-agents | 3 | ADR-009 context snapshot, ADR-015 context evaluation (accepted), ADR-019 (proposed), `config/context-strategies/` | M |
| K14 ontology | all | 1 | `roadmap/epics/context-platform.yaml` only | L |
| K15 cost | mctl-agents / mctl-api | 3 | `orchestrator/exec_budget.py` + tests; ADR-011 budget, ADR-012 usage cost (proposed); `internal/commerce/budget.go`+test; usage ledger exists (403 to this run) | M |
| K15 routing | org | 1 | Epic #414 proposed; gitops `docs/spikes/2262-cloudflare-ai-gateway-mctl-support.md` | M |
| K16 | .github | 4 | `codex-review / review` required check, `claude-review.yml` (AGENTS.md) | H |
| K16 | mctl-agents | 2 | ADR-025 review receipts (proposed); review-gate API exists; agents#1159 eval loop designed only | M |
| K17 | all | N/A | no mesh; NetworkPolicies suffice at current scale | H |

Aggregates are deliberately not computed in this seed: UNKNOWN cells remain
and the matrix is partial (see tasks.md).

### 3. DevLoop bottleneck analysis (30/90 days)

UNAVAILABLE. Both authorised telemetry reads were denied to this run's scope.
The status snapshot above shows 57 needs-triage and 142 proposed items, which
hints at review/rework backlog but measures neither duration nor stage. No
metric is inferred.

### 4. Prioritised gaps

| # | Gap | Impact | Effort | Conf | Existing owner | Smallest next step | Verification |
|---|---|---|---|---|---|---|---|
| G1 | ADR status drift: exercised controls still `proposed` (mctl-agents ADR-010/012/014/025); duplicate 011 numbering; mctl-api has 1 ADR | High (review and audit truth) | S | H | #393 ADR consolidation | Owner decision on ADR status semantics; renumber plan | ADR lint fitness function F1 |
| G2 | No readable DevLoop flow metrics (queue/exec/review/rework) | High (bottleneck decisions are guesses) | M | H for this run | mctl-agents#1101, #424 | Extend #1101 report with per-stage 30/90-day p50/p95 | F2 report exists and is reproducible |
| G3 | DR drills: shared-pg drill manual, last 2026-10-23, no staleness alert; etcd full restore never drilled | High (RTO unknown for control plane) | S-M | H | gitops `restore.md` (no issue found) | Add drill-staleness rule mirroring `ForgejoRestoreDrillStale` | F3 alert fires in rule unit test |
| G4 | Provider 429 handling diverges between investigator and implementer | Medium | S | H | mctl-agents#455 | Move investigator onto `rate_limit.py` | existing `tests/test_rate_limit.py` extended |
| G5 | mctl-api backpressure switch off by default; workers are single replicas | Medium | S | M | mctl-api ADR 0001 | Record decision/date to enable or retire switch | F4 queue-age alert |
| G6 | Domain packages (`internal/glovo*`) in the platform API binary | Medium (blast radius, boundary) | M | M | none found | Import-boundary test only, no extraction | F5 |
| G7 | Circuit breaker / dependency isolation: no evidence, need unproven | Low-Med | S (research) | L | none | Re-run code search; list external deps and their timeout config | Matrix cell resolved |
| G8 | Provider routing only designed | Medium | L | M | #414 | Use this matrix row as #414 baseline | #414 acceptance |
| G9 | Eval/independent review receipts not yet ratified | Medium | M | M | agents#1159, ADR-025 | Tie #1159 to K16 level 3 criteria | F6 |

### 5. Mapping and draft amendments (no new epics)

- #393: add "ADR status must match deployed reality" as a consolidation
  criterion (G1, F1).
- #424: name DevLoop stage durations (G2) as the PDLC flow measure.
- mctl-agents#1101: extend scope to 30/90-day per-stage durations and rework
  count; observe-only, unchanged authority.
- #414: cite K15 routing = 1 as baseline; no change in authority.
- #450 / #421: K3 MCP boundary cells; #421 is the verification path to level 3
  for MCP Apps.
- #418: K9 and security cells defer to #418's inventory; no duplication.
- mctl-agents#1128, #1156, #1159: K14/K12/K16 rows reuse their findings.
- mctl-agents#455: G4.

### 6. Architecture fitness functions (proposed, not implemented)

- F1 ADR lint: every ADR has a unique number and a status; a control exposed by
  an MCP tool or deployed config cites an ADR whose status is not `proposed`,
  or an explicit waiver.
- F2 DevLoop flow report: per-stage duration and rework count from the usage
  ledger, reproducible from a pinned query.
- F3 Restore-drill freshness: alert when the last shared-pg / etcd drill is
  older than N days (N set by owner).
- F4 Queue age: alert on Temporal control queue schedule-to-start latency.
- F5 Import boundary: platform packages in mctl-api must not import domain
  packages (Go test over `go list -deps`).
- F6 Review receipt binding: every merged DevLoop PR has a receipt bound to
  its head SHA.
- F7 Digest pinning: every service values file pins `image.digest`
  (already true for mctl-telegram and mctl-academy).

### 7. Independent review checklist

1. Re-pin all six SHAs; any newer SHA invalidates cited lines until re-read.
2. For 10 random scored cells, open the cited path at the SHA and confirm the
   level; level 4 needs a deployed artefact, 5 a dated measurement.
3. Confirm no UNKNOWN/N/A cell is aggregated.
4. Confirm no closed issue is used as production evidence.
5. Confirm every gap maps to an existing issue or says "none found" after a
   search.
6. Confirm no secret, tenant data or sensitive finding is quoted.
7. Confirm proposal stays `proposed` and no child issue was created.

### 8. Optional Academy outline (six modules, no implementation)

1. Architecture style trade-offs: a modular monolith with domain packages
   (sanitised mctl-api case). Question: when is an import boundary enough?
2. Durable execution: splitting a single Temporal queue (ADR-008). Question:
   which activities starve first and why?
3. Exactly-once illusions: outbox, idempotency keys, state versions.
   Question: which failure does each guard against?
4. Human approval as a protocol: fresh-MFA decide page vs chat "yes".
   Question: why can a bearer token not prove a decision?
5. Backups are hypotheses: drill logs and staleness alerts. Question: what is
   the RTO of a backup that was never restored?
6. Measuring agents: cost ledgers, review receipts, eval loops. Question: what
   does "measured" require beyond "deployed"?

## Alternatives

- A. Exhaustive matrix in one run (every concept x every repo fully scored).
  Dropped: rate limits and scope denials make full coverage impossible in one
  run, and forcing scores would violate the UNKNOWN rule.
- B. Adopt a published maturity model (e.g. a generic cloud-native model) and
  map MCTL to it. Dropped: generic models reward pattern presence (mesh,
  sharding), which the issue explicitly rejects.
- C. Create a new architecture-maturity epic with children. Dropped: the issue
  forbids overlapping epics and automatic child issues; amendments to #393,
  #424, #414 and mctl-agents#1101 cover the gaps.

## Platform impact

- No migrations, no deployed change, no resource impact. This proposal is
  documentation in GitOps `agents-state`.
- Risk: stale evidence as SHAs move. Mitigation: every cell carries its SHA;
  review step 1 re-pins.
- Risk: low-confidence absence claims (circuit breaker, saga) read as gaps.
  Mitigation: they are UNKNOWN, not 0.
- Risk: public disclosure. Mitigation: cells cite paths and statuses only;
  security detail is deferred to #418.
- The optional publication slice (tasks.md) would add a docs-only spike report
  to `.github/docs/spikes/` and an index line in `AGENTS.md`, matching the
  existing spike convention.

## Amendment: evidence qualification (supersedes seed scores)
The seed table is historical candidate evidence, not a validated maturity matrix. Until independently revalidated, all seed scores 3–5 are provisional UNKNOWN at the claimed level; retain lower scores only where independently supported. Alert definitions are not measurements, test files are not successful test runs, and deployment config is not exercise evidence. Mesh/sharding N/A claims become UNKNOWN pending workload/requirements justification. Expand to every K1–K17 × six repositories, splitting compound controls and recording explicit UNKNOWN for omitted cells. Re-pin sources and reconcile GitOps checkout; record risk and trade-offs per gap. Telemetry was inaccessible to this run, not proven absent; coordinate authorized 30/90-day stage evidence with agents#1101. No aggregate until coverage and evidence are validated. Independent review must bind exact revised commit and digest, and verify all high-risk cells plus a reproducible sample. This is a research-only correction; do not signal DevLoop approval to perform research.
