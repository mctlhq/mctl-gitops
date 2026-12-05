# Design: issue-709-academy-a6-cross-host-resume

Pinned: mctl-academy `5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d`. "A4", "A5" as in
`requirements.md`. Nothing here is built or tested.

## What is provable under the open decisions

| Leg | Needs | Status |
| --- | --- | --- |
| L1 web to web (two tabs, two devices, reload) | A4 PR1-2, this proposal | buildable |
| L2a web, synthetic read, web | A4 PR1-2 and a test-only harness serving the A4 read tools over the PR1 service with synthetic questions | local evidence only |
| L2b web, synthetic client on the real `/mcp/me`, web | A4 PR4, so D3 and D1-D5, D11 | blocked |
| L3 web, synthetic MCP answer, web | the A5a harness, so every A5a gate (A5 GO/NO-GO) | local evidence only |
| L4 web, ChatGPT/Claude **read**, web | D1, D3, activation, separate account approval | NO-GO today |
| L5 web, ChatGPT/Claude **answer**, web | D2 change, A5b | NO-GO |

The issue's acceptance is L5. With D2 (c) the most a real host can ever show is
L4: it reads the same session and version, and the web continues. That is a
partial proof and must be labelled so; #709 stays open.

## No new server concept

The conflict contract, replay order (replay is checked before version), item
projections, expiry and erasure are A4's. A6 adds a client reducer and tests.
Two additive amendments to A4 are asked for below (A6-D3, A6-D4); without them
the web switch loses behaviour.

## Client recovery table (web, and the A5 card)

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

Cases that must hold: two surfaces answer the same item (one attempt, the other
conflicts); an old card answers after the web advanced (conflict, nothing moved
to the new question); answer races finish (one wins under the session lock, the
other gets the terminal snapshot); second finish changes nothing and the stored
score is identical; delayed retry after clear history creates no attempt;
read after `expires_at` reports `expired`, never resumes.

"Exact progress" means equal `sessionId`, `sessionVersion`, `counts`, current
`position`, `questionId`, `questionRevision` and option order, plus equal
`academy_get_progress` and web progress numbers after the A3 "Parity
exceptions" are respected (fresh browser profile).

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

Behaviour differences to accept explicitly: sessions are bounded (A4: default
10, max 50) where today the queue is every eligible question; answers need the
server; A4's daily caps (20 sessions, 200 new items, counted at creation) would
newly limit web practice, which is unlimited today; and A4's start has no
domain, while `/practice?domain=` is used by the course page and by A3 links.
Today each (course, mode, domain) has its own saved queue, so a learner can keep
"remaining", "all" and several domain queues in parallel
(`PracticeView.vue:40-42`). With one active practice session per course they
are lost: switching filter or domain means replacing, which ends the other
(A6-D8).

## A4 amendments this depends on (now in the A4 proposal)

- A4 D13: nullable `academy_session.domain_id`, optional `domainId` on start,
  `snapshot.domainId`; still one active session per (user, course, mode).
- A4 D12: quota counted per channel with a web ceiling; MCP caps stay as D7.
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
manual matrix file in the PR. L4 evidence, if ever approved, records session
version and counts, never tokens or account data.

## GO/NO-GO

- GO now: independent review.
- GO later, web slice (L1, L2a, client reducer, web switch): owner GO on a fresh
  digest, A4 PR1-2 merged, and A5-D6 (b) merged (else A4 and A5 done as issues).
- NO-GO until A5-D6 (b) is merged: any implementation while A5 or A4 is not done
  as a whole issue.
- L2b: only after A4 PR4, so after D3.
- L3: only after every A5a gate.
- NO-GO L4: without D1, D3, activation gates and account approval.
- NO-GO L5: without a D2 change.
- Stop: duplicate attempt, replay onto another item, foreign data, pre-answer
  key in any recovery response.

## Open owner decisions

1. A6-D1 Folded into A5-D6 (slice-level dependencies); not a separate decision.
2. A6-D2 Web session size: 10, or 50 with "start next". Recommend 50 for
   "remaining", so the web feels continuous.
3. A6-D3 Web quota: same decision as A4 D12. Recommend the separate ceiling of
   40 sessions and 1,000 items a day.
4. A6-D4 Domain practice: same decision as A4 D13. Recommend add before PR1.
5. A6-D5 Session API failure with the flag on: error and retry, or silent local
   fallback. Recommend error and retry; the flag is the rollback.
6. A6-D6 Accept L4 as an interim, labelled partial proof while D2 (c) holds.
   Recommend yes, and keep #709 open.
7. A6-D7 Real host and account access for L4 (who, which hosts, what is
   recorded). Recommend the owner's own account, ChatGPT and Claude, separate GO.
8. A6-D8 Loss of parallel per-filter and per-domain queues: accept (replace to
   switch), or allow one active session per (course, filter, domain), which
   changes A4's unique index before PR1. Recommend accept for the first version
   and say so in the replace notice.
