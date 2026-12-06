# MCTL Agent Connect: first work package, native-MCP cross-principal collaboration feasibility spike

## Context

mctlhq/.github#453 is a P1 product epic, "MCTL Agent Connect": two separately owned
users (Alice on Claude Code, Bob on Codex) connect their own native MCP clients to one
remote MCTL MCP surface. Bob publishes a curated, versioned project snapshot and grants
Alice a scoped, revocable standing permission. Alice's agent can then query that context
and, where the host and provider policy allow it, get answers that Bob's agent generates
without Bob confirming each one. The owner set two limits: only native MCP is in scope
(no Local Bridge, daemon, CLI, App Server adapter or inbound port), and only one
investigator-only research DevLoop is authorized (GO_RESEARCH, 2026-12-02). Implementation,
live client tests, account linking, the pilot, roadmap activation and fallback bridge work
each need a separate owner GO.

This proposal covers only that first work package. It is a bounded, read-only spike that
uses the repository's existing research-report pattern (`docs/spikes/*.md`) without binding a SpikeDefinition to the epic root. This is documentation-only; executable reference models and live tests are deferred pending a distinct GO. It delivers
the following:
- a current-state map with source SHAs pinned;
- a native-host capability matrix and a provider-policy matrix, pinned to host versions and sourced docs;
- a two-principal authorization and snapshot-isolation model;
- the minimal tool surface;
- the earliest plan for a real two-client acceptance test;
- a decomposition with a canonical owner for each item;
- one proposed verdict out of `NATIVE_MCP_AUTONOMOUS_READY`, `NATIVE_MCP_ASYNC_ONLY`,
  `PUBLISHED_CONTEXT_ONLY`, `FALLBACK_RESEARCH_REQUIRED` and `DEFER_LIVE_COLLABORATION`.

The owner records the decision later. This spike does not record it.

## User stories

- AS the platform owner I WANT a sourced decision matrix showing what native Claude and Codex hosts can do unattended with remote MCP tools SO THAT I can decide whether Agent Connect ships as published context, an async inbox, or autonomous answers, without building a bridge on assumptions.
- AS the platform owner I WANT the reuse map of existing MCTL mechanisms (WorkItems/intents, MCP gateway, PA standing permissions, claude-remote context requests, revocation/fencing) SO THAT no second runtime, workflow engine, store or identity system is created.
- AS a future recipient (Bob) I WANT a defined grant/snapshot/revocation model SO THAT only content I explicitly published reaches another principal, and revocation fences results that are still in flight.
- AS a future requester (Alice) I WANT a minimal tool contract (`ask_project`, `agent_status`) whose answers state their provenance and cite verified source IDs SO THAT I can tell a published retrieval from a freshly generated answer, and either from unsupported claims.
- AS a security reviewer I WANT every capability cell tagged PASS/FAIL/UNKNOWN with evidence SO THAT an unknown is never read as supported, and live mode fails closed.

## Acceptance criteria (EARS)

- WHEN the research PR is opened THE SYSTEM SHALL add `docs/spikes/agent-connect-native-mcp.md` and an `AGENTS.md` index entry. It SHALL preserve #453 exclusively as the future EpicDefinition root, create no SpikeDefinition or EpicDefinition in this PR, and pass `python3 roadmap/scripts/validate.py` on the unchanged manifest corpus. If a formal SpikeDefinition is later needed, bind it to a separately approved child spike issue, never to #453; no validator exception or re-rooting.
- WHEN the report is written THE SYSTEM SHALL pin every repository it cites (`mctlhq/.github`, `mctl-api`, `mctl-agents`, `mctl-claude-remote`, `mctl-telegram`, `mctl-gitops`) to a 40-hex SHA with a read date. It SHALL tag every claim `[CODE]`, `[CONFIG]`, `[DOC]`, `[REF]` or `unknown (not observed)`.
- WHEN the report maps existing work THE SYSTEM SHALL list, for each of claude-remote#107, #108 and #146, .github#281, #311, #437, #181, #375, #236, #237, #405, #407, #309, #451, #393, #427 and #428, mctl-telegram#1312 and #1320, mctl-agents#891 and mctl-gitops#2278: the observed state, the owning repo, what Agent Connect reuses, and what it must not duplicate. It SHALL also flag any item it could not read as `unknown (not observed)`.
- WHEN the report presents the native-host matrix THE SYSTEM SHALL keep Claude Code CLI, Claude desktop/web, Codex CLI/IDE, Codex desktop native automations, Codex cloud, and ChatGPT cloud Projects in separate rows (split further if behavior differs), each with a pinned version or doc access date. It SHALL have columns for: remote MCP OAuth, native scheduled task or automation, MCP tools available in unattended runs, supported trigger, minimum polling interval, foreground/background/offline behaviour, tool consent prompts, enforceable context isolation, delivery/result latency, limits, and a PASS/FAIL/UNKNOWN cell with its source.
- WHEN the report presents the provider-policy matrix THE SYSTEM SHALL source each cell from current official OpenAI or Anthropic documentation, with URL and access date. It SHALL keep local subscription, provider API and cloud project paths separate, and SHALL mark commercial cross-principal use under independent subscriptions as PASS only with an explicit sourced permission.
- IF a host or policy cell is unsupported, unsourced or ambiguous THEN THE SYSTEM SHALL record it as FAIL or UNKNOWN and treat live autonomous mode as blocked for that host.
- WHILE mctl-agents#891 or mctl-gitops#2278 (same-principal restrictions) is unresolved THE SYSTEM SHALL NOT propose `NATIVE_MCP_AUTONOMOUS_READY`, and SHALL NOT reinterpret those restrictions or present standing consent as an exemption from provider policy.
- WHEN the report defines the authorization model THE SYSTEM SHALL specify two distinct authenticated principals, single-use expiring invitations, explicit collaboration membership, and a default-deny standing grant (candidate scope `agent.context.query`). The grant SHALL carry subject, recipient, collection, operations, classification, expiry, request/token ceiling and policy revision, and be created only through trusted human UI. Authorization SHALL be checked at admission, claim, before inference and before result release.
- WHEN the report defines the Shared Project Snapshot THE SYSTEM SHALL specify an immutable version and digest, allowlisted sources with stable IDs and sections, explicit publish/version/unshare/delete, per-request version pinning re-validated before release, and no automatic export of local files, transcripts, memory or sessions.
- WHEN the report defines request lifecycle THE SYSTEM SHALL specify the states pending, claimed, running, completed, refused, offline, expired and outcome_unknown. It SHALL also specify lease/fence semantics, no blind retry after an ambiguous outcome, no silent paid fallback, and how revocation stops queued work and fences in-flight release.
- WHEN the report specifies a future test plan THE SYSTEM SHALL describe the negative cases for uninvited and third principal denied, revoked/expired grant, changed authority revision, forged sender, duplicate delivery, revoke racing claim and release, out-of-snapshot questions, and outcome_unknown with no retry. No reference-model code, execution or mutation tests in this documentation-only PR; list those as a separate proposed fixture-test work package requiring owner GO.
- WHEN the report classifies capabilities THE SYSTEM SHALL distinguish documented support, actually observed end-to-end results, and unmeasured behavior. A documentation-only report cannot declare `NATIVE_MCP_AUTONOMOUS_READY` or claim actual manual inbox PASS from unexecuted probes. State the strongest evidence-backed provisional outcome and exact pilot prerequisites; any autonomous READY requires later separately authorized real-host proof and accepted policy evidence.
- WHEN the report defines the minimal tool surface THE SYSTEM SHALL name `ask_project`, `agent_status`, `agent_inbox`, `agent_reply` and snapshot publish/read. For each it SHALL name an existing MCTL equivalent to reuse if one exists (for example mctl-api WorkItem create/append/list intents). It SHALL mark invite/grant/revoke as trusted-UI only, never model-callable.
- WHEN the report gives the acceptance plan THE SYSTEM SHALL describe the two-computer, two-account golden path and the five pilot checks from #453 as a plan only, with metrics to measure and thresholds proposed for owner decision. It SHALL mark every execution result `not-run`.
- WHEN the report closes THE SYSTEM SHALL give exactly one proposed verdict from the five outcomes with its rationale, and a decomposition table listing for each follow-up: owner repo, dependency, required GO, and existing issue if any. It SHALL create no issues, labels, SpikeDefinition or EpicDefinition.
- THE SYSTEM SHALL add one entry under `# Spikes` in `AGENTS.md` that links the report and marks it proposed.
- IF any evidence would contain a secret, token, personal account identifier or private conversation content THEN THE SYSTEM SHALL redact it or leave it out.

## Out of scope

- Any implementation of Agent Connect tools, stores, grants, invitations or UI, in any repo.
- Executable or live client tests, account linking, OAuth registration, live enrollment, the pilot, deployment, commercial launch or pricing.
- Local Bridge, daemon, CLI, App Server adapter or fallback bridge development or evaluation beyond gap analysis.
- Changes to existing grants, same-principal worker policy (mctl-gitops#2278), SIWC/BYOS policy (mctl-agents#891), or mctl-telegram PA standing-permission gates.
- Creating child issues, `agents:intake` labels, other DevLoops, or a `roadmap/epics/agent-connect.yaml` EpicDefinition. Activation needs a separate owner GO.
- Recording the decision (`lifecycle: decided` plus a `decision` block). The owner does that in a later PR.
- Restarting `labs/claude-remote` (currently `replicaCount: 0`) or touching any deployed service.

## Open questions

- Manifest binding: resolved by review amendment. `test_spike_issue_is_epic_root` forbids dual binding. #453 remains the product epic root; report/index only now, separate child spike binding only in a later authorized roadmap PR.
- No roadmap lifecycle or timebox change in this PR; owner sets these in a later roadmap decision.
- Host versions to pin: the issue says "pinned host versions" but names no versions. Assumption: the versions current at doc access date, recorded per row. No client is executed.
- mctl-gitops#2278 and mctl-agents#891 contents are not in the read-only clone or the gitops checkout. The spike must read them at a pinned SHA. If it cannot, it records them `unknown (not observed)` and that blocks live mode.
- The colleague design review (ChatGPT share link) is owner-supplied and may not be fetchable. Assumption: cite the issue's summary of it as `[DOC]` and do not depend on the transcript.
- Whether "Codex first" for recipient automation means Codex CLI local automation or Codex cloud tasks is not specified. Both are kept as separate matrix rows.
