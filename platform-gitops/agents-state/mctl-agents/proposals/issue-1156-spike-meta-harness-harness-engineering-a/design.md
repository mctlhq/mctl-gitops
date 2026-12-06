# Design: issue-1156-spike-meta-harness-harness-engineering-a

## Current state

The section below is based on the mctl-agents clone at
`cbecc0678ff55f86e5baf3c9846967cebcdb2e49`. MCTL is a control plane that drives one native
harness. It is not a meta-harness. The primitives a meta-harness would overlap with are
these:

| Concern | MCTL primitive | Where (path / symbol) | Evidence state |
|---|---|---|---|
| Native harness | Claude Agent SDK in-process, built per role | `orchestrator/options.py` (`ClaudeAgentOptions`, `build_service_agent_options`, `build_implementer_agent_options`, `_scrubbed`); `pyproject.toml` pins `claude-agent-sdk==0.2.174`, which also fixes the CLI version | implemented, deployed (image 1.117.5, see below) |
| Durable execution / lifecycle | Temporal `DevLoopWorkflow` (approval park, implement, merge watch with `continue_as_new`, abandon) | `orchestrator/temporal/workflows/dev_loop.py` (`DevLoopWorkflow`, `AbandonState`, `MergeWatchResume`); activities under `orchestrator/temporal/activities/` (`argo.py`, `workflow_dispatch.py`, `lifecycle.py`) | implemented, deployed |
| Worker / queue split | Separate worker, exec and implement deployments | ADR 008 `docs/adr/008-worker-queue-split-and-capacity.md` | deployed |
| Lifecycle ownership / fencing | Ownership store, claim, reconciler | `orchestrator/lifecycle/` (`claim.py`, `reconciler.py`, `contract.py`), ADR 010 | implemented |
| Policy / approvals | ALLOW/DENY/REQUIRE_APPROVAL before side effects; exact-action `aar_` approvals; SDK hook adapter | `orchestrator/policy_checkpoint.py` `decide`, `orchestrator/options.py` `_PolicyCheckpointHook`, `orchestrator/action_approvals.py`, ADR 014 (status: proposed in its header) | implemented (ADR text "proposed") |
| Tool authorization / MCP | Capability gateway, MCP guard, read-only dir hooks | `orchestrator/capability_gateway.py`, `orchestrator/mcp_guard.py`, `options.py` `_ReadOnlyDirsHook`, ADR 017 | implemented (slice 1) |
| Budgets / timeouts | Command budget, deadline guard, implementer envelope | `orchestrator/exec_budget.py` (`CommandBudgetLedger`, `wrap_bounded`), `options.py` `_deadline_guard_hooks`, `implementer_envelope`, ADR 011 budget | implemented |
| Identity / resume | Execution identity, WorkItem resume, context snapshot | `orchestrator/execution_identity.py`, `orchestrator/context_snapshot.py`, ADR 009 / ADR 011 | implemented |
| Evidence | Sealed `ExecutionEvidence` envelope (`ToolCallRef`, `PolicyDecisionRef`, `VersionPins`, `Gap`) | `orchestrator/execution_evidence.py`, ADR 018 | implemented |
| Independent review | Review receipts | `orchestrator/review_receipts.py`, ADR 025 | implemented |
| Human input | Structured clarification drafts | `orchestrator/human_input.py`, ADR 013 | implemented |
| Safe outputs | Orchestrator, not agent, posts and pushes | `orchestrator/run_issue_investigator.py` `_staging_dir`, `post_proposal_comment`; `orchestrator/run_implementer.py` `_open_pr_for_branch` | implemented |
| Model routing | Model policy plus Anthropic-Messages-compatible providers | `config/model-policy.yaml`, `config/model_policy.py`, `docs/model-policy-providers.md` | implemented |
| Spike classification | Spikes are never auto-closed | `orchestrator/spike_issue.py` (`SPIKE_TITLE_RE`, `SpikeClassification`) | implemented |

Relevant prior spikes that this one must reuse and not redo:

- `docs/spikes/875-gh-aw-guardrail-comparison.md` (`ADOPT_PATTERNS`, owner-decided). This
  is the template for a "patterns only, canonical boundaries preserved" comparison and its
  guard test `tests/test_spike_875_report.py`.
- `docs/spikes/746-portable-runtime.md`: the host-side MCP runtime/adapter question
  (`NO_RUNTIME | THIN_ADAPTER | ...`).
- `docs/spikes/757-duet-sessions.md`: the session and event-channel primitive map,
  including mctl-claude-remote.
- `docs/spikes/807-agent-isolation-k8s.md` (`HARDEN_IN_PLACE`),
  `docs/spikes/852-sandbox-isolation-delta.md` and `docs/spikes/881-pod-sandbox-runtime.md`:
  isolation and sandbox. Omnigent's bwrap/seatbelt sandbox is compared against these, not
  re-derived.

The repository has no ACP, Omnigent, Symphony or Codex app-server integration. A grep for
`acp|Agent Client Protocol|omnigent|symphony|app-server` over `*.py` and `*.md` returned
nothing. Codex appears only as a reviewer name in comments.

Deployed state checked:

- `mctl_get_service_status(team=admins, service=mctl-agents-worker)`: Argo CD Synced and
  Healthy, image tag `1.117.5`.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker{,-exec,-implement}/values.yaml`:
  all three pin image tag `1.117.5`, which matches the ADR 008 split.
- `$MCTL_GITOPS_ROOT/services/labs/claude-remote/values.yaml`: image
  `ghcr.io/mctlhq/mctl-claude-remote` tag `0.31.0`. The source was not read in this run, so
  its internals are `unknown`.
- Not observed: Engineering Lab, local slot tooling, the Claude Projects Lab coordinator,
  and mctl-api / mctl-gitops source SHAs. Their claims stay `unknown` or
  `reported (owner)`.

External sources checked in this run, for existence only:

- arXiv:2609.00006 abstract: the title ends "A Source-Code Study of Eleven Systems". There
  are 4 authors and the submission date is 2026-07-15. It reports seven canonical
  subsystems and eleven production harnesses plus Omnigent as a contrast point. The
  subsystem names and the pattern/recommendation counts are not in the abstract and are
  not observed yet.
- github.com/omnigent-ai/omnigent landing page: Apache-2.0 and Python 3.12+. Releases list
  empty, nightly `vX.Y.Z.devYYYYMMDD` tags only. Harness values include `claude-sdk`,
  `codex-native`, `cursor`, `pi` and `acp:<slug>`. ACP runs over stdio. Linux uses a
  mandatory bwrap sandbox, macOS uses seatbelt, and Windows uses a Job Object with no FS
  or network isolation. Remote sandboxes are available through Modal/E2B. These are page
  claims, not verified in code.
- Not read: the paper full text, Databricks blog, omnigent.ai docs, Symphony SPEC.md, the
  ACP specification, and the Claude Code / Codex app-server docs.

## Proposed solution

This is a docs-only spike that follows the #875 convention. No runtime path changes. The
deliverable is one report plus machine-readable matrices and an offline guard test:

```
docs/spikes/1156-meta-harness-gap-analysis.md   report, single STATUS line
docs/spikes/1156/sources.yaml                   pinned external + MCTL sources, retrieval state
docs/spikes/1156/traceability.yaml              paper pattern/recommendation -> MCTL matrix
docs/spikes/1156/omnigent-anatomy.yaml          component-by-component, pinned file paths
docs/spikes/1156/comparison.yaml                DevLoop / slots / Projects Lab / Omnigent / Symphony; ACP vs native vs adapters
docs/spikes/1156/conformance-cases.yaml         planned cross-harness cases + synthetic negatives
docs/spikes/1156/rubric.yaml                    options, metrics, weights-free criteria, kill criteria, prerequisites
tests/test_spike_1156_report.py                 offline structure / vocabulary / leak guard
```

### Report structure (`1156-meta-harness-gap-analysis.md`)

1. Sources and limits. Reproduce `sources.yaml` as a table and list everything
   `not-observed`.
2. Canonical boundaries, carried over from #875 section 2. Temporal + Argo, ADR 014
   checkpoint, ExecutionProfiles in mctl-gitops `agent-platform/`, ADR 010 ownership,
   ADR 013, ADR 016/021/025 gates and ADR 018 evidence remain authoritative. No meta-harness
   becomes a second engine or policy authority.
3. Paper traceability: a summary of `traceability.yaml`, the seven-subsystem coverage
   table, and the verified counts with how they were verified.
4. Omnigent anatomy: a summary, with the OSS vs managed-Databricks split.
5. Architecture responsibility diagram (text or mermaid) and boundary matrix. Layers:
   control plane (Temporal DevLoop, registry, grants, policy, evidence), dispatch (Argo /
   worker queues / Lab Trusted Dispatcher), harness adapter (SDK today; ACP / app-server
   candidates), native harness (Claude Code, Codex, ...), and sandbox (pod per #807 /
   bwrap per Omnigent). Each layer row lists the owner, the credentials it holds and the
   trust boundary it crosses.
6. Threat model and credential scope per option: prompt injection via issue/PR text, tool
   authorization bypass at the adapter, credential exposure to the harness process or ACP
   agent subprocess, egress, cross-task contamination via reused threads/sessions, and
   publication bypass.
7. Comparison: a summary of `comparison.yaml`, ACP vs native CLI/app-server, and
   capability negotiation / version-drift risks.
8. Reusable component inventory. Each candidate states the MCTL seam it would sit behind,
   what it duplicates, and its verdict (`reuse-candidate`, `reject-duplicates`,
   `pattern-only`, `not-observed`).
9. Conformance design: `conformance-cases.yaml`, all `planned`.
10. Decision rubric and kill criteria (`rubric.yaml`).
11. Roadmap delta: exact verified issue links, dependency, priority, duplication check,
    acceptance criteria, and at most a justified suggestion of a new focused issue (not
    created).
12. Decision. One recommended token. The `STATUS:` line stays `DRAFT` until the owner
    records the verdict, as in #807 and #875.

### Row schemas (enforced by the guard test)

`traceability.yaml` rows:
`{id, kind: pattern|recommendation, paper_ref, subsystem, definition, layer: native-harness|meta-harness|both, prevalence, efficacy_evidence, mctl_evidence: [{path, symbol}], evidence_state: implemented|deployed|configured|proposed|unknown, gap, risk, owner, smallest_action, status: covered|gap|partial|not-applicable|not-observed}`.
`id` uses the paper's identifier verbatim. `prevalence` and `efficacy_evidence` are
separate fields, so adoption cannot rest on prevalence. The top-level keys `subsystems`
(exactly seven names taken from the paper) and `counts: {patterns, recommendations,
verified: full-text|partial}` are also present.

`omnigent-anatomy.yaml`: `{pinned: {repo, commit, retrieved}, components: [{area, claim,
source: {path, line_or_symbol} | null, scope: oss|managed|both|unknown, verified:
code|docs|vendor-claim|not-observed}]}`. Areas cover the issue's list in WP2. A claim with
`verified: vendor-claim` cannot support a `reuse-candidate`.

`comparison.yaml`: a dimension-by-system grid, where each cell is `{value, evidence,
state}`. The systems are `devloop`, `local-slots`, `projects-lab`, `omnigent` and
`symphony`. Lab cells use `state: reported` where they come only from the owner report. A
separate `protocols` grid covers `acp`, `claude-sdk-native` (today), `codex-app-server`
and `existing-adapters` (`docs/spikes/746` thin adapter).

`conformance-cases.yaml`: `{id, category, scenario, harness_targets, preconditions,
expected, fail_closed: bool, evidence_required, status: planned}`. Required categories are
the WP4 list. Required negatives are `stale-grant`, `forged-grant`, `unauthorized-repo`,
`credential-leakage`, `prompt-injection`, `cross-task-contamination`,
`missing-evidence-fail-closed` and `publication-bypass`. Each case maps to the MCTL
primitive that must enforce it, for example `policy_checkpoint.decide`, the
`action_approvals` grant check, the ADR 018 `Gap` or `_open_pr_for_branch`, so that no
harness owns enforcement.

`rubric.yaml`: options `baseline`, `native-adapter`, `component-reuse` and
`full-upstream-comparison-only`. Metrics are those listed in WP5, each with a measurement
method and the evidence it needs. `mandatory_gates` lists ADR 016, ADR 021 and ADR 025 and
cannot be traded off. `kill_criteria` include, for example: any option that requires a
second policy authority or durable engine; credential scope wider than today's per-role
env scrub (`options._scrubbed`); a vendor-claim-only capability; a pre-1.0 upstream with
no tagged release. `prerequisites` covers what must exist before any live evaluation:
owner GO, isolated fixture repo, #437 A/B harness.

### Disposition logic

The rubric fixes the decision order before any evidence is weighed:

1. If every applicable gap is already owned by an existing issue and primitive, the
   disposition is `REUSE_EXISTING`.
2. Otherwise, if a bounded upstream component is verified in code, passes the duplication
   check and fits behind an existing seam, the disposition is `ADOPT_COMPONENTS`.
3. Otherwise, if a narrow harness adapter seam (for example ACP or Codex app-server behind
   `options.py` and the ADR 014 hooks) closes a real gap that #437's Codex/Claude A/B
   needs, the disposition is `NATIVE_ADAPTER`.
4. If the critical evidence is `not-observed`, the disposition is `DEFER`, with named
   prerequisites.

The investigator's prior, recorded so the reviewer can check for anchoring, leans toward
`REUSE_EXISTING` or `DEFER`. MCTL already covers durability, policy, evidence and gates.
The open question is the second native harness for the #437 A/B, which #437 owns. The
spike must reach its token from the matrices, not from this prior.

## Alternatives

- Prototype an Omnigent or ACP adapter now and measure it. Rejected: the GO forbids
  installation, live provider runs and code changes, and a measured prototype would
  front-run #437's A/B ownership.
- Write a narrative report only, with no machine-readable matrices or guard test.
  Rejected: the issue asks for a complete matrix suitable for independent review against
  an exact revision. Prior spikes (#875, #807) showed that unvalidated tables drift and
  lose evidence states.
- Keep the triplet only and produce no repository artifacts. This remains possible if the
  owner rules so (see Open questions). It was not chosen as the default because the
  traceability matrix and conformance fixtures are reusable inputs for #437 and need a
  stable, reviewable home in `docs/spikes/`.

## Platform impact

- Migrations: none. Backward compatibility: no runtime, config or gitops change. The new
  test only reads files under `docs/spikes/1156*`.
- Resources: one docs PR and one test file. The test is offline and fast.
- Risks and mitigations:
  - Vendor or abstract claims taken as fact. Mitigation: the `verified` and `retrieval`
    fields, and the rule that a `vendor-claim` or `not-observed` claim cannot support
    adoption.
  - Wrong paper counts or identifiers. Mitigation: counts carry `verified: full-text|partial`.
    A partial retrieval forces the report to say so.
  - Sensitive infrastructure leaking into a public repository. Mitigation: the guard test
    rejects secret-shaped strings, IPs and non-allowlisted hostnames, reusing
    `orchestrator/redaction.py` patterns where applicable. Only public repo paths, image
    tags and SHAs are allowed.
  - Duplicate roadmap items. Mitigation: only verified issue references are used, and new
    issues are suggested, never created.
  - Disrupting Engineering Lab. Mitigation: it is cited as `reported` only, with no
    interaction.
  - Auto-closing the spike. `orchestrator/spike_issue.py` makes the implementer emit
    `Refs`, not `Closes`, for a `spike(` title.
