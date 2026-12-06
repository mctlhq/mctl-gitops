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
- Temporal server: 1.31.0 on all components, namespace `mctl-agents`, empty dynamic config (read-only cluster check, 2026-11-30).
- Only the `control` role registers workflows (`orchestrator/temporal/worker.py`), so `DevLoopWorkflow` is served by `mctl-agents-worker` alone; the `-exec` and `-implement` deployments run activities.

## Proposed solution

### 1. Message: Workflow Update `refresh_approval.v1`

The new handler on `DevLoopWorkflow` looks like this:

```python
REFRESH_APPROVAL_UPDATE = "refresh_approval.v1"
GRANT_REFRESH_PATCH = "grant-refresh-on-demand"
REFRESH_MIN_SPACING = timedelta(minutes=5)
REFRESH_MAX_PER_RUN = 24
REFRESH_SUPERSEDE_RESERVE = 2
_MAX_REQUESTED_BY = 128
_MAX_REASON = 512
_MAX_UPDATE_ID = 128
_MAX_REFRESH_OUTCOMES = 8
# Read once at import. Under the sandboxed runner an os.environ read inside
# the validator raises RestrictedWorkflowAccessError and rejects everything.
_REFRESH_ENABLED = os.environ.get("DEVLOOP_REFRESH_ENABLED", "true") == "true"

@dataclass(frozen=True)
class RefreshRequest:
    requested_by: str = ""   # audit only, never authority
    reason: str = ""

@dataclass(frozen=True)
class RefreshOutcome:
    refresh_id: str          # the Update id
    outcome: str             # unchanged | superseded | unknown | not_applicable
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
1. `disabled` when not `_REFRESH_ENABLED`.
2. `invalid_request` when `requested_by`, `reason` or the update id exceeds its bound. The implementer confirms that `workflow.current_update_info()` is available in the validator; T18 covers it.
3. `abandoned` when `_abandoned`.
4. `freshness_not_enabled` when not `_canonical` or not `_grant_freshness`.
5. `not_parked` when `self._refresh_park` is False. This new flag is True only inside the main park loop and inside `_await_canonical_reapproval` when `after_flip=False`. It is False while `_ensure_fresh_grant` waits on an unreadable digest.
6. `in_flight` when `_refresh_pending is not None` (checked before the grant state, so a request that arrives while a `held` refresh has cleared the grant is answered `in_flight`).
7. `already_decided` when `_is_approved()`.
8. `no_bound_grant` when not `(_requested_ref and _approval_digest and _approval_slug)`.
9. `budget_exhausted` when `_refresh_count >= REFRESH_MAX_PER_RUN`.
10. `supersede_budget` when `_supersede_count >= MAX_GRANT_SUPERSEDES - REFRESH_SUPERSEDE_RESERVE`.
11. `rate_limited` when `workflow.now() - _last_refresh_at < REFRESH_MIN_SPACING`. The detail includes the last outcome.

`_REFRESH_ENABLED` is used only here. The validator does not run on replay, so the switch can differ between the process that recorded a history and the one that replays it. The handler and the park never read it. Any value other than unset or `true` disables the feature.

A rejected Update is not persisted, so a flood of refused requests adds no history events.

**Handler.** The handler is accepted and recorded in history.
1. It calls `workflow.patched(GRANT_REFRESH_PATCH)` first. Because the call is lazy, the marker is recorded only by the first accepted refresh of a run, so histories without a refresh never record it.
2. It increments `_refresh_count`, sets `_last_refresh_at = workflow.now()` and sets `_refresh_pending` to a record of `refresh_id` (from `workflow.current_update_info().id`), the bound `old_ref = _requested_ref`, `attempt = _approval_attempt` and state `accepted`.
3. It awaits `workflow.wait_condition(lambda: refresh_id in self._refresh_results)` with no timer, and returns that result. Resolving a refresh clears `_refresh_pending`.

The park always resolves a pending refresh, so the wait is bounded by the park's own exit.

### 2. Park processing

There is one helper, `async def _run_pending_refresh(self, target_repo) -> None`. It is called by the main park and by `_await_canonical_reapproval` (`after_flip=False`).

**State of a pending refresh.** `accepted` -> (`held`) -> resolved.
- The wake predicate term is true only for state `accepted`.
- The helper acts only on state `accepted`. If `_approval_attempt` differs from the recorded attempt (the hourly tick or a transition replaced the grant meanwhile), it reads no digest and answers `superseded` with reason `grant_replaced`. If the replacement has already been requested (`_grant_refresh` is False and `_requested_ref` is set), it resolves immediately with `new_ref = self._requested_ref`; otherwise it moves the refresh to `held`. The first case is real in the re-approval park, whose loop top requests the new grant before the next wait, so no later request would come to resolve a `held` refresh.
- Otherwise it calls `_supersede_grant_if_stale(target_repo, self._approval_slug)`: `"fresh"` resolves `unchanged`; `"unreadable"` resolves `unknown`; `"superseded"` moves to `held`. `"capped"` cannot occur because of the `supersede_budget` check; if it ever does, the loop ends with its existing result and the refresh resolves `not_applicable/park_ended`.
- A `held` refresh is never processed again by the helper. It is resolved only after the next `_request_canonical_approval`: `superseded` with `new_ref = self._requested_ref`. If that request ended the loop (refused or unavailable), it resolves `superseded` with an empty `new_ref`, and the loop keeps its existing end result.
- The helper never answers `no_bound_grant` for an accepted refresh.

**Tick cadence.** The park keeps an absolute `next_tick_at`.
- Whenever today's code would start a new `park_interval` timer (park start, after a timeout tick, after a transition wake), it sets `next_tick_at = workflow.now() + park_interval`. So a history without a refresh issues the same commands with the same durations.
- After a wake caused only by a refresh, `next_tick_at` is not moved, and the next `wait_condition` uses `timeout = max(next_tick_at - workflow.now(), 1 s)`. A tick that became due while the refresh's activities ran fires on that 1 s timer.
- `approval_deadline` and `last_issue_read` are not touched by a refresh. In the main park today's timer is a full `park_interval` and may end after `approval_deadline`; `next_tick_at` is that same instant, so a refresh does not move the park's end. This proposal does not change that behaviour.

**Main park, order of handling.** The wake predicate gains `or <a refresh in state accepted>`.
1. On `TimeoutError`, the existing issue-state read and hourly supersede run unchanged. A refresh accepted during those activities is handled on the immediately following wake.
2. On a wake, the approved or abandoned exits win. A pending refresh resolves `not_applicable/already_decided` or `abandoned`.
3. Otherwise the helper runs.
4. Then the existing `_grant_refresh` branch runs `_request_canonical_approval`, which posts the comment and the decide notification exactly as the hourly path does, and resolves a `held` refresh.
5. A wake that was caused only by a refresh `continue`s the loop; it must not fall through to the existing `break`.

**Re-approval park.** `_await_reapproval` gets a keyword argument `refreshable=True` that adds the same predicate term, and `_await_canonical_reapproval` runs the same helper and state machine. After handling a refresh it sets `ticked = True`, so the loop top requests a new grant only when `_grant_refresh` is set. Without this, an `unchanged` or `unknown` refresh would fall into `not (ticked and not self._grant_refresh)` and request a grant. Its tick keeps an absolute `next_tick_at` by the same rule, set to `workflow.now() + wait`, where `wait` is today's value already limited by the remaining deadline and by `GRANT_FRESHNESS_INTERVAL`. After a refresh the timeout is also limited by the remaining deadline: `max(min(next_tick_at, deadline) - workflow.now(), 1 s)`, so a refresh never lets the park sleep past its deadline by more than the 1 s floor that today's code already applies (`wait = max(deadline - workflow.now(), timedelta(seconds=1))`). The floor is deliberate: a zero timeout would change which commands the wait issues.

**Exit paths.** Every park exit resolves any pending refresh as `not_applicable/park_ended` (or the more specific reason above) and clears `_refresh_park`: return, break, expiry and abandon. A `finally` in `run` covers any other exit, so no Update handler is left running at completion. The SDK warns on that condition, and the tests assert that the warning is absent.

`_refresh_results` keeps the last `_MAX_REFRESH_OUTCOMES` entries and is exposed through `@workflow.query approval_refresh_state() -> tuple[RefreshOutcome, ...]`.

### 3. Why this is replay-safe

- **Old histories.** An Update can only appear in a history if a worker with the handler accepted it, and old workers reject the unknown name without writing history. The new predicate term (a refresh in state `accepted`) is therefore always False when an older history is replayed, so the park issues the same timer, activity and continue sequence as before. The existing fixtures do **not** prove this for the park: none is a canonical `grant-freshness` park with fired timers, and mutating the wake predicate leaves all of them green. A new fixture recorded on the unchanged code is therefore a precondition (task 0, T10).
- **New histories.** The `grant-refresh-on-demand` marker sits before the first new command (the `CancelTimer` caused by the early wake, then the `check_grant_freshness` activity). That makes the branch identifiable in fixtures and gives a hook for a later `deprecate_patch`. Content-assertion tests check that the marker precedes the first refresh-driven activity, mirroring the `exec-queue` content checks.
- **Loops already parked at deploy.** The handler evaluates the patch lazily and live, at the first accepted refresh, not at park entry. A loop that entered its park on 1.117.5 and recorded `grant-freshness` is refreshable as soon as the new worker serves it. A loop without `grant-freshness` refuses with `freshness_not_enabled`, and so does a legacy non-canonical loop. Loops that never receive a refresh are untouched.

### 4. History budget

Measured with a prototype on a 1.31.0 server; T9 asserts the ceilings.
- **Refused Update:** 0 events. (An Update sent while no worker polls writes `WorkflowTaskScheduled` before it can be validated.)
- **Accepted, `unchanged`:** 15 events measured for the first one. Ceiling 18.
- **Accepted, `superseded`:** 39 events measured, including the re-request, comment and notification. Ceiling 45.
- **Worst case per run:** about 550 events on top of the about 1,700 budgeted for hourly ticks, well under the 10,240-event warning limit.
- **Payload size** is bounded by the validator. Without bounds, one 1.5 MB Update grew a history from 11 KB to 1.51 MB, and 24 of about 2 MB would approach the 50 MB default history size limit.

### 5. Authority and caller contract

- **What the Update can do.** The Update carries no authority and can only cause a re-read and a re-request; it never decides. `requested_by` is logged in `GRANT_REFRESH ...`; it, `reason` and the update id have control characters removed before any log line. It is never compared against anything and is not stored in the outcome.
- **Who can send it.** This Temporal deployment has no client authentication or authorizer (mctl-gitops `docs/runbooks/temporal-client-auth.md`). Anything the NetworkPolicy `platform-gitops/infra-components/data/temporal/networkpolicy.yaml` admits can send it: pods in the `temporal` namespace (including the web UI), pods in the `mctl-api` namespace, the three mctl-agents workers, and one tenant pod allowed there. These callers can already signal `approve` or terminate workflows, so the Update grants no new power; it cannot approve and cannot start a workflow. Restricting who may call is enforced for the HTTP path in mctl-api only.
- Add `cli.py refresh-approval <workflow_id> --by --reason [--id]` using `client.get_workflow_handle(id).execute_update(...)`, which never starts a workflow.
- **mctl-api contract**, for the separate mctl-api issue:
  - `POST /api/v1/agents/dev-loop/{workflow_id}/refresh-approval`, human-admin only, plus later the #437 consumer's service identity.
  - It calls `UpdateWorkflow` with `update_id = "refresh-" + <request uuid>`, `WaitForStage=COMPLETED` and a short client deadline. It maps the outcome as follows:
    - Update result: 200 `{outcome, reason, old_ref, new_ref, ...}`.
    - `RefreshNotApplicable` rejection: 200 `{outcome: "not_applicable", reason}`, or 429 for `rate_limited` and `budget_exhausted`.
    - Unknown update name (`unsupported_worker`): the failure is a generic `ApplicationError` of type `RuntimeError`; it is recognisable only by the message "Update handler for 'refresh_approval.v1' expected but not found".
    - Closed workflow (`terminal`) and unknown id (404): both are NOT_FOUND and differ only by message ("workflow execution already completed" / "workflow not found for ID"). An unrecognised NOT_FOUND message is reported as 404 with the raw reason, never as success.
    - Client deadline elapsed, before or after ACCEPTED (`WorkflowUpdateRPCTimeoutOrCancelledError` in the Python SDK): 202 `{outcome: "pending", refresh_id}`. Nothing is known: the Update may still run when a worker returns. The caller retries with the same `update_id` (answered from the original result once accepted), or reads `approval_refresh_state`.
  - A `refresh_id` accepted earlier returns its original result even after the run closed.
  - Message matching is pinned by tests against the SDK and server versions in use.
  - mctl-api must never use `UpdateWithStart` or `SignalWithStart` here.

## Alternatives

- **A. Plain signal `refresh_approval_v1` plus the `approval_refresh_state` query.** This is the literal reading of the issue. A signal always writes about 4 history events (signaled plus a workflow task), even when coalesced, so flooding can only be bounded per park, not refused for free. The caller gets no synchronous outcome. A signal can also be recorded by an older worker that ignored it, for example if sent by hand before deploy. Replaying that history with the new predicate would then cancel a timer the old run let fire, which is a `NondeterminismError`. The wake itself would need a guard, and a patch cannot be evaluated inside a wait predicate. This alternative is kept as the fallback if the owner insists on a signal.
- **B. Shorten `GRANT_FRESHNESS_INTERVAL` or add an adaptive cadence.** This is explicitly out of scope, and the history-budget comment at line ~341 rules out a 15-minute cadence (about 7,000 events).
- **C. Run `check_grant_freshness` inside the Update handler itself.** This would race the park, which could be in the middle of `_request_canonical_approval`, and it would duplicate the supersede transition outside the attempt guard. Delegating to the park keeps a single writer of the grant state.

## Platform impact

- **Migrations and backward compatibility.** None for data. The new handler, query and constants are additive. Existing histories replay unchanged (T10). Already-parked `grant-freshness` loops become refreshable on deploy, and others refuse with a typed reason.
- **Rollout.** This proposal changes no release. Shipping is gated by the existing mctl-agents release hold and the two-step prepull/digest procedure in `services/admins/mctl-agents-worker/values.yaml`.
- **Rollback hazard.** An accepted `refresh_approval.v1` stays in the history until the run closes. Leaving the park is not enough: replaying such a history on an older worker fails with `TMPRL1100` (`No command scheduled for event ... WorkflowExecutionUpdateAccepted`) at any later stage, including the merge watch that can last 14 days. The affected loop stays `Running`, fails every workflow task, cannot be queried and ignores `abandon` until the new code is back. An older image may therefore be deployed only when every run that accepted a refresh is closed, or has continued-as-new after the Update (the new run's history does not contain it). Switch: `DEVLOOP_REFRESH_ENABLED=false` on `mctl-agents-worker` stops new acceptances. The procedure is in tasks.md, Rollback. Otherwise fix forward.
- **Resources.** Each accepted refresh does at most one gitops read, plus the existing re-request on a change. There are no model calls. History growth is bounded as in section 4.
- **Risks.**
  - A caller may treat `unknown` as `unchanged`. Mitigation: the outcomes are separate enum values and the contract documents `unknown` as fail-closed.
  - A refresh could race an approve. Mitigation: the approve exit takes precedence and the pre-flip `_ensure_fresh_grant` is unchanged.
