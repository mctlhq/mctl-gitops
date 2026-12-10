# Design: issue-1622-spike-pa-telegram-dictator-personal-assi

This is a research spike. The only artifact it produces is one Markdown document,
`docs/spikes/telegram-dictator-gap-analysis.md`. No Go code, schema, flag,
deployment or dependency changes.

## Current state

### MCTL side (read in the clone at `94567ea44aa96a311ae99fd4564d8f945adb92c4`, 2026-12-02)

- **PA architecture.** Defined by `docs/adr/0011-personal-assistant.md` (Status:
  Proposed) and `docs/agent-runtime/personal-assistant-threat-model.md` (threats
  T1-T14, acceptance evals, residual risks). It is a dedicated Bot API bot, private
  chats only, implemented in `internal/pa/`. The config gate is `PA_ENABLED`
  (`internal/config/config.go:677`), which requires `PA_BOT_TOKEN` (`:685`).
- **Ingress.** `internal/pa/ingress.go`, `webhook.go`, `webhookmonitor.go`: webhook
  secret, `allowed_updates` limits, rejection of business/group/`via_bot` updates.
- **Connector executor.** `internal/pa/connector/` (`dispatch.go`, `dispatch_write.go`,
  `execute.go`, `mcpclient.go`, `identity.go`, `fresh.go`): the worker never holds a
  downstream credential; mctl-telegram makes every MCP call after a pre-dispatch
  re-read, and a post-dispatch re-read decides `ok` / `fenced` / `outcome_unknown`.
- **Tool pin.** `internal/pa/catalog/pin.go`, `pin.json`, `pin_phase2.json`: tools are
  pinned by schema and description hash; drift is denied.
- **Approvals.** `internal/pa/approval/approval.go` (`Binding.Validate` `:297`, `New`
  `:320`, `ConsumeRequest.Validate` `:353`), `seal.go`; standing permissions in
  `internal/pa/permissions/` and `internal/pa/permissions.go`; taint in
  `internal/pa/conversation.go` with tests `dispatch_taint_test.go`, `taint_test.go`.
- **Egress.** `internal/pa/egress/egress.go`: HTTPS-only client, host allowlist
  (`hostAllowed` `:349`), post-DNS address check (`addrAllowed` `:355`) and pinned dial
  (`dial` `:373`).
- **Output hardening.** `internal/pa/output/`, `output_guard_test.go`.
- **Audit.** Hash-chained audit log `internal/db/audit_chain.go` (ADR 0003), log
  redaction `internal/audit/redact.go`.
- **Local-first path.** Local Bridge: `internal/bridge/DESIGN.md`, `hub.go`,
  `protocol.go`, daemon `cmd/local/daemon.go`. The MTProto session lives on the
  user's machine; tg.mctl.ai relays MCP calls over a websocket with an `aud=bridge`
  JWT. The design doc itself notes the relay still sees every payload.
- **UI surfaces.** MCP Apps in `internal/mcpui/` (`app.go`, `dashboard.html`,
  `workspace.html`, `audience.html`); human-input cards in `internal/humaninput/`.
- **Hermes is already a known client.** `docs/platforms/compatibility.md:39` records
  Hermes Agent (via AgentsPodium CIMD) as "works with caveats" against tg.mctl.ai
  under the `core-readonly` profile, tracked in #1384 and #1402. That makes Hermes an
  MCP *client* of MCTL today, independent of Dictator.
- **Precedent for this spike.** `docs/spikes/assistant-builder-ui-reference.md` (#1280)
  defines the evidence labels (`VERIFIED`, `VENDOR-DOCUMENTED`, `UNTESTED`, `UNKNOWN`)
  and the pinned-SHA citation style. The new document reuses them. No test in the
  repository constrains `docs/spikes/` (grep of `*_test.go` for `spikes/` matched
  nothing), so adding a file there breaks nothing.

### Dictator side (read-only shallow clone, not built or run)

Pinned commit `93f3e818f3b0a1e7406341e925f794285b462f79` (2026-12-02 21:26 +0400).
Preliminary observations to be confirmed in the spike document:

- **Layout.** Swift package (`Package.swift`, macOS 14). Targets `HarnessCore`,
  `AgentHarnessApp`, `AgentHarness` (CLI), `DictatorTool`, `LoomWidgetKit`,
  `LoomCompileService`. It depends on `../../packages/{TGUIKit,Loom,LoomWidgets,LoomCompilerXPC,...}`,
  i.e. it only builds inside a Telegram for macOS checkout. The Telegram transport
  (`packages/LocalAgent`) and chat UI (`packages/AIAssistantUI`) named in
  `docs/architecture.md` are **not** in this repository, so they are `UNKNOWN`.
- **Isolation.** `Sources/HarnessCore/HarnessVirtualMachine.swift` uses
  Apple Virtualization.framework: vsock listener (`:19`, `:146`), optional
  `VZNATNetworkDeviceAttachment` (`:177`) when internet is on, and no network device
  when off (`:122`).
- **Key custody.** `Sources/HarnessCore/ProxyServer.swift` adds the real provider key
  on the host (`:748`, `:803`) and applies `LLMPolicy` with an allowed-model list and
  `max_tokens` cap (`:217`). Keychain ACL checks are in `SecretStore.swift:78-90`.
- **Guest egress.** `Sources/HarnessCore/EgressGuest.swift:7-21`: nftables rules
  redirect the `hermes` user's TCP to a local relay (port 3129) and DNS to 5353, and
  reject IPv6, ICMP and non-DNS UDP. The rules run inside the guest, so a root
  compromise of the guest could remove them. The spike must state this explicitly.
- **Telegram policy.** `Sources/HarnessCore/TelegramPermissions.swift`: per-action
  `allow` / `confirm` / `deny`, `fullAccess` honoured only for file `version >= 2`,
  `blockedChats`, `maxMessages = 30`; loaded through `StateSeal`.
- **Emergency stop / lockdown.** `Sources/HarnessCore/LockdownPolicy.swift`: a fixed
  service and tool allowlist (read-only Telegram, no internet except the model, no
  secrets in the VM).
- **Prompt injection.** `Sources/HarnessCore/InjectionGuard.swift` (2089 lines):
  per-session taint (`isTainted` `:431`, `taintedAnywhere` `:447`) and guarded
  approvals. This is the closest analogue to PA T5 taint.
- **Audit.** `Sources/HarnessCore/Journal.swift` is a 72-line rotating text log
  (`log` `:53`, `rotate` `:41`). There is no hash chain, so it is not
  tamper-evident in the ADR 0003 sense.
- **Remote bot.** `Sources/HarnessCore/TelegramBot/` (`TelegramBotRunner.swift`,
  `TelegramBotConfirm.swift`, `TelegramBotRules.swift`): an optional owner-paired
  Bot API bot, long-polled from the Mac, with ingress rules close to PA T4.
- **Hermes.** Pulled into the VM from `NousResearch/hermes-agent`
  (`AgentUpdates.swift:99`, checkout `:222`), with an integrity watch on Python
  `.pth`/`customize.py` injection surfaces (`IntegrityWatch.swift:773`).
- **Licence.** There is no root `LICENSE` file. `App/Licenses/hex-LICENSE` covers one
  dependency. The `third-party/agent-desktop` submodule (Vercel Labs) is declared
  Apache-2.0 in `docs/architecture.md`. The working assumption is "no licence
  granted, reference only".

### Deployed state checked

- `mctl_get_service_config(team=admins, service=mctl-telegram)`: error "service not
  found". This only means the service is not in that tenant; it is not evidence about
  any other tenant.
- `mctl_get_service_config(team=labs, service=mctl-telegram)`: image `0.160.0`, host
  `tg.mctl.ai`, port 8080, `base-service`, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/` contains `mctl-telegram` and
  `mctl-telegram-preview`. Their `values.yaml` files were not read in detail because
  the spike changes nothing deployed. Whether `PA_ENABLED` is set in production was
  **not observed** and the spike must not claim either way.
- `gh issue view` (state at 2026-12-02): #1312 CLOSED, #1088 CLOSED; #1028, #1048,
  #1320, #1395, #1398, #1506, #1589 OPEN. Their linked design documents were not
  read in this investigation.

## Proposed solution

Write `docs/spikes/telegram-dictator-gap-analysis.md` with this fixed structure:

0. **Evidence limitations and pins.** Dictator SHA, mctl-telegram SHA, Hermes tag
   (if read), access date; labels `VERIFIED` / `VENDOR-DOCUMENTED` / `UNTESTED` /
   `UNKNOWN`; the statement that nothing was installed, run or copied. Quotes stay
   minimal and attributed, with no copied code blocks.
1. **Dictator component trace.** One subsection per item in issue research step 1
   (voice/input, Telegram-local transport, Hermes runtime, model proxy, credential
   custody, virtualization, networking, persistence, reconnect, grants/revocation,
   host OS integration, audit). Each subsection gives `path:line` and a label.
2. **Diagrams.** Mermaid (renders on GitHub, no new tooling):
   - Dictator component diagram: Telegram.app, `agent.sock`, host harness and proxy,
     VM with Hermes, vsock 8080/8642, Keychain, OpenRouter.
   - MCTL PA component diagram: Bot API webhook, `internal/pa`, managed runtime
     worker, connector executor, catalog MCP servers, audit chain; plus the Local
     Bridge variant.
   - Two sequence diagrams: a Dictator turn with a Telegram send that needs
     confirmation, and a PA turn with an approval card (ADR 0011 dispatch steps).
3. **Comparative matrix** of capability parity, gaps, interoperability and
   trade-offs, with the rows listed in requirements.
4. **Focused comparisons:** Hermes (reusable harness or reference only), Loom vs
   A2UI/MCP Apps (`internal/mcpui`; no new renderer by default), local-first vs
   cloud runtime (Local Bridge relay caveat), user-owned model keys, VM isolation.
5. **Threat model cross-walk.** A table of T1-T14 against Dictator evidence, with
   these values: code-enforced / UI toggle or doc only / absent / UNKNOWN. Known
   preliminary points:
   - guest-side egress rules (T9);
   - a non-chained journal (T12);
   - an "Always" remembered-answer mechanism that PA deliberately forbids from
     approval cards (T7, ADR 0011 standing permissions);
   - Full Access mode (T7/T8);
   - host-side key injection (T3, stronger than PA for key custody because the key
     is user-owned).
6. **Licensing and dependencies.** Dictator (no root licence), agent-desktop
   (Apache-2.0), hex licence, Hermes (to be read upstream), and the telegrammacos
   packages. Verdict: no code reuse.
7. **Prioritized gap matrix.** Each row has priority, existing issue,
   testable proposal, cost (S/M/L), and adopt / experiment / defer / reject.
   Candidate rows to evaluate, not pre-decided:
   - user-owned model key via host proxy: experiment, new or #1048;
   - Telegram-local AI chat surface: defer, #1028;
   - voice notes into PA: experiment, #1395;
   - automations and background tasks: map to #1398;
   - dashboards and widgets via MCP Apps instead of Loom: #1589;
   - lockdown or emergency-stop parity with PA switches: adopt as test, T11;
   - remembered "Always" answers: reject, conflicts with T7;
   - Hermes as PA runtime: reject or defer;
   - adversarial regression for injection paths: #1506;
   - approval binding parity: #1320.
8. **Local desktop execution spike verdict.** Justified or not, with criteria:
   demand, the residual risks Local Bridge already carries, and what a VM adds over
   the `cmd/local` daemon.
9. **Draft follow-up issues** (at most 4; title, goal, acceptance), not filed.

Why a single document in `docs/spikes/`: it matches the #1280 precedent and stays
reviewable as one PR. It also keeps the evidence pinned next to the code it
compares, and it cannot affect runtime.

## Alternatives

- **Write the analysis as an ADR (0012).** Dropped. An ADR records a decision, and
  the issue explicitly forbids changing architecture in this task. A later ADR can
  cite the spike if the owner gives GO.
- **Prototype a local VM runner (Virtualization.framework or similar) to measure
  isolation directly.** Dropped. It is out of scope ("no installing Dictator, no
  implementation"), and the issue asks only whether such a spike is *justified*.
- **Put the analysis only in the GitHub issue or a gist.** Dropped. It would not be
  versioned next to the PA code it cites, and the citations would rot without a
  pinned path.

## Platform impact

- **Migrations:** none. **Backward compatibility:** unaffected; docs only.
- **Resources:** none at runtime. CI only renders Markdown.
- **Risks and mitigations:**
  - *Copyright.* Dictator has no licence grant. Mitigation: no code blocks copied,
    only short attributed quotes and path references.
  - *Stale evidence.* Dictator `main` moves fast (the pinned commit is from the day of
    investigation). Mitigation: every claim is tied to the pinned SHA, and the
    document states its access date.
  - *Overclaiming.* Code outside the public repo (LocalAgent, AIAssistantUI, Loom) is
    labelled `UNKNOWN`, never `VERIFIED`.
  - *Public repo hygiene.* No real Telegram identifiers or accounts are used (see
    `.claude/CLAUDE.md` safety rules).
  - *Roadmap drift.* Recommendations only point at issues. Nothing is filed or
    changed without owner GO.
