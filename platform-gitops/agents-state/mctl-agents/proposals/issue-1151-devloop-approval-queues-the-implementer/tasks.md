# Tasks: issue-1151-devloop-approval-queues-the-implementer

Basis: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`; see "Basis and
dependencies" in design.md. Re-read shared files on current main. Serial order:
#1154, then #1153 slice 1, then this, then #1150 slice 1. Coordinate by rebase
with #997, #992 and #1027. Nothing here releases, publishes or deploys.

Delivery rules:

- All tasks land in one PR; a subset must not be merged (the loop gate without
  the sweep filter leaves an unattended path). The two-part fallback in design.md
  needs an amendment that replaces this rule first.
- The PR uses `Refs mctlhq/mctl-agents#1151`, never `Closes`: the issue stays
  open for follow-ups. The implementer code picks the keyword itself today
  (`run_implementer.py` `_issue_reference_line`), so the operator verifies that
  `closingIssuesReferences` is empty before merge.
- Every test below is written with its named mutation applied once and observed
  red.

- [ ] 1. Add `orchestrator/proposal_dependencies.py` (pure): `assess`,
  `evaluate_pr`, `is_ready` and the dataclasses, per design.md section 1. DoD:
  T1, T2.
- [ ] 2. (depends on 1) In `activities/proposals.py` add `read_proposal_content`
  and keep `read_proposal_content_digest` as its wrapper; add
  `activities/dependencies.py` `evaluate_prerequisites`; register it in
  `worker.py` `short_activities`. DoD: T3; `tests/test_proposal_digest_remote.py`
  unchanged and green; update `tests/test_worker_roles.py` if it pins the list.
- [ ] 3. (depends on 2) In `workflows/dev_loop.py` add the patch marker,
  constants, captured `approved_digest`, the gate, the four outcomes, the
  `dependency_state` query and the two best-effort comments (existing
  `post_issue_comment`, no directive text), per design.md section 3. Register a
  ready fake in `_fake_activities` and in every hand-built activity list that can
  reach implement: check `tests/test_dev_loop_workflow.py`,
  `tests/test_execution_request_resume.py`,
  `tests/test_execution_request_dispatch.py`,
  `tests/test_patch_memoization.py` and the replay scenarios (an unregistered
  activity shows up as a long blocked wait, not a clear failure). Update
  `test_get_issue_state_failure_fails_open`: the pre-flip read still fails open,
  the gate now waits for an observed open issue; check the scripted
  `get_issue_state` fakes in the same module. Do not re-record any existing
  history fixture. DoD: T4 to T8.
- [ ] 4. (depends on 1) In `run_implementer.py` add the pre-claim check,
  `dependency_blocked`, its batch bucket and the exit 45 arm, per design.md
  section 4. DoD: T9; update any test pinning the `Totals:` line.
- [ ] 5. (depends on 1) In `activities/stranded.py` add the post-`_scan` filter,
  and the `held` list and count (also in `workflows/implement_sweep.py`).
  Stub the new reader in the existing tests of
  `tests/test_stranded_activity.py`, which would otherwise be skipped as
  unreadable. DoD: T10.
- [ ] 6. (depends on 1) In `run_issue_investigator.py` add the prompt section,
  the `assess` call, the log line and the comment warning. Publishing still
  succeeds. DoD: T11.
- [ ] 7. (depends on 3, 4, 5, 6) Document in `docs/` the block format, gate lines
  (before approving, the gate line and block must name existing PR numbers), the
  exits and recovery table, the skew order with the rollout check of `proposed`
  proposals, and rollback. No manual `CHANGELOG.md` edit (release-please). DoD:
  recoveries A and B are written as in design.md; full test suite and the
  repository's lint and type checks pass.

## Test matrix

Each entry: assertions; mutation that must turn it red.

- T1 parser: absent is `none`; every invalid form of requirements.md is
  `invalid`, including `repin`, `issue`, foreign owner, empty list, two blocks,
  an undashed second `pr:`, two `prerequisites:` keys, a numbered, bold, setext
  or "Start prerequisites" heading, the correct block under `## Dependencies` or
  a misspelled heading, and an unfenced block; "Deployment and rollback
  prerequisites" with prose only is `none`; `is_ready` False for invalid and for
  missing statuses. Mutations: return `none` on a YAML error; use plain
  `yaml.safe_load`; remove the stray-line scan; remove the heading rule.
- T2 gate lines: the #1446 sentence without a block, also wrapped over two lines
  and in a blockquote, is `undeclared-gate`, as are "do **not** start until #12"
  and "do not start until e.g. #12"; declared PR passes; fenced, inline-code and
  own-issue references are ignored, while the same issue number in another
  repository is `undeclared-gate`. Mutations: remove the gate-line check from
  `assess`; stop the reference search at the first terminator.
- T3 real activity over mocked HTTP: 403, 404, 500, timeout, non-JSON, missing
  SHA give `unknown`; open, closed, non-default base give `unmet`; wrong status,
  missing or different recorded digest, different `approved_digest` give
  `changed`; failed content or status read raises. Mutations: map non-200 to
  `satisfied`; ignore `approved_digest`.
- T4 workflow: unmet gives one delegated approve, no implementation submit,
  query `waiting_for_dependency` and one comment naming the ref; after it turns
  satisfied, exactly one submit, with the re-resolved release in both the submit
  parameters and the recorded execution, and the query says `ready`. A gate that
  passes on the first evaluation also says `ready`. Mutations: break out
  regardless of readiness; set the state only on the waiting path; update only
  `implement_params`.
- T5 workflow: `ActivityError` on the first and on a later evaluation keeps the
  loop waiting with no submit and no failure. Mutation: remove the handler.
- T6 workflow and start: invalid ends at once; one `changed` then `ready`
  proceeds; two `changed` end; deadline ends; a nested re-approval that expires,
  is refused or is unavailable ends `dependency_reapproval_ended`. Each of these
  has `implement` null, the stated outcome, the `abandoned: ` prefix, and
  `restart_if_restartable` starts a new run for it; `abandon` ends as today. An
  issue closed during the wait ends `source issue closed (...)` with no submit
  and no restart; an unreadable issue with a ready report gives no submit. Every
  ending leaves the query `ended` with its outcome or reason; one `changed` then
  `ready` posts no comment. Mutations: comment on a first `changed`; skip the
  state update on an ending; change the prefix; return the nested result unrewritten; end on the
  first `changed`; remove the deadline; remove the issue check; treat an
  unreadable issue as open.
- T7 workflow: a resume during the wait, with the PR then merged, gives no submit
  until re-approval; every evaluation receives the digest of the grant spent at
  the flip, also after a re-approval over changed content, which ends
  `dependency_proposal_changed`; a resume delivered while the second
  `resolve_agent_release` is in flight gives no submit. Mutations: remove the
  approval check; pass the live `self._approval_digest`; resolve after the final
  checks.
- T8 replay: all existing fixtures replay unchanged; a freshly recorded history
  has the `dependency-gate` marker and the evaluation before the implement
  submit. Mutation: drop the `patched` guard (existing fixtures go red).
- T9 implementer through `main()`: unmet, unknown, invalid each make no claim,
  model call or status write and exit 45; that run classified by
  `implement_outcome.classify` is not `success`; satisfied proceeds. Mutation:
  treat the result as a plain skip (exit 0).
- T10 sweep: declared, invalid and unreadable candidates are not submitted, a
  `none` and a missing `tasks.md` are, one read error does not drop the others,
  and the sweep result counts the held ones. Mutations: remove the filter; let
  the read error propagate; drop the count.
- T11 investigator: prompt has the block; an undeclared gate publishes and the
  comment and log carry the reason; a valid one has no warning. Mutation: drop
  the warning.

## Rollback

Fix forward. See "Rollout, skew and rollback" in design.md before any worker
downgrade. No data migration.
