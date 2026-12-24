# Spike: ChatGPT Voice -> Cloudflare MCP Portal -> existing Codex orchestrator on the Mac mini

## Context

Issue mctlhq/mctl-claude-remote#188 asks for a research and design spike, not an
implementation. The question is whether the owner can use ChatGPT Voice, through the
existing Cloudflare MCP Portal (`mcp.mctl.ai`), to do five things with the existing
Codex orchestrator thread on the Mac mini: submit work, continue the conversation,
observe progress and results, answer or see pending operator questions, and cancel an
authorized turn. The plan must reuse the existing mctl-bridge (`plugin/mctl-bridge/`)
and the Codex app-server control-socket client (`src/appserver.ts`, `src/codexctl.ts`,
`src/waker.ts`). It must not build a second orchestration stack.

The value is hands-free supervision of the orchestrator, for example asking Codex to
prototype cross-upstream MCP Apps / A2UI composition. The risk is high. The orchestrator
runs with Full access under the operator's uid (issue #150, open). It can therefore
reach the Codex control socket, the GitHub App key, `slot.sh` and `sudo` to the slot
users. A new Internet-reachable write path into that thread would widen every one of
those exposures. The spike therefore has three outputs:
1. Evidence: the AS-IS inventory.
2. A reuse-first decision (ADR) and a threat model.
3. A staged PoC plan. Stage A is read-only. Stage B is write-capable and is gated on
   separate owner authorization and on #150.

The spike also produces a set of follow-up issues. The spike itself changes nothing in
production.

## User stories

- AS the owner I WANT to ask ChatGPT Voice "what is the orchestrator doing" and hear
  the thread status, the latest redacted result and any pending operator question SO
  THAT I can supervise without a laptop.
- AS the owner I WANT to start a harmless task, or send a follow-up, into the exact
  existing orchestrator thread from Voice SO THAT I can continue a conversation hands-free.
- AS the owner I WANT to interrupt a running turn that I authorized SO THAT a mistaken
  instruction can be stopped.
- AS the platform operator I WANT the Voice path to be read-only by default, scoped by
  OAuth, audited and unable to approve anything SO THAT prompt injection or a replayed
  request cannot cause merges, deploys, slot actions or cross-slot disclosure.
- AS a reviewer I WANT an evidence table that separates code, runtime, docs and unknown
  SO THAT the recommendation is grounded and nothing unverified is claimed as working.

## Acceptance criteria (EARS)

Deliverables of the spike:

- WHEN the spike completes THE SYSTEM SHALL provide a design document in the repository
  (`docs/voice-orchestrator-spike-188.md`). The document SHALL contain:
  - AS-IS and TO-BE sequence diagrams;
  - an evidence table in which each fact is labelled `code`, `runtime`, `docs` or
    `unknown`, with commit SHAs and paths;
  - a gap analysis;
  - an ADR recommendation;
  - a threat model;
  - a staged PoC plan;
  - follow-up issues with GO/NO-GO criteria.
- WHEN a runtime fact about the Mac mini is stated THE SYSTEM SHALL cite the read-only
  command and its output. If the fact could not be observed, the document SHALL label it
  `unverified`. A fact that could not be observed SHALL never be recorded as absent.
- WHEN the Codex app-server operations are listed THE SYSTEM SHALL record the installed
  Codex version on the mini. It SHALL record whether each method (`thread/list`,
  `thread/read`, `thread/turns/list`, `turn/start`, `turn/interrupt` and any steer
  method) is supported, according to that version's schema or live probe.

Contract of the proposed adapter (validated on paper; implemented only in follow-ups):

- WHEN a read tool (`orch_status`, `orch_log`, `orch_questions`, `bridge_sessions`,
  `bridge_tasks`) is called THE SYSTEM SHALL answer from the existing primitives:
  - `CodexThread.status`, `CodexThread.log` and `CodexThread.questions` in `src/codexctl.ts`;
  - `mctl-bridge sessions`, `tasks` and `status` in `src/cli.ts`.

  Text SHALL pass through `redact()` from `src/codexctl.ts`, and output SHALL be bounded
  in size.
- IF a read primitive fails or returns an unreadable answer THEN THE SYSTEM SHALL
  return an error or `unknown`. It SHALL never return an empty list or "idle". This
  follows the existing `Unreadable` contract.
- WHEN a write tool (`orch_say`) is called THE SYSTEM SHALL do the following:
  - Refuse unless the token carries the write scope and the request names the
    configured orchestrator thread id exactly.
  - Refuse unless the thread is in a state that `acceptsTurn()` accepts (idle or
    systemError).
  - Record the intent before `turn/start`.
  - Use a caller-supplied idempotency key as `clientUserMessageId`.
  - Never retry a lost start, and settle a lost start from thread history, exactly as
    `src/waker.ts` does.
- WHILE a turn is running THE SYSTEM SHALL refuse a new `orch_say` with `thread_busy`.
  It SHALL NOT join the running turn.
- WHEN `orch_interrupt` is called THE SYSTEM SHALL interrupt only the turn id it was
  given. The turn must belong to the configured thread and must have been started
  through the adapter or be the currently running turn. The tool is available only if
  `turn/interrupt` is verified on the installed Codex version.
- THE SYSTEM SHALL NOT send model, effort, approval-policy or sandbox fields on
  `turn/start`. The same rule already applies in `src/codexctl.ts`.
- THE SYSTEM SHALL NOT expose any tool that answers a Codex approval request, a slot
  permission prompt, `mctl-bridge reply`, `resolve`, `steer`, `mctl-publish`, `slot.sh`,
  a shell, or file access. Spoken or typed chat text SHALL never count as approval.
- WHILE issue #150 is unresolved THE SYSTEM SHALL keep every write tool disabled,
  both in the portal mapping (`default_disabled = true`, no write tool enabled) and in
  the adapter configuration.
- IF the same idempotency key arrives again THEN THE SYSTEM SHALL return the recorded
  outcome. It SHALL NOT start a second turn.
- IF a request lacks a valid Cloudflare Access JWT for the adapter's application `aud`
  THEN THE SYSTEM SHALL refuse it before any socket or Valkey call.
- WHEN any tool is called THE SYSTEM SHALL write an audit record containing:
  - the principal (Access JWT `sub`/email), the tool, the scope, the thread id and the
    turn id;
  - the idempotency key, the outcome and the time.

  The record SHALL NOT contain request or response text beyond hashes.
- THE SYSTEM SHALL keep the connection outbound-only from the Mac mini, via
  `cloudflared`. It SHALL NOT expose the control socket, Valkey or a shell to the
  Internet.

PoC plan:

- WHEN Stage A runs THE SYSTEM SHALL report pass, fail or blocked for each test,
  including whether ChatGPT Voice can call Portal tools at all.
- IF runtime access, Voice tool calling, or owner authorization for Stage B is
  unavailable THEN THE SYSTEM SHALL record the exact missing prerequisite. It SHALL NOT
  report success.

## Out of scope

- Any production change during the spike: no deploy, no new tunnel, no Portal upstream
  registration, no credential changes, no restart of live slots, the waker or the Codex
  daemon, and no implementer dispatch.
- Changing the orchestrator's privilege model. That is #150.
- Changing slot isolation (#106, #108) or the handoff and publication flow (#127).
- Direct Voice access to Claude slots. Voice talks only to the orchestrator thread and
  reads bridge state.
- Answering Codex approval requests or slot permission prompts from Voice.
- Building the MCP Apps / A2UI composition UI from the motivating use case.
- A new gateway or ingress other than the existing Cloudflare Portal.

## Open questions

- Can ChatGPT Voice (mobile and desktop) call tools from a custom MCP connector at all?
  Can it reach `mcp.mctl.ai` specifically? Is the ChatGPT client allowed by the
  portal's Access application? The answer is not in the repo. Voice is an
  optional check and does not gate the text path (owner decision, 2026-12-11).
- Does the installed Codex version (gates were measured on 0.163.0) support
  `turn/interrupt`, and with which parameters? Nothing in `src/appserver.ts` or
  `src/codexctl.ts` uses it today.
- Is native Codex remote control (`codex app-server daemon enable-remote-control`,
  documented in `docs/chatgpt-orchestrator-bridge.md` Gate 1) invocable from ChatGPT
  Voice? Assume no until it is demonstrated.
- Which hostname should the adapter use? `orch.mctl.ai` is a placeholder; it is not
  deployed and not decided. Should the tunnel be a new `cloudflared` connector on the
  mini, or reuse an existing one (`com.mctl.events-tunnel` is client-side
  `cloudflared access tcp`, not a connector)?
- How should read and write separation map to OAuth scopes when Access is the
  authorization server? Options are separate Access applications or hostnames per
  scope, or one application plus an adapter-side allowlist keyed by principal.
- Is the mini's runtime state (deployed bridge version, Codex version, which launchd
  agents are loaded) as described in the repo? The investigator had no mini access, so
  all of it is unverified.

## Owner amendment — 2026-12-06: P0 direct MCP bridge, read-first

This section supersedes conflicting earlier Portal-only, Voice-first and implementation wording. Refs mctlhq/mctl-claude-remote#188/#150, mctlhq/.github#236/#453 and manual handoff blocker mctlhq/mctl-gitops#3285. This grant authorizes research/report and a bounded design packet only; the packet is a committed file, see "Owner decision — 2026-12-11" below. A0 is source and authorized local read-only inventory; A1 is a separately reviewed read-only MCP adapter PoC; B is a separately reviewed write-capable PoC, HOLD until #150 enforced isolation and independent negative-control evidence plus explicit owner GO. No adapter code, new endpoint, connector registration, credentials, tunnel, Mac mini configuration, deployment, live write or new task execution on the Mac mini under this grant. No restart or second orchestrator. Voice failure blocks Voice only, not text ChatGPT. Normal independent review and digest-bound owner approval remain mandatory.
### Revised acceptance
- Ordinary ChatGPT native MCP first; compare direct CIMD-first ingress through existing MCTL authentication and outbound connectivity with Portal and native remote control. Do not assume either route is deployed or supported. Voice is an independent compatibility row.
- A1 candidate tools: get_task_status(task_id), get_task_result(task_id), optional bounded configured-orchestrator status. Synthetic or expressly authorized metadata and orchestrator-produced bounded/redacted result only. No arbitrary thread/history, logs, raw slot messages, credentials or files. Server-side owner/tenant/task binding, scope and revocation on every call; missing/failed source gives typed unknown/unavailable, not idle/completed. Mutating tools absent or denied at both admission and mini boundary.
- B candidate tools: submit_task(goal, constraints, client_request_id), continue_task(task_id, instruction, client_request_id) plus reads. Durable server-assigned task ID binds principal, tenant, configured thread, turn and attempt. Distinguish accepted/queued/running/completed/failed/unknown; durable bounded result after disconnect and restart. Same-task follow-up. Cancellation and operator questions deferred until ownership and installed protocol proven. No approval response or direct slot scheduling. Pull MVP sufficient; no assumed in-chat push.
- One active task; common single-writer admission across CLI, waker, adapter and native/manual paths. acceptsTurn is not atomic with turn/start; clientUserMessageId does not deduplicate. Journal intent before dispatch, key the idempotency record by tenant, principal and client_request_id, and store the canonical payload digest in it; compare the digest before dispatch and reject reuse of the key with a different payload. Ambiguous admission UNKNOWN, reconcile read-only, no automatic retry of possibly accepted start. Competing writers outside arbitration are a write-path blocker. No weakening #150 or desktop/mobile safety.
- Verify issuer/audience/client metadata/discovery, PKCE where relevant, scope and revocation before broker/mini access. CIMD is not execution authorization. Outbound-only mini; no public control socket/Valkey/SSH. No shared operator credentials.
- A0 delivers revised design and actual authorized local evidence or UNKNOWN. A1 must later prove real ordinary ChatGPT read with isolation; B must later prove harmless submit/status/result/follow-up round trip. Neither PoC is authorized to execute here; the A0 report is.

## Owner decision — 2026-12-11: text first, one committed report

This section supersedes conflicting wording above, including in the 2026-12-06 amendment.

- **Text ChatGPT first.** Check ordinary text ChatGPT over a direct MCP connection
  first. Voice is a separate, optional check. This reverses the owner's clarification of
  2026-12-02 in mctlhq/mctl-claude-remote#188, which named the Voice → Codex → Claude A/B
  → Voice loop as the primary MVP outcome. A missing, failed or unrun Voice check does
  not block or fail the text path.
- **The A0 deliverable is a file, and committing it is authorized.** When the report is
  missing or incomplete, A0 is done by one docs-only pull request in `mctlhq/mctl-claude-remote` that writes
  `docs/voice-orchestrator-spike-188.md`. Creating the branch, committing that file and
  opening the pull request are the approved work, not an implementation step.
  No other file is covered. If the report on `main` already satisfies every A0 task,
  A0 is done without a pull request: the checked commit and the result are recorded on
  the issue.
- **One report for two issues.** The same file also covers the research scope of
  mctlhq/mctl-claude-remote#150 that the owner approved on 2026-12-09. This does not
  change the status of the #150 proposal.
- **Unchanged.** No code, no write access, no Full access. A1 and B each need their own
  review and owner GO, and B also waits for enforced and independently verified #150
  isolation.
