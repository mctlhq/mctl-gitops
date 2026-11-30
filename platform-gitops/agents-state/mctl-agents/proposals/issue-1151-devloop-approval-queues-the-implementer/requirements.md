# DevLoop dependency gate: approved does not mean ready to implement

## Context

An approved DevLoop proposal goes straight from the approve flip to the
implementer, even when the proposal says it must not start yet. In
`orchestrator/temporal/workflows/dev_loop.py` (`DevLoopWorkflow.run`), the
sequence after the human decision is: `_ensure_fresh_grant` ->
`_delegated_approve` (flip to `accepted`, grant consumed) -> `_resolve("implementer")`
-> the `work-context-resume` re-approval gate -> `_implement`. Nothing in that
path reads the prerequisites a proposal declares. On 2026-11-29, mctl-telegram
proposal `issue-1446-...` said in `tasks.md` "do not start until #1566 has
merged ...". Both proposals were approved seconds apart, and an implementer
run was queued for #1446 while #1566 was still unmerged. The out-of-order PR
was stopped only by an operator who set it to draft and added `steward:escalated`.

This proposal adds a narrow enforcement point between grant consumption and
implementer dispatch:

- the proposal declares its prerequisites in a machine-readable block that the
  content digest covers;
- the investigator refuses a free-text gate that has no structured counterpart;
- after the flip, the loop parks in a typed `waiting_for_dependency` state
  until every prerequisite is satisfied;
- a read that fails counts as `unknown` and blocks;
- if the content changes while the loop waits (for example a re-pin to the
  merge SHA), the consumed approval no longer covers it and a fresh
  content-bound approval is needed;
- the human sees the dependency state when deciding.

## User stories

- AS a platform owner I WANT to approve a proposal now and have it run only
  after its declared prerequisite merges SO THAT approval records "I accept
  this content" and is not read as "start now".
- AS a platform owner I WANT a prerequisite whose state cannot be read to block
  SO THAT an API error or a 403 never releases an out-of-order implementer.
- AS a platform owner I WANT a re-pinned proposal to need a fresh decision SO
  THAT my approval is never reused for content I did not see.
- AS an operator I WANT the loop to report `waiting_for_dependency` with the
  blocking refs SO THAT I can tell a parked loop from a stuck or failed one
  without labelling PRs by hand.
- AS the issue-investigator I WANT a validation error when I write a
  free-text gate with no structured prerequisite SO THAT a gate a human
  reads is also a gate the machine enforces.

## Acceptance criteria (EARS)

Declaration

- THE SYSTEM SHALL read a proposal's prerequisites only from one fenced
  `yaml` block under a `## Prerequisites` heading in the proposal's `tasks.md`.
  The block holds a top-level `prerequisites:` list. Each entry has `ref`
  (`owner/repo#N`), `kind` (`issue` | `pr`), `required_state` (`merged`),
  `repin` (`required` | `none`) and `pinned_merge_sha` (40-hex or empty).
- WHEN `tasks.md` has no `## Prerequisites` section THE SYSTEM SHALL treat the
  proposal as having no prerequisites. This keeps every proposal written before
  this change runnable as it is.
- IF the `## Prerequisites` section is present but its block is missing, is not
  valid YAML, or has an entry with an unknown key, a bad `ref`, an unsupported
  `kind`/`required_state`/`repin` value, or a malformed `pinned_merge_sha`, THEN
  THE SYSTEM SHALL evaluate the proposal's prerequisites as `unknown` and SHALL
  NOT read them as empty.
- WHEN the investigator publishes a proposal whose `requirements.md`,
  `design.md` or `tasks.md` contains a free-text start gate that names an issue
  or PR (e.g. "do not start until #N", "must not start before #N merges",
  "blocked on #N") AND `tasks.md` declares no prerequisite with that ref, THE
  SYSTEM SHALL refuse to publish. The investigate result has
  `outcome_reason="prerequisite-undeclared"` and names the unmatched refs.
- WHEN the investigator publishes a proposal whose `## Prerequisites` block is
  malformed THE SYSTEM SHALL refuse to publish with
  `outcome_reason="prerequisite-malformed"`.
- THE SYSTEM SHALL tell the investigator, in its prompt, to emit the block
  whenever it writes a start gate, and to resolve a bare `#N` to `owner/repo#N`.

Gate at approve -> implement

- WHEN a DevLoop's approve flip has succeeded THE SYSTEM SHALL evaluate the
  proposal's prerequisites before the implementer is resolved or submitted.
- WHILE any prerequisite is `unmet` or `unknown` THE SYSTEM SHALL keep the loop
  in the `waiting_for_dependency` state, SHALL NOT submit
  `IMPLEMENTATION_OPERATION`, and SHALL NOT count the wait as a failure.
- WHILE the loop is in `waiting_for_dependency` THE SYSTEM SHALL expose, through
  a `dependency_state` workflow query, the state, each blocking ref, that ref's
  evaluated status (`unmet` | `unknown` | `waiting_for_repin` | `satisfied`),
  the reason, and the time of the last check.
- WHILE the loop is in `waiting_for_dependency` THE SYSTEM SHALL re-evaluate the
  prerequisites on a bounded backoff (first 5 minutes, then doubling up to a
  1-hour cap) and immediately when a `recheck_dependencies` signal arrives. It
  SHALL still honour `abandon`.
- WHEN every prerequisite evaluates `satisfied` AND the proposal content digest
  still equals the digest the consumed grant was bound to THE SYSTEM SHALL
  proceed to the implementer exactly once.
- IF the proposal content digest differs from the digest the consumed grant was
  bound to, at any check during or after the wait, THEN THE SYSTEM SHALL NOT
  submit the implementer. It SHALL end the loop with the typed outcome
  `dependency_content_changed`, which names the approved and current digests,
  and it SHALL NOT reuse the approved digest for the changed content.
- IF the wait reaches `DEPENDENCY_WAIT_DEADLINE` (14 days) THEN THE SYSTEM SHALL
  end the loop with the typed, non-failure outcome `dependency_wait_expired`,
  naming the blocking refs, and SHALL leave the proposal `accepted`.

Fail-closed read

- IF reading a prerequisite fails (transport error, non-200 HTTP status
  including 403/404, an unparseable payload, an ambiguous or missing proposal
  for an `issue` ref, or a missing merge commit SHA on a merged PR) THEN THE
  SYSTEM SHALL evaluate that prerequisite as `unknown`, which blocks.
- THE SYSTEM SHALL treat a prerequisite as `satisfied` only when its PR is
  observed merged with a 40-hex merge commit SHA, and, when `repin: required`,
  only when `pinned_merge_sha` equals that SHA.
- WHEN a prerequisite with `repin: required` is merged but `pinned_merge_sha`
  does not equal the merge SHA THE SYSTEM SHALL evaluate it as
  `waiting_for_repin`, which blocks.

Paths outside the DevLoop

- WHEN `find_stranded_accepted` scans an accepted proposal whose prerequisites
  are not all `satisfied` THE SYSTEM SHALL skip it, giving the reason, and
  SHALL NOT submit an implement run for it.
- WHEN `run_implementer._implement_one` is asked to implement an accepted
  proposal whose prerequisites are not all `satisfied` THE SYSTEM SHALL refuse
  before the model is called. It SHALL NOT write a durable `blocked` marker, so
  a later sweep can pick the proposal up once the prerequisites are met.

Visibility

- WHEN the DevLoop sends the decide notification for a proposal with declared
  prerequisites THE SYSTEM SHALL include each ref and its evaluated status in
  the message text, together with the line "approving now; implementation runs
  after the prerequisites are met".

## Out of scope

- Auto-approval, or automatic re-approval after a re-pin.
- A second DevLoop, or a second approval or grant framework. Grant binding
  semantics are unchanged: the intent hash, `artifact_hash` and
  `PROPOSAL_DIGEST_FILES` stay as they are.
- Rendering the dependency state on the mctl-api / mctl-web decide page itself.
  This repo exposes the data (workflow query and notification text). The page
  change is a follow-up in the repo that owns the page.
- Ordering inside one proposal (#997) and the opt-in cross-repo closeout chain
  (#994).
- Automatically re-pinning a proposal to the merge SHA.
- Prerequisite states other than `merged`.

## Open questions

- Re-approval after a content change: the loop's own `we_` has ended once the
  grant is spent (`_end_canonical_execution`). So this proposal ends the loop
  with `dependency_content_changed` and does not park for a second grant. The
  proposal stays `accepted`, but the implementer refuses it through the
  existing `BLOCKED_APPROVAL_DIGEST_MISMATCH` check. Recovery is the existing
  remedy: re-publish as `proposed` and re-trigger. Whether mctl-api's restart
  rule (today only "abandoned before implement" restarts on the same workflow
  id) should also restart on `dependency_content_changed` is a decision for
  mctl-api. Until then the operator abandons the loop before it ends, or
  re-triggers by hand.
- `kind: issue` is resolved through the prerequisite issue's DevLoop proposal
  in agents-state (`find_proposal_slug` + `get_pr_state`). An issue fixed by a
  hand-written PR has no proposal, so it evaluates `unknown` and blocks. The
  author must then declare `kind: pr`. Is that acceptable, or should an issue
  closed as `completed` with a linked merged PR also count?
- The free-text gate lint is a pattern match. A false positive costs one failed
  investigate run, and a false negative is the status quo. The exact phrase
  list is a judgment call for review.
- The worker's GitHub token must be able to read PRs in every repo a
  prerequisite names. This is assumed for `mctlhq/*` repos (the worker already
  reads gitops and target repos). A foreign repo evaluates `unknown` and blocks.
