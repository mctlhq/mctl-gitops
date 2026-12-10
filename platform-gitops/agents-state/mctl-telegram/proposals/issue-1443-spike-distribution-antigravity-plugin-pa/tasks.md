# Tasks: issue-1443-spike-distribution-antigravity-plugin-pa

- [ ] 1. Pin upstream sources in `docs/reports/antigravity-plugin-spike.md`.
  - Scope: the five URLs from the issue plus https://antigravity.google/docs/mcp-apps/ and https://antigravity.google/docs/plugins?tab=cli. For each, record the retrieval date, verbatim short excerpts, and the App or CLI version when it is stated (App v2.34.0+ for MCP Apps; spec date 2026-01-26).
  - DoD: every S0 to S7 claim is tagged `documented (URL, date)` or `unknown`. The Marketplace eligibility, review, branding, privacy and geography gaps are listed as unknown.
- [ ] 2. Add `.antigravity-plugin/plugin.json` and a root `mcp_config.json`, as shown in design.md. Reuse `assets/mctl-assistant.svg` and leave the root `plugin.json`, `mcp.json` and the README Cursor section unchanged (depends on 1).
  - DoD, local only, no sign-in: pinned `agy plugin validate --json .` succeeds with only exactly documented multi-tool ignored/shadowing warnings; selected manifest and root component/logo paths verified. Strict validation succeeds on a clean minimal staged bundle. Any unexplained loader mismatch is HOLD, not an undocumented fallback.
- [ ] 3. Optional read-only skill `skills/telegram-readonly/SKILL.md` with `disable-model-invocation: true`, covering only `list_dialogs`, `get_messages`, `search_messages` and `telegram_dashboard` (depends on 2).
  - DoD: skill passes validation under task 2 policy and names no write or admin tool.
- [ ] 4. Version ownership: add an `extra-files` json entry for `.antigravity-plugin/plugin.json` `$.version` to `release-please-config.json`, and set the initial version to the current release `0.152.0` (depends on 2).
  - DoD: a release-please dry run shows the manifest bump alongside `CHANGELOG.md`.
- [ ] 5. Packaging test `docs/antigravity_plugin_test.go` (depends on 2, 3, 4).
  - DoD: it enforces the manifest and secret invariants and the version match from requirements.md, and it fails on a seeded bad fixture (token in headers, wrong url, more than 3 prompts, a write tool in SKILL.md).
- [ ] 6. Visibility invariant test in `internal/mcp` (independent).
  - DoD: inventory records current visibility; test negative server-side authorization on model/app helpers under CLI-like exposure, including no-scope/read-only calls. No unsafe app-only helper becomes model-visible merely to pass this test; fail closed or HOLD affected host.
- [ ] 7. Optional CI job `plugin-validate` in `.github/workflows/build.yml`, gated on a pinned `agy` binary with a checksum (depends on 2).
  - DoD: pinned job captures validator exit status and parses complete JSON; fails malformed/missing output, all errors and unexpected warnings. Filter only exact documented other-tool warnings and verify selected manifest. Negative fixtures cover erroneous allowlist, missing manifest and unexpected warnings. Strict validate a clean staged bundle. If unavailable emit SKIPPED, never PASS; no release-ready claim until a pinned run.
- [ ] 8. Funnel label: recognize only exact verified Antigravity callback host(s) in `connectfunnel.ClientLabel`; do not change OAuth admission (independent).
  - DoD: tests cover both exact candidate hosts, only verified hosts classified `antigravity`, Gemini/loopback/lookalike hosts `other`. No new PII or secrets in telemetry.
- [ ] 9. README "Antigravity plugin (GitHub install)" section and a short `internal/web/platforms.html` subsection (depends on 2).
  - Content: install, sign-in with Read only, first read, disable, uninstall, revoke on the manage page, and rollback to the manual MCP config. Each step is marked "documented, not yet observed".
  - DoD: `internal/web/platforms_test.go` and `docs/compatibility_test.go` pass, and the Antigravity rows stay `not tested` / `UNMEASURED`.
- [ ] 10. Test plan and evidence template in the spike report (depends on 1).
  - Matrix: App and CLI install/sign-in/read/refused write/refresh/revoke/reinstall/reauthorization, manual launch `{}` and fallback. Before live validation, compare exact callback, client_id, Origin and scope ceiling with deployed admission. Google documents `https://antigravity.google.com/oauth/callback`; GitOps has `antigravity.google`. Record mismatch, require separately approved narrow admission fix if needed; no production change here.
  - Test account lifecycle: create a disposable account, use synthetic peers only, revoke, delete.
  - Also record the observed client_id (CIMD or DCR) against the `MCP_CLIENT_PROFILES` record, and a redaction checklist.
  - Reuse #650 and mctlhq/.github#376 for the App render cells.
  - DoD: the plan is complete and marked `requires separate GO`. No live run is part of this task.
- [ ] 11. Marketplace packet draft, with no submission (depends on 1, 9, 10).
  - Contents: an eligibility checklist; a draft listing with limitations and an "unofficial" disclaimer; support, privacy and security links; screenshots marked "pending recorded run"; owner decisions (publisher identity, trademark positioning, interest-form submission).
  - DoD: the packet is reviewable by the owner, and nothing is sent externally.
- [ ] 12. Disposition and growth hypothesis in the spike report (depends on 1 to 11).
  - Disposition: GO_GITHUB_FIRST, with the exit criteria to GO_MARKETPLACE_PREPARATION.
  - Thresholds: at least 60% first call within 5 minutes, and at least 30% day-7 return, with a 28-day baseline and stated attribution limits.
  - DoD: an independent review on the exact revision has no open P1 or P2 issues.

## Tests

- [ ] T1. `go test ./docs/ -run AntigravityPlugin`: the manifest's required fields, the canonical url, the absence of secrets, at most 3 prompts, the logo path exists, and the version equals the latest CHANGELOG release.
- [ ] T2. Negative fixtures for T1: a `headers` block, a `variables` credential, a non-canonical url, a JWT-shaped string, a phone-shaped string, and `send_message` in SKILL.md. Each must fail.
- [ ] T3. `go test ./internal/mcp/ -run Visibility`: inventory plus server-side negative authorization on CLI-exposed helpers. Never widen visibility or scopes to satisfy the test.
- [ ] T4. `go test ./internal/connectfunnel/`: the `antigravity` label mapping, including the lookalike and Gemini hosts.
- [ ] T5. `go test ./internal/web/ ./docs/`: the platforms page and compatibility docs stay truthful (no `works` without an evidence link).
- [ ] T6. Pinned validator on repository root with exact documented-warning filtering, strict clean-bundle validation and negative fixtures; skipped is not PASS.
- [ ] T7. Live App and CLI matrix from task 10, only after a separate owner GO, with redacted evidence.

## Rollback

- All changes are repository files. Revert the PR (a merge-commit revert), or delete `.antigravity-plugin/`, `mcp_config.json` and `skills/telegram-readonly/`. The root `plugin.json`, `mcp.json` and the Cursor flow are untouched.
- Remove the `extra-files` entry from `release-please-config.json`.
- The funnel label revert leaves stored rows valid. Old `antigravity` rows remain as a bounded label.
- Users can recover with `agy plugin disable mctl-assistant` or `agy plugin uninstall mctl-assistant`, then revoke on `https://tg.mctl.ai/telegram/connect/manage`, then fall back to the manual MCP config pointing at `https://tg.mctl.ai/mcp`.
- Server-side cutoff, if ever needed, requires an independently reviewed operator plan covering exact admitted clients, token revocation and refresh behavior; do not assume removing a host automatically revokes issued tokens.
