# Tasks: issue-2931 — revision 4 (research and design GO; sandbox GO; implementation gated)

**State:** all tasks are proposed, not authorized to execute by this document. `GO_RESEARCH / DESIGN` permits evidence and amendment; `GO_IMPLEMENT`, `GO_MERGE`, production credential/repository changes and a live cutover require separate owner decisions. Same issue and proposal, no duplicate.

## Stage 0 — evidence and architecture gates

- [ ] 0.1. Snapshot code/CI/ruleset and pin revision SHAs of `mctl-gitops`, `mctl-agents`, `mctl-api`. Confirm #2931 evidence, queue rebuilds, duration histograms, GitHub-hosted job saturation and relationship to #2935. DoD: source-pinned evidence matrix with observed vs inferred claims.
- [ ] 0.2. Complete exhaustive state-reader/writer inventory using code search and runtime configuration starting from the seed list in `design.md` (agent CWFTs, incident CronWorkflow, lifecycle bootstrap, CODEOWNERS, auto-merge, validators, runbooks), `mctl-api` reader/decide/MCP handlers and `mctl-agents` Temporal activities/CLI. DoD: path+line+owner, legacy contract, target contract, test for every consumer; unknown blocks implementation.
- [ ] 0.3. Verify new repo `specs`/`runtime` protection topology in isolated canary against actual GitHub plan, rulesets and App/deploy-key identity. DoD: negative push test to `mctl-gitops/main` and protected `specs` using state-writer identity; credential privilege diff linked to #2543; choose equivalent secure architecture if test fails.
- [ ] 0.4. Define versioned locator, proposal identity, immutable review ref, content digest and grant/transition schemas, plus an epoch and replay policy. DoD: explicit schemas, compatibility matrix, digest/test vectors, deny paths for missing/stale grant and denied implementer.
- [ ] 0.5. Build a no-mutation migration runbook with snapshot/backfill, parity, active DevLoops, pending decide grants, CAS conflict behavior, rollback and GO_CUTOVER checklist. DoD: signed-off safety criteria and fail-closed boundary cases; no assumed auto-approval.

- [ ] 0.6. **P1-1 grant/commit gap:** map `mctl-api/internal/api/handlers_write.go` spend-before-submit and CWFT approve Git commit, then publish a versioned durable `ApprovalTransition` schema with `issued → spent_pending_submission → submitted → state_committed → reconciled` and `unknown/quarantined`; test failure/replay at every boundary. DoD: authoritative mctl-api ledger/Temporal/Git reconciliation and recovery rule, not a presumed cross-store transaction.
- [ ] 0.7. **P1-2 legacy matrix:** count `incident-*` auto-accepted, anonymous, verified, in-flight and terminal proposals; source-pin `orchestrator/proposal_state.py execution_authorization`. DoD: every old accepted-but-unauthorized shape stays quarantined and cannot launch implementation.
- [ ] 0.8. **P1-3 confidentiality and permission topology:** classify `human-input/request.json`, inbox and incident artifacts and determine whether effective private-repo protected-branch controls exist on the organization's actual GitHub plan. DoD: choose tested protected-ref, mediated writer or separate authority-repository design; no public data migration by convenience.
- [ ] 0.9. **P2 source compatibility:** include `mctl-api GitReader.ListHumanInputRequests`, `handlers_human_input.go`, Temporal `human_input.py`, and proposed ADR 025 `gitops_commit` receipt contract in migration inventory. DoD: zero false-empty human input, explicit legacy receipt versioning without claiming the unwired gate is live.
- [ ] 0.10. **P2 monitor feasibility:** capture a read-only live API fixture, minimal token scopes, pagination and authentic merge-group progression/invalidation evidence, plus one delivered canary alert and false-positive check. DoD: 3x rebuild / 15-minute no-progress thresholds can be evaluated from durable observable facts; otherwise monitor architecture remains unknown.

## Stage 1 — separately authorized implementation slices

- [ ] 1.1. New repo provisioning and permissions: owner-approved state repo, protected spec-review path and runtime-only bot identity; provision secret delivery and audit. DoD: scope assertions and deny tests, no access to GitOps main. Depends: 0.3, 0.8, separate owner GO.
- [ ] 1.2. Reviewable spec candidate path: investigator-generated `requirements.md` / `design.md` / `tasks.md` / `proposed-content.md`, immutable revisions and reviewed PR amendment flow. DoD: unreviewed spec cannot be consumed as executable; re-amendment revokes old grants. Depends: 0.4, 1.1.
- [ ] 1.3. Durable runtime store and CAS writer with an epoch-fenced approval command journal and reconcile worker (if authorized): status/attempts/human-input/inbox, idempotent transition journal, bounded conflict/retry handling and no implicit GitOps fallback. DoD: concurrency + race tests, permanent error surfaced. Depends: 0.4, 1.1.
- [ ] 1.4. Redirect every producer (all agent CWFT writers, the incident producer and any found in 0.2) to versioned locator and branch-scoped writer. DoD: isolated harness proves producer identity, status idempotency and no GitOps main commit. Depends: 0.2, 1.3.
- [ ] 1.5. Redirect every consumer (Temporal `gitops_state.py`, other proposal/PR activities, mctl-api reader and decide, CLI, API/MCP documentation and validators) with shadow comparison flag. DoD: parity and approval freshness tests; no reader silently uses wrong repo or ref. Depends: 1.2–1.4.
- [ ] 1.6. Rebind approval digest and human authority to immutable spec commit + target state record only after implementing the 0.6 grant-intent/submit/commit/reconcile protocol, with no uncertain grants starting work. DoD: existing 4-file digest vectors match across implementations; stale/missing/anonymous/moved grant blocked, MFA decide binding proven, no duplicate implementation. Depends: 1.2–1.5.
- [ ] 1.7. Implement read-only Merge Queue + hosted-runner watcher with causal evidence, 3+ rebuild threshold, 15-min no-progress, bot push invalidation, 5-min evaluation, deduplicated delivered alert and monitoring-degraded signal. DoD: live-read API schema/scope fixture, tests and an operator route; no write secrets. Depends: 0.1, 0.3, 0.10.
- [ ] 1.8. Add new repository's validators and GitOps CI audit guard; coordinate related `mctl-gitops#2935` stale push-run cancellation without reimplementing its changes here. DoD: CI proves approval records, allowed paths, reader contract, forbidden direct GitOps pushes, bounded hosted-runner demand. Depends: 0.2, 1.1.

## Stage 2 — controlled migration (requires owner GO_CUTOVER)

- [ ] 2.1. Backfill and compare file manifests, content digests, status histories and in-flight grants at pinned SHA. DoD: zero unexplained mismatches and checkpoint usable for recovery. Depends: 1.1–1.6.
- [ ] 2.2. Enable shadow reads, test synthetic concurrent writes/approvals, observe parity and telemetry; keep prod writers unchanged. DoD: explicit freshness and replay metrics, recovery exercise. Depends: 2.1.
- [ ] 2.3. Operator-approved writer cutover after controlled quiesce/drain, final snapshot, lease/epoch switch, revocation of old writing path and versioned locator activation. DoD: no lost/duplicated statuses, old approval links fail closed or resolve explicitly, zero direct bot agent-state commits to GitOps main. Depends: 2.2 and explicit owner GO_CUTOVER.
- [ ] 2.4. Post-cutover pressure test + negative authorization test and queue-runner metrics. DoD: representative DevLoop burst leaves Merge Queue progressing, canceled stale jobs don't exhaust shared slots; monitoring and recovery alerts delivered. Depends: 2.3.
- [ ] 2.5. Remove the agent templates' mounts of the shared `mctl-gitops-deploy-key` and retire unused GitOps validators only after equivalent new guards are proven. The key and the `DeployKey` bypass are **not** revoked here (non-agent writers depend on them; owned by #2543). DoD: credential-holder ledger shrunk by the agent rows, platform operations verified, no dangling writers. Depends: 1.8, 2.4.

## Tests and release gates

- [ ] T1. Static contract tests: all producers/consumers use versioned locator; no active `git push origin HEAD:main` in agent-state workflows; no code path allows implicit legacy production fallback.
- [ ] T2. Digest and authority vectors: legacy auto-accepted `incident-*` must remain quarantined; accepted+named approver without matching grant must fail; missing control / falsey `requires_human_approval` is NOT an execution authorization. Plus absent vs empty proposal files; byte-exact content digest; amend-after-grant; old SHAs; wrong proposal; missing approver; concurrent duplicate signal; accepted-noop only for exact authorized repeat.
- [ ] T3. CAS/migration and grant saga: crash before/after grant spend, submit-before-ack, submit failed, `runtime` CAS conflict, status committed-before-ack, duplicate approval, corrupt epoch, reconcile ledger lost, and rollback while approval pending. Include simultaneous writer conflict, rebase, status transition race, retry exhaustion, network 403/404/429/5xx, partial backfill, schema/version skew, delayed old-writer replay.
- [ ] T4. Permission and confidentiality proof: state repo visibility and private effective rulesets validated; `human-input`/incident/inbox payloads classified and not published; state writer cannot push `mctl-gitops/main` or `mctl-agents-state:specs`; each consumer's read identity is tested for what it must not read (R23); CODEOWNERS and auto-merge protections have working equivalents; bot cannot force-push or remove protection; CI and audit reject forged approval.
- [ ] T5. Monitor unit and source-pinned API fixture: assert real field names, pagination, scopes and attribution confidence; test delivered notification and missed-schedule alarm. Cover empty, healthy but slow queue, 3 rebuilds, 15-min no progress, invalidating bot commit, missing SHAs, API pagination/outage/rate limiting, delayed scheduled job, actionable alert attribution and recovery.
- [ ] T6. Hosted-runner and queue integration: synthetic high-volume agent writes, `validate` push-run cancellation behavior (#2935), steady queue progress and no org-wide job starvation.
- [ ] T7. Controlled cutover + rollback drill: migration-epoch-aware `ListHumanInputRequests` returns unknown, NOT empty, if old data path disappears; ADR 025 receipt migration is versioned; source/target parity, active approval, pending decide link, amended proposal, consumed grant, in-flight implementation, partial cutover; no unapproved work and no unsafe direct GitOps fallback.

## Revision 4 research slices (no production change)

- [x] 0.11. Seven-day push audit, queue baseline and merge-queue side of Agent Blocked Time (`design.md` 7-8). Scripts are not committed; the recomputation sources are listed in section 7.
- [x] 0.12. Rank image-bump options and analyze cancellation designs (`design.md` 9-10).
- [x] 0.13. Sandbox experiments in `mctl-labs` (done 2026-11-30, `design.md` 10); record run ids, SHAs, outcomes and job-minutes; then disable Actions and archive. DoD: each design marked safe, unsafe or unknown with evidence, including the fail-open mutation.
- [x] 0.14. Staged KPIs K1-K5 approved by the owner on 2026-11-30; set a K5 target only after it is measured.
- [ ] 0.15. DevLoop-side blocked-time backfill from existing ledgers; unknown reported with coverage.
- [ ] 0.16. Resolve the completed-DevLoop gap (`design.md` 11) before any GO_IMPLEMENT of this proposal. Owned under mctlhq/.github#437.
- [ ] S1. Quick win, **separate GO**: coalesce preview bumps in `mctl-telegram`. DoD: one commit for the shared image, fail-closed guards kept, K2 and push counts measured before and after.
- [ ] T8. Cancellation safety: live group never cancelled, unreadable ref means no action, a SHA already on `main` is never cancelled, no force-cancel, skipped required check never counts as success.
- [ ] T9. Autonomy: bounded state-write latency under a synthetic burst; one proposal's conflicts do not delay another; crashed claim released.

## Document revision and independent review (this authorization only)

- [x] D1. Reframe the three documents around the separate-repository option plus monitoring (revisions 2-3).
- [x] D2. Docs-only commits in PR #2936. No `.status.yaml` edit, no approval, no implementer, no queue bypass.
- [x] D3. Independent architecture review of revision 3 (`0525d8e`): `REVISION_4_REQUIRED`, 0 P1, 3 P2, 4 P3.
- [x] D4. Revision 4 addresses those findings: N-P2-1 seed inventory; N-P2-2 R24; N-P2-3 R23 and reader matrix; N-P3-1 and N-P3-2 this section; N-P3-3 durable monitor state; N-P3-4 anchors pinned in `requirements.md`.
- [ ] D5. Independent review of the current revision 4 head, then **separately** owner permission before a docs-only merge through the normal merge queue. Merged docs grant no proposal approval and no implementation.
- [ ] D6. After a docs-only merge recompute the content digest and keep `.status.yaml=proposed`; any GO_IMPLEMENT binds to the reviewed revision and a bounded slice.

## Review evidence

- Revision 2 head `adc6071068a9e371f5a6353c38a240b40e2e2070`: https://github.com/mctlhq/mctl-gitops/pull/2936#issuecomment-7108526448 (3 P1 / 3 P2 / 1 P3).
- Revision 3 head `0525d8e388d88a64d385853304608b25110c5c9a`: Claude architecture review 2026-11-23T18:24Z on the PR (0 P1 / 3 P2 / 4 P3); not an approval.
- **Design acceptance is not GO_IMPLEMENT.** All implementation, cutover and sandbox-follow-up tasks stay unchecked.

## Rollback by phase

- Pre-cutover: stop, leave old writers intact; restore docs via PR and close experimental canary. No permissions expanded.
- Shadow: disable shadow consumers, discard temporary state after verified snapshot; do not touch production approval.
- Post-cutover: **hold writes and implementations**, reconcile status/grants from durable source at a pinned epoch, explicitly reauthorize switch to the verified target. Do not automatically enable bypass writes to GitOps main. If parity or digest cannot be proven, fail closed and obtain new owner decision.
