# Design: issue-1151-devloop-approval-queues-the-implementer

## Basis and dependencies

- Audited code: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`, still
  `origin/main` at this amendment (2026-12-01). mctl-api: `bd3dd7e`. gitops CWFTs
  and corpus measurement: `3f91d0abf`; proposals and the review switch re-read at
  `a5f1ac5cf`.
- State read on 2026-12-01: PR #1157 (#1154) open draft; #1153 proposal
  `needs-triage` (`refused-scope`), its slice A re-cut as #1160 (PR #1162 open
  draft); PR #990 (#986) open; #905 open; this proposal `needs-triage`
  (`refused-blocked`) and its DevLoop run `Completed`. Each implementer re-reads
  shared files on current main.
- ADRs that apply: 006 (DevLoop stages), 007 (release pin used by the
  implementer resolve), 010 (claims: the new pod refusal is before any claim),
  `011-execution-identity-contract` (the loop's `we_` has ended at the gate; no
  new one is minted), `011-work-item-resume-contract` (a resume clears approval;
  the gate honours it), 021 (a refused run is not an attempt and seals no
  completion record), 025 (independent review receipts: this gate is a new
  consumer of that gate, which ADR 025 says needs a separately approved slice;
  S1r is that slice). `011-execution-budget-contract`: no overlap.
- Not changed: `orchestrator/implementation_completion.py`,
  `orchestrator/review_receipts.py`, shepherd merge gating, the decision logic of
  `approval_evidence.verify_execution_grant`. S1c adds `decided_at` parsing to
  `action_approvals.ApprovalRecord` (mctl-api already returns it).
- The approve CWFT writes `approval.approved_at` when the flip runs, not when the
  human decided, so it is not the review cutoff.

### Dependencies on sibling work

Every slice is a separate proposal. One with a dependency is investigated or
approved only after that dependency is merged. Until this gate exists the operator enforces
that by not approving it. No slice carries a serial-order sentence about work it
does not need.

| Slice | #1154 | #1153 | Other |
| --- | --- | --- | --- |
| S1a | none | none (no task items parsed, no status block) | none |
| S1b | none | none (as S1a) | S1a |
| S1c | none | none | S1b |
| S1d | none | coordination: its later slices edit `run_implementer.py` (`ImplementResult`, `_batch_outcome`, `_implement_one`, `main`). S1d is approved after they merge, or the owner reorders (decision 14) | S1b |
| S1e | none | none | S1a |
| S1f1 | required: merged (`dev_loop.py`, replay fakes and fixtures, `_await_reapproval`) | none | S1c, S1d, S1e |
| S1f2, S1g | required (through S1f1) | none | S1f1 |
| S1r | none | as S1d for the pod part | S1c, S1d; mctl-api attestation field (P2), in another repository (decision 23); external P1 to P3 for a live positive |

- #1154's refresh Update answers `not_parked` during the dependency wait;
  unchanged here.
- #1153 adds exits 55 and 56 on the review-feedback path. This gate adds none and
  reuses 45 on the batch path. Existing codes end at 54, so there is no collision.
- #1150: no code dependency. Rollout shares its registry publication constraint.

| In flight | Coordination |
| --- | --- |
| #997 | Use its planned `read_proposal_content(service, slug) -> (files, digest, commit)` name and wrapper; whoever lands second reuses it. Its `[gate:]` task tags and `blocked_dependency` verdict stay advisory/pre-approval and are not read here. |
| #1135 (merged, unreleased) | Typed model refusal; the new pre-model refusal does not use it. |
| #905 / #986 (PR #990) | Owners of the receipt contract and the producer. This gate only reads. |
| #990 | `publish_agent_release.py`, `release-please.yml`: no file overlap. |
| #992 (draft) | `dev_loop.py`, replay fixtures: later PR rebases. |
| #1027 (draft) | `run_implementer.py`: later PR rebases. |
| #994, #679, #156, #1132, #1007, mctlhq/.github#421, #424, #437 | Not read. No overlap claimed. No new epic. |

## Current state (relevant facts)

Review receipts (read for this amendment):

- mctl-agents has the pure contract (`orchestrator/review_receipts.py`, ADR 025,
  status proposed). `evaluate_review_gate` is keyword-only, binds a proposal
  receipt to `service`, `slug` and content digest, and nothing consumes it.
- mctl-api `bd3dd7e` stores receipts and serves `GET /api/v1/review-gate`
  (admin-only; answers `verdict`, `live_subject`, `request`, `request_closed`,
  `pool`, `pool_count`, `complete`; a pool is complete or the call fails).
- A manual receipt is always `advisory`. An independent receipt needs a
  worker-mode request with an authoring execution that has server-written
  provenance, and a separate eligible reviewer execution.
- The worker receipt route answers 501 unless `REVIEW_WORKER_INGEST_ENABLED` is
  true. On gitops `a5f1ac5cf` that name appears only in proposal text. The
  producer (PR #990) is not merged. So no independent receipt is expected to be
  obtainable today (live service state not checked).

Gate and implementer facts:

- The content digest covers `PROPOSAL_DIGEST_FILES` including `tasks.md`, not
  `.status.yaml`. `read_proposal_content_digest` reads at one commit and raises
  on any unclean read.
- A canonical loop's approval digest `self._approval_digest` is overwritten when
  a resume asks a new grant (`_request_canonical_approval`).
- The `approve` signal handler sets `self._approved` on every signal: bare, an
  approver string, or any `approval_ref`. A canonical loop's authority is
  `_is_approved()`, which also needs `_approval_ref`, set only for the grant the
  loop requested for its current attempt. After a transition, a redelivery of the
  earlier grant leaves `_approved` true and `_approval_ref` empty.
- `workflow.patched` answers True the first time live execution reaches it, so a
  loop parked at approval when the new worker deploys gets the gate.
- `restart_if_restartable` (CLI `start`) restarts a Completed run with
  `implement` null and an `ended` in `RESTARTABLE_ENDED_PREFIXES`; mctl-api
  `restartIfAbandoned` accepts only `abandoned: `.
- The investigator rewrites a `proposed` proposal and refuses an `accepted` one.
- `run_implementer` writes a durable blocked marker on a digest mismatch; a
  batch-mode skip exits 0; exit 45 (`EXIT_BLOCKED_ONLY`) makes the implement
  CWFT skip the second-account fallback and fail in `assert-attempt`.
- `implement_sweep` submits `{service, slug}` only: CWFT default image, no merge
  watch.
- Corpus measurement (gitops `3f91d0abf`, 1391 `tasks.md`, approximate script):
  with the rules of section 1, no line is a stray `prerequisites:` or `- pr:`
  line; one heading contains "prerequisite" (mctl-api #1162, "Deployment and
  rollback prerequisites", no fence or `pr:` line, so unaffected); the gate
  phrases occur in 3 files, 2 with references (mctl-agents #519, status merged;
  mctl-gitops #2289, status needs-triage, where the reference is not a start gate
  for itself).

## Proposed solution

### 1. `orchestrator/proposal_dependencies.py` (new, pure)

### Declaration format

````markdown
## Prerequisites

```yaml
prerequisites:
  - pr: mctlhq/mctl-telegram#1570
    merge_sha: 0000000000000000000000000000000000000001
base:
  repo: mctlhq/mctl-telegram
  sha: 0000000000000000000000000000000000000002
```
````

The SHAs above are placeholders. A first step of a chain has `prerequisites: []`
and a `base`. The block is part of `tasks.md`, so it is inside the content digest:
adding or changing a pin supersedes grants and makes earlier receipts `stale`. The
declaration only demands checks. Nothing written in it can satisfy one: each is
compared with an outside observation.

- `assess(tasks_md: str | None, service: str, slug: str) -> Declaration` with
  `state: none | declared | invalid`, `prerequisites`, `reason`. `None` means
  observed absent (`none`).
- Parsing is fence-aware. The canonical section is the one heading
  `## Prerequisites`, up to the next level 1 or 2 heading, holding exactly one
  fenced `yaml` block and no other text. The loader is a `SafeLoader` subclass
  that rejects a repeated mapping key at every level (`yaml.safe_load` keeps the
  last one silently). Exact keys as in requirements.md, `str` values only; `pr`
  matches `mctlhq/<repo>#<positive int>`, SHAs match 40 lowercase hex.
  `base.repo` must equal `mctlhq/<service>`, resolved the same way the workflow
  resolves the target repository; S1a re-reads that mapping and does not add a
  second one.
- `Declaration.pinned` is True only when `base` is present and every entry has a
  `merge_sha`. It says the block is filled in, never that the pin is verified.
- Each `Prerequisite` carries `cross_repo`, True when its repository is not the one
  `base.repo` must equal, so later code needs no second mapping. A cross-repository
  entry is valid syntax and stays `declared` (requirements.md, "Cross-repository
  prerequisites").
- Stray declarations give `invalid`, so a written declaration cannot read as
  `none`: a second canonical heading; any other ATX or setext heading that, with
  leading numbering and emphasis stripped, starts with "prerequisite", or
  contains it and has a fence or `pr:` line in its section; any line outside the
  canonical block, fenced or not, matching
  `^\s*(-\s*)?["']?prerequisites["']?\s*:` or
  `^\s*-\s*["']?pr["']?\s*:\s*["']?[^\s"']+/[^\s"']+#\d+`; an unterminated fence in a
  file containing such a heading or line. The corpus measurement above used the
  unquoted forms only.
- Gate-line check, inside `assess` so every caller gets it: strip fenced blocks,
  inline code and emphasis markers around words; a unit is a paragraph or list
  item with wrapped lines joined (blockquote markers removed, content kept). Take
  references after the phrase up to `.` or `;` followed by space or end; if that
  part has none (as after "e.g. "), take them from the rest of the unit.
  References: `#N` (own repo), `repo#N` (`mctlhq/repo`), `owner/repo#N`, GitHub
  issue or pull URLs. The own issue (`issue-<N>-` in the slug, matched only in the proposal's own
  repository, including bare `#<N>`) is ignored; the same number in another
  repository is not. An
  undeclared one gives `invalid`, `undeclared-gate`, naming it.
- Verdict functions (S1b), pure, shared by activity and pod, each returning
  `satisfied | unmet | unknown` plus a record:
  - `evaluate_pr(status_code, payload)`: the merge check; the record
    distinguishes open, closed unmerged and merged into a non-default branch.
  - `evaluate_containment(status_code, payload)`: the answer of `compare/X...Y`,
    X the commit being proved, Y what must hold it.
  - `evaluate_pin(declaration, pr_records, containment_records)`. Order: any
    unreadable input gives `unknown`; else any observed violation (missing `base`
    or `merge_sha`, different SHA, not contained) gives `unmet`; else any
    `cross_repo` entry gives `unknown`, reason `cross-repo-pin-unverifiable`,
    naming the entries; else `satisfied`. So the strict rule only replaces a
    would-be `satisfied` and hides no observed violation. It takes no parameter
    that relaxes this.
  - `evaluate_review(status_code, payload, live, decided_at)`: validates the
    gate response, rebuilds `ReviewRequest` and `ReviewReceipt` with
    `from_dict`, requires the returned live binding to equal `live`, calls
    `review_receipts.evaluate_review_gate(required_assurance="independent")` over
    the full pool and again over receipts with `created_at` strictly before
    `decided_at` truncated to whole seconds (`created_at` has no fraction), and
    compares with the server verdict. Then, over the full pool and every request,
    it applies the non-PASS rule of requirements.md to `independent` receipts of
    the same binding (the gate itself reads only the newest request). A missing
    `decided_at`, or a receipt of this binding without a `created_at`, is
    `unknown`. It also takes the authoring-binding attestation as an input that
    defaults to absent: a result that would be `satisfied` without it is
    `unknown`. S1r maps the mctl-api field to that input. `request_closed` is not
    an input: a closed request's PASS counts. The assurance level is a constant,
    not an input.
  - `aggregate(checks)`: any `unknown` gives `unknown`, else any `unmet` gives
    `unmet`, else `satisfied`. A missing record for a declared check is
    `unknown`. `invalid` is never ready; `none` is ready.

An issue reference cannot be declared. At investigation time a prerequisite PR
often does not exist; the gate line is then reported invalid and the comment says
to amend it, before deciding, to name and declare the PR (the existing
approve-with-amendments flow supersedes the pending grant). Approved unamended,
the loop does not park: it ends `dependency_declaration_invalid` (owner decision
7). An invalid declaration introduced by a later amendment is reported nowhere
before the decision.

### 2. Activity `evaluate_prerequisites(service, slug, approved_digest, approved_ref)` (S1c, S1r)

New `activities/dependencies.py`, registered in `short_activities`.
`read_proposal_content_digest` becomes a wrapper over
`read_proposal_content -> (files, digest, commit)`. The activity reads the four
files and `.status.yaml` at that one commit, then returns
`DependencyReport(state, reason, checks, entries)`:

1. `changed` if status is not `accepted`, the recorded
   `approval.content_digest` is absent or differs from the computed digest, or
   `approved_digest` is non-empty and differs, or the declaration is `declared`
   and `approval.approval_ref` is absent, differs from a non-empty
   `approved_ref`, or names a grant that `verify_execution_grant` durably refuses.
2. else `invalid` from `assess`.
3. else, for `declared`: the grant read, one pull request read per entry, the
   repository reads for default branches, the compare reads of the re-pin check,
   and the review check. An unreadable grant or `decided_at` makes the review
   check `unknown`. Each exception is caught and recorded as
   `unknown` on its own check. `state` is `ready` or `blocked`.

For a `cross_repo` entry the activity still makes the pull request, default-branch
and own-default-branch containment reads and records them; it makes no comparison
across repositories, and `evaluate_pin` decides.

In S1c the review check is the constant `unknown` (`review-reader-absent`). S1r
replaces it with a read of the mctl-api review gate for the subject built by
`review_receipts.proposal_subject(service, slug, commit, files)`, evaluated by
`evaluate_review` with the grant's `decided_at`. The same reader is used by the
pod, with the credential rule of requirements.md.

A failed content or status read raises. Timeout 2 minutes,
`maximum_attempts=3`, so the failure reaches the workflow.

### 3. Workflow gate

S1f1 adds the block with one evaluation: `ready` submits, every other result ends
at once (`dependency_declaration_invalid` or `dependency_not_ready`), including an
`ActivityError` and an unreadable source issue. It includes the resume gate, the
issue check, the captured digest and the "no await before submit" rule. S1f2
replaces the immediate ending, behind a second patch marker
(`dependency-gate-wait`), with the loop below. S1g adds the query and comments.
The pseudocode is the S1f2 and S1g end state.

`DEPENDENCY_GATE_PATCH = "dependency-gate"`. Canonical loops capture
`approved_digest = self._approval_digest` and `approved_ref =
self._requested_ref` immediately before each `_delegated_approve` call
(non-canonical: both empty). A re-approval after the flip makes no
`_delegated_approve` call (`_await_canonical_reapproval` with `after_flip` only
asks for and awaits a grant), so both captured values stay those of the flip and
still match `.status.yaml` although the loop then holds a newer grant. They are
never re-captured from it. The block sits after the existing
post-flip resume gate and before `_gates_passed = True`.

`atomic_approve` in the guard below is not the canonical flag (`self._canonical`):
canonical and non-canonical loops both run the gate. It is False only when
replaying histories recorded before the `atomic-approve` patch, whose command
order must not change. Such a loop, if one still runs, keeps today's path, and the
pod refuses an unready proposal with exit 45, never as success.

```
if atomic_approve and slug and workflow.patched(DEPENDENCY_GATE_PATCH):
  waited = fresh = False
  loop:
    report = evaluate (ActivityError -> blocked, reason "unreadable")
    issue = _read_issue_state(issue)          # None means unreadable
    if abandoned: return the existing abandoned result
    if issue observed closed: return the existing "source issue closed" result
    if not self._is_approved():
        ended = the existing resume gate
        if ended: return ended if abandoned, else end(dependency_reapproval_ended)
        waited = True; fresh = False; continue
    if ready and issue observed open:
        if waited and not fresh:
            implementer_release = resolve the implementer release (required)
            overwrite agent_image and agent_version in implement_params
            fresh = True; continue
        state = ready
        break                                  # no await since the checks above
    if invalid: end(dependency_declaration_invalid)
    if changed twice in a row: end(dependency_proposal_changed)
    if now >= first_blocked + 14d: end(dependency_wait_expired)
    if report is blocked and the merge check is observed:
      if a prerequisite is closed unmerged or merged off the default branch:
        end(dependency_repin_required)
      if every prerequisite merged:
        if pin unmet: end(dependency_repin_required)        # review not consulted
        if pin satisfied and review unmet: end(dependency_review_unsatisfied)
    state = waiting_for_dependency
    if blocked (not a first changed): comment once
    wait_condition(abandoned or not self._is_approved(),
                   timeout=min(backoff, max(deadline - now, 1s)))
    waited = True; fresh = False
```

- Both approval tests of the block, the check before the nested resume gate and
  the wait predicate, call `self._is_approved()` (default `needs_grant=True`) and
  never read `self._approved`. In a canonical loop only the fresh grant of the
  current attempt passes; a bare, approver-string or redelivered signal after a
  resume does not, so the block cannot submit on the spent flip grant. In a
  non-canonical loop it equals `self._approved`, as today.
- `self._dependency_state` is assigned from the report right after every
  evaluation, so no exit leaves a stale value. `state` is `not_evaluated` (before
  the gate and for old histories), `waiting_for_dependency` (also while a first
  evaluation is not ready for any reason), `ready` (set before the break) or
  `ended` (set by every exit from the block, with the outcome or reason).
- The re-resolve assigns `implementer_release` as well as the two parameters:
  `_implement` passes it to `_record`, which would otherwise log the pre-wait
  version for a run of the new image.
- No await may separate the final checks from `_gates_passed = True`. Resolving
  after the checks would let a `resume` clear `_approved` unseen, which is why
  the release is resolved first and everything is then re-read.
- The nested resume gate can end with `re-approval wait expired`, `approval
  request unavailable: ...`, `approval request refused: ...` (not the
  restartable `approval refused: `) or `approval superseded too many times`. The
  gate rewrites each to `abandoned: dependency gate: re-approval ended:
  <reason>`, keeping `approve=`. The existing first call of that gate, outside
  the new block, is unchanged.
- `_read_issue_state` returns None on failure. Unlike the pre-flip admission,
  which proceeds, the gate stays blocked until the issue is observed open.
- One `changed` observation is retried after the backoff, because a read just
  after the flip may be behind. The existing first resolve and parameter
  construction stay where they are (moving them reorders commands).
- `_gates_passed` is still False in the block, so the existing resume contract
  applies. At most about 340 checks in 14 days, an estimated 6000 history events
  (not measured). Endings do not touch `_canonical_end_phase`.

### 4. Implementer (S1d, review part S1r)

In `_implement_one`, only on the path that would run a new implementation
(`existing.action == "none"`, after the grant re-use check, before the source
issue admission and any claim, so an existing branch or PR is still adopted):
`assess` the local `tasks.md` (the bytes whose digest was verified); for a
declared block read each PR, each default branch and each compare of the re-pin
check with `_github_json(["gh", "api", ...])` (any failure is `unknown`), run the
review check (constant `unknown` until S1r, which also takes `decided_at` from the
grant the pod verified; S1d needs no `decided_at`), and if not ready return `ImplementResult(dependency_blocked=<reason>, skipped_reason=...,
counts_toward_limit=False)`. No `_mark_blocked`. `_batch_outcome` counts it
separately; `main` exits `EXIT_BLOCKED_ONLY` (45) when any exists, nothing
succeeded and it is not a dry run (after the failed and rate-limit exits).
Unlike the durable-marker path this is every time, not only the first. The CWFT
message for 45 mentions a missing approval; the pod log gives the real reason
(wording fix is S6). A DevLoop that receives this ends `Failed`
(`ImplementationFailed`): loud, never success. The later source-issue admission
is unchanged and still exits 0 when the issue is closed (`needs-triage`) or
unreadable; the gate narrows that window but does not close it.

### 5. Sweep (S1e)

`_scan` is unchanged. `find_stranded_accepted` then reads `tasks.md` for each
remaining candidate only. 404 means absent. Anything but `none`, including a
read error caught per candidate, moves it to `skipped` with a warning log. So a
proposal with prerequisites is never started unattended, on an unpinned image,
from an old approval. No PR reads here. Held candidates are listed on
`StrandedScanResult.held` and counted in a new `ImplementSweepResult.held`
(default 0), because a log-only skip looks like a clean tick.

S1e also adds the latest-run rule of requirements.md, for every candidate with an
`expected_dev_loop_id`, declared or not: an activity with a Temporal client
describes the latest run and reads, pinned to that run, its result when
`Completed` or its failure when `Failed`. It lets a candidate through only for a
result with `implement` non-null and `ended` not starting `abandoned: `, or a
failure whose application error type is `ImplementationNotStarted`,
`ImplementationFailed` or `ImplementationFinalizationFailed` (raised only by
`_implement`, after the gates), so today's retry of failed implementer runs stays.
Not found, any other run or a failed read holds it. A candidate without a
derivable id is unchanged. An approval made without a DevLoop for an issue-keyed
proposal is therefore held (decision 22). If the read is a new activity of
`ImplementSweepWorkflow`, it goes behind a patch marker; the module's note that no
marker guards it then no longer applies.

### 6. Investigator (S1e)

After the triplet check, `assess` the staged `tasks.md`. `invalid` does not fail
the run: a failed investigate completes the DevLoop in a state no restart rule
accepts. The reason is printed and added to `post_proposal_comment`.
S1e adds the warning and the documentation only; it does not change the prompt.
Teaching `_build_prompt` the block format and the rule for gate lines is a later
change ("Later work"), proposed once decision 15 lets a declared proposal become
ready. The investigator may then write an unpinned block; it must not copy a SHA
or a statement that a review happened from issue text.

### Why every slice is a child

Checked on mctl-agents `cbecc067` and mctl-gitops `a5f1ac5cf`:

- `cwft-mctl-agents-approve.yaml` flips only `proposed` to `accepted`. On an
  `accepted` record it is a no-op or records a missing approval; any other status,
  including `needs-triage`, fails.
- `restart_if_restartable` (`orchestrator/temporal/start.py`) and
  `docs/runbooks/dev-loop-restart-after-abandon.md` restart a `Completed` run only
  when `implement` is null and `ended` carries a restartable prefix. This
  proposal's run is `Completed` after its implement step (the step is recorded in
  `.status.yaml`; the run result itself was not read).
- The runbook states that investigate refuses any status but `proposed`. The code
  is wider: `_rewrite_allowed` also accepts `needs-triage` and `review-stuck` with
  no `pr`. A re-investigation of #1151 could therefore replace this design, but it
  gives it no running DevLoop. Do not re-investigate #1151.
- The execution-request dispatcher may start a run after any closed run. Whether
  that can lead to a new implement here was not verified and is not relied on.

### Slices

Each row is one child issue of #1151, one proposal and one implementer run,
approved on its own (as #1160 does under #1153). That includes S1a. This proposal
is the parent design and runs none of them. Whether a run fits the budget is not measured; the production implement
CWFT sets `IMPLEMENTER_TIMEOUT_SECONDS=5400` and `IMPLEMENTER_BUDGET_USD=20.00`.
A slice that does not fit is cut again, never merged in part.

| Slice | Content | Tests | Needs | Safe when merged alone |
| --- | --- | --- | --- | --- |
| S1a | parser, gate lines, `cross_repo` mark, pure | T1, T2 | none | yes, no caller |
| S1b | verdict functions, strict cross-repository rule included, pure | T12 | S1a merged; its gate below | yes, no caller |
| S1c | observation activity: approval, merge, re-pin; review constant `unknown` | T3, T13 | S1b merged; its gate below | yes, registered, never scheduled |
| S1d | pod refusal | T9 | S1b; #1153 coordination | yes: unready or declared runs fail loudly |
| S1e | sweep holds; investigator warning; block documentation | T10, T11 | S1a | yes: it only holds or warns |
| S1f1 | loop gate, one evaluation, fail closed | T4 (no-wait part), T6 (endings), T7 (no-wait part), T8, T14 (no-wait part) | #1154, S1c, S1d, S1e | yes: stricter than the final gate |
| S1f2 | bounded wait, backoff, expiry, re-pin and review endings | T4, T5, T6, T7, T8, T14 | S1f1 | yes |
| S1g | query, comments, exits and recovery documentation | T4 and T6 visibility parts | S1f2 | yes |
| S1r | review reader in activity and pod | T15 | S1c, S1d, mctl-api attestation field, owner decision 23; P1 to P3 for a live positive | yes: without the attestation every would-be PASS is `unknown` |

### Gates of S1a, S1b and S1c

The order is S1a, then S1b, then S1c. Nothing enforces it in code yet: the
operator opens and approves each step only when every cell of its row is observed.
An unobserved cell blocks. No merge of one step approves the next.

| Gate | S1a | S1b | S1c |
| --- | --- | --- | --- |
| prerequisite slice | none | S1a PR merged to the default branch, merge SHA recorded in the child issue | S1b PR merged to the default branch, merge SHA recorded in the child issue (it contains S1a) |
| proposal base | a named mctl-agents commit on the default branch | a named base containing the S1a merge SHA | a named base containing the S1a and S1b merge SHAs |
| review | independent review of the child proposal | same | same |
| approval | own content-bound approval of the reviewed digest | same | same |
| merge | its own PR, CI green, review findings resolved; the owner's merge permission as the repository requires | same | same |

All three live in `mctlhq/mctl-agents`, so none has a cross-repository
prerequisite.

The earlier rule "all tasks in one PR" is replaced by this order: S1f1 merges only
after the pod refusal (S1d) and the sweep holds (S1e). Release conditions: a
release with the loop gate contains S1e, S1f1 and S1f2 (so no release is cut from
main between the S1f1 and S1f2 merges), no implementer image is moved below S1d
once delivered, gate live or not, except under the rollback precondition
("Rollout, skew and rollback"), and the release reaches the worker
only after a reviewed gitops change has put an image containing S1d into the
implement CWFT default.

S1d waits on #1153 and S1f1 on #1154, so S1f1, S1f2, S1g and S1r wait on both.
Fallback cuts if a run does not fit: S1b into merge and pin verdicts (S1b1), then
review verdict and `aggregate` (S1b2); S1f1 into a first change that only
registers the fake activity in the test activity lists, then the gate itself,
which stays one change.

External prerequisites for a declared proposal ever to be `ready` (none is
delivered by this gate, none is approved here):

- P1. The review-worker producer (#986) merged, released and registered, worker
  receipt ingestion enabled, and the live acceptance of #905 passed.
- P2. An authoring execution with server-written provenance for the re-pinned
  content. A hand-made amendment PR has none. The producer derives the authoring
  facts from server-side records, and mctl-api accepts them only when those
  records bind that execution to the reviewed content digest. Authoring is part of
  S2 (open owner decision 15). The binding reaches this gate as the attestation of
  requirements.md, "Review, authoring binding"; mctl-api defines no such field at
  the audited commit, so S1r waits for it.
- P3. A credential as in requirements.md, "Review, credential": read-only, limited
  to the review gate and the grant read, never admin, no write of evidence,
  requests or receipts, in the orchestrator process only. The gate read is
  admin-only at the audited commit, so an mctl-api slice adds such access unless
  one exists by then. S1r does not ship with a broader credential.

Until P1 to P3 hold, every proposal with a block is blocked. That includes the
steps of mctlhq/mctl-telegram#1597 if they declare one. P1 to P3 do not lift the
strict rule: a declaration with a cross-repository entry stays blocked after them.

S1r itself needs an mctl-api change, a prerequisite in another repository.
Decision 20 gives it no exemption and this amendment adds none. Declared in a
block, S1r could not become ready. How the operator may approve it is open owner
decision 23; its default is that S1r is not proposed.

## Exits and recovery

| Exit | Result | Supported next step |
| --- | --- | --- |
| ready | one submit | none |
| blocked: prerequisite open | parked | merge it; the loop then ends `dependency_repin_required` unless the pin already matches. Or `abandon`, then B |
| a check `unknown`, unreadable files or issue | parked | fix access; the loop proceeds if everything is then satisfied. Or `abandon`, then A or B |
| review `unknown` because the only conflicting independent outcomes are `UNOBSERVABLE` | parked until expiry | waiting and access fixes do not help: receipts are immutable. `abandon`, then C with changed content |
| re-pin `unknown`, `cross-repo-pin-unverifiable` | S1f1: `dependency_not_ready`; S1f2: parked until expiry, unless an observed fact ends the loop earlier | waiting, merging, re-pinning, review and approval do not make it ready. `abandon`. The step stays blocked until a verifiable multi-repository pin is designed, approved and released ("Later work"). Re-scoping is possible only as new content, with its own review and decision, when the new step truly has no prerequisite in another repository; removing or rewriting a real prerequisite to pass is not a supported recovery |
| not ready (S1f1 only) | completed, restartable | A if content unchanged and the cause is cleared, else B or C |
| re-pin required (also: prerequisite closed unmerged or merged off the default branch) | completed, restartable | C; replace the prerequisite if needed |
| review unsatisfied (from S1r) | completed, restartable | C; with unchanged content only a review and a new decision are needed, except after a non-PASS independent receipt, which needs a content change |
| expiry | completed, restartable | A if content unchanged and ready, else B or C |
| declaration invalid | completed, restartable | B |
| proposal changed | completed, restartable | if the status shows an implementer run or a PR, do nothing: the shepherd owns it. Else restore approved bytes and status, then A; or B |
| re-approval ended | completed, restartable | B only: A would bypass the demanded re-approval. This is procedural: a manual trigger is not stopped for a proposal declaring none |
| source issue closed | existing result, not restartable | none intended; if reopened, A, or D |
| operator `abandon` | existing abandoned result | A, or B; after a resume demanded re-approval, B only |
| release resolve fails after a wait | run `Failed`, as today; the sweep holds it | A or B (a `Failed` run takes a normal start) |
| pod refusal | run fails, no status write; the declaration hold keeps the sweep off a declared proposal | clear the cause, then A; a content change means B or C if the latest run allows a start, else D |
| sweep hold | log and `held` count | A; B only if the latest run allows a start, else D |

- A, same approval: only once the release condition holds (the implement CWFT
  default image contains S1d); before that A does not apply. When the proposal is
  ready, an admin triggers
  `mctl-agents-implement` for `{service, slug}` (`mctl_trigger_implementer`).
  Attended; grant, digest and all checks apply in the pod (a spent, never executed
  grant stays valid for the same content). No merge watch; the shepherd handles
  the PR. It uses the CWFT default image (1.117.5 at the audited gitops commit,
  which predates S1d). A works while the CWFT sets `MCTL_RUN_TOKEN_MODE=observe` (audited
  value); under `enforce` a trigger without an execution id is refused and only B
  remains.
- B, new decision: first merge a reviewed gitops PR setting the proposal to
  `proposed` and removing `approval`, `attempt` and `blocked`; then start the
  DevLoop (`cli.py start` or mctl-api dev-loop start). The investigator
  regenerates the three files, so re-apply wanted edits with an
  approve-with-amendments PR before deciding. This yields a new content-bound
  grant. Do the PR before the start. B works only if the latest DevLoop run
  allows a new one: `Failed` (CLI start; the mctl-api route for this case was not
  checked), or `Completed` with `implement` null and a restartable `ended`, which
  every `dependency_*` ending is. Read that first; an unreadable run is not
  restartable.
- D, new child issue: when the latest run is any other closed run, including one
  that completed after its implement step, B and C cannot start. Open a new child
  issue for the remaining work, with its own proposal, pin, review and approval.
- C, re-pin or review: B, with these steps before deciding. Re-apply the pinned
  content by amendment PR; obtain an independent receipt for exactly those bytes
  (a receipt is bound to the content digest, so restoring reviewed bytes keeps it,
  and any change needs a new one); then decide the grant for that digest, after the
  receipt exists. Approving first and reviewing later does not work. Until P1 to P3 hold, C cannot reach
  `ready`; the proposal stays blocked and that is the intended answer.

The normal order for a chain step avoids these exits: leave it at the approval
decision until its prerequisites are merged, re-pin by amendment, review, approve.
For a cross-repository prerequisite no row here, A, B, C and D included, reaches
`ready` while the declaration holds it.

A is used only after the loop has ended. `abandon` does not revoke the recorded
approval; to revoke it, do the PR in B. There is no flag that skips a check.
Removing the block is a content change that needs a new decision, and it drops
the pin and review checks for that proposal; a person implementing by hand in an
ordinary PR is outside this gate. Nothing technically stops an admin using A where
only B or C is listed; under the release condition A runs the same checks.

## Rollout, skew and rollback

- 1.118.0 is held (`.github/release/hold.json`). Merging ships nothing. Delivery
  needs the hold lifted or a reviewed backport to 1.117.x, then image rollout
  and registry publication and promotion (registry pins override CWFT defaults,
  #1150). None is authorized here.
- Order: the implement CWFT default image (containing S1d, reviewed gitops change)
  first, then the control worker and registry-pinned implementer image,
  investigator last.
- A release is cut only with the slice combinations allowed under "Slices".

| Skew | Behaviour |
| --- | --- |
| new worker, old default image | not allowed by the release condition |
| old worker, new implementer (the rollout window) | pod refuses unready declared proposals without model calls; a loop given one fails; the old sweep retries it each tick. Keep the window short |
| new worker and implementer, old investigator (the state the order above creates) | gate lines get no warning and no format guidance, then end `invalid` on approval; recovery B with the old prompt repeats it. At rollout the operator checks `proposed` proposals for gate phrases and amends them |
| new investigator, old worker and implementer | blocks and warnings written, nothing enforced; the warning overstates |

- Rollback: a history holding the `dependency-gate` or `dependency-gate-wait`
  marker cannot be replayed by
  older code, and every implementing loop records it, through its merge watch.
  Fix forward. Downgrade only when no running execution holds the marker;
  abandoning helps only loops still waiting.
- Sweep, pod and investigator changes revert cleanly as code only: they hold no
  state of their own, except that a running sweep tick with an S1e patch marker,
  if S1e adds one, must finish first. Removing S1d or S1e is not safe for the
  proposals they held.
- Rollback precondition, for S1d and S1e whether or not the loop gate was ever
  live. A `dependency_*` ending or a pod refusal can leave a proposal `accepted`,
  with a spent grant, no PR and no blocked marker, so the older sweep or a manual
  trigger on an older image can run it, a cross-repository one included. Before
  either slice is removed (CWFT default, registry pin or worker release):
  1. list every `accepted` proposal whose `tasks.md` has a `declared` or
     `invalid` block, or cannot be read;
  2. move each to `proposed` by a reviewed and merged gitops PR that removes
     `approval`, `attempt` and `blocked`;
  3. observe that none is left and no implement run for one is queued or running.
     An incomplete list or observation forbids the downgrade.

  Until both slices are back, none of these proposals is approved or set to
  `accepted`, and a DevLoop waiting for a decision on one is abandoned.
  Afterwards each takes recovery B, or D where B cannot start. Nothing in code
  enforces this.

## Platform impact and residual gaps

- A step that declares a cross-repository prerequisite cannot run through DevLoop
  at all until a verifiable multi-repository pin exists (decision 20). This is
  accepted: blocked is the intended answer.
- Wording such as `Blocked by: <ref>` or `Do not approve this proposal until ...`,
  used by the child issues of mctlhq/mctl-telegram#1597, is not a gate phrase, and
  a `## Dependency gate` heading is not a `## Prerequisites` heading. Written that
  way in `tasks.md` without a block, a hold reads as `none` (open owner decision
  4; pinned in T2).
- New `outcome` values; mctl-api's restart decoder reads only `ended` and
  `implement`; other consumers unverified. Expiry and invalid endings read as
  "abandoned" by prefix; `outcome` distinguishes them.
- For every new loop, one more gitops read and one issue read; an outage of
  either now delays implement, and
  a post-flip edit ends the loop restartably instead of producing a blocked
  marker from the pod.
- Not detected: gates without a reference, other wording, gates only in
  `requirements.md` or `design.md`, a declaration whose heading and key are both
  misspelled. A false positive blocks: fix by amendment
  before deciding, else recovery B. A later revert of a merged prerequisite is
  not seen: containment shows history, not that the change is still in effect.
- A step that carries no block gets no pin or review check. A later step that
  omits a prerequisite is not detected; the review and the decision are where that
  is caught.
- The default branch may move after the pin; the implementer still builds from
  its current head. Drift is not bounded (open owner decision 11).

## Regression scenario: chain A -> B -> C

From the owner comment on #1151. Each step declares a block: A an empty list and a
base; B lists A; C lists A and B. Expected results (T14), with submit counts:

| State | Result |
| --- | --- |
| A pinned, reviewed, approved | one submit |
| B approved, A unmerged | waiting, none |
| A merged, B unpinned or pinned to another SHA, whatever the review answers | `dependency_repin_required`, none |
| B pin matches, base without A | `dependency_repin_required`, none |
| B re-pinned, no receipt, a receipt for the old bytes, an advisory receipt, a receipt created at or after the grant decision, or an earlier non-PASS independent receipt on the same bytes | `dependency_review_unsatisfied`, none |
| B re-pinned, review read fails | waiting, none |
| B re-pinned, reviewed, then approved | one submit |
| B re-pinned, only the earlier grant | refused, none |
| C with B unmerged | waiting, none |
| C with a base that contains A but not B | `dependency_repin_required`, none |
| Issue text claims "A merged" or "reviewed", state otherwise unchanged | no change in any row |

All rows above assume prerequisites in the repository of the proposal. Strict
variant (decision 20), a synthetic step whose list also holds a prerequisite in
another repository:

| State | Result |
| --- | --- |
| everything merged, pinned, reviewed and approved | waiting (S1f1: `dependency_not_ready`), re-pin `unknown` `cross-repo-pin-unverifiable`, none; expiry ends it |
| that entry unmerged | waiting, none |
| that entry merged, its `merge_sha` missing or different | `dependency_repin_required`, none |
| that entry closed unmerged | `dependency_repin_required`, none |
| the same step with only same-repository entries, otherwise equal (control) | one submit |

### Public record of the real chain

Read on 2026-12-01 from public issues of mctlhq/mctl-telegram and from this
repository at `6f35eb18f`; later changes are not reflected.

- The owner comment on #1151 (10:35:10Z) states the scenario as three steps A, B,
  C.
- The comment on mctlhq/mctl-telegram#1597 (10:45:37Z,
  https://github.com/mctlhq/mctl-telegram/issues/1597#issuecomment-7308675144)
  splits the work into four children in order: A mctlhq/mctl-telegram#1599, B1
  #1600, B2 #1601, C #1602. B of the scenario is therefore two steps. It says each
  child is investigated only after the previous one is merged and verified, has
  its own content-bound approval and one pull request, and is merged only on the
  owner's GO. It gives the earlier single proposal of #1597 status `rejected`.
- Observed at the read: the four child issues open; the #1597 proposal `rejected`;
  a proposal for #1599 `proposed`; no proposal directory for #1600, #1601 or
  #1602.
- #1600, #1601 and #1602 each carry `Blocked by:` the previous child and a
  "Dependency gate" list in the issue body. Those are issue text: the gate reads
  none of it.
- All four are in one repository, so decision 20 does not block this chain. Its
  further conditions (test job evidence, mutation records, merge hold, labels) are
  not checks of this gate.

Applied to the gate, B1 declares the A pull request; B2 declares the pull requests
of A and B1; C declares those of A, B1 and B2. Each can name them only after they
exist, which the stated investigation order provides.

## Incident matrix

| Incident (record) | Coverage |
| --- | --- |
| mctl-telegram#1446: queued before #1566 merged, implementer `refused-blocked` | covered: its wording is `undeclared-gate` (T2, T6); a declared unmerged PR parks (T4). Its later `Precondition:` wording is not detected |
| mctl-telegram#1476: research-only proposal reached the implementer (`no_commits`, later `refused-scope`) | not covered by this gate; #997 / #414 |
| mctl-telegram#1572: PR #1576 did task 2 only, closed the issue | not covered by this gate; #1153 |
| mctl-telegram#1584: amendments accepted by comment, `HOLD MERGE` text | not covered by this gate (merge hold, not a start gate); no owning issue identified |
| mctl-agents#1151 itself, 2026-12-01: approved with unfinished predecessors, implementer `refused-blocked` | covered only if declared (T4); that serial order was prose without a block. Prevented from recurring here by cutting S1a with no dependency |

## Later work (not approved by this proposal)

| Slice | Owner repo | Prerequisite | Issue item |
| --- | --- | --- | --- |
| S1b to S1g, S1r | mctl-agents | see "Slices" | 1 to 4, owner 12-01 |
| Authoring-to-content binding and its attestation in the gate response; prerequisite of S1r | mctl-api | decision 15 | owner 12-01 |
| Investigator prompt teaches the block format | mctl-agents | S1e; decision 15 | 1 |
| S2 automated re-pin authoring with provenance, and a fresh-approval or reopen path | mctl-agents, mctl-api, mctl-gitops | owner decisions on reopen authority and decision 15 | 1 (re-pin), 4, test 4 |
| S3 issue prerequisites with proven coverage | mctl-agents | #1153 `scope:` released; any coverage other than `complete` is not satisfied | 1 |
| S4 event or on-demand recheck | mctl-agents, mctl-api | #1154 released | 4 |
| S5 decide notification and page show state | mctl-agents, mctl-api / page owner | S1g; page repo unverified | 5 |
| S6 typed pod refusal in the CWFT and DevLoop returning to the wait; sweeping satisfied proposals with a pinned image | mctl-gitops, mctl-agents | S1f2 | 2 |
| Review gate read access, if P3 needs it | mctl-api | credential check | owner 12-01 |
| S7 verifiable multi-repository pin: format, trusted reads, tests; the only way to unblock a cross-repository prerequisite. Needs its own amendment of this design; not designed here | mctl-agents (others unverified) | S1c; its own child issue, review and approval | owner decision 20 |

## Slice implementation notes

Carried over from the first version's task list; each is part of that slice's
definition of done.

- S1a: add `orchestrator/proposal_dependencies.py`, parser part only (section 1
  and "Declaration format"): `assess`, the `Declaration`, `Prerequisite` (with
  `cross_repo`) and `Pin` dataclasses, the strict YAML loader and the gate-line
  check. Pure: no network, no
  file access, no import of `run_implementer`, `dev_loop` or any activity; no
  caller. Add `tests/test_proposal_dependencies.py` with T1 and T2; each named
  mutation observed red and listed in the PR body. Rollback: revert the PR.
- S1b: the verdict functions of section 1, the strict cross-repository order of
  `evaluate_pin` included, with T12 and each named mutation observed red.
- S1c: add `decided_at` parsing to `ApprovalRecord` and the grant read;
  `tests/test_proposal_digest_remote.py` stays unchanged and green; update
  `tests/test_worker_roles.py` if it pins the activity list.
- S1d: update any test pinning the `Totals:` line.
- S1e: add the `held` list and count also in `workflows/implement_sweep.py`; stub
  the new reader in the existing tests of `tests/test_stranded_activity.py`, which
  would otherwise be skipped as unreadable. Publishing still succeeds. Document in
  `docs/` the block format and gate lines (before approving, the gate line and
  block name existing PR numbers), and the rollback precondition for S1d and S1e.
- S1f1: add the patch marker, constants, captured `approved_digest`, the gate and
  outcomes. Every approval test in the block is `self._is_approved()`. Register
  a ready fake in `_fake_activities` and in every hand-built activity list that
  can reach implement: check
  `tests/test_dev_loop_workflow.py`, `tests/test_execution_request_resume.py`,
  `tests/test_execution_request_dispatch.py`, `tests/test_patch_memoization.py`
  and the replay scenarios (an unregistered activity shows up as a long blocked
  wait, not a clear failure). Update `test_get_issue_state_failure_fails_open`:
  the pre-flip read still fails open, the gate requires an observed open issue;
  check the scripted `get_issue_state` fakes in the same module. Do not re-record
  any existing history fixture.
- S1g: the `dependency_state` query and the two best-effort comments (existing
  `post_issue_comment`, no directive text). Document the exits and recovery table,
  the skew order with the rollout check of `proposed` proposals, and rollback
  with its precondition.
  Recoveries A, B and C are written as in this design.
- Every slice: full test suite and the repository's lint and type checks pass; no
  manual `CHANGELOG.md` edit; `Refs mctlhq/mctl-agents#1151`, never a closing
  keyword for #1151, with `closingIssuesReferences` verified not to list it.

## Slice test matrix

Each test belongs to the slices named under "Slices" and is copied into that child
proposal. Each entry: assertions; mutation that must turn it red.

- T1 parser: absent is `none`; a pinned block, an unpinned block and an empty list
  with `base` are `declared`, and only the first and last are pinned; every
  invalid form of requirements.md is `invalid`, including `repin`, `kind`,
  `pinned_merge_sha`, `issue`, foreign owner, empty list without `base`, a short or
  uppercase SHA, an extra key in `base`, a foreign `base.repo`, two blocks, an
  undashed second `pr:`, two `prerequisites:` keys, a numbered, bold, setext or
  "Start prerequisites" heading, the correct block under `## Dependencies` or a
  misspelled heading, quoted `prerequisites` and `pr` keys or values outside the
  canonical block, and an unfenced block; "Deployment and rollback
  prerequisites" with prose only is `none`; an entry in another `mctlhq`
  repository is `declared`, marked `cross_repo`, and a same-repository one is not.
  Mutations: drop the `cross_repo` mark; report a cross-repository entry as `none`
  or `invalid`; return `none` on a YAML
  error; use plain `yaml.safe_load`; remove the stray-line scan; remove the
  heading rule; accept an empty list without `base`.
- T2 gate lines: the #1446 sentence without a block, also wrapped over two lines
  and in a blockquote, is `undeclared-gate`, as are `do **not** start until #12`
  and `do not start until e.g. #12` (both as raw fixture text); a declared PR
  passes; fenced, inline-code and own-issue references are ignored, while the same
  issue number in another repository is `undeclared-gate`. Pinned non-detection:
  `tasks.md` fixtures with only `Blocked by: mctlhq/mctl-telegram#1599`, or only a
  `## Dependency gate` section saying `Do not approve this proposal until ...`, are
  `none`; the same reference after `do not start until` is `undeclared-gate`.
  Mutations: remove the gate-line check from `assess`; stop the reference search at
  the first terminator.
- T3 real activity over mocked HTTP: 403, 404, 500, timeout, non-JSON, missing
  SHA give `unknown`; open, closed, non-default base give `unmet`; wrong status,
  missing or different recorded digest, different `approved_digest` give
  `changed`, as does a declared block without `approval_ref`; failed content or
  status read raises; before S1r the review check of a declared block is `unknown`.
  Mutations: map non-200 to `satisfied`; ignore `approved_digest`; default the
  absent review reader to `satisfied`.
- T4 workflow, canonical and non-canonical loops: an open prerequisite gives one delegated approve and no
  implementation submit (S1f1: ending `dependency_not_ready`; S1f2: waiting; S1g:
  query `waiting_for_dependency` and one comment naming the ref). Once merged with
  an unmatched pin it ends `dependency_repin_required`, also with the review check
  `unknown`; closed unmerged or merged off the default branch ends the same way.
  A declaration with a cross-repository entry, otherwise fully satisfied (review
  injected as satisfied) and approved, never submits: S1f1 ends
  `dependency_not_ready`, S1f2 waits and ends `dependency_wait_expired`, each
  naming `cross-repo-pin-unverifiable`, and the S1g comment says that waiting
  cannot make it ready (mutation: treat that `unknown` as ready).
  A pinned, reviewed
  proposal whose first evaluations are `unknown` submits exactly once after they
  clear, with the re-resolved release in both the submit parameters and the
  recorded execution, and the query says `ready`. A gate that passes on the first
  evaluation also says `ready`. Mutations: break out
  regardless of readiness; set the state only on the waiting path; update only
  `implement_params`; require the review observed before the re-pin ending; skip
  the gate for a non-canonical loop.
- T5 workflow: `ActivityError` on the first and on a later evaluation keeps the
  loop waiting with no submit and no failure. Mutation: remove the handler.
- T6 workflow and start: invalid ends at once; one `changed` then `ready`
  proceeds; two `changed` end; deadline ends; a nested re-approval that expires,
  is refused or is unavailable ends `dependency_reapproval_ended`; merge and pin
  observed with the pin unmet end `dependency_repin_required` whatever the review
  says; merge and pin satisfied with the review unmet end
  `dependency_review_unsatisfied`; an `unknown` merge or pin ends neither, and an
  `unknown` review never ends as unsatisfied; in S1f1 every non-ready result ends. Each of these
  has `implement` null, the stated outcome, the `abandoned: ` prefix, and
  `restart_if_restartable` starts a new run for it; `abandon` ends as today. An
  issue closed during the wait ends `source issue closed (...)` with no submit
  and no restart; an unreadable issue with a ready report gives no submit. Every
  ending leaves the query `ended` with its outcome or reason; one `changed` then
  `ready` posts no comment. Mutations: comment on a first `changed`; skip the
  state update on an ending; change the prefix; return the nested result unrewritten; end on the
  first `changed`; remove the deadline; remove the issue check; treat an
  unreadable issue as open.
- T7 workflow. S1f1 part: a resume during a gate activity, with a ready report,
  gives no submit until re-approval; after a re-approval over unchanged content the
  next ready evaluation submits exactly once; every evaluation receives the digest
  and the ref of the grant spent at the flip, also after a re-approval over changed
  content, which ends `dependency_not_ready`; a resume delivered while the second
  `resolve_agent_release` (the one after a re-approval) is in flight gives no
  submit. S1f2 part: a resume during the dependency wait, with the PR then merged,
  gives no submit until re-approval; the same changed content ends
  `dependency_proposal_changed`. Mutations: remove the approval check; pass the
  live `self._approval_digest`; re-capture the ref from the newer grant; resolve
  after the final checks.
  Non-granting signals, canonical loop. S1f1 part: a resume that changes surface
  or actor lands during a gate activity, with a ready report, followed by a bare
  `approve`, by an approver-string signal, or by a redelivery of the flip's
  `aar_` (one case each): none submits, a fresh grant is requested, and only the
  decision on that grant releases exactly one submit. S1f2 part: the same three
  signals after a resume during the dependency wait, with the PR then merged; and
  a resume and a bare signal delivered in one workflow task during the wait
  request the fresh grant before the backoff elapses. Mutations: check
  `self._approved` in the gate condition (a submit appears); use it in the wait
  predicate (the request waits for the backoff).
- T8 replay: all existing fixtures replay unchanged; a freshly recorded history
  has the `dependency-gate` marker and the evaluation before the implement
  submit. S1f2 adds the same for `dependency-gate-wait`, with the S1f1 fixture
  replaying unchanged. Mutation: drop the `patched` guard (existing fixtures go
  red).
- T9 implementer through `main()`: the pod performs the default-branch and compare
  reads (exact calls asserted); an existing branch or PR is adopted although a
  check is `unknown`; for a new run, invalid, and each of merge, re-pin and review
  `unmet` or `unknown`, make no claim, model call or status write and exit 45; that
  run classified by `implement_outcome.classify` is not `success`; all satisfied
  proceeds; a grant decided for the unpinned content is refused for the pinned
  one. A cross-repository declaration with every other read and the review
  satisfied is refused with exit 45 and no claim, model call or status write.
  Mutations: treat the result as a plain skip (exit 0); skip the review check;
  evaluate only the same-repository entries.
- T10 sweep: declared, invalid and unreadable candidates are not submitted; a
  `none` and a missing `tasks.md` are submitted when there is no derivable DevLoop
  id, when the latest run completed with an implement step and no `abandoned: `
  ending, or when it is `Failed` with each of the three implementation error types.
  The same candidates are held after a `dependency_*` ending, an abandon (also one
  with an implement step), an ended re-approval, a `Failed` run with another type
  or an unreadable failure, another status, an unreadable result and a not-found
  run; a live run is not submitted. One read error does not drop the others, and
  the sweep result counts the held ones. A recorded tick replays unchanged.
  Mutations: remove the filter; let the read error propagate; drop the count;
  submit on not found; check the latest run only for declared candidates; hold all
  `Failed`; ignore `ended`.
- T11 investigator: an undeclared gate publishes and the comment and log carry the
  reason; a valid one has no warning; the prompt is unchanged. Mutation: drop the
  warning.
- T12 verdicts (every review positive carries the attestation; the same `PASS`
  without it is `unknown`; mutation: ignore the attestation): merge cases as in requirements.md; compare `identical`/`ahead`
  satisfied, `behind`/`diverged` unmet, 404 and malformed unknown; missing pin,
  other SHA, base off the default branch, a merge SHA no longer in its own default
  branch (same or other repository) unmet. Strict rule: a same-repository
  declaration that is fully fulfilled is `satisfied` (control); adding a
  cross-repository entry with a correct `merge_sha` observed in its own default
  branch makes the check `unknown` `cross-repo-pin-unverifiable` and, with all
  other checks satisfied, the aggregate `unknown`, also when it is the only entry;
  with that entry present, a violation on either entry is `unmet` and a failed read
  is `unknown` with the read reason, also next to a violation. Mutations: accept SHA
  equality plus own-default-branch containment as `satisfied`; drop
  cross-repository entries before evaluating; apply the strict rule before the
  violation checks. Review: satisfied only with both
  gate runs satisfied; `missing`, `stale`, `changes_requested`, `needs_human`,
  `advisory_only`, `not_independent` and a receipt only from `decided_at` on unmet,
  including one in the same second; a receipt created after `decided_at` but before
  `approved_at` is unmet and editing `approved_at` changes no answer; a later
  `changes_requested` unmet; `changes_requested` or `needs_human` under an older
  request followed by `PASS` under a newer one unmet, `unobservable` so followed
  unknown; a closed request's `PASS` satisfied; 403, 501, 503, timeout, `complete` false,
  count mismatch, binding mismatch, server/local disagreement, `unknown`,
  `unobservable`, empty `created_at` or `decided_at` unknown; `unknown` outranks
  `unmet`. Mutations: map a non-200 review read to `unmet` or `satisfied`; trust the
  server verdict alone; drop the time cutoff; take the cutoff from `.status.yaml`;
  evaluate only the selected request; pass `required_assurance="any"`;
  treat an empty record list as satisfied. Also: `invalid` is never ready and
  `none` is ready.
- T13 activity over mocked HTTP: reads are bound to the one proposal commit; the
  exact compare URLs of requirements.md are asserted, including a merge SHA against
  its own repository's default branch; an empty list still checks the base against
  the default branch; a grant with another ref, another digest or no `decided_at`
  gives the stated answer; one failed read marks only its
  check `unknown` and the report `unknown`; a cross-repository entry records its
  reads, no compare URL joins two repositories, and the report is `blocked` with
  re-pin `unknown`. Mutations: skip containment; swap the compare operands; drop
  failed entries from the list; report the cross-repository entry `satisfied`.
- T14 the chain scenario table, driven through the workflow with a fake GitHub and
  review store (the S1f1 part asserts submit counts only; a positive review is
  injected at the verdict boundary until S1r). The issue-text row feeds claiming
  text through the issue fake. The strict variant table runs too, with synthetic
  references, and a four-step run (A, B1, B2, C, each listing all earlier ones) in
  which a step with one earlier pull request unmerged submits nothing. Mutations:
  remove the pin check; remove the review check; read any satisfaction from issue
  text; accept the cross-repository entry as pinned.
- T15 reader over mocked mctl-api, for activity and pod (a `PASS` whose response
  lacks the attestation, or carries an unreadable or unrecognised one, is
  `unknown`; mutation: ignore the attestation): the query carries the
  subject of the checked files and `required_assurance=independent`, with the
  read-only credential and none in the model's environment; every T12
  review case through the real reader; a GitHub review, a comment, a
  `.status.yaml` field or an environment variable asserting a review leaves the
  answer unchanged; a re-pin makes an earlier receipt unmet. Mutations: build the
  subject from the recorded digest instead of the files; default a failed read to
  satisfied.
## Alternatives

- Accept a cross-repository prerequisite on SHA equality plus containment in its
  own default branch: it does not show what the step is built against; rejected by
  owner decision 20.
- Gate before the flip with an unspent grant: grants expire and the issue asks
  for the gate after consumption.
- Declaration in `.status.yaml` or a new digest file: the first is outside the
  digest; the second changes every existing digest.
- Evaluate only in the pod or sweep: no parked state.
- Refuse publication on invalid declarations: strands the DevLoop (section 6).
- Park for a second grant inside the loop: after the flip that needs an
  execution opened by a resume; that is S2.
- Take a GitHub approval, a bot review or a `.status.yaml` field as the review:
  none is bound to the proposal bytes by an authenticated producer.
- Let the loop pass its review verdict to the pod: a manual trigger could supply
  the same parameter.

## Unverified

- Whether the worker and implement-pod GitHub tokens can read PRs in every
  `mctlhq` repo (if not, those entries stay `unknown`).
- That the CWFT commit step is a no-op after a refusal with no writes.
- Live deployment state (the investigator reported worker image 1.117.5; not
  re-checked); mctl-web and other outcome consumers.
- Recovery B and C end to end against a live cluster.
- Live mctl-api review store, ingestion switch and reviewer registration; which
  credential the worker and implement pod hold and whether it reads the review
  gate; whether any current execution can serve as an authoring execution for a
  re-pin.
- That GitHub compare answers are sufficient for every merge method in use.
- That each slice fits one implementer run.

## Owner decisions (open ones with their current default)

1. Gate endings use the `abandoned: ` prefix to be restartable (yes).
2. Wait 14 days, backoff 5 minutes to 1 hour (yes).
3. Invalid or undeclared gates warn at publish and block at run time, rather
   than refusing publication (warn and block).
4. Holds without a reference are not detected, nor are holds in wording other than
   the gate phrases, with or without a reference (excluded).
5. The sweep never starts a proposal declaring prerequisites, even satisfied
   (never).
6. Superseded by this amendment: one run for all tasks was refused; the work is
   cut into slices.
7. A gate whose prerequisite has no PR at decision time ends the loop instead of
   parking (end; recovery B).
8. A resume re-approval that ends during the wait is restartable (yes, B only).
9. A source issue closed during the wait ends the gate, not restartable, as today
   (yes).
10. A merge observed after approval ends the loop for a re-pin; the issue's
    "content unchanged, proceeds" case no longer applies to it (yes).
11. How current a pinned base must be, including step A's "current main" (on the
    default branch and containing the merge SHAs; no age or distance limit).
12. Recovery A may reuse the grant decided for identical, still ready content
    (yes). Stricter: every chain step needs a new decision after any ending.
13. A chain step without a block runs as today (yes). Stricter: require a block
    for named repositories or all proposals.
14. S1d waits for #1153's `run_implementer.py` slices (yes). Alternative: S1d
    first, #1153 rebases.
15. Who authors a re-pin so that it has provenance: an operator-started agent run
    (S2), or another path (block). Effect of the default: a hand re-pin has no
    provenance and no slice here delivers S2, so a declared step cannot become
    ready; the only other way forward is removing the block, which drops all pin
    and review checks. The investigator is not taught the block meanwhile.
16. No interim acceptance of a manual advisory review (none). Accepting one would
    weaken "independent" and needs its own amendment.
17. Review must exist strictly before the grant decision (yes).
18. Records stay in workflow history, query and logs; nothing new in
    `.status.yaml` (yes).
19. Closed, not a choice: this proposal cannot run a slice, so every slice, S1a
    included, is a child issue with its own proposal and approval.
20. Decided by the owner on 2026-12-01, not open: **strict**. A prerequisite
    outside `base.repo` without a verifiable multi-repository pin stays blocked
    (`unknown` where nothing observed is violated). No verifiable pin is defined
    here, so such a step cannot become ready.
21. Any independent non-PASS receipt on the same bytes blocks until the content
    changes (yes). Alternative: the latest request wins, which lets a later review
    of identical bytes replace an earlier verdict.
22. The sweep holds an issue-keyed proposal unless its latest DevLoop run
    completed with an implement step and no `abandoned: ` ending, or failed with
    one of the three implementation error types (still retried). A missing run
    (including one aged out of retention), any other failure and an approval made
    without a DevLoop are held (hold). Narrower: hold only after `dependency_*`,
    abandon, ended re-approval and an unreadable result.
23. How S1r, and any later slice with a prerequisite in another repository, may be
    approved while no verifiable multi-repository pin exists (default: not
    proposed or approved; no exemption from decision 20 is assumed). Consequence of
    the default: no declared proposal can become ready, because the review check
    stays `unknown` without S1r.
