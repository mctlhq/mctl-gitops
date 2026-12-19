# AI-Native System Design Maturity Assessment (spike, research only)

## Context

mctlhq/.github#508 (parent #393, owner GO_RESEARCH 2026-12-19) asks for an
evidence-backed architecture maturity matrix across six repositories:
mctl-api, mctl-agents, mctl-gitops, mctl-telegram, mctl-academy and .github.
The inventory merges a classical system-design baseline (patterns, scaling,
resilience, observability, consistency, saga, ADRs, plus idempotency,
backpressure, rate limits, queues, disaster recovery, transaction boundaries,
service discovery) with AI-native concepts (context engineering, harness
lifecycle, orchestration, durable execution, human approvals, agent identity,
token/cost governance, provider routing, evaluation/independent review,
semantic context, MCP boundaries, deterministic execution). Each cell is scored
0-5 (absent-but-needed, designed, implemented, verified, operational,
measured) or marked UNKNOWN / N/A, and must cite pinned evidence.

This matters because the platform has grown quickly: 23 mctl-agents ADRs, 5
mctl-gitops ADRs, 6 mctl-telegram ADRs and 1 mctl-api ADR, many open
architecture epics (#393, #414, #424, #450) and overlapping spikes
(mctl-agents#1128, #1156, #1159). Without one evidence matrix that separates
configured, deployed and exercised, prioritisation is driven by pattern
names rather than gaps. This proposal is the research deliverable itself: a
seed matrix grounded in this run, the prioritised gaps, issue mapping, draft
amendments, fitness functions, a review checklist and an optional Academy
outline. It stops at `proposed`; no implementer runs.

## User stories

- AS the platform owner I WANT one matrix of concept x repository with
  pinned evidence and a 0-5 / UNKNOWN / N/A score SO THAT I can prioritise
  real gaps without adopting patterns for their own sake.
- AS an independent reviewer I WANT every score bound to a default-branch SHA,
  path and, where possible, a test or deployed artefact SO THAT I can
  reproduce or reject each claim.
- AS an epic owner (#393, #414, #424, #450, mctl-agents#1101/#1159) I WANT
  draft amendments mapped to my existing issue SO THAT no overlapping epic is
  created.
- AS an Academy author I WANT an optional six-module outline built from
  sanitised real cases SO THAT the curriculum reflects how MCTL actually works.

## Acceptance criteria (EARS)

- WHEN the assessment is produced THE SYSTEM SHALL pin the default-branch SHA
  of each of the six repositories and the mctl-gitops checkout SHA used, and
  state the observation time.
- WHEN a cell is scored 1-5 THE SYSTEM SHALL cite at least one evidence item
  (repository, SHA, path, and line, test, ADR or deployed artefact) that
  supports exactly that level, and SHALL state confidence (high/medium/low).
- WHEN a score of 4 (operational) is assigned THE SYSTEM SHALL cite a
  deployed artefact (gitops values or a read-only mctl tool answer), not only
  source code.
- WHEN a score of 5 (measured) is assigned THE SYSTEM SHALL cite an actual dated metric observation or drill result, including value, window and provenance; alert/SLO configuration alone is insufficient.
- IF evidence could not be read (permission denied, rate limit, not found)
  THEN THE SYSTEM SHALL mark the cell UNKNOWN with the failure reason and
  SHALL NOT treat it as absent.
- IF a concept is unnecessary for a repository THEN THE SYSTEM SHALL mark it
  N/A with a one-line rationale.
- WHILE any aggregate is computed THE SYSTEM SHALL exclude N/A and UNKNOWN
  cells and report their counts separately.
- THE SYSTEM SHALL NOT use a closed issue as production evidence.
- IF DevLoop historical telemetry is not readable within this run's scope
  THEN THE SYSTEM SHALL report the 30/90-day queue/execution/review/rework
  breakdown as UNAVAILABLE and SHALL NOT invent or estimate metrics.
- WHEN a gap is listed THE SYSTEM SHALL record impact, effort, confidence,
  risk, trade-off, existing owner issue (or "none found"), smallest next step
  and proposed verification.
- WHEN a gap overlaps an existing issue THE SYSTEM SHALL propose a draft
  amendment to that issue instead of a new epic, and SHALL NOT create any
  child issue automatically.
- THE SYSTEM SHALL keep source and baseline-list traceability for every
  deduplicated concept (classical list, additional production list, AI-native
  list).
- WHILE operating THE SYSTEM SHALL perform only read-only source, gitops and
  mctl get/list calls, with no production mutation, fault injection, new
  service, policy change or paid experiment beyond this one Investigator run.
- THE SYSTEM SHALL NOT disclose secrets, private tenant data or sensitive
  security findings in public artefacts; security-relevant cells cite paths,
  not contents.
- WHEN the proposal is complete THE SYSTEM SHALL stop at `proposed` and
  preserve the exact SHA/digest-bound independent review and human approval
  gates.

## Out of scope

- Implementing any fitness function, alert, ADR edit or code change. They are
  recommended slices only.
- Creating issues, epics or labels; starting `agents:intake` or DevLoop.
- Live fault injection, load tests, restore drills, or any paid experiment.
- Building Academy course content; only an outline is given.
- Forcing a service mesh, sharding, a new gateway or any new infrastructure.
- Repositories outside the six named (mctl-portal, mctl-web, mctl-support and
  others are referenced only where they host evidence for a named concept).

## Open questions

- DevLoop telemetry: `mctl_get_usage_summary` and `mctl_list_agent_executions`
  returned 403 `agent_scope_denied` for this run. Should the follow-up review
  run with a scope that can read the usage ledger, or should the owner export
  sanitised 30/90-day stage durations? Until then the bottleneck breakdown is
  UNAVAILABLE.
- The mctl-api deployment values were not found under the provided
  `platform-gitops/` checkout (only `infra-components/mctl-platform/mctl-api/`
  auxiliary manifests). The "2 replicas" claim rests on a comment in
  `infra-components/data/cnpg/shared/cluster.yaml:218`. Where is the
  authoritative mctl-api replica/resources config?
- ADR status semantics: several mctl-agents ADRs are `proposed` while the
  controls they define are exercised in production (for example ADR-014 policy
  checkpoint denied this run's out-of-scope calls). Is `proposed` intended to
  mean "contract not yet ratified" even when running, or is this drift?
- GitHub code search hit its rate limit mid-run; absence claims based on code
  search (circuit breakers) are low confidence and must be re-checked.
- The Medium source list was not fetched (issue states full text not
  verified); only the LinkedIn-derived baseline in the issue body was used.

## AMEND — mandatory evidence and execution gates

The seed is not a completed assessment. Enumerate every original concept against all six repositories, explicitly marking UNKNOWN or justified N/A; merged groups must retain per-concept evidence. Level 3 requires a recorded successful verification at the cited revision; level 4 requires observed deployment and exercised behavior, not configuration alone. Level 5 requires actual dated observations. Missing access is not absence. N/A requires workload/requirements evidence, not absence of a pattern. No approval signal may be sent while the normal DevLoop approval path launches an implementer; finish research through a separately authorized read-only review path. Owner approval of this amendment is not approval of the execution grant.
