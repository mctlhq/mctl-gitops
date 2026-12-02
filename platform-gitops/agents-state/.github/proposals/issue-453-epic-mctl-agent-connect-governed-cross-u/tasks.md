# Tasks: issue-453-epic-mctl-agent-connect-governed-cross-u

- [ ] 1. Pin evidence. Record the 40-hex `main` SHA and read date for `mctlhq/.github`, `mctl-api`, `mctl-agents`, `mctl-claude-remote`, `mctl-telegram` and `mctl-gitops`. Read every issue listed in #453 and its state. DoD: D1 table in `docs/spikes/agent-connect-native-mcp.md`. Unreadable items are marked `unknown (not observed)`.
- [ ] 2. Current-state and duplicate map (depends on 1). DoD: D2 has one row per issue (claude-remote#107/#108/#146; .github#281/#311/#437/#181/#375/#236/#237/#405/#407/#309/#451/#393/#427/#428; mctl-telegram#1312/#1320; mctl-agents#891; mctl-gitops#2278) with state, owner, reuse and must-not-duplicate. It includes the deployed facts: `labs/claude-remote` `replicaCount: 0` (paused 2026-10-29), and the PA and managed workers being platform runtimes.
- [ ] 3. Three-capability split (D3) (depends on 2). DoD: published retrieval, async inbox and fresh answer are each defined with prerequisites and the weakest host path.
- [ ] 4. Native-host capability matrix (D4) (depends on 1). DoD: separate rows for Claude Code CLI, Claude desktop/web, Codex CLI/IDE and Codex cloud/ChatGPT. Columns per requirements. The ladder is steps 1a-4 from `docs/spikes/agent-client-compatibility.md` plus steps 5-7. Every cell is PASS/FAIL/UNKNOWN with a source and access date or version. Nothing was executed.
- [ ] 5. Provider-policy matrix (D5) (depends on 1). DoD: rows for Anthropic subscription, Anthropic API, OpenAI ChatGPT/Codex (SIWC) and OpenAI API. Cross-principal and commercial cells are sourced or UNKNOWN. The matrix is cross-referenced to mctl-agents#891 and mctl-gitops#2278, and states that standing consent is not a policy exemption.
- [ ] 6. Authorization, snapshot and request-lifecycle model (D6-D8) (depends on 2). DoD: covers principals, invitation, default-deny `agent.context.query` grant fields, authority revision, the four checkpoints, the snapshot contract, the eight request states, lease/fence, the revocation window, loop and hop limits, the no-recall statement, and the per-host isolation requirement that blocks live mode.
- [ ] 7. Minimal tool surface and reuse mapping (D9) (depends on 2, 6). DoD: `ask_project`, `agent_status`, `agent_inbox`, `agent_reply` and snapshot publish/read are each mapped to an existing equivalent (mctl-api#868 WorkItems/intents) or marked as a gap. Invite/grant/revoke are trusted-UI only.
- [ ] 8. Optional reference model (depends on 6). DoD: `docs/spikes/agent-connect-native-mcp/model.py`, `fixtures/` (a synthetic two-document snapshot and a withheld fact) and `tests/`. Stdlib only. Passes `python3 -I -m unittest discover -s docs/spikes/agent-connect-native-mcp/tests -v`. Labelled `[REF]`.
- [ ] 9. Acceptance plan (D10) (depends on 3, 6, 7). DoD: the two-computer golden path, the five pilot checks, the negative tests, metrics and proposed thresholds. All results are `not-run`, and a separate pilot GO is required.
- [ ] 10. Decomposition and proposed verdict (D11-D12) (depends on 4, 5, 7, 9). DoD: a follow-up table with owner repo, dependency, required GO and existing issue, with no issues created. One proposed verdict, chosen by the stated rule. `NATIVE_MCP_AUTONOMOUS_READY` is excluded while #891/#2278 are unresolved.
- [ ] 11. Manifest and index (depends on 10). DoD: `roadmap/spikes/agent-connect-native-mcp.yaml` (`lifecycle: proposed`, the five outcomes, `execution.devloop: true`, `evidence.report`, and a header comment about the epic-root rebind). An `AGENTS.md` `# Spikes` entry. `python3 roadmap/scripts/validate.py` passes.

## Tests

- [ ] T1. `python3 roadmap/scripts/validate.py` passes with the new manifest.
- [ ] T2. `python3 -m unittest discover -s roadmap/tests` passes, including `test_committed_corpus`.
- [ ] T3. Reference model tests pass offline. They cover: uninvited principal denied; third principal denied before delivery; other project denied; revoked grant stops queued and new work; revoke between claim and release fences the result; expired grant; changed authority revision; forged sender; duplicate delivery is idempotent; out-of-snapshot question returns insufficient evidence; withheld fact not disclosed; offline recipient gives explicit status, then success after reconnect; ambiguous crash gives `outcome_unknown` with no retry; hop limit stops loops.
- [ ] T4. Mutation check: disabling each of the four authorization checkpoints in `model.py` makes at least one test fail.
- [ ] T5. Report lint by review: every matrix cell has PASS/FAIL/UNKNOWN and a source. No secrets, tokens, account IDs or transcripts appear in the report or fixtures.

## Rollback

Documentation-only change. Revert the PR: remove `roadmap/spikes/agent-connect-native-mcp.yaml`, `docs/spikes/agent-connect-native-mcp.md`, `docs/spikes/agent-connect-native-mcp/` and the `AGENTS.md` line. No runtime, gitops or issue state is changed, so nothing else needs undoing.
