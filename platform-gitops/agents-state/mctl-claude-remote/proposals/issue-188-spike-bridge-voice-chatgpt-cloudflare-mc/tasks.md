# Tasks: issue-188-spike-bridge-voice-chatgpt-cloudflare-mc

All tasks produce documentation in `docs/voice-orchestrator-spike-188.md` and draft
follow-up issues. No task changes production, credentials, slots, the waker, the Codex
daemon, the Portal or gitops.

- [ ] 1. Phase 0 code and docs inventory. Record:
  - the repo SHA;
  - the paths and symbols of `src/appserver.ts`, `src/codexctl.ts`, `src/waker.ts`,
    `src/cli.ts`, `src/bridge.lua`, `ops/orchestrator-AGENTS.md`, the `ops/*.plist`
    files, `ops/codex-remote-guard.sh` and `docs/chatgpt-orchestrator-bridge.md`;
  - the Codex methods currently used and the gaps, including that no code uses
    `turn/interrupt`.

  DoD: an evidence table in which every row is labelled code, docs, runtime or unknown.
- [ ] 2. Runtime inventory on the Mac mini, read-only, with the owner's access. Record:
  - `codex --version`;
  - the generated app-server schema, or a probe for `turn/interrupt` and any steer
    method;
  - `launchctl list | grep mctl`;
  - the deployed bridge commit (`~/mctl-bridge`);
  - control socket ownership and mode;
  - the `com.mctl.events-tunnel` state.

  Send no `turn/start`, run no restarts. DoD: each fact is cited with its command, or
  marked `unverified` with the missing prerequisite.
- [ ] 3. Related-issue review (#107, #108, #127, #130, #150). DoD: an overlap and
  dependency table; #150 is named as the gate for write tools.
- [ ] 4. Portal inventory (depends on 1). From mctl-gitops `infrastructure/cloudflare/portal/`
  and `account/argocd-mcp.tf` / `events-tunnel.tf`, describe how an eighth upstream
  would be registered:
  - Access with managed OAuth, ZITADEL `access` role, portal-only DCR;
  - a new outbound tunnel connector on the mini;
  - `default_disabled = true`.

  DoD: the exact resources that a follow-up would add, without editing gitops.
- [ ] 5. Option comparison and ADR (depends on 1-4). Compare Option 1 (thin adapter
  over `CodexThread` and the bridge read CLI), Option 2 (Codex app-server broker) and
  Option 3 (native remote control) on:
  - reuse, topology, failure modes, maintenance, latency and security.

  DoD: an ADR recommending Option 1, or a documented hard blocker.
- [ ] 6. Tool contract (depends on 5). For each candidate tool, document:
  - the scope and the mapped primitive;
  - the IDs (thread, turn, clientUserMessageId as idempotency key, bridge task and
    attempt ids);
  - the admission rule (`acceptsTurn`), timeouts, reconnect behaviour and the audit
    fields.

  DoD: the table in design.md, refined with the runtime evidence from task 2.
- [ ] 7. AS-IS and TO-BE sequence diagrams (depends on 5). DoD: Mermaid diagrams for
  the waker wake, `mctl-codex say`, Voice read and Voice write, including the lost-reply
  branch.
- [ ] 8. Threat model (depends on 6). DoD: every threat listed in the issue has a
  mitigation and a named residual risk.
- [ ] 9. Stage A PoC: read-only (depends on 2, 8). Run only what needs no production
  change:
  - (a) Does ChatGPT Voice, on mobile and desktop, invoke a tool of an existing Portal
    upstream (for example a read tool of `projects` or `api`) through `mcp.mctl.ai`?
  - (b) Local run of `mctl-codex status`, `log` and `questions` on the mini.

  DoD: pass, fail or blocked for each test, with evidence. A Voice failure is recorded
  for Voice only and does not affect the text path (owner decision, 2026-12-11).
- [ ] 10. Stage B plan: write path (depends on 8, 9). Write the plan only, and execute
  nothing without separate owner authorization and #150 closed. The plan covers:
  - a harmless sandbox turn into the exact thread;
  - observing its result;
  - a follow-up;
  - an interrupt;
  - a pending-approval observation;
  - negative tests: a foreign thread id, a missing write scope, a replayed idempotency
    key, a busy thread, an approval attempt through chat text.

  DoD: the test plan with expected outcomes, and its status recorded as `blocked` with
  the reasons.
- [ ] 11. Follow-up issues (depends on 5-10). DoD: drafted issues, each with its scope,
  dependencies and GO/NO-GO criteria:
  - (i) `mctl-orch-mcp` read-only adapter;
  - (ii) tunnel, Access app and portal upstream in mctl-gitops;
  - (iii) `CodexThread.interrupt` behind a version probe;
  - (iv) write tools, gated on #150.

## Tests

- [ ] T1. The document's evidence table has no runtime claim without a command citation
  or an `unverified` label. Check this in review.
- [ ] T2. Every candidate tool maps to an existing symbol (`CodexThread.status/log/questions/say`,
  `mctl-bridge sessions/tasks/status`) or is marked as a gap (`turn/interrupt`).
- [ ] T3. Stage A Voice tool-call test is executed, or recorded as blocked with the
  missing prerequisite.
- [ ] T4. The Stage B negative tests are defined: cross-thread, unscoped write, replay,
  busy thread, approval via chat. Each has an expected refusal.
- [ ] T5. `git diff` of the spike PR touches only `docs/`. There are no changes under
  `plugin/`, `ops/` or gitops.

## Rollback

The spike adds only a document. Roll back by reverting the docs PR. No runtime, gitops,
Portal or credential state is changed, so there is nothing else to undo. If Stage A
used a temporary ChatGPT connector on the owner's account, remove that connector.

## Owner amendment — 2026-12-06: P0 direct MCP bridge, read-first

This section supersedes conflicting earlier Portal-only, Voice-first and implementation wording. Refs mctlhq/mctl-claude-remote#188/#150, mctlhq/.github#236/#453 and manual handoff blocker mctlhq/mctl-gitops#3285. This grant authorizes research/report and a bounded design packet only; the packet is a committed file, see "Owner decision — 2026-12-11" below. A0 is source and authorized local read-only inventory; A1 is a separately reviewed read-only MCP adapter PoC; B is a separately reviewed write-capable PoC, HOLD until #150 enforced isolation and independent negative-control evidence plus explicit owner GO. No adapter code, new endpoint, connector registration, credentials, tunnel, Mac mini configuration, deployment, live write or new task execution on the Mac mini under this grant. No restart or second orchestrator. Voice failure blocks Voice only, not text ChatGPT. Normal independent review and digest-bound owner approval remain mandatory.
### Superseding research-only task order

An approval of this proposal authorizes every A0 task below. Each has one output: its section of
`docs/voice-orchestrator-spike-188.md` in `mctlhq/mctl-claude-remote`, committed through a
docs-only pull request. "Research only" limits what the pull request may contain. It is
not a reason to decline the task.

- [ ] A0.1 Re-pin current repo; audit appserver/codexctl/waker/store/bridge/publisher and #150. Gather authorized read-only Mac mini evidence via local operator/Codex if available; distinguish code/config/runtime/UNKNOWN. No secret contents, turns or restarts. DoD: dated sanitized evidence.
- [ ] A0.2 Compare direct native MCP/CIMD-first existing MCTL ingress/outbound broker vs Portal and native remote control. Verify auth/resource/audience, compatibility, boundaries and reuse. DoD: one ADR; no provisioning. Voice failure does not block text.
- [ ] A0.3 Define A1 read-only status/result contract, owner/thread/task binding, typed errors, current grants/revocation, bounded report, no generic logs/cross-slot disclosure, retention/audit/test plan. DoD: separate A1 review packet, no adapter implementation or connector trial.
- [ ] A0.4 Define B durable task/turn correlation, common single-writer arbitration, fencing, atomic idempotency/digest checks, busy/unknown recovery, follow-up. Planned negatives: competing waker/manual/remote writer, duplicate/different digest, stale lease, lost reply, restart, foreign task, revoked scope, injection, approval refusal, no credentials. Cancel deferred unless exact version/ownership proven. B HOLD until #150 enforcement evidence and separate GO.
- [ ] A0.5 Consolidate original tasks 1–8,10–11 as design only; task 9/T3 NOT_RUN unless existing authorized read-only evidence is available. T1/T2/T5 document checks allowed. Deliver the report file, dependencies/effort and smallest separately gated A1/B follow-ups. Draft the follow-up issues inside the report; do not file them, and no automatic intake, implementation or deployment.

Future A1 proof: real ChatGPT authorized status/result, cross-principal/thread and revoked-scope negatives, no writes, unavailable mini UNKNOWN, reconnect. Future B proof: after #150 and separate approval, harmless submit/status/result/follow-up, restart and concurrency/replay/approval negatives; no auto retry. Voice separate. No production enablement without separate deployment gate.

## Owner decision — 2026-12-11: text first, one committed report

The full wording is in `requirements.md`. For whoever executes these tasks:

- [ ] A0.6 Open one docs-only pull request in `mctlhq/mctl-claude-remote` that writes
  `docs/voice-orchestrator-spike-188.md` and covers A0.1–A0.5 here and A0.1–A0.5 of the
  #150 proposal. Committing that file is authorized. If the file is already on `main`,
  check it against these tasks and change only what is missing. If nothing is missing,
  A0.6 is done without a pull request: record the checked commit and the result of the
  check on the issue. If `main`, the report or the #150 checklist could not be read in
  full, the result is `unknown`, A0.6 stays open, and no pull request is opened or
  skipped on that basis. DoD: the pull request, if one is needed,
  changes only `docs/voice-orchestrator-spike-188.md`; every fact that was not observed is marked `unknown`;
  text ChatGPT is the first path in the test plan and Voice is a separate optional row.
- Missing Mac mini access, a missing ChatGPT connector or an unrun Voice check is
  recorded in the report as `unknown` or `NOT_RUN`. None of them is a blocker for A0.
- Not authorized by this approval: code, scripts, write access, Full access, A1, B, and
  anything in the original tasks beyond its section of the report.
