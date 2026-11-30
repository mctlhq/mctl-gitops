# Tasks: issue-1154-feat-devloop-signal-to-recheck-a-parked

- [ ] 1. Add the constants and dataclasses to `orchestrator/temporal/workflows/dev_loop.py`.
  - Constants: `REFRESH_APPROVAL_UPDATE = "refresh_approval.v1"`, `GRANT_REFRESH_PATCH = "grant-refresh-on-demand"`, `REFRESH_MIN_SPACING`, `REFRESH_MAX_PER_RUN`, `_MAX_REFRESH_OUTCOMES`, plus the outcome and reason string constants.
  - Dataclasses: `RefreshRequest` and `RefreshOutcome`.
  - Workflow state initialised in `__init__`: `_refresh_park`, `_refresh_pending`, `_refresh_results`, `_refresh_count`, `_last_refresh_at`.
  - DoD: imports cleanly, and the existing test suite is green.
- [ ] 2. (depends on 1) Add the `refresh_approval` Update and its read-only `.validator`, and the `approval_refresh_state` query.
  - The validator follows the exact order in design.md section 1.
  - The handler calls `workflow.patched(GRANT_REFRESH_PATCH)` lazily, then records the pending refresh and awaits its own result with no timer.
  - Add the worker env switch `DEVLOOP_REFRESH_ENABLED`. When it is false, the validator refuses with `disabled`.
  - DoD: unit tests T1-T4 pass.
- [ ] 3. (depends on 2) Add the `_run_pending_refresh` and `_resolve_refresh` helpers and wire them into the main approval park in `_run_loop`.
  - Extend the wake predicate with the pending-refresh term.
  - Map `fresh`, `unreadable`, `capped` and `superseded` to the outcomes in design.md section 2.
  - Complete a `superseded` outcome only after the existing `_request_canonical_approval` re-request.
  - Leave `approval_deadline`, `last_issue_read` and the hourly tick untouched.
  - Set and clear `_refresh_park` around the loop.
  - DoD: T5-T8 pass.
- [ ] 4. (depends on 3) Wire the same helper into `_await_canonical_reapproval` for `after_flip=False` only, through a `refreshable=True` keyword on `_await_reapproval`.
  - DoD: T11 passes. The post-flip park refuses with `not_parked`.
- [ ] 5. (depends on 3) Resolve any pending refresh with `not_applicable/park_ended` on every park exit, and in `run`'s exit path.
  - DoD: T12 passes. No "unfinished update handler" warning appears in any DevLoop test.
- [ ] 6. (depends on 2) Add a `refresh-approval <workflow_id> --by <who> --reason <text>` subcommand to `orchestrator/temporal/cli.py`.
  - It uses `get_workflow_handle(...).execute_update(DevLoopWorkflow.refresh_approval, ..., id="refresh-<uuid4>")`, and must never use a start or with-start call.
  - DoD: a CLI test asserts that the update is sent to an existing handle with no start call.
- [ ] 7. (depends on 3) Add a replay scenario `parked_refresh` to `tests/replay_scenarios.py` and record `tests/fixtures/histories/dev_loop_refresh.json` with `tools/record_workflow_history.py`.
  - The scenario is a parked loop that gets one `unchanged` refresh, one `superseded` refresh, and then an approval.
  - DoD: the fixture is committed and T10 covers it.
- [ ] 8. (depends on 1-7) Update the module docstring "Grant freshness" paragraph and `docs/` (if a DevLoop operator page exists) with the caller contract from design.md section 5.
  - The contract covers the outcomes, the reasons, the error mapping and the no-start rule.
  - DoD: the contract text matches the code's constants.

## Tests

All tests go in `tests/test_dev_loop_workflow.py` and reuse the #701 `_start(..., digest_state=...)` harness unless noted. Each test names the guard whose removal must turn it red.

- [ ] T1. Not parked: an Update sent while the investigator runs and while merge-watching is refused with `not_parked`, and adds no history events (event count before equals event count after). Guard: the `_refresh_park` check.
- [ ] T2. A legacy non-canonical loop, and a canonical loop with `grant-freshness` patched off, are refused with `freshness_not_enabled`. Guard: the canonical and freshness check.
- [ ] T3. Already decided: approve with the requested `aar_`, then refresh. The result is `already_decided`, and `delegated` holds exactly one approve. Guard: the `_is_approved()` check.
- [ ] T4. Flooding: a second Update while one is pending gets `in_flight`, and one inside 5 minutes gets `rate_limited`. The 25th accepted Update gets `budget_exhausted`, and the hourly tick still supersedes after that. The same `update_id` repeated returns the identical result. Guard: each bound, one at a time.
- [ ] T5. Unchanged digest: the outcome is `unchanged`, `requests` length is still 1, and no `post_issue_comment` or `notify_devloop_decision` call is made. Guard: the mapping of `fresh`.
- [ ] T6. Changed digest: the outcome is `superseded` with `old_ref` equal to `aar_test` and `new_ref` equal to `aar_test_a1`. Exactly one new request, one comment and one notify are made, within minutes and not after `GRANT_FRESHNESS_INTERVAL`. A late approve on `aar_test` is ignored, and an approve on `aar_test_a1` flips. Guard: the predicate wake term.
- [ ] T7. Unreadable digest: the outcome is `unknown`, the grant is unchanged, nothing is flipped, and the outcome is never `unchanged`. Also a loop with no bound digest gets `no_bound_grant`, not `unchanged`. Guards: the `unreadable` mapping and the bound-digest precheck.
- [ ] T8. Cap: with `_supersede_count` at `MAX_GRANT_SUPERSEDES`, a refresh on a changed digest returns `capped`, and the loop ends with "approval superseded too many times".
- [ ] T8b. No-decision invariant: across T5-T8, assert that no `submit_delegated_approve`, `submit_and_wait` (CWFT) or implementer activity was scheduled, and that `_approved` is never set by the Update.
- [ ] T9. History budget: measure the events added per accepted `unchanged` refresh and per `superseded` refresh, and assert both stay at or below the numbers stated in design.md section 4.
- [ ] T10. Replay, in `tests/test_workflow_replay.py`: every existing `tests/fixtures/histories/*.json` replays green against the new code, and the new `dev_loop_refresh.json` replays green. A content assertion checks that the `grant-refresh-on-demand` marker precedes the first refresh-driven `check_grant_freshness`. A negative check shows that removing the predicate guard, so the park wakes on something other than an accepted refresh, turns `dev_loop_parked.json` red.
- [ ] T11. Re-approval park: after a resume-driven transition (`after_flip=False`), a refresh supersedes there too. In the post-flip park it is refused with `not_parked`.
- [ ] T12. Park exit with a pending refresh: abandon, and separately the issue closing while a refresh's activity runs. The Update returns `not_applicable/park_ended` or `abandoned`, and the workflow completes without an unfinished-handler warning.
- [ ] T13. Concurrent approve and amendment: approve and refresh in the same task. Approve wins, the pre-flip `_ensure_fresh_grant` still supersedes if the digest changed afterwards, and the refresh outcome is `already_decided`.
- [ ] T14. Unknown id: the CLI and client call against a non-existent workflow id returns not-found, and no workflow is started (list workflows before and after).

## Rollback

- **Before any release:** revert the PR. Nothing is deployed, because the mctl-agents release hold stays.
- **After a release:**
  1. Set `DEVLOOP_REFRESH_ENABLED=false` on `mctl-agents-worker`. The validator then refuses everything with no history written, and the hourly freshness tick keeps working as before.
  2. Only after every run that recorded `refresh_approval.v1` has left its park or completed, or was ended with `abandon`, may the image be rolled back. An older worker cannot replay a history that contains the accepted Update.
  3. Otherwise, fix forward.
