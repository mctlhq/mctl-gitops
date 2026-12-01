# Design: issue-1151-devloop-approval-queues-the-implementer

## Basis and dependencies

- Audited code: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`.
  gitops CWFTs and proposals: `3f91d0abf`. mctl-api: `bd3dd7e`.
- At amendment time #1154 is accepted and its implementer is running. The
  implementer of this proposal re-reads every shared file on the then-current
  main.
- ADRs that apply: 006 (DevLoop stages), 007 (release pin used by the
  implementer resolve), 010 (claims: the new pod refusal is before any claim),
  `011-execution-identity-contract` (the loop's `we_` has ended at the gate; no
  new one is minted), `011-work-item-resume-contract` (a resume clears approval;
  the gate honours it), 021 (a refused run is not an attempt and seals no
  completion record). 025 and `011-execution-budget-contract`: no overlap.
- Not changed: `orchestrator/implementation_completion.py`, review gates, the
  approval evidence check (`approval_evidence.verify_execution_grant`).
- Order (serial in mctl-agents): #1154 -> #1153 slice 1 -> this -> #1150 slice 1.
- #1153: owns `orchestrator/proposal_tasks.py` (it ignores fenced blocks, so the
  YAML here is not an item) and the `.status.yaml` `scope:` block. This slice
  parses no task items and adds no status block. Both edit
  `run_implementer.py`; this one only `ImplementResult`, `BatchOutcome`,
  `_batch_outcome`, `_implement_one` (one insertion before
  `_preflight_existing_result`, whose arms #1153 also changes), `_implement_refs`
  and the batch-mode arms of `main`.
- Exit codes: this slice adds none and reuses 45 on the batch path. #1153 adds 55
  and 56 on the review-feedback path (`_review_feedback_exit_code`,
  `_EXIT_CODE_COMPLETIONS`, shepherd code sets), which this slice does not touch.
  Existing codes end at 54, so there is no collision.
- #1150: no code dependency. Rollout shares its registry publication constraint.

| In flight | Coordination |
| --- | --- |
| #1154 | Rebase on it (`dev_loop.py`, replay fakes, `_await_reapproval`). Its refresh Update answers `not_parked` during the dependency wait; unchanged here. |
| #997 | Use its planned `read_proposal_content(service, slug) -> (files, digest, commit)` name and wrapper; whoever lands second reuses it. Its `[gate:]` task tags and `blocked_dependency` verdict stay advisory/pre-approval and are not read here. |
| #1135 (merged, unreleased) | Typed model refusal; the new pre-model refusal does not use it. |
| #990 (open) | `publish_agent_release.py`, `release-please.yml`: no overlap. |
| #992 (draft) | `dev_loop.py`, replay fixtures: later PR rebases. |
| #1027 (draft) | `run_implementer.py`: later PR rebases. |
| #994, #679, #156, #1132, #905/#986, #1007, mctlhq/.github#421, #424, #437 | Not read. No overlap claimed. No new epic. |

## Current state (relevant facts)

- The content digest covers `PROPOSAL_DIGEST_FILES` including `tasks.md`, not
  `.status.yaml`. `read_proposal_content_digest` reads at one commit and raises
  on any unclean read.
- A canonical loop's approval digest `self._approval_digest` is overwritten when
  a resume asks a new grant (`_request_canonical_approval`).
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

````markdown
## Prerequisites

```yaml
prerequisites:
  - pr: mctlhq/mctl-telegram#1570
```
````

- `assess(tasks_md: str | None, service: str, slug: str) -> Declaration` with
  `state: none | declared | invalid`, `prerequisites`, `reason`. `None` means
  observed absent (`none`).
- Parsing is fence-aware. The canonical section is the one heading
  `## Prerequisites`, up to the next level 1 or 2 heading, holding exactly one
  fenced `yaml` block and no other text. The loader is a `SafeLoader` subclass
  that rejects a repeated mapping key at every level (`yaml.safe_load` keeps the
  last one silently). Exact keys, `str` values matching
  `mctlhq/<repo>#<positive int>`.
- Stray declarations give `invalid`, so a written declaration cannot read as
  `none`: a second canonical heading; any other ATX or setext heading that, with
  leading numbering and emphasis stripped, starts with "prerequisite", or
  contains it and has a fence or `pr:` line in its section; any line outside the
  canonical block, fenced or not, matching `^\s*(-\s*)?prerequisites\s*:` or
  `^\s*-\s*pr\s*:\s*\S+/\S+#\d+`; an unterminated fence in a file containing
  such a heading or line.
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
- `evaluate_pr(status_code, payload) -> satisfied | unmet | unknown`, rules as
  in requirements.md. One function for activity and pod.
- `is_ready(declaration, statuses)`: True for `none`; for `declared` only when
  there is one status per entry and all are `satisfied`; False for `invalid`.

An issue reference cannot be declared. At investigation time a prerequisite PR
often does not exist; the gate line is then reported invalid and the comment says
to amend it, before deciding, to name and declare the PR (the existing
approve-with-amendments flow supersedes the pending grant). Approved unamended,
the loop does not park: it ends `dependency_declaration_invalid` (owner decision
7). An invalid declaration introduced by a later amendment is reported nowhere
before the decision.

### 2. Activity `evaluate_prerequisites(service, slug, approved_digest)`

New `activities/dependencies.py`, registered in `short_activities`.
`read_proposal_content_digest` becomes a wrapper over
`read_proposal_content -> (files, digest, commit)`. The activity reads the four
files and `.status.yaml` at that one commit, then returns
`DependencyReport(state, reason, entries)`:

1. `changed` if status is not `accepted`, the recorded
   `approval.content_digest` is absent or differs from the computed digest, or
   `approved_digest` is non-empty and differs.
2. else `invalid` from `assess`.
3. else `ready` or `blocked`, with one `GET /repos/{repo}/pulls/{n}` per entry,
   each exception caught and recorded as `unknown`.

A failed content or status read raises. Timeout 2 minutes,
`maximum_attempts=3`, so the failure reaches the workflow.

### 3. Workflow gate

`DEPENDENCY_GATE_PATCH = "dependency-gate"`. Canonical loops capture
`approved_digest = self._approval_digest` immediately before each
`_delegated_approve` call (non-canonical: empty). The block sits after the existing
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
    if not self._approved:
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
    state = waiting_for_dependency
    if blocked (not a first changed): comment once
    wait_condition(abandoned or not approved,
                   timeout=min(backoff, max(deadline - now, 1s)))
    waited = True; fresh = False
```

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

### 4. Implementer

In `_implement_one`, after the grant check succeeds and before
`load_from_environment` and `_preflight_existing_result`: `assess` the local
`tasks.md` (the bytes whose digest was just verified), read each PR with
`_github_json(["gh", "api", ...])` (any failure is `unknown`), and if not ready
return `ImplementResult(dependency_blocked=<reason>, skipped_reason=...,
counts_toward_limit=False)`. No `_mark_blocked`. `_batch_outcome` counts it
separately; `main` exits `EXIT_BLOCKED_ONLY` (45) when any exists, nothing
succeeded and it is not a dry run (after the failed and rate-limit exits).
Unlike the durable-marker path this is every time, not only the first. The CWFT
message for 45 mentions a missing approval; the pod log gives the real reason
(wording fix is S6). A DevLoop that receives this ends `Failed`
(`ImplementationFailed`): loud, never success. The later source-issue admission
is unchanged and still exits 0 when the issue is closed (`needs-triage`) or
unreadable; the gate narrows that window but does not close it.

### 5. Sweep

`_scan` is unchanged. `find_stranded_accepted` then reads `tasks.md` for each
remaining candidate only. 404 means absent. Anything but `none`, including a
read error caught per candidate, moves it to `skipped` with a warning log. So a
proposal with prerequisites is never started unattended, on an unpinned image,
from an old approval. No PR reads here. Held candidates are listed on
`StrandedScanResult.held` and counted in a new `ImplementSweepResult.held`
(default 0), because a log-only skip looks like a clean tick.

### 6. Investigator

After the triplet check, `assess` the staged `tasks.md`. `invalid` does not fail
the run: a failed investigate completes the DevLoop in a state no restart rule
accepts. The reason is printed and added to `post_proposal_comment`.
`_build_prompt` gains the block format and the rule for gate lines.

### Size of the slice

Seven tasks touch a 7329-line workflow module and a 9062-line test module. The
production implement CWFT sets `IMPLEMENTER_TIMEOUT_SECONDS=5400` and
`IMPLEMENTER_BUDGET_USD=20.00` (900 s and 3.00 USD are only the manifest and code
defaults), so one run is likely to fit; not measured. If it does not, the safe
split is first tasks 1, 4 and 5 (nothing unready runs; a DevLoop fails loudly;
recovery A), then 2, 3, 6 and 7. That needs an amendment which also replaces the
one-PR rule in tasks.md. The first part alone does not deliver issue item 2.

## Exits and recovery

| Exit | Result | Supported next step |
| --- | --- | --- |
| ready | one submit | none |
| blocked (PR) | parked | merge the PR and the loop proceeds; or `abandon`, then A or B |
| unreadable files or issue | parked | fix access; or `abandon`, then A or B |
| expiry | completed, restartable | A if content unchanged, else B |
| declaration invalid | completed, restartable | B |
| proposal changed | completed, restartable | if the status shows an implementer run or a PR, do nothing: the shepherd owns it. Else restore approved bytes and status, then A; or B |
| re-approval ended | completed, restartable | B only: A would bypass the demanded re-approval |
| source issue closed | existing result, not restartable | none intended; if reopened, A |
| operator `abandon` | existing abandoned result | A, or B; after a resume demanded re-approval, B only |
| release resolve fails after a wait | run fails, as today | A or B |
| pod refusal | run fails, no status write | clear the cause, then A |
| sweep hold | log and `held` count | A or B |

- A, same approval: when the prerequisites are met, an admin triggers
  `mctl-agents-implement` for `{service, slug}` (`mctl_trigger_implementer`).
  Attended; grant, digest and prerequisite checks all apply (a spent, never
  executed grant stays valid). No merge watch; the shepherd handles the PR. It
  uses the CWFT default image (1.117.5 at the audited gitops commit, without
  this check): confirm the image contains it, else verify the prerequisites by
  hand. A works while the CWFT sets `MCTL_RUN_TOKEN_MODE=observe` (audited
  value); under `enforce` a trigger without an execution id is refused and only
  B remains.
- B, new decision: first merge a reviewed gitops PR setting the proposal to
  `proposed` and removing `approval`, `attempt` and `blocked`; then start the
  DevLoop (`cli.py start` or mctl-api dev-loop start). The investigator
  regenerates the three files, so re-apply wanted edits with an
  approve-with-amendments PR before deciding. This yields a new content-bound
  grant. Do the PR before the start.

A is used only after the loop has ended. `abandon` does not revoke the recorded
approval; to revoke it, do the PR in B. Nothing technically stops an admin using
A where only B is listed.

## Rollout, skew and rollback

- 1.118.0 is held (`.github/release/hold.json`). Merging ships nothing. Delivery
  needs the hold lifted or a reviewed backport to 1.117.x, then image rollout
  and registry publication and promotion (registry pins override CWFT defaults,
  #1150). None is authorized here.
- Order: control worker and implementer image first, investigator last.

| Skew | Behaviour |
| --- | --- |
| new worker, old implementer | loop and sweep gated; manual triggers unchecked, as today |
| old worker, new implementer | pod refuses, loop fails; the old sweep resubmits and fails each tick without model calls. Avoid |
| new worker and implementer, old investigator (the state the order above creates) | gate lines get no warning and no format guidance, then end `invalid` on approval; recovery B with the old prompt repeats it. At rollout the operator checks `proposed` proposals for gate phrases and amends them |
| new investigator, old worker and implementer | blocks and warnings written, nothing enforced; the warning overstates |

- Rollback: a history holding the `dependency-gate` marker cannot be replayed by
  older code, and every implementing loop records it, through its merge watch.
  Fix forward. Downgrade only when no running execution holds the marker;
  abandoning helps only loops still waiting. Sweep, pod and investigator
  changes revert cleanly.

## Platform impact and residual gaps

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
  not seen.

## Incident matrix

| Incident (record) | Coverage |
| --- | --- |
| mctl-telegram#1446: queued before #1566 merged, implementer `refused-blocked` | covered: its wording is `undeclared-gate` (T2, T6); a declared unmerged PR parks (T4). Its later `Precondition:` wording is not detected |
| mctl-telegram#1476: research-only proposal reached the implementer (`no_commits`, later `refused-scope`) | not covered by this gate; #997 / #414 |
| mctl-telegram#1572: PR #1576 did task 2 only, closed the issue | not covered by this gate; #1153 |
| mctl-telegram#1584: amendments accepted by comment, `HOLD MERGE` text | not covered by this gate (merge hold, not a start gate); no owning issue identified |

## Follow-up slices (not approved by this proposal)

| Slice | Owner repo | Prerequisite | Issue item |
| --- | --- | --- | --- |
| S2 re-pin declaration and an automated fresh-approval or reopen path | mctl-agents, mctl-api, mctl-gitops | owner decision on the reopen authority | 1 (re-pin), 4, test 4 |
| S3 issue prerequisites with proven coverage | mctl-agents | #1153 `scope:` released; any coverage other than `complete` is not satisfied | 1 |
| S4 event or on-demand recheck | mctl-agents, mctl-api | #1154 released | 4 |
| S5 decide notification and page show state | mctl-agents, mctl-api / page owner | slice 1; page repo unverified | 5 |
| S6 typed pod refusal in the CWFT and DevLoop returning to the wait; sweeping satisfied proposals with a pinned image | mctl-gitops, mctl-agents | slice 1 | 2 |

## Alternatives

- Gate before the flip with an unspent grant: grants expire and the issue asks
  for the gate after consumption.
- Declaration in `.status.yaml` or a new digest file: the first is outside the
  digest; the second changes every existing digest.
- Evaluate only in the pod or sweep: no parked state.
- Refuse publication on invalid declarations: strands the DevLoop (section 6).
- Park for a second grant inside the loop: after the flip that needs an
  execution opened by a resume; that is S2.

## Unverified

- Whether the worker and implement-pod GitHub tokens can read PRs in every
  `mctlhq` repo (if not, those entries stay `unknown`).
- That the CWFT commit step is a no-op after a refusal with no writes.
- Live deployment state (the investigator reported worker image 1.117.5; not
  re-checked); mctl-web and other outcome consumers.
- Recovery B end to end against a live cluster.

## Open owner decisions (current default)

1. Gate endings use the `abandoned: ` prefix to be restartable (yes).
2. Wait 14 days, backoff 5 minutes to 1 hour (yes).
3. Invalid or undeclared gates warn at publish and block at run time, rather
   than refusing publication (warn and block).
4. Holds without a reference are not detected (excluded).
5. The sweep never starts a proposal declaring prerequisites, even satisfied
   (never).
6. One implementer run for all seven tasks (one run; split only if it fails).
7. A gate whose prerequisite has no PR at decision time ends the loop instead of
   parking (end; recovery B).
8. A resume re-approval that ends during the wait is restartable (yes, B only).
9. A source issue closed during the wait ends the gate, not restartable, as today
   (yes).
