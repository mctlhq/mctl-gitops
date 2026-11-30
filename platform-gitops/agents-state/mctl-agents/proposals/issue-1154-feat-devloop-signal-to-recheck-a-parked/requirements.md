# On-demand recheck of a parked DevLoop approval grant

## Context

A canonical DevLoop parks at its approval gate with a pending `aar_` grant bound to
the proposal content digest it read when the grant was requested. Under the
`grant-freshness` patch (mctl-agents#701), the park re-reads the digest only every
`GRANT_FRESHNESS_INTERVAL` (1 h), and once more right before `_delegated_approve`.
When a proposal amendment merges, the pending grant stays bound to the old bytes for
up to an hour. No operator action can make the loop recheck sooner without doing
something unacceptable: approving the stale grant, resuming as another actor or
surface, restarting or resetting the loop, or editing `.status.yaml`. This happened
on mctlhq/mctl-academy#653 and again on #656.

This proposal adds one small, interim, operator-triggerable entry point: a versioned,
authenticated message to a single live DevLoop. It makes the approval park run the
**existing** freshness check now and, if the digest changed, the existing supersede
and re-request path. The issue calls it a "signal". This proposal delivers it as a
Temporal **Workflow Update** named `refresh_approval.v1`. An Update gives the caller a
typed outcome. Its validator also lets the loop refuse not-applicable and flood
requests without writing history, which a signal cannot do. The rationale is in
design.md (Alternatives) and the choice is recorded under Open questions. The
mctl-api endpoint `POST /api/v1/agents/dev-loop/{workflow_id}/refresh-approval` and
the MCP tool `mctl_refresh_dev_loop_approval` are only specified here as a caller
contract. The event consumer of mctlhq/.github#437 must later be able to reuse the
same Update unchanged.

## User stories

- AS a platform operator I WANT to tell a parked DevLoop to recheck its pending grant now SO THAT a merged proposal amendment gets a fresh grant in minutes instead of up to an hour, without approving, resuming, restarting or editing gitops.
- AS the mctl-api endpoint author I WANT a fixed contract with typed outcomes (`unchanged`, `superseded`, `unknown`, `not_applicable` with a reason) SO THAT I can surface the result to the caller without guessing.
- AS the future #437 event consumer I WANT the same idempotent, rate-limited entry point SO THAT a burst of GitHub events cannot flood a loop's history.
- AS an approver I WANT an on-demand recheck never to approve, reject or spend a grant SO THAT the decide page stays the only place a decision is made.

## Acceptance criteria (EARS)

Authority and cost
- WHEN `refresh_approval.v1` is handled THE SYSTEM SHALL NOT set `_approved`, `_approval_ref` or `_approver`, SHALL NOT signal or submit `submit_delegated_approve`, `mctl-agents-approve` or any CWFT, SHALL NOT write `.status.yaml`, and SHALL NOT start the implementer, the investigator or any model-backed activity.
- WHEN a refresh runs THE SYSTEM SHALL schedule `check_grant_freshness` once. On a changed digest it SHALL also schedule only the activities the hourly supersede path already schedules: `request_devloop_approval`, `post_issue_comment` and `notify_devloop_decision`. None of these calls a model.

Outcomes
- WHEN the digest read matches the bound digest THE SYSTEM SHALL return outcome `unchanged`, request no new grant, post no comment and send no notification.
- WHEN the digest read differs THE SYSTEM SHALL run the existing `_supersede_grant_if_stale` transition and the existing `_request_canonical_approval` re-request, which yields exactly one fresh grant, one `GRANT_SUPERSEDED` issue comment and at most one decide notification. It SHALL return outcome `superseded` with the old and the new `aar_`.
- IF the digest read raises (unreadable, partial, transport error after retries) THEN THE SYSTEM SHALL return outcome `unknown`, keep the current grant unchanged and never report `unchanged`.
- IF the supersede would exceed `MAX_GRANT_SUPERSEDES` THEN THE SYSTEM SHALL return outcome `capped`, and the loop SHALL end with the existing `approval superseded too many times` result.
- IF the loop is not inside an eligible approval park THEN THE SYSTEM SHALL refuse the Update in its validator with typed reason `not_parked`. The loop is not parked if it is investigating, awaiting clarification, flipping, implementing, merge-watching, or in the post-flip re-approval park.
- IF the loop is not canonical, or its park did not record `grant-freshness` THEN THE SYSTEM SHALL refuse with reason `freshness_not_enabled`.
- IF the loop holds no requested grant with a bound digest THEN THE SYSTEM SHALL refuse with reason `no_bound_grant`, and SHALL NOT report the `fresh` that `_supersede_grant_if_stale` returns in that case.
- IF the pending grant was already decided (`_is_approved()`), or the loop is abandoned THEN THE SYSTEM SHALL refuse with reason `already_decided` or `abandoned` respectively.
- IF the workflow execution is closed THEN Temporal SHALL answer with its own "workflow execution already completed" error, and the caller SHALL map it to `not_applicable/terminal`.
- IF the workflow id does not exist THEN THE SYSTEM SHALL return Temporal's not-found error and start nothing. Neither `SignalWithStart` nor `UpdateWithStart` is used for this message.
- IF the worker that serves the loop predates this change THEN Temporal SHALL reject the unknown Update name, nothing SHALL be written to history, and the caller SHALL map the rejection to `not_applicable/unsupported_worker`.

Bounding
- WHILE one refresh is pending or in progress THE SYSTEM SHALL refuse a further one with reason `in_flight`. An Update repeated with the same `update_id` SHALL be answered by Temporal from the original result.
- IF the last accepted refresh in this run is younger than `REFRESH_MIN_SPACING` (5 min) THEN THE SYSTEM SHALL refuse with reason `rate_limited`, carrying the previous outcome.
- IF this run has already accepted `REFRESH_MAX_PER_RUN` (24) refreshes THEN THE SYSTEM SHALL refuse with reason `budget_exhausted`, and the hourly fallback SHALL continue unchanged.
- WHEN the validator refuses THE SYSTEM SHALL write no history event, because a rejected Update's speculative workflow task is not persisted.

Interaction
- WHILE parked THE SYSTEM SHALL keep the hourly freshness tick, the `APPROVAL_POLL_INTERVAL` issue-state read, the park deadline (`CANONICAL_APPROVAL_WAIT` from park start) and the pre-flip check in `_ensure_fresh_grant` unchanged. A refresh SHALL NOT extend any deadline.
- WHEN an approve and a refresh land in the same workflow task THE SYSTEM SHALL let the approval take the existing exit. The refresh SHALL resolve to `not_applicable/already_decided`, and the pre-flip `_ensure_fresh_grant` still proves the digest before the grant is spent.
- WHEN an amendment merges after a refresh read the digest THE SYSTEM SHALL catch it at the next refresh, the next hourly tick or the pre-flip check, exactly as today.
- WHEN the park exits for any reason while a refresh is accepted but unresolved THE SYSTEM SHALL resolve it with `not_applicable/park_ended` before the run returns. No Update handler may be left unfinished.

Replay and rollout
- WHEN a refresh is first accepted in a run THE SYSTEM SHALL record the patch marker `grant-refresh-on-demand` before scheduling any new command.
- WHEN any existing recorded history fixture (`tests/fixtures/histories/*.json`) is replayed against the new code THE SYSTEM SHALL replay without `NondeterminismError`.
- WHILE a loop is already parked when the new worker deploys THE SYSTEM SHALL be refreshable, provided that loop's history recorded `grant-freshness`. A canonical park without that marker SHALL refuse with `freshness_not_enabled`, and a legacy loop SHALL refuse the same way.

Observability
- THE SYSTEM SHALL return the outcome as the Update result: `RefreshOutcome{outcome, reason, old_ref, new_ref, bound_digest, current_digest, checked_at, refresh_id}`.
- THE SYSTEM SHALL expose the last 8 outcomes through a new query `approval_refresh_state` for callers that only waited for the ACCEPTED stage.
- THE SYSTEM SHALL log `GRANT_REFRESH requested_by=... refresh_id=... outcome=...` for every resolved refresh.

## Out of scope

- The GitHub event routing of mctlhq/.github#437.
- The mctl-api endpoint and MCP tool themselves, which get a separate mctl-api issue after this contract is fixed.
- The decide-page 409 of mctlhq/mctl-api#776.
- Changing `GRANT_FRESHNESS_INTERVAL` or any other existing interval or cap.
- Any release, image bump or rollout. The current release hold on mctl-agents stays.
- Refreshing the post-flip re-approval park (`after_flip=True`), whose grant sits on a resume's execution.

## Open questions

- Delivery primitive: the issue says "signal". This proposal uses a Temporal Update for the typed result, the zero-history validator refusal and old-history replay safety; see design.md Alternatives. If the owner requires a literal signal, Alternative A in design.md (a signal plus the `approval_refresh_state` query) keeps the same outcome vocabulary. It loses the zero-history flood refusal, and it needs the park wake guarded so that a signal recorded by an older worker cannot replay into new commands.
- The Temporal server version serving the `admins` namespace was not found in the gitops checkout. A zero-history validator refusal assumes speculative workflow tasks (server 1.21 or later). The existing `accept_execution_request` Update-with-Start already requires Update support, so Updates work, but the speculative-task behaviour should be confirmed.
- Who may call: the proposed contract is a human platform admin, plus later the #437 consumer's service identity, both enforced in mctl-api. Whether a tenant owner of the target repo may also call it is left to the mctl-api issue.
- The `REFRESH_MIN_SPACING` value (5 min) and the `REFRESH_MAX_PER_RUN` value (24) are proposals; the owner may tune them.
