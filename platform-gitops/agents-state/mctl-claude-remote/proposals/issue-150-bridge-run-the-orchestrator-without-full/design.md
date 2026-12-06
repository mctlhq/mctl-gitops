# Design: issue-150-bridge-run-the-orchestrator-without-full

## Current state

All paths below are relative to `plugin/mctl-bridge/` unless they say otherwise. Everything installed on the mini is installed by `ops/install.sh`, running as the operator, into `$H=~/mctl-bridge`.

### Credentials, all owned by the operator uid

| Item | Where it is created | Who can read it today |
| --- | --- | --- |
| `etc/admin.pw` (`bridge_admin`), `etc/orch.pw` (`bridge_orch`) | `ops/install.sh` (`umask 077`, `openssl rand`) | operator uid, so also the orchestrator |
| `etc/slot-<s>.pw` | `ops/slot.sh start` (operator-side copy) | operator uid |
| `etc/codex-github-app.pem` | manual; read by `src/publish.ts` `config().keyFile`, line 76 | operator uid |
| `etc/mctl-devloop-zitadel.pem` | manual; read by `src/devloop.ts` `config().keyFile`, line 53 | operator uid |
| `~/.codex/app-server-control/app-server-control.sock` | Codex daemon | operator uid; the waker uses it (`MCTL_BRIDGE_CODEX_SOCKET` in `ops/com.mctl.bridge-waker.plist`), and so does `mctl-codex` (`src/codexctl.ts`) |

### What enforces the orchestrator boundary today

- `ops/codex-mctl-bridge.rules`, installed as `~/.codex/rules/mctl-bridge.rules`, contains only *allow* prefix rules for `mctl-bridge`, `mctl-publish` and `mctl-devloop`. A command those rules do not match falls back to approval prompts. Under Full access with no approval required, that fallback is not a boundary. The file's own comment says "reading the App key directly still prompts". That is true only while an approval policy is active.
- `ops/orchestrator-AGENTS.md` states the boundaries as rules: "Never read the App key", "do not touch `~/mctl-bridge/etc`", "Never run `slot.sh start` or `slot.sh stop` yourself". It also *instructs* the orchestrator to run `slot.sh prompt <slot>` and `slot.sh keys <slot> '\r'` / `'\033[B'` for permission prompts and start dialogs ("Permission prompts in slots", "Slot start dialogs"). The orchestrator therefore legitimately needs to answer slot prompts, while acceptance item 3 says it must not run `slot.sh keys`. This proposal resolves the conflict with a hash-bound slot-prompt broker (see below).
- `ops/host-boundary.sh` writes `/etc/sudoers.d/mctl-bridge` as `<operator> ALL=(mctl-slot-a,mctl-slot-b,...) NOPASSWD: ALL`. `ops/slot.sh` reaches the slots only through `sudo -n -H -u "$U"` (`slotctx`/`as_`). Every `slot.sh` subcommand (`prompt`, `state`, `keys`, `start`, `stop`) therefore depends on that one rule. A uid without it cannot do anything to a slot through `slot.sh`.
- `ops/slot.sh start` grants the *operator* (`op=$(/usr/bin/id -un)`) ACLs `search` on the slot home and `.mctl-bridge`, and `list,search` on `handoff/`. That is how `mctl-publish` reads slot bundles (issue #127).
- `ops/host-boundary-probe.py` / `.sh` prove the *slot* side. Running as each slot user, the probe tries to read the other slot's password, the `etc/*.pw` files and operator secrets, to write trusted files, and to connect to the Codex socket. It treats ABSENT as a failure. No equivalent probe exists for the orchestrator.

### Privileged CLIs and their trust in the caller

- `ops/mctl-publish`, `ops/mctl-devloop`, `ops/mctl-bridge` and `ops/mctl-codex` are zsh wrappers. They honour the caller's `MCTL_BRIDGE_HOME` and `BUN`. `src/publish.ts` `config()` also honours `MCTL_PUBLISH_KEY_FILE`, `MCTL_PUBLISH_REPOS`, `MCTL_PUBLISH_API_URL`, `MCTL_PUBLISH_APP_ID` and `MCTL_PUBLISH_INSTALLATION_ID`. `src/devloop.ts` honours `MCTL_DEVLOOP_KEY_FILE`. Any of these tools invoked across a privilege boundary without an environment reset would let the caller widen the repo allow-list or swap the interpreter. This is the privilege-inheritance risk the owner named.
- `src/publish.ts` already enforces, among other checks, `repo_not_allowed`, `merge_commit`, `agent_trailer`, the Co-Authored-By ban, `outside_allowed_files`, symlink-safe copying of untrusted bundles (`refusePlantedLinks`, `readUntrusted`), head-SHA pinning, the claude[bot] approval and checks gate (`gate()`), the absence of any `approve` command, and exit 4 for an unknown outcome. These checks are correct today. They can be bypassed only because the key is readable.

### Thread writers

- `src/waker.ts` starts turns after `wake_begin` (`src/store.ts` `wakeBegin`, Valkey key `wakelock:<thread>`). It only wakes an idle thread (`acceptsTurn`) and settles lost starts from history. It reads slot state through `slot.sh state` (`src/reconcile.ts` `slotShReader`, `MCTL_BRIDGE_SLOT_SH`).
- `src/codexctl.ts` `say` (`mctl-codex say`, used by the lead) checks `acceptsTurn` but does **not** take `wakelock`. A lead `say` and a waker wake can therefore race to `turn/start` on the same idle thread. Per the waker's own comment, `turn/start` on a busy thread *joins* the running turn. This is a single-writer gap that already exists, and #188 `orch_say` would widen it.
- `ops/codex-remote-guard.sh` keeps the managed `codex app-server ... --remote-control` daemon (operator uid) running. That daemon is what gives the operator thread visibility from Desktop and the phone.

### Relation to #188

The #188 proposal (`platform-gitops/agents-state/mctl-claude-remote/proposals/issue-188-spike-bridge-voice-chatgpt-cloudflare-mc/design.md`, status `proposed`) defines `orch_status`/`orch_log` (read) and `orch_say`/`orch_interrupt` (write) over `CodexThread`. It requires the exact configured thread id, the `acceptsTurn` gate, an intent recorded first and no retry. It names #150 as the hard gate for every write tool. This design reuses those contracts. The shared turn-writer lock below is the piece #188 `orch_say` must also take.

### Deployed state checked

- `mctl_get_service_config(team=labs, service=claude-remote)` returned image `0.31.0`, host `claude-remote.mctl.ai`, base-service, no database. This is the cluster `claude --remote-control` service built from this repo. It is **not** the bridge. The bridge, orchestrator, waker and slots run on the Mac mini, which no mctl tool reaches.
- `$MCTL_GITOPS_ROOT/services/labs/claude-remote/README.md` and `values.yaml` confirm the same. Neither references mctl-bridge.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-claude-remote/proposals/issue-188-.../` was read for the contracts reused above.
- Mac mini runtime (file modes of `etc/*`, `sudo -l`, Codex version, the socket path in use, whether the orchestrator thread runs Full access, the installed `thread-id`): **not observed, UNKNOWN**. The issue body reports a verification dated 2026-11-07. This proposal does not assume it is still current. Gate G1 collects it read-only.

## Proposed solution

### Target topology (variant A, preferred)

```
operator uid (trusted, unchanged)        mctl-orch (new, untrusted model)        mctl-pub (new)            mctl-slot-<s> (existing)
  Codex Desktop / phone ----watch/steer---> codex app-server --remote-control
  waker (launchd, orch.pw) --socket ACL----> app-server-control.sock (own home)
  mctl-codex say --------------------------> (same socket, same lock)
  slot.sh, sudoers -> slots                 thread shell: sandbox workspace-write
  slot-prompt broker (root-owned script) <--sudo (one fixed path)-- mctl-slot-answer
                                            mctl-publish --sudo (one fixed path)----> publish broker -> publish.ts, App key 0600
                                            mctl-devloop --sudo (one fixed path)----> devloop broker -> devloop.ts, ZITADEL key 0600
                                            mctl-bridge (bridge_orch, own copy of orch.pw)
```

1. **Dedicated orchestrator user `mctl-orch`.** It is hidden and non-admin, its password is `*`, and its primary group is `staff`. It is created by a new `ops/orch-boundary.sh`, modelled on `host-boundary.sh` and run by the operator as root at gate G3. Its home is mode 700. The workspace `~mctl-orch/orchestrator/` replaces `~/orchestrator`, together with `autonomy-status.md` and `slot-approvals.jsonl`. Its `CODEX_HOME` keeps `config.toml` and `rules/` owned by the operator (or root) with mode 644, so the thread cannot loosen its own sandbox or rules. `config.toml` pins `sandbox_mode = "workspace-write"` with writable roots limited to the workspace and the temp directory, network off except for what the brokers do on its behalf, and an approval policy of `on-request`. The rules file keeps auto-allowing only the three CLIs. `auth.json` must stay writable by `mctl-orch` for token refresh (open question G1).
2. **No sudo, no slot route.** No entry in `/etc/sudoers.d/mctl-bridge` names `mctl-orch`. `slot.sh` stays where it is, but run as `mctl-orch` it fails at `sudo -n -u mctl-slot-*`, which is DENIED. Slot homes are mode 700 and their ACLs name only the operator and `mctl-pub`, so the pty sockets are unreachable.
3. **Brokers through exact sudo entries.** A sudo rule is preferred over a socket daemon here because it reuses the existing CLIs unchanged. Each broker is a root-owned script, mode 755, in a root-owned directory `/usr/local/libexec/mctl-bridge/`. It sets an explicit environment (`env -i`, a fixed `HOME`, fixed `BUN`, fixed `MCTL_BRIDGE_HOME`) and execs the operator-owned, `go-w` plugin code with only the caller's argv. A new file `/etc/sudoers.d/mctl-orch` holds three lines, validated with `visudo -cf`:
   - `mctl-orch ALL=(mctl-pub) NOPASSWD: /usr/local/libexec/mctl-bridge/publish-broker`
   - `mctl-orch ALL=(mctl-pub) NOPASSWD: /usr/local/libexec/mctl-bridge/devloop-broker` (or a separate `mctl-devl` uid if the owner wants the two keys apart)
   - `mctl-orch ALL=(<operator>) NOPASSWD: /usr/local/libexec/mctl-bridge/slot-answer-broker`

   `Defaults!<path> env_reset, !setenv` is set for each. Argument checking stays in the broker code, not in sudoers: sudoers cannot express "fixed arguments" for variable data such as a repo or PR number. That is the honest limit of the "sudo rule with fixed arguments" option. The broker refuses unknown subcommands before any network call. The `mctl-orch` user's `mctl-publish` and `mctl-devloop` wrappers become `exec sudo -n -u mctl-pub /usr/local/libexec/mctl-bridge/publish-broker "$@"`, so the Codex prefix rules still match the same bare command names.
4. **Publisher identity `mctl-pub`.** It owns `codex-github-app.pem` and `mctl-devloop-zitadel.pem`, both mode 0600, in `/Users/mctl-pub/.mctl-bridge/etc/`. Each also keeps its own ledger and staging directory (`publish.ts` `ledgerFile`). The broker runs `publish.ts` with `MCTL_PUBLISH_KEY_FILE` pointing there, `MCTL_PUBLISH_REPOS` set to the reviewed allow-list baked into the broker, and `--body-file` replaced by `--body-stdin`. The last change is new in `publish.ts`: the orchestrator's file is read by the caller-side wrapper and piped, so `mctl-pub` never opens a path the caller chose. The bundle and manifest paths are still caller-supplied, but `publish.ts` already treats them as untrusted. It opens them without following symlinks and copies them into staging. The broker additionally requires each path to match `^/Users/mctl-slot-[a-z0-9-]+/\.mctl-bridge/handoff/[A-Za-z0-9._-]+\.(bundle|manifest\.json)$`, which turns the existing AGENTS.md handoff rule into enforcement. `slot.sh start` grants its handoff ACLs to `mctl-pub` (configurable as `MCTL_BRIDGE_PUBLISHER_USER`, default the operator for backward compatibility) instead of `$(id -un)`.
5. **Slot-prompt broker `mctl-slot-answer`.** It runs as the operator, because the operator already holds the sudo-to-slot rule. Its interface is fixed:
   - `read <slot>`, equivalent to `slot.sh prompt` (JSON, read-only).
   - `state <slot>`.
   - `answer <slot> --hash <h> --choice yes|no|enter|down`.

   `answer` re-reads the prompt through `slot.sh prompt` and refuses with `hash_mismatch` when the hash differs, and with `truncated` when the detail is cut off. It refuses with `widening_option` when the selected or requested option text matches "don't ask again", "auto" or "always". It refuses with `dialog_not_allowed` for any dialog other than the development-channel dialog with exactly `Channels: server:mctl-bridge`, or the workspace-trust dialog for a path under that slot's own `work` directory. It then sends exactly one fixed key sequence: `1\r`, the prompt's last option number followed by `\r`, `\r`, or `\033[B`. The slot name must match `^[a-z0-9][a-z0-9-]{0,30}$` and be in `mctl:bridge:slots-allowed`. It has no `start`, `stop`, `keys` or `show`. Each answer is appended to `~/mctl-bridge/log/slot-answers.jsonl`, owned by the operator. The broker logic lives in a new `src/slotanswer.ts` so that it is unit-testable. The waker's `slotShReader` keeps calling `slot.sh state` as the operator, unchanged.
6. **Orchestrator Valkey.** `mctl-orch` gets its own copy of `orch.pw` in `~mctl-orch/.mctl-bridge/orch.pw` (mode 600). `mctl-bridge` reads it through `MCTL_BRIDGE_VALKEY_PASSWORD_FILE`. Rotating `bridge_orch` to a dedicated `bridge_orch_codex` user, separate from the waker and ingester, is a follow-up and is not required here.
7. **Thread socket and waker.** The app-server under `mctl-orch` owns `~mctl-orch/.codex/app-server-control/`. `orch-boundary.sh` grants the *operator* (and nobody else) `search` on `~mctl-orch` and `~mctl-orch/.codex`, and `search,add_file,file_inherit` on the control directory. The waker and `mctl-codex`, which stay operator launchd jobs and CLIs, point `MCTL_BRIDGE_CODEX_SOCKET` at that path. The thread's own shell would also be able to connect to the socket (same uid). That connection must be denied by the sandbox profile, which is why test T7 is a hard gate. If T7 cannot be proven, the app-server runs as `mctl-orch` while the thread shell runs under a further restricted `sandbox-exec` profile that denies `network-outbound` to `/Users/mctl-orch/.codex/app-server-control/*`. If neither holds, the result is recorded as an unmet acceptance item rather than papered over.
8. **Single writer.** A new store function `bridge_turn_lock` (or a generalized `wakelock:<thread>`) is taken by `waker.ts` wake, the reconcile `[bridge]` reminders, `codexctl.ts` `say`, and later #188 `orch_say`. It is keyed by the exact `etc/thread-id`. The lock holds the intent id and an expiry equal to the turn timeout plus 60 s. A writer that cannot take it returns `thread_busy` and never retries blindly. The human writer (Desktop or phone) cannot take the lock. That race is mitigated only by the existing `acceptsTurn` check and is documented as residual.
9. **Replay and staleness.** Brokers accept an optional `--request-id` (`TASK` regex) and an `--issued-at` timestamp. Requests older than `MAX_AGE` (default 10 min) are refused as `stale_request`. A completed request id returns its recorded result from a broker-owned journal and does not repeat the side effect. `publish.ts`'s existing ledger and head-SHA pins remain the primary idempotency mechanism. The journal adds replay detection for `ready`, `merge` and `enqueue` across sudo invocations.
10. **Documentation is enforcement.** `ops/orchestrator-AGENTS.md` gains a "Boundary (enforced)" table listing what the OS, sudoers and brokers refuse in the installed mode, and a "Convention only" list for what remains rules (review quality, operator-question etiquette, the GitHub connector). All `slot.sh prompt`/`keys` instructions are rewritten to `mctl-slot-answer read|answer`. A doc test asserts the file contains no `slot.sh keys` or `slot.sh prompt` and contains the table header.

### Variant B (fallback if G1 shows app-server cannot run under another user)

The orchestrator stays under the operator uid, with the Codex sandbox on and a Seatbelt profile. The profile denies reads of `~/mctl-bridge/etc`, `~/.config/gh` and `~/.codex/auth.json`, denies exec of `/usr/bin/sudo` and `slot.sh`, and denies connecting to `~/.codex/app-server-control/*`. The keys still move to `mctl-pub` behind the same brokers. This is materially **weaker**. The app-server process itself still runs as the operator and holds the operator's sudo rule. Any sandbox escape, misconfiguration or approval granted by mistake equals Full access. `orchestrator-AGENTS.md` must state this. #188 write enablement must not proceed on variant B without a separate owner decision.

### Threat model (summary)

| Threat | Control | Test |
| --- | --- | --- |
| External prompt injection (slot output, PR body, CI log) drives the thread to read a key or run `sudo` | uid boundary; keys owned by `mctl-pub` 0600; no sudoers entry except brokers | T1, T2 |
| Injection drives slot lifecycle or arbitrary keystrokes | no sudo route; slot-answer broker exposes no start/stop/keys | T3, T5 |
| Injection drives another thread or starts turns outside the bridge | operator socket unreachable by uid; own socket denied by sandbox | T6, T7 |
| Stale or replayed broker request; a replayed prompt answer after the prompt changed | request-id journal, max age; prompt hash re-read at answer time | T9, T5 |
| Privilege inheritance via env (`MCTL_PUBLISH_REPOS`, `BUN`, `MCTL_BRIDGE_HOME`), `PATH` or an inherited fd | sudo `env_reset`, broker `env -i`, root-owned broker paths, `closefrom` | T4 |
| Two writers start turns in one thread (waker, lead, Voice) | shared turn-writer lock on the exact thread id | T8 |
| Restart or reconnect re-grants rights (launchd job as operator, guard restarts the daemon as operator) | `codex-remote-guard.sh` is parameterised to manage the `mctl-orch` daemon via `sudo -u mctl-orch launchctl` only in the gate G4 runbook; probe rerun after every restart | T10 |
| Rollback leaves two orchestrator threads woken | one `etc/thread-id`; rollback swaps it atomically and disables the other daemon | runbook R4 |
| Loss of desktop/mobile continuity | gate G1 verifies before migration; variant B fallback | G1 evidence |

## Alternatives

1. **Sandbox profile under the operator uid only (variant B as the target).** Cheapest, and no new users. It was rejected as the target because the boundary would then rest entirely on the sandbox configuration of a process that runs as the uid holding the sudo rule and the socket. A config edit or one approved escalation undoes it. It is kept as the documented fallback, labelled weaker.
2. **A long-running socket broker daemon** (launchd, AF_UNIX, `LOCAL_PEERCRED` peer check) instead of sudo entries. It gives better request framing and allows a persistent journal and rate limits. It was dropped for now because it adds a daemon, a protocol and a restart surface that duplicate `publish.ts` argument parsing. Exact-path sudo with `env_reset` reaches the same uid boundary with the existing CLIs. It can be revisited if the broker needs rate limiting.
3. **Keep Full access and move only the keys.** This closes acceptance item 1 but not items 2, 3 or the socket. It was rejected because the owner requires no sudo, no slot lifecycle and no socket bypass.
4. **A separate Mac or VM for the orchestrator.** It gives the strongest isolation, but it breaks the local slot-answer path and the Valkey loopback binding (`bind 127.0.0.1` in `install.sh`), and it needs new hardware. Out of scope.

## Platform impact

- **Migrations.** This is a host-level change on the Mac mini only. Nothing changes in the cluster or gitops. Two new macOS users (`mctl-orch`, `mctl-pub`) and one new sudoers file are added, keys change owner, and a new orchestrator thread id is created under `mctl-orch`. The old operator thread is kept but no longer woken. Every step is an operator runbook step behind gates G1 to G5 (see tasks.md). The implementer makes no host change.
- **Backward compatibility.** The new behaviour is opt-in through install mode `MCTL_BRIDGE_ORCH_MODE=isolated`. The default stays `trusted`, which behaves as today. Old wrappers keep working in trusted mode. `slot.sh`'s publisher ACL defaults to the operator unless `MCTL_BRIDGE_PUBLISHER_USER` is set. `orchestrator-AGENTS.md` ships in two variants, or with a mode-conditional section, and the installer copies the one matching the mode, so the documentation never claims more than is enforced.
- **Resources.** A second Codex app-server takes about 150 MB (per `docs/chatgpt-orchestrator-bridge.md` resource notes). Its life is temporary during migration, and in steady state it replaces the operator one for the orchestrator. Brokers are per-call processes.
- **Risks and mitigations.**
  - *Losing phone and desktop continuity.* G1 proves it read-only first. Variant B is the fallback.
  - *Publishing outage during cut-over.* Brokers are installed and exercised in shadow (stage 2) while the old path still works. The key moves only at G3.
  - *Codex refuses a non-writable `config.toml` or rules directory.* This is detected at G1 or G2. The fallback is a root-owned `CODEX_HOME` override with only `auth.json` writable.
  - *The sudoers edit locks the operator out.* Use a separate file `/etc/sudoers.d/mctl-orch`, check it with `visudo -cf`, and do not touch the existing `mctl-bridge` file.
  - *The sandbox does not deny the own socket.* T7 is a hard gate. Without it, item 4 is reported unmet and #188 writes stay on HOLD.
  - *Residual risks.* The GitHub connector keeps the owner's admin rights. A human typing in the thread can race the writer lock. Both are documented in AGENTS.md under "Convention only".

## Owner amendment — 2026-12-06: security research gate and enforceable authority

This amendment supersedes conflicting earlier wording. Refs mctlhq/mctl-claude-remote#150/#188 and mctlhq/mctl-gitops#3294. This DevLoop approval is for research/report only. All earlier implementation tasks 1–9, host gates G1–G5/tasks 10–14, scripts, broker creation and executable tests are design candidates, not authorized execution. Authorized work: source inspection, document/ADR/test-plan preparation and sanitized existing local read-only inventory by the authorized operator/Codex (no secret contents, no changes, no starts, no live probes involving a new user or state change). No users, credentials, sudoers, ACL, launchd, thread, runtime, deployment or privilege changes. No live approvals or prompt answers. Any implementation requires a separately reviewed scope and owner GO; host migration requires separately authorized stages. No .status.yaml changes here. #188 external writes HOLD until independently verified enforcement, including native connector and all-writer controls; a weaker operator-uid sandbox or unverified capability cannot satisfy the gate.
### Revised security design invariants

Research target: dedicated constrained orchestrator identity + least-privilege runtime, independent external capability isolation and one authoritative writer admission path. Prefer a minimal narrow broker architecture, but compare authenticated Unix socket broker vs typed exact-command wrapper under distinct least-privilege identities. Do not choose a shared privileged publisher/DevLoop identity by default; separate credentials and permissions, no owner uid execution of model-controlled commands. Require trusted immutable code, interpreter, dependencies and config ancestry (including rename/replace protection of parent directories), fixed env/FD and filesystem boundaries, exact typed arguments/allowlist, no arbitrary paths, bounded request body, audit without raw secrets. Review sandbox escalation and native connector authority independently of OS user. Do not rely on a root-owned file inside an agent-writable directory, or on a documented convention, as enforcement.

Slot interaction: baseline is read-only bounded prompt status and human notification. Existing AGENTS.md conventions are evidence of local behavior only. No automated affirmative prompt/trust response in the external Bridge MVP. If needed later, design an operator-only separately authenticated grant bound to slot/session/epoch/prompt/choice/policy, expiry and single-use intent; serialize prompt observation and consume/dispatch against current prompt state, fail closed on change or uncertainty. Hash re-read alone does not close check-to-use or grant authority. Prefer a structured supported control API over keystrokes; if atomic validation/dispatch cannot be proven, no answer broker. No live permission test or answer under current grant.

Single writer: validate installed app-server behavior and current code (repo source inspection of waker.ts and codexctl.ts confirmed busy turn joining and non-dedup of clientUserMessageId; actual mini runtime UNKNOWN). All turn starts, including native UI/phone, must participate in a common authoritative arbitration or a proven mutually exclusive remote-write mode. Persist intent before RPC, require owner/fencing token and CAS terminal/renew/release, reject expired writer, hold/reconcile ambiguous accepted turns even after lease timeout, never repeat uncertain start. A Redis TTL alone is not proof of exclusivity when a native writer bypasses it. If native clients cannot be constrained, choose read-only remote bridge; preserve local operation. Test this explicitly before lifting #188 HOLD.

Every privileged broker effect: actor/task-bound capability or human grant as applicable, mandatory idempotency key and canonical digest, durable atomic claim, rate/expiry checks (server clock), state machine pending/accepted/unknown/terminal, re-read authoritative outcome for ambiguous effects, reject conflicting reuse and concurrent replay. A request ID or timestamp supplied by the model is not authorization. Publish/merge/DevLoop starts remain subject to existing governance and separately reviewed minimum permission scopes. No remote grant or approval endpoint. Analyze the native account-scoped GitHub/other connector write paths and sandbox/approval overrides; prove deny or remove from the remote-task context in an authorized future stage. If no enforced isolation, external writes remain blocked even if OS probe passes.

Split G1 read-only inventory from any sandbox/daemon/user experiment. Proposed later synthetic verification avoids live slot lifecycle commands or copying/reading real keys; use canaries with equivalent permissions, non-destructive inspection, isolated test identity, negative controls that actually disable one guard in fixture, and independently reviewed host evidence. Do not report an absent resource as DENIED. Rollback must fence both old/new writer generations before any re-enable, preserve audit/unknown outcomes, and restore only explicitly authorized previous state. No weaker variant or owner waiver replaces required technical enforcement for #188 writes in this proposal.

