# Shepherd: stop waiting forever on merge_state UNKNOWN/DIRTY once reviews are green

## Context

Some implementer PRs are review-ready: CI green, reviewer APPROVED with no
P1/P2 findings, Agy PASS. The in-loop shepherd (DevLoopWorkflow `_watch_pr` ->
`_shepherd_tick` -> `orchestrator/run_shepherd.py::process_one`) can still
decide `wait` on them on every 15-minute tick for as long as the watch lasts.
Three live shapes on 2026-10-31 showed this:

- mctlhq/mctl-gitops#2308: GraphQL `mergeStateStatus=UNKNOWN`. The separate
  branch-protection probe also failed (`Resource not accessible by
  integration`), while REST reported `mergeable=true`. A human merged the
  reviewed head immediately.
- mctlhq/mctl-gitops#2312 and #2306: `mergeStateStatus=DIRTY` after `main`
  advanced. The tick logs `merge_state=DIRTY -> wait` and never remediates or
  hands off.

The direct cause is in `decide()`. Every state outside `MERGEABLE_STATES`
falls through to `("wait", None)`. The existing UNKNOWN bound
(`merge-state-unknown`, mctl-agents#633) is explicitly disabled for fix-only
services, and mctl-gitops is always fix-only (`NEVER_MERGE_SERVICES`). DIRTY has
no arm of its own in `process_one`. It only becomes `needs-triage` through the
separate cron `reconcile_one` pass. The DevLoop also records lifecycle progress
only when the head SHA moves (`_track_ownership`). As a result, a PR that is
stuck on a merge-state change cannot be told apart from a healthy wait. This
proposal makes both states reach a deterministic, explained outcome. It does not
weaken any merge gate: mctl-gitops merges stay with a human CODEOWNER.

## User stories

- AS a platform operator I WANT a review-ready PR whose mergeability is
  confirmed through any reliable GitHub source to reach its merge or
  merge-handoff decision SO THAT an unrelated branch-protection permission gap
  does not wedge the loop.
- AS a platform operator I WANT a conflicted PR to land in an explicit
  human-required state that names the conflict and the head SHA SO THAT I know
  what action is needed and nothing silently picks a side of the conflict.
- AS the lifecycle-ownership store (ADR-010) I WANT merge-state transitions
  recorded as progress evidence SO THAT "stuck" means truly stuck rather than
  "waiting identically every tick".
- AS a reviewer I WANT the DevLoop to stay the single owner of the PR SO THAT no
  second shepherd acts on an entity a live owner holds.

## Acceptance criteria (EARS)

- WHEN `_fetch_pr_snapshot` reads GraphQL `mergeStateStatus` as `UNKNOWN` or
  absent THE SYSTEM SHALL read the REST pull request's `mergeable` and
  `mergeable_state` for the same PR and record both on the `PRSnapshot`.
- WHEN GraphQL reports a known `mergeStateStatus` THE SYSTEM SHALL use it as
  the effective merge state and SHALL NOT override it from REST.
- WHEN GraphQL is UNKNOWN/absent AND REST reports `mergeable=true` with
  `mergeable_state` in {clean, has_hooks, unstable} AND the REST `head.sha`
  equals the snapshot `head_sha` THE SYSTEM SHALL use the upper-cased REST
  `mergeable_state` as the effective merge state.
- WHEN GraphQL is UNKNOWN/absent AND REST reports `mergeable=false` with
  `mergeable_state=dirty` on the same head THE SYSTEM SHALL use `DIRTY` as the
  effective merge state.
- IF neither source yields a known state for the snapshot head THEN THE SYSTEM
  SHALL keep the effective merge state `UNKNOWN`, and SHALL never treat it as
  mergeable.
- IF the branch-protection probe (`_fetch_required_status_check_contexts`)
  fails THEN THE SYSTEM SHALL record `required_contexts_known=False` on the
  snapshot and SHALL NOT change the merge state, `checks_green`, or any other
  snapshot field because of that failure.
- WHILE `required_contexts_known` is False THE SYSTEM SHALL treat the required
  check probe as unknown (`CIStatus(known=False)` -> `ci-unknown`) only when a
  head-pinned check context has no per-context `isRequired` signal and no
  `SHEPHERD_CI_REQUIRED_OVERRIDE` entry. Otherwise the per-context signal
  stays authoritative.
- WHEN a PR is approved on its head, required checks are known green, the
  settle window has passed, and the effective merge state is mergeable THE
  SYSTEM SHALL return `merge` (full mode) or `defer-merge` (fix-only),
  whether or not the branch-protection probe succeeded.
- WHEN the effective merge state is `DIRTY` on an open, non-draft PR whose
  review state is known and that has no fresh P1/P2 finding or actionable
  required-check failure THE SYSTEM SHALL return a `merge-conflict` decision
  rather than `wait`.
- WHEN `process_one` handles `merge-conflict` THE SYSTEM SHALL write
  `.status.yaml` `status: needs-triage` with `failure.code: merge-conflict`,
  `failure.stage: shepherd`, `github.blocking_reason: conflict` and
  `github.head_sha` set to the conflicted head. It SHALL charge no
  `review_attempts`, and the write SHALL be change-only, so a repeated tick on
  the same head writes nothing.
- WHEN `process_one` first handles `merge-conflict` for a given head THE SYSTEM
  SHALL post at most one PR comment, keyed by a head-SHA marker. The comment
  names the conflict, the head SHA, and the base branch, and asks a human to
  resolve it while keeping the changes already on the base.
- THE SYSTEM SHALL NOT itself resolve a merge conflict, rebase, force-push, or
  pick either side of a conflicted hunk.
- WHEN an otherwise-ready PR has effective merge state `UNKNOWN` on a service
  whose merge owner is `human-codeowner` THE SYSTEM SHALL apply the existing
  `SHEPHERD_MERGE_UNKNOWN_MAX` bound (`merge-state-unknown` -> `review-stuck`).
  Fix-only services owned by `pr-steward` keep today's plain `wait`.
- WHEN a DevLoop merge-watch poll observes a REST `mergeable_state` different
  from the one last recorded for the same head THE SYSTEM SHALL write one
  lifecycle `progress` event whose evidence names the transition (for example
  `merge_state clean->dirty on 5c455016`).
- WHEN a poll observes the same head and the same `mergeable_state` as last
  recorded THE SYSTEM SHALL NOT write progress.
- WHILE a DevLoopWorkflow holds the PR's lifecycle ownership THE SYSTEM SHALL
  keep that ownership authoritative: the cron shepherd's DevLoop-ownership
  filter is unchanged, and no new path acquires, fences or hands off the row.
- WHEN a conflicted proposal's PR gets a new head that is explicitly mergeable
  THE SYSTEM SHALL leave the existing `reconcile_one` repair
  (needs-triage/merge-conflict -> implemented) as the only re-entry path.

## Out of scope

- An automated implementer conflict-remediation pass (a new `run_implementer`
  mode with pinned base/head). This is recorded as a follow-up, because it needs
  its own safety design for "preserve what landed on main".
- `PUT /pulls/{n}/update-branch` for `BEHIND`. GitHub refuses update-branch on a
  conflicted PR, so it does not help the DIRTY case this issue reports.
- Any change to `NEVER_MERGE_SERVICES`, the merge-approval gate
  (`orchestrator/temporal/activities/pr_merge.py`), or who may merge
  mctl-gitops.
- Changing the GitHub App's permissions so the branch-protection probe
  succeeds.
- Ending the DevLoop merge watch, or releasing or handing off ownership, on a
  shepherd-written needs-triage while the PR is open. The existing
  `LOOP_TERMINAL_PROPOSAL_STATUSES` semantics are kept.

## Open questions

- Should the human-required conflict outcome also release DevLoop ownership
  (ADR-010 `release`) so the cron sweeper takes over? This proposal keeps the
  DevLoop as owner: ADR-010 section 4 says a `stuck` owner is escalated to a
  human, not replaced. Releasing would also skip stage 6.2 deploy observation
  after the eventual merge. The owner may prefer release.
- Should the conflict PR comment be posted on mctl-gitops PRs, or should
  `.status.yaml` plus the log line be the only signal there? The proposal posts
  it, deduplicated per head.
- I could not check the live DevLoop state for mctl-gitops#2292/#2289
  (`mctl_get_dev_loop` was out of scope for this run). Gitops shows that the
  cron reconcile has already moved both proposals to
  `needs-triage`/`merge-conflict`. Whether their DevLoops are still running,
  and still ticking, was not observed.
- Is REST `mergeable_state` trustworthy enough to unlock `merge` for FULL-mode
  services when GraphQL says UNKNOWN? For mctl-gitops it only unlocks
  `defer-merge` to a human, so the risk is confined to FULL-mode repos. The
  merge itself still passes `--match-head-commit`, and GitHub rejects an
  unmergeable merge server-side.
