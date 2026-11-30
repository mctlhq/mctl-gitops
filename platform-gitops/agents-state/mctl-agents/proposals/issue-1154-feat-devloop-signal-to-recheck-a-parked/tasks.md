# Tasks: issue-1154-feat-devloop-signal-to-recheck-a-parked

- [ ] 0. Before any change to `dev_loop.py`, in its own commit: add a replay scenario for a **canonical `grant-freshness` approval park in which several hourly ticks fire** and record its fixture with `tools/record_workflow_history.py` on the unchanged code.
  - DoD: it replays green on the unchanged code, and forcing the park wake predicate to be true (a temporary mutation, shown in the PR) turns it red.
- [ ] 1. (depends on 0) Add the constants and dataclasses to `orchestrator/temporal/workflows/dev_loop.py`.
  - Constants: `REFRESH_APPROVAL_UPDATE = "refresh_approval.v1"`, `GRANT_REFRESH_PATCH = "grant-refresh-on-demand"`, `REFRESH_MIN_SPACING`, `REFRESH_MAX_PER_RUN`, `REFRESH_SUPERSEDE_RESERVE`, the payload bounds, `_MAX_REFRESH_OUTCOMES`, plus the outcome and reason string constants.
  - Dataclasses: `RefreshRequest` and `RefreshOutcome`.
  - Workflow state initialised in `__init__`: `_refresh_park`, `_refresh_pending`, `_refresh_results`, `_refresh_count`, `_last_refresh_at`.
  - DoD: imports cleanly, and the existing test suite is green.
- [ ] 2. (depends on 1) Add the `refresh_approval` Update and its read-only `.validator`, and the `approval_refresh_state` query.
  - The validator follows the exact order in design.md section 1.
  - The handler calls `workflow.patched(GRANT_REFRESH_PATCH)` lazily, then records the pending refresh and awaits its own result with no timer.
  - Add the worker env switch `DEVLOOP_REFRESH_ENABLED`, read once at module import into `_REFRESH_ENABLED` and used only in the validator. Any value other than unset or `true` refuses with `disabled`. No gitops change is needed to enable it.
  - Enforce the payload and update-id bounds (`invalid_request`).
  - DoD: unit tests T1-T4, T17 and T18 pass.
- [ ] 3. (depends on 2) Add the `_run_pending_refresh` and `_resolve_refresh` helpers and wire them into the main approval park in `_run_loop`.
  - Extend the wake predicate with the pending-refresh term.
  - Implement the `accepted` / `held` / resolved state machine and the order of handling in design.md section 2, including `grant_replaced`.
  - Complete a `superseded` outcome only after the existing `_request_canonical_approval` re-request.
  - Keep the absolute `next_tick_at`; leave `approval_deadline` and `last_issue_read` untouched.
  - Set and clear `_refresh_park` around the loop.
  - DoD: T5-T8, T15, T16 and T19 pass.
- [ ] 4. (depends on 3) Wire the same helper into `_await_canonical_reapproval` for `after_flip=False` only, through a `refreshable=True` keyword on `_await_reapproval`.
  - Set `ticked = True` after handling a refresh and keep the absolute tick time.
  - DoD: T11 passes. The post-flip park refuses with `not_parked`.
- [ ] 5. (depends on 3) Resolve any pending refresh with `not_applicable/park_ended` on every park exit, and in `run`'s exit path.
  - DoD: T12 passes. No "unfinished update handler" warning appears in any DevLoop test.
- [ ] 6. (depends on 2) Add a `refresh-approval <workflow_id> --by <who> --reason <text> [--id <update id>]` subcommand to `orchestrator/temporal/cli.py`.
  - It uses `get_workflow_handle(...).execute_update(DevLoopWorkflow.refresh_approval, ..., id="refresh-<uuid4>")`, and must never use a start or with-start call.
  - On a client deadline it prints `pending` with the update id and the retry command; it never reports a refusal.
  - DoD: a CLI test asserts that the update is sent to an existing handle with no start call.
- [ ] 7. (depends on 3) Add a replay scenario `parked_refresh` to `tests/replay_scenarios.py` and record `tests/fixtures/histories/dev_loop_refresh.json` with `tools/record_workflow_history.py`.
  - The scenario is a parked loop that gets one `unchanged` refresh, one `superseded` refresh, and then an approval.
  - DoD: the fixture is committed and T10 covers it.
- [ ] 8. (depends on 1-7) Update the module docstring "Grant freshness" paragraph and `docs/` (if a DevLoop operator page exists) with the caller contract from design.md section 5.
  - The contract covers the outcomes, the reasons, the error mapping and the no-start rule.
  - DoD: the contract text matches the code's constants.

## Tests

All tests go in `tests/test_dev_loop_workflow.py` and reuse the #701 `_start(..., digest_state=...)` harness unless noted. Each test names the guard whose removal must turn it red.

Tests that count history events or depend on server behaviour (T1, T9, T14, T18, the client-deadline case) use `WorkflowEnvironment.start_local` pinned to a dev server that bundles Temporal server 1.31.0 (CLI 1.7.0). The time-skipping server writes 3 events per rejected Update and does not implement `ListWorkflowExecutions`.

- [ ] T1. Not parked: an Update sent while the investigator runs and while merge-watching is refused with `not_parked`, and adds no history events (event count before equals event count after, `start_local`). Also refused while `_ensure_fresh_grant` waits on an unreadable digest. Guard: the `_refresh_park` check.
- [ ] T2. A legacy non-canonical loop, and a canonical loop with `grant-freshness` patched off, are refused with `freshness_not_enabled`. Guard: the canonical and freshness check.
- [ ] T3. Already decided: approve with the requested `aar_`, then refresh. The result is `already_decided`, and `delegated` holds exactly one approve. Guard: the `_is_approved()` check.
- [ ] T4. Flooding: a second Update while one is pending gets `in_flight`, and one inside 5 minutes gets `rate_limited`. The 25th accepted Update gets `budget_exhausted`, and the hourly tick still supersedes after that. The same `update_id` repeated returns the identical result. Guard: each bound, one at a time.
- [ ] T5. Unchanged digest: the outcome is `unchanged`, `requests` length is still 1, and no `post_issue_comment` or `notify_devloop_decision` call is made. Guard: the mapping of `fresh`.
- [ ] T6. Changed digest: the outcome is `superseded` with `old_ref` equal to `aar_test` and `new_ref` equal to `aar_test_a1`. Exactly one new request, one comment and one notify are made, within minutes and not after `GRANT_FRESHNESS_INTERVAL`. A late approve on `aar_test` is ignored, and an approve on `aar_test_a1` flips. Guard: the predicate wake term.
- [ ] T7. Unreadable digest: the outcome is `unknown`, the grant is unchanged, nothing is flipped, and the outcome is never `unchanged`. Also a loop with no bound digest gets `no_bound_grant`, not `unchanged`. Guards: the `unreadable` mapping and the bound-digest precheck.
- [ ] T8. Supersede budget: with `_supersede_count` at `MAX_GRANT_SUPERSEDES - REFRESH_SUPERSEDE_RESERVE`, a refresh is refused with `supersede_budget`, the loop stays parked, and the hourly tick still supersedes. A series of refresh-driven supersedes never ends the loop. Guard: the budget check.
- [ ] T8b. No-decision invariant: across T5-T8, assert that no `submit_delegated_approve`, `submit_and_wait` (CWFT) or implementer activity was scheduled, and that the refresh code never sets `_approved` itself (adopting a human decision inside the reused `_request_canonical_approval` is the only allowed path).
- [ ] T9. History budget: measure the events added per accepted `unchanged` refresh and per `superseded` refresh, and assert both stay at or below the ceilings in design.md section 4 (18 and 45; `start_local`).
- [ ] T10. Replay, in `tests/test_workflow_replay.py`: every existing `tests/fixtures/histories/*.json` replays green against the new code, the task 0 fixture included, and the new `dev_loop_refresh.json` replays green. A content assertion checks that the `grant-refresh-on-demand` marker precedes the first refresh-driven `check_grant_freshness`. A negative check shows that forcing the new predicate term true turns the task 0 fixture red (`dev_loop_parked.json` cannot detect it).
- [ ] T11. Re-approval park: after a resume-driven transition (`after_flip=False`), a refresh supersedes there too. An `unchanged` and an `unknown` refresh leave the number of grant requests unchanged. In the post-flip park it is refused with `not_parked`. Guard: `ticked = True`.
- [ ] T12. Park exit with a pending refresh: abandon while the refresh's activity runs, and separately deadline expiry while it runs. (The issue state is read only on a tick, so an issue close cannot end the park during a refresh.) The Update returns `not_applicable/park_ended` or `abandoned`, and the workflow completes without an unfinished-handler warning.
- [ ] T13. Concurrent approve and amendment: approve and refresh in the same task. Approve wins, the pre-flip `_ensure_fresh_grant` still supersedes if the digest changed afterwards, and the refresh outcome is `already_decided`.
- [ ] T14. Unknown id: the CLI and client call against a non-existent workflow id returns not-found, and no workflow is started (list workflows before and after, `start_local`). The closed-run and unknown-id messages are pinned, and a repeated update id on a closed run returns the original result. A client deadline with no worker polling is reported as `pending`, and the retry with the same id returns the result once the worker is back.
- [ ] T15. Cadence: with refreshes accepted more often than the park interval, the hourly supersede check and the issue-state read still happen on schedule, in the main park and the re-approval park (a closed issue still ends the loop). Guard: the absolute `next_tick_at`.
- [ ] T16. Tick/refresh race: a refresh accepted while the hourly check is in flight and that tick supersedes returns `superseded/grant_replaced` with old and new refs, one new request only. The same for a transition, and for the re-approval park where the new grant is requested before the refresh is processed (it resolves at once, not at park exit). A `held` refresh is not processed twice. Guard: the attempt comparison.
- [ ] T17. Env switch under the **sandboxed** runner: unset and `true` accept; `false` and any other value refuse with `disabled`. A history that contains a refresh replays green with `false`. Guard: the module-level read.
- [ ] T18. Bounds: oversized `requested_by`, `reason` and update id are refused with `invalid_request` and add no history events. Guard: each bound.
- [ ] T19. Deadline: in both parks, a loop that receives refreshes (including one close to the deadline) expires at the same time as one that receives none, within the existing 1 s floor.

## Rollback

- **Before any release:** revert the PR. Nothing is deployed, because the mctl-agents release hold stays.
- **After a release:** an older worker cannot replay any open run that accepted a refresh, whatever stage it is in.
  1. Set `DEVLOOP_REFRESH_ENABLED=false` in the `env` block of `platform-gitops/services/admins/mctl-agents-worker/values.yaml` (reviewed gitops PR) and confirm the new pod serves it. The current image stays. New refreshes are refused with no history written; the hourly tick keeps working.
  2. List the blocking runs in namespace `mctl-agents`: open `DevLoopWorkflow` executions whose `TemporalChangeVersion` search attribute contains `grant-refresh-on-demand`. A run that continued-as-new after the Update no longer matches and does not block. A failed or partial listing means unknown, not empty.
  3. For each, wait for it to close or continue-as-new, or send `abandon` and wait until its status is closed. This must finish **before** the image changes. Do not use `terminate` as a shortcut: it skips the merge watch's ownership release.
  4. Re-run the listing until it succeeds and is empty twice (visibility is eventually consistent). Only then roll the image back.
  5. If any blocking run cannot be closed, do not roll back; fix forward.
- The listing query and the marker's presence in the search attribute are verified in a test or recorded in the PR before release.
