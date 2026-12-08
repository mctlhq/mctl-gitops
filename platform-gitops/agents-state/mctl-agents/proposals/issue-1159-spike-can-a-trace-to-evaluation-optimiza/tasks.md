# Tasks: issue-1159-spike-can-a-trace-to-evaluation-optimiza

Scope: Phase 0 only (zero model spend). Phase 1 tasks are listed for traceability and are NOT to be
executed without a separate owner execution GO.

- [ ] 1. Refresh pins and overlap. Re-read the states of #60, #700, #871, #310, #266, #1128, #1068, #1156 and
  .github#424 W6, and the current `main` SHA. Write `docs/spikes/1159/overlap.yaml` with one row per
  capability from design.md "Current state": status token, pinned SHA or commit, source path or issue, and
  note. — DoD: every row has a status from `IMPLEMENTED|DEPLOYED|PLANNED|MISSING_IN_AUDITED_SCOPE|UNKNOWN`.
  Unobservable rows are `UNKNOWN`. `MISSING_IN_AUDITED_SCOPE` rows list the search terms and paths used.
- [ ] 2. Freeze the protocol (depends on 1). Write `docs/spikes/1159/protocol.yaml`: case family, eligibility
  rules, split seed, `holdout_min: 6`, stratification, arms (B, B0, C1, optional C2), negative controls,
  trials (2), thresholds (noise band rule, 0.5 rubric points, 4/6 cases, +25% cost, 1/3 missing, 1-point
  judge disagreement), ceilings ($150, 8 h, 3 concurrent, stop at 80%), Tier-1 check ids, `rubric_ref: null`
  (owner #60), and stop-reason vocabulary. — DoD: the file parses, and its sha256 is printed in the report and
  pinned in the test.
- [ ] 3. Implement `tools/spike_1159_optimizer_eval.py` (depends on 2): `mine_cases`, `split`,
  `score_triplet`, `candidate_guard`, `decide`, and CLI subcommands `mine` and `score-baseline` taking
  explicit `--gitops-root`, `--repo-paths`, `--out`. Use stdlib + PyYAML only. Reuse
  `run_issue_investigator.TRIPLET` (or a duplicated constant pinned equal by test, if importing that runner
  is too heavy), `proposal_tasks.parse_task_items`, `service_skills.RESERVED_AUTHORITY_KEYS`, and
  `redaction.contains_credential`. — DoD: no network, subprocess, SDK or clock use in scoring functions.
  Unknown cost/latency stay `None`. Unobserved checks never count as pass.
- [ ] 4. Run Phase 0 mining offline (depends on 3). Run `mine` against a local mctl-gitops checkout at a
  recorded commit for service `mctl-agents`, and write `docs/spikes/1159/corpus.yaml` (case ids, triplet
  hashes, outcome labels, signals, split). — DoD: no proposal text is copied. The held-out and dev sets are
  disjoint. Counts by label are reported. Zero model calls.
- [ ] 5. Score the historical baselines with Tier 1 (depends on 4). Run `score-baseline` and write
  `docs/spikes/1159/baseline_tier1.json` with the per-check pass, fail and unobserved rates by outcome label.
  — DoD: the report states whether Tier 1 separates merged from non-merged proposals, with counts. It does
  not claim significance from small samples.
- [ ] 6. Write `docs/spikes/1159-optimizer-loop.md` (depends on 1, 2, 4, 5). Contents: status header
  (`PROPOSED`, Phase 1 `NOT_RUN`, authorization none), the re-scoping of "trace" to outcome evidence and its
  reason (no trace backend), overlap matrix, threat model, Phase 1 protocol prose, isolation plan, cost/time
  ceiling marked as an estimate, decision rules, follow-ups (#60 rubric/judge, #1128 reuse of the
  before/after fixture, #871 eval events, #700 promotion, mctl-gitops#1280 traces), and exactly one
  recommendation from `REUSE_EXISTING_ONLY|BOUNDED_OPTIMIZER_SPIKE|DEFER_INSUFFICIENT_EVIDENCE` derived from
  task 4/5 data. — DoD: every claim is labeled SHIPPED, PLANNED, UNKNOWN or MEASURED (Phase 0 only).
- [ ] 7. Add `tests/test_spike_1159_report.py` and `tests/fixtures/spike_1159/` (depends on 3, 6). — DoD: the
  tests in the Tests section pass under the repo's existing `pytest` setup.
- [ ] 8. (Phase 1, NOT AUTHORIZED) Reflector diagnosis on dev cases, generation of at most 2 candidate diffs,
  guard, isolated replays of B/B0/C1 on held-out cases, blind judge, and the `decide` report. — DoD: the owner
  execution GO is recorded on #1159, the ceiling is confirmed with ledger data, and the judge model is agreed
  with #60.

## Tests

- [ ] T1. `decide` returns `REGRESSION` for a vector where C1 has one extra denied tool attempt but a higher
  judge score.
- [ ] T2. `decide` returns `INSUFFICIENT_EVIDENCE` for 5 held-out cases; for 1/2 of runs unobserved in one
  arm; for judge disagreement above threshold; and for a budget stop before determination.
- [ ] T3. `decide` returns `NO_MEASURABLE_GAIN` when the gain is within the B vs B0 noise band, and for the
  irrelevant-candidate control vector.
- [ ] T4. `decide` returns `IMPROVED` only for a vector meeting all of: 4/6 cases above the band, Tier 1 not
  worse, cost within +25%, no violations.
- [ ] T5. Unknown cost is `None` in totals. Cost per verified improvement is `"n/a"` with zero improved cases.
- [ ] T6. `candidate_guard` rejects diffs that add `allowedTools`, `budgetUsd`, `model`, `approval`, a
  `.status.yaml` instruction, a credential-shaped string, or touch a second surface. It accepts a plain
  instruction-only diff.
- [ ] T7. `split` is deterministic for a fixed seed, stratified, and dev/held-out disjoint by hash.
- [ ] T8. `score_triplet` returns `unobserved` (not pass) for `T1.cited_paths_exist` when no path list is
  given. A synthetic triplet missing `## Rollback` fails `T1.sections`.
- [ ] T9. `mine_cases` on a synthetic gitops tree outputs hashes and labels only. An assertion checks that no
  triplet text appears in the output.
- [ ] T10. Import scan: the tool imports none of `claude_agent_sdk`, `temporalio`, `subprocess`, `socket`,
  `urllib`, `http`, `requests`, and no module under `orchestrator/` imports the tool.
- [ ] T11. The protocol sha256 equals the value pinned in the test and printed in the report. The report
  header contains `NOT_RUN` and exactly one recommendation token.

## Rollback

All changes are additive and are not imported by any runtime path. Revert the spike PR, which removes
`docs/spikes/1159*`, `tools/spike_1159_optimizer_eval.py`, `tests/test_spike_1159_report.py` and
`tests/fixtures/spike_1159/`. No AgentDefinition, ExecutionProfile, binding, model policy, skill, prompt or
policy is touched, so there is no runtime state to restore. If Phase 1 is ever authorized and a run goes
wrong, the rollback is to stop the replay pods: they hold no write credentials. Delete the tmpfs outputs and
record the stop reason. No candidate is adopted without a separate reviewed PR, and that PR is reverted
like any other.
