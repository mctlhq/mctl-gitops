# Design: issue-709-academy-a6-cross-host-resume

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. "A4", "A5" as in
`requirements.md`. Nothing here is built or tested.

## What this issue proves

| Leg | Needs | Status |
| --- | --- | --- |
| L1 web to web (two tabs, two devices, reload) | A4 PR1-PR2, this proposal | buildable after its gates |

Every leg with an MCP client or a host is under "Tracked by #747".

## No new server concept

The conflict contract, replay order (replay is checked before version), item
projections, expiry and erasure are A4's. A6 adds a client reducer and tests.
The two additive A4 changes the web switch needs (A6-D3, A6-D4) are decided and
part of the A4 proposal.

## Client recovery table (web; reused by the A5 card)

| Server answer | Writes | Client |
| --- | --- | --- |
| `version_conflict` | none | adopt snapshot, "this session moved on", new choice |
| `stale_item`, `item_already_answered` | none | same; show the current item |
| `question_unavailable` | none | "this question changed", show the next one |
| `session_finished` (any reason) | none | terminal view; `replaced` offers "open current session", one read by course |
| `replayed:true` | none | show recorded feedback, adopt current snapshot |
| `idempotency_conflict` | none | drop key, reload |
| `blocked:"all_remaining_withdrawn"` | none | End session or replace (web) |
| `not_found` | none | drop local reference: "this session no longer exists" |
| 401/403 | none | clear content; sign in or reconnect |
| `session_busy`, `temporarily_unavailable`, timeout | unknown | keep the screen, manual retry with the same key |

Cases that must hold: two tabs or devices answer the same item (one attempt, the
other conflicts); a stale screen answers after another advanced (conflict,
nothing moved to the new question); answer races finish (one wins under the
session lock, the other gets the terminal snapshot); second finish changes
nothing and the stored score is identical; delayed retry after clear history
creates no attempt; read after `expires_at` reports `expired`, never resumes.

"Exact progress" means equal `sessionId`, `sessionVersion`, `counts`, current
`position`, `questionId`, `questionRevision` and option order, plus web progress
numbers equal to the server's on a fresh browser profile after one sync. The
comparison with `academy_get_progress` follows "Parity with the web" in
mctl-academy `docs/mcp-personal-dashboard.md`.

## Web practice switch

Today the queue is client-side, held per owner, course, mode and domain, and a
first answer is recorded with `recordAttempt`, which posts to `/api/attempts`
(`client/src/practice/usePracticeSession.ts:114-205`,
`client/src/views/PracticeView.vue:33-43`). With the flag on and a signed-in
learner, a second implementation of the same `PracticeSession` interface uses
`/api/practice-sessions`:

- read by course first, start only if there is none (resumed starts keep few
  receipts); if the active session's filter or `snapshot.domainId` differs from
  the page, say so and offer replace;
- render the question from the snapshot, in server option order;
- on feedback call a new `recordServerAttempt` in
  `client/src/services/progressStore.ts`: append a row with the server
  `attemptedAt` from the feedback and `synced:true`, no POST; deduplicated on
  (`questionId`, `attemptedAt`), so a replay, a results read or `syncFromServer`
  adds nothing twice. On resume run `syncFromServer` (`:453`), which also brings
  an answer whose response was lost;
- revealing further options after the first answer is local display of the
  feedback already received (A4 D8);
- the only client state kept is the session id (per owner and course) so a
  finished session's results can be reopened; no copy of the session;
- a progress epoch change (history cleared) drops it.

Clock skew: `latestPerQuestion` compares timestamps, and rows from the old path
carry device time. A fast clock would let an older synced row hide the server
answer, and `syncFromServer` adds only strictly newer rows. So: a fresh
(`replayed:false`) feedback marks synced rows of that question with a later
time as superseded; and a sync marks as superseded a synced row that existed
before its request and is later than the server's latest row for the question,
adding the server row. Superseded rows stay for history but are ignored by the
latest rule. Unsynced rows are untouched and backfill as today. This is a change
to sync and needs the existing progress tests plus the skew test.

Guest practice keeps the current implementation and never merges into sessions;
guest attempts still backfill through `/api/attempts` after sign-in, and a
backfill does not alter a session's items.

Behaviour differences, accepted by the decisions below: sessions are bounded (A4:
default 10, maximum 50; the web starts 50 for "remaining" with "start next",
A6-D2) where today the queue is every eligible question; answers need the
server, and a failed session API shows an error with retry, never a silent local
fallback (A6-D5); web practice, unlimited today, gets the ceiling of 40 sessions
and 1,000 new items a day, counted at creation (A4 D12); `/practice?domain=`,
used by the course page and the shipped A3 dashboard links, is kept through the
optional session domain (A4 D13). Today each (course, mode, domain) has its own
saved queue, so a learner can keep "remaining", "all" and several domain queues
in parallel (`PracticeView.vue:40-42`). With one active practice session per
course they are lost: switching filter or domain means replacing, which ends the
other (A6-D8: accepted for the first version, and the replace notice says so).

## A4 changes this depends on (decided, in the A4 proposal)

- A4 D13: nullable `academy_session.domain_id`, optional `domainId` on start,
  `snapshot.domainId`; still one active session per (user, course, mode).
- A4 D12: quota counted per channel with a web ceiling of 40 sessions and 1,000
  items a day; MCP caps stay as D7.
- Feedback and results carry the server `attemptedAt`.

## Rollout and rollback

Flag `ACADEMY_WEB_PRACTICE_SESSIONS`, exactly `on`, requires `ACADEMY_SESSIONS`;
the client learns it from an explicit server boolean, and a failed read of that
value is an error, not "off". Enable only after every pod runs A4's new clear.
Rollback: flag off, the old screen returns; recorded attempts stay, active
sessions remain and expire; keep `ACADEMY_SESSIONS` on until cached clients are
gone. No migration of its own (the A4 columns are in A4 PR1).

## Observability and evidence

No new logs (A4: method, path, status, code). Evidence is the test run and a
matrix file in the PR recording L1.

## GO/NO-GO

- GO now: independent review of this amended proposal.
- GO later (client reducer, web switch, L1): review resolved, owner GO on a fresh
  digest, and `a4` (#707, PR1-PR2) done.
- NO-GO any MCP adapter leg or host leg in this issue: #746 and #747.
- Stop: duplicate attempt, replay onto another item, foreign data, pre-answer
  key in any recovery response.

## Tracked by #747, not part of this proposal's implementation

This section keeps the cross-adapter and cross-host design written before the
2026-12-05 split. It is input for #747, not A6 work. #747 needs its own proposal
or amendment, depends on `a6`, `a4-mcp` (#746) and `a5` (#708), and gates D2 and
D3 apply. Actual host or account access keeps its separate approval.

| Leg | Needs | Status |
| --- | --- | --- |
| L2a web, synthetic read, web | #746 read tools, or a test-only harness serving them over the A4 service with synthetic questions | local evidence only, not a host |
| L2b web, synthetic client on the real `/mcp/me`, web | #746 MCP read (D3) | blocked, not a host |
| L3 web, synthetic MCP answer, web | the A5a harness | local evidence only, not a host |
| L4 web, ChatGPT/Claude **read**, web | #746 activation, a permitted question set (D3), separate account approval | NO-GO today |
| L5 web, ChatGPT/Claude **answer**, web | the owner changing D2, and A5 external acceptance; an accepted web handoff does not open this leg | NO-GO until D2 changes |

Under D2 the most a real host can show is L4: it reads the same session and
version, and the web continues. That is a partial proof and must be labelled so
(A6-D6); #747 stays open.

Proposed work (earlier PR2 of this proposal): L2a harness comparing the
exact-progress fields, another user gets `not_found`, no OAuth behaviour proven;
L2b with a synthetic OAuth client on `/mcp/me`, revoke between two reads
refuses; L3 in the A5a harness; matrix L2a-L5 with PASS, FAIL or NOT_RUN. L4
evidence, if ever approved, records session version and counts, never tokens or
account data.

## Owner decisions

Decided 2026-12-05 by the repository owner, recorded on mctl-academy#707
(https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193).
Every row below was accepted as recommended, except D2 and D3 of A4, which Codex
reviewed at the owner's request (D3 with a change). None of this approves
implementation.

| Id | Decision (decided) | Applies in |
| --- | --- | --- |
| A6-D1 | Folded into A5-D6; not a separate decision | - |
| A6-D2 | Web session size 50 for "remaining", with "start next" | #709 |
| A6-D3 | Same as A4 D12: separate web ceiling of 40 sessions and 1,000 items a day | A4 PR1 |
| A6-D4 | Same as A4 D13: add domain practice in PR1 | A4 PR1 |
| A6-D5 | Session API failure with the flag on: error and retry, no silent local fallback; the flag is the rollback | #709 |
| A6-D6 | Accept L4 as an interim, labelled partial proof while D2 holds | #747 (the earlier "keep #709 open" now applies to #747, per mctlhq/.github#459) |
| A6-D7 | Real host and account access for L4: the owner's own account, ChatGPT and Claude, separate GO | #747 |
| A6-D8 | Accept the loss of parallel per-filter and per-domain queues in the first version and say so in the replace notice | #709 |

A6-D1, D3 and D4 are covered by the A5 and A4 rows of the same record; the
comment lists A6-D2 and A6-D5 to D8.

## Still open

1. The actual GO for L4 host access (A6-D7 fixes its shape). Recommend asking
   only when #746 read is active and a permitted question set exists.
