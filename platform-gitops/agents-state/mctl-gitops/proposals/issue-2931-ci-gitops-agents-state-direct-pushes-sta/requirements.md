# Stop mctl-agents state writes starving GitOps Merge Queue — revision 4

## Decision and problem statement

**Owner decision (2026-11-23, mctl-gitops#2931): GO_RESEARCH / DESIGN for options 2 + 4.** The target is a separately permissioned repository, provisionally `mctlhq/mctl-agents-state`, for agent-generated proposal and operational state; merge-queue starvation monitoring is required. This is **not** approval to implement, merge or deploy. The separate-repository migration is **in scope**, not a follow-up. Batch commits, increased queue parallelism and queue-aware push deferral are not substitutes.

Observed 2026-11-22: many `chore(agents)` direct commits to `mctl-gitops/main` invalidated merge-group heads (#2923), blocked #2924/#2927, and triggered numerous heavyweight `validate-manifests.yml` push jobs across the organization's shared GitHub-hosted runner quota. See #2931 evidence and follow-up comment on hosted runners, plus mitigation PR #2935 (MERGED 2026-11-23 01:22 UTC). A red workflow alone is not a reliable page to the operator. We must eliminate direct agent-state pushes to `mctl-gitops/main` and provide actionable alerts, while preserving content-bound human approval.

Measured 2026-11-22T23:45Z to 2026-11-29T23:45Z (`design.md` section 7): 525 of 673 updates of `main` were direct pushes, there were 185 merge-group rebuilds, and every one followed a moved `main`. Preview image bumps (326 pushes) are a larger source than agent state (117). A static estimate says removing agent-state pushes alone drops about 39% of rebuilds. The separate state repository therefore stays the chosen Stage 1, and it is **not sufficient on its own** to meet the targets below. Revision 4 adds image-bump isolation, safe cancellation of superseded CI, a baseline, an Agent Blocked Time metric and autonomy requirements to the research and design scope. Context: Long-running Autonomous Execution (mctlhq/.github#437): agents must not block each other through operational-state or release updates.

## Scope and invariants

1. **Canonical target:** migrate agent runtime state and generated proposal artifacts currently under `platform-gitops/agents-state/**` into a **separate** repository. Keep `mctl-gitops/main` only for GitOps desired-state declarations, workflows and migration configuration. No automated agent status write may advance `mctl-gitops/main` after cutover.
2. **Trust separation:** proposal content (`requirements.md`, `design.md`, `tasks.md` and optional `proposed-content.md`) is reviewable and immutable for a given approved revision; operational `.status.yaml`, attempts, review status and inbox are mutable. The design SHALL explicitly isolate bots that publish runtime status from the protected review/approval source and define its branch/ruleset design. A repository-scoped key alone is not path-scoped.
3. **Approval invariants:** no agent write is an owner approval; no missing, anonymous, mismatched or stale `approval.approved_by` / `approval.content_digest` may enable implementation. `control.requires_human_approval` stays fail-closed. Review grants bind to exact content digest, proposal identity and immutable Git revision, and are invalidated by amendment or migration drift.
4. **No automatic authority expansion:** no admin bypass, no Merge Queue bypass, no automatic owner approval, no implementer start from this design authorization. Existing writers remain functioning until explicit phased rollout / evidence / rollback approval.
5. **No duplicate work:** linked #2543 deploy-key hardening and PR #2935 push-run concurrency cancellation are dependencies or adjacent mitigations, not new implementation issues; `mctl-gitops#2931` owns the migration proposal.

## User stories

- AS an operator I WANT workflows to record status during a DevLoop burst without writing to `mctl-gitops/main` SO THAT valid queued pull requests can complete checks.
- AS an approver I WANT review grants bound to exactly the immutable proposal I saw SO THAT migrations, retries, races and amendments cannot cause unreviewed implementation.
- AS a security maintainer I WANT the runtime writer's credential limited to an isolated repository and branch SO THAT a stolen agent deploy credential cannot advance GitOps desired state.
- AS an on-call operator I WANT 3-rebuild, 15-minute no-progress and causal push alerts SO THAT I can act before the 120-minute queue eviction.
- AS a workflow maintainer I WANT measured cutover, idempotent writes, reconciliation and a tested rollback SO THAT operational status is never silently lost or duplicated.

## Acceptance criteria (EARS)

### Repository and migration

- R1. WHEN migration is activated THE SYSTEM SHALL use a separately provisioned `mctlhq/mctl-agents-state` repository (or an explicitly owner-approved equivalent); `mctl-gitops/main` SHALL no longer receive writes of `platform-gitops/agents-state/**` by agent workflows. A branch *within mctl-gitops* does **not** satisfy this criterion.
- R2. BEFORE cutover THE SYSTEM SHALL inventory **every** reader, writer, poller, validator, CLI, API and workflow referring to `agents-state` or its GitHub source/ref, with repository/path/evidence, owner, transition mode and validation test; an unknown consumer blocks GO_CUTOVER.
- R3. BEFORE activating the new state store THE SYSTEM SHALL keep approval-bearing proposal content (the existing four-file digest input) on an immutable, reviewed source whose write permissions are technically disjoint from the operational-state writer. The candidate design is a protected `specs` ref, but it SHALL NOT be selected unless effective GitHub rules, repository visibility and credentials have passed negative authorization tests. A `runtime` bot must never rewrite reviewed content or impersonate the reviewer.
- R4. WHEN a proposal that **requires human approval** transitions to an executable accepted state THE SYSTEM SHALL validate the audited owner grant against proposal identity, byte-exact content digest, immutable reviewed ref/SHA, named approver and migration epoch. `status: accepted` alone SHALL NOT grant authority: existing legacy incident records without verifiable grants remain visible as accepted-but-quarantined and unrunnable. Replays SHALL NOT start implementation twice.
- R5. WHEN any workflow writes proposal/runtime state THE SYSTEM SHALL use optimistic ref compare-and-swap (or equivalent conditional update), bounded retries/backoff, a stable command/idempotency key and a durable transition result. When the operation conflicts, it SHALL re-read authoritative state, revalidate the transition and avoid last-write-wins; a lost/uncertain write SHALL be surfaced as `unknown/pending_reconciliation`, not success.
- R6. WHEN a new repository, ref, credential, or required approval source is unavailable THE SYSTEM SHALL expose explicit retriable/unavailable status and SHALL NOT report success, silently reconstruct a grant, or fall back to pushing `mctl-gitops/main`. In the new migration epoch, a missing legacy directory or un-upgraded API reader SHALL NOT convert outstanding `human-input/request.json` records into an empty successful listing.
- R7. BEFORE switching writers THE SYSTEM SHALL complete a checksum/inventory backfill, prove source-to-target parity, run shadow reads and conflict/replay tests, and verify an owner-defined maximum freshness lag. The cutover SHALL be gated by an explicit independent review plus separate owner GO_CUTOVER.
- R8. DURING migration THE SYSTEM SHALL keep an auditable mapping of old path/commit/SHA to proposal identity, new immutable specs ref/SHA, runtime ref, and grant/transition ID. A live DevLoop or pending decide-page link bound to the old epoch SHALL either resolve to exactly the same signed/digested authority after audited reconciliation or fail closed; no automatic rebinding/approval is allowed.
- R9. WHEN rollback is declared THE SYSTEM SHALL support a tested reader/writer rollback or pause with reconciliation and without re-enabling unsafe direct pushes. Rollback SHALL preserve approved digest and attempt/approval history; non-reversible states must cause a fail-closed operator hold.

### Legacy and distributed approval safety

- R19. BEFORE migration THE SYSTEM SHALL classify each legacy proposal as `proposed`, `accepted+verified grant`, `accepted+unverified/anonymous grant`, `accepted+legacy auto-accepted incident`, `in-progress/attempt leased`, or `terminal`; preserve recorded display status and provenance; quarantine every unverified category from new execution. `control.requires_human_approval: false` or an absent control block SHALL NEVER create execution authority by itself.
- R20. WHEN a grant is issued, consumed, or retried THE SYSTEM SHALL record a stable transition/operation ID and resolve the outcome against the authoritative grant ledger, Temporal/Argo submission evidence and the repository's durable state ref. No network timeout, CAS conflict or partial failure SHALL silently produce an approved-and-runnable record. Re-issue or refund of an uncertain consumed grant SHALL require a formally defined, audited recovery decision, not an automatic fallback.
- R21. WHEN `human-input/request.json`, inbox, incidents or proposal attachments are copied THE SYSTEM SHALL classify and prevent exposure of personal/sensitive payloads, enforce authorized readers and retention/erasure policy, and use a private-compatible security topology. Absence of effective private-branch protections is a blocker, **not** permission to publish the state repository publicly.
- R22. WHEN a migration-epoch reader cannot distinguish a genuinely empty state tree from a missing/unmigrated source or unauthorized GitHub access THE SYSTEM SHALL return a typed `unknown/unavailable` and alert, not `[]`/200 or a 'no pending human input' claim.

### Permissions and security

- R10. THE SYSTEM SHALL use least-privilege, independently scoped GitHub credentials for runtime status, reviewed proposal publication and GitOps configuration. A negative authorization test SHALL prove runtime identity cannot update `mctl-gitops/main`, protected specs, force-push or delete refs. Default visibility SHALL be private for potentially sensitive operational/human-input data unless classified otherwise; if branch protections cannot be effectively enforced for the chosen private repository/account tier, the architecture SHALL require a mediated writer or separately protected authority store before GO_IMPLEMENT. The Argo deploy key (`mctl-gitops-deploy-key`) is **shared** with non-agent platform templates (deploy, rollback, retire, tenant, domain, database, skill and promote operations; see `tests/fixtures/gitops-write-credential-holders.yaml`). Cutover SHALL remove only the agent templates' use of it. Revoking that key or the `DeployKey` bypass is owned by #2543 and is possible only after every remaining writer has a replacement.
- R11. THE SYSTEM SHALL protect force-pushes, branch deletion and unreviewed approval-material edits; map GitHub App / deploy-key repository-level capabilities, ruleset bypass actors, and CI enforcement with tests of effective permissions, not merely template `git add` path guards.
- R12. THE SYSTEM SHALL preserve `proposal_id → reviewed specs SHA/digest → authenticated owner grant → grant lifecycle/command ID → durable status transition → implementation attempt/PR` across stores. Because the mctl-api grant is consumed before Argo submit and Git state is committed separately, the design SHALL specify durable recovery for spent-but-unsubmitted, submitted-but-uncommitted, and committed-but-unconfirmed outcomes; missing/ambiguous reconciliation SHALL block execution.

### Queue and CI observability

- R23. THE SYSTEM SHALL give every consumer of the state repository its own read identity scoped to what it needs; a consumer that does not process human-input payloads SHALL NOT be able to read them. A shared read token for the API reader, Temporal activities, CLI and CI is not acceptable, and each consumer's read scope SHALL have a test.
- R24. BEFORE starting work the Implementer SHALL itself verify that the grant transition is `reconciled`, and the attempt lease SHALL be keyed on `command_id`, so two concurrent loops cannot both pass the check.

- R13. WHEN a queue entry is rebuilt at least **3 times** without progressing THE SYSTEM SHALL emit a deduplicated actionable alert naming head PR, affected queued PRs, original and rebuilt merge-group SHA(s), offending push SHA, bot identity and workflow correlation (or explicitly `unknown` when attribution is unavailable).
- R14. WHEN entries wait but **no meaningful queue progress occurs for 15 minutes** THE SYSTEM SHALL alert; age alone is not equivalent to progress. Monitoring SHALL distinguish healthy long-running checks from repeated invalidation and shall have an explicit false-positive policy.
- R15. WHEN a bot push to a protected branch invalidates merge-group checks THE SYSTEM SHALL correlate the push with invalidated runs where evidence supports causality and alert, including after the migration; non-causal temporal coincidence must be qualified.
- R16. WHEN monitoring cannot read authenticated merge-queue/check-run data or its scheduled execution misses its service interval THE SYSTEM SHALL emit `unknown/monitoring-degraded` and notify the on-call route instead of green; schedule target is ~5 minutes, with a 15-minute *lack of meaningful progress* threshold. Every alert SHALL carry evidence provenance (API URL/fixture timestamps/check SHA), an attribution confidence field, and a recovery/dedup rule.
- R17. BEFORE implementing merge-queue monitoring THE SYSTEM SHALL demonstrate actual GitHub GraphQL/REST fields, privileges, pagination, rate limiting and runner-job query behavior using read-only, source-pinned fixtures; tests SHALL cover empty queue, 3 rebuilds, 15-minute stalled progress, a healthy long check, stale queue SHA, 403/404/429/5xx, missing permissions, monitor missed schedules, and uncertain bot-push causality.
- R18. BEFORE declaring success THE SYSTEM SHALL verify the bot-generated `push` workload drops from GitOps `main`, stale CI runs are canceled or bounded (respect #2935), merge-group jobs finish in at least one representative synthetic DevLoop burst, and unrelated repositories do not suffer the same hosted-runner starvation.

## Exclusions

- No implementation in this revision; these are design and acceptance documents only.
- Image-bump isolation is in research and design scope since revision 4; no change to any release, preview or bump path is authorized by this document. No change to GitOps desired state and no queue-policy bypass.
- Queue-aware deferral is an optional short-lived mitigation only if separately justified with expiry, risk, proof of no approval latency regression, and its own GO. It cannot satisfy R1 or R10, and is not part of the required end state.
- Do not change `max_entries_to_build` or queue timeout as the primary repair; settings may be evaluated separately after evidence.

## Evidence and unresolved design gates

- **Source-pinned anchors (re-read for revision 4):** at `mctl-agents@cbecc067`: `orchestrator/proposal_state.py` line 69 `approval_requirement_met` and line 304 `execution_authorization`; `orchestrator/run_incident_responder.py` line 20 (incident records with `status: accepted`); `orchestrator/temporal/activities/proposals.py` lines 48-49 (`GITOPS_REPO`, `AGENTS_STATE_PREFIX`); `docs/adr/025-independent-review-receipts.md` line 52 (`gitops_commit`). At `mctl-api@bd3dd7ea`: `internal/api/handlers_write.go` line 629 spends the grant and line 668 submits; `internal/gitops/reader.go` lines 1879-1889 return `nil, nil` when the root is missing; `internal/api/handlers_human_input.go` line 176 reads through it. At `mctl-gitops@d2b74820`: `cwft-mctl-agents-approve.yaml` takes the `mctl-gitops-main-writes` mutex (line 683) and pushes (line 795).

- **Verified repo anchors:** `mctl-api/internal/gitops/reader.go` maintains a GitOps mono-repo clone; `mctl-api/internal/api/handlers_devloop_decide.go` binds decisions to approval/context/content digests; `mctl-agents/orchestrator/temporal/activities/gitops_state.py` reads the GitHub tree under the GitOps repo; `mctl-agents/orchestrator/proposal_state.py` defines the 4-file digest; `mctl-gitops/scripts/validate-agents-state-approval.py` directly validates the old tree; the CWFTs commit status into GitOps (`design.md` inventory).
- **Review-receipt compatibility:** `mctl-agents/docs/adr/025-independent-review-receipts.md` 50–56 models proposal receipt provenance as `gitops_commit`; that ADR states its full independent review gate is proposed/not wired (12–17, 99–123). Migration SHALL version provenance/ref fields without pretending the ADR is an active authorization gate.
- **To verify before GO_IMPLEMENT:** exhaustive repository-wide usages beyond those anchors, exact REST/GraphQL scopes, whether GitHub native rulesets can enforce both branch roles with current GitHub plan, real approval/decide workflow compatibility, recovery when an approval is pending across cutover, rollback after a protected proposal revision changes.
- **Related:** mctl-gitops#2931, #2543, #2935, mctlhq/.github#351, and `docs/runbooks/proposal-approval-content-digest.md`.

## Revision 4 requirements: releases, CI, autonomy

- R25. THE SYSTEM SHALL record state writes with a bounded, measured latency, and SHALL NOT make an operational state write wait on the merge queue, on a repository-wide mutex, or on another agent's unrelated write.
- R26. Conflict handling SHALL be scoped per proposal; one proposal's retries SHALL NOT delay another's.
- R27. A crashed writer's claim SHALL be released after a bounded time with an auditable record.
- R28. A slow queue SHALL NOT strand a release permanently: a bump that exceeds its wait SHALL remain resumable without a new tag (related: #2837).
- R29. THE SYSTEM SHALL measure Agent Blocked Time (p50, p95, total hours, by cause) with coverage published next to every value; an unreadable or expired source is `unknown`, never zero.
- R30. Any change to image-bump routing SHALL keep the release ledger gate, the required checks and the `main-protection` ruleset at least as strict, and SHALL have its own owner GO.
- R31. Cancellation of superseded runs SHALL NOT cancel a run of the live merge group and SHALL NOT let a skipped or cancelled required check count as success. An unreadable queue ref means "do nothing". No design is accepted before it is proven in an isolated sandbox, including a deliberate mutation that shows the fail-open case. Automation SHALL NOT force-cancel a merge-group run, SHALL require both a proven-absent queue ref and a SHA not already on `main` before cancelling, and every required aggregate check SHALL keep `if: always()`.
- R32. A revised proposal whose DevLoop has completed SHALL have an explicit, supported way to obtain a new digest-bound human grant, or the gap SHALL stay recorded as a blocker for GO_IMPLEMENT of this proposal.

## Acceptance criteria and KPIs — staged targets approved by the owner on 2026-11-30

Evaluated only after at least 50 queue merges; a partial read means "not evaluated", never a pass or zero. Report pushes per class and the number of merges. Stage 1 = agent state off this repository. End state = preview bumps also stop invalidating the queue.

| # | Approved criterion | Baseline (7 days, 146 merges) | Stage 1 | End state |
|---|---|---|---|---|
| K1 | enqueue-to-merge p95, min | 130.6 | <=60 | <=30 |
| K2 | merge-group rebuilds per 7 days (mean per merge) | 185 (1.27) | about 112 (0.77) | about 31 (0.21) |
| K3 | superseded merge-group job-minutes per merge | 27.4 | <=17 | <=5 |
| K4 | current required checks cancelled by automation | not applicable today | 0 | 0 |
| K5 | manual queue interventions | not measured | measure first | measure first, no target yet |

K2 targets come from a static counterfactual (`design.md` section 7); compare the per-merge value when the merge count differs from the baseline. There is no generic "-80%" target: that reduction is reachable only when **both** agent state and preview bumps are removed.

Note on K1: the baseline p95 is dominated by the start of the window (137 min for entries added before 2026-11-24T06:00Z, n=65; 41 min after, n=81). Report both windows with every evaluation so that earlier changes are not mistaken for the effect of this work.

Informational, not approved targets: enqueue-to-merge p50 11.9 min; merges with at least one rebuild 28.8%; PR blocked time in queue p95 113.6 min (proxy); agent-state pushes 117 (R1 requires 0 after cutover). No security gate may be weakened (R30).

## Open owner decisions

1. The recorded monitor thresholds (3 rebuilds, 15 minutes) would have alerted on routine merges on 2026-11-29 (4 to 7 builds, 16 to 24.5 minutes). They stay as recorded until the owner changes them.
2. Whether the preview-bump coalescing slice gets its own GO before the state migration.
