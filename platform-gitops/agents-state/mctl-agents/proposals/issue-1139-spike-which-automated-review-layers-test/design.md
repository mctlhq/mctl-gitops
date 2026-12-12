# Design: issue-1139-spike-which-automated-review-layers-test

## Current state

Review of agent-written PRs today is a layered, mostly automated pipeline. Files read in this clone:

- `orchestrator/run_shepherd.py` (Tier 3 shepherd):
  - `decide(pr, codex_review, now, *, fix_only, ci)` (around L2935) is a pure function returning `wait`,
    `address-review`, `merge`, `flip-to-merged`, `flip-to-rejected`, `defer-merge`, `ci-infra`, `ci-unknown`,
    `merge-state-unknown` or `review-unknown`.
  - `GATING_BOTS = (REVIEW_BOT, CODEX_CONNECTOR_BOT)` = `claude[bot]`, `chatgpt-codex-connector[bot]`
    (L159-166). Policy: zero unaddressed P1/P2 findings from whichever bots reviewed the current head.
    `VERDICT_STATES` = APPROVED / CHANGES_REQUESTED.
  - The Codex review workflow comment is parsed by `_CODEX_HEADER_RE` / `_CODEX_FINDING_RE` (P1-P3, around
    L2676).
  - `MAX_REVIEW_ATTEMPTS = 5` (L464) caps fix loops, which are applied through `run_implementer
    --review-feedback`.
  - `NEVER_MERGE_SERVICES = {"mctl-academy", "mctl-gitops", ".github"}` (L665).
  - The protected trees `agents/` and `platform-gitops/agent-platform/` (`AGENT_DEFINITION_PATH_PREFIXES`,
    `touches_agent_definitions`) are never merged without a human decision. So are PRs labelled
    `merge:owner-go` (`requires_owner_go`) and PRs whose paths or labels could not be fully read (ADR 016
    amendments 1-3).
  - Per-service modes: `full`, `fix-only`, `skip` (`_service_mode`).
- `orchestrator/policy_checkpoint.py` L405-419: `github-pr-merge-agent-definition` and `github-pr-merge-owner-go`
  are `REQUIRE_APPROVAL`. `github-pr-merge` (`--match-head-commit`) is `ALLOW`.
- `orchestrator/ci_checks.py`: `CheckBlocker`, `CIStatus` (required-check probe, mctl-agents#411).
- `orchestrator/review_receipts.py` with `docs/adr/025-independent-review-receipts.md`: version-bound
  independent review receipts with subject kinds `spike_report` and `proposal` only. Gate verdicts are
  `satisfied`, `stale`, `missing`, `unknown`, `advisory_only`, `not_independent`, `changes_requested`,
  `needs_human` and `unobservable`. ADR 025 states: "Nothing consumes the gate yet. `run_shepherd` merge gating
  ... is unchanged." There is no `pull_request` / code-diff subject kind.
- `orchestrator/sdd/verify.py` `SpecVerdict` / `verify_change`: spec-delta verification. No deltas and no skip
  give `unknown`.
- `tools/spike_918_finding_oracles.py` with `docs/spikes/918-finding-oracle-classes.md`: an offline,
  deterministic oracle harness over a committed corpus. `ELIGIBLE` classes are `runtime_test_failure`,
  `static_invariant`, `dependency_version` and `stale_premise`. This spike reuses its shape.
- Prior spikes that set the reporting conventions: `docs/spikes/review-history-rules.md` (#1015, DEFER for
  insufficient corpus, labels `verified` / `corpus` / `unknown` / `vendor-hypothesis`) and
  `docs/spikes/devloop-regression-metrics.md` (#1014).
- Overlapping proposals in gitops `agents-state`: mctl-agents `issue-905` (receipts), `issue-975`, `issue-977`,
  `issue-986` (review-worker producer), mctl-api `issue-1226` (SHA-bound independent PR review over MCP,
  status `proposed`).
- Related issues read through `gh`: mctl-agents#1128 (open; agent context and permissions audit, i.e. which
  rules must be enforced by CI or runtime rather than prose; adjacent, not a duplicate), mctl-agents#1124
  (open; issue statuses vs labels for spike lifecycle; independent of review), mctlhq/.github#419 (open; Codex
  Security as an independent specialized reviewer; a candidate layer that overlaps this spike).

Premise correction: line-by-line human review of agent PR code is not required by DevLoop today, except for the
T3-like classes above. Humans approve the proposal (spec) before implementation, not the diff. The spike
therefore evaluates calibration of the existing stack per risk tier rather than introducing replacement.

Deployed state checked:
- `mctl_list_recent_agent_runs` (mctl MCP): refused, "admin group membership required". The shepherd's live run
  history and outcomes were not observed.
- `$MCTL_GITOPS_ROOT/services/labs/claude-remote/values.yaml` L81-93: comments say merge ownership is split
  through `SHEPHERD_SKIP_SERVICES` / `SHEPHERD_FIX_ONLY_SERVICES` and that mctl-pairdesk is in
  `SHEPHERD_FIX_ONLY_SERVICES`. These are comments, not the shepherd CronWorkflow env itself.
- Grep of `$MCTL_GITOPS_ROOT/services` and `tenants` for `SHEPHERD_FIX_ONLY_SERVICES` found only those
  comments. The shepherd CronWorkflow manifest is not under these paths, so the actual env values were **not
  observed** (gap recorded in requirements Open questions).
- `$MCTL_GITOPS_ROOT/agents-state/mctl-api/proposals/issue-1226-*/.status.yaml`: `status: proposed`.

## Proposed solution

A docs-plus-offline-harness spike, in the same shape as #918. Nothing is wired into DevLoop.

1. **Duplicate map** (`docs/spikes/1139-tiered-review-policy.md`, section 1). One row per existing layer:
   owner (file:symbol or issue), trigger, gating vs advisory, the head binding (does it bind to the reviewed
   SHA?), and the cost source. Rows include CI required checks, `claude[bot]`, Codex workflow comment, Codex
   connector, the `decide()` P1/P2 rule, `MAX_REVIEW_ATTEMPTS`, the protected-tree, owner-go and never-merge
   rules, the `policy_checkpoint` merge rules, the proposal decide page, ADR 025 receipts (not consumed),
   `SpecVerdict`, and the #918 oracles. Related issues and proposals are marked overlap / superseded /
   independent.

2. **Frozen corpus** (`docs/spikes/1139/corpus/*.json`). It is captured once by a separate read-only capture
   script (`tools/spike_1139_review_tiers.py capture`, `gh api` GET only) and committed. For each merged or
   closed `feat/agents-*` PR in the window it records: repo, number, head SHA, changed paths, labels, review
   events by the gating bots (state, P-level findings, commit_id), required-check conclusions, timestamps,
   `review_attempts` and the terminal status from `.status.yaml`, plus deterministic defect links (reverts and
   later PRs or issues with `Fixes`/`Refs` naming the PR or its merge commit). Captured content is untrusted
   data: it is parsed as structured fields only and never evaluated.

3. **Offline replay** (`tools/spike_1139_review_tiers.py replay`). Deterministic, no network, no model.
   - `classify_tier(paths, labels, repo)` gives T0-T3. T3 reuses the same predicates by importing
     `run_shepherd.AGENT_DEFINITION_PATH_PREFIXES`, `NEVER_MERGE_SERVICES` and the owner-go label name, not
     copies. T2 is a pinned path list (auth, policy, approval, secrets, lifecycle store, Temporal workflows)
     committed with the corpus. T0 means every path is under `docs/`, `tests/` or is `*.md`.
   - Per PR and per layer it computes: flagged-on-merged-head (yes / no / unknown), escaped defect
     (yes / no / unknown), cost (from usage-ledger rows if captured, else unknown), latency (open to merge),
     and reliability events.
   - Aggregates per tier. A tier with fewer than `MIN_TIER_N = 10` PRs is reported as
     `insufficient-evidence`.
   - Falsification: the hypothesis is "for tier Tx, the automated stack's escaped-defect rate is no worse than
     for tiers where a human decides". It is falsified for a tier if at least one deterministic escaped defect
     there was flagged by no layer, at a rate above the human-decided baseline. If the baseline is unobservable
     (too few T3 PRs), the verdict is `unknown`, not pass.

4. **Recommendation.** One tiered review policy table (tier -> required layers -> human decision yes/no), with
   each cell labelled `verified`, `corpus`, `unknown` or `vendor-hypothesis`. The expected candidate shape,
   still a hypothesis until measured:
   - T0/T1: CI plus one bot review, as today.
   - T2: add an independent review receipt, which needs a new `pull_request` subject kind in ADR 025 (a
     follow-up, not implemented here).
   - T3: human, unchanged.
   Any proven gap becomes a follow-up issue draft in the report; no issue is filed automatically.

5. **Measurements schema** in `docs/spikes/1139/measurements.json`. Every metric is either a number or the
   string `"unknown"`, so unknown is never zero. This also makes the report reviewable later as an ADR 025
   `spike_report` subject (a `measurements/` directory, consistent with `MEASUREMENTS_DIR`).

## Alternatives

- **Live A/B with a new specialized reviewer agent on open PRs.** Dropped. It costs model budget, touches live
  PRs (comments or reviews are GitHub writes), and adds a reviewer before evidence exists. The issue's non-goals
  rule this out, and it overlaps .github#419.
- **Adopt the article's tiering directly and change `decide()` now.** Dropped. It is a rollout and an authority
  change without MCTL evidence, which violates the issue's invariants.
- **Measure only through the usage ledger or `context_eval` metrics (#1014 approach).** Dropped as the sole
  method. Those give cost and latency but have no per-layer defect-catch signal. They are reused as cost inputs
  only.

## Platform impact

- No migration, no runtime, config, policy or gitops change. New files: one spike doc, a corpus and
  measurements directory under `docs/spikes/1139/`, one tool, and one test file.
- Resource impact: the capture is a one-off set of read-only `gh api` calls, rate-limited and with no model
  spend. Replay runs offline in CI time only.
- Risks and mitigations:
  - Undercounting escaped defects because only deterministic links are counted. Mitigation: report it
    explicitly; any tier verdict that depends on that count is labelled as such.
  - A small corpus, the #1015 failure mode. Mitigation: the `MIN_TIER_N` threshold forces
    `insufficient-evidence` and a DEFER.
  - Untrusted captured PR content. Mitigation: only structured fields are parsed; no free text drives
    classification.
  - Predicate drift between the harness and the shepherd. Mitigation: import the shepherd constants instead of
    duplicating them.
  - The spike doc touches no `agents/` path, so it is not a protected-tree PR. The tool lives in `tools/`.
