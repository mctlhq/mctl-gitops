# Spike #1139: tiered automated review policy for agent-written DevLoop PRs

## Context

Issue mctlhq/mctl-agents#1139 (scout-generated, lifecycle `proposed`) asks which automated review layers
(tests, specialized reviewer agents, policy checks) can replace line-by-line human review of agent-written PRs
in DevLoop. The expected outcome is a **tiered review policy proposal**: a duplicate map, bounded experiment
evidence measured on the current MCTL workload, follow-ups for proven gaps, and one recommendation. It is a
spike: no rollout and no authority expansion.

Reading the code changes the premise. DevLoop already merges most agent PRs with no line-by-line human review.
`orchestrator/run_shepherd.py` `decide()` merges when CI is green and the gating bots (`GATING_BOTS` =
`claude[bot]`, `chatgpt-codex-connector[bot]`) report no unaddressed P1/P2 findings on the current head. A human
decision is required only for three classes: PRs that touch protected trees (`AGENT_DEFINITION_PATH_PREFIXES`,
policy rule `github-pr-merge-agent-definition`), PRs reserved with `merge:owner-go`, and repos listed in
`NEVER_MERGE_SERVICES`. The human approval DevLoop does require happens earlier, at the proposal (decide page).
So the real question is not "can automation replace human review?". It is: "is the current automated layer
stack calibrated per risk tier, and which tiers could safely move between automatic and human, based on
evidence?" The independent review-receipt gate (ADR 025, `orchestrator/review_receipts.py`) exists but nothing
consumes it yet. That gap is the main candidate layer.

## User stories

- AS the platform owner I WANT a duplicate map of every review layer that already exists for agent PRs SO THAT
  no parity-only capability or second owner is created.
- AS the platform owner I WANT measured catch rate, cost, latency and reliability per layer and per risk tier on
  real merged DevLoop PRs SO THAT the tier policy rests on MCTL evidence, not vendor claims.
- AS the platform owner I WANT one recommendation (a tiered review policy) with explicit follow-up issues SO THAT
  I can decide adoption separately from implementation.
- AS a DevLoop operator I WANT the existing approval and merge boundaries to stay unchanged during the spike SO
  THAT the study cannot widen what automation may merge.

## Acceptance criteria (EARS)

- WHEN the spike is delivered THE SYSTEM SHALL contain `docs/spikes/1139-tiered-review-policy.md` with a
  duplicate map listing each existing review layer (CI required checks via `orchestrator/ci_checks.py`,
  `claude[bot]` review, Codex review comment and connector, `decide()` P1/P2 gate, `MAX_REVIEW_ATTEMPTS`, the
  protected-tree, owner-go and never-merge rules, `policy_checkpoint` merge rules, the proposal decide page,
  ADR 025 receipts, `sdd/verify.py` `SpecVerdict`, the spike #918 oracle classes). Each entry SHALL name its
  owner (file or issue), its trigger, and whether it gates or is advisory.
- WHEN the duplicate map is written THE SYSTEM SHALL check each Related issue (mctlhq/.github#419,
  mctl-agents#1128, mctl-agents#1124) and the overlapping proposals (#905, #986, mctl-api #1226) and record for
  each one whether it overlaps, is superseded, or is independent.
- WHEN the experiment runs THE SYSTEM SHALL replay only a frozen, committed corpus of already-merged or
  already-closed agent-authored PRs (branch prefix `feat/agents-`) through an offline harness
  `tools/spike_1139_review_tiers.py`. The harness SHALL make no network call, no model call and no GitHub write
  at replay time.
- WHEN a corpus PR is classified THE SYSTEM SHALL assign exactly one risk tier from a closed set (T0 docs/tests
  only, T1 ordinary code, T2 contract or security-sensitive code, T3 protected trees, owner-go or never-merge),
  using only trusted fields (changed paths, labels, repo). It SHALL NOT use PR free text.
- WHEN a post-merge defect signal is linked to a corpus PR (a revert, a fix-forward PR or issue that references
  it, or an incident tied to it) THE SYSTEM SHALL record which layers, if any, had flagged the defect on the
  merged head.
- THE SYSTEM SHALL report, per layer and per tier, the baseline vs candidate metrics: escaped defects (success),
  model cost from the usage ledger where recorded, time from PR open to merge (latency), and the share of ticks
  ending in `review-unknown`, `ci-unknown` or `review-stuck` (reliability).
- IF a metric was not observed for a PR or layer THEN THE SYSTEM SHALL record it as `unknown` and SHALL NOT
  count it as zero, pass or absent.
- IF the corpus has fewer than a pre-registered minimum of PRs in a tier (default 10) THEN THE SYSTEM SHALL
  report that tier's verdict as `insufficient-evidence` and SHALL NOT recommend a change for it.
- WHEN the report concludes THE SYSTEM SHALL give exactly one recommendation, a tiered review policy table that
  maps each tier to its required layers and to whether a human decision is required. It SHALL also give one
  follow-up issue draft per proven gap.
- WHILE the spike is in progress THE SYSTEM SHALL leave `run_shepherd.py` (`GATING_BOTS`, `VERDICT_STATES`,
  `decide()`, `NEVER_MERGE_SERVICES`, `AGENT_DEFINITION_PATH_PREFIXES`), `policy_checkpoint.py`
  `BUILTIN_POLICY`, the decide page flow and all gitops config unchanged.
- IF the recommendation would remove a human decision for any tier (including T3) THEN THE SYSTEM SHALL state
  it as an owner decision with a separate follow-up, and SHALL NOT implement it within this spike.

## Out of scope

- Wiring `evaluate_review_gate` into shepherd or DevLoop, adding a new reviewer agent, changing `GATING_BOTS`,
  or changing any merge, approval or policy rule. These become follow-ups only if the evidence supports them.
- Running live reviewer models against open PRs, or a paid model experiment.
- A new epic, runtime or service created for parity with the source article.
- Changing the proposal approval (decide page) flow.

## Open questions

- Corpus window: the most reasonable default is the last 90 days of merged or closed `feat/agents-*` PRs
  across the services the shepherd runs in `full` or `fix-only` mode. The owner may prefer a different window.
- Defect-linkage oracle: reverts and explicit `Fixes`/`Refs #<pr>` links are deterministic. Semantic links
  ("this fixes what X broke" without a reference) are not. The default counts only deterministic links and
  reports the rest as `unknown`. This undercounts escaped defects, and the report must say so.
- Whether the deployed shepherd CronWorkflow env (`SHEPHERD_FIX_ONLY_SERVICES`, `SHEPHERD_SKIP_SERVICES`)
  matches the comment in `services/labs/claude-remote/values.yaml`. This could not be observed in this run (see
  design.md Current state). The harness must read it from the gitops revision it pins.
- mctlhq/.github#419 ("Codex Security as independent specialized reviewer") is the closest overlapping owner.
  This spike treats it as one candidate layer and does not duplicate its evaluation.
