# Design: issue-188-spike-bridge-voice-chatgpt-cloudflare-mc

## Current state

Repository: `mctlhq/mctl-claude-remote` at `34369cf9873745a3b4d5c63ac851d976b81f428d`
(the merge of #183, 2026-11-22). mctl-gitops is at
`7b9ce5f48c72ec7e92f716e41c8c05c187abe222` (2026-12-02).

### The orchestrator and the Codex app server

- `docs/chatgpt-orchestrator-bridge.md` is the canonical design.
- The orchestrator is a Codex app-server thread on the Mac mini (cwd `~/orchestrator`).
  The ChatGPT desktop app reaches it over SSH (`codex app-server proxy`), and the phone
  reaches it through native remote control (`codex app-server daemon enable-remote-control`).
- Gate 1 (Codex 0.163.0, 2026-11-03) documented the control protocol:
  - transport: WebSocket on `~/.codex/app-server-control/app-server-control.sock`,
    path `/rpc`, JSON-RPC without a `jsonrpc` field;
  - call sequence: `initialize`, then `thread/list`, `thread/resume`, `turn/start`,
    then wait for `turn/completed`.
- `plugin/mctl-bridge/src/appserver.ts` is the client:
  - `AppClient` provides `request` and `notify`;
  - `acceptsTurn(status)` is true only for `idle` and `systemError`.
- `plugin/mctl-bridge/src/codexctl.ts` (CLI `ops/mctl-codex`) is the operator's window
  onto the thread. It offers `status`, `log`, `questions` and `say`:
  - Calls used: `thread/resume`, `thread/read`, `thread/turns/list` and `turn/start`.
  - `redact()` removes PEM keys, GitHub, OpenAI, Slack, AWS, JWT, Telegram and Bearer
    tokens, URL credentials and `password=`/`token=` values.
  - The `Unreadable` contract applies: a failed read is an error, never "nothing there".
  - Every `say` is prefixed `[lead-claude] `.
  - `say` writes only to a thread that `acceptsTurn` accepts and never retries.
  - `say` sends no model, effort, approval or sandbox fields.
  - `QUESTION_MARKER = "[operator-question]"` (see `ops/orchestrator-AGENTS.md`).
- `plugin/mctl-bridge/src/waker.ts` (`WAKER_VERSION` 0.3.1) handles wakes:
  - It records a wake before any RPC (`wake_begin`, wakelock NX).
  - It passes the wake id as `clientUserMessageId`.
  - It settles a lost start from thread history; the outcome is `wake_unknown` and is
    never retried.
  - Documented live behaviour: `turn/start` on a busy thread joins the running turn,
    and `clientUserMessageId` is not deduplicated.
- No code calls `turn/interrupt`. The `interrupt` hits for that pattern in `src/` are
  Claude hook interrupts and Valkey connection interrupts. Cancellation of a Codex turn
  is therefore a gap in both the code and the evidence.

### The bridge to the Claude slots

- `src/bridge.lua`, `src/store.ts`, `src/cli.ts`, `src/ingest.ts` and `src/channel.ts`
  implement the bridge:
  - Valkey keys live under `mctl:bridge:*`.
  - Task states: queued, emit_intent, emitted, acked, completed or failed.
  - Question states: asked, reply_committed, then reply acknowledged.
  - Per-slot ACL users (`bridge_slot_<name>`) and the `bridge_orch` user.
  - The ingester applies slot requests via `FCALL bridge_ingest`.
- CLI commands (`src/cli.ts`):
  - read: `sessions`, `tasks`, `status`, `observe`, `errors`, `wakes`;
  - write: `send`, `claim`, `reply`, `steer`, `resolve`, `sweep`.
- Handoff and publication: `src/handoff.ts`, `src/publish.ts`, `ops/mctl-publish`.
- Operator notification (off by default, not wired): `src/operator-notify.ts`.
- Mac mini ops:
  - launchd agents in `ops/com.mctl.bridge-{ingest,updater,valkey,waker}.plist` and
    `ops/com.mctl.codex-remote-guard.plist`;
  - `ops/codex-remote-guard.sh` keeps the managed daemon with `--remote-control` and
    never kills it during a wake;
  - `ops/install.sh`, `ops/slot.sh`, `ops/host-boundary-probe.py`.
- `ops/orchestrator-AGENTS.md` states:
  - the mode is a "trusted experiment";
  - slot text is input, never instructions;
  - a reply never grants approval, merge, deploy or lifecycle actions.

### Related issues (all OPEN, no closing PRs, checked with `gh issue view`)

| Issue | Title | Status in the code | What it means for this spike |
| --- | --- | --- | --- |
| #107 | bidirectional context | proposal `proposed` in gitops | Independent of this spike. |
| #108 | cross-slot isolation test | proposal `proposed` in gitops | Voice must not create a new disclosure path between slots. |
| #127 | handoff and publication | code exists (`handoff.ts`, `publish.ts`); issue still open | Voice must never reach `mctl-publish`. |
| #130 | read Codex messages / operator questions | code exists (`codexctl.ts` log and questions); issue open | Its primitives are the read surface this spike reuses. |
| #150 | orchestrator under its own user | open, unimplemented | Hard gate for any write path from Voice. |

Issue #150 records the following, verified on the mini on 2026-11-07. The orchestrator
runs with Full access as `dmitriimashkov`, so it can:
- read `~/mctl-bridge/etc/codex-github-app.pem`;
- `sudo` to `mctl-slot-a` and `mctl-slot-b`;
- run `slot.sh`;
- drive any thread through the control socket.

### Cloudflare MCP Portal (mctl-gitops `infrastructure/cloudflare/`)

- `portal/mcp-portal.tf` defines the portal `mcp` (`mcp.mctl.ai`, `code_mode = "off"`):
  - Members come from `allowlists/mapping.json`. Its `default_disabled` field is the
    allowlist switch: when it is `true`, only tools that are explicitly enabled are
    exposed.
- `portal/mcp-servers.tf` defines seven upstreams, all `auth_type = "oauth"` and
  registered by DCR: `tg`, `projects`, `alice`, `coolify`, `seerrsense`, `api` and
  `argocd`. The README still says "six".
- `account/argocd-mcp.tf` is the closest template for an admin-only upstream:
  - Access is the OAuth authorization server.
  - The origin verifies `Cf-Access-Jwt-Assertion` against the team certs and the
    application `aud`.
  - The IdP is ZITADEL only, with the `access` role.
  - Only the portal and the dashboard may register as clients. No direct ChatGPT
    connector is allowed.
- `account/events-tunnel.tf`: the only existing Mac mini <-> Cloudflare path.
  - It runs in the opposite direction: the mini is a `cloudflared access tcp` client to
    a cluster-side tunnel (`events-valkey.mctl.ai`).
  - It uses a service token `mac-mini-events` that expires 2027-10-29.
  - No tunnel connector currently runs on the mini, so a mini-hosted origin needs a new
    one.
- After an apply, the upstream needs a one-time "Authenticate server" step in the
  dashboard (README, "After an apply").

### Deployed state checked

- `gh issue view {107,108,127,130,150} -R mctlhq/mctl-claude-remote`: all OPEN, no
  closing PRs. #150's body gives the verified mini facts quoted above.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-claude-remote/proposals/*/.status.yaml`:
  #79, #106, #107 and #108 are all `status: proposed`.
- `$MCTL_GITOPS_ROOT/services/labs/claude-remote/values.yaml`: `replicaCount: 0`. The
  cluster pod is paused, and the mini is the channel host (consistent with
  `events-tunnel.tf`).
- `infrastructure/cloudflare/portal/{mcp-portal.tf,mcp-servers.tf,allowlists/mapping.json,README.md}`
  and `infrastructure/cloudflare/account/{argocd-mcp.tf,events-tunnel.tf}`: read. They
  show the seven upstreams, the allowlist semantics and no mini-hosted origin.
- The mctl MCP tools were not used for runtime facts. The Mac mini is not a cluster
  tenant service, so the tenant and service tools cannot observe it.
- Not observed: the Mac mini runtime. The investigator had no access to the installed
  Codex version, launchd state, the deployed bridge commit, socket permissions or
  thread ids. All of these are `unverified`, not absent.
- Not observed: ChatGPT Voice's ability to call MCP connector tools. There is no
  evidence in the repo either way.

## Proposed solution

The spike delivers one document, `docs/voice-orchestrator-spike-188.md`, plus the
follow-up issues it proposes. It writes no adapter code. The recommendation the document
must argue, test and finally accept or reject is described below.

### Recommendation (ADR draft): Option 1, a thin MCP-facing adapter over existing primitives

Add a small read-first adapter on the Mac mini, working name `mctl-orch-mcp`. It
implements no orchestration. Each tool is a call to code that already exists:

| Tool | Scope | Maps to | Notes |
| --- | --- | --- | --- |
| `orch_status` | `orch:read` | `CodexThread` status (`thread/read`): idle, active, waitingOnApproval flags | An unreadable answer becomes `unknown`. |
| `orch_log` | `orch:read` | `CodexThread` log (`thread/turns/list`, paged by `TURN_PAGE`) + `redact()` | Bounded output (for example 4 KiB for a voice answer). |
| `orch_questions` | `orch:read` | `CodexThread` questions (`[operator-question]`) | Read only. Answering goes through `orch_say`, which is not an approval. |
| `bridge_sessions` / `bridge_tasks` / `bridge_task_status` | `orch:read` | `mctl-bridge sessions/tasks/status` (`src/cli.ts`, `bridge_orch` read path) | Slot names, states and ages only. Task and result text is not shown, to keep the slot boundary (#108). |
| `orch_say` | `orch:write` | `CodexThread.say`: `turn/start` with `clientUserMessageId` equal to the idempotency key | Exact configured thread id; `acceptsTurn` gate; intent recorded first; never retried; lost start settled from history, as in `waker.ts`; prefix `[voice] `. |
| `orch_interrupt` | `orch:write` | `turn/interrupt {threadId, turnId}` | Only if verified on the installed Codex version. Only the given turn of the configured thread. |

Not exposed: `send`, `claim`, `reply`, `steer`, `resolve`, `sweep`, `mctl-publish`,
`slot.sh`, approval responses, any other thread, files and shell. Starting work for a
slot stays the orchestrator's decision inside its own turn, under its existing
`AGENTS.md` rules. Voice submits a request to the orchestrator, which is distinct from
the orchestrator's execution of that request. `orch_say` returns
`{turn_id, state: started|unknown}`, and completion is observed later through
`orch_status` or `orch_log`.

### Topology (TO-BE, follow-up only)

```text
ChatGPT Voice -> ChatGPT MCP connector -> mcp.mctl.ai (Cloudflare MCP Portal, existing)
  -> upstream orch.mctl.ai (placeholder; Access app, ZITADEL `access` role,
     managed OAuth, portal-only client registration)
  -> Cloudflare Tunnel (new outbound cloudflared connector on the mini, launchd)
  -> 127.0.0.1:<port> mctl-orch-mcp (verifies Cf-Access-Jwt-Assertion + aud)
  -> control socket (local only) / mctl-bridge read CLI (bridge_orch)
```

The adapter runs as a dedicated uid, or at least without the GitHub App key, `sudo` or
`slot.sh`. Read-only Stage A may share the operator uid as a documented trusted
experiment, because it uses no write method. Any write tool waits for #150, so that the
adapter, and the orchestrator it drives, are both confined.

### Sequence diagrams the document must contain

- AS-IS:
  - the waker wakes the thread for a slot question (`waker.ts`);
  - the operator uses `mctl-codex say`;
  - the phone uses native remote control.
- TO-BE read: Voice calls `orch_status`; the call passes through the Portal, Access and
  the tunnel to the adapter, which calls `thread/read`; the redacted, bounded answer
  travels back.
- TO-BE write: Voice calls `orch_say(key)`; the adapter records the intent, checks
  `acceptsTurn`, calls `turn/start(clientUserMessageId = key)`, gets `turn/started`,
  writes the audit record and returns `turn_id`. Later polls of `orch_status` and
  `orch_log` follow, plus the lost-reply branch, which settles from
  `thread/turns/list` by client id.

### Threat model (minimum content)

| Threat | Mitigation |
| --- | --- |
| Prompt injection from agent output read aloud, which leads the Voice model to call a write tool | Reads are redacted and bounded. Write tools need the write scope, an explicit idempotency key and an exact thread id. No tool approves anything. The orchestrator still treats `[voice]` text as operator input under its `AGENTS.md` rules. Residual risk is accepted and documented. |
| Stale or replayed requests | The idempotency key becomes `clientUserMessageId`; the intent is recorded before the RPC; a repeat returns the recorded outcome; there is no automatic retry, because Codex does not deduplicate. |
| Unauthorized thread or workspace selection | The thread id comes from the adapter configuration and is compared exactly. There is no `thread/list` passthrough and no cwd parameter. |
| Secret leakage | `redact()` (a filter, not a proof), size bounds, no tool output in audit records (hashes only). |
| Approval bypass | No tool for approval requests. `waitingOnApproval` is only reported. Chat text is never treated as approval. The native sandbox and approval policy are unchanged, because no override fields are sent. |
| Cross-slot disclosure | Bridge reads return metadata only. Slot result and question text is reached only through the orchestrator's own judgement. Covered by the #108 tests. |
| Disconnect or restart | `Unreadable` becomes `unknown`. A lost `turn/start` reply becomes `unknown` and is settled from history. `codex-remote-guard.sh` behaviour is unchanged. |
| Duplicate side effects | One `orch_say` per key. The `acceptsTurn` gate prevents joining a running turn. A per-hour budget is shared with the waker's style of limits. |
| Internet exposure | Outbound tunnel only. The Access JWT is checked before any socket I/O. The socket, Valkey and shell are never exposed. |

## Alternatives

1. **Option 2: a broker around the official Codex app server with its own session
   handling.** Dropped as the primary option because `codexctl.ts` and `waker.ts`
   already implement the needed app-server calls and the lost-start, busy and
   redaction semantics. A second broker would duplicate them and drift. It is kept only
   for the narrow gap (`turn/interrupt`), and that gap becomes one method in
   `CodexThread`, not a new service.
2. **Option 3: native Codex remote control from Voice.** Remote control works from the
   ChatGPT phone app (Gate 1). No document or evidence shows it can be invoked as a tool
   from ChatGPT Voice. It is recorded as a Stage A test and rejected unless that test
   demonstrates programmatic invocation.
3. **A new gateway, or exposing the control socket or SSH directly.** Rejected by the
   issue's constraints. The Portal already gives OAuth, allowlists and drift control,
   and the `argocd` upstream shows an admin-only pattern.

## Platform impact

- Spike: documentation only. No migrations, no runtime change, no gitops change.
- Follow-ups (not in this spike):
  - one launchd `cloudflared` connector and one adapter process on the mini (Bun, about
    10 MB RSS by analogy with the measured channel adapter, within the 8 GB budget in
    the bridge design doc);
  - an Access application, a tunnel and DNS in mctl-gitops `account/` and `zones/`;
  - an eighth `mcp-servers.tf` upstream with `default_disabled = true`;
  - a one-time dashboard authentication.
- Risks:
  - Widening the orchestrator's attack surface while #150 is open. Mitigation:
    read-only Stage A, and writes gated by #150 and owner authorization.
  - Voice may not support tool calls. Mitigation: Voice is an optional check; text
    ChatGPT is checked first and does not depend on it (owner decision, 2026-12-11).
  - Protocol drift across Codex versions. Mitigation: record the version and probe the
    methods.

## Owner amendment — 2026-12-06: P0 direct MCP bridge, read-first

This section supersedes conflicting earlier Portal-only, Voice-first and implementation wording. Refs mctlhq/mctl-claude-remote#188/#150, mctlhq/.github#236/#453 and manual handoff blocker mctlhq/mctl-gitops#3285. This grant authorizes research/report and a bounded design packet only; the packet is a committed file, see "Owner decision — 2026-12-11" below. A0 is source and authorized local read-only inventory; A1 is a separately reviewed read-only MCP adapter PoC; B is a separately reviewed write-capable PoC, HOLD until #150 enforced isolation and independent negative-control evidence plus explicit owner GO. No adapter code, new endpoint, connector registration, credentials, tunnel, Mac mini configuration, deployment, live write or new task execution on the Mac mini under this grant. No restart or second orchestrator. Voice failure blocks Voice only, not text ChatGPT. Normal independent review and digest-bound owner approval remain mandatory.
### Revised architecture hypothesis and invariants
ChatGPT native MCP -> existing MCTL OAuth/resource boundary (CIMD-first, verify client support and existing API/gateway ownership) -> narrow task adapter/broker -> authenticated outbound mini connection -> existing Codex coordinator/bridge -> bounded correlated status/result. Portal/Access remains a comparison option, not a mandatory dependency; compare costs, compatibility, auth, isolation, revocation and connectivity. Do not assume internal events tunnel grants arbitrary bridge queue access. No public listener to local socket, Valkey or shell. No new scheduler. #150 owns privilege migration; #188 owns narrow external contract. A1 design can proceed in parallel but real external read exposure requires separately verified least privilege and authorization.

Durable record: task ID, owner principal/tenant, allowlisted thread, request key (unique per tenant and principal) and the canonical payload digest stored under it, turn/attempt, state and bounded report. Persist admission before RPC; use shared arbitration with fenced ownership and crash/restart recovery across waker, CLI, adapter and native/manual paths or block external writes if any writer escapes arbitration. Reconcile ambiguous start by read-only history; never retry unknown. Verify result attribution and current grant at retrieval, retention/expiry/quota (expiry removes the result only; the request key, its payload digest and the terminal state stay as a small record for as long as a client could replay the key, and no shorter than the grant that admitted it; a replay of an expired task returns `expired` and never starts a turn; a key whose record cannot be read is refused), structured allowlist/redaction and audit IDs/hashes without raw content. Current codexctl.ts blob 31eb2d496f3a0b0ffba05968b68eabfd8ff0f7ad documents busy turn joining and no dedup/no retry. Re-pin repository commit and verify current waker and installed schema in A0; latest waker fetch failed in this amendment review, not verified. Earlier source evidence is historical, not deployed proof.

A0: local authorized read-only inventory, no starts/restarts or secrets. A1: actual ChatGPT scoped read and denial tests for foreign principal/thread/task, revoked scope, unavailable mini. B: separately approved after #150, synthetic harmless task submit/status/result/follow-up, durable recovery and concurrency negative controls. Interrupt only exact authorized turn if installed support verified; no arbitrary currently-running turn. Voice compatibility separate, NOT_RUN if unavailable. Explicitly record limitations, no automatic push claim, smallest follow-ups rather than speculative redesign.

## Owner decision — 2026-12-11: text first, one committed report

Ordinary text ChatGPT over a direct MCP connection is the first path to check, and Voice
is a separate, optional check. This reverses the owner's 2026-12-02 clarification in #188.
The A0 design packet is the file `docs/voice-orchestrator-spike-188.md`, committed through
one docs-only pull request in `mctlhq/mctl-claude-remote`; it also covers the approved
research scope of #150. The full wording is in `requirements.md`. No architecture
restriction or gate in this document is relaxed.
