# Skills over MCP and Elicitation: governed research and PoC scope recommendation (spike #397)

## Context
Issue #397 asks for a research-only spike on whether server-delivered Skills over MCP (SEP-2640, ext-skills, public beta in Claude) and MCP Elicitation (form/URL modes, task input) can be adopted by mctl without a second registry, executor, queue or UI platform. It aligns with #393 (Agent-Native, UI-Optional MCTL), must not duplicate Tasks spike #41 or pilot mctlhq/mctl-api#284, and keeps their review, digest and MFA gates. Owner granted GO_RESEARCH on 2026-12-04 and on 2026-12-16 extended it (GO_RESEARCH + AMEND) with upstream MCP Skills aggregation and passthrough through a gateway, benchmarked against Cloudflare MCP Portals (https://developers.cloudflare.com/changelog/post/2026-12-14-mcp-portals-skills/); the downstream executable PoC is mctlhq/mctl-api#1260, blocked until this research is independently reviewed and explicitly authorized.

The output is a pinned, evidence-based report (ADR-style), capability matrix, fixture/negative-test plan, one minimal read-only Telegram digest skill candidate, a per-extension verdict (ADOPT_THIN_ADAPTER | BOUNDED_PILOT | DEFER), the approval-vs-input boundary, a bridge keep/replace matrix, and a scope recommendation for #1260. The proposal stops at `proposed`.

## User stories
- AS the platform owner I WANT a per-extension verdict with evidence SO THAT I can authorize or defer #1260 without guessing.
- AS a security reviewer I WANT tenant isolation, integrity, revocation and no-extra-authority rules specified and testable offline SO THAT a skill cannot widen tool grants.
- AS an mctl-api maintainer I WANT a thin adapter feasibility finding over the existing /mcp, GitOps catalog and platform-skill tools SO THAT no second registry is built.
- AS the platform owner I WANT to know whether upstream Skills can be aggregated or passed through a gateway without a second catalog or policy plane SO THAT I can compare that with the thin native adapter.
- AS an operator I WANT a host/runtime matrix separating documented, fixture-tested and real-host-proven SO THAT product GA is not read as SDK or host compatibility.

## Acceptance criteria (EARS)
- WHEN the report is written THE SYSTEM SHALL pin the Skills spec (SEP-2640 / modelcontextprotocol/ext-skills), the Elicitation spec revision, SDK versions and code SHAs of mctl-api, mctl-telegram, mctl-agents, mctl-gitops, mctl-claude-remote, and mark every unverified item `unknown`.
- WHEN a code fact is cited THE SYSTEM SHALL cite a commit SHA and path, and state whether it was read in a checkout or only seen through code search (code search is not runtime proof).
- WHEN the matrix covers hosts THE SYSTEM SHALL list Claude chat, interactive Claude Code (>=2.1.331), claude -p, Agent SDK, GitHub Actions, custom base URL, ChatGPT, Codex, Antigravity, Grok Bot and Personal Assistant, with Direct and Cloudflare Portal rows separate, each cell marked documented, fixture-tested, real-host-proven or unknown.
- WHILE no live run has been authorized THE SYSTEM SHALL record headless, SDK and custom-base-URL hosts as unsupported per Claude docs and all others as unknown unless documented.
- WHEN the Telegram digest candidate is specified THE SYSTEM SHALL use synthetic data only, be read-only, versioned, carry an immutable content hash, contain no executable attachments or secrets, and grant no tools beyond the caller's existing scopes.
- WHEN the offline fixture plan is written THE SYSTEM SHALL include negative tests: malicious skill text, cross-tenant list/get/direct-URI read, changed content under the same version, missing capability negotiation, unsupported host, path traversal in references, revoked/disabled skill on next fetch, and stale cache.
- WHEN a skill list, get and direct resource read occur THE SYSTEM SHALL require authorization equivalence across all three and every referenced file.
- IF a skill instruction asks for broader tool access THEN THE SYSTEM SHALL ignore it; policy is enforced server-side and skill text stays untrusted.
- WHEN Elicitation is mapped THE SYSTEM SHALL map form, URL mode and task input onto canonical HumanInputRequest/Response (#42; mctl-agents#333, mctl-api#261, mctl-telegram#571), checking actual implementation evidence rather than roadmap text.
- IF an Elicitation answer or tasks/update is received THEN THE SYSTEM SHALL treat it as information only, never as GO, approval or MFA; digest-bound human authorization stays on the existing decide page.
- WHEN a task is `input_required` THE SYSTEM SHALL require nonempty inputRequests (#41 finding), and external approval wait remains `working`.
- WHEN the bridge comparison is written THE SYSTEM SHALL produce a keep/replace matrix for mctl-claude-remote (#107/#127/#130/#188) listing status/result polling as replaceable candidates and process/session/PTY/context, artifact handoff, credential isolation and approvals as kept; no bridge rewrite.
- WHEN verdicts are given THE SYSTEM SHALL use only ADOPT_THIN_ADAPTER, BOUNDED_PILOT or DEFER per extension (Skills, Tasks reuse, Elicitation) and keep #41's canonical vocabulary.
- WHEN #1260 scope is recommended THE SYSTEM SHALL list the adapter methods (capability advertisement, skills/list, skills/get, resources/read, optional directory read only if needed), gates, and explicit non-goals.
- WHEN aggregation or passthrough is researched THE SYSTEM SHALL verify the 2026-12-14 Cloudflare announcement against primary documentation and pin what it actually provides, inventory the existing MCTL gateway and portal routing and authorization, and reuse the existing catalog and policy plane.
- WHEN aggregation or passthrough is specified THE SYSTEM SHALL cover capability negotiation, deterministic namespaces and collision handling, upstream OAuth grants and tenant isolation, supporting-file URI routing, provenance and digests, cache and revocation, direct URI authorization, malicious instructions and unsupported-host fallback, with synthetic multi-upstream tests.
- WHEN verdicts are given THE SYSTEM SHALL compare thin adapter, bounded pilot and defer for both the native catalog and the aggregation case, and SHALL reach each verdict only from evidence recorded in the report.
- WHEN a fact concerns another MCTL repository THE SYSTEM SHALL read that repository at a pinned commit; `unknown` is allowed only when the read was attempted and failed, with the failure recorded. A fact that a pinned read cannot establish (deployed routing, host behaviour) is recorded as `unverified` with the check that was made.
- WHEN #1260 is discussed THE SYSTEM SHALL keep it limited to the native catalog PoC with its existing approval gates; aggregation is not added to it.
- WHILE this spike is open THE SYSTEM SHALL make no code, deployment, runtime flag, account-linking, real Telegram data, credential, paid test or implementer change, and SHALL leave File Uploads to #423.

## Out of scope
- Implementation, proposal acceptance, deployment, feature flags, MFA approval, account linking, real Telegram data or sends, credential changes, paid external tests.
- File Uploads (#423), Tasks spec research (#41, #405), executable pilot (#284), shared evidence index (#393), Skills program (#406), Elicitation program (#408).
- A second registry, marketplace PoC infrastructure, workflow engine, queue, or UI platform; bridge rewrite.

## Open questions
- Is the exact pinned SEP-2640 revision and whether Claude's beta implements `skills/list`/`skills/get` methods or only resources under a `skill://` convention? Not verifiable from this clone; the report must pin it from ext-skills at investigation time.
- Which Go MCP SDK version does mctl-api use and does it expose extension negotiation? mctl-api source was not in the clone; unknown here.
- Does mctl-telegram's MCP surface (0.175.2 deployed per labs/mctl-telegram values.yaml) support elicitation today? Not verified.
- Which tenant hosts the digest skill fixture (synthetic only, so a fixture tenant, not a real one)?
