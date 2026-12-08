# Tasks: issue-1395-spike-xiaozhi-stackchan-k151-as-secure-m

Research only. No task here authorizes implementation, deployment, device access, credential use, a merge, the Tier 2 implementer or the old #1395 Temporal approve path. Tasks marked **BARRIER** need a separate, explicit owner approval recorded on #1395 before they start. A, B and C (B1 #1409, B2 #1411, B3 #1412) and the PA Phase 1–4 holds of ADR 0011 are unchanged.

## D0: evidence (authorized by this research pass)

- [ ] 1. X1/D0 protocol evidence: keep the design.md source ledger (L1–L14) as the single pinned table, and re-verify each row at the pinned SHA by an independent reviewer. — DoD: every row has a repo@40-hex SHA, path or lines, and a classification. No claim about the vendor access point is classified above IMPLEMENTATION_INFERRED without a document or capture.
- [ ] 2. License ledger (depends on 1): record SPDX or "none detected" for `78/xiaozhi-esp32`, `m5stack/StackChan`, `m5stack/StackChan-BSP`, `xinnan-tech/xiaozhi-esp32-server`, `78/mcp-calculator`, `StanleyChanH/MCP2Xiaozhi`. — DoD: each repository with no license is marked "no copy, fork or run". The decision does not depend on unlicensed code.
- [ ] 3. Thin-bridge candidate review (depends on 2): read `StanleyChanH/MCP2Xiaozhi@0669797` source (not only its README) for method filtering, tool filtering, size caps and credential logging, and compare it with the bridge rules in design.md. — DoD: a table of rules met or not met. Verdict "own minimal bridge" or "pinned MCP2Xiaozhi plus wrapper", with reasons.
- [ ] 4. X2/D0 security delta (depends on 1): an independent review of threat rows D-T1 to D-T10 and of the identity statement against ADR 0011 I2, T6 and T13. — DoD: the reviewer confirms that D adds no principal, consent or scope. Disagreements are recorded as open questions, not silently fixed.
- [ ] 5. X3/D1 fixture specification freeze (depends on 3, 4): fix the bridge language (Go preferred), the case list C1–C15, the fixture files and the evidence JSON schema. — DoD: the specification is reviewed. It has no network, credentials or real identities, and it is separate from `test/xiaozhi-sim/` (#1410).
- [ ] 6. X4/D0 product validation plan (depends on 1): two read-only public use cases ("what projects are on the portfolio", "what is the latest published portfolio metric and its source"), the D4 hypothesis targets and the go/no-go thresholds for D2 to D3, hardware purchase and productization. — DoD: every number is labelled a hypothesis, and none is presented as measured.
- [ ] 7. Option matrix and decision (depends on 1–6): A/B/C/D vs Telegram-voice-first vs DEFER. Decision `REUSE_THIN_BRIDGE` (conditional) with its P1/P2/P3 blockers. — DoD: requirements.md, design.md and tasks.md agree. Independent review on the exact proposal revision.

## D1: synthetic reverse-bridge fixture (BARRIER: separate owner GO, separate from B1 #1409)

- [ ] 8. **BARRIER** Implement the D1 fixture per task 5 on its own branch under `test/xiaozhi-reverse-bridge-sim/` with its own path-filtered CI workflow (`permissions: contents: read`). (depends on 5 and the owner GO) — DoD: C1–C15 green, `evidence/d1-run.json` produced, classification `protocol_compatible_sim`. No merge without separate approval.

## D2: public-only Portfolio hardware pilot (BARRIER: separate owner GO)

- [ ] 9. **BARRIER** G-D-CRED: the owner rotates the exposed access-point credential in the vendor console and stores the new URL 0600 on the owner host only. (independent of 8) — DoD: the owner confirms rotation and the old token is recorded as burned. No token appears in any issue, log or repository.
- [ ] 10. **BARRIER** G-D-VENDOR: read and record the xiaozhi.me terms, retention, model providers and jurisdiction, and record the owner's consent to the vendor data flow for public content. (independent) — DoD: a dated ledger entry. If the terms are unreadable or unacceptable, the decision moves to DEFER.
- [ ] 11. **BARRIER** G-D-FW / G-D-PIN / G-D-EDGE: record the device firmware version from the device itself; commit a pin of ≤ 2 Portfolio read tools; confirm no MCTL component references the bridge or vendor. (depends on 8, 9, 10) — DoD: the checklist is signed off by the owner.
- [ ] 12. **BARRIER** Run the pilot for ≤ 7 days, then stop the bridge and rotate the token again. (depends on 11) — DoD: an evidence file with OWNER_OBSERVED and HARDWARE_VERIFIED rows, raw measurements, and the shutdown and rotation confirmed.

## D3–D5 (each BARRIER: separate owner GO)

- [ ] 13. **BARRIER** D3: Academy public catalog, only if a public, unauthenticated Academy tool set is confirmed (labs/mctl-academy runs `ACADEMY_MCP_AUTH: "on"`). (depends on 12) — DoD: either confirmed public tools and a pin update, or "not applicable".
- [ ] 14. **BARRIER** D4: measurement report against the task 6 targets. (depends on 12) — DoD: p50/p95 from raw samples, n stated, cost per 100 turns observed, with no extrapolation.
- [ ] 15. D5: comparison of an owner-run local bridge vs a managed multitenant transport (mctlhq/.github#451) vs defer, coordinated with #436; desk work, no build. (depends on 7; refreshed after 14 if run) — DoD: a recommendation that does not duplicate #436/#451 runtime ownership.

## Tests

- [ ] T1. Consistency: requirements.md, design.md and tasks.md name the same decision (`REUSE_THIN_BRIDGE`, conditional), the same gates (G-D-CRED, G-D-VENDOR, G-D-PIN, G-D-FW, G-D-EDGE, plus G-ID, G-DISC, G-ADR, P1-DEVICE) and the same barriers.
- [ ] T2. Ledger check: every SHA in the design.md ledger resolves (`git ls-remote` or `gh api repos/<r>/commits/<sha>`), and every cited path exists at that SHA.
- [ ] T3. Secret hygiene: `git grep -nE "xiaozhi\.me/.*token=|wss://[^ ]*token"` over the proposal finds nothing; no real Telegram id, name or handle appears.
- [ ] T4. Separation: no task modifies `test/xiaozhi-sim/`, `internal/pa/`, `internal/bridge/`, gitops `services/`, or `.status.yaml`.
- [ ] T5. (D1, only after its GO) C1–C15 pass with outbound network denied. C13 shows no token in the logs. C4/C5 show zero upstream hits.
- [ ] T6. (D2, only after its GO) The bridge refuses to start without the kill-switch file and the pin, and stops after 5 auth failures.

## Rollback

- Research artifacts: the orchestrator reverts the proposal commit in mctl-gitops (revision 1 on `main` and revision 2 on the PR #2938 branch remain recoverable). No runtime, data or deployment is affected.
- D1 (if ever approved): delete the branch or close the PR. CI-only, no deployed component.
- D2 (if ever approved): flip the kill switch (the bridge closes and does not reconnect), stop the process, rotate the vendor access-point credential in the console, and delete the local URL file. No MCTL service is involved, so nothing in the platform needs rollback.
