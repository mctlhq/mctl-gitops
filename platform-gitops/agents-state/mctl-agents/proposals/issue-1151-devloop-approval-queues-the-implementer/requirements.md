# DevLoop dependency gate: approved does not mean ready to implement

## Context

An approved DevLoop proposal goes from the approve flip to the implementer with
nothing reading what the proposal says about start order
(`DevLoopWorkflow.run` in `orchestrator/temporal/workflows/dev_loop.py`: flip ->
`_end_canonical_execution` -> implementer resolve -> resume re-approval gate ->
`_implement`).

Record of 2026-11-29: the `tasks.md` of mctl-telegram proposal `issue-1446-...`
carried the line `Gate: do not start until #1566 has merged, ...`. It was
approved at about 22:14Z together with #1566 and an implementer run was queued
while #1566 was unmerged. The #1446 record shows the implementer then declined
with no commits (`refused-blocked`, comment of 2026-11-29T23:08Z) and the
proposal went to `needs-triage`. A model noticing the sentence was the only
automated stop; #1151 also reports a manual draft plus `steward:escalated`.

The gate is a deterministic check between grant consumption and implementer
dispatch, with the same check on the paths that reach the implementer without
that loop gate.

## Amendment of 2026-12-01

- The first approved version put the whole gate in one implementer run. That run
  declined as `refused-blocked` (a serial-order rule named unfinished
  predecessors). A sibling run (#1153) declined as `refused-scope`.
- Owner decision (2026-12-01), recorded with the regression scenario A -> B -> C
  in https://github.com/mctlhq/mctl-agents/issues/1151#issuecomment-7308408550:
  before a dependent step is dispatched, the prerequisite merge SHA, the re-pin,
  an independent review of the re-pinned proposal and a fresh content-bound
  approval are all checked. The canonical dependency contract is a structured
  declaration in the proposal. Free text in an issue is not.
- The work is re-cut into sequential slices (design.md, "Slices"). This proposal
  is the parent design only and is not implemented. Every slice, S1a included,
  gets its own child issue of #1151, its own proposal and its own approval, as
  #1160 does under #1153. Every criterion below names the slice that delivers it;
  a criterion is in force only when its slice has merged and is released.
- Owner decision 20 (2026-12-01): **strict**. A prerequisite in another
  repository than the proposal's, without a verifiable multi-repository pin, stays
  blocked. This design defines no such pin, so no declaration with a
  cross-repository prerequisite can become ready ("Cross-repository
  prerequisites"). The requirements on the prerequisite merge SHA, the re-pin, the
  independent review and the fresh content-bound approval are not relaxed for it
  or for anything else.
- This amendment approves nothing, changes no status and starts no execution.

## User stories

- AS a platform owner I WANT to approve a proposal now and have it run only
  after its declared prerequisite PR merges.
- AS a platform owner I WANT anything not observed as satisfied to block.
- AS a platform owner I WANT an approval never to be reused for changed content.
- AS a platform owner I WANT a prerequisite whose pin cannot be verified to keep
  its step blocked, never to be accepted on a weaker proof.
- AS a platform owner I WANT a dependent step to run only on a proposal that is
  pinned to its prerequisites, independently reviewed and then approved.
- AS an operator I WANT every way out of the gate to name a supported recovery.

## Acceptance criteria (EARS)

"Gate line" means a sentence or list item in `tasks.md`, outside code fences and
inline code, containing `do not start until|before`, `don't start until|before`
or `must not start until|before` (any case, emphasis markers ignored), followed
by at least one issue or PR reference other than the proposal's own issue, in the
same sentence, or, when that sentence has none, later in the same paragraph or
list item.

Declaration (S1a; the publish-time warning is S1e)

- THE SYSTEM SHALL read prerequisites and the pin only from one fenced `yaml`
  block under a `## Prerequisites` heading in the proposal's `tasks.md`. It SHALL
  never read them from an issue, a comment, a PR body or any other free text.
- The block holds `prerequisites:`, a list of 0 to 10 distinct entries, each
  `pr: mctlhq/<repo>#<number>` with an optional `merge_sha` (40 lowercase hex),
  and an optional `base:` mapping with exactly `repo: mctlhq/<repo>` and `sha`
  (40 lowercase hex). An empty list is valid only with `base`. The only required
  prerequisite state is "merged".
- A valid block that lacks `base`, or has an entry without `merge_sha`, is
  `declared` and not pinned. It is not `invalid`: a prerequisite may be unmerged
  when the proposal is written.
- No key switches a check off. Every declared block requires all checks.
- IF any of these hold THEN THE SYSTEM SHALL report the declaration `invalid`,
  never `none`:
  - more than one `## Prerequisites` heading, or its block is missing,
    unterminated, not valid YAML, empty, or has any other key (including `kind`,
    `repin`, `pinned_merge_sha`, `issue`), value type or owner, a malformed SHA,
    an empty list without `base`, a `base.repo` that is not the repository of the
    proposal's service, a repeated entry, or a repeated mapping key at any level;
  - another heading (ATX or setext, numbering and emphasis stripped) that starts
    with "prerequisite", or that contains it and has a fenced block or a `pr:`
    line in its section;
  - outside the canonical block, fenced or not, a line starting (after an
    optional list dash) with the key `prerequisites:`, or a list line with the key
    `pr:` and the value `<owner>/<repo>#<number>`; key and value count whether
    unquoted, single-quoted or double-quoted.
- WHEN none of these hold, there is no canonical section and there is no gate
  line THE SYSTEM SHALL treat the proposal as declaring none.
- IF a gate line names a reference that is not a declared `pr:` entry THEN THE
  SYSTEM SHALL report the declaration `invalid` (`undeclared-gate`).
- (S1e) WHEN the investigator publishes a proposal with an `invalid` declaration
  THE SYSTEM SHALL state the reason and the blocking effect in the investigate
  log and in the proposal comment on the issue, before any decision.
- (later change, not S1e) THE investigator prompt SHALL give the block format
  only through a separate change, proposed once open owner decision 15 is resolved
  so that a declared proposal can become ready.

Checks (verdicts S1b; observation S1c and S1r)

Each check answers `satisfied`, `unmet` or `unknown`, with a structured record.
`unmet` means observed and not fulfilled. `unknown` means not observed. If any
check is `unknown` the overall answer is `unknown`; both block. The records are
the report fields below, carried in workflow history, in the `dependency_state`
query and in the pod log.

| Check | Declaration or record | Only trusted source | Slice |
| --- | --- | --- | --- |
| merge | entry `pr`; record: observed `merge_commit_sha`, base branch | GitHub pull request read | S1b, S1c |
| re-pin | `merge_sha`, `base`; record: compare status per SHA | GitHub pull request, repository and compare reads | S1b, S1c |
| independent review | none in the proposal; record: `rr_`, `rc_`, verdict, content digest | mctl-api review gate (ADR 025) | S1b, S1r |
| fresh approval | record: `aar_`, content digest, grant `decided_at` | the grant read from mctl-api, checked by `approval_evidence.verify_execution_grant` against the computed digest; the grant the loop spent | S1c, S1d, S1f1 |

- Merge. THE SYSTEM SHALL report an entry `satisfied` only when GitHub answers
  200 with `merged: true`, a 40-hex `merge_commit_sha` and a base branch equal to
  the repository's default branch. An observed open, closed-unmerged or
  non-default-base PR is `unmet`, and the record says which of the three it is. Every other answer (403, 404, 5xx, timeout,
  non-JSON, missing field) is `unknown`.
- Re-pin. THE SYSTEM SHALL report it `satisfied` only when `base` is present,
  every entry has a `merge_sha` equal to the observed one, `base.sha` is observed
  contained in the default branch of `base.repo`, every `merge_sha` is observed
  contained in the default branch of its own repository, and every `merge_sha` of
  a prerequisite in `base.repo` is observed contained in `base.sha`. "X is
  contained in Y" means `GET /repos/{repo}/compare/X...Y` answers `identical` or
  `ahead`; X is always the commit being proved, Y the commit or default branch
  that must hold it. `behind`, `diverged`, a missing pin or a different SHA is
  `unmet`. Any other answer is `unknown`. When one declaration has several
  results, any unreadable answer makes the check `unknown`; otherwise any observed
  violation makes it `unmet`; otherwise a cross-repository entry makes it
  `unknown` (next section); only otherwise is it `satisfied`.

Cross-repository prerequisites (owner decision 20, strict; parser S1a, verdict
S1b, observation S1c, pod S1d, loop S1f1 and S1f2)

A prerequisite is cross-repository when the repository of its `pr` is not the
repository of the proposal's service (the only value `base.repo` may take). A
verifiable multi-repository pin would let a trusted read prove that the pinned
base the step is built on holds that prerequisite's merge SHA. The block pins one
repository, and a comparison inside one repository cannot prove anything about a
commit of another. This design defines no other pin, so every cross-repository
prerequisite is without a verifiable one.

- (S1a) THE SYSTEM SHALL keep a well-formed cross-repository entry `declared`, not
  `invalid` and never `none`, and SHALL mark it cross-repository.
- (S1b) WHILE a declaration holds a cross-repository entry THE SYSTEM SHALL NOT
  report the re-pin check `satisfied`. When everything that can be observed for
  every entry is fulfilled, the check is `unknown` with reason
  `cross-repo-pin-unverifiable`, naming each cross-repository entry.
- (S1b) THE SYSTEM SHALL NOT accept equality of `merge_sha` with the observed
  value, containment in the prerequisite's own default branch, a merged state, an
  independent review, an approval, or all of them together, in place of the
  missing pin.
- (S1b) THE SYSTEM SHALL apply every other requirement to a cross-repository entry
  unchanged: an observed missing or different `merge_sha`, a `merge_sha` not
  contained in its own default branch, or a missing `base` stays `unmet`; a failed
  read stays `unknown`; the merge, review and approval checks are evaluated as for
  any entry.
- (S1c, S1d) THE activity and the pod SHALL return the same blocked answer for the
  same declaration. (S1f1) The single evaluation ends `dependency_not_ready` and
  submits nothing, naming the reason. (S1f2) The loop waits and submits nothing;
  it ends only by the endings listed below for observed facts, by `abandon` or at
  the 14 day expiry. Waiting, merging or re-pinning cannot make the check
  `satisfied`, and (S1g) the first-wait comment says so.
- THE SYSTEM SHALL offer no key, flag, status field, environment variable,
  operator override or recovery path that turns this answer into `satisfied`.
  Only a later reviewed amendment of this design that defines a verifiable
  multi-repository pin, delivered through its own child issue, proposal and
  approval, can change it.
- Removing or rewriting a real cross-repository prerequisite so that the gate
  passes is not a supported recovery. Gate lines that name an undeclared reference
  stay `invalid`; other omissions are not detected (design.md, "residual gaps"),
  and the review and the decision are where they are caught.

Review and approval checks

- Review. THE SYSTEM SHALL report it `satisfied` only when mctl-api answers 200
  with a complete pool for the proposal subject built from the same files it
  checked (`service`, `slug`, `gitops_commit`, content digest), with
  `required_assurance=independent`; the server verdict and a local
  `evaluate_review_gate` over the returned documents are both `satisfied`; and the
  local gate is also `satisfied` over the receipts created strictly before the
  decision time of the approval grant, truncated to whole seconds. An observed
  `missing`, `stale`, `changes_requested`, `needs_human`, `advisory_only` or
  `not_independent`, or a review that exists only from the decision time on, is
  `unmet`. A non-200 answer, an incomplete or malformed body, a verdict mismatch,
  `unknown`, `unobservable` or an unreadable time is `unknown`. A PASS counts
  also when its request is reported closed (`request_closed`).
- Review, decision time. It is `decided_at` of the grant named by
  `approval.approval_ref`, read from mctl-api by the activity and by the pod, and
  accepted only when that grant passes
  `approval_evidence.verify_execution_grant` (kind, human decider, target,
  artifact hash, spent state) and, in a canonical loop, is the grant the loop
  spent. A missing, unreadable or unparseable `decided_at` or grant is `unknown`.
  `approval.approved_at` and every other `.status.yaml` time SHALL NOT be used.
- Review, other requests. The check is also not `satisfied` when the pool holds,
  for the same subject binding and under any request, a receipt with assurance
  `independent` whose outcome is not `PASS`, whatever its time: `unknown` if such
  outcomes are all `UNOBSERVABLE`, else `unmet`. This version has no
  supersession, so only a content change clears it (open owner decision 21).
- Review, authoring binding. (S1r) THE SYSTEM SHALL answer `satisfied` only when
  the gate response carries a server attestation that the selected request's
  authoring execution is bound by server-side records to the reviewed content
  digest. An absent, unreadable or unrecognised attestation is `unknown`. S1r is not
  proposed before mctl-api defines that field and the owner has answered open
  decision 23 (design.md).
- Review, credential. THE SYSTEM SHALL read the review gate only with a
  read-only credential limited to the review gate and the grant read: never an
  admin one, never able to write evidence, review requests or receipts, held by
  the orchestrator process only and never exposed to the model or its
  subprocesses. S1r SHALL NOT ship with a broader one.
- THE SYSTEM SHALL NOT accept as review evidence anything an agent or a PR author
  can write: proposal text, `.status.yaml` fields, issue or PR comments and
  bodies, GitHub reviews, labels, check results, commit messages, activity
  parameters or environment variables.
- Fresh approval. THE SYSTEM SHALL require for a declared proposal an
  `approval.approval_ref` and an `approval.content_digest` equal to the computed
  digest, the same digest the grant was decided for. A re-pin changes the digest,
  so no earlier grant or receipt applies to the new content.
- (S1c) Until S1r exists the review check SHALL answer `unknown`, so no declared
  proposal is dispatched. There is no override flag.

Gate between approve and implement (S1f1: single evaluation; S1f2: waiting;
S1g: query and comments)

- (S1f1) WHEN the approve flip has succeeded, and after any resume re-approval,
  THE SYSTEM SHALL evaluate the proposal before the implementer is submitted.
- (S1f1) THE SYSTEM SHALL submit the implementer only when, in one evaluation: the
  proposal status is `accepted`; the digest of the proposal files equals the
  recorded `approval.content_digest` and, for a canonical loop, the digest the
  consumed grant was bound to; the declaration is `none`, or is valid and all four
  checks are `satisfied`; the source issue is observed open; and the loop is
  approved at that moment by `_is_approved()`.
- (S1f1, S1f2) Every approval test of the gate, the wait predicate included, SHALL
  be `_is_approved()`, never the `_approved` flag. WHILE a resume has cleared a
  canonical loop's approval THE SYSTEM SHALL count only the decision on the grant
  requested for the current attempt; a bare `approve` signal, an approver string
  or a redelivered or other `approval_ref` SHALL NOT permit a submit.
- (S1f1, S1f2) THE SYSTEM SHALL await no activity between the last approval check and the
  implementer submit; after a wait it SHALL resolve the implementer release
  before that last evaluation, and SHALL submit and record the execution with
  that release.
- (S1f1) IF the single evaluation is not ready THEN THE SYSTEM SHALL submit
  nothing and end with outcome `dependency_not_ready`, naming each check and its
  answer. An invalid declaration ends `dependency_declaration_invalid`.
- (S1f2) IF the proposal files or status cannot be read, including a failure of
  the first evaluation, THEN THE SYSTEM SHALL block and keep waiting; it SHALL
  NOT fail the loop and SHALL NOT read the failure as "no prerequisites".
- (S1f2) WHILE a check is `unknown`, a declared prerequisite is observed
  unmerged, or the files, status or source issue are unreadable, THE SYSTEM SHALL
  stay in `waiting_for_dependency`, re-evaluate after 5 minutes, doubling to a 1
  hour cap and honour `abandon`.
- (S1f2) IF the merge and re-pin checks are both observed, every prerequisite is
  merged and the re-pin is `unmet` THEN THE SYSTEM SHALL end at once with outcome
  `dependency_repin_required`, whatever the review check answers, because only a
  content change can fix it.
- (S1f2) IF the merge check is observed and a prerequisite is closed unmerged or
  was merged into a non-default branch THEN THE SYSTEM SHALL end at once with
  outcome `dependency_repin_required`, naming it, because waiting is not expected
  to help.
- (S1f2) IF merge and re-pin are `satisfied` and review is `unmet` THEN THE
  SYSTEM SHALL end at once with outcome `dependency_review_unsatisfied`, because a
  receipt created now is later than the decision. This ending is unreachable
  before S1r, where review is always `unknown`.
- (S1g) THE SYSTEM SHALL expose, through a `dependency_state` query updated on
  every evaluation and before every exit, a state (`not_evaluated`,
  `waiting_for_dependency`, `ready`, `ended`), the ending outcome or reason, each
  check with its answer and record, since and last-checked.
- (S1f1) WHEN a resume clears the approval during the wait or during any gate activity
  THE SYSTEM SHALL require the existing re-approval before any submit.
- (S1f1) IF that re-approval ends the loop for any reason other than an operator abandon
  THEN THE SYSTEM SHALL end with outcome `dependency_reapproval_ended`, keeping
  the original reason in `ended`.
- (S1f1) IF the source issue is observed closed THEN THE SYSTEM SHALL end the loop with
  the existing `source issue closed (<reason>)` result and submit nothing. This
  ending is not restartable by `start`, as today.
- (S1f2) IF the status or digest condition fails in two consecutive evaluations
  THEN THE SYSTEM SHALL end the loop with outcome `dependency_proposal_changed`.
- (S1f1) IF the approved content has an `invalid` declaration THEN THE SYSTEM SHALL end
  the loop at once with outcome `dependency_declaration_invalid`, because only a
  content change can fix it.
- (S1f2) IF the wait reaches 14 days THEN THE SYSTEM SHALL end the loop with
  outcome `dependency_wait_expired`.
- (S1f1, S1f2) Each `dependency_*` ending SHALL be a completed run with `implement` null and
  `ended` starting `abandoned: dependency gate: `, so the existing CLI and
  mctl-api restart rules accept it.
- (S1g) WHEN the loop first waits, and on each `dependency_*` ending, THE SYSTEM
  SHALL post a best-effort issue comment naming the checks, refs or reason and the
  recovery. A single `changed` observation posts nothing.

Paths outside the loop gate (pod S1d and S1r; sweep S1e)

- (S1d, S1r) WHEN `run_implementer._implement_one` is about to run a new
  implementation (no existing result to adopt) for an accepted proposal that is
  not ready by the same four checks THE SYSTEM SHALL refuse before any claim or
  model call, write nothing to `.status.yaml`, and, if nothing else in the batch
  succeeded, exit non-zero so no run records it as success. Adopting or finishing
  an existing result is not gated.
- (S1e) WHEN the implement sweep finds a stranded proposal whose `tasks.md`
  declares a prerequisites block (valid, even if satisfied), is `invalid`, or
  cannot be read THE SYSTEM SHALL NOT submit it, SHALL log the reason, and SHALL
  continue with the other candidates. The sweep result SHALL count those held.
- (S1e) THE sweep SHALL NOT submit a proposal that has a DevLoop workflow id,
  whatever it declares, unless its latest run is observed either `Completed` with
  a readable result that records an implement step and whose `ended` does not
  start `abandoned: `, or `Failed` with error type `ImplementationNotStarted`,
  `ImplementationFailed` or `ImplementationFinalizationFailed`, which a loop
  raises only after its approval gates. Every other latest run (including every
  `dependency_*` ending, an operator abandon and an ended re-approval), a run that
  cannot be read or is not found, is held and counted (open owner decision 22). A
  live run is not submitted. An abandon signalled while a failing implement runs
  ends the run `Failed` with one of these types and is retried, as today.

Release

- (S1d, S1e, S1f1) THE loop gate SHALL be released to the worker only after the
  implement CWFT default image contains S1d, delivered by a reviewed gitops
  change, and with S1e in the worker release. Recovery A does not apply before
  that.
- (S1f1, S1f2) S1f1 and S1f2 SHALL ship in the same release, so no release is cut
  from main between the two merges.
- (S1d) Once the implement CWFT default image contains S1d THE operator SHALL NOT
  move it, or the registry-pinned implementer image, to an image without S1d
  unless the rollback precondition holds, whether or not the loop gate is live or
  was ever released.

Rollback (S1d, S1e; operator-enforced)

A `dependency_*` ending or a pod refusal can leave a proposal `accepted`, with a
spent grant, no PR and no blocked marker. Without S1d or S1e, the older sweep or a
manual trigger can run it, cross-repository prerequisites included.

- (S1d, S1e) BEFORE S1d is removed from any implementer image in use, or S1e from
  the worker, THE operator SHALL move every `accepted` proposal whose `tasks.md`
  has a `declared` or `invalid` block, or cannot be read, back to `proposed` by a
  reviewed and merged gitops change that removes `approval`, `attempt` and
  `blocked`, and SHALL observe that none is left and that no implement run for one
  is queued or running.
- (S1d, S1e) IF that cannot be observed for every `accepted` proposal THEN the
  downgrade SHALL NOT be made.
- (S1d, S1e) WHILE S1d or S1e is removed THE operator SHALL NOT approve such a
  proposal or set it to `accepted`, and SHALL abandon any DevLoop waiting for a
  decision on one.

Compatibility

- (S1f1, S1f2) THE SYSTEM SHALL leave unchanged the command stream of any history
  recorded past an insertion point without the corresponding new patch marker.
- (S1e) IF the sweep change adds or reorders a command of
  `ImplementSweepWorkflow` THEN it SHALL be behind a patch marker, so a tick in
  flight at rollout replays unchanged.
- (S1f1) A proposal declaring none SHALL proceed on the first successful
  evaluation, with none of the pin or review checks.

Slice dependencies and gates (S1a, S1b, S1c)

Until the loop gate is released these are enforced by the operator, by not opening
or not approving the next step (design.md, "Gates of S1a, S1b and S1c").

- THE operator SHALL treat S1b as dependent on S1a, and S1c as dependent on S1b;
  S1a depends on no other slice.
- THE child proposal of S1b or S1c SHALL be investigated only after the pull
  request of its prerequisite slice is merged to the default branch of
  `mctlhq/mctl-agents`, against a base that contains that merge commit, and SHALL
  name the merge SHA and the base.
- THE child proposal of each of S1a, S1b and S1c SHALL get an independent review of
  its content and then its own content-bound approval before any implementer run.
  No approval of this parent design or of an earlier slice is reused; changed
  content needs a new review and a new decision.
- IF any of these cannot be observed THEN the step SHALL NOT be approved.

## Acceptance matrix (issue #1151)

Rows marked "owner 12-01" come from the owner decision of 2026-12-01.

| Item | Where |
| --- | --- |
| Expected 1, machine-readable list written by the investigator | parser S1a (T1); warning S1e (T11); the investigator writing the block is a later change gated on decision 15; `pr` entries merged only; issue refs deferred to S3 |
| Expected 1, re-pin flag | replaced by owner 12-01: no flag, a re-pin is mandatory for every declared block (`repin` stays `invalid`, T1) |
| Expected 1, free-text gate without counterpart is an error | gate lines in `tasks.md`: S1a (T2), shown at publish S1e (T11); other wording not detected |
| Expected 2, a gate whose prerequisite has no PR yet | not parked: ends `dependency_declaration_invalid` unless amended before deciding (T6); S3 |
| Expected 2, gate after grant consumption, parked, not a failure | typed ending S1f1, parked wait S1f2 (T4) |
| Expected 3, fail-closed read | S1b, S1c, S1f1, S1f2 (T3, T5, T12, T13) |
| Expected 4, re-check on merge | S1f2 by polling (T4); event trigger deferred to S4 |
| Expected 4, changed content needs fresh approval | old grant refused, operator recovery: S1d, S1f1 (T6, T7, T9); automated path deferred to S2 |
| Expected 5, decide page shows state | deferred to S5; S1g gives query and issue comments (T4), S1e the publish warning (T11) |
| Test: unmerged prerequisite, grant consumed, nothing queued | S1f1 (T4, T14) |
| Test: read failure blocks, red without the check | S1b, S1c, S1f1, S1f2 (T3, T5, T12) |
| Test: merge, content unchanged, proceeds once | superseded by owner 12-01 for a merge observed after approval: the pin changes content, so the loop ends `dependency_repin_required` (T4). "Proceeds once, content unchanged" remains for a check that was `unknown` and clears (T4, T5). Open owner decision 10 |
| Test: re-pin changes content, fresh approval, old grant refused | refusal S1d, S1f1 (T6, T9); restart eligibility S1f1 (T6); authoring path for a re-pin deferred to S2 |
| Test: free-text gate flagged at proposal time | S1e (T11) |
| Brief: bounded waiting; replay safety | S1f2 (T6); S1f1, S1f2 (T8) |
| Brief: re-check triggers | polling S1f2; signal deferred to S4 |
| Brief: text-only HOLD gates (no reference) | not covered; open owner decision 4 |
| owner 12-01: merged to default branch, identified by merge commit SHA | S1a, S1b, S1c (T1, T12, T13, T14) |
| owner 12-01: re-pinned to a base containing those SHAs | S1a, S1b, S1c (T12, T13, T14); verifiable only for a prerequisite in the repository of the proposal; any other stays blocked (next row) |
| owner 12-01, decision 20 (strict): a cross-repository prerequisite without a verifiable multi-repository pin stays blocked | S1a, S1b, S1c, S1d, S1f1, S1f2 (T1, T4, T9, T12, T13, T14) |
| owner 12-01: step A re-pinned to "current main" | partly: the base must be on the default branch; how recent is open owner decision 11 |
| owner 12-01: C needs both A and B | each step lists every prerequisite itself (T14); no transitive inference |
| owner 12-01: independent review of the re-pinned proposal, before approval | verdict S1b, reader S1r, cutoff at the grant decision (T12, T15); a live positive needs external prerequisites P1 to P3 (design.md), including the authoring-binding attestation; until then blocked |
| owner 12-01: fresh approval, no earlier grant reused | S1c, S1d, S1f1 (T6, T9, T14); reuse of the grant for identical content in recovery A is open owner decision 12 |
| owner 12-01: structured declaration canonical, issue text not | S1a, S1f1 (T1, T14) |
| owner 12-01: slices S1a, S1b, S1c in order, each with its own review and approval | operator-enforced ("Slice dependencies and gates"); design.md, "Gates of S1a, S1b and S1c" |
| owner 12-01: sweep and direct paths do not bypass | S1d, S1e and the release condition (T9, T10); on downgrade the rollback precondition, operator-enforced |
| owner 12-01: a step that carries no block | not enforced; open owner decision 13 |

## Out of scope

- Auto-approval, automatic re-approval or re-pin, a second DevLoop or approval
  framework, any change to grant binding, `PROPOSAL_DIGEST_FILES`,
  `.status.yaml` schema or the review receipt contract.
- Producing review receipts (#986), their live acceptance (#905) and any use of
  the receipt gate for merging.
- Ordering inside one proposal (#997) and the cross-repo closeout chain (#994).
- A multi-repository pin (its format and its verification). Until one exists,
  cross-repository prerequisites stay blocked.
- Gating the review-feedback path, which works on an existing PR.
