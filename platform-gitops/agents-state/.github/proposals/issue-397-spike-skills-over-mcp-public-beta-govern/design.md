# Design: issue-397-spike-skills-over-mcp-public-beta-govern

## Current state
- This repo (`mctlhq/.github`, HEAD c394fb598d615f5f3ec6c7c5ee744802ec3cf372) holds spike reports under `docs/spikes/` (e.g. `agent-client-compatibility.md`, `mcp-gateway-g0.md`, `agent-connect-native-mcp.md`, `agent-governance-decision-assurance.md`). Spike conventions are in `AGENTS.md` and `.github/ISSUE_TEMPLATE/spike.yml` (Source/Question/Outcomes/Lifecycle/Related/Why mctl; labels `spike:scout`, `agents:intake`).
- `docs/spikes/agent-client-compatibility.md` and `docs/spikes/agent-client-compatibility/probe.py` already probe `https://api.mctl.ai/mcp` with `tools/call mctl_list_platform_skills`, `mctl_read_platform_skill` and `prompts/get platform-skill`, with an offline fixture and test layout. This is the reuse point for a Skills fixture; it does not test Skills or Elicitation negotiation.
- Existing skill delivery is via tools and a prompt (platform skills catalog), plus local sync. Per the issue, evidence (code search only, not runtime proof): mctl-api@ff2924a7 `internal/mcp/server.go`, `internal/api/handlers_platform_skills.go`; mctl-gitops@c103f48b `platform-gitops/platform-skills/catalog`, `scripts/workstation/sync-platform-skills.sh`; mctl-agents@f565f693 `orchestrator/service_skills.py`, `docs/agent-inventory.yaml`. I did not read these sources; they are not in the clone.
- The mctl-gitops checkout shows `platform-skills/catalog` with 11 skills (archify-diagrams, argocd-health-remediation, devloop-ownership-roles, git-flow, mcp-troubleshooting, mctl-demo-walkthrough, mctl-platform, review-watch, rotate-org-secret, switch-agent-model, tenant-safe-cleanup), `platform-skills/bindings`, and `policy.yaml` with empty `tenantAllowlist`/`tenantDenylist`. Candidates for "up to three read-only platform skills" must be screened from these (e.g. mcp-troubleshooting, git-flow, mctl-platform look read-only; rotate-org-secret, tenant-safe-cleanup, switch-agent-model are not candidates).

Deployed state checked:
- `$MCTL_GITOPS_ROOT/platform-skills/catalog` listing: 11 skills as above.
- `$MCTL_GITOPS_ROOT/platform-skills/policy.yaml`: empty allow/deny lists.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: image tag `0.175.2`; the Personal Assistant stage is documented there (mctl-telegram#1539).
- `services/` has no mctl-api directory under admins/labs listings I read; mctl-api deployed config NOT observed. mctl MCP read tools and the mctl-api, mctl-telegram, mctl-agents, mctl-claude-remote sources were not read; SDK versions are therefore unknown.

## Proposed solution
Deliver the research as `docs/spikes/skills-over-mcp-elicitation.md` plus an offline fixture dir, mirroring `agent-client-compatibility`. No runtime change.

1. Evidence pinning: a table of spec revisions (ext-skills SEP-2640, Elicitation, Tasks 2026-07-28), SDK versions per service, code SHAs, each with read method (checkout / code search / not observed).
2. Skills design (thin adapter, recommended for #1260): on the existing mctl-api `/mcp`, advertise the Skills extension in capabilities only when negotiated; serve `skills/list`, `skills/get` and `resources/read` from the existing GitOps catalog and the same authorization path as `mctl_list_platform_skills`/`mctl_read_platform_skill`. Every skill version carries an immutable version and sha256 digest over canonical content incl. references; publisher provenance is the GitOps commit. Directory read only if a reference file cannot be inlined. Authorization equivalence: list, get, direct URI and each reference run the same tenant/visibility check; deny returns not-found. Revocation/disable takes effect on the next fetch; already downloaded content cannot be recalled, so cache TTL and digest check are documented. No executable content; skill text is untrusted model input and grants no tools (server policy only).
3. Candidate: a synthetic read-only Telegram digest skill (fixture tenant, synthetic messages), plus up to three read-only platform skills screened from the catalog, compared against baseline (explicit tools, `platform-skill` prompt, local sync). Metrics: discovery success, load latency, tokens of descriptor vs body, answer correctness against a fixed rubric, fallback success when negotiation is missing.
4. Elicitation: form mode maps to HumanInputRequest type free_text/single_choice/structured; URL mode maps to out-of-band link (the existing decide page for authorization). Three classes are kept apart: clarification (information), client approval (UX confirmation, not authority), and digest-bound MFA authorization (decide page only). tasks/update and form answers are never GO. `input_required` needs nonempty inputRequests; external approval wait stays `working` (#41).
5. Verdicts (proposed, for reviewer): Skills = BOUNDED_PILOT (thin adapter on mctl-api, read-only, fixture first; real host only interactive Claude Code >=2.1.331 after approval); Elicitation = DEFER for authorization, BOUNDED_PILOT only for clarification mapping onto HumanInputRequest, pending verification of #42 implementation; Tasks reuse = per #41/#284, unchanged.
6. Bridge matrix (mctl-claude-remote): possibly replaceable = status/result polling; kept = local process/session/PTY/context, artifact handoff, credential isolation, approvals.
7. Host matrix: all hosts default `unknown` except Claude docs claims (headless/SDK/custom base URL unsupported; Code >=2.1.331 documented). Direct and Portal separate.
8. #1260 recommendation: scope to adapter methods above, fixture-first, feature behind an existing-style flag decided by that issue (not here), gates: independent review of this spike, explicit owner authorization.

## Alternatives
- Standalone skills registry/marketplace service: rejected; duplicates GitOps catalog and violates "no second registry".
- Prompts/resources only (no extension): kept as the fallback baseline and measured, not chosen as the target, since it gives no discovery contract.
- Plugin/local sync only (`sync-platform-skills.sh`): remains the fallback for unsupported hosts; does not serve tenants remotely.
- Treat Elicitation URL/form as approval: rejected; breaks the digest-bound MFA gate.

## Platform impact
- No migration or runtime change in this spike; docs and offline fixtures only.
- Risks: spec still beta (mitigate by pinning revision and capability negotiation); product GA mistaken for SDK support (mitigate with matrix states); unverified code facts (mitigate by marking source method and unknown); stale client caches (document, digest check).
- Cost: negligible, no paid tests.
