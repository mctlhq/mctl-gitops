# Tasks: issue-957-fix-shepherd-do-not-wait-forever-on-merg

- [ ] 1. Make `_fetch_required_status_check_contexts` in `orchestrator/run_shepherd.py` return `None` on probe failure, and add `required_contexts_known: bool = True` to `PRSnapshot`, set to False when the probe failed — DoD: `required_contexts` is still `()` on failure, every other snapshot field is unchanged by a failed probe, and the per-tick `info:` line shows `bp_probe=ok|failed`.
- [ ] 2. Add `rest_mergeable`, `rest_mergeable_state` and `merge_state_source` to `PRSnapshot` (all defaulted), plus a pure `effective_merge_state(...)` helper. In `_fetch_pr_snapshot`, call `repos/{repo}/pulls/{n}` only when GraphQL `mergeStateStatus` is in `UNKNOWN_MERGE_STATES`, and store the effective value in `merge_state_status` (depends on 1) — DoD: GraphQL known wins; REST is used only when its `head.sha` matches; a REST failure yields `UNKNOWN`; the `info:` line shows `merge_state_source=`.
- [ ] 3. In `orchestrator/ci_checks.py::_read_required_checks`, return `CIStatus(known=False)` when `required_contexts_known` is False and a head-pinned context has `required is None` and no override (depends on 1) — DoD: contexts that carry `isRequired` behave exactly as before; `getattr` with a default keeps the `_PRLike` fakes working.
- [ ] 4. Add the `merge-conflict` decision to `decide()` right after the `address-review` return, in both full and fix-only modes (depends on 2) — DoD: DIRTY plus no fresh findings or actionable CI returns `("merge-conflict", None)`; DIRTY with findings still returns `address-review`; draft, review-unknown and not-responded still win.
- [ ] 5. Add the `unknown_bounded` keyword to `decide()` (default `not fix_only`) and pass `(not fix_only) or _merge_owner_for(service) == "human-codeowner"` from `process_one` — DoD: mctl-gitops UNKNOWN reaches `merge-state-unknown`; pr-steward and devloop-workflow fix-only services still `wait`; the `pr_merge.py` call site is unchanged.
- [ ] 6. Handle `merge-conflict` in `process_one` (depends on 4): a change-only `needs-triage` write with `failure.code=merge-conflict`, `stage=shepherd`, the `github` projection with `blocking_reason=conflict` and the head SHA; clear the `merge_unknown_*` fields; no `review_attempts` charge; one marker-deduplicated PR comment per head (`<!-- mctl-shepherd:merge-conflict:<sha> -->`, mentions defanged) — DoD: a second tick on the same head writes nothing and posts nothing; the result decision is `needs-triage`.
- [ ] 7. Add `mergeable_state: str | None = None` to `PRState` in `orchestrator/temporal/activities/pr_state.py`, filled from the REST payload already read — DoD: no new HTTP call; old recorded results still deserialize.
- [ ] 8. In `dev_loop.py::_track_ownership`, behind `workflow.patched("merge-state-progress")`, track `_owned_merge_state` (carried through the continue-as-new resume payload with a default) and write `progress` with evidence `merge_state <old>-><new> on <sha8>` when the merge state moves between two known values on the same head (depends on 7) — DoD: an unchanged state, or `unknown`/`None`, writes no progress; a head move behaves as before; legacy histories replay.
- [ ] 9. Update the module docstring env section and the `SHEPHERD_MERGE_UNKNOWN_MAX` comment to describe the human-codeowner bound and the REST fallback — DoD: the docs match the code.

## Tests

- [ ] T1. `#2308` reproduction (`tests/test_run_shepherd.py`): mock GraphQL `mergeStateStatus=UNKNOWN`, the branch-protection probe raising `CalledProcessError("Resource not accessible by integration")`, and REST `{mergeable: true, mergeable_state: "clean", head.sha: <same>}`, with checks carrying `isRequired`. Assert that the snapshot has `merge_state_status == "CLEAN"`, `merge_state_source == "rest"` and `required_contexts_known is False`. Assert that `decide(..., fix_only=True)` returns `defer-merge` and that full mode returns `merge`, not `wait`.
- [ ] T2. Same as T1 with REST `mergeable: null`: four `process_one` ticks on service `mctl-gitops` end in `review-stuck` with the merge-unknown note, and `merge_pr` is never called.
- [ ] T3. `#2312` reproduction: approved and green on head, `merge_state_status="DIRTY"`, service `mctl-gitops`. `decide` returns `merge-conflict`. `process_one` writes needs-triage with `failure.code=merge-conflict`, `stage=shepherd`, `github.blocking_reason=conflict`, and posts exactly one comment. A second tick writes and posts nothing, and `review_attempts` is unchanged.
- [ ] T4. DIRTY with a fresh P2 finding returns `address-review`, not `merge-conflict`.
- [ ] T5. REST head SHA differs from the GraphQL head: the effective state stays `UNKNOWN`.
- [ ] T6. `effective_merge_state` table test: GraphQL known wins over REST; REST `dirty`/false maps to `DIRTY`; REST `blocked`/`behind` with `mergeable=true` maps to `UNKNOWN`.
- [ ] T7. `ci_checks`: `required_contexts_known=False` plus a context with `isRequired=None` gives `known=False`; the same context with `isRequired=True` and green gives `known=True` with no blockers; an override entry restores `known=True`.
- [ ] T8. `pr_state` activity: the REST payload's `mergeable_state` is copied into `PRState`; a missing key gives `None`.
- [ ] T9. DevLoop workflow test (the existing fake-activity harness): polls with the same head and `mergeable_state` clean, clean, dirty, dirty give exactly one extra `progress` call with evidence `merge_state clean->dirty`; `unknown` in between gives no progress; replaying a pre-marker history gives no new commands.
- [ ] T10. Ownership invariant: with a DevLoop owning the slug, the cron path (`_filter_dev_loop_owned`) still excludes it after a `merge-conflict` write.
- [ ] T11. Regression: `test_decide_merge_state_unknown_fix_only_stays_wait` and `test_reconcile_preserves_confirmed_conflict_when_github_is_unknown` pass unchanged.

## Rollback

Revert the PR. The shepherd image is pinned through the agent registry, so you
can also roll back with `mctl_rollback_agent` (shepherd, production). Data left
behind is compatible either way: the `needs-triage`/`merge-conflict` entries use
the shape `reconcile_one` already writes, and `reconcile_one` keeps repairing
them. The `merge-state-progress` patch marker must stay in the workflow code
(use `workflow.deprecate_patch` later), never be deleted while histories that
recorded it are open. If only the DIRTY handling misbehaves, `process_one` can
map `merge-conflict` back to `wait` in a one-line hotfix while the rest stays.
