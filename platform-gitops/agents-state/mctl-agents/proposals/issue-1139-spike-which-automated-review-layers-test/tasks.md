# Tasks: issue-1139-spike-which-automated-review-layers-test

- [ ] 1. Write the duplicate map in `docs/spikes/1139-tiered-review-policy.md`, covering every review layer
  listed in design.md, with owner, trigger, gating/advisory and head binding. Record the
  overlap/superseded/independent status of mctlhq/.github#419, mctl-agents#1128, #1124, #905, #986 and mctl-api
  #1226. — DoD: every row cites a file:symbol or issue; no layer is described from vendor claims alone.
- [ ] 2. Pre-register the experiment in the same doc: hypothesis, tier definitions T0-T3, T2 path list,
  `MIN_TIER_N = 10`, corpus window (default 90 days), deterministic defect-link rules, and the falsification
  rule. (depends on 1) — DoD: the section is committed before any corpus is captured, and the commit SHA is
  cited in the report.
- [ ] 3. Implement `tools/spike_1139_review_tiers.py capture` (read-only `gh api` GET, `feat/agents-*` PRs,
  structured fields only) and capture the frozen corpus into `docs/spikes/1139/corpus/`. (depends on 2) — DoD:
  the corpus is committed with its capture timestamp and the gitops revision used for shepherd service modes;
  no write call exists in the tool.
- [ ] 4. Implement `replay`: `classify_tier` (importing `run_shepherd.AGENT_DEFINITION_PATH_PREFIXES`,
  `NEVER_MERGE_SERVICES` and the owner-go label constant), per-layer flagged/escaped/cost/latency/reliability,
  and per-tier aggregation into `docs/spikes/1139/measurements.json`. (depends on 3) — DoD: replay is
  deterministic, offline, and every unobserved value is the string `unknown`.
- [ ] 5. Write the results, one tiered review policy recommendation table, and follow-up issue drafts (one per
  proven gap; for example, an ADR 025 `pull_request` subject kind or wiring `evaluate_review_gate` for T2) into
  the spike doc. (depends on 4) — DoD: exactly one recommendation; each cell is labelled `verified`, `corpus`,
  `unknown` or `vendor-hypothesis`; tiers below `MIN_TIER_N` say `insufficient-evidence`; any removal of a human
  decision is stated as an owner decision, not done.
- [ ] 6. Leave the issue open for the owner's decision, and link the PR with `Refs #1139` (not `Closes`).
  (depends on 5) — DoD: the PR diff contains no change under `orchestrator/`, `agents/` or `config/`.

## Tests

- [ ] T1. `tests/test_spike_1139_review_tiers.py`: `classify_tier` returns T3 for a path under each
  `AGENT_DEFINITION_PATH_PREFIXES` entry, for the `merge:owner-go` label, and for each `NEVER_MERGE_SERVICES`
  repo; T0 for docs- and tests-only paths; T1 for ordinary code; T2 for a pinned sensitive path.
- [ ] T2. Replay of a fixture with a missing review event yields `unknown` for that layer, never `no` or `0`.
- [ ] T3. A tier fixture with fewer than `MIN_TIER_N` PRs yields `insufficient-evidence`.
- [ ] T4. Replay is deterministic: two runs over the committed corpus give byte-identical `measurements.json`.
- [ ] T5. Replay with network disabled (monkeypatched `httpx` / `subprocess` raising) still succeeds.
- [ ] T6. A guard test asserts the capture subcommand issues only GET requests (no `-X POST/PATCH/PUT/DELETE`,
  no `gh pr merge|review|comment`).

## Rollback

The spike adds only docs, a corpus, a tool and a test. Rollback is reverting the PR. No runtime, policy, gitops
or merge behaviour is changed, so there is no state to unwind.
