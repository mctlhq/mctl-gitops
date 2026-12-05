# Design: issue-709-academy-a6-cross-host-resume

Pinned: mctl-academy `5dc6c7807bdae8be9054507ffdf09810a4816e06`. "A4", "A5" as in
`requirements.md`. Nothing here is built or tested.

## What is provable under the open decisions

| Leg | Needs | Status |
| --- | --- | --- |
| L1 web to web (two tabs, two devices, reload) | A4 PR1-2, this proposal | buildable |
| L2 web, synthetic MCP read, web | A4 PR4, local | buildable |
| L3 web, synthetic MCP answer, web | A4 deferred writes in the A5a harness | local evidence only |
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

- start by (course, filter); an active session is returned as is, and if its
  filter or domain differs from the page, say so and offer replace;
- render the question from the snapshot, in server option order;
- on feedback call a new `recordServerAttempt` in
  `client/src/services/progressStore.ts`: append a row with `synced:true`, no
  POST. It is idempotent per (session, position). If the response is lost,
  `syncFromServer` (`:453`) brings the row later;
- revealing further options after the first answer is local display of the
  feedback already received (A4 D8);
- the only client state kept is the session id (per owner and course) so a
  finished session's results can be reopened; no copy of the session;
- a progress epoch change (history cleared) drops it.

Guest practice keeps the current implementation and never merges into sessions;
guest attempts still backfill through `/api/attempts` after sign-in, and a
backfill does not alter a session's items.

Behaviour differences to accept explicitly: sessions are bounded (A4: default
10, max 50) where today the queue is every eligible question; answers need the
server; A4's daily caps (20 sessions, 200 new items, counted at creation) would
newly limit web practice, which is unlimited today; and A4's start has no
domain, while `/practice?domain=` is used by the course page and by A3 links.

## A4 amendments requested (before A4 PR1)

- Domain: nullable `academy_session.domain_id` and optional `domainId` on start,
  included in `start_hash`; still one active session per (user, course, mode).
- Web quota: the public web bundle already contains every question and key, so
  the extraction caps buy nothing against a cookie session. Count web and MCP
  starts separately with a higher web ceiling; MCP caps stay as A4 D7.

## Rollout and rollback

Flag `ACADEMY_WEB_PRACTICE_SESSIONS`, exactly `on`, requires `ACADEMY_SESSIONS`;
the client learns it from an explicit server boolean, and a failed read of that
value is an error, not "off". Enable only after every pod runs A4's new clear.
Rollback: flag off, the old screen returns; recorded attempts stay, active
sessions remain and expire; keep `ACADEMY_SESSIONS` on until cached clients are
gone. No new migration beyond the domain column if A6-D4 is accepted.

## Observability and evidence

No new logs (A4: method, path, status, code). Evidence is the test run and a
manual matrix file in the PR. L4 evidence, if ever approved, records session
version and counts, never tokens or account data.

## GO/NO-GO

- GO now: independent review.
- GO later, web slice (L1, L2, client reducer, web switch): owner GO on a fresh
  digest, A4 PR1-2 merged (PR4 for L2), A6-D1 resolved.
- NO-GO under the current manifest: any implementation while A5 is not done,
  unless the owner decides A6-D1.
- NO-GO L4: without D1, D3, activation gates and account approval.
- NO-GO L5: without a D2 change.
- Stop: duplicate attempt, replay onto another item, foreign data, pre-answer
  key in any recovery response.

## Open owner decisions

1. A6-D1 The manifest blocks A6 on A5, which D2 (c) leaves open. (a) wait,
   (b) amend `academy-mcp-first.yaml` by PR to split the web slice off A6 so it
   depends on A4 only. Recommend (b); not an informal bypass.
2. A6-D2 Web session size: 10, or 50 with "start next". Recommend 50 for
   "remaining", so the web feels continuous.
3. A6-D3 Web quota: A4 D7 caps for web too, a separate higher ceiling, or none.
   Recommend a separate ceiling (for example 40 sessions, 1,000 items a day).
4. A6-D4 Domain practice: add `domainId` to the A4 runtime, or keep domain
   practice on the old local queue. Recommend add it before A4 PR1.
5. A6-D5 Session API failure with the flag on: error and retry, or silent local
   fallback. Recommend error and retry; the flag is the rollback.
6. A6-D6 Accept L4 as an interim, labelled partial proof while D2 (c) holds.
   Recommend yes, and keep #709 open.
7. A6-D7 Real host and account access for L4 (who, which hosts, what is
   recorded). Recommend the owner's own account, ChatGPT and Claude, separate GO.
