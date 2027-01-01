# Tasks: issue-1188-fix-shepherd-a-required-check-skipped-af

- [ ] 1. Add the sanitized regression fixture
  `tests/fixtures/ci_checks/portfolio-252-skipped-required.json`. It holds the
  rollup nodes for one run: `test` FAILURE (not required), `build` SKIPPED
  (required), others SUCCESS, all on one synthetic head. It also holds the
  workflow YAML text with `build: needs: test`. — DoD: the fixture contains no
  real tokens or URLs other than synthetic ones, and loads in tests.
- [ ] 2. In `orchestrator/ci_checks.py`, add the defaulted
  `CheckBlocker.gates: str | None = None`, a `SkipEvidence` dataclass,
  `CIStatus.unresolved_skips: tuple = ()`, and the `skip_blocked` / `unresolved`
  properties. — DoD: all existing tests pass unchanged.
- [ ] 3. Add the pure `resolve_skip_dependency(skipped_name, failed_names, jobs)`.
  It maps names (literal `name:` or job key, matrix suffix stripped, `caller /
  callee` prefix) and computes the transitive `needs` closure. It returns
  `upstream` / `unrelated` / `ambiguous` and never raises. (depends on 2) — DoD:
  unit tests T5-T7 pass.
- [ ] 4. Add `_fetch_workflow_jobs(repo, workflow_path, rev)`. It does a bounded
  `gh api graphql` blob read (`SHEPHERD_CI_LOG_TIMEOUT_SECONDS`,
  `max_output_bytes`) followed by `yaml.safe_load`. It returns None on any
  failure, and None for an event other than `pull_request` /
  `pull_request_target`. (depends on 2) — DoD: never raises, and
  `tests/test_worker_isolation.py` still passes.
- [ ] 5. Extend `_read_required_checks` with the skipped-dependency analysis:
  group by `run_id`, trigger only when a required SKIPPED node and a
  non-success sibling exist, run one fetch per run, emit gated blockers
  (deduplicated), record unresolved skips, and set pending when the run has
  incomplete jobs. Add an injectable `graph_fetcher` keyword. (depends on 3, 4)
  — DoD: T1-T4 and T8-T14 pass. The existing path-filter test
  `test_skipped_and_neutral_required_checks_are_never_blockers` still passes, and
  its docstring is updated to state the new exception.
- [ ] 6. In `orchestrator/run_shepherd.py::process_one`, set `checks_green=False`
  via `dataclasses.replace` when `ci.known and ci.skip_blocked`. Clear
  `ci_probe_failures` only when `not ci.unresolved`. Add `ci_skipped_required=`
  to the tick line, plus one evidence line per gated blocker or unresolved skip
  (required check, failed job, conclusion, head, run id, check-run id). Correct
  the comment at the `checks_green` computation in `_fetch_pr_snapshot`.
  (depends on 5) — DoD: T15 and T16 pass.
- [ ] 7. In `decide()`, return `("ci-unknown", list(ci.unresolved))` when
  `ci.known and ci.unresolved`, and add the defense-in-depth
  `if ci is not None and ci.skip_blocked: return ("wait", None)` before the
  final merge/defer-merge return. In the `ci-unknown` arm, render
  `SkipEvidence` into notes and the `review-stuck` message as "dependency could
  not be verified". (depends on 5) — DoD: T17-T20 pass, and the pre-#411
  `ci=None` decision surface is unchanged.
- [ ] 8. Update `_format_check_name` and the feedback rendering to append the
  gated required check when `gates` is set. (depends on 2) — DoD: T21 passes.
- [ ] 9. Post a comment on #1201 / #1139 / mctlhq/.github#424 linking the fixture
  as an incident-to-eval candidate, as a PR description note only. (depends on 1)
  — DoD: the link is present in the PR body, and no runtime is added.

## Tests

- [ ] T1. portfolio#252 fixture: the required `build` SKIPPED and `test`
  FAILURE in the same run, with the YAML proving `needs: test`. The result is
  one actionable blocker `test` with `gates == "build"`, `known=True` and
  `skip_blocked`.
- [ ] T2. Path-filter skip: the required check SKIPPED and nothing failed in
  its run. No blocker, no unresolved skip, and the fetcher is never called.
- [ ] T3. Non-required failure alone (different run from any skipped required
  check, or no skipped required check). No blocker. Behaviour is unchanged.
- [ ] T4. Same run, failed job proven NOT in the `needs` closure: no blocker
  and no hold.
- [ ] T5. Transitive closure: `build needs lint`, `lint needs test`, `test`
  failed. Result: upstream.
- [ ] T6. Matrix name `test (3.12)` and a reusable `ci / test` both map. A
  duplicate or expression name gives ambiguous.
- [ ] T7. Malformed YAML or a non-mapping `jobs` gives ambiguous, never raises.
- [ ] T8. Fetcher returns None (unreadable, unknown event): an unresolved skip
  is recorded with a reason, and `skip_blocked` is set.
- [ ] T9. Stale head: the failed sibling has `_commit_oid` of an earlier head.
  It is ignored, so the skip is legitimate.
- [ ] T10. Duplicate check names across workflows or apps: a failure in a
  different `run_id` is never evidence.
- [ ] T11. Truncated contexts: `known=False`, unchanged, and the fetcher is
  never called.
- [ ] T12. Cancelled upstream: `CANCELLED` `test` upstream of skipped `build`
  gives an `infrastructure` blocker with `gates` set (the ci-infra path).
- [ ] T13. Pending dependency: a job in the skipped check's run is IN_PROGRESS,
  so `pending=True` and there is no blocker.
- [ ] T14. Current-head rerun success: the rollup holds the `test` SUCCESS node,
  so there is no failure and no blocker.
- [ ] T15. `process_one` on the fixture: the tick line shows
  `checks_green=False` and names `build` and `test`, the head and the run id.
- [ ] T16. Fetcher raises an arbitrary exception: `read_required_checks` does
  not crash. The skip is unresolved, and the probe counter is not cleared.
- [ ] T17. `decide()` on the fixture snapshot (`merge_state_status="UNSTABLE"`,
  head verdict APPROVED) in FULL mode returns `address-review` with
  `Blockers.checks == [test]`, never `merge`.
- [ ] T18. Same in FIX_ONLY mode: `address-review`, never `defer-merge`.
- [ ] T19. Unresolved skip: `decide()` returns `ci-unknown` in both modes. After
  `SHEPHERD_CI_PROBE_FAILURES_MAX` ticks, `process_one` flips to `review-stuck`
  with the "dependency could not be verified" note.
- [ ] T20. Unrelated non-required failure with `UNSTABLE` and APPROVED gives
  `merge` (full) and `defer-merge` (fix-only), as today. The Codex gate tests
  (`codex-review / review`) are unchanged and pass.
- [ ] T21. Feedback rendering for a gated blocker includes the skipped required
  check name.

## Rollback

Revert the PR. The change is confined to `orchestrator/ci_checks.py`,
`orchestrator/run_shepherd.py`, and new tests and fixtures, with no
`.status.yaml` schema change and no migration. Proposals that went to
`review-stuck` through the new hold can be moved back by the existing operator
procedure. As an immediate mitigation without a code revert, the deployed
shepherd keeps running the previous image tag until the release bump is
approved. The repository-level mitigation (adding the upstream check to the
ruleset, as done for portfolio) remains available independently.
