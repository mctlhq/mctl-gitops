# Design: issue-711-academy-a8-mock-mcp-app

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8` (view pattern merged as #730
and #738). "A4", "A5", "A7" are those proposals; the #746 design is A4 `design.md`,
"Tracked by #746". The amendment of 2026-12-08 (A8-D5 revision, expired-mock read shape, A8a
task 5) cites mctl-academy `071c6ad7048602bc3334dfdcb2d2ee7de21d3340`: every mctl-academy file:line
it adds refers to that commit. PR2 tasks 2 to 4 are built, test-only (mctl-academy#827 and #829,
with P3 tails in #832); nothing else here is built or tested.

## What blocks, and what remains

| A8 wants | Blocker | Possible meanwhile |
| --- | --- | --- |
| start, answer, flag, finish in card | A4 D2 | A5a-style local harness only, under A8-D1 |
| question text in the card | A4 D3 | synthetic fixtures; a licensed pilot set only with its own approval |
| any deployed grant or read | #746 (D1, D4, D5, D11 and its activation gates) | nothing |
| server results by domain | none beyond A7 | web results from the A7 session |
| read-only in-host results | #746, D3 | see A8-D2 |

So: **A8a** (local view and harness) and **A8b** (deployed card). A8-D1 is decided (a): wait, unless
A5a has already produced useful host evidence; web results from A7 serve learners meanwhile. #711
cannot meet its acceptance while D2 holds, and the manifest keeps `a8` behind `a5` and `a4-mcp`.

## MCP mock read shape (moved here from A7)

Needs #746 read tools. Additive only: optional `position` (mock only) on `academy_get_session`;
snapshot `serverNow`, `items:[{position, answered, flagged, withdrawn, selectedOptionId}]`,
`currentItem.selectedOptionId`; `counts` of an active mock without `correct` or `skipped`; results
with no outcome or score until finalized, then the A7 `summary` with domains. An MCP read never
finalizes (A7-D3). It returns a mock past its deadline that is not finalized as the A7 policy
projects it, in mctl-academy `server/academy/session/mock-policy.mjs` at `071c6ad`: `stateOf`
counts an expired mock as reported (:902-907); `projectMockSnapshot` sets its status and reason
(:978-979), keeps `correct` out of its counts (:956-958) and leaves `currentItem` null (:960-971,
:985-986); `projectMockSummary` gives it no score (:1049); `pageMockResults` pages the snapshot
entries (:1115). So: `status:"finished"`, `finishedReason:"expired"`, `currentItem:null`,
`counts` without `correct` or `skipped`; results with `finishedAt:null`, `score:null`, no
`domains`, and the snapshot's `items[]` entries as items. `status:"finished"` without
`counts.correct` (the summary carries the same `counts`) is the server's report that a mock is not
finalized; a finalized mock has `counts.correct`, and its summary has `finishedAt` and `score`.
`finishedReason:"expired"` alone does not tell the two apart, because a mock finalized after
expiry keeps it (set at :873, stored at :881, reported at :979). There is no `expired` or `finalizationPending` field. This supersedes the
A7 wording (issue-710 `design.md:173-175`, `expired:true, finalizationPending:true`), which defers
the shape here and is left unamended as history. The web channel does not return this shape on a
read: a web get or results that meets an expired mock finalizes it first
(`server/academy/session/mock-service.mjs:434` and `:450`, `service.mjs:532-535` and `:733-735`),
so a web get returns the finalized snapshot, with `counts.correct`, and web results return the
finalized summary, with `finishedAt`, `score` and `domains`. A mock row on a pod without the
A7 policy answers `mode_not_available`. So does a mock row on a pod that has the A7 policy
while `ACADEMY_MCP_SESSION_READ` is on and `ACADEMY_MCP_MOCK_READ` or `ACADEMY_MOCK_SESSIONS`
is not `on`: a #746 read that names the mock row (by `sessionId`, or by course with
`mode:"mock_exam"`) answers `mode_not_available`, no snapshot, no item, no score and no write,
and never applies the practice projections (the rule of A4 `design.md`, "Required before PR1
merges (for A7 rollback)", extended to a flag that hides mocks). A get by course without `mode`
stays a practice lookup (A4 AM-5). Annotations and scopes are those of the #746 design; no
mutation tool. Flag `ACADEMY_MCP_MOCK_READ`, exactly `on`, requires `ACADEMY_MCP_SESSION_READ`;
off leaves #746 results byte for byte.

D3 filter: without written permission covering the bank, bank payload leaves over this shape only
through the server-side allowlist of exact pilot question ids (A4 `design.md`, "Tracked by #746",
T22), applied after the same eligibility and evidence checks as the web bundle. It fails closed: an
absent, empty or unreadable allowlist, an unlisted or ineligible item, or a mock holding any
unlisted item yields no stem, option, explanation or excerpt. A mock draws from course quotas, so a
small pilot set will normally not cover one, and such a mock returns no bank payload. The pilot is
separately approved, uses a small explicitly licensed set, and needs fresh consent for any further
learner data.

## Mock additions to the deferred MCP write schemas

Design input only while D2 holds; nothing here is registered in production. Moved with the read
shape from A7, on top of the deferred schemas in A4 `design.md`, "Tracked by #746":

- `academy_start_session`: `mode:"mock_exam"`; `filter`, `size` and `domainId` refused for mock;
  error `mock_unavailable` with per-domain `deficits` and a `reason`, both at the top level of the
  error's `structuredContent` beside `error`, as the A8a harness emits it
  (`tests/session-app/mock-harness.mjs:133-143`).
- `academy_submit_answer`: `action` gains `clear`, `flag`, `unflag`; `optionId` only with
  `answer`; `skip` refused for mock; any item of the mock may be the target.
- `academy_finish_session`: schema unchanged.

## View

`ui://academy/session/2.0.0`: the A5 session view plus mock screens. It has to be the same resource
family because `academy_get_session` links one view for both modes. Flag `ACADEMY_MCP_MOCK_APP`,
requiring A5's flag, switches the link to 2.0.0; off links 1.0.0. That is server registration, a
later gated step: A5 keeps the 1.0.0 view under `tests/` until it is registered on the #746 read
mount, and 2.0.0 stays under `tests/` too until then. Bridge, state reducer, conflict table (A6),
idempotency, remount "Continue" and authorization clearing are A5's.

Screens:

- Entry: course, question count, time limit, bank size when disclosed, "not an
  official or proctored exam" (with the A7-D7 repeat disclosure). Availability from A7
  `mockAvailability`;
  unavailable shows the deficits. Start needs a second inline activation.
- Question: stem, radio options with the stored selection, Clear, Flag,
  Previous, Next, navigator (disclosure at narrow width, as
  `client/src/exam/components/MockExamScreen.vue:39-53`), timer.
- Finish: counts of unanswered and flagged, "go to first unanswered", inline
  confirm.
- Results: A7 `summary` with totals and domains (`total` = correct + incorrect +
  unanswered, including unanswered items with no recorded attempt, excluding
  `withdrawn`, shown apart); weakest domain by the web rule
  (`client/src/exam/components/MockResultsScreen.vue:49-60`), moved to a shared
  function both use; question review through paged results (10 a page, one call
  per click) with the A4 changed-content projection.
- Expired, not finalized (a `finished` mock snapshot without `counts.correct`,
  or a summary with `score: null`, as view 2.0.0 keys it at
  `tests/session-app/session-widget-2.0.0.html:1161`; no pending field is
  read): "time is over, open the web to record the result" (A7-D3 keeps MCP
  reads from finalizing), link only with `openLinks`.
- Replaced or foreign or erased session: A6 table.

## Navigation and calls

Choosing an option selects; "Save answer" submits, so arrow-key movement inside
a radio group never writes. Moving to an unvisited position is one get with
`position`; question text already read is kept in memory. Selection and flag
always come from the latest server snapshot. Each `items[]` entry carries
`selectedOptionId` (A8-D3, decided; added to the A7 contract), so a revisit costs
no call. Any conflict drops the cache, and a snapshot that marks an item
withdrawn drops that position's cached text at once.

A 30-question mock is about 30 gets and 30 submits plus revisions, results pages
3: under 100 calls an hour, tripled for a legacy session-per-call host. Quick
navigation can approach 60/min per token; a 429 keeps the screen and says busy.
The shared 600/min address limit matters more than for practice (A5 estimate).

## Timer

`remaining = (expiresAt - serverNow) - (performance.now() - receivedAt)`, reset
by every response and re-rendered on visibility change. Network delay makes it
slightly optimistic; the server decides, and an answer sent at zero may return
`session_finished`. Hidden iframes may throttle timers; the display is derived,
not accumulated. No expiry call is automatic (A8-D4). While D2 holds, even this
timer exists only in the harness.

## Parity with web

Same session, so parity is by construction for data and must still be tested for
presentation: fixtures with answered, unanswered, withdrawn and tied domains run
through the web component and the card reader and must yield equal numbers.
Unanswered is never folded into incorrect. Server position order equals web
domain grouping (A7).

## Size, verification

The session view grows: budget raw at most 65,536 B, gzip -9 at most 16,384 B (A8-D5, revised
2026-12-08 after the first build), against 40,960/12,288 for A5. View 2.0.0 after
mctl-academy#827, #829 and #832 is 61,439 B raw, 1 B under the original raw limit of 61,440 B, and
15,076 B by gzip(1) -9 as `tests/session-app/CONFORMANCE.md` records it at `071c6ad`. The budget
test measures zlib output with no file name in the header (`tests/session-app-view-2.test.mjs:52`)
and gets 15,050 B, so 1,334 B of gzip headroom. Only the raw limit moved: gzip is the bound nearer
to what is transferred (the owner's decision comment of 2026-12-08 on #711 reports that on
production an MCP `resources/read` of the A1 catalog view was 17,262 B uncompressed and 5,123 B
with `accept-encoding: br`), and whether hosts send `accept-encoding` has not been observed (no
conformance row records it), so raw stays the bound for the uncompressed case. `BUDGET_V2` in
`tests/session-app-view-2.test.mjs:20` enforces both (61,440 B raw until A8a task 5 moves it).
Proposed with this revision, and bound only by the fresh GO on it: any later change to the view
bytes needs its own task and an owner GO, and one that does not fit the budget also needs a new
A8-D5 decision, never a quiet bump of `BUDGET_V2` and the pins. Verification: simulated host, official
`AppBridge` in headless Chromium in both eras, keyboard and 320 px. Commercial hosts, fullscreen
display mode, host timer throttling and approval prompts per call are `NOT_RUN`; fullscreen is used
only if a host declares it and is never required.

## Rollout, rollback, GO/NO-GO

Flags off by default; rollback flips `ACADEMY_MCP_MOCK_APP` (once the view is registered) off and
the link returns to 1.0.0, then `ACADEMY_MCP_MOCK_READ`; no migration.

- GO now: independent review of this amended proposal.
- NO-GO any implementation under the original gate: manifest dependencies `a7`, `a5` and
  `a4-mcp` are not done. Superseded for A8a only by the owner decision of 2026-12-07 below.
- GO later, A8a: those dependencies done (or the owner changes them in the manifest), A8-D1
  satisfied, and owner GO on a fresh digest. On 2026-12-07 the owner (a) accepted the local A5a
  evidence for A8-D1 (the official `AppBridge` run in both eras, the stand-in host suite and the
  local latency run; commercial-host rows `NOT_RUN`) and (b) narrowed the A8a dependencies to
  A5a merged (#809, #810) plus, for the harness, A7 PR1 merged. A fresh digest-bound GO follows.
  D2 is unchanged, PR1 keeps every gate, and nothing here is registered or enabled in production.
- GO later, mock read shape: #746 read tools merged and A7 PR1-2 merged, under the same gates;
  activation additionally needs D3 permission, or the approved licensed pilot with its allowlist
  filter and fresh consent.
- NO-GO A8b mock writes: until D2 changes and A4 and #746 are amended.
- NO-GO any deployed mock card with bank questions, read included: until D1 scope exists and D3
  permits the questions.
- Stop: correctness visible before finalization, the card presenting its own
  clock or memory as the result, a write tool reachable in production.

## Owner decisions

Decided 2026-12-05 by the repository owner, recorded on mctl-academy#707
(https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193). Every row below was
accepted as recommended, except D2 and D3 of A4, which Codex reviewed at the
owner's request (D3 with a change). None of this approves implementation. On 2026-12-08 the owner
revised A8-D5 after the first build, choosing the first of three options put to them (raise the
raw limit only), recorded on mctl-academy#711
(https://github.com/mctlhq/mctl-academy/issues/711#issuecomment-7533284084); its row gives the
revision. A fresh digest-bound GO follows. The revision authorizes no flag, scope, host
registration or production change, and D2 and D3 are unchanged.

| Id | Decision (decided) |
| --- | --- |
| A8-D1 | (a) wait while D2 holds, unless A5a has already produced useful host evidence; web results from A7 serve learners meanwhile |
| A8-D2 | Do not add a summary-only host result until D1 and D3 are decided; then prefer it as the first MCP mock disclosure. D1 and D3 are now decided, so the precondition is met, but nothing was added |
| A8-D3 | `selectedOptionId` in snapshot `items[]`, as an A7 amendment (made in the A7 proposal) |
| A8-D4 | At zero: explicit "Show result", no automatic read |
| A8-D5 | Revised 2026-12-08 on #711 (was: adopt raw at most 61,440 B, gzip -9 at most 16,384 B, revisit after the first build): raw at most 65,536 B, gzip -9 at most 16,384 B, as in "Size, verification" |
| A8-D6 | Real host mock pilot: a separate GO after the A8b gates and the A5-D5 practice pilot |

## Still open

1. Whether to add the summary-only host result of A8-D2 (scores per domain, no question id or
   text, so outside the D3 payload list). It still needs an A4, A7 and #746 amendment, a scope and
   consent copy. Recommend proposing it with #746's read scope once A7 domain results exist, not
   before.
2. A8a versus the manifest. DECIDED 2026-12-07: A8a follows A5a merged and A7 PR1 merged (A7 PR2
   for the web-component half of the parity tests); a separate `a8a` manifest item carries it
   while `a8` keeps `a7`, `a5` and `a4-mcp` for the read shape.
3. What counts as "useful host evidence" from A5a, which is local by definition. DECIDED
   2026-12-07: the owner judged the local evidence (official `AppBridge` both eras, stand-in host
   suite, local latency) useful for A8-D1 after being told that every commercial-host row is
   `NOT_RUN`. It is recorded as local evidence and never as host evidence.
