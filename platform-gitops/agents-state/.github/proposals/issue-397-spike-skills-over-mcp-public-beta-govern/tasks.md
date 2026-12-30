# Tasks: issue-397-spike-skills-over-mcp-public-beta-govern

- [ ] 1. Pin specs and code: fetch ext-skills SEP-2640, Elicitation and Tasks spec revisions; record SDK versions and commit SHAs for mctl-api, mctl-telegram, mctl-agents, mctl-gitops, mctl-claude-remote, marking read method — DoD: evidence table with no unmarked cells.
- [ ] 2. Inventory actual MCP implementations (extension negotiation, scope filters, resources, prompts, skill catalogs) by reading checkouts — DoD: per-service table; unknown where unread.
- [ ] 3. Specify the thin adapter (capability advertisement, skills/list, skills/get, resources/read, optional directory read) with authorization equivalence, digest, provenance, revocation, cache semantics (depends on 1, 2) — DoD: design section reviewable against ext-skills.
- [ ] 4. Define the synthetic Telegram digest skill and screen up to three read-only platform skills from the catalog (depends on 3) — DoD: candidate chosen, metrics and rubric defined.
- [ ] 5. Write offline fixture plan and negative tests extending `docs/spikes/agent-client-compatibility` probe layout (depends 3) — DoD: fixtures run offline deterministically.
- [ ] 6. Map Elicitation form/URL/task input to HumanInputRequest/Response; verify #42, mctl-agents#333, mctl-api#261, mctl-telegram#571 implementation state; write approval-vs-input boundary (depends 1, 2) — DoD: boundary table, evidence per row.
- [ ] 7. Host/runtime matrix, Direct vs Portal separated (depends 1) — DoD: every cell documented/fixture/real/unknown.
- [ ] 8. Bridge keep/replace matrix vs mctl-claude-remote #107/#127/#130/#188 — DoD: matrix, no rewrite proposed.
- [ ] 8a. Verify the 2026-12-14 Cloudflare MCP Portals Skills announcement and inventory current gateway/portal routing and authorization (depends 1, 2) — DoD: dated primary-source facts and a routing table, `unknown` only with a recorded failed read.
- [ ] 8b. Compare no aggregation, portal passthrough and thin adapter across the criteria in design step 9; define synthetic multi-upstream fixtures (depends 3, 8a) — DoD: comparison table, every criterion filled or marked with the failed check.
- [ ] 9. Write ADR with evidence-based per-extension verdicts, ownership boundaries, #1260 scope recommendation and gates (depends 3-8b) — DoD: verdicts use only ADOPT_THIN_ADAPTER/BOUNDED_PILOT/DEFER; references #41/#284/#393/#42/#376.
- [ ] 10. Open the report PR, stop at proposed, request independent review (depends 9) — DoD: no implementer started.

## Tests
- [ ] T1. Malicious skill text requesting extra tools gains no authority.
- [ ] T2. Cross-tenant list, get and direct-URI read all denied identically.
- [ ] T3. Content changed under same version fails digest check.
- [ ] T4. Missing capability negotiation falls back to tools/prompts baseline.
- [ ] T5. Unsupported host reported unsupported, not failed.
- [ ] T6. Path traversal in reference rejected.
- [ ] T7. Disabled skill absent on next fetch; stale cache behavior documented.
- [ ] T8. Elicitation answer or tasks/update never produces an approval; input_required without inputRequests rejected.
- [ ] T9. Two upstreams with the same skill name stay distinct and resolve deterministically.
- [ ] T10. One upstream's grant or tenant cannot list or read another upstream's skills or supporting files, including by direct URI.
- [ ] T10a. Two tenants of the same upstream: one cannot list or directly read the other's skills or supporting files.
- [ ] T11. A revoked upstream grant removes its skills on the next fetch.

## Rollback
Docs and fixtures only: revert the report PR. No runtime, flag or deployment state to undo.
