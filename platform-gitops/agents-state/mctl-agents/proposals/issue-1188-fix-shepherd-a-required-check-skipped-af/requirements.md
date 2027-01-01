# Shepherd: a required check skipped behind a failed dependency is not green

## Context

The Tier 3 shepherd (`orchestrator/run_shepherd.py`) logged mctlhq/portfolio#252
(head `4222af08`) as "clean and green" while its `test` job had failed. The
portfolio ruleset then required only `build`, and `build` has `needs: test`.
GitHub skipped `build` when `test` failed, counts a skipped required check as
passed, and reported the PR as mergeable with `mergeStateStatus: UNSTABLE`. The
shepherd has two gaps here. `_fetch_pr_snapshot` sets `checks_green=True` for any
`UNSTABLE`/`HAS_HOOKS` PR. `ci_checks._read_required_checks` drops every
`SKIPPED` conclusion before it can become a blocker. So `ci_required_failed=0`,
nothing went to the implementer, and `decide()` returned `defer-merge`. In full
mode the same snapshot returns `merge`. Portfolio was in fix-only mode at the
time; it has been back in full mode since 2026-12-07, with `test` now required.
Any other repository that keeps a `needs:` chain behind a single required check
has the same exposure.

The fix must tell a legitimate skip apart from a skip caused by an upstream
failure. A legitimate skip is a job-level `if:` or path filter with nothing
failed, and this repository produces those routinely. The proof that a skip
came from an upstream failure has to be dependency evidence on the same head
and the same workflow run, never an assumption. When that evidence is
ambiguous the shepherd must hold, and escalate after a bound, rather than call
the PR green or send a speculative code repair.

## User stories

- AS the platform owner I WANT the shepherd never to merge, or defer-merge as
  clean, a PR whose required check was skipped only because a job it depends on
  failed SO THAT failing tests cannot land through a `needs:` chain.
- AS the Tier 2 implementer I WANT the upstream failed job delivered through the
  existing review-feedback path, the same way a failed required check is, SO
  THAT I can fix the actual defect.
- AS an operator reading shepherd logs I WANT the tick line to name the skipped
  required check, the failed job it depends on, the head and the workflow run
  SO THAT I can verify the decision without re-deriving it.
- AS a repository maintainer I WANT a failing check that is not required and
  not upstream of a required check to keep today's behaviour (`UNSTABLE`
  mergeable) SO THAT advisory checks do not wedge PRs.

## Acceptance criteria (EARS)

- WHEN a required CheckRun on the current head has conclusion `SKIPPED`, AND a
  CheckRun in the same workflow run (same `workflowRun.databaseId`) on the same
  head has a completed non-success conclusion (`FAILURE`, `CANCELLED`,
  `TIMED_OUT`, `STARTUP_FAILURE`, `ACTION_REQUIRED`), AND the workflow's job
  graph proves that the failed job is in the transitive `needs:` closure of the
  skipped required job, THE SYSTEM SHALL report the failed job as a required
  `CheckBlocker` in `CIStatus.blockers`, annotated with the skipped required
  check it gates.
- WHEN such a dependency blocker exists, THE SYSTEM SHALL treat the PR as not
  green (`PRSnapshot.checks_green` is false for the tick's decision and log
  line). `decide()` SHALL return neither `merge` nor `defer-merge`, in both
  fix-only and full mode.
- WHEN the dependency blocker's conclusion is `FAILURE` and `_classify` rates it
  `actionable`, THE SYSTEM SHALL hand it to the implementer through the existing
  `address-review` / `Blockers.checks` / `--review-feedback` path, under the
  existing review-attempt cap and follow-up authorization policy. The design adds
  no new enablement.
- WHEN the dependency blocker is classified `infrastructure` (for example
  `CANCELLED`, `TIMED_OUT`, `STARTUP_FAILURE`, or a `FAILURE` matching an infra
  signature), THE SYSTEM SHALL route it through the existing `ci-infra` re-run
  arm and never to the implementer.
- IF a required check is `SKIPPED` and a non-success job exists in the same
  workflow run, BUT the dependency cannot be decided (the workflow file at the
  run's source revision is unreadable or unparseable, a check name cannot be
  mapped to exactly one job key, a job name uses an expression, the run is
  missing from the snapshot, or the event is not one whose workflow source
  revision is known), THEN THE SYSTEM SHALL hold. That means no merge, no
  defer-merge and no implementer hand-off. THE SYSTEM SHALL report the case as
  UNKNOWN, distinct from FAIL, and escalate to `review-stuck` after the existing
  `SHEPHERD_CI_PROBE_FAILURES_MAX` consecutive ticks.
- WHEN a required check is `SKIPPED` and no CheckRun in its workflow run on the
  current head has a non-success conclusion (a path-filter or `if:` skip), THE
  SYSTEM SHALL keep treating the skip as passing, with no blocker and no hold.
- WHEN a required check is `SKIPPED`, a non-success job in the same run is
  proven NOT to be in its `needs:` closure, and that job is not itself required,
  THE SYSTEM SHALL keep today's behaviour (no blocker; `UNSTABLE` remains
  mergeable).
- WHEN a failing CheckRun is not required and is in a different workflow run
  from every skipped required check, THE SYSTEM SHALL keep today's behaviour.
- WHEN the failed upstream job has been re-run on the current head and its
  latest CheckRun (the one in the rollup) concluded `SUCCESS`, THE SYSTEM SHALL
  NOT count the earlier attempt as a failure.
- WHILE evaluating dependency evidence THE SYSTEM SHALL consider only nodes
  whose `_commit_oid` equals `pr.head_sha`. A node from an earlier head or a
  different workflow run is never evidence.
- IF the check-context read is truncated (`check_contexts_truncated`) THEN THE
  SYSTEM SHALL keep returning `CIStatus(known=False)` (`ci-unknown`), unchanged.
- WHILE a required check or any job in the skipped check's workflow run is
  still queued or in progress, THE SYSTEM SHALL keep waiting (pending). It
  SHALL NOT conclude the skip is legitimate.
- WHEN the shepherd logs a tick in which a skipped-dependency blocker or hold
  exists, THE SYSTEM SHALL print the skipped required check, the failed job it
  depends on, its conclusion, the head SHA and the workflow run id. The line
  SHALL contain no tokens or log content beyond the existing bounded excerpt.
- WHILE the repository runs the Codex review check, THE SYSTEM SHALL keep the
  existing `codex-review / review` gating (`is_codex_review_run`,
  `codex_review_wired`) unchanged.
- THE SYSTEM SHALL keep `read_required_checks` "never raises": any exception
  during dependency resolution SHALL degrade to the hold/UNKNOWN outcome for
  that PR, never to "green" and never to a crashed tick.

## Out of scope

- Changing repository rulesets, permissions, reviewer or merge policy from the
  shepherd.
- The hold-merge mode (mctlhq/mctl-gitops#3184) and which services are in
  fix-only/full/skip mode.
- Enabling follow-up repair anywhere it is currently disabled.
- Portfolio-specific follow-up #1189. The newer Codex gate #1210 is preserved
  but not reworked here.
- Cross-workflow dependencies (`workflow_run`-triggered workflows). `needs:` is
  intra-workflow, so a failed job in another workflow is never treated as
  upstream.
- #467 (separate Shepherd slice; must not be bundled).
- Production rollout, release hold, image bump or deploy. This proposal is
  code plus tests only.
- Building a new eval runtime. The sanitized fixture is only offered to
  #1201 / #1139 / mctlhq/.github#424 as a candidate.

## Open questions

- Run attempt identity: the GraphQL selection does not read the workflow run's
  attempt number. The design relies on the rollup returning the latest CheckRun
  per job, and on correlating by `workflowRun.databaseId`. Should a later slice
  add `runAttempt` evidence (REST `actions/runs/{id}`) to the log line?
- Workflow source revision: for `pull_request` the run uses the PR merge ref,
  and the design reads the workflow file at `head_sha`. For
  `pull_request_target` it reads the file at the base branch tip, which may have
  moved since the run started. A mismatch shows up as an unmappable job name and
  falls to hold. Is that acceptable, or should the run's own `head_sha` and
  `path@ref` be read from the REST run object?
- The deployed image is `ghcr.io/mctlhq/mctl-agents:1.117.7` in mctl-gitops. This
  run could not map that tag to a source SHA, and could not read the
  `mctl-agents-shepherd-7834679e` logs (admin-only). The defect is confirmed
  statically on source `14ba1cfd`, not against the deployed revision.
