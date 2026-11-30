# Design: issue-1154-feat-devloop-signal-to-recheck-a-parked

## Current state

All references are to `orchestrator/temporal/workflows/dev_loop.py` unless noted.

- **Freshness constants.** `GRANT_FRESHNESS_PATCH = "grant-freshness"`, `GRANT_FRESHNESS_INTERVAL = timedelta(hours=1)` and `MAX_GRANT_SUPERSEDES = 8` are defined at lines ~339-347. The comment there budgets about 168 ticks, about 1,700 history events, over one `CANONICAL_APPROVAL_WAIT` (7 days minus 5 minutes).
- **Main approval park** (`_run_loop`, ~4142-4215):
  - `self._grant_freshness = workflow.patched(GRANT_FRESHNESS_PATCH)` is evaluated once when a canonical park begins. `_request_canonical_approval` then creates the `aar_`.
  - Under `approval-watch` the park loops on `workflow.wait_condition(lambda: self._is_approved() or self._abandoned or (self._canonical and self._grant_refresh), timeout=park_interval)`.
  - On each `TimeoutError` it may read the issue state, then calls `_supersede_grant_if_stale(target_repo, self._approval_slug)`, and returns on `"capped"`.
  - When `_grant_refresh` is set it re-runs `_request_canonical_approval`.
  - The deadline `approval_deadline` is fixed at park start.
- **`_supersede_grant_if_stale`** (~2496-2542):
  - It returns `"fresh"` when there is no `_requested_ref`/`_approval_digest`. That would read as "unchanged" if reused naively, which is a trap for this feature.
  - It returns `"unreadable"` when `check_grant_freshness` raises `ActivityError`.
  - On a mismatch it logs `GRANT_SUPERSEDED`, records `_supersede_note`, appends to `_superseded_refs`, clears the approval state, bumps `_approval_attempt` and `_supersede_count`, sets `_grant_refresh`, and returns `"capped"` above `MAX_GRANT_SUPERSEDES`.
- **`_request_canonical_approval`** (~2337-2465):
  - It asks `request_devloop_approval`.
  - If `_supersede_note` is set, it posts the "Approval grant ... was superseded" comment through `post_issue_comment`.
  - Under `DECIDE_NOTIFY_PATCH`, it announces a pending grant once through `_notify_decision` / `notify_devloop_decision`.
  - This is the "existing path" that a changed digest must reuse.
- **Freshness check outside the main park.** `_await_canonical_reapproval` (~2725-2800) ticks freshness only when `tick = self._grant_freshness and self._approval_slug and not after_flip`. `_ensure_fresh_grant` (~2544-2593) is the pre-flip check, and keeps an unreadable digest parked instead of presenting it.
- **`check_grant_freshness`** (`orchestrator/temporal/activities/delegated_approval.py:200`) is read-only. It raises `ApplicationError(type=UNAVAILABLE_TYPE)` on `ProposalListingError`, never returns fresh for an unreadable digest, and calls no model.
- **Existing message handlers.**
  - `approve` and `abandon` are `@workflow.signal`. `abandon`'s docstring notes that adding a handler needs no patch marker because a handler is not a command.
  - `accept_execution_request` (~2907) is already a `@workflow.update` with a `.validator`, sent by the dispatcher with an `update_id`. Updates are therefore already exercised against this namespace and worker.
  - Queries include `abandon_state`, `contract_state` and `work_context`.
- **CLI.** `orchestrator/temporal/cli.py` has `approve` and `abandon` subcommands that call `handle.signal(...)` on an existing handle and never start anything.
- **Tests.**
  - `tests/test_dev_loop_workflow.py` has the #701 freshness suite: `test_t1_t3_...`, `test_t4_a_rewrite_while_parked_supersedes_within_one_tick`, `test_t5_an_unreadable_digest_is_never_a_match` and `test_t6_too_many_supersedes_end_the_loop`, built on a `_start(..., digest_state=...)` harness.
  - `tests/test_workflow_replay.py` replays `tests/fixtures/histories/*.json` (including `dev_loop_parked.json` and `dev_loop_delegated.json`) recorded by `tools/record_workflow_history.py` from `tests/replay_scenarios.py`. Its docstring records that replay detects added, removed or reordered commands but not attribute changes.
- **Pinned SDK.** `pyproject.toml` pins `temporalio==1.34.0`.

Deployed state checked:
- `mctl_get_service_status(team=admins, service=mctl-agents-worker)`: Argo CD `Synced`/`Healthy`, imageTag `1.117.5`.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker/values.yaml`: `replicaCount: 1`, `image.tag: "1.117.5"`, and a two-step prepull/digest deploy procedure. The worker is a single replica, so all loops replay on one build at a time. Sibling services are `mctl-agents-worker-exec` and `mctl-agents-worker-implement`.
- Temporal server version: not found in the gitops paths searched. Could not observe; see Open questions in requirements.md.

## Proposed solution

### 1. Message: Workflow Update `refresh_approval.v1`

The new handler on `DevLoopWorkflow` looks like this:

```python
REFRESH_APPROVAL_UPDATE = "refresh_approval.v1"
GRANT_REFRESH_PATCH = "grant-refresh-on-demand"
REFRESH_MIN_SPACING = timedelta(minutes=5)
REFRESH_MAX_PER_RUN = 24
_MAX_REFRESH_OUTCOMES = 8

@dataclass(frozen=True)
class RefreshRequest:
    requested_by: str = ""   # audit only, never authority
    reason: str = ""

@dataclass(frozen=True)
class RefreshOutcome:
    refresh_id: str          # the Update id
    outcome: str             # unchanged | superseded | unknown | capped | not_applicable
    reason: str = ""         # e.g. park_ended
    old_ref: str = ""
    new_ref: str = ""
    bound_digest: str = ""
    current_digest: str = ""
    checked_at: str = ""

@workflow.update(name=REFRESH_APPROVAL_UPDATE)
async def refresh_approval(self, request: RefreshRequest) -> RefreshOutcome: ...

@refresh_approval.validator
def _validate_refresh(self, request: RefreshRequest) -> None: ...
```

The name is versioned. A future incompatible payload gets `refresh_approval.v2` beside it, never an in-place change.

**Validator.** It is read-only, raises `ApplicationError(type="RefreshNotApplicable", details=[reason])`, and checks in this order:
1. `abandoned` when `_abandoned`.
2. `freshness_not_enabled` when not `_canonical` or not `_grant_freshness`.
3. `not_parked` when `self._refresh_park` is False. This new flag is True only inside the main park loop and inside `_await_canonical_reapproval` when `after_flip=False`.
4. `already_decided` when `_is_approved()`.
5. `no_bound_grant` when `not (_requested_ref and _approval_digest and _approval_slug)`.
6. `in_flight` when `_refresh_pending is not None`.
7. `budget_exhausted` when `_refresh_count >= REFRESH_MAX_PER_RUN`.
8. `rate_limited` when `workflow.now() - _last_refresh_at < REFRESH_MIN_SPACING`. The detail includes the last outcome.

A rejected Update is not persisted, so a flood of refused requests adds no history events.

**Handler.** The handler is accepted and recorded in history.
1. It calls `workflow.patched(GRANT_REFRESH_PATCH)` first. Because the call is lazy, the marker is recorded only by the first accepted refresh of a run, so histories without a refresh never record it.
2. It increments `_refresh_count`, sets `_last_refresh_at = workflow.now()` and sets `_refresh_pending = refresh_id` (from `workflow.current_update_info().id`).
3. It awaits `workflow.wait_condition(lambda: refresh_id in self._refresh_results)` with no timer, and returns that result.

The park always resolves a pending refresh, so the wait is bounded by the park's own exit.

### 2. Park processing

There is one helper, `async def _run_pending_refresh(self, target_repo) -> str | None`. It is called by the main park and by `_await_canonical_reapproval` (`after_flip=False`).

**Main park.** The wake predicate gains `or self._refresh_pending is not None`. After a wake, the park handles events in this order:
1. Existing approved or abandoned exits win. The pending refresh resolves to `not_applicable/already_decided` or `abandoned`.
2. If a refresh is pending:
   - When `not (_requested_ref and _approval_digest)`, it resolves to `not_applicable/no_bound_grant`. The helper never calls `_supersede_grant_if_stale` here, because that function would answer "fresh".
   - Otherwise it calls `_supersede_grant_if_stale(target_repo, self._approval_slug)` and maps the result: `"fresh"` to `unchanged`; `"unreadable"` to `unknown`; `"capped"` to `capped` (the park then returns the existing "approval superseded too many times" result); and `"superseded"` to an outcome held open.
   - For a held-open `superseded`, the park's existing `_grant_refresh` branch runs `_request_canonical_approval` on the same iteration, which posts the comment and the decide notification exactly as the hourly path does. The held-open outcome is then completed with `new_ref = self._requested_ref`. If that request ended the loop (refused or unavailable), it resolves as `superseded` with an empty `new_ref` and the loop's existing end result.
3. `continue`. The next `wait_condition` starts a fresh `park_interval` timer. `approval_deadline` and `last_issue_read` are not touched, so the deadline and the issue-state cadence stay unchanged. Only the phase of the hourly tick shifts.

**Re-approval park.** `_await_canonical_reapproval` gets the same treatment. `_await_reapproval`'s predicate gains `or self._refresh_pending is not None` only when called with the new keyword argument `refreshable=True`.

**Exit paths.** Every park exit runs `_resolve_refresh("not_applicable", "park_ended")` and clears `_refresh_park`: return, break, expiry and abandon. A `finally` in `run` covers any other exit, so no Update handler is left running at completion. The SDK warns on that condition, and the tests assert that the warning is absent.

`_refresh_results` keeps the last `_MAX_REFRESH_OUTCOMES` entries and is exposed through `@workflow.query approval_refresh_state() -> tuple[RefreshOutcome, ...]`.

### 3. Why this is replay-safe

- **Old histories.** An Update can only appear in a history if a worker with the handler accepted it, and old workers reject the unknown name without writing history. The new predicate term `_refresh_pending is not None` is therefore always False when an older history is replayed, so the park issues the same timer, activity and continue sequence as before. The existing fixtures prove this (T10).
- **New histories.** The `grant-refresh-on-demand` marker sits before the first new command (the `CancelTimer` caused by the early wake, then the `check_grant_freshness` activity). That makes the branch identifiable in fixtures and gives a hook for a later `deprecate_patch`. Content-assertion tests check that the marker precedes the first refresh-driven activity, mirroring the `exec-queue` content checks.
- **Loops already parked at deploy.** The handler evaluates the patch lazily and live, at the first accepted refresh, not at park entry. A loop that entered its park on 1.117.5 and recorded `grant-freshness` is refreshable as soon as the new worker serves it. A loop without `grant-freshness` refuses with `freshness_not_enabled`, and so does a legacy non-canonical loop. Loops that never receive a refresh are untouched.

### 4. History budget

These counts are estimates to be pinned by T9.
- **Refused Update:** 0 events.
- **Accepted, `unchanged` or `unknown`:** about 14 events.
  - Update workflow task: 3.
  - `UpdateAccepted`: 1.
  - Marker: 1, first refresh only.
  - `TimerCanceled`: 1.
  - Activity scheduled, started and completed: 3.
  - Workflow task: 3.
  - `UpdateCompleted`: 1.
  - New `TimerStarted`: 1.
- **Accepted, `superseded`:** about 14 events plus the same events the hourly supersede path already writes, about 18.
- **Worst case per run:** 24 times 14, plus 8 times 18, is about 480 events. That is on top of the about 1,700 budgeted for hourly ticks and well under the 10,240-event warning limit.

### 5. Authority and caller contract

- **What the Update can do.** The Update carries no authority and can only cause a re-read and a re-request; it never decides. `requested_by` is logged in `GRANT_REFRESH ...` and stored in the outcome for audit. It is never compared against anything.
- **Who can send it.** Today that is whoever holds Temporal client credentials for the namespace: the mctl-api server and operators. Add `cli.py refresh-approval <workflow_id> --by --reason` using `client.get_workflow_handle(id).execute_update(...)`, which never starts a workflow.
- **mctl-api contract**, for the separate mctl-api issue:
  - `POST /api/v1/agents/dev-loop/{workflow_id}/refresh-approval`, human-admin only, plus later the #437 consumer's service identity.
  - It calls `UpdateWorkflow` with `update_id = "refresh-" + <request uuid>`, `WaitForStage=COMPLETED` and a short client deadline. It maps the outcome as follows:
    - Update result: 200 `{outcome, reason, old_ref, new_ref, ...}`.
    - `RefreshNotApplicable` rejection: 200 `{outcome: "not_applicable", reason}`, or 429 for `rate_limited` and `budget_exhausted`.
    - Unknown update name: `not_applicable/unsupported_worker`.
    - Workflow completed: `not_applicable/terminal`.
    - Not found: 404.
    - Client deadline elapsed after ACCEPTED: 202 `{outcome: "pending", refresh_id}`. The caller then reads `approval_refresh_state` to get the result.
  - mctl-api must never use `UpdateWithStart` or `SignalWithStart` here.

## Alternatives

- **A. Plain signal `refresh_approval_v1` plus the `approval_refresh_state` query.** This is the literal reading of the issue. A signal always writes about 4 history events (signaled plus a workflow task), even when coalesced, so flooding can only be bounded per park, not refused for free. The caller gets no synchronous outcome. A signal can also be recorded by an older worker that ignored it, for example if sent by hand before deploy. Replaying that history with the new predicate would then cancel a timer the old run let fire, which is a `NondeterminismError`. The wake itself would need a guard, and a patch cannot be evaluated inside a wait predicate. This alternative is kept as the fallback if the owner insists on a signal.
- **B. Shorten `GRANT_FRESHNESS_INTERVAL` or add an adaptive cadence.** This is explicitly out of scope, and the history-budget comment at line ~341 rules out a 15-minute cadence (about 7,000 events).
- **C. Run `check_grant_freshness` inside the Update handler itself.** This would race the park, which could be in the middle of `_request_canonical_approval`, and it would duplicate the supersede transition outside the attempt guard. Delegating to the park keeps a single writer of the grant state.

## Platform impact

- **Migrations and backward compatibility.** None for data. The new handler, query and constants are additive. Existing histories replay unchanged (T10). Already-parked `grant-freshness` loops become refreshable on deploy, and others refuse with a typed reason.
- **Rollout.** This proposal changes no release. Shipping is gated by the existing mctl-agents release hold and the two-step prepull/digest procedure in `services/admins/mctl-agents-worker/values.yaml`.
- **Rollback hazard.** Once any run records an accepted `refresh_approval.v1`, an older worker cannot replay that run, because it has no handler. Mitigation: worker env `DEVLOOP_REFRESH_ENABLED` (default `true`). When it is false, the validator refuses with `disabled` and nothing new is accepted. Disable it first and let affected loops pass their park, or abandon them, before any image rollback. Rollback is otherwise forward-fix.
- **Resources.** Each accepted refresh does at most one gitops read, plus the existing re-request on a change. There are no model calls. History growth is bounded as in section 4.
- **Risks.**
  - A caller may treat `unknown` as `unchanged`. Mitigation: the outcomes are separate enum values and the contract documents `unknown` as fail-closed.
  - A refresh could race an approve. Mitigation: the approve exit takes precedence and the pre-flip `_ensure_fresh_grant` is unchanged.
