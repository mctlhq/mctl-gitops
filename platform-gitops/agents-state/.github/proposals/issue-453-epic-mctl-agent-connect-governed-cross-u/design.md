# Design: issue-453-epic-mctl-agent-connect-governed-cross-u

## Current state

`mctlhq/.github` holds roadmap desired state and research records, not runtime code.
The parts relevant here:

- Spike convention. `roadmap/spikes/*.yaml` are `SpikeDefinition` manifests validated
  against `roadmap/schemas/spike-definition.schema.json`. Required fields are `title`,
  `question`, `lifecycle` (`proposed|parked|active|decided|archived`), `github.issue`
  and at least two `outcomes`. Optional fields are `epic`, `activation`, `timebox`,
  `execution.devloop` and `evidence.report`. `roadmap/scripts/validate.py`
  (`validate_spike_document`, `_spike_corpus_errors`) enforces these rules:
  - `decided` requires a `decision` block;
  - `active` requires `timebox.decisionBy`;
  - the report path must be relative;
  - a spike issue must not be the root issue of an EpicDefinition (`roadmap/tests/test_validate_spike.py::test_spike_issue_is_epic_root`).

  Examples:
  - `roadmap/spikes/team-assistants-shared-memory-economics.yaml` binds .github#309 directly;
  - `roadmap/spikes/siwc-end-user-cli.yaml` is the #891 policy spike, still `proposed`;
  - `roadmap/spikes/portal-local-bridge-custody.yaml` is the archived Local Bridge spike.
- Report convention. `docs/spikes/*.md` reports open with non-claims and evidence tags
  (`docs/spikes/agent-client-compatibility.md`: `[DOC]`, `[OBSERVED]`, `UNTESTED`;
  `docs/spikes/mcp-gateway-g0.md`: `[REF]`, `[CODE]`, `[DOC]`, `unknown (not observed)`).
  They pin 40-hex SHAs per repository and end with a proposed verdict. Optional stdlib
  reference models sit beside the report, for example `docs/spikes/commercial-f1-seller-payments/{model.py,fixtures/,tests/}`
  and `docs/spikes/agent-client-compatibility/` (an offline probe tested against loopback fakes).
  `AGENTS.md` `# Spikes` lists each report.
- Prior art Agent Connect must consume, not duplicate:
  - `docs/spikes/agent-client-compatibility.md` (#290): a step ladder for native clients
    against `https://api.mctl.ai/mcp`: transport, PRM/AS discovery, DCR, token,
    `tools/call`. The verdict is pending a live run. The native-host matrix extends this
    ladder; it does not fork it.
  - `docs/spikes/mcp-gateway-g0.md` and `roadmap/epics/mcp-gateway.yaml` (#236/#237,
    `lifecycle: paused`): the caller token contract, per-tool policy and "discovery narrows,
    never grants".
  - `roadmap/epics/cross-client-codex-review.yaml` (#281, `active`): work item
    `mcp-intents` (mctl-api#868), which creates WorkItems and appends/reads intents for
    manual cross-client handoff. This is the closest existing mechanism to a durable
    inbox/outbox.
  - `roadmap/epics/unified-identity.yaml` (#375, `completed`): revocation and fencing.
  - `roadmap/epics/agent-governance-decision-assurance.yaml` (#181).
  - `roadmap/epics/claude-remote-inbound-channels.yaml`: Valkey Streams delivery into a
    running claude-remote session. This is a bridge-shaped path, so it is gap-analysis
    reference only.
  - `docs/spikes/automation-control-plane.md` (#318): decided EXTEND_MCTL_API, so no new
    workflow engine.
  - `docs/spikes/journey-intent-correlation.md` (#306): REUSE_WORK_ITEM_ID as the
    correlation key.
- No manifest, report or epic for Agent Connect or #453 exists in the clone (repo HEAD
  `3818e53`).

Deployed state checked:
- `mctl_get_service_status(team=labs, service=claude-remote)`: Argo CD `labs-claude-remote`
  is Synced and Healthy, image tag `0.31.0`, host `claude-remote.mctl.ai`, base-service, no database.
- `$MCTL_GITOPS_ROOT/services/labs/claude-remote/values.yaml`: `replicaCount: 0` with the
  comment "Paused 2026-10-29: the Claude account this pod signs in with is on hold pending
  review". Ingress uses Backstage forwardAuth (`tenant=labs&service=claude-remote`).
  `MCTL_EVENTS_TELEGRAM_MCP_URL` points at `tg-preview.mctl.ai/mcp`. So the claude-remote
  context-request path (#107/#108) is not running today. Healthy here means only that
  zero replicas are reconciled.
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa/values.yaml`: the production PA worker
  (mctl-telegram#1539), `replicaCount: 1`. Tool calls run server-side in mctl-telegram
  and the model is OpenAI-compatible. This is a platform-operated runtime, not a user's
  own subscription.
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-managed-preview/values.yaml`: the managed
  pool worker (mctl-telegram#1088), `replicaCount: 1`. Its header says "No account is on
  the managed runtime yet".
- `grep -rl "2278|same-principal" $MCTL_GITOPS_ROOT/services`: no match. The
  same-principal-only worker restriction (mctl-gitops#2278) could not be observed in the
  services checkout, which is not evidence that it is absent. Recorded under Open questions.
- mctl-api (`api.mctl.ai/mcp`) deployed config: not observed in this run. `mcp-gateway-g0.md`
  already notes that mctl-api is not a catalogue service and that its `TENANT_AUTHZ_MODE`
  is unknown.

## Proposed solution

Deliver the first work package as one documentation-and-model PR in `mctlhq/.github`.
Nothing in it runs against a live system.

1. `roadmap/spikes/agent-connect-native-mcp.yaml`, a SpikeDefinition:
   - `metadata.owner: mctlhq/.github`;
   - `spec.github.issue: mctlhq/.github#453`;
   - `lifecycle: proposed`;
   - `outcomes`: `NATIVE_MCP_AUTONOMOUS_READY`, `NATIVE_MCP_ASYNC_ONLY`,
     `PUBLISHED_CONTEXT_ONLY`, `FALLBACK_RESEARCH_REQUIRED`, `DEFER_LIVE_COLLABORATION`;
   - `execution.devloop: true`;
   - `evidence.report: docs/spikes/agent-connect-native-mcp.md`;
   - no `epic`, `timebox` or `decision`.

   A header comment states that a future `agent-connect` EpicDefinition cannot use #453
   as its root while this spike binds it.

2. `docs/spikes/agent-connect-native-mcp.md`, the report, in these sections:
   - D0 Non-claims and evidence tags. Nothing was executed. `UNKNOWN` is never
     `PASS`. Mocked or reference evidence does not show autonomous readiness.
   - D1 Evidence pins. A 40-hex SHA and read date for each repo cited.
   - D2 Current-state and duplicate map. One row per issue listed in #453, with columns
     state, owner, reuse, and must-not-duplicate. Include the deployed facts above
     (claude-remote paused, PA/managed workers being platform runtimes).
   - D3 Three-capability split: (a) published context retrieval, which needs only MCP;
     (b) async inbox/outbox, which needs only MCP, and the receiver must pull;
     (c) fresh recipient-generated answer, which needs host, runtime and policy evidence.
     For each, state what it needs and the weakest host path that satisfies it.
   - D4 Native-host capability matrix:
     - rows: Claude Code CLI, Claude desktop/web connectors, Codex CLI/IDE, Codex cloud /
       ChatGPT (projects, scheduled tasks);
     - columns: as in requirements;
     - pins: doc URL with access date, or version;
     - ladder: steps 1a-4 are reused from `agent-client-compatibility`, with new steps
       5 (unattended trigger), 6 (MCP tools in the unattended run) and 7 (enforceable
       isolation).
   - D5 Provider-policy matrix: rows Anthropic consumer subscription, Anthropic API,
     OpenAI ChatGPT/Codex subscription (SIWC), OpenAI API; columns automated use,
     cross-principal answering for a third party, commercial use, sourced quote/URL.
     It is linked to, not a substitute for, mctl-agents#891.
   - D6 Authorization and isolation model:
     - two authenticated principals from existing MCTL OAuth;
     - a collaboration membership created by a single-use, expiring invitation;
     - a default-deny standing grant `agent.context.query`, with fields per requirements,
       created only via trusted UI;
     - an authority revision that every check compares;
     - four checkpoints: admission, claim, pre-inference and pre-release;
     - snapshot pinning re-validated at release;
     - revocation stops queued and new work and fences in-flight release by epoch, in the
       same way as #375 fencing;
     - a statement that an answer already delivered cannot be recalled.

     Isolation is the requirement that the recipient Q&A context is technically limited to
     the pinned snapshot and minimal MCTL tools. If a host cannot enforce that, live mode
     is blocked for that host.
   - D7 Shared Project Snapshot contract: immutable version and digest, allowlisted
     sources with stable IDs and sections, provenance, freshness, size, retention, and
     unshare/delete.
   - D8 Request lifecycle: the states pending, claimed, running, completed, refused,
     offline, expired and outcome_unknown, with lease/fence, deadline and bounded
     concurrency. There is no blind retry and no silent paid fallback. Loop prevention
     uses max hops 1, with no delegation chain.
   - D9 Minimal tool surface and reuse:
     - `ask_project` maps to a WorkItem create plus an intent append (mctl-api#868);
     - `agent_inbox` and `agent_reply` map to listing and appending intents, scoped by
       grant;
     - `agent_status` maps to WorkItem state;
     - snapshot publish/read is a new small capability, ownership proposed to mctl-api;
     - invite/grant/revoke happen in trusted UI only, with the location proposed
       (portal vs. mctl-telegram PA approval patterns from #1312/#1320 as a pattern
       reference only).

     The section also states which gaps reuse cannot close.
   - D10 Earliest real two-client acceptance plan: the golden path and the five pilot
     checks from #453, the negative-test list, metrics (onboarding steps and time,
     latency, success rate, revoke window, per-owner cost, interventions) and proposed
     thresholds. Every result is `not-run`.
   - D11 Decomposition: one row per follow-up with canonical owner repo, dependency,
     required GO and existing issue. Candidate rows:
     - mctl-api: the snapshot store, grant and inbox over WorkItems;
     - a trusted UI owner;
     - the policy gate: #891 and gitops#2278;
     - the live pilot, which needs a pilot GO;
     - fallback research, conditional.

     No issues are created.
   - D12 Proposed verdict. One of the five outcomes, chosen by this rule:
     - `NATIVE_MCP_AUTONOMOUS_READY`: only if, for at least one host pair, every D4 cell
       for steps 1-7 and every D5 cell is PASS with a source, and #891/#2278 permit it.
     - `NATIVE_MCP_ASYNC_ONLY`: if MCP connection and manual inbox pass but an
       unattended trigger, isolation or policy is FAIL or UNKNOWN.
     - `PUBLISHED_CONTEXT_ONLY`: if inbox semantics cannot be served by the native hosts.
     - `FALLBACK_RESEARCH_REQUIRED`: only if a concrete native gap is documented and
       policy is not the blocker.
     - `DEFER_LIVE_COLLABORATION`: if remote MCP OAuth itself fails for the target hosts.

     The decision stays with the owner.

3. `docs/spikes/agent-connect-native-mcp/`, an optional stdlib reference model that
   follows the `commercial-f1-seller-payments` layout:
   - `model.py`: a pure-function state machine for principals, invitation, grant
     (with authority revision and epoch), snapshot versions and request lifecycle;
   - `fixtures/`: the synthetic two-document snapshot and the withheld fact;
   - `tests/`: the negative tests listed in requirements.

   It is `[REF]` evidence only. No network access and no secrets.

4. Add a `# Spikes` entry to `AGENTS.md` pointing at the report, marked "proposed only;
   decision pending owner".

The work goes here because #453 is a coordination record in `mctlhq/.github`, the spike
manifest and report pattern is this repository's own, and the GO allows research only.
Every decision that would touch runtime repos becomes a decomposition row, not a change.

## Alternatives

- Create `roadmap/epics/agent-connect.yaml` now, with P0/P1/P2 work items. Rejected:
  #453 explicitly withholds roadmap activation and child-issue creation. The validator
  would also bind #453 as the epic root, which conflicts with binding the spike to it.
- Start from the existing claude-remote context-request path (#107/#108) or the Valkey
  inbound channel as the delivery mechanism. Rejected: it is bridge-shaped, it is
  same-operator, and it is paused in production (`replicaCount: 0`, account on hold). The
  owner made it gap-analysis reference only.
- Run live probes of Claude/Codex hosts against `api.mctl.ai/mcp` inside this spike, by
  extending the `agent-client-compatibility` probe. Rejected: executable and live client
  tests need a separate GO. The matrix is built from sourced docs and reuses the probe's
  ladder definition so that a later live run can fill it in.
- Model the inbox as a new store or queue. Rejected in favour of mapping to mctl-api
  WorkItems and intents (#868), as #306 (REUSE_WORK_ITEM_ID) and #318 (EXTEND_MCTL_API)
  already decided. The report must state any gap it finds.

## Platform impact

- Migrations: none. No runtime, schema or deployed-config change. The only new files are a
  manifest, a report, an optional reference model with tests, and one line in `AGENTS.md`.
- Backward compatibility: the new SpikeDefinition must pass `roadmap/scripts/validate.py`
  and the existing corpus tests (`roadmap/tests/test_validate_spike.py::test_committed_corpus`).
  It must not bind an issue already bound by another manifest.
- Resource impact: none at runtime. CI runs the validator and the stdlib unittest suite.
- Risks and mitigations:
  - The report could overstate host or policy capability. Mitigation: per-cell sources,
    `UNKNOWN` is never `PASS`, and the verdict rule in D12 is applied mechanically.
  - Provider docs could change after the read. Mitigation: access dates and versions on
    every cell, and the matrix states its freshness.
  - Evidence could leak personal data. Mitigation: only synthetic fixtures, and no
    tokens, account IDs or transcripts.
  - A future epic manifest could hit the root-issue conflict. Mitigation: a documented
    rebind plan in the manifest comment and the report.
  - Readers could take the claude-remote "Healthy" status as running. Mitigation: the
    report states that `replicaCount: 0` is the observed fact.
