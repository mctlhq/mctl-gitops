# Tasks: issue-1151-devloop-approval-queues-the-implementer

- [ ] 1. Add `orchestrator/proposal_dependencies.py` (pure, no I/O). It holds
  `Prerequisite`, `ParsedPrerequisites`, `parse_prerequisites(tasks_md)` (strict
  `## Prerequisites` fenced-yaml parser: unknown keys, bad ref, bad
  enum and bad SHA are errors; at most 10 entries), `free_text_gate_refs(docs,
  own_repo)`, `lint(docs, own_repo)`, `PrereqStatus` (`satisfied` | `unmet` |
  `waiting_for_repin` | `unknown`), `evaluate(prereq, observation)` and
  `is_ready(statuses)`. — DoD: an absent section parses as `declared=False`;
  every malformed form returns `error`; only all-`satisfied` is ready; unit
  tests pass.
- [ ] 2. (depends on 1) Investigator: in `run_issue_investigator.py`, right
  after the step-4b `TRIPLET` check, run `proposal_dependencies.lint` over the
  staged triplet. On a defect, return `InvestigateResult(outcome_code="failed",
  outcome_reason="prerequisite-undeclared" | "prerequisite-malformed")` naming
  the refs or sentence, and do not publish. Add the block format and the rule
  "every start gate needs a matching entry" to `_build_prompt`. — DoD: a staged
  proposal with an unmatched gate is not published; a matched one is.
- [ ] 3. (depends on 1) Refactor `read_proposal_content_digest`
  (`activities/proposals.py`) so it can also return the `tasks.md` bytes read
  at the same commit. Keep the existing return shape for current callers (a new
  helper, or a keyword flag). — DoD: existing digest tests unchanged and green.
- [ ] 4. (depends on 1, 3) Add `orchestrator/temporal/activities/dependencies.py`
  with `evaluate_prerequisites(EvaluateInput) -> DependencyReport`. `kind: pr`
  reads `GET /repos/{repo}/pulls/{n}`; `kind: issue` goes through
  `find_proposal_slug` + `get_pr_state`. Per-entry exceptions become `unknown`.
  Only an unreadable content digest raises. Register it in
  `orchestrator/temporal/worker.py`. — DoD: unit tests cover merged, open,
  closed-unmerged, 403, 404, timeout, non-JSON, missing merge SHA, ambiguous or
  missing slug, and re-pin match and mismatch.
- [ ] 5. (depends on 4) Workflow gate in `workflows/dev_loop.py`: add
  `DEPENDENCY_GATE_PATCH = "dependency-gate"`, `DEPENDENCY_WAIT_DEADLINE =
  timedelta(days=14)`, a backoff of 5m doubling to a 1h cap, the
  `_await_dependencies` method, the `recheck_dependencies` signal, the
  `dependency_state` query and `DependencyState`. Insert the call after
  `_end_canonical_execution` and before the implementer `_resolve`. Compare
  `report.content_digest` against `self._approval_digest` on every iteration.
  End with `DevLoopResult.outcome` `dependency_content_changed` or
  `dependency_wait_expired` through a typed helper. Honour `abandon`. — DoD:
  the implement CWFT is never submitted while any entry is not `satisfied`;
  replay of a pre-patch history is unchanged.
- [ ] 6. (depends on 1, 4) Stranded sweep: in
  `activities/stranded.find_stranded_accepted`, skip candidates whose
  prerequisites are not ready, recording the reason. Treat `unknown` as not
  ready. — DoD: no `SweptImplementWorkflow` is started for such a proposal.
- [ ] 7. (depends on 1) Implementer: in `run_implementer._implement_one`, after
  the approval-digest verdict, evaluate the local `tasks.md` prerequisites
  through a synchronous helper sharing task 1's logic. If not ready, return a
  skip with `counts_toward_limit=False` and no `_mark_blocked`. — DoD: no model
  call and no claim for an unready proposal; no `.status.yaml` write.
- [ ] 8. (depends on 4) Visibility: add an optional `prerequisites` summary to
  `DecideNotifyInput` (`activities/decide_notify.py`). Extend `message_text`
  with one line per ref plus "approving now; implementation runs after the
  prerequisites are met", or "prerequisites: could not be read" when the
  evaluation failed. Gate the extra evaluation call in `dev_loop.py` behind its
  own patch marker. — DoD: the notification text lists the refs and their
  states.
- [ ] 9. Docs: document the `## Prerequisites` block, the
  `waiting_for_dependency` state, the two new outcomes, the
  `recheck_dependencies` signal and the recovery path after
  `dependency_content_changed` (re-publish as `proposed`, re-trigger) in
  `docs/` next to the existing DevLoop approval docs. Add a CHANGELOG entry. —
  DoD: docs merged with the code.
- [ ] 10. Follow-up issues (not code here): one for the decide page to render
  `dependency_state` next to the grant, and one for mctl-api to accept the new
  `outcome` values (and to decide whether `dependency_content_changed` permits a
  restart on the same workflow id). — DoD: issues filed and linked from the PR.

## Tests

- [ ] T1. Workflow (`tests/test_dev_loop_workflow.py`, time-skipping env): the
  proposal declares an unmerged `kind: pr` prerequisite, and approve succeeds.
  Expect the grant consumed (delegated approve called once), no
  `IMPLEMENTATION_OPERATION` submit, and `dependency_state` reporting
  `waiting_for_dependency` with the ref and `unmet`.
- [ ] T2. Workflow: the prerequisite read fails (403 or an activity error).
  Expect status `unknown` and no implement submit. Mutation check: replace the
  `unknown` mapping with `satisfied`, and the test must go red.
- [ ] T3. Workflow: the prerequisite merges while waiting and the digest is
  unchanged. Expect exactly one implement submit after the next check (and
  immediately after a `recheck_dependencies` signal).
- [ ] T4. Workflow: the prerequisite merges and `tasks.md` is re-pinned (the
  digest changes). Expect the loop to end with `outcome ==
  "dependency_content_changed"` and no implement submit. Implementer unit test:
  the same proposal on disk is refused with `BLOCKED_APPROVAL_DIGEST_MISMATCH`
  (the old grant does not cover it).
- [ ] T5. Workflow: `repin: required` and merged, but `pinned_merge_sha` is
  stale. Expect `waiting_for_repin` and no submit.
- [ ] T6. Workflow: the deadline passes. Expect `outcome ==
  "dependency_wait_expired"`, a non-failure end, and the proposal left
  `accepted`. `abandon` while waiting ends the loop as abandoned.
- [ ] T7. Workflow replay: a history recorded without `dependency-gate` replays
  without nondeterminism.
- [ ] T8. Investigator: a staged `tasks.md` with a sentence such as "Gate: wait
  for #1566 to merge" (matches the `wait ... for ... to merge` pattern) and no
  `## Prerequisites` block is refused with `prerequisite-undeclared`. The same
  sentence with a matching entry publishes. A malformed block is refused with
  `prerequisite-malformed`.
- [ ] T9. Parser and evaluator unit tests for every malformed form and every
  status, including "an absent section means no prerequisites".
- [ ] T10. Stranded sweep: a candidate with an unmet or unknown prerequisite is
  skipped with the reason. Implementer: an unready proposal returns a skip,
  makes no model call and writes no `blocked` marker.
- [ ] T11. Decide notification text includes each ref with its state, and the
  unreadable-state text when the evaluation fails.

## Rollback

- Every workflow behaviour change sits behind new `workflow.patched` markers
  (`dependency-gate` and the notification patch). To roll back, deploy the
  previous worker image (`services/admins/mctl-agents-worker` tag) only once no
  execution that recorded the new markers is still running. Otherwise, abandon
  those loops first (`mctl_abandon_dev_loop`). They have not reached the
  implement step, so a re-trigger restarts them.
- The investigator lint, the stranded-sweep filter and the implementer skip are
  plain code paths with no persisted state. Reverting the commit removes them.
  `## Prerequisites` blocks already written into proposals are inert Markdown
  under the old code.
- No data migration needs to be undone.
