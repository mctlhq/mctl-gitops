# Design: issue-710-academy-a7-mock-exam-policy

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. "A4" means the
`issue-707` proposal; its module, tables, locks, revisions, projections and
errors apply unless listed here. Nothing here is built or tested.

## Availability today

Eligible bank from a local run of `scripts/build-content-bundle.mjs` on an export
of the pinned SHA (315 questions; the figures equal those of the earlier pin
`5e4d7af`). Overlap is the expected number of questions two
independent mocks share (sum of quota squared over domain bank).

| Course | Bank / mock | Mock | Expected overlap |
| --- | --- | --- | --- |
| agentic-ai-builder | 91 / 30 | available | 10.3 |
| agentic-web-search | 53 / 20 | available | 8.2 |
| ai-cloudops-engineer | 37 / 30 | available, tightest domain 9 for 8 | 24.4 |
| ai-leader | 39 / 30 | available, tightest 13 for 12 | 23.6 |
| physical-ai | 45 / 30 | available | 21.0 |
| ai-infrastructure-engineer | 28 / 30 | unavailable: domain-1 4/6, domain-2 8/10 | - |
| ai-solutions-architect | 22 / 30 | unavailable: all four domains short by 2 | - |

The two unavailable courses need at least 4 and 8 more questions in those
domains. These are numbers of one SHA; availability is computed at run time and
open content PRs (#660, open when this was amended) would move them.
Replenishment follows the existing evidence process and is not part of A7.

## Policy differences from practice

| | practice (A4) | mock_exam |
| --- | --- | --- |
| items | filter, size, domain | course quotas; `filter`, `size`, `domainId` refused; the row stores `filter='all'`, `domain_id` NULL |
| `expires_at` | last write + 30 days | start + `time_limit_minutes`, fixed |
| target of submit | current item | any item |
| actions | answer, skip | answer, clear, flag, unflag |
| grading | at answer, shown | at answer, stored, hidden until finalize |
| attempts | per answer | all at finalization |
| ends | no pending item, finish, replace, expiry | finish, replace (web), expiry; never automatically when all are answered |

Selection: uniform random without replacement inside each domain with a crypto
RNG, as `selectMockQuestions.ts` samples today; positions grouped by domain in
configuration order (web parity); option order random and stored.

## Data (one additive migration)

- `academy_session_item`: `domain_id` (needed to attribute a result after a
  question is withdrawn), `flagged boolean NOT NULL DEFAULT false`.
- `academy_session_action(session_id, action_key, action_hash, position,
  resulting_version)`, cascade. A4 keeps one key per item, which a revision
  would overwrite; receipts keep "same key, same payload, recorded result".
- A4 requires `selected_option_id` for a linked attempt. Where A7-D2 records
  unanswered items, their attempts are inserted unlinked (A4's trigger and
  account cascade still cover them) and the constraint stays.

## Finalization

One function, inside the caller's transaction, after A4's lock order and the
session `FOR UPDATE`:

For a mock this runs right after the ownership check and session lock and
**before** the replay check of A4 step 6: otherwise a replayed key on an expired
mock would return an active snapshot and finalize nothing. A replay then returns
its recorded action (no feedback) with the final snapshot.

1. If already finished, return the stored result.
2. `instant = least(clock_timestamp(), expires_at)`; reason `expired` if the
   clock reached `expires_at`, else `ended_by_learner` or `replaced`.
3. Answered items: one attempt each with the stored correctness and domain,
   `attempted_at = instant`, so a practice answer given later stays latest.
4. Unanswered items still eligible: recorded as incorrect if the mock has at
   least one answer, otherwise not recorded (A7-D2). Unanswered and changed or
   gone: withdrawn, no attempt, out of the denominator. No replacement question.
5. Store score, denominator, withdrawn count once; `version+1`; finished.

Changed content (A4 rule kept): an item answered while unchanged counts even if
it is later revised or quarantined; results then show only position, id, the
learner's choice, outcome and `contentChanged`. A submit on a changed item is
`question_unavailable`.

This amends one A4 sentence for mock: a late mutation returns
`session_finished` with the final snapshot and writes nothing **of the rejected
action**, but does commit the finalization. There is no grace period.

Who finalizes: web get, results, submit, finish, and start for that course. MCP
reads do not (A7-D3; shape under "Delivered in A8"). Progress
reads never finalize, so an abandoned mock reaches progress only after a session
access; the web mock and dashboard screens make that read.

Retention: A4's purge skips unfinished mock rows, so a floor pod never discards
them. A7 adds: a start also deletes (same `SKIP LOCKED` batch) mocks still
unfinished 90 days after `expires_at`, without finalizing, so their answers are
discarded and no attempt is written (A7-D8). PRIVACY.md states it, and that
there is no guaranteed deadline.

## Contract extensions (no new operation)

All additive to the A4 session operations, in the domain and the web adapter:

- start: `mode:"mock_exam"`; new error `mock_unavailable` with `deficits`.
- submit: `action` gains `clear`, `flag`, `unflag`; `optionId` only with
  `answer`; `skip` refused for mock.
- get: optional `position` (mock only) selects the returned item; without it the
  first unanswered, else the first. No server cursor (A7-D5).
- snapshot: adds `serverNow`; `items:[{position, answered, flagged, withdrawn,
  selectedOptionId}]` (`selectedOptionId` per A8-D3: the learner's own choice,
  not a function of the key); `currentItem.selectedOptionId`. For an active mock
  `counts` has no `correct` or `skipped`: with free revision a correct count is
  a key oracle.
- results: active mock returns no outcome and no summary score; finished adds
  `summary.domains:[{domainId, title, correct, incorrect, unanswered, total,
  withdrawn}]`. `total = correct + incorrect + unanswered` is the scored
  denominator: it includes eligible unanswered items whether or not A7-D2
  recorded an attempt for them, and excludes withdrawn ones, counted apart. The
  summary totals are the sums.
- availability: one pure function; web
  `GET /api/practice-sessions/mock-availability`; and an additive
  `mockAvailability` on the existing public `academy_course` tool behind its own
  flag `ACADEMY_MCP_MOCK_AVAILABILITY` (exactly `on`, requires `ACADEMY_MCP`;
  A7-D6). It is domain counts only, no question text or id, so it is not a D3
  payload and needs no practice scope or #746. It is not the mock read shape.
  `catalog.mjs` assembles an allowlist, so the field is added there; by reading,
  the shipped catalogue view validates required fields only
  (`server/academy/catalog-widget.html:149-181`) and tolerates it, which a test
  must confirm.

Finish stays destructive and idempotent in effect: a second finish writes
nothing.

## Cross-mode and abuse limits

A mock and a practice session of one course may be active together; practice or
the public bundle can reveal a key used in the mock. That is accepted: a mock is
self-study, not proctored. A4 daily caps count 30 items per mock: on the web,
under the ceiling of 40 sessions and 1,000 items (D12), 33 such mocks a day.
Latency target and fixture are A4's; additionally measure
finalizing 30 items under the 2 s statement timeout.

## Web switch, rollout, rollback

Flag `ACADEMY_MOCK_SESSIONS`, exactly `on`, requires `ACADEMY_SESSIONS`. With it,
signed-in learners get a server mock that reuses the existing screens;
availability comes from the server; submission must not call `recordAttempt`
(use A6's `recordServerAttempt` after finalization, or sync). Guests keep the
client mock. An in-progress client mock at switch time finishes on the old path.

Rollback floor: the A4 amendment "Required before PR1 merges": every route on a
mock row answers `mode_not_available` (practice projections would disclose
feedback) and the purge skips unfinished mock rows. Never roll below the A4 PR1
release while mock rows exist. Flag off hides mocks; rows stay, and retention
pauses on a pod without A7.

## GO/NO-GO

- GO now: independent review of this amended proposal.
- GO later, domain and web: review resolved, owner GO on a fresh digest, A4 PR1-2
  merged with the refusal and purge tests, and `a6` (#709) done.
- NO-GO MCP mock start, answer, finish: A4 D2.
- NO-GO MCP mock read in this proposal: delivered in A8, needs #746.
- Content deficits block only the mock of those two courses.
- Stop: any pre-finalization correctness signal, a late answer applied, double
  attempts.

## Delivered in A8, not part of this proposal's implementation

The MCP mock read shape designed here (the earlier PR3 of this proposal) needs
#746 (`a4-mcp`) and is delivered for the card in A8 (#711):

- the additive `position` argument and the mock snapshot and results projections
  on `academy_get_session` and `academy_session_results`; the additions to the
  deferred MCP write schemas (`mode:"mock_exam"`, `clear`, `flag`, `unflag`)
  are kept as design input only while D2 holds;
- MCP reads never finalize (A7-D3): A4 designs them read-only under a read
  scope. They report `expired:true, finalizationPending:true` with no score or
  feedback;
- annotations and scopes stay those of the #746 design;
- gates: #746, D1 (read scope) and D3 (no bank payload without written
  permission or a separately approved licensed pilot set);
- tests: T4 key recovery and IDOR over MCP; an MCP read of an expired mock
  writes nothing and discloses no score; no mutation tool listed; flag off byte
  for byte identical.

## Owner decisions

Decided 2026-12-05 by the repository owner, recorded on mctl-academy#707
(https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193).
Every row below was accepted as recommended, except D2 and D3 of A4, which Codex
reviewed at the owner's request (D3 with a change). None of this approves
implementation.

| Id | Decision (decided) | Applies in |
| --- | --- | --- |
| A7-D1 | Folded into A5-D6; not a separate decision | - |
| A7-D2 | Record unanswered items as incorrect whenever the mock has at least one answer; record nothing for a mock abandoned with none | #710 |
| A7-D3 | An MCP read does not finalize an expired mock | A8 |
| A7-D4 | Answered items whose question is quarantined before finalization count (A4 rule) and are marked `contentChanged` | #710 |
| A7-D5 | No server-side cursor | #710 |
| A7-D6 | `mockAvailability` on public `academy_course`, counts only | #710 |
| A7-D7 | Allow mocks with high overlap and disclose the bank size and that most questions repeat; no new eligibility threshold | #710 |
| A7-D8 | Delete unfinished mocks 90 days after `expires_at` without finalizing, disclosed in PRIVACY.md | #710 |

## Still open

1. No owner decision of A7 is open. One reading to confirm in review: A7-D6
   (counts on the anonymous catalogue tool) is treated as part of #710 and
   independent of `a4-mcp`, because the manifest moves only the MCP mock read
   shape. Recommend keeping it here.
