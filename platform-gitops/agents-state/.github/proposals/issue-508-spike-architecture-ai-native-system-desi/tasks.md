# Tasks: issue-508-spike-architecture-ai-native-system-desi

All tasks are read-only research unless separately authorized. No implementer, no `agents:intake`, no child issue creation. The standard DevLoop approval signal starts an implementer: do not send it for this research-only proposal. Use a separately authorized read-only research path; if unavailable, HOLD and report the blocker. Merging this amendment does not authorize execution.

- [ ] 1. Re-pin the six default-branch SHAs and the mctl-gitops SHA; diff
  against design.md's pinned table — DoD: table updated; every cell whose
  cited file changed is re-read or downgraded to UNKNOWN.
- [ ] 2. (depends on 1) Resolve UNKNOWN cells that need only source reads:
  K4 caching (mctl-api, academy), K7 circuit breaker (re-run code search
  without rate limit), K10 saga/compensation in `orchestrator/temporal/`,
  K11 academy decision records — DoD: each cell scored with evidence or kept
  UNKNOWN with the read failure stated.
- [ ] 3. (depends on 1) Locate the authoritative mctl-api deployment config
  (replicas, resources, probes) in mctl-gitops — DoD: K6/K8 mctl-api cells
  cite it, or the open question stays recorded.
- [ ] 4. Obtain DevLoop 30/90-day per-stage durations through an authorised
  read (owner-granted scope or owner-exported sanitised data) — DoD: queue,
  execution, review and rework p50/p95 reported, or UNAVAILABLE retained.
  No estimate.
- [ ] 5. (depends on 2-4) Finalise the matrix: aggregates per repository
  computed over scored cells only, with N/A and UNKNOWN counts reported
  separately — DoD: matrix passes the review checklist in design.md section 7.
- [ ] 6. (depends on 5) Post the draft amendments in design.md section 5 as
  comments proposed to the owners of #393, #424, #414, mctl-agents#1101 and
  mctl-agents#455, only after owner approval — DoD: each comment links the
  matrix row; no issue state, label or epic changed.
- [ ] 7. Optional, docs-only, after approval: publish the report as
  `docs/spikes/ai-native-system-design-maturity.md` in mctlhq/.github with a
  machine-readable `docs/spikes/ai-native-system-design-maturity/matrix.yaml`
  and add an index line under `# Spikes` in `AGENTS.md` — DoD: PR passes
  `codex-review / review` and `claude-review`; commit carries the `Agent:`
  trailer.
- [ ] 8. Optional (depends on 7): stdlib Python validator
  `docs/spikes/ai-native-system-design-maturity/validate_matrix.py` enforcing
  the scoring rules — DoD: tests in T1-T4 pass locally.

## Tests

- [ ] T1. Validator rejects a cell scored 1-5 without repository, SHA and path.
- [ ] T2. Validator rejects a score of 4 without a deployed-artefact evidence
  item and a score of 5 without a dated measurement.
- [ ] T3. Validator computes aggregates excluding N/A and UNKNOWN and reports
  their counts.
- [ ] T4. Validator rejects evidence whose only source is a closed issue.
- [ ] T5. Manual: independent reviewer samples 10 cells per design.md section 7
  and records pass/fail per cell. Not executed in this run.

## Rollback

Nothing is deployed or mutated. To roll back, mark the proposal rejected in
GitOps `agents-state`; if task 7 was merged, revert that docs-only PR in
mctlhq/.github. Amendment comments (task 6) are advisory and can be
withdrawn by a follow-up comment.

## Mandatory AMEND acceptance before any owner decision

- [ ] Enumerate original concepts × six repositories with explicit UNKNOWN/N/A and rationale; verify every high-impact and level 4/5 claim; record successful test evidence for level 3 and actual dated observations for level 5.
- [ ] Re-pin all evidence, reconcile GitOps revisions, and distinguish telemetry access denial from missing instrumentation.
- [ ] Obtain independent review bound to exact revised proposal SHA/digest; confirm a research-only completion path that cannot start Implementer. If unavailable, HOLD. Do not approve the existing or superseding grant automatically.
