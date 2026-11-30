# Design: issue-1151-devloop-approval-queues-the-implementer

## Current state

Approve -> implement in `DevLoopWorkflow.run`
(`orchestrator/temporal/workflows/dev_loop.py`, about lines 4246-4534):

1. `stale-issue-admission`: `_read_issue_state` ends the loop if the source
   issue is closed.
2. `slug-scoped-implement`: `find_proposal_slug(target_repo, issue_number)`.
3. `atomic-approve` + canonical path: `_ensure_fresh_grant` (#701) compares the
   proposal content digest with the grant's bound digest through
   `check_grant_freshness`. Then `_delegated_approve` flips `.status.yaml` to
   `accepted` and spends the grant. Refusals end the loop through
   `_approval_ended(kind, ...)`, which sets `DevLoopResult.outcome`.
4. `_end_canonical_execution(...)`: the loop's own `we_` ends here, so the grant
   is spent.
5. `implementer_release = _require_release("implementer", await _resolve(...))`.
6. The `work-context-resume` re-approval gate (`_await_canonical_reapproval(..., after_flip=True)`).
7. `self._gates_passed = True`; `_implement(...)` submits `IMPLEMENTATION_OPERATION`.

No step reads what the proposal says about prerequisites. Related facts:

- The content digest covers `PROPOSAL_DIGEST_FILES = ("requirements.md",
  "design.md", "tasks.md", "proposed-content.md")`
  (`orchestrator/proposal_state.py:167`, `content_digest_of`). It does not
  cover `.status.yaml`, which the orchestrator writes, not the author.
  `read_proposal_content_digest` (`activities/proposals.py`) reads those files
  at one resolved gitops commit and raises `ProposalListingError` on any read
  that is not clean. That is fail-closed reading, and this design reuses it.
- `get_pr_state(service, slug)` (`activities/pr_state.py`) resolves a
  proposal's PR from its `.status.yaml` and returns `merged`, `merge_commit`
  and `proposal_status`. `get_issue_state` (`activities/issue_state.py`)
  raises `IssueStateError` on any non-200, so a failure is never read as
  "open". Neither reads an arbitrary PR by ref.
- The implementer already has a pre-model refusal chain in
  `run_implementer._implement_one`: `approval_ok` (`BLOCKED_APPROVAL_MISSING`),
  `_execution_authorization` (`BLOCKED_EXECUTION_UNAUTHORIZED`), and the
  approval-digest verdict (`BLOCKED_APPROVAL_DIGEST_MISMATCH` /
  `_approval_digest_message`). It also has an agent-level refusal kind
  `blocked` ("an open dependency"), but that depends on the model noticing the
  gate, and it runs only after a claim and an implementer pod.
- `ImplementSweepWorkflow` (`workflows/implement_sweep.py`) re-submits
  "stranded" accepted proposals whose loop is not active
  (`activities/stranded.find_stranded_accepted`). It skips proposals that
  carry a `blocked` marker.
- The investigator validates the staged triplet before publishing
  (`run_issue_investigator.py` step 4b, around line 4070: missing files ->
  `InvestigateResult(outcome_code="failed", outcome_reason="agent-output-missing")`).
  Its prompt is built in `_build_prompt` (around line 2148).
- The decide notification (`activities/decide_notify.py`, `message_text`,
  `decide_link`) links to mctl-api's decide page. The page itself is rendered
  outside this repo.
- New workflow commands are always guarded by `workflow.patched(...)`
  (e.g. `GRANT_FRESHNESS_PATCH`, `stale-issue-admission`), so in-flight
  histories replay unchanged.

Deployed state checked:

- `mctl_get_service_status(team=admins, service=mctl-agents-worker)`: ArgoCD
  `Synced` / `Healthy`, image tag `1.117.5`, updated 2026-11-30T22:32Z.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker/values.yaml`: image tag
  `1.117.5`, mounts a `github-token` secret (the same credential the new
  prerequisite reads would use). Sibling services `mctl-agents-worker-exec` and
  `mctl-agents-worker-implement` exist under `services/admins/`. They were not
  inspected in detail.
- Not observed: the token's repository scope (whether it can read PRs outside
  `mctlhq`). This is recorded under Open questions in requirements.md.

## Proposed solution

### 1. Declaration: `orchestrator/proposal_dependencies.py` (new, pure)

The declaration lives in `tasks.md` and nowhere else, because `tasks.md` is
covered by the content digest. A declared prerequisite is then part of what the
human approved, and editing it (including a re-pin) changes the digest. This
puts it under the existing #701/#681 machinery without touching
`PROPOSAL_DIGEST_FILES`. Adding a file there would change every existing digest.

````markdown
## Prerequisites

```yaml
prerequisites:
  - ref: mctlhq/mctl-telegram#1566
    kind: issue            # issue | pr
    required_state: merged
    repin: required        # required | none
    pinned_merge_sha: ""   # set by the re-pin edit
```
````

Pure functions, no I/O:

- `parse_prerequisites(tasks_md: str) -> ParsedPrerequisites`. Returns
  `declared=False` when the heading is absent. Otherwise it returns either a
  tuple of `Prerequisite(ref_repo, ref_number, kind, required_state, repin,
  pinned_merge_sha)` or `error=<reason>`. Parsing is strict: one block, unknown
  keys rejected, `yaml.safe_load`, and at most 10 entries.
- `free_text_gate_refs(docs: Mapping[str, str]) -> set[str]`. A conservative
  regex list ("do not start until", "must not start (until|before)",
  "blocked (on|by)", "wait(s|ing)? for .* to merge", "after .* (has )?merged")
  applied to sentences that also contain `#N` or `owner/repo#N`. A bare `#N`
  resolves against the proposal's own repo.
- `lint(docs, own_repo) -> list[str]`. Returns the defects (malformed block;
  gate refs not declared).
- `evaluate(prereq, observation) -> PrereqStatus`, with statuses `satisfied`,
  `unmet`, `waiting_for_repin` and `unknown`, plus the rule that only
  `satisfied` for every entry is "ready". Shared by the workflow, the sweep and
  the implementer, so all three give the same answer.

### 2. Investigator: lint before publish, plus a prompt section

In `run_issue_investigator.py`, right after the step-4b triplet check, run
`proposal_dependencies.lint` over the staged triplet. Any defect returns
`InvestigateResult(outcome_code="failed", outcome_reason="prerequisite-undeclared" | "prerequisite-malformed", error=<detail>)`
and nothing is published. This is the same shape as `agent-output-missing`.
`_build_prompt` gains a short section giving the block format and the rule
"every start gate you write must have a matching entry".

### 3. Read activity: `activities/dependencies.py` (new)

`evaluate_prerequisites(EvaluateInput(service, slug)) -> DependencyReport`:

1. Read `tasks.md` and the content digest at one gitops main commit.
   `read_proposal_content_digest` already reads the files; it is refactored to
   also return the `tasks.md` bytes it read at the same SHA, so the declaration
   and the digest cannot straddle a push.
2. Parse. A malformed declaration gives every entry `unknown`, with
   reason `declaration-malformed`.
3. For each entry:
   - `kind: pr`: `GET /repos/{repo}/pulls/{n}`, using the same token resolution
     as `get_issue_state`. `merged is True` and a 40-hex `merge_commit_sha` give
     merged. A closed-unmerged or open PR gives `unmet`. Anything else gives
     `unknown`.
   - `kind: issue`: `find_proposal_slug(repo, n)` then `get_pr_state(repo, slug)`.
     No slug, or a raised error, gives `unknown`. `merged` with a
     `merge_commit` gives merged. A PR that is not found or not merged gives
     `unmet`.
   - Merged with `repin: required` and `pinned_merge_sha != merge_sha` gives
     `waiting_for_repin`.
   - Every exception is caught per entry and becomes `unknown` with its reason.
     The activity never turns a failure into `satisfied`.
4. Return `DependencyReport(content_digest, content_commit, entries, ready)`.

Fail-closed reading lives in the activity. The activity itself does not raise
on per-entry errors, so Temporal retries do not hide the `unknown` state from
the query. It raises only when the content digest is unreadable; the workflow
then maps that to "unknown, keep waiting".

### 4. Workflow gate: `DevLoopWorkflow._await_dependencies` (new)

Guarded by `DEPENDENCY_GATE_PATCH = "dependency-gate"`. It is inserted after
`_end_canonical_execution` and before the implementer `_resolve` (step 4 -> 5
above), so a registry outage cannot burn the wait. The `work-context-resume`
gate still runs after it, unchanged.

```
report = evaluate_prerequisites(service, slug)
loop:
    if report.content_digest and approved_digest and report.content_digest != approved_digest:
        return ended(outcome="dependency_content_changed")     # never reuse the grant
    if report.ready: break                                       # proceed once
    self._dependency_state = WAITING_FOR_DEPENDENCY(report)
    wait_condition(abandoned or recheck_signal, timeout=backoff)  # 5m .. 1h
    if abandoned: return abandoned result
    if now >= start + DEPENDENCY_WAIT_DEADLINE: return ended(outcome="dependency_wait_expired")
    report = evaluate_prerequisites(...)   # ActivityError -> all unknown, keep waiting
```

- `approved_digest` is `self._approval_digest`, captured when the grant was
  requested. The non-canonical legacy path has no bound digest; there the
  content check is skipped, and the implementer's own
  `BLOCKED_APPROVAL_DIGEST_MISMATCH` check remains the guard.
- The content check runs on every iteration, including the one that finds every
  prerequisite satisfied. A re-pin edit therefore ends the loop even if it lands
  in the same check as the merge.
- `@workflow.signal recheck_dependencies()` sets a flag. `@workflow.query
  dependency_state()` returns a frozen `DependencyState(state, entries,
  last_checked, since)`. Before the gate, and for histories without the patch,
  the state is `"not_evaluated"`.
- Both endings go through a helper like `_approval_ended`, but with
  `DevLoopResult.outcome` set to the new kind and an `ended` text prefixed
  `dependency: `. `dependency_wait_expired` is not a failure: the proposal stays
  `accepted`, and the sweep (section 5) picks it up once the prerequisite merges.
- Each check costs one activity and one timer. With the 1-hour cap, 14 days is
  at most about 350 checks, well inside history limits. This is the same budget
  class as the approval park, so no continue-as-new is needed.

### 5. Defense in depth outside the loop

- `activities/stranded.find_stranded_accepted`: for each candidate, run the
  same evaluation. If it is not `ready`, append the candidate to `skipped` with
  `prerequisites not met: <refs>`. An unreadable result is skipped too, because
  `unknown` blocks.
- `run_implementer._implement_one`: after the approval-digest verdict, parse
  the local `tasks.md` and evaluate through a synchronous twin of the activity
  helpers. If it is not ready, return `ImplementResult(skipped_reason=...,
  counts_toward_limit=False)` with no `_mark_blocked`. A durable marker would
  make the stranded scan skip the proposal forever, while a skip lets the next
  sweep tick re-evaluate.

### 6. Visibility

- `decide_notify.DecideNotifyInput` gains an optional `prerequisites` summary,
  computed from one `evaluate_prerequisites` call made just before notifying.
  This call is best-effort: on failure the text says "prerequisites: could not
  be read". `message_text` appends one line per ref plus "approving now;
  implementation runs after the prerequisites are met". It is added under its
  own patch marker.
- The `dependency_state` query gives mctl-api's `GET /api/v1/agents/dev-loop/{id}`
  and the decide page something to render. Wiring the page is a follow-up in
  the page-owning repo (out of scope here).

## Alternatives

1. **Gate before the flip and keep the grant unspent until the prerequisites
   are met.** Rejected. Grants expire (`CANONICAL_APPROVAL_WAIT` is about 7
   days) and a prerequisite can take longer. The issue also asks for "approve
   consumes the grant, no implementer is queued", and holding the grant would
   blur approval with readiness again.
2. **Declare the prerequisites in `.status.yaml`.** Rejected. `.status.yaml`
   is outside `PROPOSAL_DIGEST_FILES` and is written by the orchestrator and by
   other agents, so a prerequisite could be edited after approval without
   changing the approved digest. A re-pin would then not force a fresh decision.
3. **A new digest-covered file (`dependencies.yaml`).** Rejected.
   `content_digest_of` hashes every name in `PROPOSAL_DIGEST_FILES`, absent
   ones included, so adding a name changes the digest of every existing
   proposal and invalidates every pending and recorded approval.
4. **Park for a fresh grant inside the same loop after a content change**
   (reuse `_await_canonical_reapproval(after_flip=True)`). Deferred. After the
   flip, that path asks on an execution opened by a resume transition, and none
   exists here. Making one would be a new execution/grant flow, which the issue
   rules out ("no second approval framework").
5. **Rely on the implementer agent's `blocked` refusal kind.** Rejected as the
   only guard. It needs a model run and a claim, and it depends on the model
   reading the gate. It stays as a last line of defense.

## Platform impact

- **Migrations:** none. No schema, no gitops format change for existing
  proposals. A proposal without `## Prerequisites` behaves exactly as today.
- **Backward compatibility:** the gate and the notification change each sit
  behind their own `workflow.patched` marker, so in-flight histories replay
  unchanged. `DevLoopResult.outcome` gains two new values,
  `dependency_wait_expired` and `dependency_content_changed`. Consumers that
  switch on `outcome` must treat unknown values as non-success; this needs a
  check in mctl-api.
- **Resources:** at most one GitHub read set per waiting loop per backoff
  interval (1 hour at the cap), plus one per stranded candidate per sweep tick
  (15 minutes). This is negligible against the rate limit. No implementer pod or
  model run is spent while a loop is blocked.
- **Risks and mitigations:**
  - A lint false positive blocks publishing. The pattern list is conservative,
    the error message names the matching sentence, and a re-trigger after a
    wording fix costs one investigator run.
  - A permanent `unknown` (token scope, typo in the ref) holds the loop for
    14 days. The `dependency_state` query shows the reason, `abandon` still
    works, and after expiry the sweep keeps skipping, so there is no silent
    pass.
  - Loops that are already waiting when a new worker version deploys are on
    pre-patch histories and do not get the gate. The stranded-sweep and
    implementer checks still cover any later dispatch of them.
