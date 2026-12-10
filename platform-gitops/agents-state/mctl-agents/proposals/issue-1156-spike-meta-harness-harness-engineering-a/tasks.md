# Tasks: issue-1156-spike-meta-harness-harness-engineering-a

All tasks are docs and test only. Do not install or run Omnigent, Symphony or any ACP agent.
Do not change runtime code, config, gitops, grants or credentials. Do not create or edit
issues. Execution requires an explicit human approval of this proposal.

- [ ] 1. Pin sources in `docs/spikes/1156/sources.yaml`. External sources: the arXiv
  2609.00006 version (v1), the Omnigent commit SHA (no release exists) with its license and
  dependency manifest (`pyproject.toml` or equivalent), the Databricks blog and omnigent.ai
  docs dates, the Symphony SPEC.md commit, the ACP spec version, and the Claude Code /
  Codex app-server doc versions. MCTL sources: the mctl-agents SHA and any readable
  mctl-api, mctl-gitops and mctl-claude-remote SHAs. Each entry carries `retrieval:
  observed|partial|not-observed`. — DoD: every URL cited anywhere in the spike appears
  here with a pin and a retrieval state, and unreadable sources are `not-observed`.
- [ ] 2. Build `docs/spikes/1156/traceability.yaml` from the paper full text (depends on
  1). Use the paper's identifiers, its seven subsystems and the verified pattern and
  recommendation counts. Map each row to MCTL evidence (path plus symbol, for example
  `orchestrator/policy_checkpoint.py` `decide` or `orchestrator/execution_evidence.py`
  `ToolCallRef`) with an evidence state. Keep `prevalence` and `efficacy_evidence`
  separate. — DoD: all source items have a row, all seven subsystems are covered, and the
  counts state `full-text` or `partial`.
- [ ] 3. Write `docs/spikes/1156/omnigent-anatomy.yaml` from the pinned Omnigent source
  (depends on 1). Cover these areas: session/server/runner/host, harness adapter/ACP
  contract, YAML config, event streaming, resume/fork/cancel, tool/skill portability,
  bwrap/seatbelt sandbox and egress/credential proxy, policy/approvals, budgets/telemetry,
  deployment/auth and subscriptions. Mark OSS vs managed. — DoD: every claim has a file
  reference or `verified: not-observed|vendor-claim`.
- [ ] 4. Write `docs/spikes/1156/comparison.yaml` (depends on 1-3). Compare DevLoop, local
  slots, the Projects Lab, Omnigent and Symphony on the WP3 dimensions. Add the protocols
  grid for ACP, the Claude SDK native path (`orchestrator/options.py`), the Codex
  app-server and the existing adapters (`docs/spikes/746-portable-runtime.md`). Add the
  reusable component inventory with the seam it fits, what it duplicates and a verdict.
  — DoD: every cell has evidence or `unknown`/`reported`, and every reuse candidate passes
  the duplication check against registry, grants, worker, routing, lifecycle and evidence.
- [ ] 5. Write `docs/spikes/1156/conformance-cases.yaml` (depends on 4). Include all WP4
  lifecycle categories and the eight synthetic negatives. Map each case to the enforcing
  MCTL primitive. Every case has `status: planned`. — DoD: full category coverage, and no
  `measured` status.
- [ ] 6. Write `docs/spikes/1156/rubric.yaml` (depends on 4-5). Include the options,
  metrics with their measurement method, the mandatory gates (ADR 016/021/025), the kill
  criteria and the prerequisites for any future live evaluation. — DoD: the rubric
  determines the disposition order in design.md, and the gates cannot be traded off.
- [ ] 7. Verify roadmap references read-only (no edits). Check titles, owners and states
  of mctlhq/.github #437, #184 and its follow-ups, #18, #181, #414, #417, #418, #151, #986
  and #905, plus mctl-agents#1128 and #1002. Search for existing lifecycle/ACP/PDLC issues.
  — DoD: each reference is `verified` or `unverified`, and no issue is created, reopened or
  commented on.
- [ ] 8. Write `docs/spikes/1156-meta-harness-gap-analysis.md` (depends on 1-7). Include
  the sections in design.md: canonical boundaries, responsibility diagram and boundary
  matrix, threat model with credential scope per layer, the roadmap delta with only
  verified links, one recommended token, and `STATUS: DRAFT`. — DoD: the report agrees
  with the YAML files, lists unknowns explicitly and contains no sensitive infrastructure
  detail.
- [ ] 9. Add `tests/test_spike_1156_report.py`, modelled on `tests/test_spike_875_report.py`
  (depends on 8). — DoD: the tests below pass offline with
  `uv run pytest tests/test_spike_1156_report.py -q`.
- [ ] 10. Open a docs-only PR that says `Refs mctlhq/mctl-agents#1156`, not `Closes`, as
  `orchestrator/spike_issue.py` requires. Stop for an independent review receipt and an
  owner decision. — DoD: the PR is open and nothing is merged, released or deployed by an
  agent.

## Tests

- [ ] T1. Exactly one `STATUS:` line, with a value in {`DRAFT`, `REUSE_EXISTING`,
  `ADOPT_COMPONENTS`, `NATIVE_ADAPTER`, `DEFER`}. The Decision section names exactly one
  recommended token.
- [ ] T2. `sources.yaml`: every entry has a URL, a pin and a `retrieval` value in the
  allowed set. Every URL in the report and YAML files is present in `sources.yaml`.
- [ ] T3. `traceability.yaml`: required keys on every row, allowed `layer`,
  `evidence_state` and `status` vocabularies, exactly seven `subsystems` each referenced by
  at least one row, `counts.verified` in {full-text, partial}, and `prevalence` and
  `efficacy_evidence` both present.
- [ ] T4. Each `mctl_evidence.path` exists in the repository (or is prefixed with a
  pinned external repo), so citations cannot rot unnoticed.
- [ ] T5. `omnigent-anatomy.yaml` covers every WP2 area. Any component marked
  `reuse-candidate` in `comparison.yaml` has `verified: code`.
- [ ] T6. `conformance-cases.yaml` includes every WP4 category and all eight negatives.
  Every `status` is `planned`.
- [ ] T7. `rubric.yaml` lists the four options and the seven metrics, `mandatory_gates`
  contains ADR 016, 021 and 025, and `kill_criteria` is non-empty.
- [ ] T8. Leak guard: no secret-shaped strings, IPv4/IPv6 literals or hostnames outside
  an allowlist of public domains (github.com, arxiv.org, agentclientprotocol.com,
  omnigent.ai, databricks.com, docs domains cited in sources) across all
  `docs/spikes/1156*` files.
- [ ] T9. Roadmap delta rows each carry `verified` or `unverified`, and no row proposes
  reopening #184.

## Rollback

Revert the single docs PR. It removes `docs/spikes/1156-meta-harness-gap-analysis.md`,
`docs/spikes/1156/` and `tests/test_spike_1156_report.py`. No runtime, config, gitops,
grant or issue state was changed, so nothing else needs to be undone.
