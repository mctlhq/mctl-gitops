# Design: issue-957-fix-shepherd-do-not-wait-forever-on-merg

## Current state

**Snapshot.** `orchestrator/run_shepherd.py::_fetch_pr_snapshot` makes one
GraphQL call. It sets `merge_state_status` from `mergeStateStatus` (upper-cased;
an absent value becomes `""`) and derives `checks_green` from
`statusCheckRollup.state` plus `merge_state_status`. In a separate call it then
reads the base branch's `requiredStatusCheckContexts` through
`_fetch_required_status_check_contexts`. That probe catches
`CalledProcessError`, prints `warn: gh graphql branch-protection probe
failed ...` and returns `()`, so its failure already does not touch
`merge_state_status`. However, "probe failed" and "no required contexts
configured" look the same downstream: `PRSnapshot.required_contexts == ()` in
both cases. `orchestrator/ci_checks.py::_read_required_checks` uses
`required_contexts` only as the second-choice requiredness signal when a context
has no per-context `isRequired`, and treats such a check as advisory when both
signals are missing.

**Decision.** `decide()` (run_shepherd.py, roughly lines 2798-2936) goes
through merged/closed/draft -> `review-unknown` -> `has_responded` -> fresh
P1/P2 and actionable CI (`address-review`) -> `ci-infra` / `ci-unknown` ->
`head_verdict` gates -> CI pending -> merge state. The merge-state arm is:

```python
if pr.merge_state_status not in MERGEABLE_STATES:   # {"CLEAN","HAS_HOOKS","UNSTABLE"}
    if (pr.merge_state_status in UNKNOWN_MERGE_STATES and not fix_only
            and pr.checks_green and not _within_settle_window(...)):
        return ("merge-state-unknown", None)
    return ("wait", None)
```

`DIRTY`, `BLOCKED` and `BEHIND` all fall through to `wait`. `merge-state-unknown`
is bounded in `process_one` by `SHEPHERD_MERGE_UNKNOWN_MAX` (default 4) per
head and then flips the proposal to `review-stuck`. It is never reached for
fix-only, and the test
`tests/test_run_shepherd.py::test_decide_merge_state_unknown_fix_only_stays_wait`
pins that behaviour.

**Why mctl-gitops wedges.** `NEVER_MERGE_SERVICES = {"mctl-academy",
"mctl-gitops", ".github"}` caps those services at fix-only, and
`_merge_owner_for` returns `human-codeowner` for them. The deployed
`cwft-mctl-agents-shepherd.yaml` also sets `SHEPHERD_FIX_ONLY_SERVICES=mctl-gitops`.
For #2308, `decide()` therefore returned `wait` on UNKNOWN, as the issue's log
line shows (`-> wait`, not `merge-state-unknown`), and the #633 bound never
applied. For #2312 and #2306, DIRTY returned `wait` every tick.

**Conflict handling exists only in the cron reconcile.** `reconcile_one`
(around line 5070) writes `needs-triage` with `failure.code: merge-conflict`,
`stage: reconcile` and `github.blocking_reason: conflict` when
`pr.merge_state_status == "DIRTY"`. It also preserves a confirmed conflict
until a changed head is explicitly mergeable (around lines 5043-5068; test
`test_reconcile_preserves_confirmed_conflict_when_github_is_unknown`).
`process_one` has no DIRTY handling.

**DevLoop.** `orchestrator/temporal/workflows/dev_loop.py::_watch_pr` polls
`orchestrator/temporal/activities/pr_state.py` every `MERGE_POLL_INTERVAL`
(about 15 min). That activity already GETs the REST pull request
(`pr_response.json()`) but copies only state, merge fields and `head.sha` into
`PRState`. It runs a shepherd tick per poll (`SHEPHERD_TICK_EVERY_POLLS = 1`,
capped at `SHEPHERD_TICKS_MAX = 96`). `_track_ownership` writes lifecycle
`progress` only when `head != self._owned_head_sha`, and otherwise writes a
heartbeat every `LIFECYCLE_HEARTBEAT_EVERY_POLLS`. Per
`LOOP_TERMINAL_PROPOSAL_STATUSES` and the guard in the not-found branch, a
`needs-triage` / `review-stuck` status while the PR is OPEN is a human-wait
state: the watch continues and ownership stays put. ADR-010
(`docs/adr/010-lifecycle-ownership-contract.md` sections 4-5) says `stuck` (no
progress within the bound) licenses escalation to a human, never a takeover.
Only `dead` licenses a takeover.

**Merge gate.** `pr_merge.py` refuses `NEVER_MERGE_SERVICES` before any network
call (`CODE_MERGE_FORBIDDEN`) and otherwise re-runs `run_shepherd.decide()` on
a fresh snapshot. Any change to `decide()` therefore also applies to the gated
merge.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cwft-mctl-agents-shepherd.yaml`:
  `SHEPHERD_FIX_ONLY_SERVICES=mctl-gitops`, `SHEPHERD_SKIP_SERVICES=mctl-academy`.
  `SHEPHERD_MERGE_UNKNOWN_MAX` is not overridden, so the default of 4 applies.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-gitops/proposals/issue-2291-*/.status.yaml`
  (PR #2308): `status: merged`, merged 2026-10-31T18:41:59Z. This matches the
  issue's report of a human merge.
- `.../issue-2289-*/.status.yaml` (PR #2306) and `.../issue-2292-*/.status.yaml`
  (PR #2312): `status: needs-triage`, `failure.code: merge-conflict`,
  `stage: reconcile`, `merge_owner: human-codeowner`, `github.blocking_reason:
  conflict`. The cron reconcile, not the in-loop shepherd, eventually recorded
  the conflict.
- `mctl_get_dev_loop` for mctl-gitops#2292: refused ("outside the investigate
  scope of this agent run"). I could not observe whether those DevLoops are
  still running, or their tick logs. See Open questions.

## Proposed solution

Four small changes, each in the layer that owns the fact.

### 1. Effective merge state with a second source (`run_shepherd.py`)

- Add to `PRSnapshot`: `rest_mergeable: bool | None = None`,
  `rest_mergeable_state: str = ""`, `merge_state_source: str = "graphql"`
  (`graphql` | `rest` | `none`) and `required_contexts_known: bool = True`.
  All are defaulted, so every existing `make_pr(...)` fixture is unchanged.
- In `_fetch_pr_snapshot`, only when `merge_state_status in
  UNKNOWN_MERGE_STATES`, call `_gh_api_json(["repos/{repo}/pulls/{n}"])` once.
  Accept its result only if `head.sha == head_sha`, then compute the effective
  state with a new pure helper:

  ```python
  def effective_merge_state(graphql_state, rest_mergeable, rest_state, rest_head, head_sha) -> tuple[str, str]:
      if graphql_state not in UNKNOWN_MERGE_STATES: return graphql_state, "graphql"
      if rest_head != head_sha: return "UNKNOWN", "none"
      s = (rest_state or "").upper()
      if rest_mergeable is True and s in MERGEABLE_STATES: return s, "rest"
      if rest_mergeable is False and s == "DIRTY": return "DIRTY", "rest"
      return "UNKNOWN", "none"
  ```

  `merge_state_status` holds the effective value. Everything downstream
  (`checks_green`, `decide`, `reconcile_one`, `pr_merge`) therefore reads one
  consistent answer. A REST read failure leaves the state `UNKNOWN`, which
  fails closed.
- `_fetch_required_status_check_contexts` returns `tuple[str, ...] | None`,
  where `None` means the probe failed. The snapshot stores `required_contexts=()`
  and `required_contexts_known=False` in that case. The per-tick `info:` line
  gains `merge_state_source=` and `bp_probe=ok|failed`.

### 2. Fail-closed requiredness when the probe failed (`ci_checks.py`)

In `_read_required_checks`, if `getattr(pr, "required_contexts_known", True)`
is False and a head-pinned context has `required is None` and is not in
`SHEPHERD_CI_REQUIRED_OVERRIDE`, return `CIStatus(known=False, ...)`. This
reuses the existing `ci-unknown` arm and its `SHEPHERD_CI_PROBE_FAILURES_MAX`
bound. Contexts that carry `isRequired` (GraphQL `isRequired(pullRequestNumber:)`,
the normal case, and the #2308 shape) are unaffected. So a forbidden probe
alone does not block the merge decision, and a check whose requiredness cannot
be established fails closed instead of being read as advisory.

### 3. `merge-conflict` decision (`decide` + `process_one`)

- In `decide()`, immediately after the `address-review` return and before
  `ci-infra`: `if pr.merge_state_status == "DIRTY": return ("merge-conflict",
  None)`. It is placed ahead of the verdict and CI-pending gates on purpose:
  GitHub does not run `pull_request` workflows against a conflicted merge
  ref, so CI-pending can never clear, and a fresh verdict cannot make a
  conflicted PR mergeable. It comes after `address-review`, because an
  implementer follow-up on real findings is still the right next step and its
  push may itself change the head. It applies in both full and fix-only modes:
  a conflict needs a human whoever owns the merge.
- In `process_one`, the `merge-conflict` arm:
  - `_update_status_if_changed(ref, "needs-triage", failure={code:
    "merge-conflict", stage: "shepherd", message: ...}, github=
    _github_projection_for_ref(ref, state="open", head_sha=pr.head_sha,
    blocking_reason="conflict"), notes="shepherd: open PR has a merge
    conflict with <base>; human resolution required")`. This is the same shape
    `reconcile_one` writes, so `reconcile_one`'s preserve/repair logic and the
    DevLoop's `LOOP_TERMINAL_PROPOSAL_STATUSES` already understand it.
    `review_attempts` is not charged.
  - Post one PR comment carrying the marker
    `<!-- mctl-shepherd:merge-conflict:<head_sha> -->`. It is skipped if a
    comment with that marker already exists, using the same listing helper the
    refusal replies use (`_refusal_reply_marker` pattern). Mentions are defanged
    with `_defang_mentions`. The body says that the changes already on the base
    branch must be kept, and that the shepherd will not resolve the conflict.
  - Return `ShepherdResult(decision="needs-triage", notes="merge conflict")`.
- Clear `merge_unknown_ticks` / `merge_unknown_head` on this decision, as for
  any other known decision.

### 4. Bound UNKNOWN for human-owned fix-only services

`decide()` gains a keyword `unknown_bounded: bool | None = None`. When `None`,
it defaults to `not fix_only`, which keeps every existing call site
byte-identical. `process_one` passes
`unknown_bounded=(not fix_only) or _merge_owner_for(ref.service) ==
"human-codeowner"`. The `merge-state-unknown` arm tests `unknown_bounded`
instead of `not fix_only`. Fix-only services handed to `pr-steward` or
`devloop-workflow` keep `wait`, because their merge owner is another live
machine.

### 5. Merge-state progress evidence in the DevLoop

- `PRState` gains `mergeable_state: str | None = None`, filled from the REST
  payload the activity already reads (`data.get("mergeable_state")`). This adds
  no API calls.
- The workflow keeps `self._owned_merge_state` next to `_owned_head_sha` and
  carries it through the continue-as-new resume payload with a default, the
  same way `_owned_head_sha` is carried. In `_track_ownership`, behind a new
  `workflow.patched("merge-state-progress")` marker, write `progress` when
  either the head changed, or the head is unchanged and `mergeable_state` moved
  between two known values. The evidence is
  `f"merge_state {old}->{new} on {head[:8]}"`. `unknown` and `None` never count
  as a transition, so GitHub recomputing cannot manufacture progress. Histories
  recorded before the marker replay the head-only rule.
- Nothing about acquire, fence, release, handoff or the watch's end conditions
  changes. The DevLoop stays the single owner of the PR. A conflicted PR left
  untouched goes ADR-010 `stuck` once the progress bound passes, which is the
  escalate-to-human outcome ADR-010 prescribes. The cron shepherd's
  `_filter_dev_loop_owned` keeps excluding it.

### Resulting behaviour on the reported shapes

| Shape | Today | After |
|---|---|---|
| #2308: GraphQL UNKNOWN, probe forbidden, REST mergeable/clean, mctl-gitops | `wait` forever | effective `CLEAN` (source `rest`) -> `defer-merge` to `human-codeowner` |
| Same, but REST also unknown | `wait` forever | `merge-state-unknown` x4 -> `review-stuck` (blameless) |
| #2312: DIRTY, green, approved | `wait` forever | `merge-conflict` -> `needs-triage`, one PR comment, progress event on the clean->dirty edge |
| FULL-mode service, #2308 shape | `merge-state-unknown` -> review-stuck | `merge` with `--match-head-commit` |

## Alternatives

1. **Automated implementer conflict-remediation pass.** Run `run_implementer`
   with base and head pinned, asking it to merge base into the branch. This
   would close the loop without a human. It was dropped for this slice. The
   affected repo is mctl-gitops, where merges are deployments. "Preserve
   reviewed changes already on main" needs a verification contract (for
   example, a diff of base-side hunks before and after) that does not exist yet.
   A wrong resolution on a security PR is worse than a human wait. It is a
   natural follow-up once `merge-conflict` exists as a decision.
2. **`update-branch` API.** GitHub's `PUT /pulls/{n}/update-branch` merges base
   into head and returns 422 on conflicts, so it does nothing for DIRTY. It
   only helps `BEHIND`, which none of the reported PRs were. It was left out to
   keep the change focused.
3. **Release DevLoop ownership on the human-required state.** Ending the watch
   and calling `/release` would make the entity "unowned" so the cron sweeper
   could pick it up. It was dropped for three reasons: ADR-010 says a stuck
   owner is escalated, not replaced; release would skip stage 6.2 deploy
   observation after the human eventually merges; and the existing
   `LOOP_TERMINAL_PROPOSAL_STATUSES` comment documents that an OPEN PR in
   needs-triage is intentionally a human-wait state. It is recorded as an open
   question.
4. **Treat REST `mergeable=true` as authoritative everywhere.** This was
   rejected. GraphQL `mergeStateStatus` is richer (it distinguishes BLOCKED and
   BEHIND), so REST is consulted only when GraphQL gives no answer, and only for
   the same head.

## Platform impact

- **Migrations:** none. New `.status.yaml` values reuse existing keys
  (`failure.code: merge-conflict`, `github.blocking_reason: conflict`). The only
  new value is `failure.stage: shepherd`, and nothing branches on `stage`.
- **Temporal determinism:** the progress-rule change sits behind
  `workflow.patched("merge-state-progress")`. The new `PRState` field and resume
  field are defaulted, so recorded activity results and continue-as-new payloads
  still deserialize.
- **API cost:** at most one extra REST GET per tick, and only while GraphQL says
  UNKNOWN. The PR comment is deduplicated per head. At most one extra lifecycle
  progress write per real merge-state edge.
- **Backward compatibility:** `decide()` defaults keep all existing tests'
  expectations, except one by design:
  `test_decide_merge_state_unknown_fix_only_stays_wait` keeps passing because it
  does not pass `unknown_bounded`. A new test covers the human-codeowner path.
  Existing DIRTY tests that expect `wait` (if any) move to `merge-conflict`.
- **Risks and mitigations:**
  - *REST says mergeable while GraphQL is still computing.* The fallback is
    used only for a same-head read, and a FULL-mode merge still passes
    `--match-head-commit`, so GitHub refuses a non-mergeable merge server-side.
    For NEVER_MERGE services the fallback yields only `defer-merge`.
  - *A transient DIRTY flips a PR to needs-triage.* `reconcile_one` already
    reopens a needs-triage/merge-conflict proposal when a changed head is
    explicitly mergeable. A DIRTY that clears with no head change stays in
    needs-triage until the next reconcile, which is the same behaviour reconcile
    has today.
  - *Probe failure now fails CI closed on contexts without `isRequired`.* This
    can surface as `ci-unknown` -> `review-stuck` in repos whose checks lack the
    per-context signal while the App token cannot read branch protection.
    Mitigations: the operator can set `SHEPHERD_CI_REQUIRED_OVERRIDE`, and the
    log line names `bp_probe=failed`.
