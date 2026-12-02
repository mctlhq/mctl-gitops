# Tasks: issue-1622-spike-pa-telegram-dictator-personal-assi

- [ ] 1. Pin sources. Record the Dictator commit (re-pin with date if newer than
  `93f3e818f3b0a1e7406341e925f794285b462f79`), the mctl-telegram main SHA, and the Hermes
  Agent tag/commit read from `NousResearch/hermes-agent`. Read only; no build, install or
  run. — DoD: section 0 of `docs/spikes/telegram-dictator-gap-analysis.md` lists all pins,
  the access date, the evidence labels and the no-install/no-copy statement.
- [ ] 2. (depends on 1) Trace Dictator components (voice/input, transport, Hermes runtime,
  proxy, credential custody, VM, networking, persistence, reconnect, grants/revocation,
  host OS integration, audit) using at least `HarnessVirtualMachine.swift`, `ProxyServer.swift`,
  `SecretStore.swift`, `EgressGuest.swift`, `TelegramPermissions.swift`, `LockdownPolicy.swift`,
  `InjectionGuard.swift`, `Journal.swift`, `RememberedAnswers.swift`, `TelegramBot/*`,
  `AgentUpdates.swift`, `IntegrityWatch.swift`. — DoD: section 1 has one subsection per
  component, each claim with `path:line` and a label, and telegrammacos-only parts marked `UNKNOWN`.
- [ ] 3. (depends on 2) Draw Mermaid diagrams: two component diagrams (Dictator; MCTL PA
  with Local Bridge variant) and two sequence diagrams (Dictator confirm-gated Telegram send;
  PA approval-card dispatch per ADR 0011). — DoD: diagrams render in GitHub preview; every
  MCTL box names a real package (`internal/pa`, `internal/pa/connector`, `internal/bridge`,
  `cmd/local`, `internal/db/audit_chain.go`, `internal/mcpui`).
- [ ] 4. (depends on 2) Build the comparative matrix and the focused comparisons (Hermes
  reuse, Loom vs MCP Apps/`internal/mcpui`, local-first vs cloud, user-owned keys, VM isolation).
  — DoD: section 3 has every row named in requirements; section 4 says "no new renderer"
  unless evidence argues otherwise, and gives reasons.
- [ ] 5. (depends on 2) Threat-model cross-walk for T1-T14 of
  `docs/agent-runtime/personal-assistant-threat-model.md`. — DoD: a table where each threat has
  Dictator evidence class (code-enforced / UI or doc only / absent / UNKNOWN) with citation,
  explicitly covering guest-side egress, non-chained journal, remembered "Always" answers,
  Full Access, host-side key injection, emergency stop (lockdown) and cross-account isolation.
- [ ] 6. (depends on 1) Licensing and dependency findings. — DoD: section 6 states the licence
  status of Dictator root (no LICENSE at the pin), `App/Licenses/hex-LICENSE`,
  `third-party/agent-desktop` (Apache-2.0 per its upstream LICENSE), Hermes Agent (from its
  upstream LICENSE at the pinned tag), and the non-public telegrammacos packages, with a
  reuse verdict.
- [ ] 7. (depends on 4, 5, 6) Prioritized gap matrix and local desktop spike verdict. — DoD:
  every row has priority, existing issue (#1028, #1048, #1320, #1395, #1398, #1506, #1589, or
  "new"), a testable proposal, S/M/L cost, and adopt/experiment/defer/reject; section 8 gives
  a justified yes/no on a separate local desktop execution spike.
- [ ] 8. (depends on 7) Draft at most four follow-up issues inside section 9 (title, goal,
  acceptance, link to gap row). Do not file them. — DoD: no duplicates of open issues; each
  draft names its owner-GO gate.
- [ ] 9. (depends on 1-8) Open one docs-only PR, `docs(spikes): Telegram Dictator PA gap
  analysis (refs #1622)`, with a merge commit. — DoD: the diff touches only
  `docs/spikes/telegram-dictator-gap-analysis.md`; `go test ./docs/...` passes unchanged.

## Tests

- [ ] T1. `go test ./docs/...` and `go vet ./...` pass with the new file present (no test
  constrains `docs/spikes/`, so this guards against accidental collateral edits).
- [ ] T2. Citation check: a script run locally (not committed) verifies that every Dictator
  `path:line` cited exists at the pinned SHA, and every mctl-telegram `path:line` exists at
  the recorded SHA.
- [ ] T3. Copy check: no fenced code block in the document contains Swift, Python or shell
  copied from Dictator (reviewer checklist item; diagrams and tables only).
- [ ] T4. Fixture hygiene: `git grep` on the new file finds no real Telegram ids, handles or
  phone numbers; personas, if any, are Alice/Bob/Carol/Dana.
- [ ] T5. Consistency: every gap-matrix row maps to an existing issue number that exists
  (checked with `gh issue view`) or is marked "new" with a matching draft in section 9.

## Rollback

Docs only. Revert the single merge commit (`git revert -m 1 <merge>`). Nothing is deployed,
flagged or migrated, so there is no runtime rollback. Draft follow-ups are not filed, so there is
nothing to close.
