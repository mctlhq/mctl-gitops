# Run the bridge orchestrator as a dedicated, sandboxed macOS user behind narrow brokers

> **Historical context.** The proposal above the owner amendment records prior research. The owner amendment and binding scope below govern all proposed authorization, design constraints and follow-up gates.

## Context

The mctl-bridge orchestrator is a Codex thread on the Mac mini (cwd `~/orchestrator`). It runs with Full access under the operator's own macOS user. Issue #150 shows that every orchestrator boundary is currently written only as a rule in `plugin/mctl-bridge/ops/orchestrator-AGENTS.md`. None of them is enforced. The same uid can read the mctl-codex GitHub App key (`~/mctl-bridge/etc/codex-github-app.pem`) and the DevLoop ZITADEL key (`etc/mctl-devloop-zitadel.pem`). It can also run `slot.sh start|stop|keys`, use `sudo -u mctl-slot-*` (from the `/etc/sudoers.d/mctl-bridge` rule written by `ops/host-boundary.sh`), and connect to the operator's Codex control socket. A single prompt injection carried in slot output, a PR body or CI logs can cross every one of these boundaries. The slot side is already isolated: slots run as per-slot macOS users with per-slot Valkey ACL users, and `ops/host-boundary-probe.py` tests that isolation. The orchestrator side has no isolation at all.

The owner decided on 2026-12-06 that this issue is P0 and limited to research and proposal work. It is a hard gate for any write-capable path of #188 (ChatGPT/Voice to Codex bridge). This proposal specifies three things:
- a dedicated, constrained orchestrator identity;
- narrow, separately authorized brokers for the few privileged actions the orchestrator legitimately needs (publish, DevLoop start, answering slot prompts);
- single-writer coordination on the exact orchestrator thread.

It also specifies synthetic negative controls and a staged migration with explicit owner gates. Nothing in this proposal creates users, changes sudoers, restarts services or touches credentials on the live host. Those are operator steps behind owner gates.

## User stories

- AS the operator I WANT the orchestrator to run as its own unprivileged macOS user with Codex sandboxing on SO THAT a mis-read instruction or a prompt injection cannot reach signing keys, slot users or other Codex threads.
- AS the operator I WANT publishing, DevLoop starts and slot prompt answers to go through brokers that check every request SO THAT the existing fail-closed checks of `mctl-publish` and the AGENTS.md prompt rules become enforcement instead of convention.
- AS the operator I WANT to keep watching and steering the orchestrator thread from the Codex Desktop app and the phone SO THAT isolation does not cost operational continuity.
- AS the owner I WANT each migration stage to stop at an explicit gate with independent evidence SO THAT #188's write path stays on HOLD until the enforcement is proven.
- AS a reviewer I WANT every boundary to have a negative test that fails when the refusal is removed SO THAT a regression cannot pass silently.

## Acceptance criteria (EARS)

Identity and credentials
- WHILE the orchestrator thread runs in the target mode THE SYSTEM SHALL execute its tool commands as the macOS user `mctl-orch`. That user is non-admin and hidden, has no password login, and is not the operator uid.
- WHILE the orchestrator thread runs in the target mode THE SYSTEM SHALL run it with a Codex sandbox mode other than `danger-full-access`. The sandbox and approval settings SHALL be in files that `mctl-orch` cannot write.
- IF the orchestrator attempts to read `codex-github-app.pem`, `mctl-devloop-zitadel.pem`, `admin.pw`, any `slot-*.pw` or any other file under the operator's `~/mctl-bridge/etc` THEN THE SYSTEM SHALL refuse the read at the OS level (EACCES), with or without the sandbox.
- IF the orchestrator attempts `sudo -n -u mctl-slot-<any> <cmd>` or `sudo -n -u <operator> <cmd>` THEN THE SYSTEM SHALL refuse it. No sudoers entry SHALL name `mctl-orch` except the broker entries defined below.
- IF the orchestrator attempts to read the operator's `gh` token (`~/.config/gh/hosts.yml`), Codex auth (`~/.codex/auth.json`) or Claude credentials THEN THE SYSTEM SHALL refuse it.
- THE SYSTEM SHALL give the orchestrator Valkey access only as `bridge_orch`. Its password file SHALL be readable by `mctl-orch` and SHALL NOT be readable by any slot user.

Slot lifecycle and slot access
- IF the orchestrator runs `slot.sh start`, `slot.sh stop` or `slot.sh keys` THEN THE SYSTEM SHALL refuse it, because no route exists to the slot users or to the slot pty sockets.
- IF the orchestrator attempts to read or list any `/Users/mctl-slot-*` home, or to connect to a slot's `slot-pty.py` socket THEN THE SYSTEM SHALL refuse it.
- WHEN the orchestrator answers a slot permission prompt or one of the two allowed start dialogs THE SYSTEM SHALL route the answer through the slot-prompt broker (`mctl-slot-answer`). The broker re-reads the prompt, compares its hash with the caller-supplied hash, and sends only one of the fixed key sequences that the current `orchestrator-AGENTS.md` permits.
- IF the prompt hash differs, the detail is `truncated`, the dialog is not one of the two allowed dialogs, or the requested choice is a "don't ask again" or auto-mode option THEN the slot-prompt broker SHALL refuse the answer and send no keys.

Publishing and DevLoop
- WHEN the orchestrator calls `mctl-publish <status|publish|ready|merge|enqueue|queue-status|update-branch>` THE SYSTEM SHALL run the unchanged `src/publish.ts` checks under the dedicated publisher identity `mctl-pub`. Those checks are allowed files, no merge commits, the `Agent:` trailer, no `Co-Authored-By`, repo allow-list, approval and checks gate, and head pinning. The orchestrator SHALL NOT be able to read the App key.
- WHEN a broker starts THE SYSTEM SHALL ignore every environment variable the caller supplies. The ignored set includes `MCTL_PUBLISH_*`, `MCTL_DEVLOOP_*`, `MCTL_BRIDGE_HOME`, `BUN` and `PATH`. The broker SHALL use fixed, root- or operator-owned paths.
- IF a broker request names a subcommand outside its allow-list (for example `approve`) THEN THE SYSTEM SHALL refuse it with the existing usage exit code. The broker SHALL NOT call GitHub.
- WHEN `publish` needs a bundle and manifest THE SYSTEM SHALL let only `mctl-pub` read the slot handoff directory, through the ACL `slot.sh start` grants. The orchestrator SHALL pass the body text as data (stdin), not as a path the broker must read with its own rights.
- WHEN the orchestrator calls `mctl-devloop <whoami|start|get>` THE SYSTEM SHALL run `src/devloop.ts` under a broker identity. The ZITADEL key SHALL be unreadable to `mctl-orch`.

Threads, sockets and single writer
- IF a shell command in the orchestrator thread attempts to connect to any Codex app-server control socket THEN THE SYSTEM SHALL refuse it. This covers the operator's socket and the socket of the app-server hosting the orchestrator.
- WHILE more than one programmatic writer can start turns (waker wakes, waker `[bridge]` reminders, `mctl-codex say`, and later #188 `orch_say`) THE SYSTEM SHALL make every writer acquire the same Valkey turn-writer lock, keyed by the exact configured thread id, before `turn/start`. It SHALL refuse with `thread_busy` while another writer holds it.
- WHEN any programmatic writer starts a turn THE SYSTEM SHALL address only the thread id configured in `etc/thread-id`. It SHALL NOT pass through `thread/list` results, a cwd or a caller-chosen thread id.

Replay, restart and rollback
- IF a broker receives a request whose request id has already completed THEN THE SYSTEM SHALL return the recorded outcome and SHALL NOT repeat the side effect. IF the request is older than its maximum age THEN THE SYSTEM SHALL refuse it as `stale_request`.
- WHEN the app-server, the waker or a broker restarts THE SYSTEM SHALL keep refusing every bypass above. Privileges SHALL NOT be inherited from a parent process or from a launchd job running as the operator.
- WHEN the operator rolls back one migration stage THE SYSTEM SHALL return to the exact previous stage. The rollback SHALL NOT leave a state in which both the old and the new orchestrator thread are woken.

Evidence and documentation
- THE SYSTEM SHALL provide `ops/orch-boundary-probe.py` plus `ops/orch-boundary-probe.sh`. The probe runs as `mctl-orch` and prints only uid, attempt and ALLOWED/DENIED/ABSENT. It SHALL exit non-zero unless every bypass is DENIED and every legitimate path (bridge CLI, broker publish dry-run, own workspace write) is ALLOWED. ABSENT SHALL never count as a pass for a DENIED expectation.
- THE SYSTEM SHALL keep `ops/orchestrator-AGENTS.md` describing the boundary that is actually enforced in the installed mode. The file SHALL name which rules are enforced and which remain convention.

## Out of scope

- Creating the `mctl-orch` or `mctl-pub` users, editing `/etc/sudoers.d`, moving or rotating keys, installing launchd jobs, restarting the Codex app-server, or any other live change on the Mac mini. These are operator runbook steps behind owner gates G1 to G5. The implementer delivers code, tests, scripts and runbooks only.
- Enabling #188's write-capable Voice path. It stays on HOLD until stage 5 evidence is independently verified. #188's read-only design may proceed in parallel.
- Moving the slot-side boundary (`host-boundary.sh`, per-slot Valkey users). It is reused unchanged except for the publisher ACL in `slot.sh`.
- Restricting what the operator's own uid or the lead Claude session can do.
- Making the GitHub connector of the Codex/ChatGPT account read-only. It is account-scoped, not host-scoped, so it is recorded as residual risk and as an open question.
- Roadmap manifest or intake changes.

## Open questions

- Can the Codex app-server (`codex app-server daemon start --remote-control`) run under a hidden non-GUI user `mctl-orch` with its own Codex login, while the operator still sees and steers the thread from Codex Desktop and the phone? Today's answer is UNKNOWN. The operator must check it read-only at gate G1. If it cannot, the fallback is the weaker variant B in design.md: a sandbox under the operator uid plus brokers. It SHALL be recorded as weaker in `orchestrator-AGENTS.md`.
- Where the waker runs, and how it reaches the orchestrator socket. The proposed answer is that the waker stays an operator-uid launchd job and reaches the `mctl-orch` app-server socket through a directory ACL granted to the operator only. It is UNKNOWN whether Codex recreates the socket with modes that make an inherited ACL effective. This is checked at G1.
- Does the Codex macOS sandbox (Seatbelt) in `workspace-write` mode deny `connect()` to AF_UNIX sockets outside the writable roots? This is UNKNOWN for the installed Codex version. The design does not depend on it for the operator socket, because the uid boundary covers that. It does depend on it for the orchestrator's own app-server socket, which is why test T7 exists.
- Read-only GitHub for the orchestrator. Should it get a dedicated read-only credential, such as a fine-grained token or a read-only GitHub App installation, or rely only on the connector? The connector currently has the owner's admin rights, which no host control can reduce.
- Mac mini runtime facts (Codex version, current file modes, `sudo -l` output, the actual waker socket path) were not observed by this run. All of them are UNKNOWN until the authorized operator collects them at G1.

## Owner amendment — 2026-12-06: security research gate and enforceable authority

This amendment supersedes conflicting earlier wording. Refs mctlhq/mctl-claude-remote#150/#188 and mctlhq/mctl-gitops#3294. A fresh digest-bound owner decision may authorize research/report only. All earlier implementation tasks 1–9, host gates G1–G5/tasks 10–14, scripts, broker creation and executable tests are design candidates, not authorized execution. Authorized work: source inspection, document/ADR/test-plan preparation and sanitized existing local read-only inventory by the authorized operator/Codex (no secret contents, no changes, no starts, no live probes involving a new user or state change). No users, credentials, sudoers, ACL, launchd, thread, runtime, deployment or privilege changes. No live approvals or prompt answers. Any implementation requires a separately reviewed scope and owner GO; host migration requires separately authorized stages. No .status.yaml changes here. #188 external writes HOLD until independently verified enforcement, including native connector and all-writer controls; a weaker operator-uid sandbox or unverified capability cannot satisfy the gate.
### Revised security acceptance (future enforcement; design only now)
- P1 scope: research report must enumerate separately the minimum isolation/single-writer implementation, any publishing broker, any DevLoop-start broker, and any slot-prompt interaction. Do not automatically preserve privileged operations merely because they exist in current conventions. Read-only status/result design in #188 may proceed in parallel.
- P1 approval boundary: no agent-selected affirmative permission response, workspace-trust acceptance, development-channel trust expansion, approval-policy override, arbitrary keys or implicit start-dialog acceptance from an external task or bridge result. Prompt text/hash are untrusted observations, not authority. MVP permits bounded read/notify only; cancellation or denial requires a separately scoped safe design. Any future narrowly allowed answer requires a distinct authenticated human decision bound to exact slot/session/epoch, prompt/choice and scope, one-time expiry, atomic consume and current prompt/option revalidation at execution. Refuse ambiguity, stale/changed/truncated/unknown prompt or race; no replay. Do not use ordinary model/chat text as an approval. Existing owner permission policy for local operator workflows is not delegated to the new remote path.
- P1 all-writer admission: both programmatic and native Desktop/mobile writers must be demonstrably serialized or mutually excluded from the remote-write window through an enforceable control. A preflight idle check or lock only respected by waker/CLI is insufficient. If native/manual path cannot be fenced, external write remains disabled. Maintain read-only observation where possible; explicit continuity trade-off. No blind retry on unknown start, no stale lease takeover while a turn may have started.
- P1 authority beyond OS: inventory actual native Codex account/connector/tool capabilities, GitHub permissions, sandbox/approval escalation, auth refresh and policy-file mutability. Require remote-task context to lack owner-level GitHub/other connector write authority and arbitrary approval/escalation; use separately scoped identity/disabled connectors or another proven supported boundary. macOS uid alone is not sufficient; no write GO if these controls cannot be demonstrated. Do not migrate or change accounts/credentials under this grant.
- P2 every state-changing broker operation needs mandatory principal-bound request ID, server-validated freshness, exact canonical action/target/payload digest, durable atomic reservation/consume and unknown-outcome reconciliation. Duplicate same digest returns recorded result; different digest refused. Concurrent replay and lost response cannot repeat effects. Rate/scope limits, no generic argv/path or inherited privilege.
- G1 inventory is read-only, not user creation or daemon start; separate any feasibility experiment from the inventory gate. Host negative controls use safe synthetic fixtures/canaries and non-destructive checks: no start/stop/keys against live slots and no reading/copying actual secret contents. Report UNKNOWN/ABSENT distinctly from DENIED; mutation tests must remove the actual enforcement, not just flip a test expectation. Independent evidence from a separately approved future execution required.

### Binding scope and isolation

- This amendment defines what a future, digest-bound owner decision may authorize. All earlier proposal text is historical research input and supplies no executable checklist or acceptance gate. This includes the fixed-key prompt broker, operator-UID broker execution, optional idempotency, shared publisher/DevLoop identity, weaker sandbox variant, live G1 experiments and test mutations that merely flip expectations.
- Any future #188 write gate must prove that the actual remote-origin execution context cannot invoke native connector writes, privileged local publisher or DevLoop actions, slot control or free-form scheduling, approval, sandbox escalation or raw control-socket access. Allow the coordinator to delegate only through a separately authorized and enforced bounded path. Prove these restrictions through tool, sandbox and OS enforcement, including command aliases and inherited authority. A different thread or UID is sufficient only when those restrictions hold. Set provenance at authenticated admission and bind it to the owner and operation. Client-chosen IDs and text labels cannot confer operator or lead authority. External messages cannot clear or answer operator questions.
- A broker reservation, lease or CAS cannot fence App Server by itself. Prove a supported resource-side precondition or an exclusive control boundary that covers native Desktop/mobile, the CLI, the waker, reconciliation and every external start. Include competing lifecycle actors and assess all reachable steer/interrupt paths. For any future bounded turn/start, use the configured thread and an allowlisted payload without client-selected model, effort, working directory, sandbox or approval overrides. A stale, unknown or joined turn cannot be treated as an owned successful start. No remote write GO if any required writer can bypass the boundary.
- Treat the original runtime and broker input inventory as incomplete and historical. A0 maps actual environment, argv, executable, FD, path, host, sandbox, connector and credential boundaries from pinned source and authorized existing metadata. Include concurrent native slot-prompt answerers. Label 0.163 observations as historical and mark newer runtime behavior UNKNOWN until independently established. Research-only restrictions do not grant permission to modify the existing local workflow.
- External read deployment is a separate #188 A1 owner gate. Require a scoped authenticated projection with revocation, bounded released data and an edge that cannot connect directly to raw logs, privileged APIs or the App Server control socket. Exclude RPCs that can load or mutate a thread from read-only inventory and projection. Define token lifetime and audit, and verify on each call that the current grant remains active. Text from Codex and slots is untrusted. Verify negative controls before exposing live data.
